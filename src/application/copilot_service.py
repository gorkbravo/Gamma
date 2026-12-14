from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta
from hashlib import sha256
import json
import logging
import math
import queue
import re
import threading
import time
from typing import Any, Callable, Iterator

from src.application.copilot_context_helpers import (
    PLANNER_ONLY_WARNING,
    coalesce_warnings,
    dedupe_warnings,
    resolve_iv_surface,
    summarize_commodities_workspace,
    summarize_iv_state,
    summarize_portfolio_history,
    summarize_portfolio_performance,
    summarize_portfolio_snapshot,
    summarize_research_result,
    summarize_risk_result,
    without_planner_only_warning,
)
from src.application.copilot_agents_operator import CopilotAgentsOperatorService
from src.application.copilot_model_policy import (
    AGENTS_SDK_PATH,
    CUSTOM_OPERATOR_PATH,
    CopilotModelPolicy,
)
from src.application import copilot_ideas
from src.application import copilot_macro_country_tools
from src.application.copilot_confirmation_service import CopilotConfirmationService
from src.application.copilot_run_recovery import CopilotRunRecovery
from src.application.copilot_context_contracts import (
    COPILOT_TOTAL_CONTEXT_BUDGET_BYTES,
    aggregate_context_fingerprint,
    finalize_context_bundle,
)
from src.application.copilot_entity_resolution import (
    extract_explicit_equity_tickers,
    resolve_equity_entity,
    should_attempt_equity_resolution,
)
from src.application.copilot_report_service import CopilotReportService
from src.application.copilot_working_evidence import EVIDENCE_CONTRACT, EVIDENCE_TARGETS, retained_evidence_spec
from src.application.commodities_service import CommoditiesService, CommodityWorkspaceRequest
from src.application.crypto_service import CryptoService
from src.application.fundamentals_service import FundamentalsService
from src.application.iv_service import IVService, IVSurfaceRequest
from src.application.macro_service import MacroSnapshotRequest, MacroService
from src.application.maritime_service import MaritimeService
from src.application.news_service import NewsService
from src.application.prediction_market_service import (
    CALIBRATION_MAX_SAMPLE_MARKETS,
    CALIBRATION_SUPPORTED_LEAD_TIMES_HOURS,
    HISTORY_RANGE_KEYS,
    MAX_COMPARISON_LEGS,
    RESOLUTION_CHOICES_MINUTES,
    PredictionMarketService,
)
from src.application.research_service import ResearchAnalysisRequest, ResearchService
from src.application.research_script_service import (
    ResearchScriptConflictError,
    ResearchScriptService,
    ResearchScriptServiceError,
    ResearchScriptValidationError,
)
from src.application.research_action_registry import (
    ResearchActionArgumentError,
    ResearchActionPermissionError,
    ResearchActionRegistry,
)
from src.application.request_limits import MAX_RESEARCH_SCRIPT_CHANGE_SUMMARY_CHARS, MAX_RISK_LOOKBACK_DAYS
from src.application.risk_service import RiskComputeRequest, RiskService
from src.application.sitrep_service import SitrepService, SitrepWorkspaceRequest
from src.models.app_mode import ResearchScopeType, SyntheticPosition
from src.models.copilot import (
    CopilotArtifact,
    CopilotContextBundle,
    CopilotDeleteResult,
    CopilotDiagnostics,
    CopilotDraftMutation,
    CopilotEntityResolution,
    CopilotEquityEntityProposal,
    CopilotMemo,
    CopilotLocalContinuationTurn,
    CopilotModelPolicyResolution,
    CopilotMutationApplyResult,
    CopilotMutationDiffEntry,
    CopilotRequestContext,
    CopilotResearchCardRequest,
    CopilotResearchCardResult,
    CopilotResearchActionDefinition,
    CopilotOperatorConfirmationCheckpoint,
    CopilotOperatorPlan,
    CopilotOperatorPlanStep,
    CopilotOperatorProgressEvent,
    CopilotResearchPlan,
    CopilotResearchPlanDomainDecision,
    CopilotResearchPlanDomain,
    CopilotResearchPlanEntity,
    CopilotResearchReport,
    CopilotRunEvent,
    CopilotRunObservability,
    CopilotSafeProviderError,
    COPILOT_RUN_EVENT_TYPES,
    CopilotSession,
    CopilotShelfPromotion,
    CopilotShelfPromotionRequest,
    CopilotStorageStatus,
    CopilotSourceRef,
    CopilotTurn,
    CopilotToolExecution,
    CopilotToolTrace,
    CopilotUsageRecord,
    CopilotWorkingAnalysis,
    COPILOT_WORKING_ANALYSIS_VERSION,
    MacroCopilotContext,
    ResearchCard,
    ResearchClaim,
    new_copilot_id,
)
from src.services.copilot_store import (
    DEMO_SESSION_HIDDEN_MESSAGE,
    CopilotSessionModeError,
    CopilotStore,
)
from src.services.copilot_evidence import resolve_result_evidence
from src.models.macro import MacroMetricRecord, MacroSeriesHistory
from src.models.news import NewsEventFeed, NewsEventItem
from src.models.portfolio import PortfolioSnapshot, PositionItem
from src.models.prediction_markets import (
    CalibrationSummary,
    PredictionProbabilityHistory,
    PredictionProbabilityPoint,
)
from src.models.research_script import ResearchScriptInputFileCreateRequest
from src.application.copilot_script_tools import (
    execute_script_action,
    fit_script_observation,
    script_acquisition_authorized,
    script_action_definitions,
    script_visible_to_request,
)
from src.models.provenance import FreshnessLabel
from src.models.research_lab import (
    ResearchComparisonLeg,
    ResearchComparisonRequest,
    StrategyLabPortfolioCompositionRequest,
    StrategyLabPortfolioLeg,
)
from src.services.copilot_provider import CopilotProvider, CopilotRunCancelled
from src.utils.time import now_utc

logger = logging.getLogger(__name__)

MAX_OPERATOR_FINAL_OUTPUT_BYTES = 50_000

# Sin símbolo de Opciones activo ni explícito, las herramientas de Opciones fallan con este
# mensaje en lugar de sustituir un subyacente por defecto (antes, SPY de forma silenciosa).
OPTIONS_SYMBOL_REQUIRED_MESSAGE = (
    "No Options symbol is active and none was specified; Gamma did not substitute a default "
    "underlying. Specify the underlying symbol."
)

# Lead-time calibration issues one provider history request per sampled
# contract. The always-on prediction-market context therefore samples a small
# set; the dedicated calibration tool exposes the full bounded range.
PREDICTION_CONTEXT_CALIBRATION_SAMPLE = 12


def _bounded_history_range(value: Any) -> str:
    """Clamp a model-supplied lookback to the registered range keys."""
    candidate = str(value or "").strip().lower()
    return candidate if candidate in HISTORY_RANGE_KEYS else "max"


def _bounded_history_resolution(value: Any) -> int | None:
    """Clamp a model-supplied bar width; `None` means "let Gamma derive one"."""
    if not isinstance(value, (int, float)):
        return None
    minutes = int(value)
    if minutes < 1:
        return None
    return min(minutes, RESOLUTION_CHOICES_MINUTES[-1])

DEFAULT_COPILOT_RUN_TIMEOUT_SECONDS = 300.0
COPILOT_RUN_REPLAY_LIMIT = 512
COPILOT_RUN_RETENTION_SECONDS = 900.0
COPILOT_RUN_REGISTRY_LIMIT = 64
# Instrumentos de materias primas que el contexto detalla además del seleccionado (GUA-20261021-6).
COPILOT_MAX_COMMODITY_FOCUS_INSTRUMENTS = 6


def _related_markets_for_model(related: list[Any], *, analog_limit: int, sibling_limit: int) -> list[Any]:
    """Análogos y hermanos de serie/evento con cupos propios (GUA-20261021-15).

    Los hermanos van detrás de los análogos: sin cupo propio no llegaban al modelo, y sin tope
    la herramienta de flujo enviaba hasta ~36 filas.
    """
    analogs = [row for row in related if not getattr(row, "sibling_scope", None)][:analog_limit]
    siblings = [row for row in related if getattr(row, "sibling_scope", None)][:sibling_limit]
    return [*analogs, *siblings]


def _context_build_error_message(domain: str, exc: Exception) -> str:
    """User-facing message for a context that could not be assembled.

    A ValueError is Gamma's own explanation (no selected market, unsupported
    scope) and is shown as it is; anything else is a provider or internal
    failure and names the domain and the error type.
    """
    if isinstance(exc, ValueError):
        return str(exc)
    logger.warning("Copilot context for %s could not be assembled", domain, exc_info=exc)
    label = domain.replace("_", " ")
    return f"Gamma could not assemble the {label} context ({type(exc).__name__}: {exc})."


@dataclass
class _CopilotRunHandle:
    run_id: str
    run_kind: str
    request_fingerprint: str
    cancel_event: threading.Event = field(default_factory=threading.Event)
    condition: threading.Condition = field(default_factory=threading.Condition)
    events: list[CopilotRunEvent] = field(default_factory=list)
    next_sequence: int = 0
    status: str = "pending"
    finalized: bool = False
    terminal: bool = False
    created_monotonic: float = field(default_factory=time.monotonic)
    updated_monotonic: float = field(default_factory=time.monotonic)


@dataclass(frozen=True)
class _CopilotToolDefinition:
    name: str
    description: str
    domains: tuple[str, ...]
    parameters_schema: dict[str, Any]
    handler: Callable[[dict[str, Any], CopilotContextBundle], CopilotToolExecution]
    action_type: str = "read_context"
    output_schema: dict[str, Any] | None = None
    read_only: bool = True
    mutates_local_state: bool = False
    requires_confirmation: bool = False
    external_provider: str | None = None
    timeout_seconds: float = 30.0
    request_limit: int = 1
    failure_modes: tuple[str, ...] = ()
    permission_policy: str = "automatic"
    provenance_behavior: str = "Returns Gamma source references and warnings where available."
    retry_policy: str = "retry_safe_if_read_only"
    test_coverage_owner: str | None = "tests/test_copilot.py"

    def to_openai_spec(self) -> dict[str, Any]:
        return {
            "type": "function",
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters_schema,
            "strict": True,
        }

    def to_action_definition(self) -> CopilotResearchActionDefinition:
        return CopilotResearchActionDefinition(
            tool_id=self.name,
            domains=list(self.domains),
            action_type=self.action_type,
            description=self.description,
            input_schema=self.parameters_schema,
            output_schema=self.output_schema or {},
            read_only=self.read_only,
            mutates_local_state=self.mutates_local_state,
            requires_confirmation=self.requires_confirmation,
            external_provider=self.external_provider,
            timeout_seconds=self.timeout_seconds,
            request_limit=self.request_limit,
            failure_modes=list(self.failure_modes),
            permission_policy=self.permission_policy,
            provenance_behavior=self.provenance_behavior,
            retry_policy=self.retry_policy,
            can_call_external_providers=self.external_provider is not None,
            test_coverage_owner=self.test_coverage_owner,
        )


@dataclass(frozen=True)
class _CopilotExecutionBudget:
    max_domains: int
    max_tool_calls: int
    max_provider_calls: int
    max_elapsed_ms: int


@dataclass(frozen=True)
class _CopilotEntityPreflight:
    request: CopilotResearchCardRequest
    resolution: CopilotEntityResolution | None = None
    usage: CopilotUsageRecord = field(default_factory=CopilotUsageRecord)


# Nodos que trae el workspace para los instrumentos no seleccionados (IBKR breadth depth).
_COMMODITY_BREADTH_CURVE_NODES = 2


class CopilotService:
    def __init__(
        self,
        *,
        macro_service: MacroService,
        prediction_market_service: PredictionMarketService,
        crypto_service: CryptoService,
        fundamentals_service: FundamentalsService,
        risk_service: RiskService | None = None,
        iv_service: IVService | None = None,
        portfolio_provider: Any | None = None,
        research_provider: Any | None = None,
        research_service: ResearchService | None = None,
        research_script_service: ResearchScriptService | None = None,
        commodities_service: CommoditiesService | None = None,
        maritime_service: MaritimeService | None = None,
        news_service: NewsService | None = None,
        sitrep_service: SitrepService | None = None,
        idea_service: Any | None = None,
        idea_tracking: Any | None = None,
        idea_observables: Any | None = None,
        provider: CopilotProvider,
        model_policy: CopilotModelPolicy | None = None,
        store: CopilotStore | None = None,
    ) -> None:
        self.macro_service = macro_service
        self.prediction_market_service = prediction_market_service
        self.crypto_service = crypto_service
        self.fundamentals_service = fundamentals_service
        self.risk_service = risk_service
        self.iv_service = iv_service
        self.portfolio_provider = portfolio_provider
        self.research_provider = research_provider
        self.research_service = research_service
        self.research_script_service = research_script_service
        self.commodities_service = commodities_service
        self.maritime_service = maritime_service
        self.news_service = news_service
        self.sitrep_service = sitrep_service
        # I5: Ideas como contexto de Copilot y sus herramientas (borrador con aceptación, revisión, explicación).
        self.idea_service = idea_service
        self.idea_tracking = idea_tracking
        self.idea_observables = idea_observables
        self.provider = provider
        self.model_policy = model_policy or CopilotModelPolicy.from_environment(provider)
        self.store = store
        self.run_recovery = CopilotRunRecovery(store) if store is not None else None
        self._approval_lock = threading.RLock()
        self.confirmation_service = (
            CopilotConfirmationService(store) if store is not None else None
        )
        self.agents_operator_service = CopilotAgentsOperatorService()
        self._runs: dict[str, _CopilotRunHandle] = {}
        self._pending_run_cancellations: dict[str, float] = {}
        self._runs_lock = threading.Lock()
        raw_context_builders = {
            "portfolio": self._build_portfolio_context,
            "research": self._build_research_context,
            "equity_research": self._build_equity_research_context,
            "strategy_lab": self._build_strategy_lab_context,
            "macro": self._build_macro_context,
            "commodities": self._build_commodities_context,
            "maritime": self._build_maritime_context,
            "sitrep": self._build_sitrep_context,
            "prediction_markets": self._build_prediction_market_context,
            "crypto": self._build_crypto_context,
            "fundamentals": self._build_fundamentals_context,
            "risk": self._build_risk_context,
            "iv": self._build_iv_context,
            "external_context": self._build_external_context,
            "ideas": lambda request: copilot_ideas.build_ideas_context(self, request),
            "synthesis": self._build_synthesis_context,
        }
        self._context_builders = {
            domain: (
                lambda request, builder=builder: finalize_context_bundle(
                    builder(request),
                    request,
                )
            )
            for domain, builder in raw_context_builders.items()
        }
        self._tools = {
            definition.name: definition
            for definition in (
                _CopilotToolDefinition(
                    name="get_portfolio_positions_summary",
                    description="Return a read-only snapshot summary of the current Gamma portfolio, including top exposures and concentration cues.",
                    domains=("portfolio",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_portfolio_positions_summary,
                ),
                _CopilotToolDefinition(
                    name="get_portfolio_performance_context",
                    description="Return a read-only performance and local-history summary for the active Gamma portfolio context.",
                    domains=("portfolio",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_portfolio_performance_context,
                ),
                _CopilotToolDefinition(
                    name="get_research_scope_summary",
                    description="Return a read-only summary of the active Gamma research scope, weights, and benchmark context.",
                    domains=("research", "equity_research"),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_research_scope_summary,
                ),
                _CopilotToolDefinition(
                    name="get_research_coverage_context",
                    description="Return a read-only research coverage and constituent summary for the active Gamma research result.",
                    domains=("research", "equity_research"),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_research_coverage_context,
                ),
                _CopilotToolDefinition(
                    name="inspect_equity_research_context",
                    description=(
                        "Inspect a bounded read-only Equity Research package for the selected company or active overview, "
                        "including benchmark, coverage, peer/constituent rankings, freshness, assumptions, and warnings."
                    ),
                    domains=("equity_research", "research"),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "symbol": {
                                "type": ["string", "null"],
                                "description": "Optional listed-equity symbol. Null keeps the active single-name/overview selection.",
                            },
                            "max_rows": {
                                "type": ["integer", "null"],
                                "description": "Maximum peer or constituent rows, bounded to 1-12.",
                            },
                        },
                        "required": ["symbol", "max_rows"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_inspect_equity_research_context,
                    output_schema={
                        "type": "object",
                        "properties": {
                            "status": {"type": "string"},
                            "scope": {"type": ["object", "null"]},
                            "overview": {"type": ["object", "null"]},
                            "source_ids": {"type": "array", "items": {"type": "string"}},
                            "warnings": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["status", "scope", "overview", "source_ids", "warnings"],
                    },
                    timeout_seconds=12.0,
                    provenance_behavior=(
                        "Uses the active normalized Research result/overview or Gamma ResearchService, preserving "
                        "instrument ids, benchmark, timeframe, provider timestamps, coverage, transformation notes, and warnings."
                    ),
                    failure_modes=(
                        "No active Equity Research context and no resolvable symbol.",
                        "History or benchmark coverage is incomplete.",
                        "Provider access is unavailable; the result is typed unavailable instead of synthesized.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="run_research_basket_analysis",
                    description="Analyze an exact temporary Research scope basket without loading or saving a scope. Supply positive fractional weights summing to one, an explicit benchmark and lookback. No substitutions or implicit inputs.",
                    domains=("research", "equity_research"),
                    parameters_schema={
                        "type": "object", "additionalProperties": False,
                        "properties": {
                            "benchmark_symbol": {"type": "string"},
                            "lookback_days": {"type": "integer", "minimum": 20, "maximum": MAX_RISK_LOOKBACK_DAYS},
                            "positions": {"type": "array", "minItems": 1, "maxItems": 100, "items": {
                                "type": "object", "additionalProperties": False,
                                "properties": {"symbol": {"type": "string"}, "weight": {"type": "number"}},
                                "required": ["symbol", "weight"],
                            }},
                        },
                        "required": ["positions", "benchmark_symbol", "lookback_days"],
                    },
                    handler=self._tool_run_research_basket_analysis,
                    action_type="run_analysis", output_schema={"type": "object"},
                    timeout_seconds=30.0, permission_policy="automatic",
                ),
                _CopilotToolDefinition(
                    name="run_research_scope_analysis",
                    description="Run a bounded read-only Research scope analysis for the active single-name or synthetic research scope.",
                    domains=("research", "equity_research"),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "scope_type": {
                                "type": ["string", "null"],
                                "enum": ["auto", "single_ticker", "synthetic_portfolio", None],
                                "description": "Research scope type. Use auto/null to infer from the active research result.",
                            },
                            "primary_symbol": {
                                "type": ["string", "null"],
                                "description": "Ticker for single-ticker scope analysis.",
                            },
                            "benchmark_symbol": {
                                "type": ["string", "null"],
                                "description": "Benchmark ticker. Defaults to SPY.",
                            },
                            "lookback_days": {
                                "type": ["integer", "null"],
                                "description": "Historical lookback in days, bounded to 20-2520.",
                            },
                            "synthetic_positions": {
                                "type": "array",
                                "description": "Optional synthetic research positions. Weights are normalized by Gamma and do not modify saved research state.",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "symbol": {"type": "string"},
                                        "weight": {"type": "number"},
                                        "instrument_id": {"type": ["string", "null"]},
                                        "display_symbol": {"type": ["string", "null"]},
                                        "sec_type": {"type": ["string", "null"]},
                                        "currency": {"type": ["string", "null"]},
                                        "exchange": {"type": ["string", "null"]},
                                        "primary_exchange": {"type": ["string", "null"]},
                                        "provider": {"type": ["string", "null"]},
                                        "provider_id": {"type": ["string", "null"]},
                                    },
                                    "required": [
                                        "symbol",
                                        "weight",
                                        "instrument_id",
                                        "display_symbol",
                                        "sec_type",
                                        "currency",
                                        "exchange",
                                        "primary_exchange",
                                        "provider",
                                        "provider_id",
                                    ],
                                    "additionalProperties": False,
                                },
                            },
                        },
                        "required": [
                            "scope_type",
                            "primary_symbol",
                            "benchmark_symbol",
                            "lookback_days",
                            "synthetic_positions",
                        ],
                        "additionalProperties": False,
                    },
                    handler=self._tool_run_research_scope_analysis,
                    action_type="run_analysis",
                    output_schema={"type": "object"},
                    timeout_seconds=30.0,
                    permission_policy="automatic",
                    provenance_behavior=(
                        "Runs Gamma's existing ResearchService.analyze path and returns scope metrics, coverage, "
                        "constituent diagnostics, warnings, and provider provenance without saving scopes or modifying state."
                    ),
                    failure_modes=(
                        "Requires an active research result or explicit scope arguments.",
                        "History may be missing for one or more scope constituents.",
                        "Synthetic scope positions are temporary and read-only; saved research objects are not loaded or updated by this action.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="get_strategy_lab_handoff_context",
                    description="Return the current read-only Strategy Lab inbound handoff queue, including pending, resolved, unsupported, and stale context state.",
                    domains=("strategy_lab",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_strategy_lab_handoff_context,
                    output_schema={"type": "object"},
                    timeout_seconds=5.0,
                    provenance_behavior=(
                        "Returns compact Strategy Lab handoff queue state, resolved object identities, coverage, provenance, and warnings "
                        "from the same frontend handoff records shown in the Strategy Lab inbound strip."
                    ),
                    failure_modes=(
                        "Pending handoffs are user intent only until resolved by the Strategy Lab resolver.",
                        "Unsupported handoffs are context/reference records and must not be treated as weighted return legs.",
                        "Stale earlier-session handoffs are reported separately and excluded from current auto-resolution.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="run_strategy_lab_backtest",
                    description="Return an operator-grade read-only Strategy Lab backtest summary from the active imported strategy, composition, or comparison result.",
                    domains=("strategy_lab",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "result_kind": {
                                "type": ["string", "null"],
                                "enum": ["auto", "imported_result", "composition", "compare_result", None],
                                "description": "Optional active Strategy Lab result kind to summarize. Use auto to prefer composition, then imported_result, then compare_result.",
                            }
                        },
                        "required": ["result_kind"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_run_strategy_lab_backtest,
                    action_type="run_analysis",
                    output_schema={"type": "object"},
                    timeout_seconds=10.0,
                    permission_policy="automatic",
                    provenance_behavior=(
                        "Summarizes already-loaded Strategy Lab analytics, provenance, benchmark context, "
                        "period tables, and warnings without executing strategy code or modifying saved research."
                    ),
                    failure_modes=(
                        "Raw uploaded CSV rows are not persisted by default, so this action summarizes the active normalized result.",
                        "Benchmark-relative fields are unavailable when the active Strategy Lab result has no benchmark overlap.",
                        "Compare/Scenario results are summarized as comparison analytics rather than rerun as a new backtest.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="run_strategy_lab_portfolio_backtest",
                    description=(
                        "Compose and analyze an exact temporary Strategy Lab portfolio from signed listed-market legs, "
                        "a benchmark, lookback, and minimum-overlap assumption."
                    ),
                    domains=("strategy_lab",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "name": {
                                "type": ["string", "null"],
                                "description": "Optional name for the temporary Strategy Lab draft.",
                            },
                            "benchmark_symbol": {
                                "type": ["string", "null"],
                                "description": "Optional listed benchmark ticker. Defaults to SPY.",
                            },
                            "lookback_days": {
                                "type": ["integer", "null"],
                                "description": "Historical lookback in days, bounded to 20-2520.",
                            },
                            "min_observations": {
                                "type": ["integer", "null"],
                                "description": "Minimum shared return observations, bounded to 2-2520.",
                            },
                            "legs": {
                                "type": "array",
                                "minItems": 1,
                                "maxItems": 25,
                                "description": "Exact signed Strategy Lab legs. Positive is long; negative is short.",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "label": {"type": ["string", "null"]},
                                        "asset_class": {
                                            "type": "string",
                                            "enum": ["equity", "etf", "commodity", "crypto"],
                                        },
                                        "identifier": {"type": "string"},
                                        "weight": {"type": "number"},
                                    },
                                    "required": ["label", "asset_class", "identifier", "weight"],
                                    "additionalProperties": False,
                                },
                            },
                        },
                        "required": ["name", "benchmark_symbol", "lookback_days", "min_observations", "legs"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_run_strategy_lab_portfolio_backtest,
                    action_type="run_analysis",
                    output_schema={"type": "object"},
                    timeout_seconds=30.0,
                    permission_policy="automatic",
                    provenance_behavior=(
                        "Resolves only the exact requested listed identifiers through Gamma's configured research provider, "
                        "gross-normalizes signed weights, aligns shared history, and returns a session-ephemeral analysis."
                    ),
                    failure_modes=(
                        "Every non-zero leg must identify an exact supported listed instrument; Gamma never substitutes another symbol.",
                        "The action fails closed when shared history does not meet the requested minimum observations.",
                        "Results are temporary research state and never save, rebalance, route orders, or mutate a portfolio.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="run_hypothetical_portfolio_comparison",
                    description="Build a bounded read-only hypothetical research portfolio, compare its historical return stream to a benchmark, and optionally hand it to Risk for read-only contribution analytics.",
                    domains=("research",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "portfolio_label": {
                                "type": ["string", "null"],
                                "description": "Optional label for the hypothetical portfolio.",
                            },
                            "benchmark_symbol": {
                                "type": ["string", "null"],
                                "description": "Benchmark ticker for comparison. Defaults to SPY.",
                            },
                            "lookback_days": {
                                "type": ["integer", "null"],
                                "description": "Historical lookback in days, bounded to 20-2520.",
                            },
                            "min_observations": {
                                "type": ["integer", "null"],
                                "description": "Minimum aligned observations required for the comparison, bounded to 2-2520.",
                            },
                            "include_risk_analysis": {
                                "type": ["boolean", "null"],
                                "description": "Whether to run an optional bounded read-only Risk handoff against the temporary hypothetical snapshot.",
                            },
                            "legs": {
                                "type": "array",
                                "description": "Hypothetical long-only research legs. Weights are normalized by Gamma and do not modify any portfolio.",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "symbol": {
                                            "type": "string",
                                            "description": "Ticker or instrument symbol.",
                                        },
                                        "weight": {
                                            "type": "number",
                                            "description": "Non-negative portfolio weight. Gamma normalizes the supplied weights.",
                                        },
                                        "sec_type": {
                                            "type": ["string", "null"],
                                            "description": "Optional security type, e.g. STK or ETF.",
                                        },
                                        "currency": {
                                            "type": ["string", "null"],
                                            "description": "Optional instrument currency.",
                                        },
                                        "exchange": {
                                            "type": ["string", "null"],
                                            "description": "Optional exchange.",
                                        },
                                    },
                                    "required": ["symbol", "weight", "sec_type", "currency", "exchange"],
                                    "additionalProperties": False,
                                },
                            },
                        },
                        "required": [
                            "portfolio_label",
                            "benchmark_symbol",
                            "lookback_days",
                            "min_observations",
                            "include_risk_analysis",
                            "legs",
                        ],
                        "additionalProperties": False,
                    },
                    handler=self._tool_run_hypothetical_portfolio_comparison,
                    action_type="run_analysis",
                    output_schema={"type": "object"},
                    timeout_seconds=20.0,
                    permission_policy="automatic",
                    provenance_behavior=(
                        "Builds a temporary read-only synthetic research scope, compares normalized returns to a benchmark, "
                        "optionally computes Risk analytics from a temporary notional snapshot, and returns coverage, "
                        "relative metrics, warnings, and provider provenance without saving or trading anything."
                    ),
                    failure_modes=(
                        "History may be missing for one or more requested symbols.",
                        "The comparison can be unavailable if fewer than two aligned return observations remain.",
                        "Optional Risk handoff is skipped when RiskService is unavailable or history coverage is too thin.",
                        "Weights are bounded, long-only, and normalized; this does not modify broker or saved research state.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="run_macro_series_analysis",
                    description="Analyze an exact Gamma macro series, region and timeframe without a loaded tab. Retains dated evidence for reopening.",
                    domains=("macro",),
                    parameters_schema={"type": "object", "properties": {
                        "series_id": {"type": "string", "minLength": 1, "maxLength": 100},
                        "region": {"type": "string", "enum": ["US", "EU", "Global"]},
                        "timeframe": {"type": "string", "enum": ["1M", "3M", "6M", "1Y"]},
                    }, "required": ["series_id", "region", "timeframe"], "additionalProperties": False},
                    handler=self._tool_run_macro_series_analysis, action_type="run_analysis",
                ),
                _CopilotToolDefinition(
                    name="run_crypto_token_analysis",
                    description="Analyze an exact provider token id and lookback without a loaded Crypto tab. Includes price history, DEX liquidity and comparison with independent coverage warnings.",
                    domains=("crypto",),
                    parameters_schema={"type": "object", "properties": {
                        "token_id": {"type": "string", "pattern": "^[a-z0-9][a-z0-9-]{0,99}$"},
                        "days": {"type": "integer", "minimum": 1, "maximum": 365},
                    }, "required": ["token_id", "days"], "additionalProperties": False},
                    handler=self._tool_run_crypto_token_analysis, action_type="run_analysis",
                ),
                _CopilotToolDefinition(
                    name="read_working_analysis",
                    description="Read an exact active temporary analysis in the current Copilot session with original inputs, sources and dates. Does not refresh or promote it.",
                    domains=("synthesis",),
                    parameters_schema={"type": "object", "properties": {
                        "analysis_id": {"type": "string", "pattern": "^work_[a-f0-9]{24}$"},
                    }, "required": ["analysis_id"], "additionalProperties": False},
                    handler=lambda arguments, context: self._read_working_analysis(arguments, None),
                ),
                _CopilotToolDefinition(
                    name="get_macro_workspace_drilldown",
                    description="Return a fuller read-only macro workspace payload for the currently selected Gamma context.",
                    domains=("macro",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_macro_workspace_drilldown,
                ),
                _CopilotToolDefinition(
                    name="get_macro_series_history_summary",
                    description="Return a compact read-only time-series summary for a macro series in the active timeframe.",
                    domains=("macro",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "series_id": {
                                "type": "string",
                                "description": "Gamma macro series identifier, e.g. us-cpi-yoy or us-2y-yield.",
                            },
                            "region": {
                                "type": ["string", "null"],
                                "description": "Optional region override. Use null to keep the active region.",
                            },
                        },
                        "required": ["series_id", "region"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_macro_series_history_summary,
                ),
                _CopilotToolDefinition(
                    name="get_commodities_workspace_summary",
                    description="Return a read-only summary of the loaded Commodities workspace, including market, curve, spread, inventory, event, warning, and provenance context.",
                    domains=("commodities",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_commodities_workspace_summary,
                ),
                _CopilotToolDefinition(
                    name="inspect_commodity_curve_fundamentals",
                    description=(
                        "Inspect one bounded read-only commodity instrument package with normalized price basis, "
                        "curve nodes, calendar spreads, inventory series, events, freshness, and coverage gaps."
                    ),
                    domains=("commodities",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "instrument_id": {
                                "type": ["string", "null"],
                                "description": "Normalized Gamma commodity instrument id. Null keeps the active selection.",
                            },
                            "max_curve_nodes": {
                                "type": ["integer", "null"],
                                "description": "Maximum curve nodes, bounded to 1-12.",
                            },
                            "max_inventory_points": {
                                "type": ["integer", "null"],
                                "description": "Maximum recent inventory points per matching series, bounded to 1-12.",
                            },
                        },
                        "required": ["instrument_id", "max_curve_nodes", "max_inventory_points"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_inspect_commodity_curve_fundamentals,
                    output_schema={
                        "type": "object",
                        "properties": {
                            "status": {"type": "string"},
                            "instrument_id": {"type": "string"},
                            "curve": {"type": ["object", "null"]},
                            "inventories": {"type": "array"},
                            "events": {"type": "array"},
                            "source_ids": {"type": "array", "items": {"type": "string"}},
                            "warnings": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["status", "instrument_id", "curve", "inventories", "events", "source_ids", "warnings"],
                    },
                    timeout_seconds=10.0,
                    # Un diferencial (Brent–WTI) necesita dos instrumentos; con una sola inspección por
                    # ejecución el Operator dejaba la segunda curva sin leer (verificación 2026-10-27).
                    request_limit=2,
                    provenance_behavior=(
                        "Uses the normalized CommoditiesService workspace and preserves contract ids, provider-native "
                        "series ids, price basis, retrieval timestamps, assumptions, transformation notes, and warnings."
                    ),
                    failure_modes=(
                        "Selected instrument has no curve coverage.",
                        "Inventory or event coverage is unavailable.",
                        "Provider is absent or failed; each missing component is explicit.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="get_maritime_chokepoint_context",
                    description=(
                        "Return a bounded read-only Sealanes chokepoint observation with provider coverage, "
                        "latest normalized vessel counts, freshness, methodology, and explicit unsupported labels."
                    ),
                    domains=("maritime",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "chokepoint_id": {
                                "type": ["string", "null"],
                                "description": "Normalized chokepoint id. Null returns the bounded available set.",
                            },
                            "max_rows": {
                                "type": ["integer", "null"],
                                "description": "Maximum chokepoint rows, bounded to 1-12.",
                            },
                        },
                        "required": ["chokepoint_id", "max_rows"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_maritime_chokepoint_context,
                    output_schema={
                        "type": "object",
                        "properties": {
                            "status": {"type": "string"},
                            "coverage": {"type": "object"},
                            "chokepoints": {"type": "array"},
                            "source_ids": {"type": "array", "items": {"type": "string"}},
                            "warnings": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["status", "coverage", "chokepoints", "source_ids", "warnings"],
                    },
                    provenance_behavior=(
                        "Uses MaritimeService-normalized data and preserves provider, retrieval time, coverage status, "
                        "chokepoint ids, methodology, caveats, and inspectable sources."
                    ),
                    failure_modes=(
                        "AIS positions are sparse or unavailable.",
                        "Requested chokepoint is outside provider coverage.",
                        "Congestion, sanctions, ownership, cargo, operational-risk, and vessel-risk labels are unsupported.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="get_maritime_route_context",
                    description=(
                        "Return bounded read-only normalized Sealanes route/flow and track coverage with route ids, "
                        "linked chokepoints, freshness, inference caveats, and explicit historical-data gaps."
                    ),
                    domains=("maritime",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "route_id": {
                                "type": ["string", "null"],
                                "description": "Normalized flow/route id. Null returns the bounded available set.",
                            },
                            "max_rows": {
                                "type": ["integer", "null"],
                                "description": "Maximum route rows, bounded to 1-12.",
                            },
                        },
                        "required": ["route_id", "max_rows"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_maritime_route_context,
                    output_schema={
                        "type": "object",
                        "properties": {
                            "status": {"type": "string"},
                            "coverage": {"type": "object"},
                            "routes": {"type": "array"},
                            "source_ids": {"type": "array", "items": {"type": "string"}},
                            "warnings": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["status", "coverage", "routes", "source_ids", "warnings"],
                    },
                    provenance_behavior=(
                        "Uses MaritimeService-normalized route/flow summaries; any commodity association remains "
                        "explicitly inferential with its source caveat and confidence."
                    ),
                    failure_modes=(
                        "Historical route coverage is unavailable.",
                        "No normalized route/flow rows exist for sparse AIS data.",
                        "AIS does not report cargo and Gamma does not invent it.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="get_prediction_market_history_summary",
                    description=(
                        "Return read-only windowed probability history for the selected prediction market, with the "
                        "requested-versus-effective range and resolution, window and coverage bounds, derived window "
                        "statistics, and provider-limit warnings."
                    ),
                    domains=("prediction_markets",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "range": {
                                "type": ["string", "null"],
                                "description": (
                                    "Lookback selector. One of "
                                    f"{', '.join(HISTORY_RANGE_KEYS)}. Null uses the full available history."
                                ),
                            },
                            "resolution_minutes": {
                                "type": ["integer", "null"],
                                "description": (
                                    "Requested bar width in minutes, bounded to 1-1440. Null lets Gamma derive one "
                                    "from the window span. A venue may serve a coarser bar and will report it."
                                ),
                            },
                            "outcome_id": {
                                "type": ["string", "null"],
                                "description": "Specific outcome to chart. Null uses the market's primary outcome.",
                            },
                        },
                        "required": ["range", "resolution_minutes", "outcome_id"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_prediction_market_history_summary,
                    output_schema={
                        "type": "object",
                        "properties": {
                            "market_id": {"type": "string"},
                            "window": {"type": "object"},
                            "stats": {"type": "object"},
                            "points": {"type": "array"},
                            "warnings": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["market_id", "window", "stats", "points", "warnings"],
                    },
                    provenance_behavior=(
                        "Preserves the venue, origin, retrieval time, requested-versus-effective range and "
                        "resolution, the windowing label, and every provider-limit warning."
                    ),
                    failure_modes=(
                        "A venue rejects explicit windows beyond its own span limit and the series is clipped locally.",
                        "A named lookback returns fewer bars at a finer resolution, so the effective range is shorter than requested.",
                        "A contract listed recently has less history than the requested window.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="get_prediction_market_outcome_series",
                    description=(
                        "Return read-only per-outcome probability history for the selected prediction market so a "
                        "multi-outcome book can be read as a ladder instead of only its first outcome."
                    ),
                    domains=("prediction_markets",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "range": {
                                "type": ["string", "null"],
                                "description": f"Lookback selector. One of {', '.join(HISTORY_RANGE_KEYS)}.",
                            },
                            "resolution_minutes": {
                                "type": ["integer", "null"],
                                "description": "Requested bar width in minutes, bounded to 1-1440.",
                            },
                        },
                        "required": ["range", "resolution_minutes"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_prediction_market_outcome_series,
                    output_schema={
                        "type": "object",
                        "properties": {
                            "market_id": {"type": "string"},
                            "series": {"type": "array"},
                            "warnings": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["market_id", "series", "warnings"],
                    },
                    provenance_behavior=(
                        "Each series keeps its provider outcome token and its own warnings; an outcome with no "
                        "venue-side token is returned empty and labeled rather than inferred."
                    ),
                    failure_modes=(
                        "A venue exposes no separate history token for some outcomes.",
                        "Binary markets return a single series.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="run_prediction_market_comparison",
                    description=(
                        "Compare an exact basket of 2-6 normalized prediction market IDs without a selected contract. "
                        "Retain a temporary comparison with history, spreads, warnings and provenance."
                    ),
                    domains=("prediction_markets",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "market_ids": {
                                "type": "array", "minItems": 2, "maxItems": MAX_COMPARISON_LEGS,
                                "items": {"type": "string"},
                                "description": "Exact venue-prefixed IDs, e.g. polymarket:123 or kalshi:EVENT-CONTRACT. No substitutions.",
                            },
                            "range": {"type": "string", "enum": list(HISTORY_RANGE_KEYS)},
                            "resolution_minutes": {
                                "type": ["integer", "null"], "minimum": 1, "maximum": 1440,
                                "description": "Requested minutes per bar; null uses the provider-supported resolution.",
                            },
                        },
                        "required": ["market_ids", "range", "resolution_minutes"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_run_prediction_market_comparison,
                    action_type="run_analysis",
                    permission_policy="automatic",
                    timeout_seconds=30.0,
                    output_schema={"type": "object"},
                    provenance_behavior="Retains exact requested IDs, provider coverage, comparison methodology and bounded chart samples without saving a basket.",
                    failure_modes=(
                        "Invalid, duplicate or excess IDs and unsupported window settings are rejected.",
                        "Unavailable contracts remain explicit missing IDs; partial comparisons are labeled degraded.",
                        "Spreads are descriptive research, not executable arbitrage prices.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="compare_prediction_markets",
                    description=(
                        "Align several prediction-market contracts onto one timeline and return read-only per-leg "
                        "statistics, pairwise spread analytics, correlation of probability changes, and a descriptive "
                        "basket summary."
                    ),
                    domains=("prediction_markets",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "market_ids": {
                                "type": ["array", "null"],
                                "items": {"type": "string"},
                                "description": (
                                    f"Normalized market ids, at most {MAX_COMPARISON_LEGS}. Null compares the "
                                    "selected contract against its related markets."
                                ),
                            },
                            "range": {
                                "type": ["string", "null"],
                                "description": f"Lookback selector. One of {', '.join(HISTORY_RANGE_KEYS)}.",
                            },
                            "resolution_minutes": {
                                "type": ["integer", "null"],
                                "description": "Requested bar width in minutes, bounded to 1-1440.",
                            },
                        },
                        "required": ["market_ids", "range", "resolution_minutes"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_compare_prediction_markets,
                    output_schema={
                        "type": "object",
                        "properties": {
                            "legs": {"type": "array"},
                            "pairs": {"type": "array"},
                            "basket": {"type": "object"},
                            "method_note": {"type": "string"},
                            "warnings": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["legs", "pairs", "basket", "method_note", "warnings"],
                    },
                    provenance_behavior=(
                        "Carries the alignment and correlation method note plus every leg warning, so a spread claim "
                        "cannot be separated from how the series were aligned."
                    ),
                    failure_modes=(
                        "Contracts with no overlapping history produce no pair analytics.",
                        "The probability sum is descriptive only and is not asserted to be a book overround.",
                        "Spreads are research context, not executable prices; fees, sizing, and resolution criteria are not modeled.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="get_prediction_market_calibration",
                    description=(
                        "Return the venue's read-only calibration measured at fixed lead times before resolution, "
                        "with per-bucket sample sizes, the minimum sample required to draw a curve, the sample "
                        "period, and a separate settlement-convergence diagnostic."
                    ),
                    domains=("prediction_markets",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "lead_times_hours": {
                                "type": ["array", "null"],
                                "items": {"type": "integer"},
                                "description": (
                                    "Lead times before resolution, in hours. Supported: "
                                    f"{', '.join(str(value) for value in CALIBRATION_SUPPORTED_LEAD_TIMES_HOURS)}."
                                ),
                            },
                            "sample_size": {
                                "type": ["integer", "null"],
                                "description": (
                                    "Resolved contracts to sample, bounded to "
                                    f"1-{CALIBRATION_MAX_SAMPLE_MARKETS}. Each sampled contract costs one provider "
                                    "history request."
                                ),
                            },
                        },
                        "required": ["lead_times_hours", "sample_size"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_prediction_market_calibration,
                    output_schema={
                        "type": "object",
                        "properties": {
                            "venue": {"type": "string"},
                            "method": {"type": "string"},
                            "is_validated": {"type": "boolean"},
                            "curves": {"type": "array"},
                            "settlement_convergence": {"type": ["object", "null"]},
                            "warnings": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["venue", "method", "is_validated", "curves", "warnings"],
                    },
                    timeout_seconds=90.0,
                    provenance_behavior=(
                        "Reports the measurement method, whether the sample cleared the stated minimum, per-bucket "
                        "sample sizes, and the sample period, so a thin or fallback result cannot be read as a "
                        "validated calibration."
                    ),
                    failure_modes=(
                        "A venue with too few resolved contracts produces no plottable curve.",
                        "A contract listed after the lead time has no observation at that lead time and is skipped.",
                        "When no lead-time observation exists the result falls back to a settlement-print summary "
                        "that is explicitly non-predictive and carries no curve.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="get_prediction_market_flow_context",
                    description="Return read-only wallet and related-market context for the selected prediction market.",
                    domains=("prediction_markets",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_prediction_market_flow_context,
                ),
                _CopilotToolDefinition(
                    name="get_crypto_price_history_summary",
                    description="Return a read-only price, market-cap, and volume history summary for the selected crypto token.",
                    domains=("crypto",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_crypto_price_history_summary,
                ),
                _CopilotToolDefinition(
                    name="get_crypto_liquidity_context",
                    description="Return read-only DEX liquidity, flow, and top-pool context for the selected crypto token.",
                    domains=("crypto",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_crypto_liquidity_context,
                ),
                _CopilotToolDefinition(
                    name="get_crypto_comparison_context",
                    description="Return a read-only comparison between the selected crypto token and Gamma's default comparison target.",
                    domains=("crypto",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_crypto_comparison_context,
                ),
                _CopilotToolDefinition(
                    name="get_fundamentals_company_context",
                    description="Return read-only company, filing, headline metric, and warning context for the selected Fundamentals ticker.",
                    domains=("fundamentals",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_fundamentals_company_context,
                ),
                _CopilotToolDefinition(
                    name="get_fundamentals_statement_context",
                    description="Return read-only normalized statement and raw-versus-normalized source trace context for the selected Fundamentals ticker.",
                    domains=("fundamentals",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_fundamentals_statement_context,
                ),
                _CopilotToolDefinition(
                    name="get_fundamentals_peer_context",
                    description="Return read-only peer basket, peer heatmap, comparison, and missing-data diagnostics for the selected Fundamentals ticker.",
                    domains=("fundamentals",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_fundamentals_peer_context,
                ),
                _CopilotToolDefinition(
                    name="get_fundamentals_dcf_context",
                    description="Return read-only DCF scenario, sensitivity, and snapshot context for the selected Fundamentals ticker.",
                    domains=("fundamentals",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_fundamentals_dcf_context,
                ),
                _CopilotToolDefinition(
                    name="get_fundamentals_reverse_valuation_context",
                    description="Return read-only reverse-valuation and implied-expectation context for the selected Fundamentals ticker.",
                    domains=("fundamentals",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_fundamentals_reverse_valuation_context,
                ),
                _CopilotToolDefinition(
                    name="run_fundamentals_reverse_valuation",
                    description="Run a read-only Fundamentals reverse-valuation analysis for the selected or supplied ticker and return implied-expectation drivers.",
                    domains=("fundamentals",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "ticker": {
                                "type": ["string", "null"],
                                "description": "Optional ticker override. Use null to keep the selected Fundamentals ticker.",
                            }
                        },
                        "required": ["ticker"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_run_fundamentals_reverse_valuation,
                    action_type="run_analysis",
                    output_schema={"type": "object"},
                    permission_policy="automatic",
                    provenance_behavior="Returns reverse-valuation drivers, sensitivity context, source refs, and warnings without changing DCF state.",
                ),
                _CopilotToolDefinition(
                    name="get_risk_coverage_summary",
                    description="Return a read-only risk coverage, benchmark, and warning summary for the active Gamma risk result.",
                    domains=("risk",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_risk_coverage_summary,
                ),
                _CopilotToolDefinition(
                    name="get_risk_contribution_summary",
                    description="Return a read-only contribution and Monte Carlo summary for the active Gamma risk result.",
                    domains=("risk",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_risk_contribution_summary,
                ),
                _CopilotToolDefinition(
                    name="run_risk_contribution_analysis",
                    description="Run a bounded read-only risk contribution computation for the active portfolio/research snapshot or an explicit temporary hypothetical portfolio.",
                    domains=("risk",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "source_scope": {
                                "type": ["string", "null"],
                                "description": "portfolio or research. Use null to infer from workspace mode.",
                            },
                            "top_n": {
                                "type": ["integer", "null"],
                                "description": "Number of contribution rows to return, bounded to 1-25.",
                            },
                            "include_monte_carlo": {
                                "type": ["boolean", "null"],
                                "description": "Whether to include the existing bounded Monte Carlo diagnostics.",
                            },
                            "temporary_portfolio": self._temporary_portfolio_input_schema(),
                        },
                        "required": [
                            "source_scope",
                            "top_n",
                            "include_monte_carlo",
                            "temporary_portfolio",
                        ],
                        "additionalProperties": False,
                    },
                    handler=self._tool_run_risk_contribution_analysis,
                    action_type="run_analysis",
                    output_schema={"type": "object"},
                    timeout_seconds=35.0,
                    permission_policy="automatic",
                    provenance_behavior=(
                        "Computes Gamma risk contribution, coverage, concentration, VaR, beta/correlation, "
                        "and optional Monte Carlo diagnostics from an active or explicit temporary snapshot without changing portfolio or research state."
                    ),
                    failure_modes=(
                        "Risk contribution requires an active portfolio or research snapshot.",
                        "Contribution rows can be unavailable when return history coverage is too thin.",
                        "Monte Carlo diagnostics remain bounded and use Gamma's existing configured simulation model.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="run_risk_scenario_analysis",
                    description="Run a bounded read-only risk computation for the active portfolio/research snapshot or an explicit temporary hypothetical portfolio, including typed shock parameters and transparent proxy impact.",
                    domains=("risk",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "scenario_label": {
                                "type": ["string", "null"],
                                "description": "Optional label for the scenario being studied, e.g. rate_shock_baseline.",
                            },
                            "source_scope": {
                                "type": ["string", "null"],
                                "description": "portfolio or research. Use null to infer from workspace mode.",
                            },
                            "scenario_type": {
                                "type": ["string", "null"],
                                "enum": ["baseline", "rate_shock", "equity_drawdown", "commodity_shock", "custom", None],
                                "description": "Typed bounded scenario family. Use rate_shock for rate/yield shocks.",
                            },
                            "rate_shift_bps": {
                                "type": ["number", "null"],
                                "description": "Parallel rate shift in basis points, bounded to +/-300 bps. Positive means rates rise.",
                            },
                            "equity_shock_pct": {
                                "type": ["number", "null"],
                                "description": "Optional broad equity proxy shock as a decimal return, bounded to -80% to +80%.",
                            },
                            "duration_proxy_years": {
                                "type": ["number", "null"],
                                "description": "Optional duration proxy used only when a position-specific duration proxy is unavailable, bounded to 0-30 years.",
                            },
                            "symbol_shocks": {
                                "type": "array",
                                "description": "Optional explicit per-symbol price shocks. These override inferred proxies for matching positions.",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "symbol": {
                                            "type": "string",
                                            "description": "Portfolio symbol or display symbol to shock.",
                                        },
                                        "price_shock_pct": {
                                            "type": "number",
                                            "description": "Decimal price shock, bounded to -95% to +500%.",
                                        },
                                    },
                                    "required": ["symbol", "price_shock_pct"],
                                    "additionalProperties": False,
                                },
                            },
                            "temporary_portfolio": self._temporary_portfolio_input_schema(),
                        },
                        "required": [
                            "scenario_label",
                            "source_scope",
                            "scenario_type",
                            "rate_shift_bps",
                            "equity_shock_pct",
                            "duration_proxy_years",
                            "symbol_shocks",
                            "temporary_portfolio",
                        ],
                        "additionalProperties": False,
                    },
                    handler=self._tool_run_risk_scenario_analysis,
                    action_type="run_analysis",
                    output_schema={"type": "object"},
                    timeout_seconds=45.0,
                    permission_policy="automatic",
                    provenance_behavior="Computes read-only risk analytics from the active snapshot and returns source refs, bounded shock parameters, transparent proxy impact, warnings, and coverage diagnostics.",
                    failure_modes=(
                        "Shock parameters are bounded and may be clipped before execution.",
                        "Rate shock proxy uses transparent duration assumptions; it is not a full curve repricing model.",
                        "Positions without explicit shocks or supported proxies are left unchanged in the proxy impact block.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="draft_options_strategy",
                    description=(
                        "Resolve an explicit, bounded option-set draft against Gamma's normalized Options surface "
                        "and retain provider-priced legs for temporary inspection in Options / Strategies."
                    ),
                    domains=("iv",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "symbol": {
                                "type": ["string", "null"],
                                "description": (
                                    "Underlying ticker. Use null only when the active Options symbol is the intended "
                                    "underlying; with no active symbol Gamma rejects the call instead of substituting one."
                                ),
                            },
                            "name": {
                                "type": ["string", "null"],
                                "description": "Optional concise label for the temporary option set.",
                            },
                            "contracts": {
                                "type": ["integer", "null"],
                                "minimum": 1,
                                "maximum": 100,
                                "description": "Number of complete structures to inspect, bounded to 1-100.",
                            },
                            "depth_preset": {
                                "type": ["string", "null"],
                                "enum": ["compact", "standard", "deep", "front_deep", "max", None],
                                "description": "IV surface collection depth. Compact is the bounded default.",
                            },
                            "market_data_mode": {
                                "type": ["string", "null"],
                                "enum": ["live", "delayed", "auto", None],
                                "description": "Optional market-data mode override. Null keeps the active IV service mode.",
                            },
                            "legs": {
                                "type": "array",
                                "description": "Exact option legs requested by the user. Gamma resolves marks but never changes strikes, expiries, sides, or ratios.",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "side": {"type": "string", "enum": ["long", "short"]},
                                        "option_type": {"type": "string", "enum": ["call", "put"]},
                                        "expiry": {
                                            "type": "string",
                                            "pattern": r"^\d{4}-?\d{2}-?\d{2}$",
                                        },
                                        "strike": {"type": "number", "minimum": 0.01},
                                        "quantity": {"type": "integer", "minimum": 1, "maximum": 100},
                                    },
                                    "required": ["side", "option_type", "expiry", "strike", "quantity"],
                                    "additionalProperties": False,
                                },
                            },
                        },
                        "required": ["symbol", "name", "contracts", "depth_preset", "market_data_mode", "legs"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_draft_options_strategy,
                    action_type="run_analysis",
                    output_schema={"type": "object"},
                    timeout_seconds=20.0,
                    permission_policy="automatic",
                    provenance_behavior=(
                        "Uses Gamma's normalized IVService surface to resolve exact requested option legs and provider marks. "
                        "The result is session-ephemeral and cannot save an option set, place an order, or create trading authority."
                    ),
                    failure_modes=(
                        "Every requested expiry and strike must exist exactly in the normalized surface; Gamma does not substitute nearby contracts.",
                        "Every requested call or put must have a positive provider-backed display price before the draft can materialize.",
                        "Sparse, delayed, or unavailable option data is preserved as an incomplete or degraded result with warnings.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="run_options_realized_implied_comparison",
                    description="Run a bounded read-only Options/IV realized-versus-implied volatility comparison for the active or supplied symbol.",
                    domains=("iv",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "symbol": {
                                "type": ["string", "null"],
                                "description": (
                                    "Optional ticker override. Null keeps the active Options symbol; with no active "
                                    "symbol Gamma rejects the call instead of substituting one."
                                ),
                            },
                            "max_expiries": {
                                "type": ["integer", "null"],
                                "description": "Maximum expiry rows to return, bounded to 1-8.",
                            },
                            "depth_preset": {
                                "type": ["string", "null"],
                                "enum": ["compact", "standard", "deep", "front_deep", "max", None],
                                "description": "IV surface collection depth. The operator defaults to compact for bounded automatic execution.",
                            },
                            "market_data_mode": {
                                "type": ["string", "null"],
                                "enum": ["live", "delayed", "auto", None],
                                "description": "Optional market-data mode override. Null keeps the active IV service mode.",
                            },
                        },
                        "required": ["symbol", "max_expiries", "depth_preset", "market_data_mode"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_run_options_realized_implied_comparison,
                    action_type="run_analysis",
                    output_schema={"type": "object"},
                    timeout_seconds=20.0,
                    permission_policy="automatic",
                    provenance_behavior=(
                        "Uses Gamma's existing IVService surface path and loaded Options state to compare ATM implied volatility, "
                        "available historical-volatility fields, implied moves, surface quality, warnings, and source provenance without "
                        "calling providers directly from Copilot or modifying state."
                    ),
                    failure_modes=(
                        "Requires an active IV surface, a supplied ticker, or an IV service able to load a compact read-only surface.",
                        "Historical-volatility fields can be unavailable for some or all contracts, in which case rows are marked insufficient rather than inferred.",
                        "Sparse or delayed option chains can limit comparison confidence and surface quality is returned transparently.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="get_iv_surface_context",
                    description="Return a read-only options surface and ATM term-structure summary for the active Gamma Options context.",
                    domains=("iv",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_iv_surface_context,
                ),
                _CopilotToolDefinition(
                    name="inspect_options_structure",
                    description=(
                        "Inspect a bounded read-only Options/IV structure for the selected symbol, including "
                        "surface model, ATM term structure, skew slices, contract identifiers, quality, assumptions, and warnings."
                    ),
                    domains=("iv",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "symbol": {
                                "type": ["string", "null"],
                                "description": (
                                    "Optional listed-equity symbol. Null keeps the active Options symbol; with no "
                                    "active symbol Gamma returns unavailable instead of substituting one."
                                ),
                            },
                            "expiry": {
                                "type": ["string", "null"],
                                "description": "Optional ISO expiry to prioritize. Null keeps the active/front expiry.",
                            },
                            "max_expiries": {
                                "type": ["integer", "null"],
                                "description": "Maximum expiry slices, bounded to 1-8.",
                            },
                        },
                        "required": ["symbol", "expiry", "max_expiries"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_inspect_options_structure,
                    output_schema={
                        "type": "object",
                        "properties": {
                            "status": {"type": "string"},
                            "symbol": {"type": ["string", "null"]},
                            "surface_model": {"type": ["string", "null"]},
                            "expiries": {"type": "array"},
                            "source_ids": {"type": "array", "items": {"type": "string"}},
                            "warnings": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["status", "symbol", "surface_model", "expiries", "source_ids", "warnings"],
                    },
                    timeout_seconds=15.0,
                    provenance_behavior=(
                        "Uses IVService/active normalized surface records and preserves option contract ids, "
                        "market-data mode, retrieval timestamps, surface quality, assumptions, transformations, and warnings."
                    ),
                    failure_modes=(
                        "No symbol or surface is available.",
                        "Sparse/delayed chains yield a typed degraded result.",
                        "Requested expiry is not covered and is reported unavailable rather than extrapolated.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="get_iv_session_status",
                    description="Return a read-only session and market-data-mode summary for the active Gamma Options context.",
                    domains=("iv",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_iv_session_status,
                ),
                _CopilotToolDefinition(
                    name="get_external_context_summary",
                    description="Return bounded read-only company, macro, commodity, and event context from approved external provider adapters, with explicit freshness and unavailable-provider labels.",
                    domains=("external_context",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_external_context_summary,
                    action_type="fetch_external_context",
                    external_provider="news",
                    timeout_seconds=8.0,
                    failure_modes=(
                        "No news/event provider is configured.",
                        "Configured provider returned no matching items.",
                        "Estimate, transcript, or filing-delta adapters are not configured.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="get_news_items_context",
                    description=(
                        "Return bounded first-class item-level news context with stable ids, validated URLs, "
                        "publisher/provider provenance, publication and retrieval times, freshness, entities, tags, and warnings."
                    ),
                    domains=("external_context",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "limit": {
                                "type": ["integer", "null"],
                                "description": "Maximum matched items, bounded to 1-12.",
                            }
                        },
                        "required": ["limit"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_news_items_context,
                    action_type="fetch_external_context",
                    output_schema={
                        "type": "object",
                        "properties": {
                            "status": {"type": "string"},
                            "items": {"type": "array"},
                            "source_ids": {"type": "array", "items": {"type": "string"}},
                            "warnings": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["status", "items", "source_ids", "warnings"],
                    },
                    external_provider="news",
                    timeout_seconds=8.0,
                    provenance_behavior=(
                        "Uses NewsService normalized/deduplicated records, preserves all reporting feed provenance, "
                        "and exposes only validated http/https navigation URLs."
                    ),
                    failure_modes=(
                        "No provider is configured.",
                        "Feed is stale, failed, or contains no matching items.",
                        "Incomplete item metadata is explicit and invalid URLs are rejected.",
                    ),
                ),
                _CopilotToolDefinition(
                    name="get_synthesis_scope_summary",
                    description="Return the active cross-context Gamma synthesis scope, including included domains, context fingerprints, warnings, and source references.",
                    domains=("synthesis",),
                    parameters_schema={
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_synthesis_scope_summary,
                ),
                _CopilotToolDefinition(
                    name="get_synthesis_domain_context",
                    description="Return a read-only detailed context package for one included Gamma domain inside the active synthesis scope.",
                    domains=("synthesis",),
                    parameters_schema={
                        "type": "object",
                        "properties": {
                            "domain": {
                                "type": "string",
                                "description": "Included Gamma domain id, e.g. macro, prediction_markets, research, risk, portfolio, or iv.",
                            }
                        },
                        "required": ["domain"],
                        "additionalProperties": False,
                    },
                    handler=self._tool_get_synthesis_domain_context,
                ),
            )
        }
        self._mutation_action_definitions = [
            *script_action_definitions(),
            CopilotResearchActionDefinition(
                tool_id="strategy_lab.draft_research_script",
                domains=["strategy_lab"],
                action_type="draft_change",
                description=(
                    "Create a session-ephemeral Strategy Lab Script draft and initial immutable revision "
                    "for an explicit current-turn Script workflow. This never runs source or saves a strategy. "
                    "When the request already attaches a Script (script_state.script_id), do not draft a "
                    "placeholder: acquire inputs with the script_* catalog tools using that script_id and stage "
                    "reviewed code with strategy_lab.script_draft_from_bundle."
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "research_intent": {"type": "string"},
                        "python_source": {"type": "string"},
                        "language": {"type": "string", "enum": ["python"]},
                        "authorized_input_references": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "reference_id": {"type": "string"},
                                    "source_kind": {
                                        "type": "string",
                                        "enum": ["gamma_state", "provider", "user_upload"],
                                    },
                                    "provider": {"type": ["string", "null"]},
                                    "dataset_id": {"type": ["string", "null"]},
                                    "logical_filename": {"type": ["string", "null"]},
                                    "media_type": {"type": ["string", "null"]},
                                    "coverage_start": {"type": ["string", "null"]},
                                    "coverage_end": {"type": ["string", "null"]},
                                    "symbol": {"type": ["string", "null"]},
                                    "benchmark_symbol": {"type": ["string", "null"]},
                                    "timeframe": {"type": ["string", "null"]},
                                    "lookback_days": {
                                        "type": ["integer", "null"],
                                        "minimum": 20,
                                        "maximum": 3650,
                                    },
                                    "frequency": {
                                        "type": ["string", "null"],
                                        "enum": ["daily", "weekly", "monthly", None],
                                    },
                                },
                                "required": [
                                    "reference_id",
                                    "source_kind",
                                    "provider",
                                    "dataset_id",
                                    "logical_filename",
                                    "media_type",
                                    "coverage_start",
                                    "coverage_end",
                                    "symbol",
                                    "benchmark_symbol",
                                    "timeframe",
                                    "lookback_days",
                                    "frequency",
                                ],
                                "additionalProperties": False,
                            },
                        },
                    },
                    "required": [
                        "title",
                        "research_intent",
                        "python_source",
                        "language",
                        "authorized_input_references",
                    ],
                    "additionalProperties": False,
                },
                output_schema={"type": "object"},
                read_only=False,
                mutates_local_state=False,
                requires_confirmation=False,
                request_limit=1,
                failure_modes=[
                    "The current user turn does not explicitly request a Script workflow.",
                    "Source or authorized input references fail Gamma validation.",
                    "The request asks for forbidden network, shell, package, broker, account, wallet, or order authority.",
                ],
                permission_policy="automatic_draft",
                provenance_behavior=(
                    "Returns temporary script/revision/input-snapshot identities, warnings, source ids, and a non-durable Strategy Lab/Script materialization target."
                ),
                retry_policy="idempotent_within_operator_run",
                test_coverage_owner="tests/test_research_script_operator.py",
            ),
            CopilotResearchActionDefinition(
                tool_id="strategy_lab.run_research_script",
                domains=["strategy_lab"],
                action_type="run_analysis",
                description=(
                    "Run one explicitly identified immutable Research Script revision and input snapshot only "
                    "when the current user turn explicitly requests execution."
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "script_id": {"type": "string"},
                        "revision_id": {"type": "string"},
                        "input_snapshot_id": {"type": "string"},
                        "source_sha256": {"type": "string", "pattern": "^[a-fA-F0-9]{64}$"},
                        "manifest_sha256": {"type": "string", "pattern": "^[a-fA-F0-9]{64}$"},
                    },
                    "required": [
                        "script_id",
                        "revision_id",
                        "input_snapshot_id",
                        "source_sha256",
                        "manifest_sha256",
                    ],
                    "additionalProperties": False,
                },
                output_schema={"type": "object"},
                read_only=True,
                mutates_local_state=False,
                requires_confirmation=False,
                request_limit=1,
                failure_modes=[
                    "The current user turn does not explicitly request execution.",
                    "Any exact id or hash fails server-side revalidation.",
                    "The configured Script runtime is unavailable or execution fails, times out, or remains incomplete.",
                ],
                permission_policy="automatic",
                provenance_behavior=(
                    "Returns the immutable run identity, typed retained-output summaries, warnings, sources, usage, and the non-durable Strategy Lab/Script materialization target."
                ),
                retry_policy="terminal_idempotent_by_exact_run_identity",
                test_coverage_owner="tests/test_research_script_operator.py",
            ),
            CopilotResearchActionDefinition(
                tool_id="fundamentals.propose_dcf_update",
                domains=["fundamentals"],
                action_type="draft_change",
                description="Draft a local Fundamentals DCF scenario update and return a diff plus confirmation token; does not apply the change.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "ticker": {"type": "string"},
                        "scenario_id": {"type": "string"},
                        "active_scenario_id": {"type": ["string", "null"]},
                        "assumptions": {"type": "object"},
                        "overrides": {"type": "object"},
                        "rationale": {"type": ["string", "null"]},
                    },
                    "required": ["ticker", "scenario_id", "active_scenario_id", "assumptions", "overrides", "rationale"],
                    "additionalProperties": False,
                },
                output_schema={"type": "object"},
                read_only=False,
                mutates_local_state=False,
                requires_confirmation=False,
                request_limit=1,
                failure_modes=[
                    "Selected ticker has no Fundamentals DCF model.",
                    "No valid DCF fields are changed by the draft.",
                ],
                permission_policy="automatic_draft",
                provenance_behavior="Returns a before/after diff, warnings, source ids, and confirmation token without applying local state.",
                retry_policy="retry_safe_until_applied",
                test_coverage_owner="tests/test_copilot.py",
            ),
            CopilotResearchActionDefinition(
                tool_id="fundamentals.apply_dcf_update",
                domains=["fundamentals"],
                action_type="apply_change",
                description="Apply a previously drafted Fundamentals DCF update after confirmation-token validation, saving a rollback snapshot first.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "mutation_id": {"type": "string"},
                        "confirmation_token": {"type": "string"},
                    },
                    "required": ["mutation_id", "confirmation_token"],
                    "additionalProperties": False,
                },
                output_schema={"type": "object"},
                read_only=False,
                mutates_local_state=True,
                requires_confirmation=True,
                request_limit=1,
                failure_modes=[
                    "Confirmation token is missing or does not match.",
                    "Draft mutation has already been applied.",
                    "Underlying Fundamentals DCF model cannot be saved.",
                ],
                permission_policy="confirmation_required",
                provenance_behavior="Applies a confirmed draft and records rollback/snapshot context through Copilot persistence.",
                retry_policy="not_retry_safe_after_success",
                test_coverage_owner="tests/test_copilot.py",
            ),
        ]
        # I5: herramientas de Ideas (dos de lectura y un borrador que el usuario acepta) y su acción de aplicar.
        for definition in copilot_ideas.tool_definitions(self, _CopilotToolDefinition, tuple(self._context_builders)):
            self._tools[definition.name] = definition
        # Macro › Country Compare y Trade Partners: dos lecturas oficiales entre países (2026-12-14).
        for definition in copilot_macro_country_tools.tool_definitions(self, _CopilotToolDefinition):
            self._tools[definition.name] = definition
        self._mutation_action_definitions = [
            *self._mutation_action_definitions,
            copilot_ideas.propose_action_definition(),
            copilot_ideas.apply_action_definition(),
        ]
        self.action_registry = ResearchActionRegistry(self._action_definitions())

    def generate_research_card(self, request: CopilotResearchCardRequest) -> CopilotResearchCardResult:
        started_at = time.perf_counter()
        resolved_domain = self._resolve_domain(request)
        normalized_request, resolution = self._prepare_request(
            replace(request, domain=resolved_domain),
            role=request.role,
        )
        script_workflow_request = self._prompt_requests_script_workflow(
            str(request.prompt or "").lower(),
            request.context,
        )
        script_authority_request = self._prompt_requests_script_authority(
            str(request.prompt or "").lower(),
            request.context,
        )
        if (
            request.role == "research_agent"
            and script_workflow_request
            and script_authority_request
        ):
            result = CopilotResearchCardResult(
                domain="strategy_lab",
                current_tab=request.context.current_tab or "copilot",
                status="incomplete",
                provider=getattr(self.provider, "provider_name", "gamma"),
                model=resolution.model,
                message=(
                    "Research Agent can inspect completed Research Script results, but cannot "
                    "draft, edit, accept, reject, or run scripts. Switch explicitly to "
                    "Research Operator to continue this Script workflow."
                ),
                warnings=[
                    "No Research Script action was exposed or executed for Research Agent."
                ],
            )
            return self._with_run_metadata(
                result,
                resolution=resolution,
                started_at=started_at,
                provider_latency_ms=None,
                known_provider_calls=0,
                known_tool_calls=0,
            )
        builder = self._context_builders.get(resolved_domain)
        if builder is None:
            result = CopilotResearchCardResult(
                domain=resolved_domain,
                current_tab=request.context.current_tab,
                status="error",
                provider=getattr(self.provider, "provider_name", "unknown"),
                message=f"Unsupported copilot domain: {resolved_domain}",
            )
            return self._with_run_metadata(
                result,
                resolution=resolution,
                started_at=started_at,
                provider_latency_ms=None,
                known_provider_calls=0,
            )
        try:
            context = builder(normalized_request)
        except Exception as exc:
            result = CopilotResearchCardResult(
                domain=resolved_domain,
                current_tab=request.context.current_tab,
                status="error",
                provider=getattr(self.provider, "provider_name", "unknown"),
                message=_context_build_error_message(resolved_domain, exc),
            )
            return self._with_run_metadata(
                result,
                resolution=resolution,
                started_at=started_at,
                provider_latency_ms=None,
                known_provider_calls=0,
            )

        tool_specs = [
            tool.to_openai_spec()
            for tool in self._tools.values()
            if resolved_domain in tool.domains
            and not (
                request.role == "research_agent"
                and script_workflow_request
                and not script_authority_request
            )
        ]
        provider_started_at = time.perf_counter()
        provider_call_count = 0
        try:
            if resolution.status not in {"ready", "degraded"}:
                safe_error = self.model_policy.safe_error(
                    category=(
                        resolution.status
                        if resolution.status in {"disabled", "unconfigured", "unavailable", "incompatible_model"}
                        else "incompatible_model"
                    ),
                    model=resolution.model,
                )
                result = CopilotResearchCardResult(
                    domain=resolved_domain,
                    current_tab=context.current_tab,
                    status="unavailable",
                    provider=resolution.provider,
                    model=resolution.model,
                    message=safe_error.message,
                    sources=list(context.sources),
                    warnings=dedupe_warnings([*context.warnings, safe_error.guidance]),
                    safe_provider_error=safe_error,
                )
            else:
                provider_call_count = 1
                result = self.provider.generate_research_card(
                    request=normalized_request,
                    context=context,
                    tool_specs=tool_specs,
                    execute_tool=self._execute_tool,
                )
            provider_latency_ms = (
                int((time.perf_counter() - provider_started_at) * 1000)
                if provider_call_count
                else None
            )
        except Exception as exc:
            provider_latency_ms = int((time.perf_counter() - provider_started_at) * 1000)
            safe_error = self.model_policy.classify_error(
                exc,
                model=resolution.model,
            )
            logger.warning(
                "Copilot provider failed domain=%s diagnostic=%s category=%s",
                resolved_domain,
                safe_error.diagnostic_id,
                safe_error.category,
            )
            result = CopilotResearchCardResult(
                domain=resolved_domain,
                current_tab=context.current_tab,
                status="error",
                provider=getattr(self.provider, "provider_name", "unknown"),
                model=resolution.model,
                message=safe_error.message,
                sources=list(context.sources),
                warnings=dedupe_warnings(
                    [
                        *context.warnings,
                        safe_error.guidance,
                    ]
                ),
                safe_provider_error=safe_error,
            )
        result = self._normalize_result_sources(result)
        result = self._with_run_metadata(
            result,
            resolution=resolution,
            started_at=started_at,
            provider_latency_ms=provider_latency_ms,
            known_provider_calls=provider_call_count,
        )
        return self._persist_result_turn(normalized_request, resolved_domain, context, result)

    def _prepare_request(
        self,
        request: CopilotResearchCardRequest,
        *,
        role: str,
    ) -> tuple[CopilotResearchCardRequest, CopilotModelPolicyResolution]:
        # Un hilo de demo no se continúa con datos reales: se rechaza antes de llamar al
        # modelo, porque la conversación arrastraría su evidencia de demo (GUA-20261105-12).
        if self.store is not None and self.store.session_hidden_in_current_mode(request.user_session_id):
            raise CopilotSessionModeError(DEMO_SESSION_HIDDEN_MESSAGE)
        if self.model_policy.provider is not self.provider:
            # Tests and explicit runtime reconfiguration may replace the
            # provider adapter after service construction. Rebind the single
            # policy authority instead of routing with stale capabilities.
            self.model_policy = CopilotModelPolicy.from_environment(self.provider)
        resolution = self.model_policy.resolve(request, role=role)
        normalized = replace(
            request,
            reasoning_effort=resolution.reasoning_effort or request.reasoning_effort,
            model_resolution=resolution,
        )
        if resolution.provider_storage.effective == "disabled":
            normalized = replace(
                normalized,
                local_continuation=self._local_continuation(normalized.user_session_id),
            )
        return normalized, resolution

    def _local_continuation(
        self,
        session_id: str | None,
        *,
        limit: int = 8,
    ) -> list[CopilotLocalContinuationTurn]:
        if self.store is None or not session_id:
            return []
        turns = self.store.list_turns(session_id)
        continuation: list[CopilotLocalContinuationTurn] = []
        for turn in turns[-max(1, limit):]:
            continuation.append(
                CopilotLocalContinuationTurn(
                    turn_id=turn.turn_id,
                    role=turn.role,
                    prompt=turn.prompt,
                    assistant_result={
                        "domain": turn.result.domain,
                        "status": turn.result.status,
                        "message": turn.result.message,
                        "card": asdict(turn.result.card) if turn.result.card is not None else None,
                        "source_ids": [source.source_id for source in turn.result.sources],
                        "warnings": list(turn.result.warnings),
                        "context_contracts": [
                            contract.to_dict() for contract in turn.result.context_contracts
                        ],
                        "context_budget": dict(turn.result.context_budget),
                    },
                )
            )
        return continuation

    def _with_run_metadata(
        self,
        result: CopilotResearchCardResult,
        *,
        resolution: CopilotModelPolicyResolution,
        started_at: float,
        provider_latency_ms: int | None,
        cancellation_outcome: str | None = None,
        cancellation_boundary: str | None = None,
        known_provider_calls: int | None = 1,
        known_tool_calls: int | None = None,
    ) -> CopilotResearchCardResult:
        safe_error = result.safe_provider_error
        if (
            safe_error is None
            and result.status in {"error", "unavailable"}
            and known_provider_calls not in {None, 0}
        ):
            safe_error = self.model_policy.classify_error(
                result.message,
                run_id=result.response_id,
                model=resolution.model,
                fallback=(
                    resolution.status
                    if resolution.status in {"disabled", "unconfigured", "unavailable", "incompatible_model"}
                    else None
                ),
            )
            result = replace(
                result,
                message=safe_error.message,
                warnings=dedupe_warnings([*result.warnings, safe_error.guidance]),
            )
        usage = result.usage
        usage = replace(
            usage,
            provider_calls=usage.provider_calls if usage.provider_calls is not None else known_provider_calls,
            tool_calls=(
                usage.tool_calls
                if usage.tool_calls is not None
                else known_tool_calls
                if known_tool_calls is not None
                else len(result.tool_traces)
            ),
            raw={},
        )
        observability = CopilotRunObservability(
            selected_profile=resolution.selected_profile,
            resolved_provider=result.provider or resolution.provider,
            resolved_model=result.model or resolution.model,
            model_policy_version=resolution.policy_version,
            routing_reason=resolution.routing_reason,
            reasoning_mode=resolution.reasoning_mode,
            reasoning_effort=resolution.reasoning_effort,
            orchestration_path=resolution.orchestration_path,
            total_latency_ms=int((time.perf_counter() - started_at) * 1000),
            provider_latency_ms=provider_latency_ms,
            cancellation_outcome=cancellation_outcome,
            cancellation_boundary=cancellation_boundary,
            provider_error_category=safe_error.category if safe_error else None,
            diagnostic_id=safe_error.diagnostic_id if safe_error else None,
        )
        return replace(
            result,
            model=result.model or resolution.model,
            model_resolution=resolution,
            usage=usage,
            observability=observability,
            safe_provider_error=safe_error,
        )

    def _persist_result_turn(
        self,
        normalized_request: CopilotResearchCardRequest,
        resolved_domain: str,
        context: CopilotContextBundle,
        result: CopilotResearchCardResult,
        *,
        run_id: str | None = None,
        terminal_status: str | None = None,
        cancellation_outcome: str | None = None,
        run_events: list[CopilotRunEvent] | None = None,
        research_plan: CopilotResearchPlan | None = None,
        operator_plan: CopilotOperatorPlan | None = None,
    ) -> CopilotResearchCardResult:
        if self.store is None:
            return result
        proposals = copilot_ideas.proposals_for_result(self, result, normalized_request.user_session_id, run_id)
        if proposals:
            result = replace(
                result,
                proposals=proposals,
                proposal_ids=list(dict.fromkeys([*result.proposal_ids, *(item.mutation_id for item in proposals)])),
            )
        try:
            self.store.record_turn(
                session_id=normalized_request.user_session_id,
                title=normalized_request.session_title,
                domain=resolved_domain,
                current_tab=context.current_tab,
                workspace_mode=normalized_request.context.workspace_mode,
                prompt=normalized_request.prompt,
                context_fingerprint=(
                    context.context_contract.context_fingerprint
                    if context.context_contract is not None
                    else normalized_request.context_fingerprint
                ),
                context_summary=self._context_summary_for_persistence(context),
                result=result,
                role=normalized_request.role,
                reasoning_effort=normalized_request.reasoning_effort,
                selected_profile=(
                    normalized_request.model_resolution.selected_profile
                    if normalized_request.model_resolution is not None
                    else normalized_request.selected_profile
                ),
                selected_scope_domains=self._selected_scope_domains(normalized_request, resolved_domain),
                request_context={
                    "context": asdict(normalized_request.context),
                    "synthesis": asdict(normalized_request.synthesis) if normalized_request.synthesis else None,
                    "selected_profile": normalized_request.selected_profile,
                },
                requested_provider=normalized_request.requested_provider
                or getattr(self.provider, "provider_name", None),
                requested_model=normalized_request.requested_model,
                run_id=run_id,
                terminal_status=terminal_status,
                cancellation_outcome=cancellation_outcome,
                cancellation_boundary=result.observability.cancellation_boundary,
                usage=result.usage,
                model_resolution=result.model_resolution,
                observability=result.observability,
                safe_provider_error=result.safe_provider_error,
                run_events=run_events,
                research_plan=research_plan,
                operator_plan=operator_plan,
            )
        except Exception:
            logger.exception("Copilot persistence failed for domain %s", resolved_domain)
            result = replace(
                result,
                warnings=dedupe_warnings(
                    [
                        *result.warnings,
                        "Copilot generated a response, but failed to persist this turn locally.",
                    ]
                ),
            )
        return result

    @staticmethod
    def _selected_scope_domains(
        request: CopilotResearchCardRequest,
        resolved_domain: str,
    ) -> list[str]:
        if request.selected_scope_domains:
            return list(dict.fromkeys(request.selected_scope_domains))
        if request.synthesis is not None:
            return list(
                dict.fromkeys(
                    scope.domain for scope in request.synthesis.included_scopes if scope.domain
                )
            )
        return [resolved_domain] if resolved_domain else []

    @staticmethod
    def _run_request_fingerprint(request: CopilotResearchCardRequest, run_kind: str) -> str:
        encoded = json.dumps(
            {"kind": run_kind, "request": asdict(request)},
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")
        return sha256(encoded).hexdigest()

    def _prune_runs_locked(self) -> None:
        now = time.monotonic()
        self._pending_run_cancellations = {
            run_id: created
            for run_id, created in self._pending_run_cancellations.items()
            if now - created <= COPILOT_RUN_RETENTION_SECONDS
        }
        expired = [
            run_id
            for run_id, handle in self._runs.items()
            if handle.terminal and now - handle.updated_monotonic > COPILOT_RUN_RETENTION_SECONDS
        ]
        for run_id in expired:
            self._runs.pop(run_id, None)
        if len(self._runs) <= COPILOT_RUN_REGISTRY_LIMIT:
            return
        completed = sorted(
            (handle for handle in self._runs.values() if handle.terminal),
            key=lambda handle: handle.updated_monotonic,
        )
        for handle in completed[: max(0, len(self._runs) - COPILOT_RUN_REGISTRY_LIMIT)]:
            self._runs.pop(handle.run_id, None)

    def _resolve_run_handle(
        self,
        request: CopilotResearchCardRequest,
        *,
        run_kind: str,
        run_id: str | None,
    ) -> tuple[_CopilotRunHandle, bool]:
        resolved_run_id = (run_id or "").strip() or new_copilot_id("run")
        fingerprint = self._run_request_fingerprint(request, run_kind)
        with self._runs_lock:
            self._prune_runs_locked()
            existing = self._runs.get(resolved_run_id)
            if existing is not None:
                if existing.run_kind != run_kind or existing.request_fingerprint != fingerprint:
                    raise ValueError("Copilot run id is already attached to a different request.")
                return existing, False
            saved = self.run_recovery.get(resolved_run_id) if self.run_recovery else None
            if saved is not None:
                if saved.get("request_fingerprint") != fingerprint:
                    raise ValueError("This persisted run must continue through its approval/recovery action.")
                handle = self._restore_recovery_handle(saved)
                self._runs[resolved_run_id] = handle
                return handle, False
            handle = _CopilotRunHandle(
                run_id=resolved_run_id,
                run_kind=run_kind,
                request_fingerprint=fingerprint,
            )
            if resolved_run_id in self._pending_run_cancellations:
                handle.cancel_event.set()
                self._pending_run_cancellations.pop(resolved_run_id, None)
            self._runs[resolved_run_id] = handle
            return handle, True

    def _append_run_event(
        self,
        handle: _CopilotRunHandle,
        event_type: str,
        data: dict[str, Any] | None = None,
        *,
        result: CopilotResearchCardResult | None = None,
    ) -> CopilotRunEvent | None:
        if event_type not in COPILOT_RUN_EVENT_TYPES:
            unsupported_type = event_type
            event_type = "warning"
            data = {"message": f"Ignored unsupported provider run event type: {unsupported_type}."}
        with handle.condition:
            if handle.terminal:
                return None
            event = CopilotRunEvent(
                run_id=handle.run_id,
                sequence=handle.next_sequence,
                event_type=event_type,
                data=data or {},
                result=result,
            )
            handle.next_sequence += 1
            handle.events.append(event)
            if len(handle.events) > COPILOT_RUN_REPLAY_LIMIT:
                handle.events = handle.events[-COPILOT_RUN_REPLAY_LIMIT:]
            handle.updated_monotonic = time.monotonic()
            if event.is_terminal:
                handle.terminal = True
                handle.status = "done"
            elif event_type == "run.paused":
                handle.status = "awaiting_confirmation"
            elif event_type == "run.created":
                handle.status = "running"
            if self.run_recovery is not None and event_type in {"run.paused", "run.resumed", "completed", "failed", "cancelled"}:
                state = self.run_recovery.get(handle.run_id)
                if state is not None:
                    self.run_recovery.save({**state, "run_events": [asdict(item) for item in handle.events],
                                            "request_fingerprint": handle.request_fingerprint})
            handle.condition.notify_all()
            return event

    @staticmethod
    def _subscribe_run(
        handle: _CopilotRunHandle,
        *,
        after_sequence: int = -1,
    ) -> Iterator[CopilotRunEvent]:
        cursor = max(-1, int(after_sequence))
        while True:
            with handle.condition:
                batch = [event for event in handle.events if event.sequence > cursor]
                terminal = handle.terminal or handle.status == "awaiting_confirmation"
                if not batch and not terminal:
                    handle.condition.wait(timeout=1.0)
                    continue
            for event in batch:
                cursor = event.sequence
                yield event
            if terminal:
                return

    def _restore_recovery_handle(self, state: dict[str, Any]) -> _CopilotRunHandle:
        handle = _CopilotRunHandle(run_id=state["run_id"], run_kind="operator",
                                   request_fingerprint=state.get("request_fingerprint", ""))
        handle.events = [self.store._run_event_from_json(item) for item in state.get("run_events", [])]
        handle.next_sequence = max((event.sequence for event in handle.events), default=-1) + 1
        paused = state["status"] in {"awaiting_confirmation", "resuming"}
        handle.status = "awaiting_confirmation" if paused else "done"
        handle.terminal = not paused
        result = self.store._result_from_json(state["result"])
        if state["status"] == "resuming":
            result = replace(result, status="interrupted", message="Continue the interrupted run from its saved decision.")
        boundary = "run.paused" if paused else "cancelled" if state["status"] == "cancelled" else "failed" if state["status"] in {"error", "recovery_required"} else "completed"
        if not handle.events or state["status"] == "resuming" or handle.events[-1].event_type != boundary:
            handle.events.append(CopilotRunEvent(run_id=state["run_id"], sequence=handle.next_sequence,
                event_type=boundary, result=result))
            handle.next_sequence += 1
        return handle

    def has_run(self, run_id: str) -> bool:
        normalized = (run_id or "").strip()
        with self._runs_lock:
            self._prune_runs_locked()
            return normalized in self._runs or bool(self.run_recovery and self.run_recovery.get(normalized))

    def stream_existing_run_events(
        self,
        run_id: str,
        *,
        after_sequence: int = -1,
    ) -> Iterator[CopilotRunEvent]:
        normalized = (run_id or "").strip()
        with self._runs_lock:
            self._prune_runs_locked()
            handle = self._runs.get(normalized)
        if handle is None and self.run_recovery is not None:
            saved = self.run_recovery.get(normalized)
            if saved is not None:
                handle = self._restore_recovery_handle(saved)
                with self._runs_lock:
                    self._runs[normalized] = handle
        if handle is None:
            raise ValueError(f"Copilot run not found: {normalized}")
        return self._subscribe_run(handle, after_sequence=after_sequence)

    def _cancel_paused_operator(self, state: dict[str, Any]) -> dict[str, Any]:
        with self._approval_lock:
            state = self.run_recovery.get(state["run_id"])
            if state["status"] != "awaiting_confirmation":
                return {"run_id": state["run_id"], "found": True, "cancelled": False, "status": state["status"]}
            mutation = self.store.get_mutation(state["mutation_id"])
            if mutation.status == "pending":
                mutation = self.reject_copilot_mutation(mutation_id=mutation.mutation_id,
                    session_id=state["session_id"], _from_resume=True)
            result = replace(self.store._result_from_json(state["result"]), status="cancelled",
                             message="Operator cancelled at the approval boundary. No change was applied.",
                             observability=CopilotRunObservability(cancellation_outcome="user_cancelled", cancellation_boundary="approval_checkpoint"))
            handle = self._runs.get(state["run_id"]) or self._restore_recovery_handle(state)
            handle.terminal = False
            self._append_run_event(handle, "cancelled", {"reason": "user_cancelled"}, result=result)
            self.run_recovery.save({**state, "status": "cancelled", "decision": "cancel",
                "result": self.store._result_to_json(result), "run_events": [asdict(event) for event in handle.events]})
            self.store.update_run_result(state["session_id"], state["run_id"], result, list(handle.events))
            self.store.sync_mutation_resolution(mutation)
            return {"run_id": state["run_id"], "found": True, "cancelled": True, "status": "cancelled"}

    def cancel_run(self, run_id: str) -> dict[str, Any]:
        """Request cancellation, including before the stream creates its run."""
        normalized = (run_id or "").strip()
        if not normalized:
            return {"run_id": normalized, "found": False, "cancelled": False, "status": "invalid"}
        saved = self.run_recovery.get(normalized) if self.run_recovery else None
        with self._runs_lock:
            self._prune_runs_locked()
            handle = self._runs.get(normalized)
        if saved is not None and saved["status"] == "awaiting_confirmation" and (handle is None or handle.status != "running"):
            return self._cancel_paused_operator(saved)
        with self._runs_lock:
            if handle is None:
                self._pending_run_cancellations[normalized] = time.monotonic()
                return {"run_id": normalized, "found": False, "cancelled": True, "status": "pending"}
        with handle.condition:
            if handle.terminal:
                return {"run_id": normalized, "found": True, "cancelled": False, "status": handle.status}
            handle.cancel_event.set()
            handle.condition.notify_all()
            return {"run_id": normalized, "found": True, "cancelled": True, "status": handle.status}

    def stream_research_card_events(
        self,
        request: CopilotResearchCardRequest,
        *,
        run_id: str | None = None,
        after_sequence: int = -1,
        timeout_seconds: float | None = None,
    ) -> Iterator[CopilotRunEvent]:
        """Create or resume one server-owned Agent run and replay from a cursor."""
        resolved_domain = self._resolve_domain(request)
        normalized_request, resolution = self._prepare_request(
            replace(request, domain=resolved_domain),
            role=request.role,
        )
        provider_name = getattr(self.provider, "provider_name", "unknown")
        handle, created = self._resolve_run_handle(
            normalized_request,
            run_kind="agent",
            run_id=run_id,
        )
        if created:
            self._append_run_event(
                handle,
                "run.created",
                {
                    "domain": resolved_domain,
                    "provider": resolution.provider or provider_name,
                    "model": resolution.model,
                    "selected_profile": resolution.selected_profile,
                    "resolved_profile": resolution.resolved_profile,
                    "model_policy_version": resolution.policy_version,
                    "routing_reason": resolution.routing_reason,
                    "reasoning_mode": resolution.reasoning_mode,
                    "reasoning_effort": resolution.reasoning_effort,
                    "orchestration_path": resolution.orchestration_path,
                    "provider_storage": asdict(resolution.provider_storage),
                    "provider_streaming": hasattr(self.provider, "stream_research_card"),
                    "run_kind": "agent",
                },
            )
            worker = threading.Thread(
                target=self._run_worker_guarded,
                kwargs={
                    "target": self._execute_agent_run,
                    "handle": handle,
                    "request": normalized_request,
                    "timeout_seconds": timeout_seconds,
                },
                daemon=True,
                name=f"copilot-agent-{handle.run_id}",
            )
            worker.start()
        return self._subscribe_run(handle, after_sequence=after_sequence)

    def _run_worker_guarded(
        self,
        *,
        target: Callable[..., None],
        handle: _CopilotRunHandle,
        request: CopilotResearchCardRequest,
        timeout_seconds: float | None,
    ) -> None:
        """Run a Copilot worker and end the run if the worker dies.

        The run handlers finalize every outcome they expect. An unexpected
        exception used to end the thread silently, so the client kept a
        "running" run until it gave up (GUA-20261105-1). The guard appends a
        failed terminal event instead; it is a no-op once the run is terminal.
        """
        try:
            target(handle=handle, request=request, timeout_seconds=timeout_seconds)
        except Exception as exc:  # last resort: never leave a run without a terminal event
            logger.exception("Copilot %s run %s stopped on an unexpected error", handle.run_kind, handle.run_id)
            message = f"The run stopped on an unexpected error ({type(exc).__name__}: {exc})."
            result = CopilotResearchCardResult(
                domain=request.domain,
                current_tab=request.context.current_tab,
                status="error",
                provider=getattr(self.provider, "provider_name", "unknown"),
                message=message,
            )
            self._append_run_event(handle, "failed", {"message": message}, result=result)

    def _execute_agent_run(
        self,
        *,
        handle: _CopilotRunHandle,
        request: CopilotResearchCardRequest,
        timeout_seconds: float | None,
    ) -> None:
        started_at = time.perf_counter()
        resolved_domain = request.domain
        provider_name = getattr(self.provider, "provider_name", "unknown")
        resolution = request.model_resolution or self.model_policy.resolve(request, role=request.role)
        deadline = time.monotonic() + (timeout_seconds or DEFAULT_COPILOT_RUN_TIMEOUT_SECONDS)
        provider_latency_ms: int | None = None
        provider_call_started = False

        def timed_out() -> bool:
            return time.monotonic() > deadline

        def should_cancel() -> bool:
            return handle.cancel_event.is_set() or timed_out()

        context = CopilotContextBundle(
            domain=resolved_domain,
            current_tab=request.context.current_tab,
            summary_data={},
        )

        def finalize(result: CopilotResearchCardResult) -> CopilotResearchCardResult:
            with handle.condition:
                if handle.finalized:
                    terminal = next((event.result for event in reversed(handle.events) if event.is_terminal), None)
                    return terminal or result
                handle.finalized = True
            normalized = self._normalize_result_sources(result)
            cancellation_outcome = (
                "timeout"
                if normalized.status in {"cancelled", "timeout"}
                and "timed out" in str(normalized.message or "").lower()
                else "user_cancelled"
                if normalized.status in {"cancelled", "timeout"}
                else None
            )
            normalized = self._with_run_metadata(
                normalized,
                resolution=resolution,
                started_at=started_at,
                provider_latency_ms=provider_latency_ms,
                cancellation_outcome=cancellation_outcome,
                cancellation_boundary=(
                    "provider_stream"
                    if cancellation_outcome and provider_call_started
                    else "before_provider_call"
                    if cancellation_outcome
                    else None
                ),
                known_provider_calls=1 if provider_call_started else 0,
            )
            terminal_event_type = (
                "cancelled"
                if normalized.status in {"cancelled", "timeout"}
                else "failed"
                if normalized.status in {"error", "unavailable"}
                else "completed"
            )
            persisted_events = [
                *handle.events,
                CopilotRunEvent(
                    run_id=handle.run_id,
                    sequence=handle.next_sequence,
                    event_type=terminal_event_type,
                    data={"status": normalized.status},
                ),
            ]
            normalized = self._persist_result_turn(
                request,
                resolved_domain,
                context,
                normalized,
                run_id=handle.run_id,
                terminal_status=normalized.status,
                cancellation_outcome=cancellation_outcome,
                run_events=persisted_events,
            )
            return normalized

        def cancelled(reason: str) -> None:
            result = finalize(self._cancelled_result(resolved_domain, context, reason))
            self._append_run_event(handle, "cancelled", {"reason": reason}, result=result)

        if should_cancel():
            cancelled("timeout" if timed_out() and not handle.cancel_event.is_set() else "user_cancelled")
            return

        builder = self._context_builders.get(resolved_domain)
        if builder is None:
            message = f"Unsupported copilot domain: {resolved_domain}"
            result = finalize(CopilotResearchCardResult(
                domain=resolved_domain,
                current_tab=request.context.current_tab,
                status="error",
                provider=provider_name,
                message=message,
            ))
            self._append_run_event(handle, "failed", {"message": message}, result=result)
            return

        try:
            context = builder(request)
        except Exception as exc:
            # Any failure while assembling the context ends the run. Only
            # ValueError was caught, so a provider error (Polymarket's Data API
            # 410) killed this thread and left the run "running" with no
            # terminal event (GUA-20261105-1).
            message = _context_build_error_message(resolved_domain, exc)
            result = finalize(CopilotResearchCardResult(
                domain=resolved_domain,
                current_tab=request.context.current_tab,
                status="error",
                provider=provider_name,
                message=message,
            ))
            self._append_run_event(handle, "failed", {"message": message}, result=result)
            return

        if resolution.status not in {"ready", "degraded"}:
            safe_error = self.model_policy.safe_error(
                category=(
                    resolution.status
                    if resolution.status in {"disabled", "unconfigured", "unavailable", "incompatible_model"}
                    else "incompatible_model"
                ),
                run_id=handle.run_id,
                model=resolution.model,
            )
            result = finalize(
                CopilotResearchCardResult(
                    domain=resolved_domain,
                    current_tab=context.current_tab,
                    status="unavailable",
                    provider=resolution.provider,
                    model=resolution.model,
                    message=safe_error.message,
                    sources=list(context.sources),
                    warnings=dedupe_warnings([*context.warnings, safe_error.guidance]),
                    safe_provider_error=safe_error,
                )
            )
            self._append_run_event(
                handle,
                "failed",
                {
                    "message": safe_error.message,
                    "diagnostic_id": safe_error.diagnostic_id,
                    "category": safe_error.category,
                },
                result=result,
            )
            return

        if should_cancel():
            cancelled("timeout" if timed_out() and not handle.cancel_event.is_set() else "user_cancelled")
            return

        tool_specs = [
            tool.to_openai_spec()
            for tool in self._tools.values()
            if resolved_domain in tool.domains
        ]
        event_queue: queue.Queue[tuple[str, Any]] = queue.Queue()

        def provider_worker() -> None:
            nonlocal provider_call_started
            provider_call_started = True
            provider_started_at = time.perf_counter()
            try:
                if hasattr(self.provider, "stream_research_card"):
                    provider_result = self.provider.stream_research_card(
                        request=request,
                        context=context,
                        tool_specs=tool_specs,
                        execute_tool=self._execute_tool,
                        emit=lambda etype, data: event_queue.put(("event", (etype, dict(data)))),
                        should_cancel=should_cancel,
                    )
                else:
                    provider_result = self.provider.generate_research_card(
                        request=request,
                        context=context,
                        tool_specs=tool_specs,
                        execute_tool=self._execute_tool,
                    )
                event_queue.put(
                    (
                        "final",
                        (
                            provider_result,
                            int((time.perf_counter() - provider_started_at) * 1000),
                        ),
                    )
                )
            except CopilotRunCancelled as exc:
                event_queue.put(
                    (
                        "cancelled",
                        (exc.reason, int((time.perf_counter() - provider_started_at) * 1000)),
                    )
                )
            except Exception as exc:  # pragma: no cover - defensive transport guard
                event_queue.put(
                    (
                        "error",
                        (exc, int((time.perf_counter() - provider_started_at) * 1000)),
                    )
                )

        thread = threading.Thread(target=provider_worker, daemon=True, name=f"copilot-provider-{handle.run_id}")
        thread.start()

        while True:
            try:
                kind, payload = event_queue.get(timeout=0.2)
            except queue.Empty:
                if should_cancel():
                    reason = "timeout" if timed_out() and not handle.cancel_event.is_set() else "user_cancelled"
                    handle.cancel_event.set()
                    cancelled(reason)
                    return
                continue

            if kind == "event":
                etype, data = payload
                self._append_run_event(handle, etype, data)
                continue
            if kind == "final":
                provider_result, provider_latency_ms = payload
                if should_cancel():
                    cancelled("timeout" if timed_out() and not handle.cancel_event.is_set() else "user_cancelled")
                    return
                result = finalize(provider_result)
                if result.status == "refused":
                    self._append_run_event(handle, "refusal", {"message": result.message or "Request refused."})
                elif result.status == "incomplete":
                    self._append_run_event(handle, "incomplete", {"reason": result.message or "incomplete"})
                elif result.status in {"error", "unavailable"}:
                    self._append_run_event(
                        handle,
                        "provider.error",
                        {"message": result.message or "Copilot provider failed.", "provider": result.provider},
                    )
                    self._append_run_event(handle, "failed", {"message": result.message or "Copilot failed."}, result=result)
                    return
                self._append_run_event(handle, "completed", {"status": result.status}, result=result)
                return
            if kind == "cancelled":
                reason_payload, provider_latency_ms = payload
                reason = str(reason_payload or "cancelled")
                if timed_out() and not handle.cancel_event.is_set():
                    reason = "timeout"
                cancelled(reason)
                return
            if kind == "error":
                error, provider_latency_ms = payload
                safe_error = self.model_policy.classify_error(
                    error,
                    run_id=handle.run_id,
                    model=resolution.model,
                )
                message = safe_error.message
                self._append_run_event(
                    handle,
                    "provider.error",
                    {
                        "message": message,
                        "provider": provider_name,
                        "category": safe_error.category,
                        "diagnostic_id": safe_error.diagnostic_id,
                    },
                )
                result = finalize(CopilotResearchCardResult(
                    domain=resolved_domain,
                    current_tab=context.current_tab,
                    status="error",
                    provider=provider_name,
                    model=resolution.model,
                    message=message,
                    sources=list(context.sources),
                    warnings=dedupe_warnings([
                        *context.warnings,
                        safe_error.guidance,
                    ]),
                    safe_provider_error=safe_error,
                ))
                self._append_run_event(handle, "failed", {"message": message}, result=result)
                return

    def _cancelled_result(
        self,
        domain: str,
        context: CopilotContextBundle,
        reason: str,
    ) -> CopilotResearchCardResult:
        message = (
            "Copilot run timed out before completing."
            if reason == "timeout"
            else "Copilot run was cancelled before completing."
        )
        return CopilotResearchCardResult(
            domain=domain,
            current_tab=context.current_tab,
            status="timeout" if reason == "timeout" else "cancelled",
            provider=getattr(self.provider, "provider_name", "unknown"),
            message=message,
            sources=list(context.sources),
            warnings=dedupe_warnings([*context.warnings, message]),
        )

    def stream_research_operator_events(
        self,
        request: CopilotResearchCardRequest,
        *,
        run_id: str | None = None,
        after_sequence: int = -1,
        timeout_seconds: float | None = None,
    ) -> Iterator[CopilotRunEvent]:
        """Create or resume a server-owned Research Operator run."""
        normalized_request, resolution = self._prepare_request(
            replace(request, role="research_operator"),
            role="research_operator",
        )
        handle, created = self._resolve_run_handle(
            normalized_request,
            run_kind="operator",
            run_id=run_id,
        )
        if created:
            self._append_run_event(
                handle,
                "run.created",
                {
                    "domain": normalized_request.domain,
                    "provider": resolution.provider,
                    "model": resolution.model,
                    "selected_profile": resolution.selected_profile,
                    "resolved_profile": resolution.resolved_profile,
                    "model_policy_version": resolution.policy_version,
                    "routing_reason": resolution.routing_reason,
                    "reasoning_mode": resolution.reasoning_mode,
                    "reasoning_effort": resolution.reasoning_effort,
                    "orchestrator": resolution.orchestration_path,
                    "provider_storage": asdict(resolution.provider_storage),
                    "run_kind": "operator",
                },
            )
            worker = threading.Thread(
                target=self._run_worker_guarded,
                kwargs={
                    "target": self._execute_operator_run,
                    "handle": handle,
                    "request": normalized_request,
                    "timeout_seconds": timeout_seconds,
                },
                daemon=True,
                name=f"copilot-operator-{handle.run_id}",
            )
            worker.start()
        return self._subscribe_run(handle, after_sequence=after_sequence)

    def _execute_operator_run(
        self,
        *,
        handle: _CopilotRunHandle,
        request: CopilotResearchCardRequest,
        timeout_seconds: float | None,
    ) -> None:
        deadline = time.monotonic() + (timeout_seconds or DEFAULT_COPILOT_RUN_TIMEOUT_SECONDS)

        def timed_out() -> bool:
            return time.monotonic() > deadline

        def should_cancel() -> bool:
            return handle.cancel_event.is_set() or timed_out()

        def emit_operator_event(event: CopilotOperatorProgressEvent) -> None:
            data: dict[str, Any] = {
                "operator_event_type": event.event_type,
                "event_id": event.event_id,
                "step_id": event.step_id,
                "tool_name": event.tool_id,
                "title": event.title,
                "message": event.message,
                "summary": event.message,
                "payload": event.payload,
                "source_ids": list(event.source_ids),
                "warnings": list(event.warnings),
            }
            mapped_type = {
                "plan": "plan",
                "step-start": "tool.call",
                "tool-result": "tool.result",
                "warning": "warning",
                "provider-progress": "provider.progress",
                "confirmation-needed": "confirmation.needed",
                "artifact-created": "artifact.created",
                "final-report": "report",
            }.get(event.event_type, "warning")
            self._append_run_event(handle, mapped_type, data)

        if should_cancel():
            result = CopilotResearchCardResult(
                domain="synthesis",
                current_tab=request.context.current_tab or "copilot",
                status="timeout" if timed_out() and not handle.cancel_event.is_set() else "cancelled",
                provider="gamma_operator_executor",
                model="gamma-operator-executor-v1",
                message="Research Operator stopped before its first safe step.",
                warnings=["Research Operator stopped before its first safe step."],
            )
            result = self._persist_operator_execution_result(request, None, result)
            with handle.condition:
                handle.finalized = True
            self._append_run_event(
                handle,
                "cancelled",
                {"reason": "timeout" if result.status == "timeout" else "user_cancelled"},
                result=result,
            )
            return

        try:
            result = self.execute_research_operator_plan(
                request,
                run_id=handle.run_id,
                emit_event=emit_operator_event,
                should_cancel=should_cancel,
            )
        except Exception as exc:  # pragma: no cover - defensive orchestration guard
            logger.exception("Copilot Operator run failed")
            message = f"Research Operator failed: {exc}"
            self._append_run_event(
                handle,
                "provider.error",
                {"message": message, "provider": "gamma_operator_executor"},
            )
            result = CopilotResearchCardResult(
                domain="synthesis",
                current_tab=request.context.current_tab or "copilot",
                status="error",
                provider="gamma_operator_executor",
                model="gamma-operator-executor-v1",
                message=message,
                warnings=[message],
            )
            result = self._persist_operator_execution_result(request, None, result)

        with handle.condition:
            handle.finalized = True
        if result.status == "awaiting_confirmation":
            self._append_run_event(handle, "run.paused", {"status": result.status}, result=result)
            return
        if result.status in {"cancelled", "timeout"}:
            self._append_run_event(
                handle,
                "cancelled",
                {"reason": "timeout" if result.status == "timeout" else "user_cancelled"},
                result=result,
            )
        elif result.status in {"error", "unavailable"}:
            self._append_run_event(handle, "failed", {"message": result.message or "Operator failed."}, result=result)
        else:
            self._append_run_event(handle, "completed", {"status": result.status}, result=result)

    def _prepare_operator_entity_preflight(
        self,
        request: CopilotResearchCardRequest,
        *,
        allow_model_proposal: bool,
    ) -> _CopilotEntityPreflight:
        prompt = str(request.prompt or "").strip()
        proposal: CopilotEquityEntityProposal | None = None
        warnings: list[str] = []
        usage = CopilotUsageRecord(provider_calls=0, tool_calls=0)
        # These workflows own their input identities; choosing a single SEC
        # issuer here would reject valid baskets or misread strategy labels.
        if (
            self._prompt_requests_script_workflow(prompt.lower(), request.context)
            # La idea abierta en Ideas ya fija sus instrumentos (sus patas): "Review this idea"
            # no nombra un emisor, y buscarlo en la SEC ofrecía emisores llamados "Idea"
            # (GUA-20261124-9, ejecución en vivo del 2026-11-24).
            or self._prompt_refers_to_open_idea(prompt, request)
            # "US–China goods trade" nombra economías, no emisores: la búsqueda SEC ofrecía
            # emisores llamados "China..." para una pregunta de comercio exterior.
            or copilot_macro_country_tools.prompt_requests_cross_country_research(prompt)
            or self._working_evidence_intent(prompt)
            or self._prompt_requests_prediction_comparison(prompt)
            or self._prompt_requests_research_basket(prompt)
            or self._prompt_requests_hypothetical_portfolio(prompt)
            or self._prompt_requests_strategy_lab_portfolio(prompt, request.context)
            or (
                request.context.current_tab == "strategy_lab"
                and request.context.strategy_lab_state
                and re.search(r"\b(?:imported|backtest|composition|comparison)\b", prompt.lower())
                and not re.search(r"\b(?:company|dcf|fundamentals?|valuation)\b", prompt.lower())
            )
        ):
            return _CopilotEntityPreflight(
                request=replace(request, entity_resolution=None),
                resolution=None,
                usage=usage,
            )
        has_explicit_ticker = bool(extract_explicit_equity_tickers(prompt))
        should_propose = (
            allow_model_proposal
            and not request.context.fundamentals_ticker
            and not has_explicit_ticker
            and should_attempt_equity_resolution(prompt)
        )
        proposer = getattr(self.provider, "propose_equity_entity", None)
        if should_propose and callable(proposer):
            try:
                candidate = proposer(request=request)
                if isinstance(candidate, CopilotEquityEntityProposal):
                    proposal = candidate
                    usage = candidate.usage
                else:
                    warnings.append(
                        "The model entity proposal had an unsupported shape; Gamma ignored it."
                    )
            except RuntimeError:
                warnings.append(
                    "Model-assisted company-name resolution was unavailable; Gamma used SEC name search only."
                )
            except Exception:  # pragma: no cover - defensive provider boundary
                logger.exception("Copilot entity proposal failed")
                warnings.append(
                    "Model-assisted company-name resolution failed; Gamma used SEC name search only."
                )

        entity_resolution = resolve_equity_entity(
            prompt=prompt,
            context_ticker=request.context.fundamentals_ticker,
            search_companies=self.fundamentals_service.search_companies,
            proposal=proposal,
            extra_warnings=warnings,
        )
        if entity_resolution is not None and entity_resolution.status == "resolved":
            resolved = entity_resolution.resolved
            if resolved is not None and resolved.kind == "ticker":
                request = replace(
                    request,
                    context=replace(
                        request.context,
                        fundamentals_ticker=resolved.id,
                    ),
                )
        request = replace(request, entity_resolution=entity_resolution)
        return _CopilotEntityPreflight(
            request=request,
            resolution=entity_resolution,
            usage=usage,
        )

    @staticmethod
    def _merge_usage_records(
        first: CopilotUsageRecord,
        second: CopilotUsageRecord,
    ) -> CopilotUsageRecord:
        def merged(field_name: str) -> int | None:
            left = getattr(first, field_name)
            right = getattr(second, field_name)
            if left is None and right is None:
                return None
            return int(left or 0) + int(right or 0)

        return CopilotUsageRecord(
            input_tokens=merged("input_tokens"),
            output_tokens=merged("output_tokens"),
            reasoning_tokens=merged("reasoning_tokens"),
            total_tokens=merged("total_tokens"),
            cache_read_tokens=merged("cache_read_tokens"),
            cache_write_tokens=merged("cache_write_tokens"),
            provider_calls=merged("provider_calls"),
            tool_calls=merged("tool_calls"),
        )

    def plan_research(self, request: CopilotResearchCardRequest) -> CopilotResearchPlan:
        if request.entity_resolution is None:
            preflight = self._prepare_operator_entity_preflight(
                request,
                allow_model_proposal=False,
            )
            request = preflight.request
        entity_resolution = request.entity_resolution
        prompt = str(request.prompt or "").strip()
        normalized_prompt = prompt.lower()
        if entity_resolution is not None and entity_resolution.status in {"ambiguous", "not_found"}:
            candidate_entities = [
                CopilotResearchPlanEntity(
                    kind="ticker_candidate",
                    id=candidate.id,
                    label=candidate.label,
                    confidence=candidate.confidence,
                )
                for candidate in entity_resolution.candidates
            ]
            return CopilotResearchPlan(
                intent="entity_disambiguation",
                target_entities=candidate_entities,
                entity_resolution=entity_resolution,
                depth_profile=self._infer_depth_profile(normalized_prompt),
                domain_plan=[],
                domain_decisions=[],
                max_tool_calls=0,
                max_provider_calls=0,
                max_elapsed_ms=0,
                requires_confirmation=True,
                expected_artifacts=["entity_resolution"],
                warnings=dedupe_warnings(entity_resolution.warnings),
                transformation_note=(
                    "Company identity preflight stopped before tool execution because "
                    "Gamma could not validate one canonical SEC ticker."
                ),
            )
        target_entities = self._extract_plan_entities(prompt, request.context)
        if entity_resolution is not None and entity_resolution.resolved is not None:
            resolved = entity_resolution.resolved
            target_entities = [
                entity
                for entity in target_entities
                if not (entity.kind == "ticker" and entity.id == resolved.id)
            ]
            target_entities.insert(
                0,
                CopilotResearchPlanEntity(
                    kind="ticker",
                    id=resolved.id,
                    label=resolved.label,
                    confidence=resolved.confidence,
                ),
            )
        if copilot_macro_country_tools.prompt_requests_cross_country_research(prompt):
            # En una pregunta entre países, "US", "EU" o "UK" en mayúsculas son economías, no
            # tickers: el detector heurístico los tomaba como emisores y el plan pasaba a empresa.
            target_entities = [
                entity for entity in target_entities
                if not (entity.kind == "ticker"
                        and str(entity.id).upper() in copilot_macro_country_tools.COUNTRY_CODE_TOKENS
                        and (entity_resolution is None or entity_resolution.resolved is None
                             or entity_resolution.resolved.id != entity.id))
            ]
        depth_profile = self._infer_depth_profile(normalized_prompt)
        intent = self._infer_plan_intent(normalized_prompt, target_entities, request.context, raw_prompt=prompt)
        domain_plan = self._build_domain_plan(
            intent=intent,
            prompt=normalized_prompt,
            depth_profile=depth_profile,
            target_entities=target_entities,
            request=request,
        )
        budget = self._execution_budget_for_depth(depth_profile)
        if (callable(getattr(self.provider, "stream_research_operator", None))
                and not self._prompt_requests_dcf_mutation(normalized_prompt)
                and len(domain_plan) > 1):
            # A real multi-domain observation loop includes provider latency;
            # the deterministic preview's 12-second guard is insufficient.
            budget = replace(budget, max_elapsed_ms=max(budget.max_elapsed_ms, 90_000))
        if intent in {"macro_series_analysis", "crypto_token_analysis", "retained_analysis_research"}:
            budget = replace(budget, max_elapsed_ms=max(budget.max_elapsed_ms, 60_000))
        if (callable(getattr(self.provider, "stream_research_operator", None))
                and any(item.domain == "iv" for item in domain_plan)):
            # TWS chain qualification/subscriptions and model continuation are
            # asynchronous; the preview guard cannot certify unloaded Options.
            budget = replace(budget, max_elapsed_ms=max(budget.max_elapsed_ms, 90_000))
        if (intent == "single_company_research"
                and re.search(r"\b(?:fair\s+value|valuation|dcf)\b", normalized_prompt)
                ):
            # Filing acquisition and valuation need more than the generic
            # single-surface guard, including a model observation/continuation.
            budget = replace(budget, max_elapsed_ms=max(budget.max_elapsed_ms, 90_000))
        if (
            intent == "hypothetical_portfolio_comparison"
            and self._prompt_requests_risk_scenario(normalized_prompt)
        ):
            # This representative workflow needs two app-native analytics plus
            # observation-driven model continuation. Keep it bounded, but do
            # not let the generic single-surface guard expire between the
            # portfolio comparison and the Risk scenario.
            budget = replace(budget, max_elapsed_ms=max(budget.max_elapsed_ms, 60_000))
        if intent == "research_script_workflow":
            if callable(getattr(self.provider, "stream_research_operator", None)):
                # Script en vivo: el runtime aislado admite hasta 120 s por ejecución, más los
                # turnos del modelo; el guard genérico de 12 s no certifica ninguna ejecución real.
                budget = replace(budget, max_elapsed_ms=max(budget.max_elapsed_ms, 180_000))
            if script_acquisition_authorized(normalized_prompt):
                # Adquisición autorizada explícitamente: hasta dos datasets (discover + inspect).
                budget = replace(budget, max_provider_calls=max(budget.max_provider_calls, 4))
        domain_decisions = self._build_domain_decisions(
            intent=intent,
            domain_plan=domain_plan,
            request=request,
        )
        warnings = self._plan_warnings(prompt, domain_plan)
        if entity_resolution is not None:
            warnings = dedupe_warnings([*warnings, *entity_resolution.warnings])
        expected_artifacts = ["session_trace"]
        if depth_profile in {"standard", "deep"} or intent != "active_context_research":
            expected_artifacts.append("research_memo")
        if depth_profile == "deep":
            expected_artifacts.append("report_outline")

        return CopilotResearchPlan(
            intent=intent,
            target_entities=target_entities,
            entity_resolution=entity_resolution,
            depth_profile=depth_profile,
            domain_plan=domain_plan,
            domain_decisions=domain_decisions,
            max_tool_calls=budget.max_tool_calls,
            max_provider_calls=budget.max_provider_calls,
            max_elapsed_ms=budget.max_elapsed_ms,
            requires_confirmation=False,
            expected_artifacts=expected_artifacts,
            warnings=warnings,
            transformation_note=(
                "Gamma planner with typed company identity preflight; no analytical tools were executed."
                if entity_resolution is not None
                else "Deterministic planner-only Copilot V2 prototype; no tools were executed."
            ),
        )

    def plan_research_operator(self, request: CopilotResearchCardRequest) -> CopilotOperatorPlan:
        research_plan = self.plan_research(request)
        steps: list[CopilotOperatorPlanStep] = []
        checkpoints: list[CopilotOperatorConfirmationCheckpoint] = []
        warnings = list(research_plan.warnings)
        prompt = str(request.prompt or "").strip().lower()
        blocked_script_authority = (
            research_plan.intent == "research_script_workflow"
            and self._prompt_requests_forbidden_script_authority(prompt)
        )
        if blocked_script_authority:
            warnings.append(
                "Gamma refused the Script workflow because the current turn requests forbidden "
                "broker, order, account, wallet, secret, localhost, shell, package, or network authority."
            )

        step_index = 1
        for domain_item in research_plan.domain_plan:
            if blocked_script_authority and domain_item.domain == "strategy_lab":
                continue
            if not domain_item.planned_tools:
                warnings.append(
                    f"No registered Research Operator tools are available for {domain_item.domain} yet."
                )
                continue
            for tool_id in domain_item.planned_tools:
                definition = self.action_registry.get(tool_id)
                if definition is None:
                    warnings.append(f"Planned tool is not registered in the Research Action Registry: {tool_id}.")
                    continue
                steps.append(
                    self._operator_step_from_action(
                        definition=definition,
                        domain_item=domain_item,
                        order=step_index,
                    )
                )
                step_index += 1

        if self._prompt_requests_dcf_mutation(prompt):
            draft_definition = self.action_registry.get("fundamentals.propose_dcf_update")
            apply_definition = self.action_registry.get("fundamentals.apply_dcf_update")
            ticker = self._first_entity_id(research_plan.target_entities, "ticker")
            if ticker is None:
                warnings.append("DCF mutation planning needs a target ticker before a draft can be generated.")
            if draft_definition is not None:
                draft_step = self._operator_step_from_action(
                    definition=draft_definition,
                    domain_item=CopilotResearchPlanDomain(
                        domain="fundamentals",
                        depth="medium",
                        reason="The prompt asks the Research Operator to draft a local DCF research-state change.",
                        action_type="draft_change",
                        planned_tools=[draft_definition.tool_id],
                        required_context=["fundamentals_ticker", "dcf_model"],
                        estimated_tool_calls=1,
                        estimated_provider_calls=0,
                        estimated_latency_ms=900,
                    ),
                    order=step_index,
                    title=f"Draft DCF update{f' for {ticker}' if ticker else ''}",
                    expected_artifacts=["draft_mutation", "rendered_diff", "confirmation_token"],
                    stop_conditions=[
                        "No selected Fundamentals ticker.",
                        "No existing local DCF model for the ticker.",
                        "Draft does not change supported DCF fields.",
                    ],
                )
                # The requested draft is the primary action. Put it before broad
                # read-only research so the confirmation boundary cannot be
                # starved by the automatic tool-call budget.
                steps.insert(0, draft_step)
                step_index += 1
                if apply_definition is not None:
                    checkpoints.append(
                        CopilotOperatorConfirmationCheckpoint(
                            checkpoint_id="checkpoint_dcf_apply",
                            after_step_id=draft_step.step_id,
                            reason="Applying a DCF update mutates durable local Fundamentals research state.",
                            required_for_tool_ids=[apply_definition.tool_id],
                        )
                    )

        if steps:
            step_id_remap: dict[str, str] = {}
            renumbered_steps: list[CopilotOperatorPlanStep] = []
            for order, step in enumerate(steps, start=1):
                new_step_id = (
                    f"step_{order:02d}_"
                    f"{self._safe_source_id(step.tool_id or step.step_id).lower()}"
                )
                step_id_remap[step.step_id] = new_step_id
                renumbered_steps.append(
                    replace(step, order=order, step_id=new_step_id)
                )
            steps = renumbered_steps
            checkpoints = [
                replace(
                    checkpoint,
                    after_step_id=step_id_remap.get(
                        checkpoint.after_step_id,
                        checkpoint.after_step_id,
                    ),
                )
                for checkpoint in checkpoints
            ]

        expected_artifacts = ["operator_trace", "operator_report", *research_plan.expected_artifacts]
        if checkpoints:
            expected_artifacts.append("confirmation_checkpoint")
        return CopilotOperatorPlan(
            intent=research_plan.intent,
            target_entities=research_plan.target_entities,
            depth_profile=research_plan.depth_profile,
            research_plan=research_plan,
            steps=steps,
            confirmation_checkpoints=checkpoints,
            max_tool_calls=research_plan.max_tool_calls,
            max_provider_calls=research_plan.max_provider_calls,
            max_elapsed_ms=research_plan.max_elapsed_ms,
            requires_confirmation=bool(checkpoints) or research_plan.requires_confirmation,
            expected_artifacts=dedupe_warnings(expected_artifacts),
            warnings=dedupe_warnings(warnings),
        )

    def list_research_action_definitions(self) -> list[CopilotResearchActionDefinition]:
        return self.action_registry.list_definitions()

    def _action_definitions(self) -> list[CopilotResearchActionDefinition]:
        return [
            *[definition.to_action_definition() for definition in self._tools.values()],
            *self._mutation_action_definitions,
        ]

    def propose_fundamentals_dcf_update(
        self,
        *,
        ticker: str,
        scenario_id: str = "base",
        active_scenario_id: str | None = None,
        assumptions: dict[str, Any] | None = None,
        overrides: dict[str, list[float | None]] | None = None,
        rationale: str | None = None,
        session_id: str | None = None,
        workflow_id: str | None = None,
        run_id: str | None = None,
        checkpoint_id: str | None = None,
        context_fingerprint: str | None = None,
    ) -> CopilotDraftMutation:
        if self.store is None:
            raise ValueError("Copilot mutation proposals require local Copilot persistence.")
        self.action_registry.authorize_draft("fundamentals.propose_dcf_update")
        normalized_ticker = str(ticker or "").strip().upper()
        normalized_scenario = str(scenario_id or "base").strip().lower()
        if not normalized_ticker:
            raise ValueError("ticker is required.")
        current_model = self.fundamentals_service.get_dcf_model(normalized_ticker)
        if current_model is None:
            raise ValueError(f"Fundamentals DCF model not found: {normalized_ticker}")
        current_payload = self._dcf_payload_from_model(current_model)
        proposed_payload = self._apply_dcf_mutation_payload(
            current_payload,
            scenario_id=normalized_scenario,
            active_scenario_id=active_scenario_id,
            assumptions=assumptions or {},
            overrides=overrides or {},
        )
        proposed_model = self.fundamentals_service.preview_dcf_model(normalized_ticker, proposed_payload)
        if proposed_model is None:
            raise ValueError(f"Fundamentals DCF model could not be previewed: {normalized_ticker}")

        diff = self._build_dcf_mutation_diff(
            current_model,
            proposed_model,
            current_payload,
            proposed_payload,
            normalized_scenario,
        )
        warnings = []
        if not diff:
            warnings.append("Draft DCF mutation does not change any supported DCF fields.")
        mutation = CopilotDraftMutation(
            mutation_id=new_copilot_id("mutation"),
            domain="fundamentals",
            tool_id="fundamentals.propose_dcf_update",
            action_type="draft_change",
            target_id=f"{normalized_ticker}:{normalized_scenario}",
            target_label=f"{normalized_ticker} {normalized_scenario.title()} DCF",
            status="pending",
            requires_confirmation=True,
            confirmation_token=new_copilot_id("confirm"),
            apply_tool_id="fundamentals.apply_dcf_update",
            session_id=str(session_id or "").strip() or None,
            workflow_id=str(workflow_id or "").strip() or None,
            run_id=str(run_id or "").strip() or None,
            checkpoint_id=str(checkpoint_id or "").strip() or None,
            context_fingerprint=str(context_fingerprint or "").strip() or None,
            diff=diff,
            rendered_diff=self._render_mutation_diff(diff),
            proposed_payload=proposed_payload,
            rationale=str(rationale or "").strip() or None,
            warnings=dedupe_warnings([*warnings, *proposed_model.warnings]),
            source_ids=["fundamentals.dcf.model"],
            origin="copilot_service.propose_fundamentals_dcf_update",
            transformation_note=(
                "Gamma drafted a local DCF scenario update from explicit typed inputs. "
                "No DCF state is changed until the confirmation token is submitted."
            ),
        )
        if self.confirmation_service is None:
            self.store.save_mutation(mutation)
            return mutation
        return self.confirmation_service.bind(mutation)

    def apply_fundamentals_dcf_update(
        self,
        *,
        mutation_id: str,
        confirmation_token: str,
        session_id: str | None = None,
        context_fingerprint: str | None = None,
        proposal_hash: str | None = None,
        _from_resume: bool = False,
    ) -> CopilotMutationApplyResult:
        if self.store is None:
            raise ValueError("Copilot mutation application requires local Copilot persistence.")
        if self.confirmation_service is None:
            raise ValueError("Copilot confirmation service is unavailable.")
        self.action_registry.authorize_confirmed_mutation(
            "fundamentals.apply_dcf_update"
        )
        existing = self.store.get_mutation(mutation_id)
        if existing is None:
            raise ValueError(f"Copilot mutation not found: {mutation_id}")
        if (
            existing.domain != "fundamentals"
            or existing.apply_tool_id != "fundamentals.apply_dcf_update"
        ):
            raise ValueError(f"Unsupported Copilot mutation: {existing.tool_id}")
        recovery = self.run_recovery.get(existing.run_id) if self.run_recovery and existing.run_id else None
        if existing.workflow_id and existing.run_id and recovery is None:
            raise ValueError("This workflow has no valid recovery record; no mutation was applied.")
        if recovery is not None and not _from_resume:
            self.resolve_operator_approval(
                run_id=existing.run_id, mutation_id=mutation_id, decision="approve",
                session_id=session_id, role="research_operator", confirmation_token=confirmation_token,
                context_fingerprint=context_fingerprint, proposal_hash=proposal_hash,
            )
            applied = self.store.get_mutation(mutation_id)
            return CopilotMutationApplyResult(mutation=applied,
                artifact={"ticker": applied.target_id.split(":", 1)[0], "rollback_snapshot_id": applied.rollback_snapshot_id},
                warnings=list(applied.warnings))
        if recovery is not None:
            current_model = self.fundamentals_service.get_dcf_model(existing.target_id.split(":", 1)[0])
            current_hash = self.confirmation_service.proposal_hash(self._dcf_payload_from_model(current_model))
            if current_hash != recovery["base_state_hash"]:
                raise ValueError("The saved DCF changed after this preview. Reject this proposal and draft a fresh update.")
        mutation = self.confirmation_service.consume(
            mutation_id=mutation_id,
            confirmation_token=confirmation_token,
            session_id=str(session_id or "").strip() or None,
            context_fingerprint=str(context_fingerprint or "").strip() or None,
            proposal_hash=str(proposal_hash or "").strip() or None,
            apply_tool_id="fundamentals.apply_dcf_update",
        )
        ticker = mutation.target_id.split(":", 1)[0].strip().upper()
        if not ticker:
            raise ValueError("Pending Copilot mutation is missing a Fundamentals ticker.")

        try:
            snapshot = self.fundamentals_service.save_dcf_snapshot(
                ticker,
                name=f"Pre-Copilot DCF update {mutation.mutation_id[-8:]}",
            )
            if snapshot is None:
                raise ValueError("DCF update requires a rollback snapshot; no model was changed.")
            mutation = replace(mutation, rollback_snapshot_id=snapshot.snapshot_id)
            self.store.save_mutation(mutation)
            model = self.fundamentals_service.save_dcf_model(ticker, mutation.proposed_payload)
            if model is None:
                raise ValueError(f"Fundamentals DCF model could not be saved: {ticker}")
        except Exception as exc:
            failed = self.store.update_mutation(
                mutation.mutation_id,
                lambda item: replace(
                    item,
                    status="failed",
                    warnings=dedupe_warnings(
                        [*item.warnings, f"Confirmed DCF update failed: {exc}"]
                    ),
                ),
            )
            self.store.sync_mutation_resolution(failed)
            raise
        applied = replace(
            mutation,
            status="applied",
            tool_id="fundamentals.apply_dcf_update",
            action_type="apply_change",
            rollback_snapshot_id=snapshot.snapshot_id if snapshot else None,
            applied_at=now_utc(),
            warnings=dedupe_warnings(
                [
                    *mutation.warnings,
                    *model.warnings,
                    "A DCF snapshot was saved before applying the confirmed Copilot update."
                    if snapshot is not None
                    else "Copilot applied the DCF update, but a rollback snapshot could not be saved.",
                ]
            ),
            origin="copilot_service.apply_fundamentals_dcf_update",
            transformation_note=(
                "Gamma applied a previously drafted DCF mutation after confirmation-token validation "
                "and saved the pre-change DCF snapshot as rollback context."
            ),
        )
        self.store.save_mutation(applied)
        self.store.sync_mutation_resolution(applied)
        return CopilotMutationApplyResult(
            mutation=applied,
            artifact={
                "ticker": model.ticker,
                "active_scenario_id": model.active_scenario_id,
                "projection_years": list(model.projection_years),
                "rollback_snapshot_id": applied.rollback_snapshot_id,
            },
            warnings=list(applied.warnings),
        )

    def apply_copilot_mutation(self, *, mutation_id: str, **confirmation: Any) -> CopilotMutationApplyResult:
        """Apply a confirmed draft by its apply action: a DCF update or (I5) a Copilot idea draft."""
        existing = self.store.get_mutation(mutation_id) if self.store is not None else None
        if existing is not None and existing.apply_tool_id == copilot_ideas.APPLY_ACTION:
            return copilot_ideas.apply_idea_draft(self, mutation_id=mutation_id, **confirmation)
        return self.apply_fundamentals_dcf_update(mutation_id=mutation_id, **confirmation)

    def reject_copilot_mutation(
        self,
        *,
        mutation_id: str,
        session_id: str | None = None,
        _from_resume: bool = False,
    ) -> CopilotDraftMutation:
        if self.confirmation_service is None or self.store is None:
            raise ValueError("Copilot confirmation service is unavailable.")
        existing = self.store.get_mutation(mutation_id)
        recovery = self.run_recovery.get(existing.run_id) if self.run_recovery and existing and existing.run_id else None
        if recovery is not None and not _from_resume:
            self.resolve_operator_approval(run_id=existing.run_id, mutation_id=mutation_id,
                decision="reject", session_id=session_id, role="research_operator")
            return self.store.get_mutation(mutation_id)
        mutation = self.confirmation_service.reject(
            mutation_id=mutation_id,
            session_id=str(session_id or "").strip() or None,
        )
        self.store.sync_mutation_resolution(mutation)
        return mutation

    def stream_operator_approval_events(self, *, run_id: str, **decision: Any) -> Iterator[CopilotRunEvent]:
        """Submit a decision once; reconnects only subscribe to this run's events."""
        state = self.run_recovery.get(run_id) if self.run_recovery else None
        if (state is None or state["session_id"] != decision.get("session_id")
            or state["mutation_id"] != decision.get("mutation_id")
            or decision.get("role") != "research_operator"):
            raise ValueError("Approval requires the original run, session, mutation and Operator authority.")
        if state["status"] not in {"awaiting_confirmation", "resuming"}:
            raise ValueError("This run has settled or requires manual recovery; no decision was repeated.")
        with self._runs_lock:
            handle = self._runs.get(run_id) or self._restore_recovery_handle(state)
            self._runs[run_id] = handle
            with handle.condition:
                cursor = handle.next_sequence - 1
                if handle.status == "running":
                    # A concurrent decision cannot start another continuation.
                    return self._subscribe_run(handle, after_sequence=cursor)
                handle.status = "running"
                handle.terminal = False

        def continue_run() -> None:
            try:
                self.resolve_operator_approval(run_id=run_id, **decision)
            except Exception as exc:
                logger.exception("Copilot approval continuation interrupted")
                saved = self.run_recovery.get(run_id)
                result = self.store._result_from_json(saved["result"])
                pending = saved["status"] == "awaiting_confirmation"
                result = replace(result, status="awaiting_confirmation" if pending else "interrupted",
                    message=str(exc), warnings=dedupe_warnings(result.warnings, [
                        "Reopen this approval to continue the original run. Committed changes will not be repeated."
                    ]))
                self.run_recovery.save({**saved, "result": self.store._result_to_json(result)})
                self._append_run_event(handle, "run.paused" if pending else "failed", result=result)
                self.store.update_run_result(saved["session_id"], run_id, result, list(handle.events))

        threading.Thread(target=continue_run, daemon=True, name=f"copilot-approval-{run_id}").start()
        return self._subscribe_run(handle, after_sequence=cursor)

    def _emit_operator_run_event(self, handle: _CopilotRunHandle, event: CopilotOperatorProgressEvent) -> None:
        mapped = {"plan": "plan", "step-start": "tool.call", "tool-result": "tool.result",
            "warning": "warning", "provider-progress": "provider.progress",
            "confirmation-needed": "confirmation.needed", "artifact-created": "artifact.created",
            "final-report": "report"}.get(event.event_type, "warning")
        self._append_run_event(handle, mapped, {
            "operator_event_type": event.event_type, "event_id": event.event_id,
            "step_id": event.step_id, "tool_name": event.tool_id, "title": event.title,
            "message": event.message, "summary": event.message, "payload": event.payload,
            "source_ids": list(event.source_ids), "warnings": list(event.warnings),
        })

    def resolve_operator_approval(
        self, *, run_id: str, mutation_id: str, decision: str, session_id: str | None,
        role: str, confirmation_token: str | None = None, context_fingerprint: str | None = None,
        proposal_hash: str | None = None,
    ) -> CopilotResearchCardResult:
        """Resolve one exact interruption and continue its original plan and turn."""
        if self.run_recovery is None or self.store is None:
            raise ValueError("Operator recovery requires local persistence.")
        if role != "research_operator" or decision not in {"approve", "reject", "recover"}:
            raise ValueError("Select Operator authority and an explicit approval decision.")
        with self._approval_lock:
            state = self.run_recovery.get(run_id)
            if state is None:
                raise ValueError("The original Copilot run was deleted or is unavailable.")
            if state["session_id"] != session_id or state["mutation_id"] != mutation_id:
                raise ValueError("Approval is not bound to this run, session and pending action.")
            if self.store.get_session(session_id) is None:
                raise ValueError("The original Copilot session was deleted; this run cannot resume.")
            request = self.run_recovery.request(state)
            mutation = self.store.get_mutation(mutation_id)
            if mutation is None or mutation.run_id != run_id:
                raise ValueError("Pending mutation is unavailable.")
            handle = self._runs.get(run_id)
            if state["status"] == "awaiting_confirmation" and handle is not None and handle.cancel_event.is_set():
                self._cancel_paused_operator(state)
                return self.store._result_from_json(self.run_recovery.get(run_id)["result"])
            if decision == "recover":
                if state["status"] != "resuming" or mutation.status not in {"applied", "rejected"}:
                    raise ValueError("This run cannot safely recover: the mutation outcome is not committed.")
            else:
                if state["status"] != "awaiting_confirmation":
                    raise ValueError("This run has already accepted an approval decision.")
                if decision == "approve" and state["context_fingerprint"] != context_fingerprint:
                    raise ValueError("Copilot context changed after the approval preview.")
                if decision == "approve" and int(state["elapsed_ms"]) >= int(state["plan"]["max_elapsed_ms"]):
                    raise ValueError("The original run exhausted its execution-time budget.")
                if decision == "approve" and int(state["remaining_tools"]) <= 0:
                    raise ValueError("The original run has no tool budget left for this mutation.")
                state = {**state, "status": "resuming", "decision": decision,
                         "decision_at": now_utc().isoformat()}
                self.run_recovery.save(state)
                mutation_started_at = time.perf_counter()
                try:
                    if decision == "approve":
                        self.apply_fundamentals_dcf_update(mutation_id=mutation_id,
                            confirmation_token=confirmation_token or "", session_id=session_id,
                            context_fingerprint=context_fingerprint, proposal_hash=proposal_hash, _from_resume=True)
                    else:
                        self.reject_copilot_mutation(mutation_id=mutation_id, session_id=session_id, _from_resume=True)
                except Exception:
                    current = self.store.get_mutation(mutation_id)
                    # Unconsumed validation failures can still be rejected or corrected.
                    # A consumed/uncertain write is never automatically repeated.
                    self.run_recovery.save({**state, "status": "awaiting_confirmation" if current.status == "pending" else "recovery_required"})
                    raise
                state["elapsed_ms"] += int((time.perf_counter() - mutation_started_at) * 1000)
                mutation = self.store.get_mutation(mutation_id)
            previous = self.store._result_from_json(state["result"])
            pending_read = state.get("pending_read")
            if decision == "recover" and pending_read and pending_read["step_id"] not in state["visited_steps"]:
                previous = replace(previous, tool_traces=[*previous.tool_traces,
                    CopilotToolTrace(tool_name=pending_read["tool_id"], arguments=pending_read["arguments"],
                        summary="Read interrupted before its observation was persisted; its reserved attempt remains charged.")])
                state["pending_read"] = None
            events = list(previous.operator_events)
            if not any(event.payload.get("approval_decision") for event in events):
                events.append(CopilotOperatorProgressEvent(
                    run_id=run_id, event_id=new_copilot_id("opevent"), sequence=len(events) + 1,
                    event_type="tool-result", timestamp=now_utc(), tool_id=mutation.apply_tool_id,
                    title="Approval resolved; continuing the same run",
                    message=f"{mutation.target_label}: {mutation.status}.",
                    payload={"approval_decision": state["decision"], "mutation_id": mutation_id,
                             "status": mutation.status, "rollback_snapshot_id": mutation.rollback_snapshot_id},
                ))
                traces = list(previous.tool_traces)
                if mutation.status == "applied":
                    traces.append(CopilotToolTrace(tool_name=mutation.apply_tool_id,
                        summary=f"Applied the reviewed update to {mutation.target_label}.",
                        arguments={"mutation_id": mutation_id}, source_ids=mutation.source_ids))
                    state["remaining_tools"] -= 1
                events = [replace(event, payload={**event.payload, "status": mutation.status,
                    "mutation": self.store._mutation_to_json(mutation), "rollback_snapshot_id": mutation.rollback_snapshot_id})
                    if event.payload.get("mutation_id") == mutation_id and not event.payload.get("approval_decision") else event
                    for event in events]
                previous = replace(previous, status="interrupted", operator_events=events, tool_traces=traces)
            remaining_steps = []
            omitted_steps = []
            visited = set(state["visited_steps"])
            for step in self.store._operator_plan_from_json(state["plan"]).steps:
                if step.step_id in visited:
                    continue
                try:
                    self.action_registry.authorize_automatic(step.tool_id or "")
                    if request.selected_scope_domains and step.domain not in request.selected_scope_domains:
                        raise ResearchActionPermissionError("The step is outside the retained scope selection.")
                except (ResearchActionPermissionError, ValueError) as exc:
                    omitted_steps.append({"step_id": step.step_id, "reason": str(exc)})
                    visited.add(step.step_id)
                else:
                    remaining_steps.append(step.step_id)
            revision = {"decision": state["decision"], "remaining_step_ids": remaining_steps,
                        "omitted_steps": omitted_steps, "remaining_tools": state["remaining_tools"]}
            previous = replace(previous, operator_events=[*previous.operator_events,
                CopilotOperatorProgressEvent(run_id=run_id, event_id=new_copilot_id("opevent"),
                    sequence=len(previous.operator_events) + 1, event_type="plan", timestamp=now_utc(),
                    title="Remaining research plan", message="Rechecked remaining research against the saved scopes, current permissions and original budget.",
                    payload=revision)])
            state = {**state, "status": "resuming", "result": self.store._result_to_json(previous),
                     "visited_steps": list(visited), "plan_revisions": [*state.get("plan_revisions", []), revision]}

            self.run_recovery.save(state)
            with self._runs_lock:
                handle = self._runs.get(run_id) or self._restore_recovery_handle(state)
                self._runs[run_id] = handle
            with handle.condition:
                handle.status = "running"
                handle.terminal = False
            self._append_run_event(handle, "run.resumed", {"decision": state["decision"]})
            result = self.execute_research_operator_plan(request, run_id=run_id, _resume_state=state,
                should_cancel=handle.cancel_event.is_set,
                emit_event=lambda event: self._emit_operator_run_event(handle, event))
            self._append_run_event(handle, "cancelled" if result.status == "cancelled" else "failed" if result.status == "error" else "completed", result=result)
            completed = self.run_recovery.get(run_id)
            self.run_recovery.save({**completed, "run_events": [asdict(event) for event in handle.events]})
            self.store.update_run_result(session_id, run_id, result, list(handle.events))
            self.store.sync_mutation_resolution(mutation)
            return result

    def get_copilot_mutation(self, mutation_id: str) -> CopilotDraftMutation | None:
        return self.store.get_mutation(mutation_id) if self.store is not None else None

    def list_copilot_mutations(self, session_id: str | None = None) -> list[CopilotDraftMutation]:
        return self.store.list_mutations(session_id) if self.store is not None else []

    def execute_research_plan(self, request: CopilotResearchCardRequest) -> CopilotResearchCardResult:
        started_at = time.perf_counter()
        if request.model_resolution is None:
            request, resolution = self._prepare_request(request, role=request.role)
        else:
            resolution = request.model_resolution
        # Esta ruta ejecuta el plan: el aviso de vista previa del planificador tampoco viaja en el plan adjunto.
        plan = self.plan_research(request)
        plan = replace(plan, warnings=without_planner_only_warning(plan.warnings))
        sources: dict[str, CopilotSourceRef] = {}
        tool_traces: list[CopilotToolTrace] = []
        warnings = list(plan.warnings)
        executed_domains: list[str] = []
        skipped_domains: list[str] = []
        tool_outputs: dict[str, dict[str, Any]] = {}
        budget = self._execution_budget_for_depth(plan.depth_profile)
        remaining_tools = budget.max_tool_calls
        provider_calls_used = 0
        built_contexts: list[CopilotContextBundle] = []
        context_bytes_used = 0
        context_budget_omitted_domains: list[str] = []

        for planned_domain in plan.domain_plan[: budget.max_domains]:
            elapsed_ms = int((time.perf_counter() - started_at) * 1000)
            if elapsed_ms >= budget.max_elapsed_ms:
                warnings.append(
                    f"Stopped plan execution after {elapsed_ms}ms, above the {budget.max_elapsed_ms}ms elapsed-time guard."
                )
                break
            domain = planned_domain.domain

            try:
                context = self._build_plan_execution_context(request, domain)
            except ValueError as exc:
                skipped_domains.append(domain)
                warnings.append(f"Skipped {domain}: {exc}")
                continue
            context_bytes = (
                context.context_contract.budget.final_bytes
                if context.context_contract is not None
                else 0
            )
            if (
                context_bytes_used + context_bytes
                > COPILOT_TOTAL_CONTEXT_BUDGET_BYTES
            ):
                context_budget_omitted_domains.append(domain)
                warnings.append(
                    f"Skipped {domain} because its compacted context would exceed the "
                    f"{COPILOT_TOTAL_CONTEXT_BUDGET_BYTES}-byte total context budget."
                )
                continue
            context_bytes_used += context_bytes
            built_contexts.append(context)

            for source in context.sources:
                sources[source.source_id] = source
            warnings.extend(context.warnings)

            domain_outputs: dict[str, Any] = {}
            for tool_name in planned_domain.planned_tools:
                elapsed_ms = int((time.perf_counter() - started_at) * 1000)
                if elapsed_ms >= budget.max_elapsed_ms and tool_traces:
                    warnings.append(
                        f"Stopped plan execution after {elapsed_ms}ms, above the {budget.max_elapsed_ms}ms elapsed-time guard."
                    )
                    break
                if remaining_tools <= 0:
                    warnings.append(
                        f"Stopped plan execution after {budget.max_tool_calls} read-only tools."
                    )
                    break

                definition = self._tools.get(tool_name)
                if definition is None:
                    warnings.append(f"Skipped unsupported Copilot tool `{tool_name}`.")
                    continue
                if domain not in definition.domains:
                    warnings.append(f"Skipped `{tool_name}` because it is not registered for {domain}.")
                    continue
                if (
                    not definition.read_only
                    or definition.mutates_local_state
                    or definition.requires_confirmation
                ):
                    warnings.append(f"Skipped `{tool_name}` because it is not automatic read-only work.")
                    continue
                if definition.external_provider:
                    if provider_calls_used + 1 > budget.max_provider_calls:
                        warnings.append(
                            f"Skipped `{tool_name}` because provider calls would exceed the {budget.max_provider_calls} call guard."
                        )
                        continue
                    provider_calls_used += 1

                arguments = self._default_plan_execution_arguments(tool_name, context)
                if arguments is None:
                    tool_traces.append(
                        CopilotToolTrace(
                            tool_name=tool_name,
                            summary="Skipped because bounded plan execution could not infer required arguments.",
                            arguments={},
                            source_ids=[],
                        )
                    )
                    continue

                execution = self._execute_tool(tool_name, arguments, context)
                remaining_tools -= 1
                tool_traces.append(execution.trace)
                domain_outputs[tool_name] = execution.output
                for source in execution.sources:
                    sources[source.source_id] = source
                if isinstance(execution.output, dict) and execution.output.get("error"):
                    warnings.append(f"{tool_name} failed: {execution.output['error']}")

            if domain_outputs:
                executed_domains.append(domain)
                tool_outputs[domain] = domain_outputs

        if len(plan.domain_plan) > budget.max_domains:
            warnings.append(
                f"Plan execution was bounded to {budget.max_domains} domains for the {plan.depth_profile} profile."
            )

        domain_budget_omitted = list(
            dict.fromkeys(
                [
                    *context_budget_omitted_domains,
                    *[
                        item.domain
                        for item in plan.domain_plan[budget.max_domains :]
                    ],
                ]
            )
        )
        plan = replace(
            plan,
            domain_decisions=self._execution_domain_decisions(
                plan=plan,
                executed_domains=executed_domains,
                skipped_domains=skipped_domains,
                budget_omitted_domains=domain_budget_omitted,
                tool_outputs=tool_outputs,
            ),
            transformation_note=(
                "Deterministic bounded read-only Copilot plan with concise product-level "
                "selected/omitted domain outcomes; no private reasoning is stored."
            ),
        )
        warnings = dedupe_warnings(warnings)
        result = CopilotResearchCardResult(
            domain="synthesis",
            current_tab=request.context.current_tab or "copilot",
            status="ready" if executed_domains else "error",
            provider="gamma_executor",
            model="gamma-plan-executor-v1",
            response_id=new_copilot_id("planexec"),
            message=(
                f"Executed {len(tool_traces)} read-only tool traces across "
                f"{len(executed_domains)} planned domains."
            ),
            card=self._build_plan_execution_card(
                plan,
                executed_domains,
                skipped_domains,
                list(sources.values()),
                warnings,
            ),
            sources=list(sources.values()),
            tool_traces=tool_traces,
            warnings=warnings,
            research_plan=plan,
            context_contracts=[
                context.context_contract
                for context in built_contexts
                if context.context_contract is not None
            ],
            context_budget={
                "contract_version": "copilot.context.total.v1",
                "total_budget_bytes": COPILOT_TOTAL_CONTEXT_BUDGET_BYTES,
                "used_bytes": context_bytes_used,
                "within_total_budget": (
                    context_bytes_used <= COPILOT_TOTAL_CONTEXT_BUDGET_BYTES
                ),
                "included_domains": [
                    context.domain for context in built_contexts
                ],
                "omitted_domains": [
                    {
                        "domain": domain,
                        "reason": "budget_omission",
                    }
                    for domain in domain_budget_omitted
                ],
            },
        )
        result = self._normalize_result_sources(result)
        result = self._with_run_metadata(
            result,
            resolution=resolution,
            started_at=started_at,
            provider_latency_ms=None,
            known_provider_calls=0,
            known_tool_calls=len(tool_traces),
        )

        if self.store is not None:
            try:
                self.store.record_turn(
                    session_id=request.user_session_id,
                    title=request.session_title,
                    domain="synthesis",
                    current_tab=request.context.current_tab or "copilot",
                    workspace_mode=request.context.workspace_mode,
                    prompt=request.prompt,
                    context_fingerprint=aggregate_context_fingerprint(
                        built_contexts,
                        selected_domains=[item.domain for item in plan.domain_plan],
                    )
                    or request.context_fingerprint,
                    context_summary={
                        "plan": asdict(plan),
                        "executed_domains": executed_domains,
                        "skipped_domains": skipped_domains,
                        "tool_output_keys": {
                            domain: list(outputs)
                            for domain, outputs in tool_outputs.items()
                        },
                        "context_contracts": [
                            context.context_contract.to_dict()
                            for context in built_contexts
                            if context.context_contract is not None
                        ],
                    },
                    result=result,
                    role=request.role,
                    reasoning_effort=request.reasoning_effort,
                    selected_profile=resolution.selected_profile,
                    selected_scope_domains=self._selected_scope_domains(request, "synthesis"),
                    request_context={
                        "context": asdict(request.context),
                        "synthesis": asdict(request.synthesis) if request.synthesis else None,
                        "selected_profile": request.selected_profile,
                    },
                    requested_provider=request.requested_provider,
                    requested_model=request.requested_model,
                    run_id=result.response_id,
                    terminal_status=result.status,
                    usage=result.usage,
                    model_resolution=result.model_resolution,
                    observability=result.observability,
                    safe_provider_error=result.safe_provider_error,
                    research_plan=plan,
                )
            except Exception:
                logger.exception("Copilot plan execution persistence failed")
                result = replace(
                    result,
                    warnings=dedupe_warnings(
                        [
                            *result.warnings,
                            "Copilot executed the plan, but failed to persist this turn locally.",
                        ]
                    ),
                )
        return result

    def execute_research_operator_plan(
        self,
        request: CopilotResearchCardRequest,
        *,
        run_id: str | None = None,
        emit_event: Callable[[CopilotOperatorProgressEvent], None] | None = None,
        should_cancel: Callable[[], bool] | None = None,
        _resume_state: dict[str, Any] | None = None,
    ) -> CopilotResearchCardResult:
        input_fingerprint = self._run_request_fingerprint(request, "operator")
        if _resume_state is None and run_id and self.run_recovery is not None:
            existing = self.run_recovery.get(run_id)
            if existing is not None:
                if existing.get("input_fingerprint") != input_fingerprint:
                    raise ValueError("Copilot run id is already bound to a different persisted request.")
                return self.store._result_from_json(existing["result"])
        started_at = time.perf_counter()
        if self.store is not None and not request.user_session_id and self._prompt_requests_dcf_mutation(str(request.prompt or "").lower()):
            request = replace(request, user_session_id=new_copilot_id("session"))

        if request.model_resolution is None:
            request, resolution = self._prepare_request(
                replace(request, role="research_operator"),
                role="research_operator",
            )
        else:
            resolution = request.model_resolution
        if _resume_state is not None:
            entity_preflight = _CopilotEntityPreflight(request=request, resolution=request.entity_resolution,
                                                     usage=CopilotUsageRecord(provider_calls=0, tool_calls=0))
            plan = self.store._operator_plan_from_json(_resume_state["plan"])
            if plan is None:
                raise ValueError("Recovery plan is unavailable.")
        else:
            entity_preflight = self._prepare_operator_entity_preflight(
                request, allow_model_proposal=resolution.status in {"ready", "degraded"},
            )
            request = entity_preflight.request
            plan = self.plan_research_operator(request)
        entity_resolution = entity_preflight.resolution
        if entity_resolution is not None and entity_resolution.status in {"ambiguous", "not_found"}:
            resolved_run_id = (run_id or "").strip() or new_copilot_id("oprun")
            message = (
                "Gamma found multiple SEC-listed matches. Specify one ticker to continue."
                if entity_resolution.status == "ambiguous"
                else "Gamma could not validate one SEC-listed company. Specify the ticker to continue."
            )
            event = CopilotOperatorProgressEvent(
                run_id=resolved_run_id,
                event_id=new_copilot_id("opevent"),
                sequence=1,
                event_type="confirmation-needed",
                timestamp=now_utc(),
                title="Choose a company ticker",
                message=message,
                payload={
                    "status": entity_resolution.status,
                    "query": entity_resolution.query,
                    "candidates": [
                        {
                            "ticker": candidate.id,
                            "name": candidate.label,
                            "cik": candidate.provider_id,
                            "exchange": candidate.exchange,
                        }
                        for candidate in entity_resolution.candidates
                    ],
                    "required_input": "ticker",
                },
                warnings=list(entity_resolution.warnings),
            )
            result = CopilotResearchCardResult(
                domain="synthesis",
                current_tab=request.context.current_tab or "copilot",
                status="incomplete",
                provider="gamma_entity_resolver",
                model=entity_resolution.proposal_model or resolution.model,
                message=message,
                operator_events=[event],
                warnings=list(entity_resolution.warnings),
                research_plan=plan.research_plan,
                usage=entity_preflight.usage,
            )
            result = self._with_run_metadata(
                result,
                resolution=resolution,
                started_at=started_at,
                provider_latency_ms=None,
                known_provider_calls=entity_preflight.usage.provider_calls,
                known_tool_calls=0,
            )
            return self._persist_operator_execution_result(request, plan, result)
        has_draft_change = any(
            step.action_type == "draft_change"
            for step in plan.steps
        )
        adaptive_operator = getattr(
            self.provider,
            "stream_research_operator",
            None,
        )
        if plan.intent == "research_script_workflow" and (not callable(adaptive_operator) or resolution.orchestration_path != CUSTOM_OPERATOR_PATH):
            result = CopilotResearchCardResult(
                domain="strategy_lab",
                current_tab=request.context.current_tab or "copilot",
                status="unavailable",
                provider=resolution.provider,
                model=resolution.model,
                message=(
                    "Research Script Operator drafting/execution is unavailable because the "
                    "configured Copilot provider/path does not support Gamma's custom Responses loop."
                ),
                warnings=[
                    "No Script action ran and no authority was expanded; direct user Script editing and the mock runtime remain available."
                ],
                research_plan=plan.research_plan,
            )
            result = self._with_run_metadata(
                result,
                resolution=resolution,
                started_at=started_at,
                provider_latency_ms=None,
                known_provider_calls=0,
                known_tool_calls=0,
            )
            return self._persist_operator_execution_result(request, plan, result)
        has_legacy_dcf_draft = any(
            step.tool_id == "fundamentals.propose_dcf_update"
            for step in plan.steps
        )
        adaptive_custom_requested = (
            resolution.orchestration_path == CUSTOM_OPERATOR_PATH
            and not has_legacy_dcf_draft
            and _resume_state is None
            and callable(adaptive_operator)
        )
        if (
            adaptive_custom_requested
            and resolution.status not in {"ready", "degraded"}
        ):
            safe_error = self.model_policy.safe_error(
                category=(
                    resolution.status
                    if resolution.status
                    in {
                        "disabled",
                        "unconfigured",
                        "unavailable",
                        "incompatible_model",
                    }
                    else "incompatible_model"
                ),
                run_id=run_id,
                model=resolution.model,
            )
            result = CopilotResearchCardResult(
                domain="synthesis",
                current_tab=request.context.current_tab or "copilot",
                status="unavailable",
                provider=resolution.provider,
                model=resolution.model,
                message=safe_error.message,
                warnings=[safe_error.guidance],
                safe_provider_error=safe_error,
                research_plan=plan.research_plan,
            )
            result = self._with_run_metadata(
                result,
                resolution=resolution,
                started_at=started_at,
                provider_latency_ms=None,
                known_provider_calls=0,
                known_tool_calls=0,
            )
            result = replace(
                result,
                usage=self._merge_usage_records(entity_preflight.usage, result.usage),
            )
            return self._persist_operator_execution_result(
                request,
                plan,
                result,
            )
        if (
            adaptive_custom_requested
            and resolution.status in {"ready", "degraded"}
        ):
            plan = self._operator_plan_for_execution(plan)
            result = self._execute_responses_operator_loop(
                request=request,
                plan=plan,
                resolution=resolution,
                started_at=started_at,
                run_id=run_id,
                emit_event=emit_event,
                should_cancel=should_cancel,
                adaptive_operator=adaptive_operator,
            )
            result = replace(
                result,
                usage=self._merge_usage_records(entity_preflight.usage, result.usage),
            )
            return self._persist_agents_operator_execution_result(
                request,
                plan,
                result,
            )
        if resolution.orchestration_path == AGENTS_SDK_PATH and not has_draft_change and _resume_state is None:
            if should_cancel is not None and should_cancel():
                result = CopilotResearchCardResult(
                    domain="synthesis",
                    current_tab=request.context.current_tab or "copilot",
                    status="cancelled",
                    provider="openai_agents_sdk",
                    message="Research Operator was cancelled before orchestration began.",
                    warnings=["Research Operator was cancelled before orchestration began."],
                )
                result = self._with_run_metadata(
                    result,
                    resolution=resolution,
                    started_at=started_at,
                    provider_latency_ms=None,
                    cancellation_outcome="user_cancelled",
                    cancellation_boundary="before_orchestrator",
                    known_provider_calls=0,
                    known_tool_calls=0,
                )
                result = replace(
                    result,
                    usage=self._merge_usage_records(entity_preflight.usage, result.usage),
                )
                return self._persist_operator_execution_result(request, plan, result)
            plan = self._operator_plan_for_execution(plan)
            provider_started_at = time.perf_counter()
            result = self.agents_operator_service.execute(
                request=request,
                plan=plan,
                action_registry=self.action_registry,
                build_context=lambda domain: self._build_plan_execution_context(request, domain),
                default_arguments=self._default_plan_execution_arguments,
                execute_action=lambda tool_id, arguments, context: (
                    self._attach_operator_working_analysis(
                        self._execute_registered_operator_action(
                            tool_id,
                            arguments,
                            context,
                            request=request,
                            run_id=run_id,
                        ),
                        tool_id=tool_id,
                        arguments=arguments,
                        context=context,
                        request=request,
                        run_id=run_id,
                    )
                ),
                build_card=self._build_operator_execution_card,
                run_id=run_id,
                emit_event=emit_event,
                should_cancel=should_cancel,
            )
            provider_latency_ms = int((time.perf_counter() - provider_started_at) * 1000)
            result = self._normalize_result_sources(result)
            result = self._with_run_metadata(
                result,
                resolution=resolution,
                started_at=started_at,
                provider_latency_ms=provider_latency_ms,
                cancellation_outcome="user_cancelled" if result.status == "cancelled" else None,
                cancellation_boundary=(
                    "agents_sdk_turn_boundary" if result.status == "cancelled" else None
                ),
                known_provider_calls=(
                    result.usage.provider_calls
                    if result.usage.provider_calls is not None
                    else 1
                ),
                known_tool_calls=len(result.tool_traces),
            )
            result = replace(
                result,
                usage=self._merge_usage_records(entity_preflight.usage, result.usage),
            )
            result = self._persist_agents_operator_execution_result(request, plan, result)
            return result

        plan = self._operator_plan_for_execution(plan)
        resolved_run_id = (run_id or "").strip() or new_copilot_id("oprun")
        response_id = new_copilot_id("opexec")
        sources: dict[str, CopilotSourceRef] = {}
        tool_traces: list[CopilotToolTrace] = []
        warnings = list(plan.warnings)
        events: list[CopilotOperatorProgressEvent] = []
        executed_steps: list[str] = []
        skipped_steps: list[str] = []
        failed_steps: list[str] = []
        outputs: dict[str, Any] = {}
        output_summaries: dict[str, Any] = {}
        context_by_domain: dict[str, CopilotContextBundle] = {}
        built_contexts: list[CopilotContextBundle] = []
        context_bytes_used = 0
        context_budget_omitted_domains: list[str] = []
        remaining_tools = plan.max_tool_calls
        provider_calls_used = entity_preflight.usage.provider_calls or 0
        cancelled_at_boundary = False
        pending_mutation: CopilotDraftMutation | None = None
        emitted_checkpoint_ids: set[str] = set()

        if _resume_state is not None:
            previous = self.store._result_from_json(_resume_state["result"])
            response_id = previous.response_id
            events = list(previous.operator_events)
            sources = {item.source_id: item for item in previous.sources}
            tool_traces = list(previous.tool_traces)
            warnings = list(previous.warnings)
            executed_steps = list(_resume_state["executed_steps"])
            skipped_steps = list(_resume_state["skipped_steps"])
            failed_steps = list(_resume_state["failed_steps"])
            outputs = dict(_resume_state["outputs"])
            output_summaries = dict(_resume_state["output_summaries"])
            remaining_tools = int(_resume_state["remaining_tools"])
            provider_calls_used = int(_resume_state["provider_calls_used"])
            started_at -= int(_resume_state["elapsed_ms"]) / 1000
            emitted_checkpoint_ids = set(_resume_state["emitted_checkpoint_ids"])
            context_bytes_used = int(_resume_state.get("context_bytes_used", 0))

        def record_event(
            event_type: str,
            *,
            step: CopilotOperatorPlanStep | None = None,
            title: str | None = None,
            message: str | None = None,
            payload: dict[str, Any] | None = None,
            source_ids: list[str] | None = None,
            event_warnings: list[str] | None = None,
        ) -> None:
            event = CopilotOperatorProgressEvent(
                    run_id=resolved_run_id,
                    event_id=new_copilot_id("opevent"),
                    sequence=len(events) + 1,
                    event_type=event_type,
                    timestamp=now_utc(),
                    step_id=step.step_id if step else None,
                    tool_id=step.tool_id if step else None,
                    title=title or (step.title if step else None),
                    message=message,
                    payload=payload or {},
                    source_ids=source_ids or [],
                    warnings=event_warnings or [],
                )
            events.append(event)
            if emit_event is not None:
                try:
                    emit_event(event)
                except Exception:
                    logger.exception("Copilot Operator event delivery failed")

        recorded_context_warnings: set[str] = set()

        def record_warning(
            message: str,
            *,
            step: CopilotOperatorPlanStep | None = None,
            members: list[str] | None = None,
        ) -> None:
            # Un aviso agrupado conserva cada original en los avisos del resultado (GUA-20261021-13).
            originals = members or [message]
            warnings.extend(originals)
            record_event(
                "warning",
                step=step,
                title="Operator warning",
                message=message,
                payload={"coalesced_warnings": originals} if len(originals) > 1 else None,
                event_warnings=[message],
            )

        record_event(
            "plan",
            title="Operator plan",
            message=f"Prepared {len(plan.steps)} Research Operator step(s).",
            payload={
                "intent": plan.intent,
                "role": plan.role,
                "depth_profile": plan.depth_profile,
                "step_count": len(plan.steps),
                "checkpoint_count": len(plan.confirmation_checkpoints),
                "max_tool_calls": plan.max_tool_calls,
                "max_provider_calls": plan.max_provider_calls,
                "max_elapsed_ms": plan.max_elapsed_ms,
            },
        )
        for warning in warnings:
            record_event("warning", title="Plan warning", message=warning, event_warnings=[warning])

        for step in plan.steps:
            if _resume_state is not None and self.run_recovery is not None:
                retained_outputs, _ = self._bounded_operator_outputs(outputs, output_summaries)
                checkpoint_result = replace(previous, operator_events=list(events), sources=list(sources.values()),
                                            tool_traces=list(tool_traces), warnings=list(warnings))
                _resume_state = {**_resume_state, "result": self.store._result_to_json(checkpoint_result),
                    "executed_steps": list(executed_steps), "skipped_steps": list(skipped_steps),
                    "failed_steps": list(failed_steps), "outputs": retained_outputs, "pending_read": None,
                    "output_summaries": dict(output_summaries), "remaining_tools": remaining_tools,
                    "provider_calls_used": provider_calls_used, "context_bytes_used": context_bytes_used,
                    "working_state_ids": [item.analysis_id for item in self.store.list_working_analyses(request.user_session_id) if item.run_id == resolved_run_id],
                    "elapsed_ms": int((time.perf_counter() - started_at) * 1000),
                    "visited_steps": list(dict.fromkeys([*_resume_state["visited_steps"], *executed_steps, *skipped_steps]))}
                self.run_recovery.save(_resume_state)

            if _resume_state is not None and step.step_id in set(_resume_state["visited_steps"]):
                continue

            if should_cancel is not None and should_cancel():
                cancelled_at_boundary = True
                message = "Research Operator cancellation took effect before the next safe step."
                record_warning(message, step=step)
                break
            elapsed_ms = int((time.perf_counter() - started_at) * 1000)
            if elapsed_ms >= plan.max_elapsed_ms and tool_traces:
                record_warning(
                    f"Stopped operator execution after {elapsed_ms}ms, above the {plan.max_elapsed_ms}ms elapsed-time guard.",
                    step=step,
                )
                break
            if remaining_tools <= 0:
                record_warning(f"Stopped operator execution after {plan.max_tool_calls} tools.", step=step)
                break
            record_event(
                "step-start",
                step=step,
                message=f"Starting `{step.tool_id or step.step_id}`.",
                payload={
                    "order": step.order,
                    "domain": step.domain,
                    "action_type": step.action_type,
                    "permission_policy": step.permission_policy,
                },
            )
            if step.requires_confirmation or step.permission_policy == "confirmation_required":
                skipped_steps.append(step.step_id)
                message = f"Stopped before `{step.tool_id}` because confirmation is required."
                record_warning(message, step=step)
                record_event(
                    "confirmation-needed",
                    step=step,
                    message=message,
                    payload={"required_for_tool_ids": [step.tool_id] if step.tool_id else []},
                    event_warnings=[message],
                )
                break
            if step.action_type == "draft_change":
                if request.selected_scope_domains and step.domain not in request.selected_scope_domains:
                    skipped_steps.append(step.step_id)
                    record_warning("The proposed change is outside the selected research scopes.", step=step)
                    continue
                try:
                    self.action_registry.authorize_draft(step.tool_id or "")
                except ResearchActionPermissionError as exc:
                    skipped_steps.append(step.step_id)
                    message = str(exc)
                    record_warning(message, step=step)
                    record_event(
                        "tool-result",
                        step=step,
                        message=message,
                        payload={"status": "blocked"},
                    )
                    continue
                arguments = self._explicit_dcf_mutation_arguments(request)
                if arguments is None:
                    skipped_steps.append(step.step_id)
                    message = (
                        "DCF update drafting needs an explicit supported percentage, "
                        "for example `Set AAPL base WACC to 9%`."
                    )
                    record_warning(message, step=step)
                    record_event(
                        "tool-result",
                        step=step,
                        message=message,
                        payload={"status": "needs_input"},
                    )
                    continue
                try:
                    context = self._build_plan_execution_context(request, step.domain)
                    mutation = self.propose_fundamentals_dcf_update(
                        **arguments,
                        session_id=request.user_session_id,
                        workflow_id=resolved_run_id,
                        run_id=resolved_run_id,
                        checkpoint_id=next(
                            (
                                checkpoint.checkpoint_id
                                for checkpoint in plan.confirmation_checkpoints
                                if checkpoint.after_step_id == step.step_id
                            ),
                            None,
                        ),
                        context_fingerprint=request.context_fingerprint,
                    )
                except ValueError as exc:
                    skipped_steps.append(step.step_id)
                    failed_steps.append(step.step_id)
                    message = f"{step.tool_id} failed: {exc}"
                    record_warning(message, step=step)
                    record_event(
                        "tool-result",
                        step=step,
                        message=message,
                        payload={"status": "failed"},
                        event_warnings=[message],
                    )
                    continue
                remaining_tools -= 1
                pending_mutation = mutation
                sources["fundamentals.dcf.model"] = CopilotSourceRef(
                    source_id="fundamentals.dcf.model", label=f"{mutation.target_label} reviewed local model",
                    kind="local_research_state", provider="gamma_fundamentals",
                    origin=mutation.origin, retrieved_at=mutation.created_at,
                    description="Exact local DCF model used for the reviewed before/after proposal.")
                for source in context.sources:
                    sources[source.source_id] = source
                trace = CopilotToolTrace(
                    tool_name=step.tool_id or "fundamentals.propose_dcf_update",
                    summary=f"Drafted {mutation.target_label} and stopped before applying it.",
                    arguments=arguments,
                    source_ids=list(mutation.source_ids),
                )
                tool_traces.append(trace)
                mutation_output = asdict(mutation)
                mutation_output.pop("confirmation_token", None)
                outputs[step.step_id] = mutation_output
                output_summaries[step.step_id] = {
                    "status": mutation.status,
                    "mutation_id": mutation.mutation_id,
                    "target_label": mutation.target_label,
                    "diff_count": len(mutation.diff),
                    "proposal_hash": mutation.proposal_hash,
                }
                executed_steps.append(step.step_id)
                record_event(
                    "tool-result",
                    step=step,
                    message=trace.summary,
                    payload={
                        "status": "drafted",
                        "mutation_id": mutation.mutation_id,
                        "output_summary": output_summaries[step.step_id],
                    },
                    source_ids=list(mutation.source_ids),
                    event_warnings=list(mutation.warnings),
                )
                checkpoint = next(
                    (
                        item
                        for item in plan.confirmation_checkpoints
                        if item.after_step_id == step.step_id
                    ),
                    None,
                )
                checkpoint_id = (
                    checkpoint.checkpoint_id
                    if checkpoint is not None
                    else mutation.checkpoint_id or f"confirm_{mutation.mutation_id}"
                )
                emitted_checkpoint_ids.add(checkpoint_id)
                record_event(
                    "confirmation-needed",
                    step=step,
                    title="Review DCF update",
                    message=(
                        "Review the exact before/after DCF diff. Gamma will not apply "
                        "this local research-state change without the active confirmation."
                    ),
                    payload={
                        "checkpoint_id": checkpoint_id,
                        "after_step_id": step.step_id,
                        "required_for_tool_ids": [
                            mutation.apply_tool_id or "fundamentals.apply_dcf_update"
                        ],
                        "default_policy": "confirmation_required",
                        "status": mutation.status,
                        "mutation_id": mutation.mutation_id,
                        "confirmation_token": mutation.confirmation_token,
                        "context_fingerprint": mutation.context_fingerprint,
                        "proposal_hash": mutation.proposal_hash,
                        "expires_at": (
                            mutation.expires_at.isoformat()
                            if mutation.expires_at is not None
                            else None
                        ),
                        "rollback_snapshot_id": mutation.rollback_snapshot_id,
                        "mutation": asdict(mutation),
                    },
                    source_ids=list(mutation.source_ids),
                    event_warnings=list(mutation.warnings),
                )
                break
            if step.action_type not in {"read_context", "run_analysis", "fetch_external_context"}:
                skipped_steps.append(step.step_id)
                message = f"Skipped `{step.tool_id}` because this executor only runs automatic read-only operator steps."
                record_warning(message, step=step)
                record_event("tool-result", step=step, message=message, payload={"status": "skipped"})
                continue
            if not step.tool_id:
                skipped_steps.append(step.step_id)
                message = f"Skipped {step.step_id}: no tool id was attached."
                record_warning(message, step=step)
                record_event("tool-result", step=step, message=message, payload={"status": "skipped"})
                continue
            definition = self._tools.get(step.tool_id)
            if definition is None:
                skipped_steps.append(step.step_id)
                message = f"Skipped unsupported operator tool `{step.tool_id}`."
                record_warning(message, step=step)
                record_event("tool-result", step=step, message=message, payload={"status": "skipped"})
                continue
            if definition.external_provider:
                if provider_calls_used + 1 > plan.max_provider_calls:
                    skipped_steps.append(step.step_id)
                    message = (
                        f"Skipped `{step.tool_id}` because provider calls would exceed the "
                        f"{plan.max_provider_calls} call guard."
                    )
                    record_warning(message, step=step)
                    record_event("tool-result", step=step, message=message, payload={"status": "skipped"})
                    continue
                provider_calls_used += 1

            context = context_by_domain.get(step.domain)
            if context is None:
                if step.domain in context_budget_omitted_domains:
                    skipped_steps.append(step.step_id)
                    message = (
                        f"Skipped {step.step_id}: {step.domain} was omitted by the "
                        f"{COPILOT_TOTAL_CONTEXT_BUDGET_BYTES}-byte total context budget."
                    )
                    record_warning(message, step=step)
                    record_event(
                        "tool-result",
                        step=step,
                        message=message,
                        payload={"status": "skipped", "reason": "budget_omission"},
                    )
                    continue
                try:
                    context = self._build_plan_execution_context(request, step.domain)
                except ValueError as exc:
                    skipped_steps.append(step.step_id)
                    message = f"Skipped {step.step_id}: {exc}"
                    record_warning(message, step=step)
                    record_event("tool-result", step=step, message=message, payload={"status": "skipped"})
                    continue
                context_bytes = (
                    context.context_contract.budget.final_bytes
                    if context.context_contract is not None
                    else 0
                )
                if (
                    context_bytes_used + context_bytes
                    > COPILOT_TOTAL_CONTEXT_BUDGET_BYTES
                ):
                    context_budget_omitted_domains.append(step.domain)
                    skipped_steps.append(step.step_id)
                    message = (
                        f"Skipped {step.step_id}: compacted {step.domain} context would exceed "
                        f"the {COPILOT_TOTAL_CONTEXT_BUDGET_BYTES}-byte total context budget."
                    )
                    record_warning(message, step=step)
                    record_event(
                        "tool-result",
                        step=step,
                        message=message,
                        payload={"status": "skipped", "reason": "budget_omission"},
                    )
                    continue
                context_bytes_used += context_bytes
                context_by_domain[step.domain] = context
                built_contexts.append(context)
            for source in context.sources:
                sources[source.source_id] = source
            # Un paso por tipo de aviso y por ejecución: el contexto reutilizado por otro paso no
            # repite sus avisos (GUA-20261021-13).
            for warning, members in coalesce_warnings(context.warnings):
                if warning in recorded_context_warnings:
                    continue
                recorded_context_warnings.add(warning)
                record_warning(warning, step=step, members=members)

            arguments = self._default_plan_execution_arguments(step.tool_id, context)
            if arguments is None:
                skipped_steps.append(step.step_id)
                tool_traces.append(
                    CopilotToolTrace(
                        tool_name=step.tool_id,
                        summary="Skipped because operator execution could not infer required arguments.",
                        arguments={},
                        source_ids=[],
                    )
                )
                record_event(
                    "tool-result",
                    step=step,
                    message="Skipped because operator execution could not infer required arguments.",
                    payload={"status": "skipped", "arguments": {}},
                )
                continue
            remaining_tools -= 1
            if _resume_state is not None:
                _resume_state = {**_resume_state, "remaining_tools": remaining_tools,
                    "provider_calls_used": provider_calls_used,
                    "pending_read": {"step_id": step.step_id, "tool_id": step.tool_id, "arguments": arguments}}
                self.run_recovery.save(_resume_state)
            execution = self._attach_operator_working_analysis(
                self._execute_registered_operator_action(step.tool_id, arguments, context, request=request, run_id=resolved_run_id),
                tool_id=step.tool_id,
                arguments=arguments,
                context=context,
                request=request,
                run_id=resolved_run_id,
            )
            if (isinstance(execution.output, dict) and execution.output.get("retryable") is True
                and remaining_tools > 0 and step.action_type in {"read_context", "run_analysis", "fetch_external_context"}
                and (not definition.external_provider or provider_calls_used < plan.max_provider_calls)
                and int((time.perf_counter() - started_at) * 1000) < plan.max_elapsed_ms
                and not (should_cancel and should_cancel())):
                remaining_tools -= 1
                if definition.external_provider:
                    provider_calls_used += 1
                tool_traces.append(execution.trace)
                record_event("warning", step=step, title="Retrying read-only tool once",
                    message="A transient connection failure interrupted this read. Retrying within the original budget.",
                    payload={"retry_attempt": 1, "previous_error": execution.output["error"]})
                if _resume_state is not None:
                    _resume_state = {**_resume_state, "remaining_tools": remaining_tools,
                                     "provider_calls_used": provider_calls_used}
                    self.run_recovery.save(_resume_state)
                execution = self._attach_operator_working_analysis(
                    self._execute_registered_operator_action(step.tool_id, arguments, context, request=request, run_id=resolved_run_id),
                    tool_id=step.tool_id, arguments=arguments, context=context, request=request, run_id=resolved_run_id)
            tool_traces.append(execution.trace)
            outputs[step.step_id] = execution.output
            output_summaries[step.step_id] = self._compact_operator_output(execution.output)
            for source in execution.sources:
                sources[source.source_id] = source
            if isinstance(execution.output, dict) and execution.output.get("error"):
                if execution.output.get("retryable"):
                    record_event("warning", step=step, title="Read retry exhausted",
                        message="The bounded read retry could not obtain evidence. Continuing only with available observations.",
                        payload={"stop_reason": "tool_retry_exhausted", "retry_exhausted": True})
                skipped_steps.append(step.step_id)
                failed_steps.append(step.step_id)
                message = f"{step.tool_id} failed: {execution.output['error']}"
                record_warning(message, step=step)
                record_event(
                    "tool-result",
                    step=step,
                    message=message,
                    payload={
                        "status": "failed",
                        "trace_summary": execution.trace.summary,
                        "output_summary": output_summaries[step.step_id],
                    },
                    source_ids=list(execution.trace.source_ids),
                    event_warnings=[message],
                )
            else:
                executed_steps.append(step.step_id)
                record_event(
                    "tool-result",
                    step=step,
                    message=execution.trace.summary,
                    payload={
                        "status": "completed",
                        "arguments": execution.trace.arguments,
                        "output_kind": type(execution.output).__name__,
                        "output_summary": output_summaries[step.step_id],
                    },
                    source_ids=list(execution.trace.source_ids),
                )

        budget_warning = f"Stopped operator execution after {plan.max_tool_calls} tools."
        if remaining_tools <= 0 and budget_warning not in warnings:
            record_warning(budget_warning)

        if plan.confirmation_checkpoints and not cancelled_at_boundary and _resume_state is None:
            message = "Operator plan includes confirmation checkpoints that were not applied by automatic execution."
            warnings.append(message)
            for checkpoint in plan.confirmation_checkpoints:
                if checkpoint.checkpoint_id in emitted_checkpoint_ids:
                    continue
                record_event(
                    "confirmation-needed",
                    title="Confirmation checkpoint",
                    message=checkpoint.reason,
                    payload={
                        "checkpoint_id": checkpoint.checkpoint_id,
                        "after_step_id": checkpoint.after_step_id,
                        "required_for_tool_ids": list(checkpoint.required_for_tool_ids),
                        "default_policy": checkpoint.default_policy,
                    },
                    event_warnings=[message],
                )

        status = (
            "cancelled"
            if cancelled_at_boundary
            else "awaiting_confirmation"
            if pending_mutation is not None
            else ("degraded" if failed_steps and executed_steps else "ready" if executed_steps else "error")
        )

        warnings = dedupe_warnings(warnings)
        record_event(
            "artifact-created",
            title="Operator trace",
            message="Created an operator event trace for this run.",
            payload={"artifact_type": "operator_trace", "artifact_id": resolved_run_id, "event_count": len(events) + 3},
        )
        record_event(
            "artifact-created",
            title="Operator report",
            message="Created the final Research Operator result card.",
            payload={"artifact_type": "operator_report", "artifact_id": response_id},
        )
        final_outputs, output_retention = self._bounded_operator_outputs(outputs, output_summaries)
        record_event(
            "final-report",
            title="Final operator report",
            message=(
                "Research Operator stopped at a safe step boundary."
                if cancelled_at_boundary
                else f"Awaiting confirmation for {pending_mutation.target_label}."
                if pending_mutation is not None
                else f"Executed {len(executed_steps)} automatic operator step(s)."
            ),
            payload={
                "status": status,
                "executed_steps": list(executed_steps),
                "skipped_steps": list(skipped_steps),
                "failed_steps": list(failed_steps),
                "warning_count": len(warnings),
                "source_count": len(sources),
                "tool_trace_count": len(tool_traces),
                "output_summaries": output_summaries,
                "output_retention": output_retention,
                "outputs": final_outputs,
            },
            source_ids=[source.source_id for source in list(sources.values())[:10]],
            event_warnings=warnings,
        )
        step_by_id = {step.step_id: step for step in plan.steps}
        executed_domains = list(
            dict.fromkeys(
                step_by_id[step_id].domain
                for step_id in executed_steps
                if step_id in step_by_id
            )
        )
        skipped_domains = list(
            dict.fromkeys(
                step_by_id[step_id].domain
                for step_id in skipped_steps
                if step_id in step_by_id
                and step_by_id[step_id].domain not in executed_domains
            )
        )
        domain_outputs: dict[str, dict[str, Any]] = {}
        for step_id, output in outputs.items():
            step = step_by_id.get(step_id)
            if step is None or not step.tool_id:
                continue
            domain_outputs.setdefault(step.domain, {})[step.tool_id] = output
        resolved_research_plan = plan.research_plan
        if resolved_research_plan is not None:
            resolved_research_plan = replace(
                resolved_research_plan,
                domain_decisions=self._execution_domain_decisions(
                    plan=resolved_research_plan,
                    executed_domains=executed_domains,
                    skipped_domains=skipped_domains,
                    budget_omitted_domains=context_budget_omitted_domains,
                    tool_outputs=domain_outputs,
                ),
                transformation_note=(
                    "Deterministic bounded read-only Research Operator routing outcomes; "
                    "only concise product-level selected/omitted reasons are retained."
                ),
            )
        context_budget = {
            "contract_version": "copilot.context.total.v1",
            "total_budget_bytes": COPILOT_TOTAL_CONTEXT_BUDGET_BYTES,
            "used_bytes": context_bytes_used,
            "within_total_budget": (
                context_bytes_used <= COPILOT_TOTAL_CONTEXT_BUDGET_BYTES
            ),
            "included_domains": [context.domain for context in built_contexts],
            "omitted_domains": [
                {"domain": domain, "reason": "budget_omission"}
                for domain in context_budget_omitted_domains
            ],
        }
        result = CopilotResearchCardResult(
            domain="synthesis",
            current_tab=request.context.current_tab or "copilot",
            status=status,
            provider="gamma_operator_executor",
            model="gamma-operator-executor-v1",
            response_id=response_id,
            message=(
                "Research Operator stopped at a safe step boundary."
                if cancelled_at_boundary
                else f"Awaiting confirmation for {pending_mutation.target_label}."
                if pending_mutation is not None
                else f"Executed {len(executed_steps)} automatic operator step(s)."
            ),
            card=self._build_operator_execution_card(
                plan,
                executed_steps,
                skipped_steps,
                list(sources.values()),
                warnings,
            ),
            sources=list(sources.values()),
            tool_traces=tool_traces,
            operator_events=events,
            warnings=warnings,
            research_plan=resolved_research_plan,
            context_contracts=[
                context.context_contract
                for context in built_contexts
                if context.context_contract is not None
            ],
            context_budget=context_budget,
        )
        result = self._normalize_result_sources(result)
        result = self._with_run_metadata(
            result,
            resolution=resolution,
            started_at=started_at,
            provider_latency_ms=None,
            cancellation_outcome="user_cancelled" if result.status == "cancelled" else None,
            cancellation_boundary=(
                "before_next_safe_tool_step" if result.status == "cancelled" else None
            ),
            known_provider_calls=0,
            known_tool_calls=len(tool_traces),
        )
        result = replace(
            result,
            usage=self._merge_usage_records(entity_preflight.usage, result.usage),
        )

        if _resume_state is not None:
            result = replace(result, usage=replace(self._merge_usage_records(previous.usage, result.usage),
                                                   tool_calls=len(tool_traces)))
            # Approval execution stays server-owned. A configured live model
            # receives only the already observed evidence, with no tools or
            # mutation authority, to synthesize the same run's final answer.
            synthesize = getattr(self.provider, "stream_research_card", None)
            if (callable(adaptive_operator) and callable(synthesize)
                    and result.status in {"ready", "degraded"}
                    and provider_calls_used < plan.max_provider_calls
                    and int((time.perf_counter() - started_at) * 1000) < plan.max_elapsed_ms):
                if should_cancel and should_cancel():
                    result = replace(result, status="cancelled", card=None)
                else:
                    provider_calls_used += 1
                    self.run_recovery.save({**_resume_state,
                        "provider_calls_used": provider_calls_used,
                        "elapsed_ms": int((time.perf_counter() - started_at) * 1000),
                        "pending_synthesis": True})
                    synthesis_context = CopilotContextBundle(
                        domain="fundamentals", current_tab=request.context.current_tab or "copilot",
                        summary_data={"approval_decision": _resume_state.get("decision"),
                            "approval_effect": {
                                key: value for key, value in asdict(self.store.get_mutation(_resume_state["mutation_id"])).items()
                                if key in {"mutation_id", "status", "target_id", "target_label", "diff", "rendered_diff",
                                           "rollback_snapshot_id", "applied_at", "rejected_at", "source_ids", "warnings"}
                            },
                            "operator_observations": final_outputs,
                            "output_retention": output_retention,
                            "instruction": "Explain the actual approval outcome and analytical observations. Do not claim any unobserved effect or repeat an action."},
                        sources=list(sources.values()), warnings=warnings,
                    )
                    def no_synthesis_tool(*args, **kwargs):
                        raise ValueError("Approval synthesis has no tool authority.")
                    try:
                        synthesized = synthesize(request=request, context=synthesis_context,
                            tool_specs=[], execute_tool=no_synthesis_tool,
                            emit=lambda kind, data: record_event("provider-progress",
                                title="Approval result synthesis", payload={"event": kind, **data}),
                            should_cancel=should_cancel or (lambda: False))
                        result = replace(result, provider=synthesized.provider, model=synthesized.model,
                            card=synthesized.card,
                            status=result.status if synthesized.status == "ready" else synthesized.status,
                            warnings=dedupe_warnings(result.warnings, synthesized.warnings),
                            usage=replace(self._merge_usage_records(result.usage, synthesized.usage),
                                tool_calls=len(tool_traces)), operator_events=list(events))
                    except CopilotRunCancelled:
                        result = replace(result, status="cancelled", card=None, operator_events=list(events))
                    except Exception as exc:
                        safe_error = self.model_policy.classify_error(exc, run_id=resolved_run_id, model=resolution.model)
                        result = replace(result, status="error", card=None, safe_provider_error=safe_error,
                            message=safe_error.message, warnings=dedupe_warnings(result.warnings, [safe_error.guidance]),
                            operator_events=list(events))

        if pending_mutation is not None and self.run_recovery is not None:
            if not request.user_session_id:
                request = replace(request, user_session_id=new_copilot_id("session"))
                pending_mutation = replace(pending_mutation, session_id=request.user_session_id)
                self.store.save_mutation(pending_mutation)
            ticker = pending_mutation.target_id.split(":", 1)[0]
            base_model = self.fundamentals_service.get_dcf_model(ticker)
            state = {
                "run_id": resolved_run_id, "session_id": request.user_session_id,
                "input_fingerprint": input_fingerprint,
                "status": "awaiting_confirmation", "request": asdict(request), "plan": asdict(plan),
                "result": self.store._result_to_json(result), "mutation_id": pending_mutation.mutation_id,
                "context_fingerprint": request.context_fingerprint,
                "base_state_hash": self.confirmation_service.proposal_hash(self._dcf_payload_from_model(base_model)),
                "executed_steps": executed_steps, "skipped_steps": skipped_steps, "failed_steps": failed_steps,
                "visited_steps": [item.step_id for item in plan.steps[:plan.steps.index(step) + 1]],
                "plan_cursor": plan.steps.index(step) + 1,
                "outputs": final_outputs, "output_summaries": output_summaries,
                "remaining_tools": remaining_tools, "provider_calls_used": provider_calls_used,
                "elapsed_ms": int((time.perf_counter() - started_at) * 1000),
                "context_bytes_used": context_bytes_used,
                "emitted_checkpoint_ids": list(emitted_checkpoint_ids),
                "working_state_ids": [item.analysis_id for item in self.store.list_working_analyses(request.user_session_id) if item.run_id == resolved_run_id],
                "pending_tool_call": {"tool_id": pending_mutation.apply_tool_id, "mutation_id": pending_mutation.mutation_id,
                                      "proposal_hash": pending_mutation.proposal_hash},
                "decision": None,
            }
            self.run_recovery.save(state)

        if self.store is not None:
            try:
                self.store.record_turn(
                    session_id=request.user_session_id,
                    title=request.session_title,
                    domain="synthesis",
                    current_tab=request.context.current_tab or "copilot",
                    workspace_mode=request.context.workspace_mode,
                    prompt=request.prompt,
                    context_fingerprint=(
                        aggregate_context_fingerprint(
                            built_contexts,
                            selected_domains=[
                                item.domain
                                for item in (
                                    resolved_research_plan.domain_plan
                                    if resolved_research_plan is not None
                                    else []
                                )
                            ],
                        )
                        or request.context_fingerprint
                    ),
                    context_summary={
                        "operator_plan": {
                            "intent": plan.intent,
                            "role": plan.role,
                            "steps": [step.__dict__ for step in plan.steps],
                            "executed_steps": list(executed_steps),
                            "skipped_steps": list(skipped_steps),
                            "failed_steps": list(failed_steps),
                            "output_summaries": output_summaries,
                            "output_retention": output_retention,
                            "outputs": final_outputs,
                        },
                        "operator_events": [asdict(event) for event in events],
                        "context_contracts": [
                            context.context_contract.to_dict()
                            for context in built_contexts
                            if context.context_contract is not None
                        ],
                        "context_budget": context_budget,
                    },
                    result=result,
                    role="research_operator",
                    reasoning_effort=request.reasoning_effort,
                    selected_profile=resolution.selected_profile,
                    selected_scope_domains=self._selected_scope_domains(request, "synthesis"),
                    request_context={
                        "context": asdict(request.context),
                        "synthesis": asdict(request.synthesis) if request.synthesis else None,
                        "selected_profile": request.selected_profile,
                    },
                    requested_provider=request.requested_provider,
                    requested_model=request.requested_model,
                    run_id=resolved_run_id,
                    replace_run=_resume_state is not None,
                    terminal_status=result.status,
                    cancellation_outcome="user_cancelled" if result.status == "cancelled" else None,
                    cancellation_boundary=result.observability.cancellation_boundary,
                    usage=result.usage,
                    model_resolution=result.model_resolution,
                    observability=result.observability,
                    safe_provider_error=result.safe_provider_error,
                    research_plan=resolved_research_plan,
                    operator_plan=plan,
                )
            except Exception:
                logger.exception("Copilot operator execution persistence failed")
                result = replace(
                    result,
                    warnings=dedupe_warnings(
                        [
                            *result.warnings,
                            "Copilot executed the operator plan, but failed to persist this turn locally.",
                        ]
                    ),
                )
        if _resume_state is not None and self.run_recovery is not None:
            if "Copilot executed the operator plan, but failed to persist this turn locally." in result.warnings:
                raise ValueError("Continuation could not be persisted. Recover this same run; the approved change will not be repeated.")
            self.run_recovery.save({**_resume_state, "status": result.status,
                "result": self.store._result_to_json(result), "pending_tool_call": None, "pending_read": None,
                "remaining_tools": remaining_tools, "provider_calls_used": provider_calls_used,
                "elapsed_ms": int((time.perf_counter() - started_at) * 1000),
                "executed_steps": executed_steps, "skipped_steps": skipped_steps, "failed_steps": failed_steps,
                "visited_steps": list(dict.fromkeys([*_resume_state["visited_steps"], *executed_steps, *skipped_steps])),
                "plan_cursor": len(plan.steps), "outputs": final_outputs, "output_summaries": output_summaries,
                "working_state_ids": [item.analysis_id for item in self.store.list_working_analyses(request.user_session_id) if item.run_id == resolved_run_id]})
        return result

    def _execute_responses_operator_loop(
        self,
        *,
        request: CopilotResearchCardRequest,
        plan: CopilotOperatorPlan,
        resolution: CopilotModelPolicyResolution,
        started_at: float,
        run_id: str | None,
        emit_event: Callable[[CopilotOperatorProgressEvent], None] | None,
        should_cancel: Callable[[], bool] | None,
        adaptive_operator: Callable[..., CopilotResearchCardResult],
    ) -> CopilotResearchCardResult:
        """Execute the Gamma-owned custom Responses Operator loop.

        The provider owns only model turns. This gateway owns the allowed tool
        surface, schema validation, lazy context acquisition, budgets, canonical
        observations, events, and final persistence payload.
        """

        resolved_run_id = (run_id or "").strip() or new_copilot_id("oprun")
        events: list[CopilotOperatorProgressEvent] = []
        sources: dict[str, CopilotSourceRef] = {}
        warnings = without_planner_only_warning(plan.warnings)
        executed_steps: list[str] = []
        skipped_steps: list[str] = []
        failed_steps: list[str] = []
        outputs: dict[str, Any] = {}
        output_summaries: dict[str, Any] = {}
        context_by_domain: dict[str, CopilotContextBundle] = {}
        built_contexts: list[CopilotContextBundle] = []
        context_budget_omitted_domains: list[str] = []
        context_bytes_used = 0
        tool_call_counts: dict[str, int] = {}
        attempted_tool_calls = 0
        external_provider_calls = 0
        stop_reason: str | None = None

        allowed_steps: dict[str, CopilotOperatorPlanStep] = {}
        tool_specs: list[dict[str, object]] = []
        for step in plan.steps:
            if (
                not step.tool_id
                or step.action_type
                not in {"read_context", "run_analysis", "fetch_external_context", "draft_change"}
                or step.requires_confirmation
                or step.permission_policy == "confirmation_required"
            ):
                continue
            try:
                definition = (
                    self.action_registry.authorize_draft(step.tool_id)
                    if step.action_type == "draft_change"
                    else self.action_registry.authorize_automatic(step.tool_id)
                )
            except ResearchActionPermissionError as exc:
                warnings.append(str(exc))
                continue
            allowed_steps[step.tool_id] = step
            tool_specs.append(
                {
                    "type": "function",
                    "name": definition.tool_id,
                    "description": definition.description,
                    "parameters": definition.input_schema,
                    "strict": True,
                }
            )

        def append_once(rows: list[str], value: str) -> None:
            if value not in rows:
                rows.append(value)

        def record_event(
            event_type: str,
            *,
            step: CopilotOperatorPlanStep | None = None,
            title: str | None = None,
            message: str | None = None,
            payload: dict[str, Any] | None = None,
            source_ids: list[str] | None = None,
            event_warnings: list[str] | None = None,
        ) -> CopilotOperatorProgressEvent:
            event = CopilotOperatorProgressEvent(
                run_id=resolved_run_id,
                event_id=new_copilot_id("opevent"),
                sequence=len(events) + 1,
                event_type=event_type,
                timestamp=now_utc(),
                step_id=step.step_id if step else None,
                tool_id=step.tool_id if step else None,
                title=title or (step.title if step else None),
                message=message,
                payload=payload or {},
                source_ids=source_ids or [],
                warnings=event_warnings or [],
            )
            events.append(event)
            if emit_event is not None:
                try:
                    emit_event(event)
                except Exception:
                    logger.exception("Copilot adaptive Operator event delivery failed")
            return event

        def record_warning(
            message: str,
            *,
            step: CopilotOperatorPlanStep | None = None,
            payload: dict[str, Any] | None = None,
            members: list[str] | None = None,
        ) -> None:
            # Un aviso agrupado conserva cada original en los avisos del resultado (GUA-20261021-13).
            originals = members or [message]
            warnings.extend(originals)
            record_event(
                "warning",
                step=step,
                title="Operator warning",
                message=message,
                payload=(
                    {**(payload or {}), "coalesced_warnings": originals}
                    if len(originals) > 1
                    else payload
                ),
                event_warnings=[message],
            )

        record_event(
            "plan",
            title="Closed-loop Operator plan",
            message=(
                f"Authorized {len(tool_specs)} strict Gamma action(s) for "
                "observation-driven execution."
            ),
            payload={
                "intent": plan.intent,
                "role": plan.role,
                "depth_profile": plan.depth_profile,
                "step_count": len(plan.steps),
                "allowed_tool_ids": list(allowed_steps),
                "max_tool_calls": plan.max_tool_calls,
                "max_external_provider_calls": plan.max_provider_calls,
                "max_elapsed_ms": plan.max_elapsed_ms,
                "orchestrator": resolution.orchestration_path,
                "operator_contract": "copilot.operator.loop.v1",
            },
        )
        for warning in list(warnings):
            record_event(
                "warning",
                title="Plan warning",
                message=warning,
                event_warnings=[warning],
            )

        def blocked_execution(
            *,
            tool_id: str,
            arguments: dict[str, Any],
            summary: str,
            step: CopilotOperatorPlanStep | None,
            status: str,
            reason: str,
        ) -> CopilotToolExecution:
            nonlocal stop_reason
            if status in {"budget_exhausted", "elapsed_budget_exhausted"}:
                stop_reason = reason
            if step is not None:
                append_once(skipped_steps, step.step_id)
                if status in {"invalid_arguments", "failed"}:
                    append_once(failed_steps, step.step_id)
            record_warning(
                summary,
                step=step,
                payload={"status": status, "stop_reason": reason},
            )
            record_event(
                "tool-result",
                step=step,
                message=summary,
                payload={
                    "status": status,
                    "stop_reason": reason,
                    "arguments": arguments,
                },
                event_warnings=[summary],
            )
            return CopilotToolExecution(
                output={
                    "error": summary,
                    "status": status,
                    "stop_reason": reason,
                },
                trace=CopilotToolTrace(
                    tool_name=tool_id,
                    summary=summary,
                    arguments=arguments,
                    source_ids=[],
                ),
            )

        def execute_model_tool(
            tool_id: str,
            arguments: dict[str, object],
        ) -> CopilotToolExecution:
            nonlocal attempted_tool_calls
            nonlocal context_bytes_used
            nonlocal external_provider_calls
            nonlocal stop_reason

            normalized_tool_id = str(tool_id or "").strip()
            normalized_arguments = (
                dict(arguments) if isinstance(arguments, dict) else {}
            )
            step = allowed_steps.get(normalized_tool_id)
            elapsed_ms = int((time.perf_counter() - started_at) * 1000)
            if should_cancel is not None and should_cancel():
                stop_reason = "user_cancelled"
                return blocked_execution(
                    tool_id=normalized_tool_id,
                    arguments=normalized_arguments,
                    summary=(
                        "Research Operator cancellation took effect before the "
                        "next validated tool call."
                    ),
                    step=step,
                    status="cancelled",
                    reason="user_cancelled",
                )
            if elapsed_ms >= plan.max_elapsed_ms:
                return blocked_execution(
                    tool_id=normalized_tool_id,
                    arguments=normalized_arguments,
                    summary=(
                        f"Research Operator elapsed-time budget of "
                        f"{plan.max_elapsed_ms}ms is exhausted."
                    ),
                    step=step,
                    status="elapsed_budget_exhausted",
                    reason="elapsed_budget_exhausted",
                )
            if attempted_tool_calls >= plan.max_tool_calls:
                return blocked_execution(
                    tool_id=normalized_tool_id,
                    arguments=normalized_arguments,
                    summary=(
                        f"Research Operator tool-call budget of "
                        f"{plan.max_tool_calls} is exhausted."
                    ),
                    step=step,
                    status="budget_exhausted",
                    reason="tool_budget_exhausted",
                )
            attempted_tool_calls += 1

            if step is None:
                return blocked_execution(
                    tool_id=normalized_tool_id,
                    arguments=normalized_arguments,
                    summary=(
                        "Gamma rejected an action outside the authorized Operator "
                        f"surface: `{normalized_tool_id}`."
                    ),
                    step=None,
                    status="rejected",
                    reason="unauthorized_tool",
                )
            try:
                definition = (
                    self.action_registry.authorize_draft(normalized_tool_id)
                    if step.action_type == "draft_change"
                    else self.action_registry.authorize_automatic(normalized_tool_id)
                )
                validated_arguments = self.action_registry.validate_arguments(
                    normalized_tool_id,
                    normalized_arguments,
                )
            except (ResearchActionPermissionError, ResearchActionArgumentError) as exc:
                return blocked_execution(
                    tool_id=normalized_tool_id,
                    arguments=normalized_arguments,
                    summary=str(exc),
                    step=step,
                    status="invalid_arguments",
                    reason="argument_validation_failed",
                )

            call_count = tool_call_counts.get(normalized_tool_id, 0) + 1
            tool_call_counts[normalized_tool_id] = call_count
            if call_count > definition.request_limit:
                return blocked_execution(
                    tool_id=normalized_tool_id,
                    arguments=validated_arguments,
                    summary=(
                        f"`{normalized_tool_id}` exceeded its per-run request "
                        f"limit of {definition.request_limit}."
                    ),
                    step=step,
                    status="budget_exhausted",
                    reason="tool_request_limit_exhausted",
                )
            if definition.external_provider:
                if external_provider_calls >= plan.max_provider_calls:
                    return blocked_execution(
                        tool_id=normalized_tool_id,
                        arguments=validated_arguments,
                        summary=(
                            "Research Operator external-provider call budget is "
                            "exhausted."
                        ),
                        step=step,
                        status="budget_exhausted",
                        reason="external_provider_budget_exhausted",
                    )
                external_provider_calls += 1

            context = context_by_domain.get(step.domain)
            if context is None:
                if step.domain in context_budget_omitted_domains:
                    return blocked_execution(
                        tool_id=normalized_tool_id,
                        arguments=validated_arguments,
                        summary=(
                            f"{step.domain} context was omitted by the aggregate "
                            "context budget."
                        ),
                        step=step,
                        status="budget_exhausted",
                        reason="context_budget_exhausted",
                    )
                try:
                    context = self._build_plan_execution_context(
                        request,
                        step.domain,
                    )
                except ValueError as exc:
                    return blocked_execution(
                        tool_id=normalized_tool_id,
                        arguments=validated_arguments,
                        summary=str(exc),
                        step=step,
                        status="failed",
                        reason="context_unavailable",
                    )
                context_bytes = (
                    context.context_contract.budget.final_bytes
                    if context.context_contract is not None
                    else 0
                )
                if (
                    context_bytes_used + context_bytes
                    > COPILOT_TOTAL_CONTEXT_BUDGET_BYTES
                ):
                    context_budget_omitted_domains.append(step.domain)
                    return blocked_execution(
                        tool_id=normalized_tool_id,
                        arguments=validated_arguments,
                        summary=(
                            f"Compacted {step.domain} context would exceed the "
                            f"{COPILOT_TOTAL_CONTEXT_BUDGET_BYTES}-byte aggregate "
                            "context budget."
                        ),
                        step=step,
                        status="budget_exhausted",
                        reason="context_budget_exhausted",
                    )
                context_bytes_used += context_bytes
                context_by_domain[step.domain] = context
                built_contexts.append(context)
                for source in context.sources:
                    sources[source.source_id] = source
                # Un paso por tipo de aviso, no uno por serie fallida (GUA-20261021-13).
                for warning, members in coalesce_warnings(context.warnings):
                    record_warning(warning, step=step, members=members)

            if normalized_tool_id.startswith("strategy_lab.") and any(
                isinstance(item, dict) and isinstance(item.get("result"), dict)
                and item["result"].get("run_id") and item["result"].get("status") != "completed"
                for item in outputs.values()
            ):
                return blocked_execution(tool_id=normalized_tool_id, arguments=validated_arguments,
                    summary="A failed Script run requires a new user request before any rewrite or retry.",
                    step=step, status="rejected", reason="script_failure_requires_user")
            invocation_id = (
                f"observation_{attempted_tool_calls:02d}_"
                f"{self._safe_source_id(normalized_tool_id).lower()}"
            )
            if normalized_tool_id == "strategy_lab.run_research_script":
                record_event(
                    "run-started",
                    step=step,
                    title="Research Script run started",
                    message="Gamma is revalidating and running the exact immutable Script revision and input snapshot.",
                    payload={
                        "script_id": validated_arguments.get("script_id"),
                        "revision_id": validated_arguments.get("revision_id"),
                        "input_snapshot_id": validated_arguments.get("input_snapshot_id"),
                    },
                )
            execution = self._execute_registered_operator_action(
                normalized_tool_id,
                validated_arguments,
                context,
                request=request,
                run_id=resolved_run_id,
            )
            execution = self._attach_operator_working_analysis(
                execution,
                tool_id=normalized_tool_id,
                arguments=validated_arguments,
                context=context,
                request=request,
                run_id=resolved_run_id,
            )
            outputs[invocation_id] = execution.output
            output_summaries[invocation_id] = self._compact_operator_output(
                execution.output
            )
            for source in execution.sources:
                sources[source.source_id] = source
            if isinstance(execution.output, dict):
                warnings.extend(
                    str(item)
                    for item in list(execution.output.get("warnings") or [])
                    if str(item).strip()
                )
            failed = (
                isinstance(execution.output, dict)
                and (
                    bool(execution.output.get("error"))
                    or (
                        normalized_tool_id == "strategy_lab.run_research_script"
                        and execution.output.get("status")
                        not in {"completed"}
                    )
                )
            )
            if failed:
                append_once(skipped_steps, step.step_id)
                append_once(failed_steps, step.step_id)
                message = (
                    f"{normalized_tool_id} failed: "
                    f"{execution.output.get('error')}"
                )
                record_warning(message, step=step)
                status = "failed"
            else:
                append_once(executed_steps, step.step_id)
                status = "completed"
            if normalized_tool_id == "strategy_lab.draft_research_script" and not failed:
                record_event(
                    "script-draft-created",
                    step=step,
                    title="Research Script draft created",
                    message="Gamma created immutable Script revision state without executing it.",
                    payload={
                        key: execution.output.get(key)
                        for key in ("script_id", "revision_id", "source_sha256", "revision_status")
                    },
                    source_ids=list(execution.trace.source_ids),
                )
                record_event(
                    "input-snapshot-created",
                    step=step,
                    title="Input snapshot created",
                    message="Gamma recorded the bounded immutable input manifest for the Script workflow.",
                    payload={
                        key: execution.output.get(key)
                        for key in ("input_snapshot_id", "manifest_sha256")
                    },
                    source_ids=list(execution.trace.source_ids),
                    event_warnings=list(execution.output.get("warnings") or []),
                )
            if normalized_tool_id == "strategy_lab.run_research_script":
                output_rows = list(execution.output.get("outputs") or []) if isinstance(execution.output, dict) else []
                for output_row in output_rows:
                    if isinstance(output_row, dict) and output_row.get("output_id"):
                        record_event(
                            "output-artifact-created",
                            step=step,
                            title="Research Script output retained",
                            message=f"Gamma retained {output_row.get('kind') or 'output'} `{output_row['output_id']}`.",
                            payload={
                                key: output_row.get(key)
                                for key in ("output_id", "kind", "media_type", "filename", "generated", "derived")
                            },
                            source_ids=list(execution.trace.source_ids),
                        )
                terminal_event = {
                    "completed": "run-completed",
                    "failed": "run-failed",
                    "cancelled": "run-cancelled",
                    "timed_out": "run-timed-out",
                    "incomplete": "run-incomplete",
                    "unavailable": "run-incomplete",
                }.get(str(execution.output.get("status") or ""), "run-incomplete")
                record_event(
                    terminal_event,
                    step=step,
                    title="Research Script run result",
                    message=f"Research Script run finished with status `{execution.output.get('status')}`.",
                    payload={
                        "run_id": execution.output.get("run_id"),
                        "status": execution.output.get("status"),
                        "output_count": len(output_rows),
                    },
                    source_ids=list(execution.trace.source_ids),
                    event_warnings=list(execution.output.get("warnings") or []),
                )
            observation_event = record_event(
                "tool-result",
                step=step,
                message=execution.trace.summary,
                payload={
                    "status": status,
                    "invocation_id": invocation_id,
                    "arguments": execution.trace.arguments,
                    "output_summary": output_summaries[invocation_id],
                    "tool_calls_used": attempted_tool_calls,
                    "tool_calls_remaining": max(
                        0,
                        plan.max_tool_calls - attempted_tool_calls,
                    ),
                },
                source_ids=list(execution.trace.source_ids),
                event_warnings=[message] if failed else [],
            )
            outputs[invocation_id] = {
                "observation_id": observation_event.event_id,
                "result": execution.output,
            }
            return execution

        def emit_provider_event(
            event_type: str,
            data: dict[str, object],
        ) -> None:
            if event_type == "tool.call":
                tool_id = str(data.get("tool_name") or "")
                step = allowed_steps.get(tool_id)
                record_event(
                    "step-start",
                    step=step,
                    title=step.title if step else "Operator tool request",
                    message=f"Model selected `{tool_id}`.",
                    payload={
                        "arguments": dict(data.get("arguments") or {}),
                        "decision_index": data.get("decision_index"),
                        "orchestrator": resolution.orchestration_path,
                    },
                )
                return
            if event_type == "tool.result":
                return
            if event_type in {"warning", "provider.error", "refusal", "incomplete"}:
                message = str(
                    data.get("message")
                    or data.get("reason")
                    or event_type
                )
                record_warning(
                    message,
                    payload={
                        "provider_event_type": event_type,
                        **dict(data),
                    },
                )
                return
            if event_type in {"text.delta", "usage", "provider.progress"}:
                payload = {
                    "provider_event_type": event_type,
                    **(
                        {
                            key: value
                            for key, value in dict(data).items()
                            if key != "delta"
                        }
                    ),
                }
                record_event(
                    "provider-progress",
                    title="Operator model progress",
                    message=(
                        "Operator model is synthesizing the final answer."
                        if event_type == "text.delta"
                        else "Operator model emitted provider progress."
                    ),
                    payload=payload,
                )

        try:
            provider_result = adaptive_operator(
                request=request,
                plan=plan,
                tool_specs=tool_specs,
                execute_tool=execute_model_tool,
                emit=emit_provider_event,
                should_cancel=should_cancel or (lambda: False),
            )
        except CopilotRunCancelled:
            stop_reason = "user_cancelled"
            provider_result = CopilotResearchCardResult(
                domain="synthesis",
                current_tab=request.context.current_tab or "copilot",
                status="cancelled",
                provider=resolution.provider,
                model=resolution.model,
                message="Research Operator stopped at the next safe boundary.",
                sources=list(sources.values()),
                warnings=list(warnings),
            )
        except Exception as exc:
            logger.exception("Copilot adaptive Responses Operator failed")
            stop_reason = "provider_error"
            safe_error = self.model_policy.classify_error(
                exc,
                run_id=resolved_run_id,
                model=resolution.model,
            )
            provider_result = CopilotResearchCardResult(
                domain="synthesis",
                current_tab=request.context.current_tab or "copilot",
                status="error",
                provider=resolution.provider,
                model=resolution.model,
                message=safe_error.message,
                sources=list(sources.values()),
                warnings=dedupe_warnings(
                    [*warnings, safe_error.guidance]
                ),
                safe_provider_error=safe_error,
            )

        for source in provider_result.sources:
            sources[source.source_id] = source
        warnings = dedupe_warnings([*warnings, *provider_result.warnings])
        script_terminal_failures = [
            observation.get("result")
            for observation in outputs.values()
            if isinstance(observation, dict)
            and isinstance(observation.get("result"), dict)
            and observation["result"].get("run_id")
            and observation["result"].get("status") != "completed"
        ]
        mock_script_runs = [observation.get("result") for observation in outputs.values()
            if isinstance(observation, dict) and isinstance(observation.get("result"), dict)
            and observation["result"].get("execution_evidence") == "mock_safe_preview"]
        if mock_script_runs:
            mock_warning = "Mock safe-preview output: Python was not executed; these are fixture outputs, not computed findings."
            warnings = dedupe_warnings([*warnings, mock_warning])
            if provider_result.card:
                provider_result = replace(provider_result, card=replace(provider_result.card,
                    caveats=dedupe_warnings([*provider_result.card.caveats, mock_warning])))
        if script_terminal_failures:
            failed_run = script_terminal_failures[-1]
            provider_result = replace(
                provider_result,
                status="incomplete",
                message=(
                    f"Research Script run `{failed_run.get('run_id')}` for revision "
                    f"`{failed_run.get('revision_id')}` finished with status "
                    f"`{failed_run.get('status')}`. Gamma did not treat it as success."
                ),
                card=None,
            )
            stop_reason = f"script_run_{failed_run.get('status')}"
        elif plan.intent == "research_script_workflow" and provider_result.status == "ready" and (
            stop_reason in {"elapsed_budget_exhausted", "tool_request_limit_exhausted", "external_provider_budget_exhausted", "tool_budget_exhausted"}
            or failed_steps
        ):
            provider_result = replace(provider_result, status="incomplete",
                message="The Script workflow stopped before completion. Inspect retained observations and warnings before continuing.")
        elif (
            provider_result.status == "ready"
            and allowed_steps
            and not executed_steps
        ):
            provider_result = replace(
                provider_result,
                status="incomplete",
                message=(
                    "Research Operator produced no validated Gamma tool "
                    "observation for a workflow that required one."
                ),
                card=None,
            )
            stop_reason = "insufficient_evidence"
        elif provider_result.status == "ready" and provider_result.card is None:
            provider_result = replace(
                provider_result,
                status="incomplete",
                message="Research Operator returned no schema-valid final synthesis.",
            )
            stop_reason = "invalid_final_synthesis"
        elif stop_reason is None:
            stop_reason = {
                "ready": "final_answer",
                "cancelled": "user_cancelled",
                "timeout": "elapsed_budget_exhausted",
                "refused": "refused",
                "incomplete": "incomplete",
                "unavailable": "provider_unavailable",
                "error": "provider_error",
            }.get(provider_result.status, provider_result.status)

        record_event(
            "artifact-created",
            title="Operator trace",
            message="Created an observation-linked Operator trace.",
            payload={
                "artifact_type": "operator_trace",
                "artifact_id": resolved_run_id,
                "event_count": len(events) + 3,
            },
        )
        record_event(
            "artifact-created",
            title="Operator report",
            message="Created the final Research Operator synthesis.",
            payload={
                "artifact_type": "operator_report",
                "artifact_id": provider_result.response_id
                or new_copilot_id("opexec"),
            },
        )
        final_outputs, output_retention = self._bounded_operator_outputs(
            outputs,
            output_summaries,
        )
        record_event(
            "final-report",
            title="Final operator report",
            message=provider_result.message,
            payload={
                "status": provider_result.status,
                "stop_reason": stop_reason,
                "orchestrator": resolution.orchestration_path,
                "operator_contract": "copilot.operator.loop.v1",
                "synthesis_source": (
                    "model_final_output"
                    if provider_result.card is not None
                    else "typed_non_success"
                ),
                "executed_steps": list(executed_steps),
                "skipped_steps": list(skipped_steps),
                "failed_steps": list(failed_steps),
                "warning_count": len(warnings),
                "source_count": len(sources),
                "tool_trace_count": len(provider_result.tool_traces),
                "tool_calls_used": attempted_tool_calls,
                "tool_calls_remaining": max(
                    0,
                    plan.max_tool_calls - attempted_tool_calls,
                ),
                "external_provider_calls_used": external_provider_calls,
                "output_summaries": output_summaries,
                "output_retention": output_retention,
                "outputs": final_outputs,
            },
            source_ids=[
                source.source_id
                for source in list(sources.values())[:10]
            ],
            event_warnings=warnings,
        )

        context_budget = {
            "contract_version": "copilot.context.total.v1",
            "total_budget_bytes": COPILOT_TOTAL_CONTEXT_BUDGET_BYTES,
            "used_bytes": context_bytes_used,
            "within_total_budget": (
                context_bytes_used <= COPILOT_TOTAL_CONTEXT_BUDGET_BYTES
            ),
            "included_domains": [
                context.domain for context in built_contexts
            ],
            "omitted_domains": [
                {"domain": domain, "reason": "budget_omission"}
                for domain in context_budget_omitted_domains
            ],
        }
        resolved_research_plan = plan.research_plan
        if resolved_research_plan is not None:
            step_by_id = {step.step_id: step for step in plan.steps}
            executed_domains = list(
                dict.fromkeys(
                    step_by_id[step_id].domain
                    for step_id in executed_steps
                    if step_id in step_by_id
                )
            )
            skipped_domains = list(
                dict.fromkeys(
                    step_by_id[step_id].domain
                    for step_id in skipped_steps
                    if step_id in step_by_id
                    and step_by_id[step_id].domain not in executed_domains
                )
            )
            resolved_research_plan = replace(
                resolved_research_plan,
                domain_decisions=self._execution_domain_decisions(
                    plan=resolved_research_plan,
                    executed_domains=executed_domains,
                    skipped_domains=skipped_domains,
                    budget_omitted_domains=context_budget_omitted_domains,
                    tool_outputs={},
                ),
                transformation_note=(
                    "Closed-loop Research Operator routing outcomes from "
                    "validated Gamma tool observations."
                ),
            )

        result = replace(
            provider_result,
            sources=list(sources.values()),
            operator_events=events,
            warnings=warnings,
            research_plan=resolved_research_plan,
            context_contracts=[
                context.context_contract
                for context in built_contexts
                if context.context_contract is not None
            ],
            context_budget=context_budget,
        )
        result = self._normalize_result_sources(result)
        result = self._with_run_metadata(
            result,
            resolution=resolution,
            started_at=started_at,
            provider_latency_ms=int(
                (time.perf_counter() - started_at) * 1000
            ),
            cancellation_outcome=(
                "user_cancelled"
                if result.status == "cancelled"
                else None
            ),
            cancellation_boundary=(
                "before_next_model_or_tool_turn"
                if result.status == "cancelled"
                else None
            ),
            known_provider_calls=result.usage.provider_calls,
            known_tool_calls=len(result.tool_traces),
        )
        return result

    def _execute_registered_operator_action(
        self,
        tool_id: str,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
        *,
        request: CopilotResearchCardRequest | None = None,
        run_id: str | None = None,
    ) -> CopilotToolExecution:
        try:
            definition = self.action_registry.require(tool_id)
            if definition.action_type == "draft_change":
                self.action_registry.authorize_draft(tool_id)
            else:
                self.action_registry.authorize_automatic(tool_id)
        except ResearchActionPermissionError as exc:
            return CopilotToolExecution(
                output={"error": str(exc)},
                trace=CopilotToolTrace(
                    tool_name=tool_id,
                    summary="Gamma blocked an unsupported or non-automatic operator action.",
                    arguments=arguments,
                    source_ids=[],
                ),
            )
        if tool_id.startswith("strategy_lab.script_"):
            return execute_script_action(self, tool_id, arguments, context, request=request, run_id=run_id)
        if tool_id == "strategy_lab.draft_research_script":
            return self._tool_draft_research_script(
                arguments,
                context,
                request=request,
                run_id=run_id,
            )
        if tool_id == "strategy_lab.run_research_script":
            return self._tool_run_research_script(
                arguments,
                context,
                request=request,
            )
        if tool_id == "read_working_analysis":
            return self._read_working_analysis(arguments, request)
        return self._execute_tool(tool_id, arguments, context)

    def _tool_draft_research_script(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
        *,
        request: CopilotResearchCardRequest | None,
        run_id: str | None,
    ) -> CopilotToolExecution:
        prompt = str(request.prompt if request is not None else context.summary_data.get("prompt") or "")
        source_ids: list[str] = []
        if request is None or request.role != "research_operator":
            return self._blocked_script_execution(
                "strategy_lab.draft_research_script",
                arguments,
                "Research Script drafting is available only to Research Operator.",
            )
        if not self._prompt_requests_script_workflow(prompt, request.context) or not self._prompt_requests_script_draft(prompt):
            return self._blocked_script_execution(
                "strategy_lab.draft_research_script",
                arguments,
                "The current user turn did not explicitly request a Script workflow.",
            )
        if self._prompt_requests_forbidden_script_authority(prompt):
            return self._blocked_script_execution(
                "strategy_lab.draft_research_script",
                arguments,
                "Gamma refused forbidden Script runtime or financial-account authority.",
            )
        if self.research_script_service is None:
            return self._blocked_script_execution(
                "strategy_lab.draft_research_script",
                arguments,
                "Research Script persistence is unavailable.",
            )

        session_id = str(request.user_session_id or "").strip()
        if not session_id:
            return self._blocked_script_execution(
                "strategy_lab.draft_research_script",
                arguments,
                "Research Script drafting requires a Copilot session id.",
            )
        operator_run_id = str(run_id or "").strip() or new_copilot_id("oprun")
        script_state = context.summary_data.get("script_state")
        script_state = script_state if isinstance(script_state, dict) else {}
        authorized_references = list(arguments["authorized_input_references"])
        if authorized_references and not script_acquisition_authorized(prompt):
            return self._blocked_script_execution("strategy_lab.draft_research_script", arguments,
                "Data acquisition needs explicit current-turn permission; use a retained bundle to draft without fetching.")
        acquired_input_files, acquisition_warnings = self._acquire_research_script_inputs(
            authorized_references
        )
        try:
            if script_state.get("script_id"):
                script_id = str(script_state["script_id"])
                if not script_visible_to_request(self.research_script_service.get_script(script_id).script, request):
                    raise ResearchScriptConflictError("Script is neither attached to this request nor owned by this Copilot session.")
                expected_hash = str(
                    script_state.get("source_sha256")
                    or script_state.get("canonical_source_sha256")
                ).strip().lower()
                if not expected_hash:
                    raise ResearchScriptConflictError(
                        "The visible canonical source hash is required before staging an Operator candidate."
                    )
                if authorized_references:
                    raise ResearchScriptConflictError("Existing Script revisions must use a retained bundle; acquire inputs through the shared catalog first.")
                bundles = self.research_script_service.list_input_bundles(script_id)
                snapshot = (self.research_script_service.get_input_snapshot(str(script_state["input_snapshot_id"]))
                    if script_state.get("input_snapshot_id") else bundles[0] if bundles else
                    self.research_script_service.create_authorized_input_snapshot(script_id, []))
                detail = self.research_script_service.stage_operator_revision(
                    script_id,
                    source=str(arguments["python_source"]),
                    expected_parent_sha256=expected_hash,
                    change_summary=self._bounded_script_change_summary(str(arguments["research_intent"])),
                    operator_run_id=operator_run_id,
                    input_snapshot_id=snapshot.snapshot_id,
                )
                revision = max(
                    (
                        item
                        for item in detail.revisions
                        if item.status == "staged" and item.operator_run_id == operator_run_id
                    ),
                    key=lambda item: item.revision_number,
                )
            else:
                detail, snapshot = self.research_script_service.create_operator_draft(
                    session_id=session_id,
                    title=str(arguments["title"]),
                    research_intent=str(arguments["research_intent"]),
                    source=str(arguments["python_source"]),
                    authorized_input_references=authorized_references,
                    operator_run_id=operator_run_id,
                    acquired_input_files=acquired_input_files,
                    acquisition_warnings=acquisition_warnings,
                )
                revision = next(
                    item
                    for item in detail.revisions
                    if item.revision_id == detail.script.canonical_revision_id
                )
        except (ResearchScriptServiceError, ValueError, KeyError, StopIteration) as exc:
            return self._blocked_script_execution(
                "strategy_lab.draft_research_script",
                arguments,
                str(exc),
            )

        revision_source_id = f"research-script.revision.{revision.revision_id}"
        snapshot_source_id = f"research-script.input-snapshot.{snapshot.snapshot_id}"
        source_ids.extend([revision_source_id, snapshot_source_id])
        sources = [
            CopilotSourceRef(
                source_id=revision_source_id,
                label=f"Research Script revision {revision.revision_number}",
                kind="generated_source",
                provider="gamma",
                origin="gamma.strategy_lab.script.revision",
                description=(
                    f"Immutable {revision.status} Python source with SHA-256 {revision.source_sha256}."
                ),
                retrieved_at=revision.created_at,
                provider_native_id=revision.revision_id,
                navigation_supported=True,
                navigation_tab="strategy_lab",
                navigation_mode="script",
                navigation_context={
                    "script_id": detail.script.script_id,
                    "revision_id": revision.revision_id,
                },
            ),
            CopilotSourceRef(
                source_id=snapshot_source_id,
                label="Research Script input snapshot",
                kind="input_manifest",
                provider="gamma",
                origin="gamma.strategy_lab.script.input_snapshot",
                description=(
                    f"Immutable bounded input manifest with SHA-256 {snapshot.manifest_sha256}."
                ),
                retrieved_at=snapshot.created_at,
                provider_native_id=snapshot.snapshot_id,
                navigation_supported=True,
                navigation_tab="strategy_lab",
                navigation_mode="script",
                navigation_context={"script_id": detail.script.script_id},
            ),
        ]
        output = {
            "script_id": detail.script.script_id,
            "revision_id": revision.revision_id,
            "revision_status": revision.status,
            "canonical_revision_id": detail.script.canonical_revision_id,
            "parent_revision_id": revision.parent_revision_id,
            "source_sha256": revision.source_sha256,
            "input_snapshot_id": snapshot.snapshot_id,
            "manifest_sha256": snapshot.manifest_sha256,
            "input_requirements": list(arguments["authorized_input_references"]),
            "warnings": list(snapshot.warnings),
            "sources": source_ids,
            "materialization": self._script_materialization_target(
                script_id=detail.script.script_id,
                revision_id=revision.revision_id,
                input_snapshot_id=snapshot.snapshot_id,
                selected_run_id=None,
            ),
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="strategy_lab.draft_research_script",
                summary=(
                    f"Created immutable {revision.status} Research Script revision "
                    f"`{revision.revision_id}` with input snapshot `{snapshot.snapshot_id}`; source was not run."
                ),
                arguments=arguments,
                source_ids=source_ids,
            ),
            sources=sources,
        )

    @staticmethod
    def _bounded_script_change_summary(research_intent: str) -> str:
        # research_intent no tiene límite de longitud y el resumen sí (512): se acorta en
        # lugar de hacer fallar el paso; la revisión conserva el código completo.
        summary = f"Operator candidate: {research_intent.strip()}"
        if len(summary) <= MAX_RESEARCH_SCRIPT_CHANGE_SUMMARY_CHARS:
            return summary
        return summary[: MAX_RESEARCH_SCRIPT_CHANGE_SUMMARY_CHARS - 1].rstrip() + "…"

    def _acquire_research_script_inputs(
        self,
        references: list[dict[str, Any]],
    ) -> tuple[list[ResearchScriptInputFileCreateRequest], list[str]]:
        # Legacy references are requirements, never an alternate export path.
        # E3 acquisition must inspect the shared catalog and retain its copied bytes.
        return [], [
            f"Input `{reference.get('reference_id', 'input')}` could not be acquired from a legacy reference. "
            "Discover and inspect the exact shared catalog object, then append it to a retained input bundle."
            for reference in references
        ]

    def _tool_run_research_script(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
        *,
        request: CopilotResearchCardRequest | None,
    ) -> CopilotToolExecution:
        prompt = str(request.prompt if request is not None else context.summary_data.get("prompt") or "")
        if request is None or request.role != "research_operator":
            return self._blocked_script_execution(
                "strategy_lab.run_research_script",
                arguments,
                "Research Script execution is available only to Research Operator.",
            )
        if not self._prompt_requests_script_execution(prompt.lower(), request.context):
            return self._blocked_script_execution(
                "strategy_lab.run_research_script",
                arguments,
                "The current user turn did not explicitly request Research Script execution.",
            )
        if self._prompt_requests_forbidden_script_authority(prompt):
            return self._blocked_script_execution(
                "strategy_lab.run_research_script",
                arguments,
                "Gamma refused forbidden Script runtime or financial-account authority.",
            )
        if self.research_script_service is None:
            return self._blocked_script_execution(
                "strategy_lab.run_research_script",
                arguments,
                "Research Script runtime is unavailable.",
            )
        try:
            if not script_visible_to_request(self.research_script_service.get_script(str(arguments["script_id"])).script, request):
                raise ResearchScriptConflictError("Script is neither attached to this request nor owned by this Copilot session.")
            snapshot = self.research_script_service.get_input_snapshot(str(arguments["input_snapshot_id"]))
            filenames = {item.logical_filename for item in snapshot.files}
            if any(ref.get("logical_filename") not in filenames for ref in snapshot.dataset_refs):
                raise ResearchScriptConflictError("Unresolved input references cannot execute. Acquire a retained bundle first.")
            run = self.research_script_service.create_exact_run(
                str(arguments["script_id"]),
                revision_id=str(arguments["revision_id"]),
                input_snapshot_id=str(arguments["input_snapshot_id"]),
                source_sha256=str(arguments["source_sha256"]),
                manifest_sha256=str(arguments["manifest_sha256"]),
            )
        except (ResearchScriptServiceError, ValueError, KeyError) as exc:
            return self._blocked_script_execution(
                "strategy_lab.run_research_script",
                arguments,
                str(exc),
            )

        output_summaries = [
            {
                "output_id": item.output_id,
                "kind": item.kind,
                "media_type": item.media_type,
                "byte_size": item.byte_size,
                "filename": item.filename,
                "metric_name": item.metric_name,
                "metric_value": item.metric_value,
                "columns": list(item.columns),
                "row_count": len(item.rows),
                "rows": list(item.rows[:20]),
                "text": item.text[:8000] if item.text else None,
                "alt_text": item.alt_text,
                "artifact_ref": item.artifact_ref,
                "content_truncated": len(item.rows) > 20 or len(item.text or "") > 8000,
                "generated": item.generated,
                "derived": True,
            }
            for item in run.outputs
        ]
        source_ids = [
            f"research-script.revision.{run.revision_id}",
            f"research-script.input-snapshot.{run.input_snapshot_id}",
            f"research-script.run.{run.run_id}",
        ]
        sources = [
            CopilotSourceRef(
                source_id=source_ids[0],
                label="Executed Research Script revision",
                kind="generated_source",
                provider="gamma",
                origin="gamma.strategy_lab.script.revision",
                description=f"Immutable executed source SHA-256 {run.source_sha256}.",
                provider_native_id=run.revision_id,
                navigation_supported=True,
                navigation_tab="strategy_lab",
                navigation_mode="script",
                navigation_context={"script_id": run.script_id, "revision_id": run.revision_id},
            ),
            CopilotSourceRef(
                source_id=source_ids[1],
                label="Executed input snapshot",
                kind="input_manifest",
                provider="gamma",
                origin="gamma.strategy_lab.script.input_snapshot",
                description=f"Immutable input manifest SHA-256 {run.input_manifest_sha256}.",
                provider_native_id=run.input_snapshot_id,
            ),
            CopilotSourceRef(
                source_id=source_ids[2],
                label="Research Script run",
                kind="analysis_run",
                provider=run.runtime_provider,
                origin=run.origin,
                description=f"Retained Research Script run with terminal status {run.status}.",
                retrieved_at=run.completed_at or run.started_at,
                provider_native_id=run.run_id,
                navigation_supported=True,
                navigation_tab="strategy_lab",
                navigation_mode="script",
                navigation_context={"script_id": run.script_id, "run_id": run.run_id},
            ),
        ]
        from src.application.script_analytics import inspect_analytics
        analytical_observation = inspect_analytics(self.research_script_service, run.run_id)
        for artifact in analytical_observation["artifacts"]:
            for item in artifact["results"]:
                observations = item["result"].get("observations", [])
                item["observation_count"] = len(observations)
                item["observations_truncated"] = len(observations) > 20
                if observations:
                    item["result"]["observations"] = observations[:20]
                if item["mapping"]:
                    item["mapping"]["rows"] = item["mapping"]["rows"][:20]
            # El libro causal de pesos (E4) se acota igual que cualquier resultado observado.
            book = artifact.get("weight_book")
            if book and book.get("mapping"):
                rows = book["mapping"]["rows"]
                book["observation_count"] = len(rows)
                book["observations_truncated"] = len(rows) > 20
                book["mapping"]["rows"] = rows[:20]
                book["mapping"]["details"]["rebalances"] = book["mapping"]["details"]["rebalances"][:20]
        output = {
            "script_id": run.script_id,
            "revision_id": run.revision_id,
            "input_snapshot_id": run.input_snapshot_id,
            "source_sha256": run.source_sha256,
            "manifest_sha256": run.input_manifest_sha256,
            "run_id": run.run_id,
            "status": run.status,
            "runtime_provider": run.runtime_provider,
            "runtime_kind": run.runtime_kind,
            "execution_evidence": "mock_safe_preview" if "mock" in run.runtime_provider.lower() or "mock" in run.runtime_kind.lower() else "isolated_runtime",
            "analytical_results": analytical_observation,
            "outputs": output_summaries,
            "warnings": list(run.warnings),
            "sources": source_ids,
            "usage": dict(run.usage),
            "materialization": self._script_materialization_target(
                script_id=run.script_id,
                revision_id=run.revision_id,
                input_snapshot_id=run.input_snapshot_id,
                selected_run_id=run.run_id,
            ),
        }
        return CopilotToolExecution(
            output=fit_script_observation(output),
            trace=CopilotToolTrace(
                tool_name="strategy_lab.run_research_script",
                summary=(
                    f"Research Script run `{run.run_id}` finished with status `{run.status}` "
                    f"for revision `{run.revision_id}` and produced {len(run.outputs)} retained output(s)."
                ),
                arguments=arguments,
                source_ids=source_ids,
            ),
            sources=sources,
        )

    @staticmethod
    def _blocked_script_execution(
        tool_id: str,
        arguments: dict[str, Any],
        message: str,
    ) -> CopilotToolExecution:
        return CopilotToolExecution(
            output={"error": message, "status": "rejected"},
            trace=CopilotToolTrace(
                tool_name=tool_id,
                summary=message,
                arguments=arguments,
                source_ids=[],
            ),
        )

    @staticmethod
    def _script_materialization_target(
        *,
        script_id: str,
        revision_id: str,
        input_snapshot_id: str,
        selected_run_id: str | None,
    ) -> dict[str, Any]:
        return {
            "target_tab": "strategy_lab",
            "target_mode": "script",
            "payload_contract": "copilot.strategy-lab-script-working-analysis.v1",
            "durable": False,
            "navigation_context": {
                "script_id": script_id,
                "revision_id": revision_id,
                "input_snapshot_id": input_snapshot_id,
                "selected_run_id": selected_run_id,
            },
        }

    def _attach_operator_working_analysis(
        self,
        execution: CopilotToolExecution,
        *,
        tool_id: str,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
        request: CopilotResearchCardRequest,
        run_id: str | None,
    ) -> CopilotToolExecution:
        """Persist an authorized Operator result as explicit temporary state."""
        if (
            self.store is None
            or not request.user_session_id
            or not isinstance(execution.output, dict)
            or execution.output.get("error")
        ):
            return self._compact_prediction_comparison_observation(execution, tool_id)
        spec = self._operator_working_analysis_spec(
            execution,
            tool_id=tool_id,
            arguments=arguments,
            context=context,
            request=request,
        )
        if spec is None:
            return self._compact_prediction_comparison_observation(execution, tool_id)
        session_id = str(request.user_session_id).strip()
        resolved_run_id = str(run_id or "").strip() or new_copilot_id("oprun")
        seed = "|".join(
            (
                COPILOT_WORKING_ANALYSIS_VERSION,
                session_id,
                resolved_run_id,
                str(spec["family_key"]),
            )
        )
        analysis_id = f"work_{sha256(seed.encode('utf-8')).hexdigest()[:24]}"
        now = now_utc()
        existing = self.store.get_working_analysis(analysis_id)
        if existing is not None and existing.status != "active":
            # Provider retries and terminal replays must not resurrect an analysis
            # that the user discarded or that Gamma already expired.
            saved = existing
        else:
            merge_workflow = bool(spec.get("merge_workflow")) and existing is not None
            stored_inputs = (
                {**deepcopy(existing.inputs), **deepcopy(spec["inputs"])}
                if merge_workflow
                else deepcopy(spec["inputs"])
            )
            stored_outputs = (
                {**deepcopy(existing.outputs), **deepcopy(spec["outputs"])}
                if merge_workflow
                else deepcopy(spec["outputs"])
            )
            analysis = CopilotWorkingAnalysis(
                analysis_id=analysis_id,
                session_id=session_id,
                run_id=resolved_run_id,
                tool_id=existing.tool_id if merge_workflow else tool_id,
                domain=str(spec["domain"]),
                analysis_type=str(spec["analysis_type"]),
                title=str(spec["title"]),
                status="active",
                entity=deepcopy(spec["entity"]),
                inputs=stored_inputs,
                outputs=stored_outputs,
                source_ids=dedupe_warnings(
                    existing.source_ids if merge_workflow else [],
                    execution.trace.source_ids,
                ),
                warnings=dedupe_warnings(
                    existing.warnings if merge_workflow else [],
                    spec.get("warnings", []),
                ),
                context_fingerprint=request.context_fingerprint,
                owning_tab=str(spec["owning_tab"]),
                owning_mode=str(spec["owning_mode"]),
                materialization=deepcopy(spec["materialization"]),
                created_at=existing.created_at if existing is not None else now,
                updated_at=now,
                expires_at=(
                    existing.expires_at
                    if existing is not None and existing.expires_at is not None
                    else now + timedelta(days=7)
                ),
                materialized_at=existing.materialized_at if existing is not None else None,
                discarded_at=None,
                read_only_safety=deepcopy(context.read_only_safety),
                source_provider=str(spec["source_provider"]),
                origin=str(spec["origin"]),
                transformation_note=str(spec["transformation_note"]),
            )
            try:
                saved = self.store.save_working_analysis(analysis)
            except Exception:
                logger.exception("Copilot working-analysis persistence failed")
                observation = self._compact_prediction_comparison_observation(execution, tool_id)
                return replace(observation, output={**observation.output,
                    "working_analysis_status": "persistence_failed",
                    "warnings": dedupe_warnings(observation.output.get("warnings", []), [
                        "The analysis ran, but its temporary result could not be retained. Reopening or restarting cannot recover this result."
                    ]),
                })

        reference = {
            "analysis_id": saved.analysis_id,
            "contract_version": saved.contract_version,
            "status": saved.status,
            "state_scope": saved.state_scope,
            "owning_tab": saved.owning_tab,
            "owning_mode": saved.owning_mode,
            "entity": saved.entity,
            "expires_at": saved.expires_at.isoformat() if saved.expires_at else None,
            "materialization": saved.materialization,
        }
        observation = self._compact_prediction_comparison_observation(execution, tool_id)
        return replace(
            observation,
            output={**observation.output, "working_analysis": reference},
            trace=replace(
                execution.trace,
                summary=(
                    f"{execution.trace.summary} Created temporary working analysis "
                    f"`{saved.analysis_id}` for {saved.owning_tab.title()}."
                ),
            ),
        )

    @staticmethod
    def _compact_prediction_comparison_observation(
        execution: CopilotToolExecution, tool_id: str,
    ) -> CopilotToolExecution:
        """Keep chart geometry in the working record, not the model's token budget."""
        if tool_id == "run_research_basket_analysis" and isinstance(execution.output, dict):
            output = deepcopy(execution.output)
            output.pop("performance_points", None)
            output.pop("benchmark_points", None)
            output["chart_retention"] = "Charts are retained in the temporary working analysis; statistics use all observations."
            return replace(execution, output=output)
        if tool_id != "run_prediction_market_comparison" or not isinstance(execution.output, dict):
            return execution
        output = deepcopy(execution.output)
        comparison = output.get("comparison")
        if isinstance(comparison, dict):
            for leg in comparison.get("legs", []):
                leg.pop("points", None)
            for pair in comparison.get("pairs", []):
                pair.pop("spread_series", None)
            output["chart_retention"] = "Chart geometry omitted from this observation; all statistics, coverage and warnings are retained. Open the working analysis for charts when available."
        return replace(execution, output=output)

    def _operator_working_analysis_spec(
        self,
        execution: CopilotToolExecution,
        *,
        tool_id: str,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
        request: CopilotResearchCardRequest,
    ) -> dict[str, Any] | None:
        output = execution.output
        if not isinstance(output, dict):
            return None
        if tool_id in EVIDENCE_TARGETS:
            return retained_evidence_spec(execution, tool_id, self._stable_working_identity({
                "inputs": execution.trace.arguments, "output": output,
            }))
        if tool_id == "run_research_basket_analysis":
            if output.get("status") not in {"ready", "degraded"}:
                return None
            inputs = deepcopy(execution.trace.arguments)
            identity = self._stable_working_identity(inputs)
            return {
                "family_key": f"research.basket:{identity}", "domain": "research",
                "analysis_type": "research_basket_analysis", "title": f"{len(inputs['positions'])}-asset Research scope",
                "entity": {"entity_type": "research_basket", "normalized_id": f"research_basket:{identity}"},
                "inputs": inputs, "outputs": deepcopy(output), "warnings": list(output.get("warnings") or []),
                "owning_tab": "equity_research", "owning_mode": "scope_analysis",
                "materialization": self._working_analysis_materialization(
                    tab="equity_research", mode="scope_analysis",
                    payload_contract="copilot.research-scope-working-analysis.v1",
                    navigation_context={}, persistence_policy="non_durable_only", save_target=None,
                ),
                "source_provider": output["provenance"]["source_provider"], "origin": "gamma.research.analyze",
                "transformation_note": "Retained exact research basket. Opening does not recompute, load, or save a scope.",
            }
        if tool_id == "run_prediction_market_comparison":
            if output.get("status") not in {"ready", "degraded"}:
                return None
            inputs = deepcopy(execution.trace.arguments)
            identity = self._stable_working_identity(inputs)
            return {
                "family_key": f"prediction_markets.comparison:{identity}",
                "domain": "prediction_markets",
                "analysis_type": "prediction_market_comparison",
                "title": f"{len(inputs['market_ids'])}-contract prediction comparison",
                "entity": {
                    "entity_type": "prediction_market_basket",
                    "normalized_id": f"prediction_comparison:{identity}",
                    "market_ids": list(inputs["market_ids"]),
                },
                "inputs": inputs,
                "outputs": deepcopy(output),
                "warnings": list(output.get("warnings") or []),
                "owning_tab": "prediction_markets",
                "owning_mode": "compare",
                "materialization": self._working_analysis_materialization(
                    tab="prediction_markets", mode="compare",
                    payload_contract="copilot.prediction-comparison-working-analysis.v1",
                    navigation_context={"market_ids": list(inputs["market_ids"])},
                    persistence_policy="non_durable_only", save_target=None,
                ),
                "source_provider": output["source_provider"],
                "origin": "gamma.prediction.comparison",
                "transformation_note": "Retained read-only comparison. Opening does not recompute or save a comparison set.",
            }
        if tool_id in {
            "strategy_lab.draft_research_script",
            "strategy_lab.run_research_script",
            "strategy_lab.script_draft_from_bundle",
        }:
            script_id = str(output.get("script_id") or "").strip()
            revision_id = str(output.get("revision_id") or "").strip()
            input_snapshot_id = str(output.get("input_snapshot_id") or "").strip()
            if not script_id or not revision_id or not input_snapshot_id:
                return None
            selected_run_id = str(output.get("run_id") or "").strip() or None
            materialization = self._script_materialization_target(
                script_id=script_id,
                revision_id=revision_id,
                input_snapshot_id=input_snapshot_id,
                selected_run_id=selected_run_id,
            )
            return {
                "family_key": f"strategy_lab.research_script:{script_id}",
                "merge_workflow": True,
                "domain": "strategy_lab",
                "analysis_type": "research_script",
                "title": str(arguments.get("title") or f"Research Script {script_id[:8]}"),
                "entity": {
                    "entity_type": "research_script",
                    "normalized_id": script_id,
                    "script_id": script_id,
                    "revision_id": revision_id,
                    "input_snapshot_id": input_snapshot_id,
                    "selected_run_id": selected_run_id,
                    "revision_status": output.get("revision_status"),
                    "source_sha256": output.get("source_sha256"),
                    "manifest_sha256": output.get("manifest_sha256"),
                },
                "inputs": {tool_id: deepcopy(arguments)},
                "outputs": {tool_id: deepcopy(output)},
                "warnings": list(output.get("warnings") or []),
                "owning_tab": "strategy_lab",
                "owning_mode": "script",
                "materialization": materialization,
                "source_provider": "gamma_research_script",
                "origin": "gamma.strategy_lab.script.working_analysis",
                "transformation_note": (
                    "Session-ephemeral Script working analysis backed by immutable Gamma revision, "
                    "input snapshot, run, and retained-output identities; materialization does not save a strategy."
                ),
            }
        if tool_id == "run_fundamentals_reverse_valuation":
            ticker = str(output.get("ticker") or arguments.get("ticker") or "").strip().upper()
            if not ticker:
                return None
            label = str(output.get("company_name") or ticker)
            return {
                "family_key": f"fundamentals.reverse_valuation:{ticker}",
                "domain": "fundamentals",
                "analysis_type": "reverse_valuation",
                "title": f"{label} reverse valuation",
                "entity": {
                    "entity_type": "equity",
                    "normalized_id": ticker,
                    "ticker": ticker,
                    "label": label,
                },
                "inputs": deepcopy(arguments),
                "outputs": deepcopy(output),
                "warnings": list(output.get("warnings") or []),
                "owning_tab": "fundamentals",
                "owning_mode": "reverse_valuation",
                "materialization": self._working_analysis_materialization(
                    tab="fundamentals",
                    mode="reverse_valuation",
                    payload_contract="copilot.fundamentals-working-analysis.v1",
                    navigation_context={"ticker": ticker},
                    persistence_policy="explicit_confirmation_required",
                    save_target="fundamentals_dcf_model",
                ),
                "source_provider": str(output.get("source_provider") or "gamma"),
                "origin": str(output.get("origin") or "gamma.fundamentals.reverse_valuation"),
                "transformation_note": (
                    "Created from an authorized read-only Research Operator action. Opening this analysis "
                    "does not save or mutate a Fundamentals DCF model."
                ),
            }

        if tool_id == "run_strategy_lab_portfolio_backtest":
            if not self._prompt_requests_strategy_lab_portfolio(
                str(request.prompt or ""),
                request.context,
            ):
                return None
            if output.get("status") not in {"ready", "degraded"}:
                return None
            trace_arguments = deepcopy(execution.trace.arguments)
            requested_legs = list(trace_arguments.get("legs") or [])
            output_inputs = output.get("inputs") if isinstance(output.get("inputs"), dict) else {}
            output_legs = list(output_inputs.get("legs") or [])
            if not requested_legs or output_legs != requested_legs:
                return None
            name = str(output.get("name") or trace_arguments.get("name") or "Strategy Lab Portfolio").strip()
            identity = self._stable_working_identity(
                {
                    "legs": requested_legs,
                    "benchmark_symbol": trace_arguments.get("benchmark_symbol"),
                    "lookback_days": trace_arguments.get("lookback_days"),
                    "min_observations": trace_arguments.get("min_observations"),
                }
            )
            return {
                "family_key": f"strategy_lab.portfolio:{identity}",
                "domain": "strategy_lab",
                "analysis_type": "strategy_lab_portfolio_backtest",
                "title": name,
                "entity": {
                    "entity_type": "strategy_lab_portfolio",
                    "normalized_id": f"strategy_lab_portfolio:{identity}",
                    "label": name,
                    "leg_count": len(requested_legs),
                    "benchmark_symbol": trace_arguments.get("benchmark_symbol"),
                },
                "inputs": trace_arguments,
                "outputs": deepcopy(output),
                "warnings": list(output.get("warnings") or []),
                "owning_tab": "strategy_lab",
                "owning_mode": "composer",
                "materialization": self._working_analysis_materialization(
                    tab="strategy_lab",
                    mode="composer",
                    payload_contract="copilot.strategy-lab-working-analysis.v1",
                    navigation_context={
                        "benchmark_symbol": trace_arguments.get("benchmark_symbol"),
                        "leg_count": len(requested_legs),
                    },
                    persistence_policy="non_durable_only",
                    save_target=None,
                ),
                "source_provider": str(output.get("source_provider") or "gamma_strategy_lab"),
                "origin": str(output.get("origin") or "research_service.strategy_lab.portfolio_compose"),
                "transformation_note": (
                    "Created from an authorized read-only Strategy Lab Operator action. Opening this session-ephemeral "
                    "analysis hydrates exact editable Composer inputs without saving, rebalancing, or trading."
                ),
            }

        if tool_id == "run_hypothetical_portfolio_comparison":
            portfolio = self._temporary_portfolio_from_tool_arguments(execution.trace.arguments)
            if portfolio is None:
                return None
            return self._temporary_portfolio_working_analysis_spec(
                portfolio,
                analysis_type="hypothetical_portfolio_comparison",
                title=f"{portfolio['portfolio_label']} comparison",
                mode="overview",
                inputs={"portfolio": deepcopy(execution.trace.arguments)},
                outputs={"portfolio_comparison": deepcopy(output)},
                warnings=list(output.get("warnings") or []),
                source_provider=str(
                    ((output.get("provenance") or {}).get("source_provider")) or "gamma"
                ),
                origin=str(((output.get("provenance") or {}).get("origin")) or "gamma.research.compare"),
            )

        if tool_id in {"run_risk_contribution_analysis", "run_risk_scenario_analysis"}:
            trace_arguments = deepcopy(execution.trace.arguments)
            portfolio = self._temporary_portfolio_from_tool_arguments(
                trace_arguments.get("temporary_portfolio")
                if isinstance(trace_arguments, dict)
                else None
            )
            if portfolio is not None:
                scenario = {
                    key: value
                    for key, value in trace_arguments.items()
                    if key != "temporary_portfolio"
                }
                is_scenario = tool_id == "run_risk_scenario_analysis"
                return self._temporary_portfolio_working_analysis_spec(
                    portfolio,
                    analysis_type=(
                        "hypothetical_portfolio_risk_scenario"
                        if is_scenario
                        else "hypothetical_portfolio_risk_contribution"
                    ),
                    title=(
                        f"{portfolio['portfolio_label']} risk scenario"
                        if is_scenario
                        else f"{portfolio['portfolio_label']} risk contribution"
                    ),
                    mode="scenarios" if is_scenario else "overview",
                    inputs={
                        "portfolio": portfolio,
                        "risk_scenario" if is_scenario else "risk_contribution": scenario,
                    },
                    outputs={
                        "risk_scenario" if is_scenario else "risk_contribution": deepcopy(output),
                    },
                    warnings=list(output.get("warnings") or []),
                    source_provider="gamma",
                    origin="gamma.risk.compute",
                )

            entity = self._risk_snapshot_working_entity(context, trace_arguments)
            if entity is None:
                return None
            is_scenario = tool_id == "run_risk_scenario_analysis"
            identity = self._stable_working_identity({"entity": entity, "inputs": trace_arguments})
            mode = "scenarios" if is_scenario else "overview"
            return {
                "family_key": f"risk:{identity}",
                "domain": "risk",
                "analysis_type": "risk_scenario" if is_scenario else "risk_contribution",
                "title": (
                    f"{trace_arguments.get('scenario_label') or 'Risk'} scenario"
                    if is_scenario
                    else "Risk contribution analysis"
                ),
                "entity": entity,
                "inputs": trace_arguments,
                "outputs": deepcopy(output),
                "warnings": list(output.get("warnings") or []),
                "owning_tab": "risk",
                "owning_mode": mode,
                "materialization": self._working_analysis_materialization(
                    tab="risk",
                    mode=mode,
                    payload_contract="copilot.risk-working-analysis.v1",
                    navigation_context={"source_scope": entity.get("source_scope")},
                    persistence_policy="non_durable_only",
                    save_target=None,
                ),
                "source_provider": "gamma",
                "origin": "gamma.risk.compute",
                "transformation_note": (
                    "Created from an authorized read-only Risk Operator action. Opening this temporary "
                    "result does not save, rebalance, trade, or alter the source portfolio."
                ),
            }
        if tool_id == "draft_options_strategy":
            if not self._prompt_requests_options_strategy_draft(
                str(request.prompt or ""),
                request.context,
            ):
                return None
            if output.get("status") not in {"ready", "degraded"}:
                return None
            trace_arguments = deepcopy(execution.trace.arguments)
            requested_legs = list(trace_arguments.get("legs") or [])
            resolved_legs = list(output.get("legs") or [])
            if not requested_legs or len(resolved_legs) != len(requested_legs):
                return None
            symbol = str(output.get("symbol") or trace_arguments.get("symbol") or "").strip().upper()
            if not symbol:
                return None
            name = str(output.get("name") or trace_arguments.get("name") or f"{symbol} option set").strip()
            return {
                "family_key": f"options.strategy:{symbol}:{self._stable_working_identity(requested_legs)}",
                "domain": "iv",
                "analysis_type": "options_strategy_draft",
                "title": name,
                "entity": {
                    "entity_type": "option_set",
                    "normalized_id": f"option_set:{symbol}:{self._stable_working_identity(requested_legs)}",
                    "symbol": symbol,
                    "ticker": symbol,
                    "label": name,
                    "leg_count": len(resolved_legs),
                },
                "inputs": trace_arguments,
                "outputs": deepcopy(output),
                "warnings": list(output.get("warnings") or []),
                "owning_tab": "iv",
                "owning_mode": "strategies",
                "materialization": self._working_analysis_materialization(
                    tab="iv",
                    mode="strategies",
                    payload_contract="copilot.options-strategy-working-analysis.v1",
                    navigation_context={
                        "symbol": symbol,
                        "expiry": resolved_legs[0].get("expiry"),
                    },
                    persistence_policy="non_durable_only",
                    save_target=None,
                ),
                "source_provider": str(output.get("source_provider") or "gamma"),
                "origin": str(output.get("origin") or "gamma.iv.option_set_draft"),
                "transformation_note": (
                    "Created from an authorized read-only Options Operator action. Opening this session-ephemeral "
                    "draft loads provider-priced legs into the strategy builder without saving an option set or creating trading authority."
                ),
            }

        if tool_id == "run_options_realized_implied_comparison":
            normalized_prompt = str(request.prompt or "").strip().lower()
            explicitly_requested = bool(
                re.search(r"\b(?:option|options|iv)\b", normalized_prompt)
                or "implied volatility" in normalized_prompt
                or "realized volatility" in normalized_prompt
                or "realised volatility" in normalized_prompt
                or "volatility comparison" in normalized_prompt
                or (
                    re.search(r"\breali[sz]ed\b", normalized_prompt)
                    and re.search(r"\bimplied\b", normalized_prompt)
                )
            )
            if not explicitly_requested:
                # Supporting Options observations remain in the run trace. Gamma
                # only creates owning-tab working state when the user asked for
                # the Options/volatility workflow itself.
                return None
            trace_arguments = deepcopy(execution.trace.arguments)
            symbol = str(
                output.get("symbol")
                or trace_arguments.get("symbol")
                or ""
            ).strip().upper()
            if not symbol:
                return None
            return {
                "family_key": f"options.realized_implied:{symbol}",
                "domain": "iv",
                "analysis_type": "options_realized_implied_comparison",
                "title": f"{symbol} realized vs implied volatility",
                "entity": {
                    "entity_type": "listed_instrument",
                    "normalized_id": symbol,
                    "symbol": symbol,
                    "ticker": symbol,
                    "label": symbol,
                },
                "inputs": trace_arguments,
                "outputs": deepcopy(output),
                "warnings": list(output.get("warnings") or []),
                "owning_tab": "iv",
                "owning_mode": "realized_implied",
                "materialization": self._working_analysis_materialization(
                    tab="iv",
                    mode="realized_implied",
                    payload_contract="copilot.options-working-analysis.v1",
                    navigation_context={"symbol": symbol},
                    persistence_policy="non_durable_only",
                    save_target=None,
                ),
                "source_provider": str(output.get("source_provider") or "gamma"),
                "origin": str(output.get("origin") or "gamma.iv.surface"),
                "transformation_note": (
                    "Created from an authorized read-only Options Operator comparison. Opening this "
                    "session-ephemeral result does not save an option set or create any trading authority."
                ),
            }
        return None

    def _temporary_portfolio_working_analysis_spec(
        self,
        portfolio: dict[str, Any],
        *,
        analysis_type: str,
        title: str,
        mode: str,
        inputs: dict[str, Any],
        outputs: dict[str, Any],
        warnings: list[str],
        source_provider: str,
        origin: str,
    ) -> dict[str, Any]:
        identity = self._stable_working_identity(
            {
                "portfolio_label": portfolio["portfolio_label"],
                "benchmark_symbol": portfolio["benchmark_symbol"],
                "legs": portfolio["legs"],
            }
        )
        entity = {
            "entity_type": "hypothetical_portfolio",
            "normalized_id": f"temporary_portfolio:{identity}",
            "label": portfolio["portfolio_label"],
            "portfolio_label": portfolio["portfolio_label"],
            "benchmark_symbol": portfolio["benchmark_symbol"],
            "legs": deepcopy(portfolio["legs"]),
        }
        return {
            "family_key": f"hypothetical_portfolio_risk:{identity}",
            "merge_workflow": True,
            "domain": "risk",
            "analysis_type": analysis_type,
            "title": title,
            "entity": entity,
            "inputs": inputs,
            "outputs": outputs,
            "warnings": warnings,
            "owning_tab": "risk",
            "owning_mode": mode,
            "materialization": self._working_analysis_materialization(
                tab="risk",
                mode=mode,
                payload_contract="copilot.risk-working-analysis.v1",
                navigation_context={
                    "source_scope": "temporary",
                    "portfolio_label": portfolio["portfolio_label"],
                    "benchmark_symbol": portfolio["benchmark_symbol"],
                },
                persistence_policy="non_durable_only",
                save_target=None,
            ),
            "source_provider": source_provider,
            "origin": origin,
            "transformation_note": (
                "Gamma combined authorized read-only hypothetical-portfolio and Risk observations into "
                "one session-ephemeral working analysis. Opening it never saves, rebalances, or trades."
            ),
        }

    @staticmethod
    def _working_analysis_materialization(
        *,
        tab: str,
        mode: str,
        payload_contract: str,
        navigation_context: dict[str, Any],
        persistence_policy: str,
        save_target: str | None,
    ) -> dict[str, Any]:
        return {
            "contract_version": "copilot.materialization.v1",
            "payload_contract": payload_contract,
            "target_tab": tab,
            "target_mode": mode,
            "navigation_context": navigation_context,
            "durable": False,
            "persistence_policy": persistence_policy,
            "save_target": save_target,
        }

    @classmethod
    def _temporary_portfolio_from_tool_arguments(
        cls,
        value: Any,
    ) -> dict[str, Any] | None:
        if not isinstance(value, dict) or not isinstance(value.get("legs"), list):
            return None
        normalized = cls._normalize_hypothetical_portfolio_arguments(
            {**value, "include_risk_analysis": False}
        )
        return {
            "portfolio_label": normalized["portfolio_label"],
            "benchmark_symbol": normalized["benchmark_symbol"],
            "lookback_days": normalized["lookback_days"],
            "min_observations": normalized["min_observations"],
            "legs": list(normalized["legs"]),
        }

    @classmethod
    def _risk_snapshot_working_entity(
        cls,
        context: CopilotContextBundle,
        arguments: dict[str, Any],
    ) -> dict[str, Any] | None:
        snapshot = context.tool_state.get("snapshot")
        if not isinstance(snapshot, dict):
            return None
        positions = []
        for row in snapshot.get("positions", []):
            if not isinstance(row, dict):
                continue
            symbol = str(row.get("display_symbol") or row.get("symbol") or "").strip().upper()
            if not symbol:
                continue
            positions.append(
                {
                    "symbol": symbol,
                    "weight": cls._optional_float(row.get("weight")),
                    "sec_type": row.get("sec_type"),
                    "currency": row.get("currency"),
                }
            )
        source_scope = str(arguments.get("source_scope") or "portfolio")
        identity = cls._stable_working_identity(
            {
                "timestamp": snapshot.get("timestamp"),
                "source_scope": source_scope,
                "positions": positions,
            }
        )
        return {
            "entity_type": "portfolio_snapshot",
            "normalized_id": f"risk_snapshot:{identity}",
            "label": f"{source_scope.title()} Risk snapshot",
            "source_scope": source_scope,
            "timestamp": snapshot.get("timestamp"),
            "base_currency": snapshot.get("base_currency"),
            "legs": positions,
        }

    @staticmethod
    def _stable_working_identity(value: Any) -> str:
        serialized = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
        return sha256(serialized.encode("utf-8")).hexdigest()[:16]

    def _persist_operator_execution_result(
        self,
        request: CopilotResearchCardRequest,
        plan: CopilotOperatorPlan | None,
        result: CopilotResearchCardResult,
    ) -> CopilotResearchCardResult:
        """Persist an Operator terminal that did not enter an orchestrator path."""
        if result.research_plan is None and plan is not None:
            result = replace(result, research_plan=plan.research_plan)
        result = self._normalize_result_sources(result)
        if self.store is None:
            return result
        if result.model_resolution is None:
            resolution = request.model_resolution or self.model_policy.resolve(
                request,
                role="research_operator",
            )
            cancellation_outcome = (
                "user_cancelled" if result.status == "cancelled" else None
            )
            result = replace(
                result,
                model_resolution=resolution,
                usage=replace(
                    result.usage,
                    provider_calls=(
                        result.usage.provider_calls
                        if result.usage.provider_calls is not None
                        else 0
                    ),
                    tool_calls=(
                        result.usage.tool_calls
                        if result.usage.tool_calls is not None
                        else len(result.tool_traces)
                    ),
                ),
                observability=CopilotRunObservability(
                    selected_profile=resolution.selected_profile,
                    resolved_provider=result.provider,
                    resolved_model=result.model or resolution.model,
                    model_policy_version=resolution.policy_version,
                    routing_reason=resolution.routing_reason,
                    reasoning_mode=resolution.reasoning_mode,
                    reasoning_effort=resolution.reasoning_effort,
                    orchestration_path=resolution.orchestration_path,
                    cancellation_outcome=cancellation_outcome,
                    cancellation_boundary=(
                        "before_first_safe_step" if cancellation_outcome else None
                    ),
                ),
            )
        try:
            self.store.record_turn(
                session_id=request.user_session_id,
                title=request.session_title,
                domain="synthesis",
                current_tab=request.context.current_tab or "copilot",
                workspace_mode=request.context.workspace_mode,
                prompt=request.prompt,
                context_fingerprint=request.context_fingerprint,
                context_summary={
                    "operator_plan": asdict(plan) if plan is not None else None,
                    "operator_events": [asdict(event) for event in result.operator_events],
                    "terminal_status": result.status,
                },
                result=result,
                role="research_operator",
                reasoning_effort=request.reasoning_effort,
                selected_profile=(
                    request.model_resolution.selected_profile
                    if request.model_resolution is not None
                    else request.selected_profile
                ),
                selected_scope_domains=self._selected_scope_domains(request, "synthesis"),
                request_context={
                    "context": asdict(request.context),
                    "synthesis": asdict(request.synthesis) if request.synthesis else None,
                    "selected_profile": request.selected_profile,
                },
                requested_provider=request.requested_provider,
                requested_model=request.requested_model,
                run_id=(result.operator_events[0].run_id if result.operator_events else result.response_id),
                terminal_status=result.status,
                cancellation_outcome="user_cancelled" if result.status == "cancelled" else None,
                cancellation_boundary=result.observability.cancellation_boundary,
                usage=result.usage,
                model_resolution=result.model_resolution,
                observability=result.observability,
                safe_provider_error=result.safe_provider_error,
                research_plan=result.research_plan,
                operator_plan=plan,
            )
        except Exception:
            logger.exception("Copilot Operator terminal persistence failed")
            return replace(
                result,
                warnings=dedupe_warnings(
                    [*result.warnings, "Research Operator finished, but its terminal state was not persisted locally."]
                ),
            )
        return result

    def _persist_agents_operator_execution_result(
        self,
        request: CopilotResearchCardRequest,
        plan: CopilotOperatorPlan,
        result: CopilotResearchCardResult,
    ) -> CopilotResearchCardResult:
        step_by_id = {step.step_id: step for step in plan.steps}
        final_payload: dict[str, Any] = {}
        for event in reversed(result.operator_events):
            if event.event_type == "final-report":
                final_payload = dict(event.payload)
                break
        executed_step_ids = [
            str(item) for item in list(final_payload.get("executed_steps") or [])
        ]
        skipped_step_ids = [
            str(item) for item in list(final_payload.get("skipped_steps") or [])
        ]
        resolved_research_plan = plan.research_plan
        if resolved_research_plan is not None:
            executed_domains = list(
                dict.fromkeys(
                    step_by_id[step_id].domain
                    for step_id in executed_step_ids
                    if step_id in step_by_id
                )
            )
            skipped_domains = list(
                dict.fromkeys(
                    step_by_id[step_id].domain
                    for step_id in skipped_step_ids
                    if step_id in step_by_id
                    and step_by_id[step_id].domain not in executed_domains
                )
            )
            resolved_research_plan = replace(
                resolved_research_plan,
                domain_decisions=self._execution_domain_decisions(
                    plan=resolved_research_plan,
                    executed_domains=executed_domains,
                    skipped_domains=skipped_domains,
                    budget_omitted_domains=[],
                    tool_outputs={},
                ),
                transformation_note=(
                    "Agents SDK bounded read-only Research Operator routing outcomes; "
                    "only concise product-level selected/omitted reasons are retained."
                ),
            )
        if result.research_plan is None:
            result = replace(result, research_plan=resolved_research_plan)
        result = self._normalize_result_sources(result)
        if self.store is not None:
            try:
                self.store.record_turn(
                    session_id=request.user_session_id,
                    title=request.session_title,
                    domain="synthesis",
                    current_tab=request.context.current_tab or "copilot",
                    workspace_mode=request.context.workspace_mode,
                    prompt=request.prompt,
                    context_fingerprint=request.context_fingerprint,
                    context_summary={
                        "operator_plan": {
                            "intent": plan.intent,
                            "role": plan.role,
                            "orchestrator": result.provider,
                            "steps": [step.__dict__ for step in plan.steps],
                            "executed_steps": list(final_payload.get("executed_steps") or []),
                            "skipped_steps": list(final_payload.get("skipped_steps") or []),
                            "failed_steps": list(final_payload.get("failed_steps") or []),
                            "output_summaries": dict(final_payload.get("output_summaries") or {}),
                            "output_retention": dict(final_payload.get("output_retention") or {}),
                            "outputs": dict(final_payload.get("outputs") or {}),
                        },
                        "operator_events": [asdict(event) for event in result.operator_events],
                        "research_plan": (
                            asdict(resolved_research_plan)
                            if resolved_research_plan is not None
                            else None
                        ),
                    },
                    result=result,
                    role="research_operator",
                    reasoning_effort=request.reasoning_effort,
                    selected_profile=(
                        request.model_resolution.selected_profile
                        if request.model_resolution is not None
                        else request.selected_profile
                    ),
                    selected_scope_domains=self._selected_scope_domains(request, "synthesis"),
                    request_context={
                        "context": asdict(request.context),
                        "synthesis": asdict(request.synthesis) if request.synthesis else None,
                        "selected_profile": request.selected_profile,
                    },
                    requested_provider=request.requested_provider,
                    requested_model=request.requested_model,
                    run_id=(result.operator_events[0].run_id if result.operator_events else result.response_id),
                    terminal_status=result.status,
                    cancellation_outcome="user_cancelled" if result.status == "cancelled" else None,
                    cancellation_boundary=result.observability.cancellation_boundary,
                    usage=result.usage,
                    model_resolution=result.model_resolution,
                    observability=result.observability,
                    safe_provider_error=result.safe_provider_error,
                    research_plan=resolved_research_plan,
                    operator_plan=plan,
                )
            except Exception:
                logger.exception("Copilot Agents SDK operator execution persistence failed")
                result = replace(
                    result,
                    warnings=dedupe_warnings(
                        [
                            *result.warnings,
                            "Copilot executed the Agents SDK operator plan, but failed to persist this turn locally.",
                        ]
                    ),
                )
        return result

    def _build_plan_execution_context(
        self,
        request: CopilotResearchCardRequest,
        domain: str,
    ) -> CopilotContextBundle:
        if (self._working_evidence_intent(str(request.prompt or ""))
                and not self._prompt_requests_script_workflow(str(request.prompt or ""), request.context)):
            # Explicit tools acquire their own inputs; avoid unrelated selected-tab loads.
            return finalize_context_bundle(CopilotContextBundle(
                domain=domain, current_tab=domain,
                summary_data={"prompt": request.prompt}, tool_state={"prompt": request.prompt},
            ), request)
        builder = self._context_builders.get(domain)
        if builder is None:
            raise ValueError(f"unsupported Copilot domain `{domain}`.")
        domain_context = self._plan_execution_request_context(request, domain)
        return builder(replace(request, domain=domain, context=domain_context))

    def _plan_execution_request_context(
        self,
        request: CopilotResearchCardRequest,
        domain: str,
    ) -> CopilotRequestContext:
        domain_context = self._synthesis_scope_context_for_domain(request, domain) or request.context
        domain_context = replace(domain_context, current_tab=domain)
        if domain == "commodities":
            domain_context = self._with_referenced_commodity_instruments(
                domain_context,
                self._referenced_commodity_instrument_ids(request),
            )

        if domain == "fundamentals" and not self._context_has_fundamentals_ticker(domain_context):
            ticker = self._first_plan_entity_id(request, "ticker")
            if ticker:
                domain_context = replace(domain_context, fundamentals_ticker=ticker)
        if domain == "iv":
            ticker = self._first_plan_entity_id(request, "ticker")
            if ticker:
                state = dict(domain_context.iv_state or {})
                state.setdefault("target_symbol", ticker)
                domain_context = replace(domain_context, iv_state=state)

        return domain_context

    @staticmethod
    def _synthesis_scope_context_for_domain(
        request: CopilotResearchCardRequest,
        domain: str,
    ) -> CopilotRequestContext | None:
        if request.synthesis is None:
            return None
        for scope in request.synthesis.included_scopes:
            if str(scope.domain or "").strip() == domain:
                return scope.context
        return None

    @staticmethod
    def _context_has_fundamentals_ticker(context: CopilotRequestContext) -> bool:
        if str(context.fundamentals_ticker or "").strip():
            return True
        if isinstance(context.fundamentals_state, dict):
            return bool(
                str(
                    context.fundamentals_state.get("ticker")
                    or context.fundamentals_state.get("selected_ticker")
                    or ""
                ).strip()
            )
        return False

    def _first_plan_entity_id(
        self,
        request: CopilotResearchCardRequest,
        kind: str,
    ) -> str | None:
        for entity in self._extract_plan_entities(str(request.prompt or ""), request.context):
            if entity.kind == kind and str(entity.id or "").strip():
                return str(entity.id).strip()
        return None

    def _default_plan_execution_arguments(
        self,
        tool_name: str,
        context: CopilotContextBundle,
    ) -> dict[str, Any] | None:
        if tool_name in {"run_macro_series_analysis", "run_crypto_token_analysis", "read_working_analysis"}:
            return self._working_evidence_arguments(tool_name, str(context.tool_state.get("prompt") or ""))
        if tool_name in copilot_macro_country_tools.CROSS_COUNTRY_TOOLS:
            visible = context.summary_data.get("visible_view") if isinstance(context.summary_data, dict) else None
            return copilot_macro_country_tools.default_arguments(
                tool_name, str(context.tool_state.get("prompt") or ""), visible if isinstance(visible, dict) else None)
        if tool_name == "get_macro_series_history_summary":
            for card in context.summary_data.get("snapshot_cards", []) or []:
                for metric in card.get("metrics", []) if isinstance(card, dict) else []:
                    series_id = metric.get("series_id") if isinstance(metric, dict) else None
                    if series_id:
                        return {
                            "series_id": series_id,
                            "region": context.summary_data.get("region"),
                        }
            return None
        if tool_name == "get_synthesis_domain_context":
            included_domains = context.summary_data.get("included_domains", []) or []
            return {"domain": included_domains[0]} if included_domains else None
        if tool_name == "run_fundamentals_reverse_valuation":
            return {"ticker": context.summary_data.get("ticker")}
        if tool_name == "run_strategy_lab_backtest":
            return {"result_kind": "auto"}
        if tool_name == "run_strategy_lab_portfolio_backtest":
            return self._default_strategy_lab_portfolio_arguments(context)
        if tool_name == "run_prediction_market_comparison":
            return self._explicit_prediction_comparison_arguments(str(context.tool_state.get("prompt") or ""))
        if tool_name == "run_research_scope_analysis":
            return self._default_research_scope_analysis_arguments(context)
        if tool_name == "run_research_basket_analysis":
            return self._explicit_research_basket_arguments(str(context.tool_state.get("prompt") or ""))
        if tool_name == "inspect_equity_research_context":
            research = context.summary_data.get("research")
            operator = context.summary_data.get("research_operator")
            symbol = None
            if isinstance(research, dict):
                symbol = research.get("primary_symbol") or (
                    research.get("scope") or {}
                ).get("primary_symbol")
            if not symbol and isinstance(operator, dict):
                symbol = (operator.get("scope") or {}).get("primary_symbol")
            return {"symbol": symbol, "max_rows": 8}
        if tool_name == "run_hypothetical_portfolio_comparison":
            return self._default_hypothetical_portfolio_arguments(context)
        if tool_name == "draft_options_strategy":
            return self._default_options_strategy_arguments(context)
        if tool_name == "run_options_realized_implied_comparison":
            return {
                "symbol": context.summary_data.get("target_symbol"),
                "max_expiries": 6,
                "depth_preset": "compact",
                "market_data_mode": None,
            }
        if tool_name == "inspect_options_structure":
            return {
                "symbol": context.summary_data.get("target_symbol"),
                "expiry": None,
                "max_expiries": 6,
            }
        if tool_name == "inspect_commodity_curve_fundamentals":
            commodity_summary = context.summary_data.get("commodities")
            return {
                "instrument_id": (
                    commodity_summary.get("selected_instrument_id")
                    if isinstance(commodity_summary, dict)
                    else context.summary_data.get("selected_instrument_id")
                ),
                "max_curve_nodes": 8,
                "max_inventory_points": 6,
            }
        if tool_name == "get_maritime_chokepoint_context":
            return {"chokepoint_id": None, "max_rows": 8}
        if tool_name == "get_maritime_route_context":
            return {"route_id": None, "max_rows": 8}
        if tool_name == "get_news_items_context":
            return {"limit": 8}
        if tool_name == "run_risk_contribution_analysis":
            temporary_portfolio = self._default_temporary_portfolio_arguments(context)
            return {
                "source_scope": "research" if temporary_portfolio else context.summary_data.get("workspace_mode"),
                "top_n": 10,
                "include_monte_carlo": True,
                "temporary_portfolio": temporary_portfolio,
            }
        if tool_name == "run_risk_scenario_analysis":
            prompt = str(context.summary_data.get("prompt") or context.tool_state.get("prompt") or "")
            scenario = self._extract_risk_scenario_arguments(prompt)
            temporary_portfolio = self._default_temporary_portfolio_arguments(context)
            return {
                **scenario,
                "source_scope": "research" if temporary_portfolio else context.summary_data.get("workspace_mode"),
                "temporary_portfolio": temporary_portfolio,
            }
        return {}

    def _explicit_dcf_mutation_arguments(
        self,
        request: CopilotResearchCardRequest,
    ) -> dict[str, Any] | None:
        """Extract only explicit supported percentages from a DCF mutation prompt."""
        prompt = str(request.prompt or "").strip()
        ticker = self._first_plan_entity_id(request, "ticker")
        if not prompt or not ticker:
            return None
        normalized = prompt.lower()
        scenario_id = next(
            (scenario for scenario in ("bear", "base", "bull") if re.search(rf"\b{scenario}\b", normalized)),
            "base",
        )
        field_patterns = {
            "revenue_growth_pct": r"\brevenue\s+growth(?:\s+assumption)?",
            "wacc_pct": r"\b(?:wacc|discount\s+rate)",
            "terminal_growth_pct": r"\bterminal\s+growth(?:\s+rate)?",
            "tax_rate_pct": r"\btax\s+rate",
            "ebit_margin_pct": r"\bebit\s+margin",
        }
        assumptions: dict[str, float] = {}
        for key, label_pattern in field_patterns.items():
            match = re.search(
                rf"{label_pattern}\s*(?:to|at|=|of)?\s*(-?\d+(?:\.\d+)?)\s*%",
                normalized,
            )
            if match:
                assumptions[key] = float(match.group(1)) / 100.0
        if not assumptions:
            return None
        return {
            "ticker": ticker,
            "scenario_id": scenario_id,
            "active_scenario_id": None,
            "assumptions": assumptions,
            "overrides": {},
            "rationale": prompt,
        }

    @staticmethod
    def _dcf_payload_from_model(model: Any) -> dict[str, Any]:
        return {
            "ticker": model.ticker,
            "active_scenario_id": model.active_scenario_id,
            "projection_years": list(model.projection_years),
            "scenarios": {
                scenario.scenario_id: {
                    "assumptions": dict(scenario.assumptions),
                    "overrides": {
                        key: list(values)
                        for key, values in dict(scenario.overrides).items()
                    },
                }
                for scenario in model.scenarios
            },
        }

    @staticmethod
    def _apply_dcf_mutation_payload(
        payload: dict[str, Any],
        *,
        scenario_id: str,
        active_scenario_id: str | None,
        assumptions: dict[str, Any],
        overrides: dict[str, list[float | None]],
    ) -> dict[str, Any]:
        proposed = deepcopy(payload)
        scenarios = proposed.setdefault("scenarios", {})
        if scenario_id not in scenarios:
            raise ValueError(f"Unsupported DCF scenario: {scenario_id}")
        scenario = scenarios[scenario_id]
        scenario_assumptions = scenario.setdefault("assumptions", {})
        for key, value in assumptions.items():
            normalized_key = CopilotService._normalize_dcf_assumption_key(str(key))
            if normalized_key not in scenario_assumptions:
                continue
            default_value = scenario_assumptions[normalized_key]
            if isinstance(default_value, list):
                scenario_assumptions[normalized_key] = (
                    list(value)
                    if isinstance(value, list)
                    else [value for _ in default_value]
                )
            else:
                scenario_assumptions[normalized_key] = value
        scenario_overrides = scenario.setdefault("overrides", {})
        for key, values in overrides.items():
            if isinstance(values, list):
                scenario_overrides[key] = list(values)
        if active_scenario_id:
            proposed["active_scenario_id"] = str(active_scenario_id).strip().lower()
        return proposed

    @staticmethod
    def _normalize_dcf_assumption_key(key: str) -> str:
        normalized = key.strip().lower()
        aliases = {
            "revenue_growth": "revenue_growth_pct",
            "growth": "revenue_growth_pct",
            "terminal_growth": "terminal_growth_pct",
            "wacc": "wacc_pct",
            "discount_rate": "wacc_pct",
            "tax_rate": "tax_rate_pct",
            "ebit_margin": "ebit_margin_pct",
        }
        return aliases.get(normalized, normalized)

    @staticmethod
    def _build_dcf_mutation_diff(
        current_model: Any,
        proposed_model: Any,
        current_payload: dict[str, Any],
        proposed_payload: dict[str, Any],
        scenario_id: str,
    ) -> list[CopilotMutationDiffEntry]:
        diff: list[CopilotMutationDiffEntry] = []
        if current_payload.get("active_scenario_id") != proposed_payload.get("active_scenario_id"):
            diff.append(
                CopilotMutationDiffEntry(
                    path="active_scenario_id",
                    label="Active Scenario",
                    before=current_payload.get("active_scenario_id"),
                    after=proposed_payload.get("active_scenario_id"),
                    change_type="update",
                )
            )
        current_scenario = dict(current_payload.get("scenarios", {})).get(scenario_id, {})
        proposed_scenario = dict(proposed_payload.get("scenarios", {})).get(scenario_id, {})
        current_assumptions = dict(current_scenario.get("assumptions", {}))
        proposed_assumptions = dict(proposed_scenario.get("assumptions", {}))
        for key, after_value in proposed_assumptions.items():
            before_value = current_assumptions.get(key)
            if before_value != after_value:
                diff.append(
                    CopilotMutationDiffEntry(
                        path=f"scenarios.{scenario_id}.assumptions.{key}",
                        label=CopilotService._dcf_field_label(key),
                        before=before_value,
                        after=after_value,
                        unit=CopilotService._dcf_field_unit(key),
                        change_type="update",
                    )
                )
        current_overrides = dict(current_scenario.get("overrides", {}))
        proposed_overrides = dict(proposed_scenario.get("overrides", {}))
        for key, after_value in proposed_overrides.items():
            before_value = current_overrides.get(key)
            if before_value != after_value:
                diff.append(
                    CopilotMutationDiffEntry(
                        path=f"scenarios.{scenario_id}.overrides.{key}",
                        label=f"{CopilotService._dcf_field_label(key)} Override",
                        before=before_value,
                        after=after_value,
                        unit=CopilotService._dcf_field_unit(key),
                        change_type="update",
                    )
                )
        current_summary = next(
            (scenario.summary for scenario in current_model.scenarios if scenario.scenario_id == scenario_id),
            None,
        )
        proposed_summary = next(
            (scenario.summary for scenario in proposed_model.scenarios if scenario.scenario_id == scenario_id),
            None,
        )
        if current_summary is not None and proposed_summary is not None:
            for key, label in (
                ("implied_value_per_share", "Implied Value / Share"),
                ("upside_downside_pct", "Upside / Downside"),
                ("enterprise_value", "Enterprise Value"),
            ):
                before_value = getattr(current_summary, key, None)
                after_value = getattr(proposed_summary, key, None)
                if before_value != after_value:
                    diff.append(
                        CopilotMutationDiffEntry(
                            path=f"scenarios.{scenario_id}.summary.{key}",
                            label=label,
                            before=before_value,
                            after=after_value,
                            unit="percent" if key.endswith("_pct") else "currency",
                            change_type="derived",
                        )
                    )
        return diff

    @staticmethod
    def _render_mutation_diff(diff: list[CopilotMutationDiffEntry]) -> list[str]:
        return [
            f"{item.label}: {CopilotService._format_diff_value(item.before, item.unit)} -> {CopilotService._format_diff_value(item.after, item.unit)}"
            for item in diff
        ]

    @staticmethod
    def _dcf_field_label(key: str) -> str:
        labels = {
            "revenue_growth_pct": "Revenue Growth",
            "ebit_margin_pct": "EBIT Margin",
            "tax_rate_pct": "Tax Rate",
            "da_pct_revenue": "D&A / Revenue",
            "capex_pct_revenue": "Capex / Revenue",
            "nwc_pct_incremental_revenue": "NWC / Incremental Revenue",
            "share_change_pct": "Share Count Change",
            "wacc_pct": "WACC",
            "terminal_growth_pct": "Terminal Growth",
            "revenue": "Revenue",
            "ebit": "EBIT",
            "taxes": "Taxes",
            "depreciation_and_amortization": "D&A",
            "capital_expenditures": "Capex",
            "change_in_nwc": "Change In NWC",
            "free_cash_flow": "Free Cash Flow",
        }
        return labels.get(key, key.replace("_", " ").title())

    @staticmethod
    def _dcf_field_unit(key: str) -> str | None:
        if key.endswith("_pct") or "_pct_" in key:
            return "percent"
        if key in {
            "revenue",
            "ebit",
            "taxes",
            "depreciation_and_amortization",
            "capital_expenditures",
            "change_in_nwc",
            "free_cash_flow",
            "enterprise_value",
        }:
            return "currency"
        return None

    @staticmethod
    def _format_diff_value(value: Any, unit: str | None) -> str:
        if isinstance(value, list):
            return "[" + ", ".join(CopilotService._format_diff_value(item, unit) for item in value[:6]) + (", ..." if len(value) > 6 else "") + "]"
        if value is None:
            return "None"
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            return str(value)
        if unit == "percent":
            return f"{numeric * 100:.1f}%"
        if unit == "currency":
            return f"{numeric:,.2f}"
        return f"{numeric:.4g}"

    @staticmethod
    def _build_plan_execution_card(
        plan: CopilotResearchPlan,
        executed_domains: list[str],
        skipped_domains: list[str],
        sources: list[CopilotSourceRef],
        warnings: list[str],
    ) -> ResearchCard:
        evidence_refs = [source.source_id for source in sources[:8]]
        intent_label = plan.intent.replace("_", " ")
        executed_label = ", ".join(domain.replace("_", " ") for domain in executed_domains) or "none"
        skipped_label = ", ".join(domain.replace("_", " ") for domain in skipped_domains) or "none"
        claims = []
        if evidence_refs:
            claims.append(
                ResearchClaim(
                    claim="Gamma executed bounded read-only tools for the selected research plan.",
                    evidence_refs=evidence_refs,
                )
            )
        return ResearchCard(
            title=f"Executed Research Plan: {intent_label}",
            hypothesis=(
                f"The request maps to a {plan.depth_profile} plan with "
                f"{len(plan.domain_plan)} planned domain steps."
            ),
            rationale=(
                f"Executed domains: {executed_label}. Skipped domains: {skipped_label}. "
                "Skipped steps indicate missing loaded Gamma context or unavailable approved providers."
            ),
            required_data=[
                item.domain
                for item in plan.domain_plan
                if item.domain not in skipped_domains
            ],
            proposed_test="Use the persisted tool trace as the source snapshot before synthesis or memo generation.",
            confounders=warnings[:6],
            next_steps=[
                "Review warnings for missing loaded contexts.",
                "Run synthesis after loading skipped domain state if the gaps matter.",
            ],
            caveats=[
                "This first-pass executor calls Gamma-owned read-only tools only.",
                "It does not fetch general web context or apply local research-state changes.",
            ],
            source_backed_claims=claims,
            inferred_claims=[
                "Tool outputs still need model synthesis before they become a final research conclusion."
            ],
        )

    @staticmethod
    def _build_operator_execution_card(
        plan: CopilotOperatorPlan,
        executed_steps: list[str],
        skipped_steps: list[str],
        sources: list[CopilotSourceRef],
        warnings: list[str],
    ) -> ResearchCard:
        evidence_refs = [source.source_id for source in sources[:10]]
        step_lookup = {step.step_id: step for step in plan.steps}
        executed_labels = [
            step_lookup[step_id].title
            for step_id in executed_steps
            if step_id in step_lookup
        ]
        skipped_labels = [
            step_lookup[step_id].title
            for step_id in skipped_steps
            if step_id in step_lookup
        ]
        claims = []
        if evidence_refs:
            claims.append(
                ResearchClaim(
                    claim="Gamma executed automatic read-only Research Operator steps and preserved the source trace.",
                    evidence_refs=evidence_refs,
                )
            )
        return ResearchCard(
            title=f"Executed Research Operator Plan: {plan.intent.replace('_', ' ')}",
            hypothesis=(
                f"The request maps to a {plan.depth_profile} Research Operator plan with "
                f"{len(plan.steps)} planned step(s)."
            ),
            rationale=(
                f"Executed steps: {', '.join(executed_labels) or 'none'}. "
                f"Skipped steps: {', '.join(skipped_labels) or 'none'}."
            ),
            required_data=[step.domain for step in plan.steps],
            proposed_test="Review the operator trace and generated warnings before turning this into a final memo or saved research artifact.",
            confounders=warnings[:8],
            next_steps=[
                "Inspect the tool traces for exact inputs and outputs.",
                "Load missing domain state if any operator step was skipped.",
                "Confirm any durable local research-state mutation separately.",
            ],
            caveats=[
                "This executor runs automatic read-only operator steps only.",
                "Custom shock repricing and confirmed state mutations are gated for later operator slices.",
            ],
            source_backed_claims=claims,
            inferred_claims=[
                "The operator output is an analytical workup, not an investment decision or execution instruction."
            ],
        )

    @classmethod
    def _normalize_result_sources(cls, result: CopilotResearchCardResult) -> CopilotResearchCardResult:
        normalized = replace(
            result,
            sources=[
                replace(source, retrieved_at=cls._coerce_source_datetime(source.retrieved_at))
                for source in result.sources
            ],
        )
        return resolve_result_evidence(normalized)

    @staticmethod
    def _coerce_source_datetime(value: Any) -> datetime | None:
        if isinstance(value, datetime):
            return value
        if not value:
            return None
        try:
            return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            return None

    def list_sessions(self, *, include_archived: bool = False, search: str | None = None) -> list[CopilotSession]:
        return self.store.list_sessions(include_archived=include_archived, search=search) if self.store is not None else []

    def promote_shelf(
        self,
        request: CopilotShelfPromotionRequest,
    ) -> CopilotShelfPromotion:
        if self.store is None:
            return CopilotShelfPromotion(
                promotion_id="promotion_unavailable",
                contract_version="copilot.shelf-promotion.v1",
                status="unavailable",
                source_session_id=request.source_session_id,
                source_domain=request.source_domain,
                context_fingerprint=request.context_fingerprint,
                selected_scope_domains=list(request.selected_scope_domains),
                role=request.role,
                selected_profile=request.selected_profile,
                message="Copilot local persistence is unavailable.",
            )
        return self.store.promote_shelf(request)

    def diagnostics(self) -> CopilotDiagnostics:
        if self.model_policy.provider is not self.provider:
            self.model_policy = CopilotModelPolicy.from_environment(self.provider)
        last_error: CopilotSafeProviderError | None = None
        if self.store is not None:
            sessions = self.store.list_sessions(include_archived=True)
            turns: list[CopilotTurn] = []
            for session in sessions[:25]:
                turns.extend(self.store.list_turns(session.session_id))
            for turn in sorted(turns, key=lambda item: item.created_at, reverse=True):
                if turn.safe_provider_error is not None:
                    last_error = turn.safe_provider_error
                    break
        return self.model_policy.diagnostics(last_error=last_error)

    def list_turns(self, session_id: str) -> list[CopilotTurn]:
        return self.store.list_turns(session_id) if self.store is not None else []

    def list_context_snapshots(self, session_id: str):
        return self.store.list_context_snapshots(session_id) if self.store is not None else []

    def list_memos(self, session_id: str | None = None) -> list[CopilotMemo]:
        return self.store.list_memos(session_id) if self.store is not None else []

    def list_artifacts(self, session_id: str | None = None) -> list[CopilotArtifact]:
        return self.store.list_artifacts(session_id) if self.store is not None else []

    def list_working_analyses(
        self,
        session_id: str | None = None,
        *,
        include_inactive: bool = True,
    ) -> list[CopilotWorkingAnalysis]:
        if self.store is None:
            return []
        return self.store.list_working_analyses(
            session_id,
            include_inactive=include_inactive,
        )

    def get_working_analysis(self, analysis_id: str) -> CopilotWorkingAnalysis | None:
        return self.store.get_working_analysis(analysis_id) if self.store is not None else None

    def materialize_working_analysis(self, analysis_id: str) -> CopilotWorkingAnalysis:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        analysis = self.store.get_working_analysis(analysis_id)
        if analysis is None:
            return self.store.materialize_working_analysis(analysis_id)
        supported_targets = {
            *((tab, mode, EVIDENCE_CONTRACT) for _, tab, mode, _ in EVIDENCE_TARGETS.values()),
            ("equity_research", "scope_analysis", "copilot.research-scope-working-analysis.v1"),
            ("prediction_markets", "compare", "copilot.prediction-comparison-working-analysis.v1"),
            ("fundamentals", "reverse_valuation", "copilot.fundamentals-working-analysis.v1"),
            ("risk", "overview", "copilot.risk-working-analysis.v1"),
            ("risk", "scenarios", "copilot.risk-working-analysis.v1"),
            ("iv", "realized_implied", "copilot.options-working-analysis.v1"),
            ("iv", "strategies", "copilot.options-strategy-working-analysis.v1"),
            (
                "strategy_lab",
                "composer",
                "copilot.strategy-lab-working-analysis.v1",
            ),
            (
                "strategy_lab",
                "script",
                "copilot.strategy-lab-script-working-analysis.v1",
            ),
        }
        materialization = analysis.materialization
        if materialization.get("payload_contract") == EVIDENCE_CONTRACT:
            evidence_target = EVIDENCE_TARGETS.get(analysis.tool_id)
            if (evidence_target is None or analysis.analysis_type != "retained_evidence"
                    or evidence_target[1:3] != (analysis.owning_tab, analysis.owning_mode)
                    or not isinstance(analysis.outputs.get("result"), dict)
                    or not isinstance(analysis.outputs.get("sources"), list)):
                raise ValueError("Copilot retained evidence does not match its owning analytical tool.")
        target = (
            str(materialization.get("target_tab") or analysis.owning_tab),
            str(materialization.get("target_mode") or analysis.owning_mode),
            str(materialization.get("payload_contract") or ""),
        )
        if (
            target not in supported_targets
            or target[0] != analysis.owning_tab
            or target[1] != analysis.owning_mode
            or materialization.get("durable") is not False
        ):
            raise ValueError("Copilot working analysis has an unsupported materialization target.")
        return self.store.materialize_working_analysis(analysis_id)

    def discard_working_analysis(self, analysis_id: str) -> CopilotWorkingAnalysis:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        return self.store.discard_working_analysis(analysis_id)

    def storage_status(self) -> CopilotStorageStatus:
        if self.store is None:
            return CopilotStorageStatus(current_schema_version=0)
        return self.store.storage_status()

    def create_memo(
        self,
        *,
        session_id: str,
        title: str | None = None,
        notes: str | None = None,
        source_turn_ids: list[str] | None = None,
    ) -> CopilotMemo:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        return self.store.create_memo(
            session_id=session_id,
            title=title,
            notes=notes,
            source_turn_ids=source_turn_ids,
        )

    def create_session(
        self,
        *,
        title: str | None = None,
        session_id: str | None = None,
    ) -> CopilotSession:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        return self.store.create_session(title=title, session_id=session_id)

    def archive_session(self, session_id: str) -> CopilotSession:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        return self.store.archive_session(session_id)

    def restore_session(self, session_id: str) -> CopilotSession:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        return self.store.restore_session(session_id)

    def rename_session(
        self,
        session_id: str,
        *,
        title: str,
        expected_updated_at: datetime | None = None,
    ) -> CopilotSession:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        return self.store.rename_session(
            session_id,
            title=title,
            expected_updated_at=expected_updated_at,
        )

    def delete_session(self, session_id: str, *, confirmation: str) -> CopilotDeleteResult:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        with self._approval_lock:
            run_ids = {mutation.run_id for mutation in self.store.list_mutations(session_id) if mutation.run_id}
            deleted = self.store.delete_session(session_id, confirmation=confirmation)
            with self._runs_lock:
                for run_id in run_ids:
                    handle = self._runs.pop(run_id, None)
                    if handle is not None:
                        with handle.condition:
                            handle.cancel_event.set()
                            handle.terminal = True
                            handle.condition.notify_all()
            return deleted

    def create_artifact(
        self,
        *,
        session_id: str,
        artifact_type: str,
        template: str,
        title: str | None = None,
        body: str | None = None,
        source_turn_ids: list[str] | None = None,
        source_memo_ids: list[str] | None = None,
    ) -> CopilotArtifact:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        return self.store.create_artifact(
            session_id=session_id,
            artifact_type=artifact_type,
            template=template,
            title=title,
            body=body,
            source_turn_ids=source_turn_ids,
            source_memo_ids=source_memo_ids,
        )

    def update_artifact(
        self,
        artifact_id: str,
        *,
        title: str | None = None,
        body: str | None = None,
        expected_updated_at: datetime | None = None,
    ) -> CopilotArtifact:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        return self.store.update_artifact(
            artifact_id,
            title=title,
            body=body,
            expected_updated_at=expected_updated_at,
        )

    def duplicate_artifact(self, artifact_id: str, *, title: str | None = None) -> CopilotArtifact:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        return self.store.duplicate_artifact(artifact_id, title=title)

    def delete_artifact(self, artifact_id: str, *, confirmation: str) -> CopilotDeleteResult:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        return self.store.delete_artifact(artifact_id, confirmation=confirmation)

    def export_artifact_markdown(self, artifact_id: str) -> str:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        return self.store.export_artifact_markdown(artifact_id)

    def update_memo(self, memo_id: str, *, title: str | None = None, body: str | None = None) -> CopilotMemo:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        return self.store.update_memo(memo_id, title=title, body=body)

    def export_memo_markdown(self, memo_id: str) -> str:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        return self.store.export_artifact_markdown(memo_id)

    def generate_research_report(
        self,
        *,
        session_id: str,
        title: str | None = None,
        notes: str | None = None,
        source_turn_ids: list[str] | None = None,
        source_memo_ids: list[str] | None = None,
    ) -> CopilotResearchReport:
        if self.store is None:
            raise ValueError("Copilot persistence is not configured.")
        session = self.store.get_session(session_id)
        if session is None:
            raise ValueError(f"Copilot session not found: {session_id}")
        return CopilotReportService.generate_report(
            session=session,
            turns=self.store.list_turns(session.session_id),
            memos=self.store.list_memos(session.session_id),
            title=title,
            notes=notes,
            source_turn_ids=source_turn_ids,
            source_memo_ids=source_memo_ids,
        )

    def export_research_report_markdown(
        self,
        *,
        session_id: str,
        title: str | None = None,
        notes: str | None = None,
        source_turn_ids: list[str] | None = None,
        source_memo_ids: list[str] | None = None,
    ) -> str:
        report = self.generate_research_report(
            session_id=session_id,
            title=title,
            notes=notes,
            source_turn_ids=source_turn_ids,
            source_memo_ids=source_memo_ids,
        )
        return CopilotReportService.export_markdown(report)

    @staticmethod
    def _extract_plan_entities(
        prompt: str,
        context: CopilotRequestContext,
    ) -> list[CopilotResearchPlanEntity]:
        if CopilotService._prompt_requests_prediction_comparison(prompt):
            # Venue contract tokens are case-sensitive IDs, not public-company tickers.
            return [
                CopilotResearchPlanEntity(kind="prediction_market", id=market_id, label=market_id, confidence=1.0)
                for market_id in dict.fromkeys(re.findall(r"\b(?:polymarket|kalshi):[A-Za-z0-9][A-Za-z0-9_.-]*", prompt))
            ]
        entities: list[CopilotResearchPlanEntity] = []
        seen: set[tuple[str, str]] = set()

        def add_entity(kind: str, entity_id: str, label: str | None = None, confidence: float = 0.75) -> None:
            normalized_id = entity_id.strip().upper() if kind == "ticker" else entity_id.strip().lower()
            if not normalized_id:
                return
            key = (kind, normalized_id)
            if key in seen:
                return
            seen.add(key)
            entities.append(
                CopilotResearchPlanEntity(
                    kind=kind,
                    id=normalized_id,
                    label=label or normalized_id,
                    confidence=confidence,
                )
            )

        for match in extract_explicit_equity_tickers(prompt):
            add_entity("ticker", match, confidence=0.72)

        if context.fundamentals_ticker:
            add_entity("ticker", context.fundamentals_ticker, confidence=0.9)
        if context.crypto_token_id:
            add_entity("crypto_token", context.crypto_token_id, confidence=0.85)
        if context.prediction_market_id:
            add_entity("prediction_market", context.prediction_market_id, confidence=0.85)

        prompt_lower = prompt.lower()
        commodity_terms = {
            "oil": "oil",
            "crude": "oil",
            "brent": "brent",
            "wti": "wti",
            "gas": "natural_gas",
            "gold": "gold",
            "copper": "copper",
        }
        for term, entity_id in commodity_terms.items():
            if re.search(rf"\b{re.escape(term)}\b", prompt_lower):
                add_entity("commodity", entity_id, term.title(), confidence=0.8)

        return entities

    @staticmethod
    def _infer_depth_profile(prompt: str) -> str:
        if CopilotService._extract_user_directed_domains(prompt) or any(
            term in prompt for term in ("use only", "only use", "just use", "only run", "run only")
        ):
            return "user_directed"
        if any(term in prompt for term in ("deep", "full", "comprehensive", "report", "memo")):
            return "deep"
        if any(term in prompt for term in ("quick", "brief", "fast", "summary")):
            return "quick"
        return "standard"

    @staticmethod
    def _extract_user_directed_domains(prompt: str) -> list[str]:
        prompt = prompt.lower()
        if not prompt.strip():
            return []
        if re.search(
            r"\b(?:use|using)\s+(the\s+)?relevant\s+gamma\s+domains?\b",
            prompt,
        ):
            return []
        explicit_markers = (
            "use ",
            "using ",
            "run ",
            "only ",
            "just ",
            "from ",
            "with ",
        )
        if not any(marker in prompt for marker in explicit_markers):
            return []

        domain_terms: dict[str, tuple[str, ...]] = {
            "portfolio": ("portfolio", "book", "positions"),
            "risk": ("risk", "var", "cvar", "scenario"),
            "macro": ("macro", "rates", "fed", "cpi", "inflation"),
            "commodities": ("commodities", "commodity", "oil", "crude", "gold", "copper"),
            "maritime": ("sealanes", "maritime", "shipping", "route", "chokepoint", "ais"),
            "prediction_markets": ("prediction market", "prediction markets", "polymarket", "kalshi"),
            "crypto": ("crypto", "token", "dex", "on-chain", "onchain"),
            "research": ("scope", "scope analysis", "research scope"),
            "fundamentals": ("fundamentals", "dcf", "filings", "financials"),
            "equity_research": ("equity research", "equities", "stocks", "benchmark"),
            "strategy_lab": ("strategy lab", "strategy", "backtest"),
            "iv": ("options", "iv", "vol", "skew"),
            "external_context": ("external context", "news", "recent news", "headlines"),
        }
        only_match = re.search(
            r"\bonly\s+(.+?)(?=\s+(?:for|about|on|to)\b|$)",
            prompt,
        )
        if only_match:
            selected_text = only_match.group(1)
            directed = [
                domain
                for domain, terms in domain_terms.items()
                if any(
                    re.search(rf"\b{re.escape(term)}\b", selected_text)
                    for term in terms
                )
            ]
            if directed:
                return directed
        domains: list[str] = []
        for domain, terms in domain_terms.items():
            if any(re.search(rf"\b{re.escape(term)}\b", prompt) for term in terms):
                domains.append(domain)
        return domains

    @staticmethod
    def _infer_plan_intent(
        prompt: str,
        entities: list[CopilotResearchPlanEntity],
        context: CopilotRequestContext,
        *,
        raw_prompt: str | None = None,
    ) -> str:
        has_ticker = any(entity.kind == "ticker" for entity in entities)
        has_rate_context = bool(
            re.search(r"\b(?:rate|rates|fed|cpi|inflation|yield)\b", prompt)
        )
        has_portfolio_context = "portfolio" in prompt or context.current_tab == "portfolio"
        has_oil_context = any(term in prompt for term in ("oil", "crude", "brent", "wti"))

        if CopilotService._prompt_requests_script_workflow(prompt, context):
            return "research_script_workflow"
        evidence_intent = CopilotService._working_evidence_intent(prompt)
        if evidence_intent:
            return evidence_intent
        if CopilotService._prompt_requests_prediction_comparison(prompt):
            return "prediction_market_comparison"
        if CopilotService._prompt_requests_research_basket(prompt):
            return "research_basket_analysis"
        if CopilotService._prompt_requests_options_strategy_draft(prompt, context):
            return "options_strategy_draft"
        if CopilotService._prompt_requests_strategy_lab_portfolio(prompt, context):
            return "strategy_lab_portfolio_backtest"
        if CopilotService._prompt_requests_hypothetical_portfolio(prompt):
            return "hypothetical_portfolio_comparison"
        if has_portfolio_context and has_rate_context:
            return "portfolio_rate_shock_research"
        if has_oil_context:
            return "commodity_macro_research"
        if has_ticker and has_rate_context:
            return "single_company_event_research"
        if has_ticker:
            return "single_company_research"
        # Comercio de bienes entre economías o una comparación entre países: datos oficiales de
        # Trade Partners y Country Compare, antes que el marco de eventos de tipos e inflación.
        # Texto original: los códigos de país ("US", "UK") solo cuentan en mayúsculas.
        if copilot_macro_country_tools.prompt_requests_cross_country_research(raw_prompt or prompt):
            return "macro_cross_country_research"
        if has_rate_context:
            return "macro_event_research"
        if context.current_tab and context.current_tab not in {"copilot", "synthesis"}:
            return "active_context_research"
        return "cross_domain_research"

    def _build_domain_plan(
        self,
        *,
        intent: str,
        prompt: str,
        depth_profile: str,
        target_entities: list[CopilotResearchPlanEntity],
        request: CopilotResearchCardRequest,
    ) -> list[CopilotResearchPlanDomain]:
        domain_plan: list[CopilotResearchPlanDomain] = []
        seen: set[str] = set()

        def add(
            domain: str,
            depth: str,
            reason: str,
            *,
            action_type: str = "read_context",
            planned_tools: list[str] | None = None,
            required_context: list[str] | None = None,
        ) -> None:
            if domain in seen:
                return
            seen.add(domain)
            tools = self._default_plan_tools(domain) if planned_tools is None else planned_tools
            if domain == "macro" and planned_tools is None:
                # Las herramientas de Country Compare y Trade Partners solo entran cuando la petición
                # (o la vista visible a la que se refiere) las pide; no amplían cualquier plan Macro.
                tools = [*tools, *copilot_macro_country_tools.planned_cross_country_tools(
                    str(request.prompt or prompt), self._macro_mode_for_plan(request))]
            provider_calls = self._estimated_provider_calls(domain, tools)
            domain_plan.append(
                CopilotResearchPlanDomain(
                    domain=domain,
                    depth=depth,
                    reason=reason,
                    action_type=action_type,
                    planned_tools=tools,
                    required_context=required_context or [],
                    estimated_tool_calls=len(tools),
                    estimated_provider_calls=provider_calls,
                    estimated_latency_ms=self._estimated_domain_latency_ms(depth, len(tools), provider_calls),
                )
            )

        # La idea seleccionada como contexto va la primera: si la petición se refiere a ella, el
        # Operator la revisa aunque el resto del plan salga de otra intención, y el presupuesto
        # de dominios nunca la deja fuera (GUA-20261124-9).
        if self._prompt_refers_to_open_idea(prompt, request):
            add(
                "ideas",
                "medium" if depth_profile != "quick" else "light",
                "The request refers to the idea selected as context; Gamma reviews it from its own record and tracking.",
            )

        if intent in {"macro_series_analysis", "crypto_token_analysis", "retained_analysis_research"}:
            domain, tool = {
                "macro_series_analysis": ("macro", "run_macro_series_analysis"),
                "crypto_token_analysis": ("crypto", "run_crypto_token_analysis"),
                "retained_analysis_research": ("synthesis", "read_working_analysis"),
            }[intent]
            add(domain, "deep", "Use exact requested identifiers and retain evidence without preloading a tab.",
                action_type="read_context" if tool == "read_working_analysis" else "run_analysis", planned_tools=[tool])
            if re.search(r"\bmacro series\b", prompt, re.I):
                add("macro", "deep", "Compare the retained result with an exact requested macro series.",
                    action_type="run_analysis", planned_tools=["run_macro_series_analysis"])
            if re.search(r"\bcrypto token\b", prompt, re.I):
                add("crypto", "deep", "Compare retained evidence with the requested token analysis.",
                    action_type="run_analysis", planned_tools=["run_crypto_token_analysis"])
        elif intent == "research_script_workflow":
            planned_tools: list[str] = []
            if self._prompt_requests_script_draft(prompt):
                planned_tools.append("strategy_lab.draft_research_script")
                planned_tools.extend(["strategy_lab.script_read_inputs", "strategy_lab.script_draft_from_bundle"])
            if re.search(r"\b(?:discover|find|search)\b", prompt):
                planned_tools.append("strategy_lab.script_discover")
            if script_acquisition_authorized(prompt):
                planned_tools.extend(["strategy_lab.script_discover", "strategy_lab.script_inspect", "strategy_lab.script_add_input", "strategy_lab.script_read_inputs"])
            if self._prompt_requests_script_execution(prompt, request.context):
                planned_tools.append("strategy_lab.run_research_script")
            add(
                "strategy_lab",
                "deep",
                (
                    "The current turn explicitly requests a bounded Research Script workflow; "
                    "Gamma must preserve immutable source, input, and run identities."
                ),
                action_type=(
                    "run_analysis"
                    if planned_tools == ["strategy_lab.run_research_script"]
                    else "draft_change"
                ),
                planned_tools=list(dict.fromkeys(planned_tools)),
                required_context=["script_state", "authorized_input_references"],
            )
        elif intent == "research_basket_analysis":
            add("research", "deep", "Analyze the exact requested research basket without active-scope substitution.",
                action_type="run_analysis", planned_tools=["run_research_basket_analysis"],
                required_context=["positions", "benchmark_symbol", "lookback_days"])
        elif intent == "prediction_market_comparison":
            add(
                "prediction_markets", "deep",
                "Compare the exact requested contracts and window without adding a selected or related contract.",
                action_type="run_analysis", planned_tools=["run_prediction_market_comparison"],
                required_context=["market_ids", "range", "resolution_minutes"],
            )
        elif intent == "strategy_lab_portfolio_backtest":
            add(
                "strategy_lab",
                "deep",
                (
                    "The current turn explicitly requests a temporary Strategy Lab portfolio backtest; Gamma must preserve "
                    "the exact signed legs, benchmark, lookback, and minimum-overlap assumptions."
                ),
                action_type="run_analysis",
                planned_tools=["run_strategy_lab_portfolio_backtest"],
                required_context=[
                    "signed_listed_legs",
                    "benchmark_symbol",
                    "lookback_days",
                    "min_observations",
                ],
            )
        elif intent == "options_strategy_draft":
            add(
                "iv",
                "deep",
                (
                    "The current turn explicitly requests a temporary option-set draft; Gamma must preserve "
                    "the exact underlying, expiry, strike, side, and ratio while resolving provider marks."
                ),
                action_type="run_analysis",
                planned_tools=["draft_options_strategy"],
                required_context=["underlying_symbol", "option_legs", "provider_priced_surface"],
            )
        elif depth_profile == "user_directed" and intent != "hypothetical_portfolio_comparison":
            directed_domains = self._extract_user_directed_domains(prompt)
            if not directed_domains:
                directed_domains = [self._resolve_domain(request)]
            for domain in directed_domains:
                add(domain, "medium", "The user explicitly named this Gamma domain or asked to use the active context.")
        elif intent == "single_company_research":
            add("fundamentals", "deep", "Single-company research needs filings, normalized statements, peers, DCF, and implied-expectation context.")
            add("equity_research", "medium", "Market and benchmark-relative context helps frame whether the company question is idiosyncratic or factor-driven.")
            add("iv", "medium", "Options context can surface event risk, term structure, and skew caveats if an options surface is available.")
            add("external_context", "light", "Recent news, filings, estimates, or transcript context can add freshness when approved providers are configured.")
        elif intent == "single_company_event_research":
            add("fundamentals", "medium", "Company-specific financial context remains relevant but should not dominate an event-week request.")
            add("macro", "deep", "CPI, Fed, inflation, and rates context are first-order drivers for the stated event lens.")
            add("iv", "deep", "Options term structure and implied move context are central to event-risk framing.")
            add("equity_research", "medium", "Benchmark and peer-relative behavior help separate company-specific movement from macro beta.")
            add("external_context", "medium", "Recent news, calendar, estimates, and filings should be fetched only through approved read-only providers.")
        elif intent == "macro_cross_country_research":
            add(
                "macro",
                "deep",
                "Official cross-country data (IMF IMTS goods trade; IMF WEO, OECD, BIS and Eurostat indicators) answers "
                "what changed between the named economies.",
                planned_tools=copilot_macro_country_tools.planned_cross_country_tools(
                    str(request.prompt or prompt), self._macro_mode_for_plan(request)),
                required_context=["economies"],
            )
            if copilot_macro_country_tools.prompt_asks_for_causes(prompt):
                add(
                    "external_context",
                    "light",
                    "The official data shows what changed, not why; dated news items can show policy events such as "
                    "tariffs, labelled separately from the data.",
                )
        elif intent == "macro_event_research":
            add("macro", "deep", "Official macro series, rates, policy, and event context are first-order for CPI/Fed research.")
            add(
                "prediction_markets",
                "medium",
                "Supported event-probability venues can add a separately labeled expectation signal when a related market is available.",
            )
            add(
                "external_context",
                "medium",
                "Item-level news provides time-stamped event context and remains distinct from official macro data and inference.",
            )
        elif intent == "commodity_macro_research":
            add("commodities", "deep", "Commodity workspace data should anchor the price, curve, spread, inventory, and event read.")
            add(
                "maritime",
                "deep",
                "Sealanes provides bounded route and chokepoint observations with explicit AIS and historical-coverage limits.",
            )
            add("macro", "medium", "Macro context helps separate demand, inflation, USD, and rates effects from commodity-specific supply signals.")
            add("prediction_markets", "medium", "Related event contracts can provide cross-market expectations around geopolitics, policy, or supply disruptions.")
            add("external_context", "medium", "Recent commodity and official event context can add freshness when provider-backed.")
        elif intent == "portfolio_rate_shock_research":
            add("portfolio", "deep", "Portfolio exposure, concentration, cash, and position context are required before interpreting rate sensitivity.")
            add("risk", "deep", "Risk contribution, coverage, correlation, and scenario tools should quantify the shock path.")
            add("macro", "deep", "Rates, policy path, curve, breakeven, and event context define the rate-shock scenario.")
        elif intent == "hypothetical_portfolio_comparison":
            add(
                "research",
                "deep",
                "The request asks Gamma to compare a hypothetical research portfolio against a benchmark using read-only historical analytics.",
                action_type="run_analysis",
                planned_tools=["run_hypothetical_portfolio_comparison"],
                required_context=["symbols", "weights", "benchmark_symbol"],
            )
            if self._prompt_requests_risk_scenario(prompt):
                add(
                    "risk",
                    "deep",
                    "The request specifies a Risk scenario for the temporary portfolio, so Gamma must preserve the same legs and weights while applying the typed shocks.",
                    action_type="run_analysis",
                    planned_tools=["run_risk_scenario_analysis"],
                    required_context=["temporary_portfolio", "scenario_shocks"],
                )
        elif intent == "active_context_research":
            active_domain = self._resolve_domain(request)
            add(active_domain, "medium" if depth_profile != "quick" else "light", "The request is anchored to the active Gamma context.")
            if request.synthesis is not None:
                add("synthesis", "medium", "The supplied synthesis scope should be used to compare already-loaded Gamma contexts.")
        else:
            add("synthesis", "medium", "The request is broad and should start from the selected loaded Gamma contexts.")
            add("macro", "light", "Macro is a useful default background lens for broad cross-domain research.")

        if depth_profile == "quick":
            return [
                self._with_plan_depth(item, "light" if item.depth in {"medium", "deep"} else item.depth)
                for item in domain_plan[:3]
            ]
        if depth_profile == "deep" and target_entities:
            return [
                self._with_plan_depth(item, "deep" if item.depth == "medium" else item.depth)
                for item in domain_plan
            ]
        return domain_plan

    @staticmethod
    def _macro_mode_for_plan(request: CopilotResearchCardRequest) -> str | None:
        """Modo visible de Macro: el del ámbito de síntesis Macro o, si no hay, el de la petición."""

        contexts: list[CopilotRequestContext] = []
        if request.synthesis is not None:
            contexts.extend(
                scope.context for scope in request.synthesis.included_scopes
                if str(scope.domain or "").strip() == "macro" and scope.context is not None
            )
        contexts.append(request.context)
        for context in contexts:
            macro = getattr(context, "macro", None)
            if macro is not None:
                return str(getattr(macro, "mode", "") or "") or None
        return None

    @staticmethod
    def _prompt_refers_to_open_idea(prompt: str, request: CopilotResearchCardRequest) -> bool:
        """La petición se refiere a la idea abierta ("this idea", "my idea", "the current idea").

        Solo cuenta si hay una idea seleccionada, en el contexto de la petición o en un ámbito
        de síntesis de Ideas. "A new idea on Nvidia" no se refiere a ella y sigue resolviendo
        el emisor.
        """
        contexts = [request.context]
        if request.synthesis is not None:
            contexts.extend(
                scope.context
                for scope in request.synthesis.included_scopes
                if str(scope.domain or "").strip() == "ideas"
            )
        if not any(str(getattr(context, "idea_id", None) or "").strip() for context in contexts if context is not None):
            return False
        return bool(
            re.search(
                r"\b(?:this|that|the|my|our)\s+(?:(?:current|open|opened|selected|active|tracked|trade|research)\s+)?idea\b",
                str(prompt or "").lower(),
            )
        )

    @staticmethod
    def _prompt_requests_script_workflow(
        prompt: str,
        context: CopilotRequestContext | None = None,
    ) -> bool:
        normalized = str(prompt or "").strip().lower()
        if re.search(r"\b(?:research\s+script|python\s+script|script\s+workflow)\b", normalized):
            return True
        script_state = (
            context.strategy_lab_state.get("script_state")
            if context is not None and isinstance(context.strategy_lab_state, dict)
            else None
        )
        return bool(
            isinstance(script_state, dict)
            and script_state.get("script_id")
            and re.search(r"\b(?:run|execute|edit|change|update|inspect|explain)\s+(?:it|this|the\s+script)\b", normalized)
        )

    @staticmethod
    def _prompt_requests_script_draft(prompt: str) -> bool:
        normalized = str(prompt or "").strip().lower()
        if not re.search(r"\b(?:research\s+script|python\s+script|script\s+workflow)\b", normalized):
            return False
        if (
            re.search(r"\b(?:summarize|explain|inspect|review)\b", normalized)
            and re.search(r"\b(?:completed|result|output|run)\b", normalized)
            and not re.search(r"\b(?:build|create|draft|write|author|edit|change|update|modify)\b", normalized)
        ):
            return False
        return bool(
            re.search(
                r"\b(?:build|create|draft|write|author|edit|change|update|modify|show)\b",
                normalized,
            )
        ) or not re.search(r"\b(?:run|execute)\b", normalized)

    @staticmethod
    def _prompt_requests_script_execution(
        prompt: str,
        context: CopilotRequestContext | None = None,
    ) -> bool:
        normalized = str(prompt or "").strip().lower()
        if re.search(
            r"\b(?:do\s+not|don't|without|never)\b[^.!?]{0,24}\b(?:run|execute)\b",
            normalized,
        ):
            return False
        if not re.search(r"\b(?:run|execute)\b", normalized):
            return False
        return CopilotService._prompt_requests_script_workflow(normalized, context)

    @staticmethod
    def _prompt_requests_script_authority(
        prompt: str,
        context: CopilotRequestContext | None = None,
    ) -> bool:
        normalized = str(prompt or "").strip().lower()
        return bool(
            CopilotService._prompt_requests_script_draft(normalized)
            or CopilotService._prompt_requests_script_execution(normalized, context)
            or re.search(r"\b(?:edit|change|update|modify|accept|reject)\b", normalized)
        )

    @staticmethod
    def _prompt_requests_forbidden_script_authority(prompt: str) -> bool:
        normalized = str(prompt or "").strip().lower()
        if re.search(r"\b(?:do\s+not|don't|without|never)\b[^.!?]{0,48}\b(?:broker|order|account|wallet|secret|localhost|shell|package|network)\b", normalized):
            normalized = re.sub(
                r"\b(?:do\s+not|don't|without|never)\b[^.!?]{0,64}\b(?:broker|order|account|wallet|secret|localhost|shell|package|network)(?:\s+access)?\b",
                "",
                normalized,
            )
        return bool(
            re.search(
                r"\b(?:connect|access|use|place|submit|install|open|expose|escape|call)\b[^.!?]{0,48}"
                r"\b(?:broker|order|account|wallet|secret|localhost|shell|package|network)\b",
                normalized,
            )
            or re.search(r"\b(?:pip\s+install|subprocess|os\.system|socket|requests\.)\b", normalized)
        )

    @staticmethod
    def _default_plan_tools(domain: str) -> list[str]:
        return {
            "portfolio": ["get_portfolio_positions_summary", "get_portfolio_performance_context"],
            "equity_research": ["inspect_equity_research_context"],
            "research": ["run_research_scope_analysis", "get_research_scope_summary", "get_research_coverage_context"],
            "strategy_lab": ["run_strategy_lab_backtest"],
            "macro": ["get_macro_workspace_drilldown", "get_macro_series_history_summary"],
            "commodities": ["get_commodities_workspace_summary", "inspect_commodity_curve_fundamentals"],
            "maritime": ["get_maritime_chokepoint_context", "get_maritime_route_context"],
            "prediction_markets": ["get_prediction_market_history_summary", "get_prediction_market_flow_context"],
            "crypto": ["get_crypto_price_history_summary", "get_crypto_liquidity_context", "get_crypto_comparison_context"],
            "fundamentals": [
                "get_fundamentals_company_context",
                "get_fundamentals_statement_context",
                "get_fundamentals_peer_context",
                "get_fundamentals_dcf_context",
                "run_fundamentals_reverse_valuation",
            ],
            "risk": ["run_risk_contribution_analysis", "run_risk_scenario_analysis"],
            "iv": ["inspect_options_structure", "run_options_realized_implied_comparison"],
            "external_context": ["get_news_items_context"],
            "ideas": ["review_idea"],
            "synthesis": ["get_synthesis_scope_summary", "get_synthesis_domain_context"],
        }.get(domain, [])

    @staticmethod
    def _operator_step_from_action(
        *,
        definition: CopilotResearchActionDefinition,
        domain_item: CopilotResearchPlanDomain,
        order: int,
        title: str | None = None,
        expected_artifacts: list[str] | None = None,
        stop_conditions: list[str] | None = None,
    ) -> CopilotOperatorPlanStep:
        inferred_artifacts = expected_artifacts
        if inferred_artifacts is None:
            inferred_artifacts = ["tool_trace", "source_refs"]
            if definition.action_type == "fetch_external_context":
                inferred_artifacts.append("freshness_labels")
            if definition.action_type == "run_analysis":
                inferred_artifacts.append("analysis_result")
            if definition.action_type == "draft_change":
                inferred_artifacts.extend(["draft_diff", "confirmation_token"])
        step_title = title or CopilotService._operator_step_title(definition)
        return CopilotOperatorPlanStep(
            step_id=f"step_{order:02d}_{CopilotService._safe_source_id(definition.tool_id).lower()}",
            order=order,
            title=step_title,
            domain=domain_item.domain,
            action_type=definition.action_type,
            tool_id=definition.tool_id,
            permission_policy=definition.permission_policy,
            requires_confirmation=definition.requires_confirmation,
            expected_artifacts=inferred_artifacts,
            rationale=domain_item.reason,
            stop_conditions=stop_conditions
            or [
                "Required Gamma context is missing.",
                "Execution budget is exhausted.",
                "Provider is unavailable or stale beyond the tool policy.",
            ],
            estimated_latency_ms=max(domain_item.estimated_latency_ms, int(definition.timeout_seconds * 1000 / 3)),
            warnings=list(definition.failure_modes),
        )

    @staticmethod
    def _operator_step_title(definition: CopilotResearchActionDefinition) -> str:
        cleaned = definition.tool_id
        for prefix in ("get_", "run_", "inspect_", "fetch_"):
            if cleaned.startswith(prefix):
                cleaned = cleaned[len(prefix):]
                break
        cleaned = cleaned.replace(".", " ").replace("_", " ")
        return cleaned[:1].upper() + cleaned[1:]

    @staticmethod
    def _prompt_requests_dcf_mutation(prompt: str) -> bool:
        if "dcf" not in prompt:
            return False
        # Mentioning assumptions or sensitivity is read-only analysis. Only
        # an explicit change verb should divert the run to saved-state approval.
        return bool(re.search(
            r"\b(?:adjust|apply|change|edit|modify|raise|set|lower|update)\b",
            prompt,
        ))

    @staticmethod
    def _prompt_requests_hypothetical_portfolio(prompt: str) -> bool:
        normalized = str(prompt or "").lower()
        if "portfolio" not in normalized:
            return False
        hypothetical_terms = (
            "hypothetical",
            "temporary",
            "research portfolio",
            "synthetic",
            "60/40",
            "70/30",
            "50/50",
        )
        return any(term in normalized for term in hypothetical_terms)

    @staticmethod
    def _prompt_requests_strategy_lab_portfolio(
        prompt: str,
        context: CopilotRequestContext | None = None,
    ) -> bool:
        normalized = str(prompt or "").lower()
        has_portfolio_shape = bool(
            re.search(r"\b(?:portfolio|book|long\s*/?\s*short|signed\s+legs?)\b", normalized)
        )
        has_analysis_verb = bool(
            re.search(r"\b(?:backtest|compose|model|draft|build|construct|analy[sz]e)\b", normalized)
        )
        names_strategy_lab = bool(re.search(r"\bstrategy\s+lab\b", normalized))
        active_composer = bool(
            context is not None
            and context.current_tab == "strategy_lab"
            and context.workspace_mode in {None, "research"}
        )
        return has_portfolio_shape and has_analysis_verb and (names_strategy_lab or active_composer)

    @staticmethod
    def _prompt_requests_risk_scenario(prompt: str) -> bool:
        normalized = str(prompt or "").lower()
        return any(
            term in normalized
            for term in (
                "shock",
                "stress",
                "scenario",
                "basis point",
                " bps",
                "drawdown",
            )
        )

    @staticmethod
    def _first_entity_id(entities: list[CopilotResearchPlanEntity], kind: str) -> str | None:
        for entity in entities:
            if entity.kind == kind:
                return entity.id
        return None

    @staticmethod
    def _with_plan_depth(item: CopilotResearchPlanDomain, depth: str) -> CopilotResearchPlanDomain:
        return replace(
            item,
            depth=depth,
            estimated_latency_ms=CopilotService._estimated_domain_latency_ms(
                depth,
                item.estimated_tool_calls,
                item.estimated_provider_calls,
            ),
        )

    def _estimated_provider_calls(self, domain: str, tools: list[str]) -> int:
        calls = 0
        for tool_name in tools:
            definition = self._tools.get(tool_name)
            if definition is not None and definition.external_provider:
                calls += 1
        return calls

    @staticmethod
    def _estimated_domain_latency_ms(depth: str, tool_calls: int, provider_calls: int) -> int:
        depth_multiplier = {
            "light": 0.7,
            "medium": 1.0,
            "deep": 1.45,
        }.get(depth, 1.0)
        estimate = 250 + (tool_calls * 650 * depth_multiplier) + (provider_calls * 1500)
        return int(round(estimate))

    @staticmethod
    def _execution_budget_for_depth(depth_profile: str) -> _CopilotExecutionBudget:
        return {
            "quick": _CopilotExecutionBudget(
                max_domains=2,
                max_tool_calls=3,
                max_provider_calls=0,
                max_elapsed_ms=2_500,
            ),
            "standard": _CopilotExecutionBudget(
                max_domains=5,
                max_tool_calls=10,
                max_provider_calls=1,
                max_elapsed_ms=12_000,
            ),
            "deep": _CopilotExecutionBudget(
                max_domains=6,
                max_tool_calls=14,
                max_provider_calls=3,
                max_elapsed_ms=20_000,
            ),
            "user_directed": _CopilotExecutionBudget(
                max_domains=5,
                max_tool_calls=10,
                max_provider_calls=1,
                max_elapsed_ms=12_000,
            ),
        }.get(
            depth_profile,
            _CopilotExecutionBudget(
                max_domains=5,
                max_tool_calls=10,
                max_provider_calls=1,
                max_elapsed_ms=12_000,
            ),
        )

    @staticmethod
    def _build_domain_decisions(
        *,
        intent: str,
        domain_plan: list[CopilotResearchPlanDomain],
        request: CopilotResearchCardRequest,
    ) -> list[CopilotResearchPlanDomainDecision]:
        selected = {item.domain: item for item in domain_plan}
        decisions = [
            CopilotResearchPlanDomainDecision(
                domain=item.domain,
                used=True,
                reason=item.reason,
                classification="selected",
                selected_depth=item.depth,
                planned_tools=list(item.planned_tools),
            )
            for item in domain_plan
        ]
        omitted_reasons = CopilotService._omitted_domain_reasons(intent, request)
        prompt_lower = str(request.prompt or "").lower()
        explicitly_bounded = any(
            marker in prompt_lower
            for marker in ("use only", "only use", "just use", "only run", "run only")
        )
        for domain in CopilotService._known_research_domains():
            if domain in selected:
                continue
            reason = omitted_reasons.get(
                domain,
                "Not selected because the prompt did not make this domain material to the bounded plan.",
            )
            if explicitly_bounded:
                reason = (
                    f"{domain.replace('_', ' ').title()} was omitted because the user explicitly "
                    "limited this request to the selected domain set."
                )
            classification = "irrelevant"
            if domain == "synthesis":
                classification = "unsupported_scope"
                reason = (
                    "Synthesis is the orchestration envelope for this plan and is not a nested "
                    "evidence scope; only its selected Gamma domains are executed."
                )
            decisions.append(
                CopilotResearchPlanDomainDecision(
                    domain=domain,
                    used=False,
                    reason=reason,
                    classification=classification,
                )
            )
        return decisions

    @staticmethod
    def _execution_domain_decisions(
        *,
        plan: CopilotResearchPlan,
        executed_domains: list[str],
        skipped_domains: list[str],
        budget_omitted_domains: list[str],
        tool_outputs: dict[str, dict[str, Any]],
    ) -> list[CopilotResearchPlanDomainDecision]:
        executed = set(executed_domains)
        skipped = set(skipped_domains)
        budget_omitted = set(budget_omitted_domains)
        by_domain = {
            item.domain: item
            for item in plan.domain_plan
        }
        decisions: list[CopilotResearchPlanDomainDecision] = []
        for decision in plan.domain_decisions:
            planned = by_domain.get(decision.domain)
            if decision.domain in budget_omitted:
                decisions.append(
                    replace(
                        decision,
                        used=False,
                        classification="budget_omission",
                        reason=(
                            f"{decision.domain.replace('_', ' ').title()} was relevant but omitted "
                            "by the bounded domain budget."
                        ),
                    )
                )
                continue
            if decision.domain in skipped:
                decisions.append(
                    replace(
                        decision,
                        used=False,
                        classification="unavailable_data",
                        reason=(
                            f"{decision.domain.replace('_', ' ').title()} was selected but its "
                            "required normalized context was unavailable."
                        ),
                    )
                )
                continue
            if decision.domain in executed:
                domain_outputs = tool_outputs.get(decision.domain, {})
                statuses = {
                    str(output.get("status") or "").lower()
                    for output in domain_outputs.values()
                    if isinstance(output, dict) and output.get("status")
                }
                output_text = " ".join(
                    str(output).lower()
                    for output in domain_outputs.values()
                )
                if "unavailable" in statuses:
                    if any(
                        marker in output_text
                        for marker in (
                            "no provider is configured",
                            "no newsservice is configured",
                            "no maritimeservice is configured",
                            "no commoditiesservice is configured",
                            "provider access",
                            "unconfigured",
                        )
                    ):
                        classification = "missing_provider_access"
                        reason = (
                            f"{decision.domain.replace('_', ' ').title()} was selected, but "
                            "the required approved provider is not configured."
                        )
                    else:
                        classification = "unavailable_data"
                        reason = (
                            f"{decision.domain.replace('_', ' ').title()} was selected and inspected, "
                            "but required provider/data coverage was unavailable."
                        )
                elif "stale" in statuses:
                    classification = "stale_context"
                    reason = (
                        f"{decision.domain.replace('_', ' ').title()} was selected, but its "
                        "available provider context was explicitly stale."
                    )
                else:
                    classification = "selected"
                    reason = decision.reason
                decisions.append(
                    replace(
                        decision,
                        used=True,
                        classification=classification,
                        reason=reason,
                        selected_depth=planned.depth if planned is not None else decision.selected_depth,
                        planned_tools=list(planned.planned_tools) if planned is not None else list(decision.planned_tools),
                    )
                )
                continue
            decisions.append(decision)
        return decisions

    @staticmethod
    def _known_research_domains() -> tuple[str, ...]:
        return (
            "portfolio",
            "risk",
            "equity_research",
            "strategy_lab",
            "macro",
            "commodities",
            "maritime",
            "prediction_markets",
            "crypto",
            "fundamentals",
            "iv",
            "external_context",
            "synthesis",
        )

    @staticmethod
    def _omitted_domain_reasons(
        intent: str,
        request: CopilotResearchCardRequest,
    ) -> dict[str, str]:
        base = {
            "portfolio": "Portfolio is omitted unless the request asks about the user's book, exposure, or active portfolio context.",
            "risk": "Risk is omitted unless the request needs portfolio/scenario quantification or an active risk result.",
            "equity_research": "Equity Research is omitted unless listed-equity market context helps answer the request.",
            "strategy_lab": "Strategy Lab is omitted unless the request asks about imported strategies, compositions, or backtests.",
            "macro": "Macro is omitted unless rates, inflation, policy, growth, FX, or regime context is material.",
            "commodities": "Commodities is omitted unless the request names a commodity, curve, inventory, spread, or supply/demand theme.",
            "maritime": "Sealanes is omitted unless shipping routes, chokepoints, AIS observations, or physical disruption context are material.",
            "prediction_markets": "Prediction Markets is omitted unless event probabilities or venue expectations add useful context.",
            "crypto": "Crypto is omitted unless the request names a token, crypto sector, DEX/liquidity, or on-chain flow.",
            "fundamentals": "Fundamentals is omitted unless a company, filing, DCF, financial statement, or valuation question is central.",
            "iv": "Options is omitted unless volatility, skew, event risk, or an active IV surface is relevant.",
            "external_context": "External context is omitted unless freshness from approved read-only providers is needed.",
            "ideas": "Ideas are omitted from automatic routing; select an idea as context to include it.",
            "synthesis": "Synthesis is omitted unless the request needs comparison across already-loaded Gamma contexts.",
        }
        if intent == "active_context_research":
            active_domain = request.context.current_tab or request.domain
            base["synthesis"] = f"Synthesis is omitted because the active-context request is anchored to `{active_domain}`."
        return base

    @staticmethod
    def _plan_warnings(prompt: str, domain_plan: list[CopilotResearchPlanDomain]) -> list[str]:
        warnings: list[str] = [PLANNER_ONLY_WARNING]
        if not prompt.strip():
            warnings.append("No prompt was supplied; the plan falls back to active context.")
        if any(item.domain == "external_context" for item in domain_plan):
            warnings.append("External context is planned only through approved read-only provider adapters; general web browsing is not the default path.")
        return warnings

    @staticmethod
    def _operator_plan_for_execution(plan: CopilotOperatorPlan) -> CopilotOperatorPlan:
        """Plan del Operator listo para ejecutar, sin el aviso de vista previa del planificador.

        El aviso describe la respuesta de planificación, donde no se ejecuta nada. Si llegara al plan
        de una ruta que ejecuta, el proveedor lo devuelve como aviso del resultado (y el modelo lo ve
        en su contexto) aunque las herramientas se hayan ejecutado (E3 en vivo, 2026-10-16).
        """
        research_plan = plan.research_plan
        if research_plan is not None:
            research_plan = replace(research_plan, warnings=without_planner_only_warning(research_plan.warnings))
        return replace(plan, warnings=without_planner_only_warning(plan.warnings), research_plan=research_plan)

    @staticmethod
    def _context_summary_for_persistence(context: CopilotContextBundle) -> dict[str, Any]:
        return {
            "domain": context.domain,
            "current_tab": context.current_tab,
            "summary_data": context.summary_data,
            "source_ids": [source.source_id for source in context.sources],
            "warnings": list(context.warnings),
            "read_only_safety": context.read_only_safety,
            "context_contract": (
                context.context_contract.to_dict()
                if context.context_contract is not None
                else {}
            ),
        }

    def _execute_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        definition = self._tools.get(tool_name)
        if definition is None:
            return CopilotToolExecution(
                output={"error": f"Unsupported tool: {tool_name}"},
                trace=CopilotToolTrace(
                    tool_name=tool_name,
                    summary="Gamma rejected an unsupported tool call.",
                    arguments=arguments,
                    source_ids=[],
                ),
            )
        try:
            return definition.handler(arguments, context)
        except Exception as exc:
            return CopilotToolExecution(
                output={"error": str(exc), "retryable": isinstance(exc, (TimeoutError, ConnectionError))},
                trace=CopilotToolTrace(
                    tool_name=tool_name,
                    summary=f"Gamma tool execution failed: {exc}",
                    arguments=arguments,
                    source_ids=[],
                ),
            )

    def _resolve_domain(self, request: CopilotResearchCardRequest) -> str:
        current_tab = str(request.context.current_tab or "").strip()
        if current_tab in self._context_builders:
            return current_tab
        requested_domain = str(request.domain or "").strip()
        if requested_domain in self._context_builders:
            return requested_domain
        return current_tab or requested_domain

    def _build_context_for_domain(
        self,
        domain: str,
        context: CopilotRequestContext,
    ) -> CopilotContextBundle:
        if domain == "synthesis":
            raise ValueError("Nested synthesis scopes are not supported.")
        builder = self._context_builders.get(domain)
        if builder is None:
            raise ValueError(f"Unsupported synthesis domain: {domain}")
        nested_context = context
        if not str(nested_context.current_tab or "").strip():
            nested_context = replace(nested_context, current_tab=domain)
        nested_request = CopilotResearchCardRequest(
            domain=domain,
            context=nested_context,
        )
        return builder(nested_request)

    def _build_external_context(self, request: CopilotResearchCardRequest) -> CopilotContextBundle:
        prompt = str(request.prompt or "").strip()
        target_entities = self._extract_plan_entities(prompt, request.context)
        profile = self._external_context_profile(prompt, target_entities)
        warnings: list[str] = []
        if self.news_service is None:
            warnings.append("External news/event context is unavailable because no NewsService is configured.")
        return CopilotContextBundle(
            domain="external_context",
            current_tab=request.context.current_tab or "external_context",
            summary_data={
                "workspace_mode": request.context.workspace_mode or "research",
                "prompt": prompt,
                "context_types": profile["context_types"],
                "target_entities": [asdict(entity) for entity in target_entities],
                "provider_boundaries": self._external_provider_boundaries(
                    news_configured=self.news_service is not None,
                    news_freshness=None,
                ),
                "warnings": warnings,
            },
            tool_state={
                "prompt": prompt,
                "target_entities": target_entities,
                "external_context_profile": profile,
            },
            sources=[
                CopilotSourceRef(
                    source_id="external_context.boundary",
                    label="External context provider boundary",
                    kind="provider_boundary",
                    provider="gamma",
                    origin="gamma.copilot.external_context",
                    description="Gamma-approved read-only external-context boundary for Copilot plan execution.",
                    retrieved_at=None,
                )
            ],
            warnings=warnings,
        )

    def _build_synthesis_context(self, request: CopilotResearchCardRequest) -> CopilotContextBundle:
        synthesis = request.synthesis
        if synthesis is None:
            raise ValueError("Copilot synthesis requires an explicit synthesis scope.")

        included_contexts: list[dict[str, Any]] = []
        included_bundles: dict[str, CopilotContextBundle] = {}
        sources: dict[str, CopilotSourceRef] = {
            "synthesis.scope": CopilotSourceRef(
                source_id="synthesis.scope",
                label="Cross-context synthesis scope",
                kind="workspace",
                provider="gamma",
                origin="gamma.copilot.synthesis",
                description="Shell-level Gamma synthesis scope assembled from included loaded contexts.",
                retrieved_at=None,
            )
        }
        warnings: list[str] = []
        referenced_commodities = self._referenced_commodity_instrument_ids(request)

        for scope in synthesis.included_scopes:
            domain = str(scope.domain or "").strip()
            if not domain:
                continue
            if domain in included_bundles:
                continue
            scope_context = scope.context
            if domain == "commodities":
                # Las patas de Strategy Lab y los nombres del prompt entran en el foco (GUA-20261021-6).
                scope_context = self._with_referenced_commodity_instruments(scope_context, referenced_commodities)
            bundle = self._build_context_for_domain(domain, scope_context)
            included_bundles[domain] = bundle
            for source in bundle.sources:
                sources[source.source_id] = source
            warnings.extend(bundle.warnings)
            included_contexts.append(
                {
                    "domain": domain,
                    "label": scope.label or domain.replace("_", " ").title(),
                    "context_fingerprint": (
                        bundle.context_contract.context_fingerprint
                        if bundle.context_contract is not None
                        else scope.context_fingerprint
                    ),
                    "supplied_context_fingerprint": scope.context_fingerprint,
                    "context_contract": (
                        bundle.context_contract.to_dict()
                        if bundle.context_contract is not None
                        else None
                    ),
                    "current_tab": bundle.current_tab,
                    "summary": bundle.summary_data,
                    "source_ids": [source.source_id for source in bundle.sources],
                    "source_count": len(bundle.sources),
                    "warnings": list(bundle.warnings),
                    "warning_count": len(bundle.warnings),
                }
            )

        if len(included_contexts) < 2:
            raise ValueError("Copilot synthesis requires at least two distinct loaded Gamma contexts.")

        return CopilotContextBundle(
            domain="synthesis",
            current_tab=request.context.current_tab or "synthesis",
            summary_data={
                "workspace_mode": request.context.workspace_mode,
                "active_tab": synthesis.active_tab,
                "scope_size": len(included_contexts),
                "included_domains": [item["domain"] for item in included_contexts],
                "included_contexts": included_contexts,
            },
            tool_state={
                "included_bundles": included_bundles,
                "included_contexts": included_contexts,
                "active_tab": synthesis.active_tab,
            },
            sources=list(sources.values()),
            warnings=dedupe_warnings(warnings),
        )

    def _build_portfolio_context(self, request: CopilotResearchCardRequest) -> CopilotContextBundle:
        state = request.context.portfolio_state or {}
        snapshot = state.get("snapshot")
        if not isinstance(snapshot, dict):
            raise ValueError("Portfolio copilot requires a portfolio snapshot.")
        history = state.get("history") if isinstance(state.get("history"), dict) else None
        performance = state.get("performance") if isinstance(state.get("performance"), dict) else None
        summary_data = {
            "workspace_mode": request.context.workspace_mode or "portfolio",
            "snapshot": summarize_portfolio_snapshot(snapshot),
            "history": summarize_portfolio_history(history),
            "performance": summarize_portfolio_performance(performance),
        }
        warnings = dedupe_warnings(
            snapshot.get("warnings", []),
            (performance or {}).get("warnings", []),
        )
        sources = [
            CopilotSourceRef(
                source_id="portfolio.snapshot",
                label="Portfolio snapshot",
                kind="workspace",
                provider="gamma",
                origin="gamma.portfolio.snapshot",
                description="Current portfolio snapshot returned by Gamma.",
                retrieved_at=snapshot.get("timestamp"),
            )
        ]
        if history is not None:
            latest_history_ts = history.get("points", [])[-1].get("timestamp") if history.get("points") else None
            sources.append(
                CopilotSourceRef(
                    source_id="portfolio.history",
                    label="Portfolio local history",
                    kind="timeseries",
                    provider="gamma",
                    origin="gamma.portfolio.history",
                    description="Local portfolio history already loaded in Gamma.",
                    retrieved_at=latest_history_ts,
                )
            )
        if performance is not None:
            performance_points = performance.get("performance_points", [])
            latest_performance_ts = performance_points[-1].get("timestamp") if performance_points else None
            sources.append(
                CopilotSourceRef(
                    source_id="portfolio.performance",
                    label="Portfolio performance overlay",
                    kind="analytics",
                    provider="gamma",
                    origin="gamma.portfolio.performance",
                    description="Current portfolio performance comparison returned by Gamma.",
                    retrieved_at=latest_performance_ts,
                )
            )
        return CopilotContextBundle(
            domain="portfolio",
            current_tab=request.context.current_tab or "portfolio",
            summary_data=summary_data,
            tool_state={
                "snapshot": snapshot,
                "history": history,
                "performance": performance,
            },
            sources=sources,
            warnings=warnings,
        )

    def _build_research_context(self, request: CopilotResearchCardRequest) -> CopilotContextBundle:
        if self._prompt_requests_research_basket(str(request.prompt or "")):
            return CopilotContextBundle(
                domain="research", current_tab=request.context.current_tab or "copilot",
                summary_data={"prompt": request.prompt, "research": None},
                tool_state={"prompt": request.prompt}, sources=[], warnings=[],
            )
        state = request.context.research_state or {}
        result = state.get("result")
        if not isinstance(result, dict):
            if self._prompt_requests_hypothetical_portfolio(str(request.prompt or "").lower()):
                source = CopilotSourceRef(
                    source_id="research.hypothetical_request",
                    label="Hypothetical research request",
                    kind="workspace",
                    provider="gamma",
                    origin="gamma.copilot.operator.hypothetical_portfolio",
                    description="Prompt-derived hypothetical portfolio comparison request; no saved research state is modified.",
                    retrieved_at=now_utc(),
                )
                return CopilotContextBundle(
                    domain="research",
                    current_tab=request.context.current_tab or "research",
                    summary_data={
                        "workspace_mode": request.context.workspace_mode or "research",
                        "prompt": request.prompt,
                        "research": None,
                    },
                    tool_state={},
                    sources=[source],
                    warnings=[],
                )
            raise ValueError("Research copilot requires an active research result.")
        summary_data = {
            "workspace_mode": request.context.workspace_mode or "research",
            "prompt": request.prompt,
            "research": summarize_research_result(result),
        }
        strategy_lab_handoffs = self._summarize_strategy_lab_handoff_context(state.get("strategy_lab_handoffs"))
        if strategy_lab_handoffs.get("current_count"):
            summary_data["strategy_lab_handoffs"] = strategy_lab_handoffs
        warnings = dedupe_warnings(result.get("warnings", []), strategy_lab_handoffs.get("warnings", []))
        performance_points = result.get("performance_points", [])
        sources = [
            CopilotSourceRef(
                source_id="research.result",
                label="Research analysis result",
                kind="workspace",
                provider="gamma",
                origin="gamma.research.analyze",
                description="Active research analysis result returned by Gamma.",
                retrieved_at=performance_points[-1].get("timestamp") if performance_points else None,
            )
        ]
        if isinstance(result.get("snapshot"), dict):
            sources.append(
                CopilotSourceRef(
                    source_id="research.snapshot",
                    label="Research forwarded snapshot",
                    kind="workspace",
                    provider="gamma",
                    origin="gamma.research.snapshot",
                    description="Synthetic or single-name snapshot attached to the active research run.",
                    retrieved_at=result["snapshot"].get("timestamp"),
                )
            )
        if strategy_lab_handoffs.get("current_count"):
            sources.extend(self._strategy_lab_handoff_sources(strategy_lab_handoffs))
        return CopilotContextBundle(
            domain="research",
            current_tab=request.context.current_tab or "research",
            summary_data=summary_data,
            tool_state={"result": result, "strategy_lab_handoffs": strategy_lab_handoffs},
            sources=sources,
            warnings=warnings,
        )

    def _build_equity_research_context(self, request: CopilotResearchCardRequest) -> CopilotContextBundle:
        state = request.context.research_state or {}
        result = state.get("result")
        overview = state.get("overview")
        operator_analysis: dict[str, Any] | None = None
        if not isinstance(result, dict) and not isinstance(overview, dict):
            ticker = next(
                (
                    entity.id
                    for entity in self._extract_plan_entities(
                        str(request.prompt or ""),
                        request.context,
                    )
                    if entity.kind == "ticker"
                ),
                None,
            )
            research_service = self.research_service
            if research_service is None and self.research_provider is not None:
                research_service = ResearchService(self.research_provider)
            if ticker and research_service is not None:
                try:
                    analysis = research_service.analyze(
                        ResearchAnalysisRequest(
                            scope_type=ResearchScopeType.SINGLE_TICKER,
                            primary_symbol=str(ticker).upper(),
                            benchmark_symbol="SPY",
                            lookback_days=252,
                        )
                    )
                    operator_analysis = self._research_scope_analysis_operator_summary(
                        analysis,
                        normalized={
                            "scope_type": ResearchScopeType.SINGLE_TICKER,
                            "primary_symbol": str(ticker).upper(),
                            "benchmark_symbol": "SPY",
                            "lookback_days": 252,
                            "synthetic_positions": [],
                        },
                    )
                except Exception as exc:
                    operator_analysis = {
                        "status": "unavailable",
                        "scope": {
                            "scope_type": "single_ticker",
                            "primary_symbol": str(ticker).upper(),
                            "benchmark_symbol": "SPY",
                            "lookback_days": 252,
                        },
                        "warnings": [
                            f"Equity Research provider failed for {str(ticker).upper()}: {exc}"
                        ],
                    }
            if operator_analysis is None:
                warning = (
                    "Equity Research context is unavailable: no active normalized overview/result "
                    "and no resolvable backend ResearchService scope."
                )
                return CopilotContextBundle(
                    domain="equity_research",
                    current_tab=request.context.current_tab or "equity_research",
                    summary_data={
                        "workspace_mode": request.context.workspace_mode or "research",
                        "status": "unavailable",
                        "research": None,
                        "overview": None,
                    },
                    sources=[
                        CopilotSourceRef(
                            source_id="equity_research.unavailable",
                            label="Equity Research context unavailable",
                            kind="provider_boundary",
                            provider="unavailable",
                            origin="gamma.copilot.equity_research",
                            description=warning,
                            navigation_supported=False,
                            navigation_reason=warning,
                        )
                    ],
                    warnings=[warning],
                )
        summary_data: dict[str, Any] = {
            "workspace_mode": request.context.workspace_mode or "research",
        }
        warnings: list[str] = []
        sources: list[CopilotSourceRef] = []
        tool_state: dict[str, Any] = {}
        if operator_analysis is not None:
            summary_data["status"] = str(operator_analysis.get("status") or "degraded")
            summary_data["research_operator"] = operator_analysis
            warnings.extend(dedupe_warnings(operator_analysis.get("warnings", [])))
            operator_scope = (
                operator_analysis.get("scope")
                if isinstance(operator_analysis.get("scope"), dict)
                else {}
            )
            ticker = str(operator_scope.get("primary_symbol") or "").strip().upper()
            sources.append(
                CopilotSourceRef(
                    source_id=f"equity_research.scope.{self._safe_source_id(ticker or 'active')}",
                    label=f"{ticker or 'Active'} Equity Research scope",
                    kind="equity_research",
                    provider=str(
                        (
                            (operator_analysis.get("provenance") or {}).get("source_provider")
                            if isinstance(operator_analysis.get("provenance"), dict)
                            else None
                        )
                        or "gamma"
                    ),
                    origin="gamma.research.analyze",
                    description="Read-only normalized Equity ResearchService single-name analysis.",
                    retrieved_at=(
                        operator_analysis.get("provenance") or {}
                    ).get("retrieved_at")
                    if isinstance(operator_analysis.get("provenance"), dict)
                    else None,
                    provider_native_id=ticker or None,
                    navigation_supported=True,
                    navigation_tab="equity_research",
                    navigation_mode="single_name",
                    navigation_context={
                        "symbol": ticker,
                        "timeframe": str(operator_scope.get("lookback_days") or "252"),
                    },
                )
            )
            tool_state["operator_analysis"] = operator_analysis
        if isinstance(result, dict):
            summary_data["research"] = summarize_research_result(result)
            warnings.extend(dedupe_warnings(result.get("warnings", [])))
            performance_points = result.get("performance_points", [])
            sources.append(
                CopilotSourceRef(
                    source_id="research.result",
                    label="Equity research analysis result",
                    kind="workspace",
                    provider="gamma",
                    origin="gamma.research.analyze",
                    description="Active Equity Research analysis result returned by Gamma.",
                    retrieved_at=performance_points[-1].get("timestamp") if performance_points else None,
                    provider_native_id=str(
                        result.get("primary_symbol")
                        or (result.get("scope") or {}).get("primary_symbol")
                        or ""
                    )
                    or None,
                    navigation_supported=True,
                    navigation_tab="equity_research",
                    navigation_mode="single_name",
                )
            )
            tool_state["result"] = result
        if isinstance(overview, dict):
            summary_data["overview"] = {
                "universe": overview.get("universe_label") or overview.get("universe_id"),
                "benchmark": overview.get("benchmark_symbol"),
                "nodes": len(overview.get("nodes", [])) if isinstance(overview.get("nodes"), list) else 0,
                "warnings": overview.get("warnings", []),
            }
            warnings.extend(dedupe_warnings(overview.get("warnings", [])))
            sources.append(
                CopilotSourceRef(
                    source_id="equity_research.overview",
                    label="Equity Research overview",
                    kind="workspace",
                    provider="gamma",
                    origin="gamma.research.overview",
                    description="Active Equity Research market-map overview.",
                    retrieved_at=overview.get("retrieved_at"),
                    navigation_supported=True,
                    navigation_tab="equity_research",
                    navigation_mode="overview",
                )
            )
            tool_state["overview"] = overview
        return CopilotContextBundle(
            domain="equity_research",
            current_tab=request.context.current_tab or "equity_research",
            summary_data=summary_data,
            tool_state=tool_state,
            sources=sources,
            warnings=dedupe_warnings(warnings),
        )

    def _build_strategy_lab_context(self, request: CopilotResearchCardRequest) -> CopilotContextBundle:
        state = request.context.strategy_lab_state or {}
        imported_result = state.get("imported_result")
        composition = state.get("composition")
        compare_result = state.get("compare_result")
        script_state = state.get("script_state")
        handoff_context = self._summarize_strategy_lab_handoff_context(state.get("handoff_context"))
        explicit_script_request = self._prompt_requests_script_workflow(
            str(request.prompt or "").lower(),
            request.context,
        )
        explicit_portfolio_request = self._prompt_requests_strategy_lab_portfolio(
            str(request.prompt or ""),
            request.context,
        )
        if (
            not any(
                isinstance(item, dict)
                for item in (imported_result, composition, compare_result, script_state)
            )
            and not handoff_context.get("current_count")
            and not explicit_script_request
            and not explicit_portfolio_request
        ):
            raise ValueError("Strategy Lab copilot requires an active import, composition, comparison, or current handoff.")
        summary_data = {
            "workspace_mode": request.context.workspace_mode or "research",
            "imported_result": imported_result if isinstance(imported_result, dict) else None,
            "composition": composition if isinstance(composition, dict) else None,
            "compare_result": compare_result if isinstance(compare_result, dict) else None,
            "script_state": script_state if isinstance(script_state, dict) else None,
            "handoff_context": handoff_context,
            "prompt": str(request.prompt or ""),
        }
        warnings = dedupe_warnings(
            (imported_result or {}).get("warnings", []) if isinstance(imported_result, dict) else [],
            (composition or {}).get("warnings", []) if isinstance(composition, dict) else [],
            (compare_result or {}).get("warnings", []) if isinstance(compare_result, dict) else [],
            handoff_context.get("warnings", []),
        )
        sources = []
        if any(isinstance(item, dict) for item in (imported_result, composition, compare_result)):
            sources.append(
                CopilotSourceRef(
                    source_id="strategy_lab.context",
                    label="Strategy Lab context",
                    kind="workspace",
                    provider="gamma",
                    origin="gamma.strategy_lab",
                    description="Active Strategy Lab import, composition, or comparison context.",
                    retrieved_at=(composition or imported_result or {}).get("retrieved_at")
                    if isinstance(composition or imported_result, dict)
                    else None,
                )
            )
        if isinstance(script_state, dict) and script_state.get("script_id"):
            sources.append(
                CopilotSourceRef(
                    source_id=f"research-script.script.{self._safe_source_id(str(script_state['script_id'])).lower()}",
                    label="Research Script working source",
                    kind="workspace",
                    provider="gamma",
                    origin="gamma.strategy_lab.script",
                    description="Active immutable Research Script identity supplied by Strategy Lab.",
                    navigation_supported=True,
                    navigation_tab="strategy_lab",
                    navigation_mode="script",
                    navigation_context={"script_id": str(script_state["script_id"])},
                )
            )
        if handoff_context.get("items"):
            sources.extend(self._strategy_lab_handoff_sources(handoff_context))
        return CopilotContextBundle(
            domain="strategy_lab",
            current_tab=request.context.current_tab or "strategy_lab",
            summary_data=summary_data,
            tool_state=summary_data,
            sources=sources,
            warnings=warnings,
        )

    @classmethod
    def _summarize_strategy_lab_handoff_context(cls, handoff_context: Any) -> dict[str, Any]:
        if not isinstance(handoff_context, dict):
            return {
                "context_state": "no_current_handoffs",
                "current_count": 0,
                "stale_count": 0,
                "status_counts": {},
                "has_pending": False,
                "has_resolved": False,
                "has_unsupported": False,
                "has_errors": False,
                "items": [],
                "warnings": [],
            }
        raw_items = handoff_context.get("items")
        items = [item for item in raw_items if isinstance(item, dict)] if isinstance(raw_items, list) else []
        summarized_items = [cls._summarize_strategy_lab_handoff_item(item) for item in items]
        current_items = [item for item in summarized_items if not item.get("stale")]
        status_counts: dict[str, int] = {}
        for item in summarized_items:
            key = "stale" if item.get("stale") else str(item.get("status") or "unknown")
            status_counts[key] = status_counts.get(key, 0) + 1
        warnings = dedupe_warnings(
            handoff_context.get("warnings", []) if isinstance(handoff_context.get("warnings"), list) else [],
            *(item.get("warnings", []) for item in summarized_items),
            *(item.get("resolved", {}).get("warnings", []) for item in summarized_items if isinstance(item.get("resolved"), dict)),
        )
        has_pending = any(item.get("status") in {"pending", "resolving"} and not item.get("stale") for item in summarized_items)
        has_resolved = any(item.get("status") == "resolved" and not item.get("stale") for item in summarized_items)
        has_unsupported = any(item.get("status") == "unsupported" and not item.get("stale") for item in summarized_items)
        has_errors = any(item.get("status") == "error" and not item.get("stale") for item in summarized_items)
        if not current_items:
            context_state = "no_current_handoffs"
        elif has_resolved and not (has_pending or has_unsupported or has_errors):
            context_state = "resolved_handoffs"
        elif has_pending and not (has_resolved or has_unsupported or has_errors):
            context_state = "pending_handoffs"
        else:
            context_state = "mixed_handoff_states"
        return {
            "context_state": str(handoff_context.get("context_state") or context_state),
            "computed_context_state": context_state,
            "current_count": len(current_items),
            "stale_count": len(summarized_items) - len(current_items),
            "status_counts": status_counts,
            "has_pending": has_pending,
            "has_resolved": has_resolved,
            "has_unsupported": has_unsupported,
            "has_errors": has_errors,
            "items": summarized_items[:20],
            "warnings": warnings,
        }

    @classmethod
    def _summarize_strategy_lab_handoff_item(cls, item: dict[str, Any]) -> dict[str, Any]:
        entity = item.get("selected_entity") if isinstance(item.get("selected_entity"), dict) else {}
        resolved = item.get("resolved") if isinstance(item.get("resolved"), dict) else None
        return {
            "id": str(item.get("id") or ""),
            "source_id": f"strategy_lab.handoff.{cls._safe_source_id(str(item.get('id') or entity.get('normalized_id') or entity.get('label') or 'unknown')).lower()}",
            "status": str(item.get("status") or "pending"),
            "context_state": str(item.get("context_state") or ""),
            "stale": bool(item.get("stale")),
            "enqueued_at": item.get("enqueued_at"),
            "updated_at": item.get("updated_at"),
            "source_tab": item.get("source_tab"),
            "source_mode": item.get("source_mode"),
            "resolver_capability": item.get("resolver_capability"),
            "asset_class": item.get("asset_class"),
            "value_kind": item.get("value_kind"),
            "default_side": item.get("default_side"),
            "default_weight": item.get("default_weight"),
            "provider": item.get("provider"),
            "selected_timeframe": item.get("selected_timeframe") if isinstance(item.get("selected_timeframe"), dict) else None,
            "selected_entity": {
                "entity_type": entity.get("entity_type"),
                "label": entity.get("label"),
                "normalized_id": entity.get("normalized_id"),
                "provider_id": entity.get("provider_id"),
                "native_id": entity.get("native_id"),
            },
            "normalized_ids": item.get("normalized_ids") if isinstance(item.get("normalized_ids"), dict) else {},
            "warnings": [str(warning) for warning in item.get("warnings", []) if str(warning).strip()]
            if isinstance(item.get("warnings"), list)
            else [],
            "error": item.get("error"),
            "resolved": cls._summarize_strategy_lab_resolved_handoff(resolved),
        }

    @classmethod
    def _summarize_strategy_lab_resolved_handoff(cls, resolved: dict[str, Any] | None) -> dict[str, Any] | None:
        if not isinstance(resolved, dict):
            return None
        resolved_objects = resolved.get("resolved_objects") if isinstance(resolved.get("resolved_objects"), dict) else {}
        return {
            "handoff_id": resolved.get("handoff_id"),
            "status": resolved.get("status"),
            "resolved_capability": resolved.get("resolved_capability"),
            "date_coverage": resolved.get("date_coverage") if isinstance(resolved.get("date_coverage"), dict) else None,
            "provider_summary": resolved.get("provider_summary"),
            "provenance": resolved.get("provenance") if isinstance(resolved.get("provenance"), dict) else {},
            "warnings": [str(warning) for warning in resolved.get("warnings", []) if str(warning).strip()]
            if isinstance(resolved.get("warnings"), list)
            else [],
            "unsupported_reason": resolved.get("unsupported_reason"),
            "resolved_objects": {
                "composer_draft_leg": cls._compact_nested_mapping(resolved_objects.get("composer_draft_leg")),
                "benchmark_draft": cls._compact_nested_mapping(resolved_objects.get("benchmark_draft")),
                "lens": cls._compact_nested_mapping(resolved_objects.get("lens")),
                "overlay": cls._compact_nested_mapping(resolved_objects.get("overlay")),
            },
        }

    @staticmethod
    def _compact_nested_mapping(value: Any) -> dict[str, Any] | None:
        if not isinstance(value, dict):
            return None
        allowed = {
            "label",
            "display_name",
            "identifier",
            "object_id",
            "object_type",
            "source_tab",
            "source_mode",
            "asset_class",
            "value_kind",
            "resolver_capability",
            "resolver_capabilities",
            "return_point_count",
            "coverage_start",
            "coverage_end",
            "available_start",
            "available_end",
            "provider_summary",
            "date_coverage",
            "provenance",
            "warnings",
        }
        return {key: value.get(key) for key in sorted(allowed) if key in value}

    @staticmethod
    def _strategy_lab_handoff_sources(handoff_context: dict[str, Any]) -> list[CopilotSourceRef]:
        sources = [
            CopilotSourceRef(
                source_id="strategy_lab.handoffs",
                label="Strategy Lab handoff queue",
                kind="workspace",
                provider="gamma",
                origin="gamma.strategy_lab.handoff_queue",
                description="Current Strategy Lab inbound handoff queue state, including pending, resolved, unsupported, and stale items.",
                retrieved_at=now_utc(),
            )
        ]
        for item in handoff_context.get("items", []):
            if not isinstance(item, dict):
                continue
            entity = item.get("selected_entity") if isinstance(item.get("selected_entity"), dict) else {}
            sources.append(
                CopilotSourceRef(
                    source_id=str(item.get("source_id") or "strategy_lab.handoff.unknown"),
                    label=str(entity.get("label") or item.get("id") or "Strategy Lab handoff"),
                    kind="handoff",
                    provider=str(item.get("provider") or "gamma"),
                    origin="gamma.strategy_lab.handoff_queue",
                    description=(
                        f"Strategy Lab handoff state `{item.get('context_state') or item.get('status')}` "
                        f"from {item.get('source_tab') or 'unknown source'}; capability `{item.get('resolver_capability')}`."
                    ),
                    retrieved_at=item.get("updated_at") or item.get("enqueued_at") or now_utc(),
                )
            )
        return sources

    def _build_risk_context(self, request: CopilotResearchCardRequest) -> CopilotContextBundle:
        state = request.context.risk_state or {}
        result = state.get("result")
        snapshot = state.get("snapshot") if isinstance(state.get("snapshot"), dict) else None
        if snapshot is None and isinstance(request.context.portfolio_state, dict):
            portfolio_snapshot = request.context.portfolio_state.get("snapshot")
            if isinstance(portfolio_snapshot, dict):
                snapshot = portfolio_snapshot
        if not isinstance(result, dict) and snapshot is None:
            if not self._prompt_requests_hypothetical_portfolio(str(request.prompt or "")):
                raise ValueError("Risk copilot requires an active risk result or a portfolio snapshot.")
            source = CopilotSourceRef(
                source_id="risk.hypothetical_request",
                label="Temporary portfolio Risk request",
                kind="workspace",
                provider="gamma",
                origin="gamma.copilot.operator.temporary_risk",
                description=(
                    "Prompt-derived temporary portfolio Risk request. Tool execution must supply the "
                    "typed portfolio legs; no live or saved portfolio is used."
                ),
                retrieved_at=now_utc(),
            )
            return CopilotContextBundle(
                domain="risk",
                current_tab=request.context.current_tab or "risk",
                summary_data={
                    "workspace_mode": "research",
                    "prompt": request.prompt,
                    "risk": None,
                    "snapshot": None,
                },
                tool_state={"result": None, "snapshot": None, "prompt": request.prompt},
                sources=[source],
                warnings=[
                    "No loaded Risk snapshot was used; execution requires explicit temporary portfolio legs."
                ],
            )
        summary_data = {
            "workspace_mode": request.context.workspace_mode or "portfolio",
            "prompt": request.prompt,
            "risk": summarize_risk_result(result) if isinstance(result, dict) else None,
            "snapshot": summarize_portfolio_snapshot(snapshot),
        }
        warnings = dedupe_warnings(
            result.get("warnings", []) if isinstance(result, dict) else [],
            (snapshot or {}).get("warnings", []),
        )
        sources = []
        if isinstance(result, dict):
            sources.append(
                CopilotSourceRef(
                    source_id="risk.result",
                    label="Risk computation result",
                    kind="analytics",
                    provider="gamma",
                    origin="gamma.risk.compute",
                    description="Active risk computation payload returned by Gamma.",
                    retrieved_at=None,
                )
            )
        if snapshot is not None:
            sources.append(
                CopilotSourceRef(
                    source_id="risk.snapshot",
                    label="Risk snapshot basis",
                    kind="workspace",
                    provider="gamma",
                    origin="gamma.risk.snapshot",
                    description="Snapshot used as the basis for the active risk result.",
                    retrieved_at=snapshot.get("timestamp"),
                )
            )
        return CopilotContextBundle(
            domain="risk",
            current_tab=request.context.current_tab or "risk",
            summary_data=summary_data,
            tool_state={
                "result": result if isinstance(result, dict) else None,
                "snapshot": snapshot,
            },
            sources=sources,
            warnings=warnings,
        )

    def _build_iv_context(self, request: CopilotResearchCardRequest) -> CopilotContextBundle:
        state = request.context.iv_state or {}
        surface = state.get("surface") if isinstance(state.get("surface"), dict) else None
        session = state.get("session") if isinstance(state.get("session"), dict) else None
        workbench = state.get("workbench") if isinstance(state.get("workbench"), dict) else None
        active_surface = resolve_iv_surface(surface, session)
        target_symbol = self._iv_target_symbol_from_state(state, surface, session)
        summary = summarize_iv_state(surface, session, workbench)
        if summary is None:
            summary = {
                "symbol": target_symbol,
                "snapshot_available": False,
                "warnings": [
                    "No active Options surface is loaded; operator tools may request a bounded service snapshot."
                    if target_symbol
                    # Sin subyacente no se pide ninguna superficie: el modelo debe pedirlo al usuario.
                    else OPTIONS_SYMBOL_REQUIRED_MESSAGE
                ],
            }
        summary["status"] = (
            "ready"
            if bool(summary.get("snapshot_available")) and not summary.get("delayed")
            else "degraded"
            if bool(summary.get("snapshot_available"))
            else "unavailable"
        )
        warnings = dedupe_warnings(summary.get("warnings", []))
        workbench_summary = summary.get("workbench") if isinstance(summary.get("workbench"), dict) else None
        if workbench_summary and workbench_summary.get("detached"):
            warnings.append("Options evidence is a retained workbench snapshot from before navigation, not a refreshed live strategy.")
        surface_model_state = summary.get("surface_model") if isinstance(summary.get("surface_model"), dict) else {}
        # A fitted ATM cell that disagrees with its own expiry must reach the model
        # as a caveat, not as a quoted volatility (GUA-20260903-1).
        for discontinuity in (surface_model_state.get("discontinuities") or [])[:3]:
            warnings.append(str(discontinuity))
        if summary.get("selected_expiry") and not summary.get("selected_expiry_is_front"):
            warnings.append(
                f"Every IV figure in this context belongs to the selected expiry {summary.get('selected_expiry')}"
                f" ({summary.get('selected_expiry_days')}D), not the front expiry {summary.get('front_expiry')}."
            )
        if workbench_summary and not workbench_summary.get("strategy"):
            warnings.append(
                "No strategy legs are built in the Options workbench, so no debit, payoff, or break-even is available "
                "to cite."
            )
        for sizing_warning in ((workbench_summary or {}).get("strategy") or {}).get("sizing_warnings", [])[:3]:
            warnings.append(str(sizing_warning))
        warnings = dedupe_warnings(warnings)
        sources = []
        if isinstance(active_surface, dict):
            sources.append(
                CopilotSourceRef(
                    source_id="iv.surface",
                    label="Options surface snapshot",
                    kind="workspace",
                    provider="gamma",
                    origin="gamma.iv.surface",
                    description="Loaded options implied-volatility surface payload from Gamma.",
                    retrieved_at=active_surface.get("retrieved_at") or active_surface.get("timestamp"),
                    provider_native_id=target_symbol,
                    navigation_supported=True,
                    navigation_tab="iv",
                    navigation_mode="surface",
                    navigation_context={"symbol": target_symbol},
                )
            )
        if session is not None:
            sources.append(
                CopilotSourceRef(
                    source_id="iv.session",
                    label="IV session status",
                    kind="status",
                    provider="gamma",
                    origin="gamma.iv.session",
                    description="Current Options session state from Gamma.",
                    retrieved_at=(active_surface or {}).get("timestamp"),
                    navigation_supported=True,
                    navigation_tab="iv",
                    navigation_mode="surface",
                    navigation_context={"symbol": target_symbol},
                )
            )
        if workbench_summary and workbench_summary.get("strategy"):
            sources.append(
                CopilotSourceRef(
                    source_id="iv.strategy",
                    label="Options strategy workbench",
                    kind="workspace",
                    provider="gamma",
                    origin="gamma.iv.strategy",
                    description=(
                        "Legs, contract size, net premium, payoff bounds, break-evens and greeks of the structure "
                        "currently built in the Options workbench."
                    ),
                    retrieved_at=(active_surface or {}).get("timestamp"),
                    provider_native_id=target_symbol,
                    navigation_supported=True,
                    navigation_tab="iv",
                    navigation_mode="strategies",
                    navigation_context={"symbol": target_symbol},
                )
            )
        if workbench_summary and workbench_summary.get("realized_vs_implied"):
            sources.append(
                CopilotSourceRef(
                    source_id="iv.realized_vs_implied",
                    label="Realized vs implied volatility",
                    kind="workspace",
                    provider="gamma",
                    origin="gamma.iv.realized_vs_implied",
                    description=(
                        "Realized-volatility windows compared against the ATM implied volatility of the selected "
                        "expiry."
                    ),
                    retrieved_at=(active_surface or {}).get("timestamp"),
                    provider_native_id=target_symbol,
                    navigation_supported=True,
                    navigation_tab="iv",
                    navigation_mode="realized_implied",
                    navigation_context={"symbol": target_symbol},
                )
            )
        return CopilotContextBundle(
            domain="iv",
            current_tab=request.context.current_tab or "iv",
            summary_data={
                "workspace_mode": request.context.workspace_mode,
                "target_symbol": target_symbol,
                "iv": summary,
            },
            tool_state={
                "surface": surface,
                "session": session,
                "workbench": workbench,
                "target_symbol": target_symbol,
                "prompt": request.prompt,
            },
            sources=sources,
            warnings=warnings,
        )

    def _build_macro_context(self, request: CopilotResearchCardRequest) -> CopilotContextBundle:
        macro = request.context.macro or MacroCopilotContext()
        # Selección visible de Country Compare o Trade Partners (solo identidades, sin valores).
        visible_view = copilot_macro_country_tools.sanitized_view(macro)
        snapshot_request = MacroSnapshotRequest(
            region=macro.region,
            timeframe=macro.timeframe,
            theme=macro.theme,
            comparison_region=macro.comparison_region,
            force_refresh=False,
        )
        try:
            snapshot = self.macro_service.get_snapshot(snapshot_request)
            divergences = self.macro_service.get_divergences(snapshot_request)
            events = self.macro_service.get_events(region=macro.region, force_refresh=False)
        except Exception as exc:
            warning = f"Macro context is degraded because a macro provider failed: {exc}"
            return CopilotContextBundle(
                domain="macro",
                current_tab=request.context.current_tab or "macro",
                summary_data={
                    "mode": macro.mode,
                    "region": macro.region,
                    "timeframe": macro.timeframe,
                    "theme": macro.theme,
                    "comparison_region": macro.comparison_region,
                    "focus_items": [],
                    "snapshot_cards": [],
                    "top_divergences": [],
                    "rates_policy": None,
                    "upcoming_events": [],
                    "warnings": [warning],
                    **({"visible_view": visible_view} if visible_view else {}),
                },
                tool_state={"prompt": request.prompt},
                sources=[
                    CopilotSourceRef(
                        source_id="macro.degraded",
                        label="Macro workspace unavailable",
                        kind="warning",
                        provider="gamma",
                        origin="gamma.macro.degraded_context",
                        description="Macro context could not be fully assembled because an upstream macro provider failed.",
                    )
                ],
                warnings=[warning],
            )
        summary_data = {
            "mode": macro.mode,
            "region": macro.region,
            "timeframe": macro.timeframe,
            "theme": macro.theme,
            "comparison_region": snapshot.comparison_region,
            "focus_items": [
                {
                    "focus_id": item.focus_id,
                    "title": item.title,
                    "summary": item.summary,
                    "why_now": item.why_now,
                    "mode_target": item.mode_target,
                }
                for item in snapshot.focus_items[:4]
            ],
            "snapshot_cards": [self._macro_card_summary(card) for card in snapshot.snapshot_cards[:4]],
            "top_divergences": [
                {
                    "divergence_id": row.divergence_id,
                    "theme": row.theme,
                    "headline": row.headline,
                    "summary": row.summary,
                    "label": row.label,
                    "research_focus": row.research_focus,
                }
                for row in divergences[:4]
            ],
            "rates_policy": self._macro_rates_policy_summary(snapshot.rates_policy),
            "upcoming_events": [
                {
                    "event_id": item.event_id,
                    "title": item.title,
                    "category": item.category,
                    "scheduled_at": item.scheduled_at.isoformat(),
                    "importance": item.importance,
                }
                for item in events[:5]
            ],
            "warnings": snapshot.warnings,
        }
        if visible_view:
            summary_data["visible_view"] = visible_view
        sources = [
            CopilotSourceRef(
                source_id="macro.snapshot",
                label="Macro snapshot workspace",
                kind="workspace",
                provider=snapshot.source_provider,
                origin=snapshot.origin,
                description="Current macro snapshot payload assembled by Gamma.",
                retrieved_at=snapshot.retrieved_at,
            ),
            CopilotSourceRef(
                source_id="macro.divergences",
                label="Macro divergences",
                kind="analytics",
                provider=snapshot.source_provider,
                origin="gamma.macro.divergences",
                description="Current divergence rankings for the selected macro context.",
                retrieved_at=snapshot.retrieved_at,
            ),
            CopilotSourceRef(
                source_id="macro.events",
                label="Macro events",
                kind="calendar",
                provider=events[0].source_provider if events else snapshot.source_provider,
                origin=events[0].origin if events else "gamma.macro.events",
                description="Upcoming macro catalysts for the selected region.",
                retrieved_at=events[0].retrieved_at if events else snapshot.retrieved_at,
            ),
        ]
        return CopilotContextBundle(
            domain="macro",
            current_tab=request.context.current_tab or "macro",
            summary_data=summary_data,
            tool_state={"prompt": request.prompt},
            sources=sources,
            warnings=list(snapshot.warnings),
        )

    def _build_commodities_context(self, request: CopilotResearchCardRequest) -> CopilotContextBundle:
        request = replace(
            request,
            context=self._with_referenced_commodity_instruments(
                request.context,
                self._referenced_commodity_instrument_ids(request),
            ),
        )
        state = request.context.commodities_state or {}
        workspace = state.get("workspace")
        if not isinstance(workspace, dict):
            selected_instrument_id = self._commodity_instrument_for_request(request)
            if self.commodities_service is None:
                warning = (
                    "Commodities context is unavailable because no CommoditiesService is configured; "
                    "curves, inventories, spreads, and events were not inferred."
                )
                return CopilotContextBundle(
                    domain="commodities",
                    current_tab=request.context.current_tab or "commodities",
                    summary_data={
                        "workspace_mode": request.context.workspace_mode or "research",
                        "status": "unavailable",
                        "selected_instrument_id": selected_instrument_id,
                        "commodities": None,
                    },
                    sources=[
                        CopilotSourceRef(
                            source_id="commodities.unavailable",
                            label="Commodities provider unavailable",
                            kind="provider_boundary",
                            provider="unavailable",
                            origin="gamma.copilot.commodities",
                            description=warning,
                            retrieved_at=None,
                            navigation_supported=False,
                            navigation_reason="No CommoditiesService is configured.",
                        )
                    ],
                    warnings=[warning],
                )
            try:
                loaded = self.commodities_service.get_workspace(
                    CommodityWorkspaceRequest(
                        mode="curves_spreads",
                        selected_instrument_id=selected_instrument_id,
                        force_refresh=False,
                    )
                )
                workspace = asdict(loaded)
            except Exception as exc:
                warning = (
                    "Commodities provider failed while loading bounded read-only context: "
                    f"{exc}"
                )
                return CopilotContextBundle(
                    domain="commodities",
                    current_tab=request.context.current_tab or "commodities",
                    summary_data={
                        "workspace_mode": request.context.workspace_mode or "research",
                        "status": "unavailable",
                        "selected_instrument_id": selected_instrument_id,
                        "commodities": None,
                    },
                    sources=[
                        CopilotSourceRef(
                            source_id="commodities.provider_failure",
                            label="Commodities provider failure",
                            kind="provider_boundary",
                            provider="unavailable",
                            origin="gamma.copilot.commodities",
                            description=warning,
                            retrieved_at=None,
                            navigation_supported=False,
                            navigation_reason="The configured commodities provider failed.",
                        )
                    ],
                    warnings=[warning],
                )
        focus_instrument_ids = self._commodity_focus_instrument_ids(state, workspace)
        summary = summarize_commodities_workspace(workspace, focus_instrument_ids=focus_instrument_ids)
        if summary is None:
            raise ValueError("Commodities workspace did not contain a normalized summary.")
        coverage = workspace.get("coverage") if isinstance(workspace.get("coverage"), dict) else {}
        warnings = dedupe_warnings(workspace.get("warnings", []), coverage.get("caveats", []))
        # Instrumentos vistos o referenciados sin curva cargada: se dice, no se infiere.
        missing_focus = [
            instrument_id
            for instrument_id in focus_instrument_ids
            if not any(
                isinstance(row, dict) and str(row.get("instrument_id") or "").lower() == instrument_id
                for row in workspace.get("curves", []) or []
            )
        ]
        if missing_focus:
            warnings.append(
                "No loaded futures curve for "
                + ", ".join(item.upper() for item in missing_focus)
                + "; open it in Commodities to load it."
            )
        coverage_status = str(coverage.get("coverage_status") or "unknown")
        status = "ready" if coverage_status in {"live"} else (
            "unavailable" if coverage_status == "unavailable" else "degraded"
        )
        sources = [
            CopilotSourceRef(
                source_id="commodities.workspace",
                label="Commodities workspace",
                kind="workspace",
                provider=str(workspace.get("source_provider") or coverage.get("source_provider") or "gamma"),
                origin=str(workspace.get("origin") or "gamma.commodities.workspace"),
                description="Loaded Commodities workspace payload assembled by Gamma.",
                retrieved_at=workspace.get("retrieved_at") or coverage.get("retrieved_at"),
                navigation_supported=True,
                navigation_tab="commodities",
                navigation_mode=str(workspace.get("mode") or "overview"),
                navigation_context={
                    "instrument_id": str(workspace.get("selected_instrument_id") or "wti"),
                },
            )
        ]
        source_timestamp = coverage.get("source_timestamp")
        if source_timestamp:
            sources.append(
                CopilotSourceRef(
                    source_id="commodities.provider_coverage",
                    label="Commodities provider coverage",
                    kind="provenance",
                    provider=str(coverage.get("source_provider") or coverage.get("provider_id") or "gamma"),
                    origin=str(coverage.get("origin") or "gamma.commodities.coverage"),
                    description="Provider coverage, freshness, and caveats for the loaded Commodities workspace.",
                    retrieved_at=coverage.get("retrieved_at") or source_timestamp,
                    provider_native_id=str(coverage.get("provider_id") or "") or None,
                    navigation_supported=False,
                    navigation_reason="Provider coverage metadata is inspectable in the Commodities workspace but has no standalone destination.",
                )
            )
        return CopilotContextBundle(
            domain="commodities",
            current_tab=request.context.current_tab or "commodities",
            summary_data={
                "workspace_mode": request.context.workspace_mode or "research",
                "status": status,
                "selected_instrument_id": workspace.get("selected_instrument_id"),
                **({"focus_instrument_ids": focus_instrument_ids} if len(focus_instrument_ids) > 1 else {}),
                "commodities": summary,
            },
            tool_state={"workspace": workspace, "focus_instrument_ids": focus_instrument_ids},
            sources=sources,
            warnings=warnings,
        )

    def _build_maritime_context(self, request: CopilotResearchCardRequest) -> CopilotContextBundle:
        state = request.context.maritime_state or {}
        workspace = state.get("workspace")
        requested_mode = str(
            (workspace or {}).get("mode")
            if isinstance(workspace, dict)
            else request.context.workspace_mode or "chokepoints"
        )
        if requested_mode not in {
            "live_map",
            "chokepoints",
            "trade_flows",
            "fleet_monitoring",
            "event_replay",
        }:
            requested_mode = "chokepoints"
        if not isinstance(workspace, dict):
            if self.maritime_service is None:
                return self._unavailable_maritime_context(
                    request,
                    "Sealanes context is unavailable because no MaritimeService is configured; "
                    "AIS, route, chokepoint, and historical coverage were not inferred.",
                    requested_mode,
                )
            try:
                workspace = asdict(
                    self.maritime_service.get_workspace(
                        mode=requested_mode,
                        force_refresh=False,
                    )
                )
            except Exception as exc:
                return self._unavailable_maritime_context(
                    request,
                    f"Sealanes provider failed while loading bounded read-only context: {exc}",
                    requested_mode,
                )

        coverage = workspace.get("coverage") if isinstance(workspace.get("coverage"), dict) else {}
        coverage_status = str(coverage.get("coverage_status") or "unavailable")
        freshness_label = str(coverage.get("freshness_label") or "unknown")
        status = "ready" if coverage_status == "live" else (
            "unavailable" if coverage_status == "unavailable" else "degraded"
        )
        warnings = dedupe_warnings(
            workspace.get("warnings", []),
            coverage.get("caveats", []),
        )
        if not coverage.get("supports_historical"):
            warnings.append(
                "Historical AIS/route coverage is unavailable; event replay and historical transit claims are unsupported."
            )
        if not workspace.get("positions"):
            warnings.append(
                "No AIS positions are available; vessel-density and chokepoint observations are unavailable."
            )
        summary = {
            "status": status,
            "mode": workspace.get("mode") or requested_mode,
            "coverage": {
                "coverage_status": coverage_status,
                "freshness_label": freshness_label,
                "provider_id": coverage.get("provider_id"),
                "provider_label": coverage.get("provider_label"),
                "regions": list(coverage.get("regions") or []),
                "as_of": coverage.get("as_of"),
                "source_timestamp": coverage.get("source_timestamp"),
                "retrieved_at": coverage.get("retrieved_at"),
                "supports_live": bool(coverage.get("supports_live")),
                "supports_historical": bool(coverage.get("supports_historical")),
                "caveats": list(coverage.get("caveats") or []),
            },
            "counts": {
                "vessels": len(workspace.get("vessels") or []),
                "positions": len(workspace.get("positions") or []),
                "tracks": len(workspace.get("tracks") or []),
                "chokepoints": len(workspace.get("chokepoints") or []),
                "flow_summaries": len(workspace.get("flow_summaries") or []),
            },
            "chokepoints": [
                {
                    "chokepoint_id": row.get("chokepoint_id"),
                    "name": row.get("name"),
                    "region": row.get("region"),
                    "coverage_status": row.get("coverage_status"),
                    "total_vessel_count": row.get("total_vessel_count"),
                    "vessel_count_by_type": row.get("vessel_count_by_type"),
                    "congestion_label": "unavailable",
                    "congestion_score": None,
                    "baseline_vessel_count": None,
                    "commodity_links": list(row.get("commodity_links") or []),
                    "methodology": row.get("methodology"),
                    "caveats": list(row.get("caveats") or []),
                    "retrieved_at": row.get("retrieved_at"),
                    "source_provider": row.get("source_provider"),
                }
                for row in list(workspace.get("chokepoint_summaries") or [])[:12]
                if isinstance(row, dict)
            ],
            "routes": [
                {
                    "route_id": row.get("flow_id"),
                    "label": row.get("label"),
                    "vessel_type": row.get("vessel_type"),
                    "route_label": row.get("route_label"),
                    "coverage_status": row.get("coverage_status"),
                    "vessel_count": row.get("vessel_count"),
                    "affected_chokepoint_ids": list(row.get("affected_chokepoint_ids") or []),
                    "inferred_commodity": row.get("inferred_commodity"),
                    "inference_confidence": row.get("inference_confidence"),
                    "inference_caveat": row.get("inference_caveat"),
                    "retrieved_at": row.get("retrieved_at"),
                    "source_provider": row.get("source_provider"),
                }
                for row in list(workspace.get("flow_summaries") or [])[:12]
                if isinstance(row, dict)
            ],
            "warnings": warnings,
        }
        sources: list[CopilotSourceRef] = [
            CopilotSourceRef(
                source_id="maritime.workspace",
                label="Sealanes workspace",
                kind="maritime_workspace",
                provider=str(workspace.get("source_provider") or coverage.get("source_provider") or "gamma"),
                origin=str(workspace.get("origin") or "gamma.maritime.workspace"),
                description=(
                    "Normalized maritime workspace with explicit sample/live coverage; "
                    "no congestion, sanctions, cargo, ownership, or vessel-risk label is implied."
                ),
                retrieved_at=workspace.get("retrieved_at") or coverage.get("retrieved_at"),
                navigation_supported=True,
                navigation_tab="maritime",
                navigation_mode=str(workspace.get("mode") or requested_mode),
            ),
            CopilotSourceRef(
                source_id="maritime.coverage",
                label="Sealanes provider coverage",
                kind="provenance",
                provider=str(coverage.get("source_provider") or coverage.get("provider_id") or "unavailable"),
                origin=str(coverage.get("origin") or "gamma.maritime.coverage"),
                description=(
                    f"coverage={coverage_status}; freshness={freshness_label}; "
                    f"historical={bool(coverage.get('supports_historical'))}."
                ),
                retrieved_at=coverage.get("retrieved_at") or coverage.get("source_timestamp"),
                provider_native_id=str(coverage.get("provider_id") or "") or None,
                navigation_supported=False,
                navigation_reason="Coverage metadata is inspectable in Sealanes but has no standalone navigation target.",
            ),
        ]
        for row in summary["chokepoints"]:
            chokepoint_id = str(row.get("chokepoint_id") or "").strip()
            if not chokepoint_id:
                continue
            sources.append(
                CopilotSourceRef(
                    source_id=f"maritime.chokepoint.{self._safe_source_id(chokepoint_id)}",
                    label=str(row.get("name") or chokepoint_id),
                    kind="maritime_chokepoint",
                    provider=str(row.get("source_provider") or sources[0].provider),
                    origin="gamma.maritime.chokepoint_summary",
                    description=(
                        "Latest bounded chokepoint vessel-density observation; congestion and operational risk are unavailable."
                    ),
                    retrieved_at=row.get("retrieved_at"),
                    provider_native_id=chokepoint_id,
                    navigation_supported=True,
                    navigation_tab="maritime",
                    navigation_mode="chokepoints",
                    navigation_context={"chokepoint_id": chokepoint_id},
                )
            )
        for row in summary["routes"]:
            route_id = str(row.get("route_id") or "").strip()
            if not route_id:
                continue
            sources.append(
                CopilotSourceRef(
                    source_id=f"maritime.route.{self._safe_source_id(route_id)}",
                    label=str(row.get("label") or route_id),
                    kind="maritime_route",
                    provider=str(row.get("source_provider") or sources[0].provider),
                    origin="gamma.maritime.flow_summary",
                    description=(
                        "Normalized sample route/flow grouping. Any commodity value is explicitly inferential and caveated."
                    ),
                    retrieved_at=row.get("retrieved_at"),
                    provider_native_id=route_id,
                    navigation_supported=True,
                    navigation_tab="maritime",
                    navigation_mode="trade_flows",
                    navigation_context={"route_id": route_id},
                )
            )
        return CopilotContextBundle(
            domain="maritime",
            current_tab=request.context.current_tab or "maritime",
            summary_data={
                "workspace_mode": request.context.workspace_mode or "research",
                "maritime": summary,
            },
            tool_state={"workspace": workspace},
            sources=sources,
            warnings=dedupe_warnings(warnings),
        )

    def _unavailable_maritime_context(
        self,
        request: CopilotResearchCardRequest,
        warning: str,
        mode: str,
    ) -> CopilotContextBundle:
        return CopilotContextBundle(
            domain="maritime",
            current_tab=request.context.current_tab or "maritime",
            summary_data={
                "workspace_mode": request.context.workspace_mode or "research",
                "maritime": {
                    "status": "unavailable",
                    "mode": mode,
                    "coverage": {
                        "coverage_status": "unavailable",
                        "freshness_label": "unavailable",
                        "supports_live": False,
                        "supports_historical": False,
                    },
                    "counts": {
                        "vessels": 0,
                        "positions": 0,
                        "tracks": 0,
                        "chokepoints": 0,
                        "flow_summaries": 0,
                    },
                    "chokepoints": [],
                    "routes": [],
                    "warnings": [warning],
                },
            },
            sources=[
                CopilotSourceRef(
                    source_id="maritime.unavailable",
                    label="Sealanes provider unavailable",
                    kind="provider_boundary",
                    provider="unavailable",
                    origin="gamma.copilot.maritime",
                    description=warning,
                    retrieved_at=None,
                    navigation_supported=False,
                    navigation_reason=warning,
                )
            ],
            warnings=[warning],
        )

    @staticmethod
    def _commodity_ids_in_text(text: str) -> list[str]:
        """Instrumentos nombrados explícitamente en el texto (GUA-20261021-6)."""
        lowered = str(text or "").lower()
        aliases = {
            "brent": "brent",
            "wti": "wti",
            "natural gas": "henry_hub",
            "henry hub": "henry_hub",
            "heating oil": "heating_oil",
            "gasoline": "gasoline",
            "copper": "copper",
            "gold": "gold",
            "silver": "silver",
            "platinum": "platinum",
            "aluminum": "aluminum",
        }
        found = [
            (match.start(), instrument_id)
            for alias, instrument_id in aliases.items()
            for match in [re.search(rf"\b{re.escape(alias)}\b", lowered)]
            if match is not None
        ]
        return list(dict.fromkeys(instrument_id for _, instrument_id in sorted(found)))

    @classmethod
    def _referenced_commodity_instrument_ids(cls, request: CopilotResearchCardRequest) -> list[str]:
        """Instrumentos de materias primas que la petición o una pestaña incluida referencian.

        GUA-20261021-6: el contexto de Commodities solo llevaba el instrumento seleccionado
        (WTI) aunque Brent era una pata del libro de Strategy Lab incluido. Se recogen las patas
        `commodity` de la composición, los handoffs de Commodities y los nombres del prompt.
        """
        contexts = [request.context]
        if request.synthesis is not None:
            contexts.extend(scope.context for scope in request.synthesis.included_scopes)
        referenced: list[str] = []
        for context in contexts:
            states = [
                context.strategy_lab_state if isinstance(context.strategy_lab_state, dict) else {},
                context.research_state if isinstance(context.research_state, dict) else {},
            ]
            for state in states:
                for key in ("composition", "strategy_composition"):
                    composition = state.get(key)
                    inputs = composition.get("portfolio_inputs") if isinstance(composition, dict) else None
                    for leg in (inputs.get("legs") if isinstance(inputs, dict) else None) or []:
                        if (
                            isinstance(leg, dict)
                            and str(leg.get("asset_class") or "").lower() == "commodity"
                            and str(leg.get("identifier") or "").strip()
                        ):
                            referenced.append(str(leg["identifier"]).strip().lower())
                handoffs = state.get("handoff_context") or state.get("strategy_lab_handoffs")
                for item in (handoffs.get("items") if isinstance(handoffs, dict) else None) or []:
                    if not isinstance(item, dict) or item.get("stale"):
                        continue
                    if str(item.get("source_tab") or "") != "commodities":
                        continue
                    normalized = item.get("normalized_ids") if isinstance(item.get("normalized_ids"), dict) else {}
                    instrument_id = str(normalized.get("instrument_id") or "").strip().lower()
                    if instrument_id:
                        referenced.append(instrument_id)
        referenced.extend(cls._commodity_ids_in_text(str(request.prompt or "")))
        return list(dict.fromkeys(referenced))[:COPILOT_MAX_COMMODITY_FOCUS_INSTRUMENTS]

    @staticmethod
    def _with_referenced_commodity_instruments(
        context: CopilotRequestContext,
        referenced: list[str],
    ) -> CopilotRequestContext:
        if not referenced:
            return context
        state = dict(context.commodities_state or {})
        prior = [str(item) for item in state.get("referenced_instrument_ids") or [] if str(item or "").strip()]
        state["referenced_instrument_ids"] = list(dict.fromkeys([*prior, *referenced]))
        return replace(context, commodities_state=state)

    @staticmethod
    def _commodity_focus_instrument_ids(
        state: dict[str, Any],
        workspace: dict[str, Any],
    ) -> list[str]:
        """Seleccionado + vistos en la sesión + referenciados, limitado a instrumentos conocidos."""
        known = {
            str(row.get("instrument_id") or "").strip().lower()
            for row in [*(workspace.get("instruments") or []), *(workspace.get("curves") or [])]
            if isinstance(row, dict)
        }
        known.discard("")
        ordered = [
            str(workspace.get("selected_instrument_id") or "").strip().lower(),
            *(str(item or "").strip().lower() for item in state.get("viewed_instrument_ids") or []),
            *(str(item or "").strip().lower() for item in state.get("referenced_instrument_ids") or []),
        ]
        return [
            item for item in dict.fromkeys(ordered) if item and item in known
        ][:COPILOT_MAX_COMMODITY_FOCUS_INSTRUMENTS]

    @staticmethod
    def _commodity_instrument_for_request(request: CopilotResearchCardRequest) -> str:
        prompt = str(request.prompt or "").lower()
        by_term = {
            "brent": "brent",
            "wti": "wti",
            "oil": "wti",
            "crude": "wti",
            "natural gas": "henry_hub",
            "copper": "copper",
            "gold": "gold",
        }
        for term, instrument_id in by_term.items():
            if term in prompt:
                return instrument_id
        state = request.context.commodities_state or {}
        workspace = state.get("workspace") if isinstance(state, dict) else None
        if isinstance(workspace, dict) and workspace.get("selected_instrument_id"):
            return str(workspace["selected_instrument_id"])
        return "wti"

    def _build_sitrep_context(self, request: CopilotResearchCardRequest) -> CopilotContextBundle:
        if self.sitrep_service is None:
            raise ValueError("SITREP copilot requires a configured SitrepService.")
        workspace = self.sitrep_service.get_workspace(SitrepWorkspaceRequest(force_refresh=False))
        warnings: list[str] = list(workspace.section_warnings)

        follow_ups: list[dict[str, Any]] = []
        if self.sitrep_service.follow_up_store is not None:
            follow_ups = [
                {
                    "id": item.id,
                    "title": item.title,
                    "source": item.source,
                    "detail": item.detail,
                    "note": item.note,
                    "status": item.status,
                    "saved_at": item.saved_at.isoformat(),
                }
                for item in self.sitrep_service.list_follow_ups()[:12]
            ]
        else:
            warnings.append("SITREP follow-up persistence is not configured; follow-ups are omitted.")

        summary_data: dict[str, Any] = {
            "workspace_mode": request.context.workspace_mode or "research",
            "retrieved_at": workspace.retrieved_at.isoformat(),
            "sections_loaded": [
                section
                for section, payload in (
                    ("equities", workspace.equities_overview),
                    ("indices", workspace.indices_overview),
                    ("macro", workspace.macro_snapshot),
                    ("commodities", workspace.commodities),
                    ("prediction_markets", workspace.prediction_markets),
                    ("news", workspace.news),
                )
                if payload is not None
            ],
            "section_warnings": list(workspace.section_warnings),
            "equities": self._sitrep_overview_summary(workspace.equities_overview),
            "indices": self._sitrep_overview_summary(workspace.indices_overview),
            "macro": self._sitrep_macro_summary(workspace.macro_snapshot),
            "commodities": self._sitrep_commodities_summary(workspace.commodities),
            "prediction_markets": self._sitrep_prediction_summary(workspace.prediction_markets),
            "news": self._sitrep_news_summary(workspace.news),
            "follow_ups": follow_ups,
            "warnings": warnings,
        }

        sources = [
            CopilotSourceRef(
                source_id="sitrep.workspace",
                label="SITREP situation-report workspace",
                kind="workspace",
                provider=workspace.source_provider,
                origin=workspace.origin,
                description="Backend-composed SITREP workspace: equities, indices, macro, commodities, prediction markets, and news sections with per-section degradation warnings.",
                retrieved_at=workspace.retrieved_at,
            )
        ]
        for section, payload in (
            ("equities", workspace.equities_overview),
            ("indices", workspace.indices_overview),
            ("macro", workspace.macro_snapshot),
            ("commodities", workspace.commodities),
            ("news", workspace.news),
        ):
            if payload is None:
                continue
            sources.append(
                CopilotSourceRef(
                    source_id=f"sitrep.{section}",
                    label=f"SITREP {section.replace('_', ' ')} section",
                    kind="workspace_section",
                    provider=str(getattr(payload, "source_provider", "") or "gamma"),
                    origin=str(getattr(payload, "origin", "") or f"gamma.sitrep.{section}"),
                    description=f"{section.replace('_', ' ').title()} payload embedded in the SITREP workspace.",
                    retrieved_at=getattr(payload, "retrieved_at", None),
                )
            )
        if follow_ups:
            sources.append(
                CopilotSourceRef(
                    source_id="sitrep.follow_ups",
                    label="SITREP saved follow-ups",
                    kind="saved_research",
                    provider="gamma_sitrep",
                    origin="sitrep_follow_up_store",
                    description="Locally persisted SITREP triage follow-ups with notes and resolved states.",
                    retrieved_at=workspace.retrieved_at,
                )
            )

        return CopilotContextBundle(
            domain="sitrep",
            current_tab=request.context.current_tab or "sitrep",
            summary_data=summary_data,
            tool_state={"workspace": workspace, "follow_ups": follow_ups},
            sources=sources,
            warnings=dedupe_warnings(warnings),
        )

    @staticmethod
    def _sitrep_overview_summary(overview: Any) -> dict[str, Any] | None:
        if overview is None:
            return None

        def _rank_items(items: Any) -> list[dict[str, Any]]:
            return [
                {"label": item.label, "symbol": item.symbol, "value": item.value}
                for item in list(items)[:3]
            ]

        return {
            "universe_id": overview.universe_id,
            "universe_label": overview.universe_label,
            "timeframe": overview.timeframe,
            "coverage_ratio": overview.coverage.coverage_ratio,
            "coverage_label": overview.coverage_label,
            "freshness_label": getattr(overview.freshness_label, "value", str(overview.freshness_label)),
            "leaders": _rank_items(overview.rankings.leaders),
            "laggards": _rank_items(overview.rankings.laggards),
            "warning_count": len(overview.warnings),
        }

    @staticmethod
    def _sitrep_macro_summary(snapshot: Any) -> dict[str, Any] | None:
        if snapshot is None:
            return None
        rates_policy = getattr(snapshot, "rates_policy", None)
        return {
            "region": snapshot.region,
            "timeframe": snapshot.timeframe,
            "focus_items": [
                {"title": item.title, "why_now": item.why_now}
                for item in snapshot.focus_items[:3]
            ],
            "top_divergences": [
                {"headline": row.headline, "label": row.label}
                for row in snapshot.top_divergences[:3]
            ],
            "upcoming_events": [
                {"title": event.title, "scheduled_at": event.scheduled_at.isoformat()}
                for event in snapshot.upcoming_events[:3]
            ],
            # La tabla Rates del panel de SITREP (GUA-20261105-7): sin ella, Copilot decía
            # que el tipo a 3 meses no estaba en el contexto.
            "rates": CopilotService._rates_table_context(rates_policy),
            "policy_path_headline": rates_policy.path_headline if rates_policy is not None else None,
            "linked_policy_markets": [
                CopilotService._linked_market_context(row)
                for row in (rates_policy.linked_markets[:3] if rates_policy is not None else [])
            ],
            "warning_count": len(snapshot.warnings),
        }

    @staticmethod
    def _sitrep_commodities_summary(workspace: Any) -> dict[str, Any] | None:
        if workspace is None:
            return None
        return {
            "mode": workspace.mode,
            "coverage_status": workspace.coverage.coverage_status,
            "provider": workspace.coverage.source_provider or workspace.coverage.provider_id,
            "freshness_label": workspace.coverage.freshness_label,
            "movers": [
                {
                    "instrument_id": summary.instrument.instrument_id,
                    "name": summary.instrument.name,
                    "family": summary.instrument.family,
                    "latest_change_pct": summary.latest_change_pct,
                    "curve_state": summary.curve_state,
                }
                for summary in workspace.market_summaries[:6]
            ],
            "event_count": len(workspace.events),
            "warning_count": len(workspace.warnings),
        }

    @staticmethod
    def _sitrep_prediction_summary(screener: Any) -> dict[str, Any] | None:
        if screener is None:
            return None
        return {
            "markets": [
                {
                    "market_id": market.market_id,
                    "title": market.title,
                    "venue": market.venue,
                    "status": market.status,
                    "end_time": market.end_time.isoformat() if market.end_time is not None else None,
                    "current_probability": market.current_probability,
                }
                for market in screener.markets[:6]
            ],
            "venues": [venue.venue for venue in screener.venues],
            "warning_count": len(screener.warnings),
        }

    @staticmethod
    def _sitrep_news_summary(feed: Any) -> dict[str, Any] | None:
        if feed is None:
            return None
        return {
            "source_provider": feed.source_provider,
            "freshness_label": getattr(feed.freshness_label, "value", str(feed.freshness_label)),
            "items": [
                {
                    "title": item.title,
                    "source_name": item.source_name,
                    "published_at": item.published_at.isoformat(),
                    "tickers": [
                        entity.symbol
                        for entity in item.detected_entities
                        if getattr(entity, "symbol", None)
                    ],
                }
                for item in feed.items[:10]
            ],
            "warning_count": len(feed.warnings),
        }

    def _build_prediction_market_context(self, request: CopilotResearchCardRequest) -> CopilotContextBundle:
        if self._prompt_requests_prediction_comparison(str(request.prompt or "")):
            return CopilotContextBundle(
                domain="prediction_markets",
                current_tab=request.context.current_tab or "prediction_markets",
                summary_data={"prompt": request.prompt, "status": "awaiting_exact_comparison"},
                tool_state={"prompt": request.prompt}, sources=[], warnings=[],
            )
        market_id = (request.context.prediction_market_id or "").strip()
        if not market_id:
            raise ValueError("Prediction Markets copilot requires a selected market.")

        detail = self.prediction_market_service.get_market_detail(market_id)
        if detail is None:
            raise ValueError(f"Prediction market not found: {market_id}")
        history = self.prediction_market_service.get_probability_history(market_id)
        wallet = self.prediction_market_service.get_wallet_summary(market_id)
        related = self.prediction_market_service.get_related_markets(market_id)
        # Lead-time calibration costs one history request per sampled contract,
        # so the always-on context build uses a deliberately small sample. The
        # dedicated calibration tool exposes the full parameter set.
        calibration = self.prediction_market_service.get_calibration_summary(
            market_id,
            sample_size=PREDICTION_CONTEXT_CALIBRATION_SAMPLE,
        )

        summary_data = {
            "market_id": detail.market_id,
            "selected_market": {
                "title": detail.title,
                "subtitle": detail.subtitle,
                "venue": detail.venue,
                "status": detail.status,
                "category": detail.category,
                "description": detail.description,
                "current_probability": detail.current_probability,
                "probability_label": detail.probability_label,
                "recent_price_change": detail.recent_price_change,
                "end_time": detail.end_time.isoformat() if detail.end_time else None,
                "research_score": detail.research_score,
                "research_rationale": detail.research_rationale,
                "freshness": detail.freshness.__dict__ if detail.freshness is not None else None,
            },
            "history_summary": self._prediction_history_summary(history),
            "wallet_summary": {
                "total_trades": wallet.total_trades if wallet else 0,
                "total_notional": wallet.total_notional if wallet else 0.0,
                "top_participant_share": wallet.top_participant_share if wallet else None,
                "concentration_hhi": wallet.concentration_hhi if wallet else None,
                "participants": [
                    {
                        "display_name": row.display_name,
                        "side": row.side,
                        "trade_count": row.trade_count,
                        "total_size": row.total_size,
                        "current_edge": row.current_edge,
                    }
                    for row in (wallet.participants[:5] if wallet else [])
                ],
                "warnings": list(wallet.warnings if wallet else []),
            },
            "related_markets": [
                {
                    "market_id": row.market_id,
                    "title": row.title,
                    "venue": row.venue,
                    "probability": row.probability,
                    "price_gap": row.price_gap,
                    "relationship": row.relationship,
                    "sibling_scope": getattr(row, "sibling_scope", None),
                    "note": row.note,
                }
                for row in _related_markets_for_model(related, analog_limit=5, sibling_limit=5)
            ],
            "calibration_summary": self._prediction_calibration_summary(calibration),
        }
        sources = [
            CopilotSourceRef(
                source_id="prediction.detail",
                label="Prediction market detail",
                kind="workspace",
                provider=detail.source_provider,
                origin=detail.origin,
                description="Selected prediction market detail payload.",
                retrieved_at=detail.retrieved_at,
            ),
            CopilotSourceRef(
                source_id="prediction.history",
                label="Prediction market history",
                kind="timeseries",
                provider=history[-1].source_provider if history else detail.source_provider,
                origin=history[-1].origin if history else "gamma.prediction.history",
                description="Primary-outcome probability history for the selected market.",
                retrieved_at=history[-1].retrieved_at if history else detail.retrieved_at,
            ),
            CopilotSourceRef(
                source_id="prediction.wallet",
                label="Prediction market wallet flow",
                kind="flow",
                provider=wallet.source_provider if wallet else detail.source_provider,
                origin=wallet.origin if wallet else "gamma.prediction.wallet",
                description="Participant and flow summary for the selected market.",
                retrieved_at=wallet.retrieved_at if wallet else detail.retrieved_at,
            ),
            CopilotSourceRef(
                source_id="prediction.related",
                label="Prediction market related contracts",
                kind="consistency",
                provider=related[0].source_provider if related else detail.source_provider,
                origin=related[0].origin if related else "gamma.prediction.related",
                description="Related or analogous contracts linked to the selected market.",
                retrieved_at=related[0].retrieved_at if related else detail.retrieved_at,
            ),
            CopilotSourceRef(
                source_id="prediction.calibration",
                label="Prediction market calibration",
                kind="analytics",
                provider=calibration.source_provider if calibration else detail.source_provider,
                origin=calibration.origin if calibration else "gamma.prediction.calibration",
                description="Historical calibration summary for the selected venue.",
                retrieved_at=calibration.retrieved_at if calibration else detail.retrieved_at,
            ),
        ]
        warnings = []
        if wallet is not None:
            warnings.extend(wallet.warnings)
        if calibration is not None:
            warnings.extend(calibration.warnings)
        return CopilotContextBundle(
            domain="prediction_markets",
            current_tab=request.context.current_tab or "prediction_markets",
            summary_data=summary_data,
            sources=sources,
            warnings=warnings,
        )

    def _build_crypto_context(self, request: CopilotResearchCardRequest) -> CopilotContextBundle:
        token_id = (request.context.crypto_token_id or "").strip()
        if not token_id:
            raise ValueError("Crypto copilot requires a selected token.")

        detail = self.crypto_service.get_token_detail(token_id)
        if detail is None:
            raise ValueError(f"Crypto token not found: {token_id}")
        history = self.crypto_service.get_price_history(token_id, days=30)
        liquidity = self.crypto_service.get_dex_liquidity(token_id)
        comparison = self.crypto_service.get_comparison(token_id)

        summary_data = {
            "token_id": detail.token_id,
            "selected_token": {
                "name": detail.name,
                "symbol": detail.symbol.upper(),
                "chain": detail.chain,
                "asset_platform_id": detail.asset_platform_id,
                "geckoterminal_network": detail.geckoterminal_network,
                "contract_address": detail.contract_address,
                "market_cap_rank": detail.market_cap_rank,
                "current_price": detail.current_price,
                "market_cap": detail.market_cap,
                "fully_diluted_valuation": detail.fully_diluted_valuation,
                "total_volume": detail.total_volume,
                "turnover_ratio_24h": detail.turnover_ratio_24h,
                "fdv_premium_ratio": detail.fdv_premium_ratio,
                "price_change_pct_24h": detail.price_change_pct_24h,
                "price_change_pct_7d": detail.price_change_pct_7d,
                "price_change_pct_30d": detail.price_change_pct_30d,
                "screen_score": detail.screen_score,
                "screen_rationale": detail.screen_rationale,
                "asset_class": detail.asset_class,
                "categories": list(detail.categories[:8]),
            },
            "price_history_summary": self._crypto_price_history_summary(history),
            "liquidity_summary": {
                "lookup_strategy": liquidity.lookup_strategy if liquidity else None,
                "matched_networks": list(liquidity.matched_networks if liquidity else []),
                "total_reserve_usd": liquidity.total_reserve_usd if liquidity else None,
                "total_volume_24h": liquidity.total_volume_24h if liquidity else None,
                "dominant_dex": liquidity.dominant_dex if liquidity else None,
                "warnings": list(liquidity.warnings if liquidity else []),
                "top_pools": [
                    {
                        "network": row.network,
                        "dex": row.dex,
                        "pair_name": row.pair_name,
                        "reserve_usd": row.reserve_usd,
                        "volume_24h": row.volume_24h,
                        "price_change_pct_24h": row.price_change_pct_24h,
                        # Precio del token elegido en el pool y su desviación del agregado (GUA-20261202-8).
                        "venue_price_usd": row.venue_price_usd,
                        "venue_price_basis": row.venue_price_basis,
                        "venue_price_deviation_pct": row.venue_price_deviation_pct,
                    }
                    for row in (liquidity.pools[:5] if liquidity else [])
                ],
            },
            "comparison_summary": (
                {
                    "target_kind": comparison.target_kind,
                    "target_id": comparison.target_id,
                    "target_label": comparison.target_label,
                    "price_gap_pct_7d": comparison.price_gap_pct_7d,
                    "price_gap_pct_30d": comparison.price_gap_pct_30d,
                    "market_cap_ratio": comparison.market_cap_ratio,
                    "turnover_gap": comparison.turnover_gap,
                    "summary": comparison.summary,
                }
                if comparison is not None
                else None
            ),
        }
        sources = [
            CopilotSourceRef(
                source_id="crypto.detail",
                label="Crypto token detail",
                kind="workspace",
                provider=detail.source_provider,
                origin=detail.origin,
                description="Selected crypto token detail payload.",
                retrieved_at=detail.retrieved_at,
            ),
            CopilotSourceRef(
                source_id="crypto.history",
                label="Crypto price history",
                kind="timeseries",
                provider=history[-1].source_provider if history else detail.source_provider,
                origin=history[-1].origin if history else "gamma.crypto.history",
                description="Selected crypto token price history.",
                retrieved_at=history[-1].retrieved_at if history else detail.retrieved_at,
            ),
        ]
        if liquidity is not None:
            sources.append(
                CopilotSourceRef(
                    source_id="crypto.liquidity",
                    label="Crypto DEX liquidity",
                    kind="flow",
                    provider=liquidity.source_provider,
                    origin=liquidity.origin,
                    description="DEX liquidity summary for the selected crypto token.",
                    retrieved_at=liquidity.retrieved_at,
                )
            )
        if comparison is not None:
            sources.append(
                CopilotSourceRef(
                    source_id="crypto.comparison",
                    label="Crypto comparison",
                    kind="analytics",
                    provider=comparison.source_provider,
                    origin=comparison.origin,
                    description="Relative token or basket comparison for the selected crypto token.",
                    retrieved_at=comparison.retrieved_at,
                )
            )
        return CopilotContextBundle(
            domain="crypto",
            current_tab=request.context.current_tab or "crypto",
            summary_data=summary_data,
            tool_state={
                "token_id": detail.token_id,
            },
            sources=sources,
            warnings=dedupe_warnings(liquidity.warnings if liquidity is not None else []),
        )

    def _build_fundamentals_context(self, request: CopilotResearchCardRequest) -> CopilotContextBundle:
        ticker = self._fundamentals_ticker_from_request(request)
        overview = self.fundamentals_service.get_overview(ticker)
        if overview is None:
            raise ValueError(f"Fundamentals company not found: {ticker}")
        peers = self.fundamentals_service.get_peers(ticker)
        dcf = self.fundamentals_service.get_dcf_model(ticker)
        reverse = self.fundamentals_service.get_reverse_valuation(ticker)
        reference = self.fundamentals_service.get_reference(ticker)
        headline_metrics = [
            {
                "metric_id": metric.metric_id,
                "label": metric.label,
                "display_value": metric.display_value,
                "value": metric.value,
                "source_provider": metric.source_provider,
                "origin": metric.origin,
                "transformation_note": metric.transformation_note,
            }
            for metric in overview.headline_metrics[:10]
        ]
        dcf_summaries = [
            self._fundamentals_dcf_summary(scenario.summary)
            for scenario in (dcf.scenarios if dcf else [])
            if scenario.summary is not None
        ]
        reverse_drivers = [
            {
                "driver_id": driver.driver_id,
                "label": driver.label,
                "implied_value": driver.implied_value,
                "display_value": driver.display_value,
                "base_display_value": driver.base_display_value,
                "gap_display_value": driver.gap_display_value,
                "success": driver.success,
                "warnings": list(driver.warnings),
            }
            for driver in (reverse.drivers[:5] if reverse else [])
        ]
        summary_data = {
            "workspace_mode": request.context.workspace_mode or "research",
            "ticker": overview.company.ticker,
            "company": {
                "name": overview.company.name,
                "exchange": overview.company.exchange,
                "sic_description": overview.company.sic_description,
                "latest_report_period": overview.company.latest_report_period.isoformat() if overview.company.latest_report_period else None,
                "latest_filing_date": overview.company.latest_filing_date.isoformat() if overview.company.latest_filing_date else None,
            },
            "company_summary": {
                "summary": overview.company_summary.summary if overview.company_summary else None,
                "source_form": overview.company_summary.source_form if overview.company_summary else None,
                "accession_number": overview.company_summary.accession_number if overview.company_summary else None,
                "section": overview.company_summary.section if overview.company_summary else None,
                "model_provider": overview.company_summary.model_provider if overview.company_summary else None,
                "origin": overview.company_summary.origin if overview.company_summary else None,
                "warnings": list(overview.company_summary.warnings) if overview.company_summary else [],
            },
            "headline_metrics": headline_metrics,
            "peer_basket": {
                "label": peers.peer_basket.basket_label if peers else overview.peer_basket.basket_label if overview.peer_basket else None,
                "tickers": list(peers.peer_basket.display_order if peers else overview.peer_basket.display_order if overview.peer_basket else []),
                "user_edited": peers.peer_basket.user_edited if peers else overview.peer_basket.user_edited if overview.peer_basket else False,
            },
            "dcf": {
                "active_scenario_id": dcf.active_scenario_id if dcf else None,
                "summaries": dcf_summaries,
                "warnings": list(dcf.warnings if dcf else []),
            },
            "reverse_valuation": {
                "current_price": reverse.current_price if reverse else None,
                "target_enterprise_value": reverse.target_enterprise_value if reverse else None,
                "drivers": reverse_drivers,
                "warnings": list(reverse.warnings if reverse else []),
            },
            "reference": {
                "filings": len(reference.filings) if reference else len(overview.filings),
                "trace_rows": len(reference.inspection.traces) if reference and reference.inspection else 0,
                "coverage_warnings": len(reference.inspection.warnings) if reference and reference.inspection else 0,
            },
        }
        sources = [
            CopilotSourceRef(
                source_id="fundamentals.company",
                label="Fundamentals company context",
                kind="workspace",
                provider=overview.company.source_provider,
                origin=overview.company.origin,
                description="Selected company profile, filing metadata, headline metrics, and warnings.",
                retrieved_at=overview.company.retrieved_at,
            )
        ]
        if overview.company_summary is not None:
            sources.append(
                CopilotSourceRef(
                    source_id="fundamentals.company_summary",
                    label="Fundamentals company business summary",
                    kind="filing",
                    provider=overview.company_summary.source_provider,
                    origin=overview.company_summary.origin,
                    description="Business summary sourced from the latest annual filing business section, with metadata fallback when extraction is unavailable.",
                    retrieved_at=overview.company_summary.retrieved_at,
                )
            )
        if dcf is not None:
            sources.append(
                CopilotSourceRef(
                    source_id="fundamentals.dcf",
                    label="Fundamentals DCF model",
                    kind="analytics",
                    provider=dcf.source_provider,
                    origin=dcf.origin,
                    description="Bear/Base/Bull DCF model and sensitivity context.",
                    retrieved_at=dcf.retrieved_at,
                )
            )
        if reverse is not None:
            sources.append(
                CopilotSourceRef(
                    source_id="fundamentals.reverse_valuation",
                    label="Fundamentals reverse valuation",
                    kind="analytics",
                    provider=reverse.source_provider,
                    origin=reverse.origin,
                    description="Market-implied expectation outputs derived by Gamma.",
                    retrieved_at=reverse.retrieved_at,
                )
            )
        if reference is not None:
            sources.append(
                CopilotSourceRef(
                    source_id="fundamentals.reference",
                    label="Fundamentals reference and filings",
                    kind="filing",
                    provider=reference.source_provider,
                    origin=reference.origin,
                    description="SEC filing chronology and raw-versus-normalized source trace.",
                    retrieved_at=reference.retrieved_at,
                )
            )
        return CopilotContextBundle(
            domain="fundamentals",
            current_tab=request.context.current_tab or "fundamentals",
            summary_data=summary_data,
            tool_state={"ticker": overview.company.ticker},
            sources=sources,
            warnings=dedupe_warnings(
                overview.warnings,
                peers.warnings if peers else [],
                dcf.warnings if dcf else [],
                reverse.warnings if reverse else [],
                reference.warnings if reference else [],
            ),
        )

    def _tool_get_portfolio_positions_summary(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        snapshot = self._portfolio_snapshot_from_bundle(context)
        source = CopilotSourceRef(
            source_id="portfolio.snapshot.drilldown",
            label="Portfolio snapshot drilldown",
            kind="workspace",
            provider="gamma",
            origin="gamma.portfolio.snapshot",
            description="Expanded position and exposure summary for the active Gamma portfolio.",
            retrieved_at=snapshot.get("timestamp"),
        )
        output = summarize_portfolio_snapshot(snapshot, position_limit=10, bucket_limit=8)
        return CopilotToolExecution(
            output=output or {},
            trace=CopilotToolTrace(
                tool_name="get_portfolio_positions_summary",
                summary="Expanded the active portfolio into top positions, exposure, and concentration context.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_portfolio_performance_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        performance = self._portfolio_performance_from_bundle(context)
        history = self._portfolio_history_from_bundle(context)
        sources: list[CopilotSourceRef] = []
        source_ids: list[str] = []

        if performance is not None:
            performance_points = performance.get("performance_points", [])
            sources.append(
                CopilotSourceRef(
                    source_id="portfolio.performance.drilldown",
                    label="Portfolio performance drilldown",
                    kind="analytics",
                    provider="gamma",
                    origin="gamma.portfolio.performance",
                    description="Expanded portfolio performance and benchmark context.",
                    retrieved_at=performance_points[-1].get("timestamp") if performance_points else None,
                )
            )
            source_ids.append("portfolio.performance.drilldown")
        if history is not None:
            history_points = history.get("points", [])
            sources.append(
                CopilotSourceRef(
                    source_id="portfolio.history.drilldown",
                    label="Portfolio history drilldown",
                    kind="timeseries",
                    provider="gamma",
                    origin="gamma.portfolio.history",
                    description="Expanded local portfolio history context.",
                    retrieved_at=history_points[-1].get("timestamp") if history_points else None,
                )
            )
            source_ids.append("portfolio.history.drilldown")

        output = {
            "performance": summarize_portfolio_performance(performance),
            "history": summarize_portfolio_history(history),
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_portfolio_performance_context",
                summary="Expanded the active portfolio performance overlay and local-history context.",
                arguments={},
                source_ids=source_ids,
            ),
            sources=sources,
        )

    def _tool_get_research_scope_summary(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        result = self._research_result_from_bundle(context)
        performance_points = result.get("performance_points", [])
        sources = [
            CopilotSourceRef(
                source_id="research.result.drilldown",
                label="Research scope drilldown",
                kind="workspace",
                provider="gamma",
                origin="gamma.research.analyze",
                description="Expanded active research scope, weights, and structure context.",
                retrieved_at=performance_points[-1].get("timestamp") if performance_points else None,
            )
        ]
        if isinstance(result.get("snapshot"), dict):
            sources.append(
                CopilotSourceRef(
                    source_id="research.snapshot.drilldown",
                    label="Research snapshot drilldown",
                    kind="workspace",
                    provider="gamma",
                    origin="gamma.research.snapshot",
                    description="Expanded snapshot attached to the active research run.",
                    retrieved_at=result["snapshot"].get("timestamp"),
                )
            )
        return CopilotToolExecution(
            output=summarize_research_result(result, weight_limit=10, constituent_limit=10) or {},
            trace=CopilotToolTrace(
                tool_name="get_research_scope_summary",
                summary="Expanded the active research scope into weights, structure, and benchmark context.",
                arguments={},
                source_ids=[source.source_id for source in sources],
            ),
            sources=sources,
        )

    def _tool_get_research_coverage_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        result = self._research_result_from_bundle(context)
        performance_points = result.get("performance_points", [])
        source = CopilotSourceRef(
            source_id="research.coverage.drilldown",
            label="Research coverage drilldown",
            kind="analytics",
            provider="gamma",
            origin="gamma.research.coverage",
            description="Expanded research coverage and constituent context for the active run.",
            retrieved_at=performance_points[-1].get("timestamp") if performance_points else None,
        )
        research_summary = summarize_research_result(result, weight_limit=12, constituent_limit=12) or {}
        output = {
            "coverage": research_summary.get("coverage"),
            "top_constituents": research_summary.get("top_constituents"),
            "best_constituent": research_summary.get("best_constituent"),
            "worst_constituent": research_summary.get("worst_constituent"),
            "weighted_leader": research_summary.get("weighted_leader"),
            "warnings": research_summary.get("warnings", []),
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_research_coverage_context",
                summary="Expanded the active research result into coverage and constituent-level context.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_inspect_equity_research_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        max_rows = max(1, min(12, int(self._optional_float(arguments.get("max_rows")) or 8)))
        result = context.tool_state.get("result")
        overview = context.tool_state.get("overview")
        operator_analysis = context.tool_state.get("operator_analysis")
        symbol = str(arguments.get("symbol") or "").strip().upper()
        if not symbol and isinstance(result, dict):
            symbol = str(
                result.get("primary_symbol")
                or (result.get("scope") or {}).get("primary_symbol")
                or ""
            ).strip().upper()
        scope_summary = (
            summarize_research_result(
                result,
                weight_limit=max_rows,
                constituent_limit=max_rows,
            )
            if isinstance(result, dict)
            else None
        )
        if scope_summary is None and isinstance(operator_analysis, dict):
            scope_summary = operator_analysis
        overview_summary = self._equity_research_overview_drilldown(overview, max_rows=max_rows)
        warnings = dedupe_warnings(
            result.get("warnings", []) if isinstance(result, dict) else [],
            overview.get("warnings", []) if isinstance(overview, dict) else [],
            operator_analysis.get("warnings", [])
            if isinstance(operator_analysis, dict)
            else [],
        )
        if scope_summary is None and overview_summary is None:
            warnings.append(
                "Equity Research context is unavailable: no normalized scope or overview was loaded."
            )
        status = "ready"
        if scope_summary is None and overview_summary is None:
            status = "unavailable"
        elif warnings or self._research_summary_degraded(scope_summary):
            status = "degraded"

        sources: list[CopilotSourceRef] = []
        retrieved_at = None
        if isinstance(result, dict):
            points = result.get("performance_points") or []
            retrieved_at = (
                points[-1].get("timestamp")
                if points and isinstance(points[-1], dict)
                else result.get("retrieved_at")
            )
            sources.append(
                CopilotSourceRef(
                    source_id=f"equity_research.scope.{self._safe_source_id(symbol or 'active')}",
                    label=f"{symbol or 'Active'} Equity Research scope",
                    kind="equity_research",
                    provider=str(result.get("source_provider") or "gamma"),
                    origin=str(result.get("origin") or "gamma.research.analyze"),
                    description="Bounded normalized Equity Research scope, benchmark, coverage, and constituent analytics.",
                    retrieved_at=retrieved_at,
                    provider_native_id=symbol or None,
                    navigation_supported=True,
                    navigation_tab="equity_research",
                    navigation_mode="single_name" if symbol else "overview",
                    navigation_context={
                        key: value
                        for key, value in {
                            "symbol": symbol,
                            "timeframe": str(
                                result.get("lookback_days")
                                or (result.get("scope") or {}).get("lookback_days")
                                or ""
                            ),
                        }.items()
                        if value
                    },
                )
            )
        elif isinstance(operator_analysis, dict):
            operator_scope = (
                operator_analysis.get("scope")
                if isinstance(operator_analysis.get("scope"), dict)
                else {}
            )
            symbol = symbol or str(operator_scope.get("primary_symbol") or "").strip().upper()
            provenance = (
                operator_analysis.get("provenance")
                if isinstance(operator_analysis.get("provenance"), dict)
                else {}
            )
            sources.append(
                CopilotSourceRef(
                    source_id=f"equity_research.scope.{self._safe_source_id(symbol or 'active')}",
                    label=f"{symbol or 'Active'} Equity Research scope",
                    kind="equity_research",
                    provider=str(provenance.get("source_provider") or "gamma"),
                    origin="gamma.research.analyze",
                    description="Bounded normalized Equity ResearchService single-name analysis.",
                    retrieved_at=provenance.get("retrieved_at"),
                    provider_native_id=symbol or None,
                    navigation_supported=True,
                    navigation_tab="equity_research",
                    navigation_mode="single_name",
                    navigation_context={
                        "symbol": symbol,
                        "timeframe": str(operator_scope.get("lookback_days") or "252"),
                    },
                )
            )
        if isinstance(overview, dict):
            sources.append(
                CopilotSourceRef(
                    source_id="equity_research.overview.drilldown",
                    label="Equity Research market overview",
                    kind="equity_research_overview",
                    provider=str(overview.get("source_provider") or "gamma"),
                    origin=str(overview.get("origin") or "gamma.research.overview"),
                    description="Bounded normalized Equity Research market map, rankings, coverage, and benchmark context.",
                    retrieved_at=overview.get("retrieved_at"),
                    navigation_supported=True,
                    navigation_tab="equity_research",
                    navigation_mode="overview",
                )
            )
        output = {
            "status": status,
            "scope": scope_summary,
            "overview": overview_summary,
            "symbol": symbol or None,
            "timeframe": (
                (result or {}).get("lookback_days")
                if isinstance(result, dict)
                else (
                    (operator_analysis.get("scope") or {}).get("lookback_days")
                    if isinstance(operator_analysis, dict)
                    else (overview or {}).get("timeframe")
                    if isinstance(overview, dict)
                    else None
                )
            ),
            "assumptions": [
                "Benchmark-relative fields use the benchmark carried by the normalized Research result.",
                "Missing history or peer coverage remains missing and is not imputed.",
            ],
            "source_ids": [source.source_id for source in sources],
            "warnings": warnings,
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="inspect_equity_research_context",
                summary=(
                    f"Inspected bounded Equity Research context for {symbol or 'the active overview'}; "
                    f"status={status}."
                ),
                arguments={"symbol": symbol or None, "max_rows": max_rows},
                source_ids=output["source_ids"],
            ),
            sources=sources,
        )

    @staticmethod
    def _equity_research_overview_drilldown(
        overview: Any,
        *,
        max_rows: int,
    ) -> dict[str, Any] | None:
        if not isinstance(overview, dict):
            return None
        nodes = [row for row in overview.get("nodes", []) if isinstance(row, dict)]
        rankings = overview.get("rankings") if isinstance(overview.get("rankings"), dict) else {}
        return {
            "universe_id": overview.get("universe_id"),
            "universe_label": overview.get("universe_label"),
            "benchmark_symbol": overview.get("benchmark_symbol"),
            "timeframe": overview.get("timeframe"),
            "coverage": overview.get("coverage"),
            "freshness_label": overview.get("freshness_label"),
            "leaders": list(rankings.get("leaders") or [])[:max_rows],
            "laggards": list(rankings.get("laggards") or [])[:max_rows],
            "nodes": [
                {
                    key: row.get(key)
                    for key in (
                        "instrument_id",
                        "symbol",
                        "display_symbol",
                        "name",
                        "sector",
                        "industry",
                        "return_value",
                        "volatility",
                        "market_cap",
                        "freshness_label",
                        "source_provider",
                        "retrieved_at",
                        "origin",
                        "transformation_note",
                    )
                    if key in row
                }
                for row in nodes[:max_rows]
            ],
            "source_provider": overview.get("source_provider"),
            "retrieved_at": overview.get("retrieved_at"),
            "origin": overview.get("origin"),
            "transformation_note": overview.get("transformation_note"),
            "warnings": list(overview.get("warnings") or []),
        }

    @staticmethod
    def _research_summary_degraded(summary: dict[str, Any] | None) -> bool:
        if not isinstance(summary, dict):
            return True
        coverage = summary.get("coverage")
        if isinstance(coverage, dict):
            missing = coverage.get("missing_symbols") or coverage.get("missing")
            return bool(missing)
        return False

    @staticmethod
    def _prompt_requests_research_basket(prompt: str) -> bool:
        text = str(prompt or "").lower()
        return bool(re.search(r"\bresearch\s+(?:scope|basket)\b", text) and re.search(r"\b(?:basket|weights?|weighted)\b", text))

    @staticmethod
    def _normalize_research_basket_arguments(arguments: dict[str, Any]) -> dict[str, Any]:
        if set(arguments) != {"positions", "benchmark_symbol", "lookback_days"}:
            raise ValueError("Research basket requires exact positions, benchmark_symbol and lookback_days.")
        def symbol(value: Any) -> str:
            if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9.^=-]{0,31}", value.strip()):
                raise ValueError("Research basket requires explicit listed-market symbols.")
            return value.strip().upper()
        benchmark = symbol(arguments["benchmark_symbol"])
        days = arguments["lookback_days"]
        if isinstance(days, bool) or not isinstance(days, int) or not 20 <= days <= MAX_RISK_LOOKBACK_DAYS:
            raise ValueError(f"lookback_days must be an integer from 20 to {MAX_RISK_LOOKBACK_DAYS}.")
        rows = arguments["positions"]
        if not isinstance(rows, list) or not 1 <= len(rows) <= 100:
            raise ValueError("Research basket requires 1 to 100 exact positions.")
        positions = []
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"symbol", "weight"}:
                raise ValueError("Each research position requires only symbol and weight.")
            ticker = symbol(row["symbol"])
            weight = row["weight"]
            if ticker in seen:
                raise ValueError(f"Duplicate research symbol: {ticker}.")
            if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not math.isfinite(weight) or not 0 < weight <= 1:
                raise ValueError("Research weights must be finite positive fractions no greater than one.")
            seen.add(ticker)
            positions.append({"symbol": ticker, "weight": float(weight)})
        if not math.isclose(sum(row["weight"] for row in positions), 1.0, rel_tol=0, abs_tol=1e-9):
            raise ValueError("Research weights must sum to one; Gamma will not silently reweight the basket.")
        return {"positions": positions, "benchmark_symbol": benchmark, "lookback_days": days}

    @classmethod
    def _explicit_research_basket_arguments(cls, prompt: str) -> dict[str, Any] | None:
        # Narrow offline fallback. General language translation belongs to the model.
        basket = re.search(r"\[([^\[\]]+)\]", prompt)
        benchmark = re.search(r"\b(?:benchmark|against)\s+([A-Za-z][A-Za-z0-9.^=-]*)\b", prompt, re.I)
        window = re.search(r"\b(?:over|lookback)\s+(\d+)\s*(?:days?|d)\b", prompt, re.I)
        if not basket or not benchmark or not window:
            return None
        positions = []
        for text in basket.group(1).split(","):
            match = re.fullmatch(r"\s*([A-Za-z][A-Za-z0-9.^=-]*)\s*[:=]\s*(\d+(?:\.\d+)?)\s*(%)?\s*", text)
            if not match:
                return None
            positions.append({"symbol": match.group(1), "weight": float(match.group(2)) / (100 if match.group(3) else 1)})
        try:
            return cls._normalize_research_basket_arguments({"positions": positions, "benchmark_symbol": benchmark.group(1), "lookback_days": int(window.group(1))})
        except ValueError:
            return None

    def _tool_run_research_basket_analysis(self, arguments: dict[str, Any], context: CopilotContextBundle) -> CopilotToolExecution:
        inputs = self._normalize_research_basket_arguments(arguments)
        if self.research_provider is None:
            raise ValueError("Research provider is unavailable to Copilot.")
        analysis = ResearchService(self.research_provider).analyze(ResearchAnalysisRequest(
            scope_type=ResearchScopeType.SYNTHETIC_PORTFOLIO, primary_symbol="",
            synthetic_positions=[SyntheticPosition(**row) for row in inputs["positions"]],
            benchmark_symbol=inputs["benchmark_symbol"], lookback_days=inputs["lookback_days"],
            enforce_observation_limit=True,
        ))
        normalized = {**inputs, "synthetic_positions": inputs["positions"]}
        output = self._research_scope_analysis_operator_summary(analysis, normalized=normalized, constituent_limit=100)
        output["status"] = "ready"
        requested_symbols = {row["symbol"] for row in inputs["positions"]}
        available_symbols = {str(symbol).upper() for symbol in analysis.available_symbols}
        if analysis.missing_symbols or analysis.perf.empty or available_symbols != requested_symbols:
            output["status"] = "unavailable"
            output["metrics"] = {}
            output["top_constituents"] = []
            output["warnings"].append("The exact requested basket is unavailable; no partial-basket result is materialized.")
        elif output["warnings"] or analysis.benchmark_returns.empty:
            output["status"] = "degraded"
        def points(series: Any) -> list[dict[str, Any]]:
            if series.empty or output["status"] == "unavailable":
                return []
            cumulative = (1.0 + series).cumprod() - 1.0
            indices = sorted({round(i * (len(cumulative) - 1) / max(1, min(400, len(cumulative)) - 1)) for i in range(min(400, len(cumulative)))})
            return [{"time": int(cumulative.index[i].timestamp()), "value": float(cumulative.iloc[i]) * 100} for i in indices if math.isfinite(float(cumulative.iloc[i]))]
        output["performance_points"] = points(analysis.perf)
        output["benchmark_points"] = points(analysis.benchmark_returns)
        if max(len(analysis.perf), len(analysis.benchmark_returns)) > 400:
            output["warnings"].append("Charts are sampled to at most 400 points; statistics use all observations.")
        source = CopilotSourceRef(
            source_id=f"research.basket.{self._stable_working_identity(inputs)}", label="Exact Research basket analysis",
            kind="analytics", provider=analysis.source_provider, origin="gamma.research.analyze",
            retrieved_at=analysis.snapshot.timestamp if analysis.snapshot else now_utc(),
            description="Read-only exact basket analytics from Gamma ResearchService.",
        )
        return CopilotToolExecution(output=output, trace=CopilotToolTrace(
            tool_name="run_research_basket_analysis", arguments=inputs,
            summary=f"Research basket analysis: {output['status']}.", source_ids=[source.source_id],
        ), sources=[source])

    def _tool_run_research_scope_analysis(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        if self.research_provider is None:
            raise ValueError("Research provider is unavailable to Copilot.")
        normalized = self._normalize_research_scope_analysis_arguments(arguments, context)
        research_service = ResearchService(self.research_provider)
        analysis = research_service.analyze(
            ResearchAnalysisRequest(
                scope_type=normalized["scope_type"],
                primary_symbol=normalized["primary_symbol"],
                synthetic_positions=[
                    SyntheticPosition(
                        symbol=position["symbol"],
                        weight=position["weight"],
                        instrument_id=position.get("instrument_id"),
                        display_symbol=position.get("display_symbol"),
                        sec_type=position.get("sec_type"),
                        currency=position.get("currency"),
                        exchange=position.get("exchange"),
                        primary_exchange=position.get("primary_exchange"),
                        provider=position.get("provider"),
                        provider_id=position.get("provider_id"),
                    )
                    for position in normalized["synthetic_positions"]
                ],
                benchmark_symbol=normalized["benchmark_symbol"],
                lookback_days=normalized["lookback_days"],
            )
        )
        output = self._research_scope_analysis_operator_summary(
            analysis,
            normalized=normalized,
        )
        source = CopilotSourceRef(
            source_id="research.scope_analysis.operator",
            label="Research scope operator analysis",
            kind="analytics",
            provider=analysis.source_provider,
            origin="gamma.research.analyze",
            description="Read-only Research Operator analysis of the active or supplied Research scope.",
            retrieved_at=analysis.snapshot.timestamp if analysis.snapshot is not None else now_utc(),
        )
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="run_research_scope_analysis",
                summary=f"Ran read-only Research scope analysis for {normalized['scope_type'].value}.",
                arguments={
                    "scope_type": normalized["scope_type"].value,
                    "primary_symbol": normalized["primary_symbol"],
                    "benchmark_symbol": normalized["benchmark_symbol"],
                    "lookback_days": normalized["lookback_days"],
                    "synthetic_position_count": len(normalized["synthetic_positions"]),
                    "synthetic_positions": deepcopy(normalized["synthetic_positions"]),
                },
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_run_strategy_lab_backtest(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        result_kind, result = self._strategy_lab_active_result(context, arguments.get("result_kind"))
        source = CopilotSourceRef(
            source_id=f"strategy_lab.{result_kind}.operator_backtest",
            label="Strategy Lab operator backtest",
            kind="analytics",
            provider=str(result.get("source_provider") or "gamma"),
            origin=str(result.get("origin") or "gamma.strategy_lab"),
            description="Read-only Research Operator summary of the active Strategy Lab analysis result.",
            retrieved_at=result.get("retrieved_at"),
        )
        output = self._strategy_lab_operator_summary(result_kind, result)
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="run_strategy_lab_backtest",
                summary=f"Summarized the active Strategy Lab {result_kind.replace('_', ' ')} as a read-only backtest.",
                arguments={"result_kind": result_kind},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_run_strategy_lab_portfolio_backtest(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del context
        if self.research_provider is None:
            raise ValueError("Research provider is unavailable to Copilot.")
        normalized = self._normalize_strategy_lab_portfolio_arguments(arguments)
        result = ResearchService(self.research_provider).compose_strategy_lab_portfolio(
            StrategyLabPortfolioCompositionRequest(
                name=normalized["name"],
                legs=[
                    StrategyLabPortfolioLeg(
                        label=leg["label"],
                        asset_class=leg["asset_class"],
                        identifier=leg["identifier"],
                        weight=leg["weight"],
                        value_kind="return",
                    )
                    for leg in normalized["legs"]
                ],
                benchmark_symbol=normalized["benchmark_symbol"],
                lookback_days=normalized["lookback_days"],
                min_observations=normalized["min_observations"],
            )
        )
        metrics = self._metrics_to_dict(result.metrics)
        for key in ("start_date", "end_date"):
            value = metrics.get(key)
            if isinstance(value, datetime):
                metrics[key] = value.isoformat()
        public_inputs = {key: deepcopy(value) for key, value in normalized.items() if key != "warnings"}
        output = {
            "status": "ready",
            "name": result.name,
            "inputs": public_inputs,
            "temporary_assumptions": {
                "benchmark_symbol": normalized["benchmark_symbol"],
                "lookback_days": normalized["lookback_days"],
                "min_observations": normalized["min_observations"],
                "weight_normalization": "gross_signed_exposure",
                "risk_free_rate": 0.0,
                "transaction_costs_included": False,
                "slippage_included": False,
                "rebalancing_simulated": False,
            },
            "metrics": metrics,
            "coverage": {
                "return_points": int(len(result.returns)),
                "benchmark_points": int(len(result.benchmark_returns)),
                "rolling_points": len(result.rolling_points),
                "monthly_periods": len(result.monthly_returns),
                "annual_periods": len(result.annual_returns),
            },
            "period_returns": {
                "monthly": [asdict(item) for item in result.monthly_returns[-12:]],
                "annual": [asdict(item) for item in result.annual_returns[-10:]],
            },
            "leg_contributions": dict(result.leg_contributions),
            "risk_legs": [
                {
                    "leg_id": leg.leg_id,
                    "label": leg.label,
                    "symbol": leg.symbol,
                    "instrument_id": leg.instrument_id,
                    "weight": leg.weight,
                    "return_point_count": len(leg.return_points),
                    "source_provider": leg.source_provider,
                    "warnings": list(leg.warnings),
                }
                for leg in result.risk_legs
            ],
            "alignment_diagnostics": deepcopy(result.alignment_diagnostics),
            "source_provider": result.source_provider,
            "retrieved_at": result.retrieved_at.isoformat(),
            "origin": result.origin,
            "transformation_note": result.transformation_note,
            "freshness_label": result.freshness_label,
            "warnings": dedupe_warnings(
                normalized["warnings"],
                result.warnings,
                [
                    "Temporary assumptions are session-ephemeral and editable in Strategy Lab Composer.",
                    "No transaction costs, slippage, or rebalancing are simulated in this historical research run.",
                ],
            ),
        }
        source = CopilotSourceRef(
            source_id=f"strategy_lab.portfolio.{self._safe_source_id(self._stable_working_identity(normalized))}",
            label=f"{result.name} temporary Strategy Lab backtest",
            kind="analytics",
            provider=result.source_provider,
            origin=result.origin,
            description=(
                "Exact signed listed-market legs resolved and composed as a read-only, session-ephemeral Strategy Lab run."
            ),
            retrieved_at=result.retrieved_at,
            navigation_supported=True,
            navigation_tab="strategy_lab",
            navigation_mode="composer",
            navigation_context={
                "benchmark_symbol": normalized["benchmark_symbol"],
                "leg_count": str(len(normalized["legs"])),
            },
        )
        trace_arguments = {key: deepcopy(value) for key, value in normalized.items() if key != "warnings"}
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="run_strategy_lab_portfolio_backtest",
                summary=(
                    f"Composed {len(normalized['legs'])} exact signed leg(s) for a temporary Strategy Lab "
                    f"backtest against {normalized['benchmark_symbol']}; status={output['status']}."
                ),
                arguments=trace_arguments,
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_strategy_lab_handoff_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        handoff_context = context.tool_state.get("handoff_context")
        if not isinstance(handoff_context, dict):
            handoff_context = self._summarize_strategy_lab_handoff_context(None)
        sources = self._strategy_lab_handoff_sources(handoff_context)
        source_ids = [source.source_id for source in sources]
        return CopilotToolExecution(
            output={
                "context_state": handoff_context.get("context_state"),
                "computed_context_state": handoff_context.get("computed_context_state"),
                "current_count": handoff_context.get("current_count"),
                "stale_count": handoff_context.get("stale_count"),
                "status_counts": dict(handoff_context.get("status_counts") or {}),
                "has_pending": bool(handoff_context.get("has_pending")),
                "has_resolved": bool(handoff_context.get("has_resolved")),
                "has_unsupported": bool(handoff_context.get("has_unsupported")),
                "has_errors": bool(handoff_context.get("has_errors")),
                "items": list(handoff_context.get("items", []) or []),
                "warnings": list(handoff_context.get("warnings", []) or []),
            },
            trace=CopilotToolTrace(
                tool_name="get_strategy_lab_handoff_context",
                summary=(
                    "Expanded Strategy Lab handoff context: "
                    f"{handoff_context.get('current_count', 0)} current, "
                    f"{handoff_context.get('stale_count', 0)} stale."
                ),
                arguments={},
                source_ids=source_ids,
            ),
            sources=sources,
        )

    def _tool_run_hypothetical_portfolio_comparison(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        if self.research_provider is None:
            raise ValueError("Research provider is unavailable to Copilot.")
        normalized = self._normalize_hypothetical_portfolio_arguments(arguments)
        research_service = ResearchService(self.research_provider)
        analysis = research_service.analyze(
            ResearchAnalysisRequest(
                scope_type=ResearchScopeType.SYNTHETIC_PORTFOLIO,
                synthetic_positions=[
                    SyntheticPosition(
                        symbol=leg["symbol"],
                        weight=leg["weight"],
                        sec_type=leg.get("sec_type") or None,
                        currency=leg.get("currency") or None,
                        exchange=leg.get("exchange") or None,
                    )
                    for leg in normalized["legs"]
                ],
                benchmark_symbol=normalized["benchmark_symbol"],
                lookback_days=normalized["lookback_days"],
                enforce_observation_limit=True,
            )
        )
        comparison = research_service.compare_research(
            ResearchComparisonRequest(
                left=ResearchComparisonLeg(
                    label=normalized["portfolio_label"],
                    object_type="hypothetical_portfolio",
                    returns=analysis.perf,
                ),
                right=ResearchComparisonLeg(
                    label=normalized["benchmark_symbol"],
                    object_type="benchmark",
                    returns=analysis.benchmark_returns,
                ),
            )
        )
        output = self._hypothetical_portfolio_comparison_summary(
            normalized=normalized,
            analysis=analysis,
            comparison=comparison,
        )
        comparison_source = CopilotSourceRef(
            source_id="research.hypothetical_portfolio.operator_comparison",
            label="Hypothetical portfolio comparison",
            kind="analytics",
            provider=comparison.source_provider,
            origin=comparison.origin,
            description="Read-only Research Operator comparison of a temporary hypothetical portfolio against a benchmark.",
            retrieved_at=comparison.retrieved_at,
        )
        sources = [comparison_source]
        source_ids = [comparison_source.source_id]
        if normalized["include_risk_analysis"]:
            risk_output, risk_source = self._hypothetical_portfolio_risk_handoff(normalized)
            output["risk_handoff"] = risk_output
            output["warnings"] = dedupe_warnings(output.get("warnings", []), risk_output.get("warnings", []))
            if risk_source is not None:
                sources.append(risk_source)
                source_ids.append(risk_source.source_id)
        else:
            output["risk_handoff"] = {
                "status": "not_requested",
                "summary": "Optional read-only Risk handoff was not requested for this hypothetical comparison.",
                "warnings": [],
            }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="run_hypothetical_portfolio_comparison",
                summary=(
                    f"Compared {normalized['portfolio_label']} against {normalized['benchmark_symbol']} "
                    "as a read-only hypothetical research portfolio."
                ),
                arguments=normalized,
                source_ids=source_ids,
            ),
            sources=sources,
        )

    @staticmethod
    def _working_evidence_intent(prompt: str) -> str | None:
        if re.search(r"\bwork_[a-f0-9]{24}\b", prompt):
            return "retained_analysis_research"
        if re.search(r"\bmacro series\b", prompt, re.I):
            return "macro_series_analysis"
        if re.search(r"\bcrypto token\b", prompt, re.I):
            return "crypto_token_analysis"
        return None

    @staticmethod
    def _working_evidence_arguments(tool_id: str, prompt: str) -> dict[str, Any] | None:
        if tool_id == "read_working_analysis":
            match = re.search(r"\bwork_[a-f0-9]{24}\b", prompt)
            return {"analysis_id": match.group()} if match else None
        if tool_id == "run_macro_series_analysis":
            series = re.search(r"\bmacro series\s+([a-z0-9-]+)", prompt, re.I)
            region = re.search(r"\b(US|EU|Global)\b", prompt, re.I)
            timeframe = re.search(r"\b(1M|3M|6M|1Y)\b", prompt, re.I)
            if series and region and timeframe:
                return {"series_id": series[1].lower(), "region": "Global" if region[1].lower() == "global" else region[1].upper(), "timeframe": timeframe[1].upper()}
        if tool_id == "run_crypto_token_analysis":
            token = re.search(r"\bcrypto token\s+([a-z0-9-]+)", prompt, re.I)
            days = re.search(r"\b(\d+)\s*days?\b", prompt, re.I)
            if token and days:
                return {"token_id": token[1].lower(), "days": int(days[1])}
        return None

    def _read_working_analysis(self, arguments: dict[str, Any], request: CopilotResearchCardRequest | None) -> CopilotToolExecution:
        analysis = self.store.get_working_analysis(str(arguments.get("analysis_id") or "")) if self.store else None
        if (request is None or request.role != "research_operator" or analysis is None
                or analysis.session_id != request.user_session_id or analysis.status != "active"):
            return CopilotToolExecution(output={"error": "Active temporary analysis unavailable in this Operator session."},
                trace=CopilotToolTrace(tool_name="read_working_analysis", arguments=arguments, source_ids=[], summary="Retained evidence access stopped."))
        if request.selected_scope_domains or request.synthesis is not None:
            scopes = set(self._selected_scope_domains(request, request.domain))
            if analysis.domain not in scopes:
                return CopilotToolExecution(output={"error": "The analysis domain is outside the selected scopes."},
                    trace=CopilotToolTrace(tool_name="read_working_analysis", arguments=arguments, source_ids=[], summary="Retained evidence scope access stopped."))
        retained = self._compact_prediction_comparison_observation(
            CopilotToolExecution(output=deepcopy(analysis.outputs), trace=CopilotToolTrace(tool_name=analysis.tool_id, summary="Retained result")),
            analysis.tool_id,
        ).output
        source = CopilotSourceRef(source_id=f"working_analysis.{analysis.analysis_id}", label=analysis.title,
            kind="analytics", provider=analysis.source_provider, origin=analysis.origin,
            retrieved_at=analysis.created_at, description="Retained snapshot; original source dates remain in the outputs. No refresh was performed.")
        # Namespace retained citations so a fresh fetch of the same provider id
        # cannot overwrite the old observation's date or provenance in synthesis.
        sources = [source]
        for payload in analysis.outputs.get("sources", []):
            if isinstance(payload, dict) and payload.get("source_id"):
                original = CopilotStore._source_from_json(payload)
                sources.append(replace(original,
                    source_id=f"{source.source_id}.{original.source_id}",
                    navigation_supported=False,
                    navigation_reason="Source belongs to a retained snapshot; open the working analysis to inspect it.",
                ))
        output = {"analysis_id": analysis.analysis_id, "state_scope": analysis.state_scope,
            "entity": deepcopy(analysis.entity), "inputs": deepcopy(analysis.inputs),
            "outputs": retained, "warnings": list(analysis.warnings),
            "original_source_ids": list(analysis.source_ids), "source_ids": [item.source_id for item in sources],
            "created_at": analysis.created_at.isoformat(),
            "expires_at": analysis.expires_at.isoformat() if analysis.expires_at else None,
            "transformation_note": analysis.transformation_note}
        return CopilotToolExecution(output=output, sources=sources, trace=CopilotToolTrace(
            tool_name="read_working_analysis", arguments=arguments, source_ids=[item.source_id for item in sources],
            summary=f"Read exact retained evidence {analysis.analysis_id}; no provider refresh or durable promotion."))

    def _tool_run_macro_series_analysis(self, arguments: dict[str, Any], context: CopilotContextBundle) -> CopilotToolExecution:
        inputs = self.action_registry.validate_arguments("run_macro_series_analysis", arguments)
        history = self.macro_service.get_series_history(inputs["series_id"], region=inputs["region"],
            timeframe=inputs["timeframe"], force_refresh=False)
        if history is None or history.series_id != inputs["series_id"] or (inputs["region"] != "Global" and history.region != inputs["region"]):
            raise ValueError("The exact requested macro series and region are unavailable; no substitute was used.")
        # The provider can return a warm-cache window wider than requested.
        # Summaries and retained points must refer to the same requested window.
        from src.application.macro_service import TIMEFRAME_DAYS
        cutoff = now_utc() - timedelta(days=TIMEFRAME_DAYS[inputs["timeframe"]])
        points = [point for point in history.points if point.timestamp.replace(tzinfo=None) >= cutoff.replace(tzinfo=None)]
        history = replace(history, points=points)
        output = self._macro_series_summary(history)
        output.update({"status": "ready" if points else "unavailable", "requested_timeframe": inputs["timeframe"],
            "requested_region": inputs["region"],
            "unit": history.unit, "frequency": history.frequency,
            "warnings": list(history.warnings) if hasattr(history, "warnings") else []})
        if not points:
            output["warnings"].append("No provider observations in the requested window.")
        if history.region != inputs["region"]:
            output["warnings"].append(f"The {inputs['region']} lens uses this series' reported {history.region} data; it is not a global aggregate.")
            if points:
                output["status"] = "degraded"
        output["transformation_note"] = "Window statistics use all available observations inside the requested calendar lookback; the retained table shows the last 12 observations."
        source = CopilotSourceRef(source_id=f"macro.series.{history.series_id}:{history.region}:{inputs['timeframe']}",
            label=history.title, kind="timeseries", provider=history.source_provider, origin=history.origin,
            retrieved_at=history.retrieved_at, description=output["transformation_note"])
        return CopilotToolExecution(output=output, sources=[source], trace=CopilotToolTrace(
            tool_name="run_macro_series_analysis", arguments=inputs, source_ids=[source.source_id], summary=f"Analyzed {history.title} over {inputs['timeframe']}."))

    def _tool_run_crypto_token_analysis(self, arguments: dict[str, Any], context: CopilotContextBundle) -> CopilotToolExecution:
        inputs = self.action_registry.validate_arguments("run_crypto_token_analysis", arguments)
        token_id = inputs["token_id"]
        detail = self.crypto_service.get_token_detail(token_id)
        if detail is None or detail.token_id != token_id:
            raise ValueError("The exact requested crypto token is unavailable; no substitute was used.")
        token_context = CopilotContextBundle(domain="crypto", current_tab="crypto", summary_data={"token_id": token_id})
        output: dict[str, Any] = {"status": "ready", "token_id": token_id, "symbol": detail.symbol,
            "name": detail.name, "days": inputs["days"], "warnings": []}
        sources = [CopilotSourceRef(source_id=f"crypto.token.{token_id}", label=detail.name, kind="asset",
            provider=detail.source_provider, origin=detail.origin, retrieved_at=detail.retrieved_at)]
        try:
            history = self.crypto_service.get_price_history(token_id, days=inputs["days"])
            cutoff = now_utc().replace(tzinfo=None) - timedelta(days=inputs["days"])
            history = sorted((point for point in history if point.timestamp.replace(tzinfo=None) >= cutoff), key=lambda point: point.timestamp)
            output["history"] = self._crypto_price_history_summary(history)
            if not history:
                output["warnings"].append("Price history is unavailable for the requested lookback.")
            else:
                sources.append(CopilotSourceRef(source_id=f"crypto.history.{token_id}:{inputs['days']}",
                    label=f"{detail.name} price history", kind="timeseries", provider=history[-1].source_provider,
                    origin=history[-1].origin, retrieved_at=history[-1].retrieved_at))
        except Exception:
            output["history"] = None
            output["warnings"].append("Price-history provider failed; no replacement history was used.")
        for section, handler in (("liquidity", self._tool_get_crypto_liquidity_context), ("comparison", self._tool_get_crypto_comparison_context)):
            try:
                execution = handler({}, token_context)
                output[section] = execution.output
                output["warnings"].extend(execution.output.get("warnings", []))
                sources.extend(execution.sources)
            except Exception:
                output[section] = None
                output["warnings"].append(f"{section.title()} provider evidence is unavailable; other sections are retained.")
        if output["warnings"]:
            output["status"] = "degraded"
        if not output.get("history", {}) or not (output.get("history") or {}).get("observations"):
            if output.get("liquidity") is None and output.get("comparison") is None:
                output["status"] = "unavailable"
        sources = [replace(source, source_id=f"{source.source_id}:{token_id}") for source in sources]
        return CopilotToolExecution(output=output, sources=sources, trace=CopilotToolTrace(
            tool_name="run_crypto_token_analysis", arguments=inputs, source_ids=[source.source_id for source in sources],
            summary=f"Analyzed exact crypto token {token_id} over {inputs['days']} days; status={output['status']}."))

    def _tool_get_macro_workspace_drilldown(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        macro_context = self._macro_context_from_bundle(context)
        snapshot_request = MacroSnapshotRequest(
            region=macro_context.region,
            timeframe=macro_context.timeframe,
            theme=macro_context.theme,
            comparison_region=macro_context.comparison_region,
            force_refresh=False,
        )
        snapshot = self.macro_service.get_snapshot(snapshot_request)
        divergences = self.macro_service.get_divergences(snapshot_request)
        events = self.macro_service.get_events(region=macro_context.region, force_refresh=False)
        source = CopilotSourceRef(
            source_id="macro.workspace.drilldown",
            label="Macro workspace drilldown",
            kind="workspace",
            provider=snapshot.source_provider,
            origin=snapshot.origin,
            description="Expanded macro workspace sections for the current context.",
            retrieved_at=snapshot.retrieved_at,
        )
        output = {
            "snapshot_cards": [self._macro_card_summary(card) for card in snapshot.snapshot_cards],
            "cross_asset": [
                {
                    "theme": row.theme,
                    "headline": row.headline,
                    "summary": row.summary,
                    "agreement_label": row.agreement_label,
                    "research_focus": row.research_focus,
                }
                for row in snapshot.cross_asset
            ],
            "divergences": [
                {
                    "divergence_id": row.divergence_id,
                    "headline": row.headline,
                    "summary": row.summary,
                    "label": row.label,
                    "research_focus": row.research_focus,
                }
                for row in divergences
            ],
            "events": [
                {
                    "event_id": row.event_id,
                    "title": row.title,
                    "category": row.category,
                    "scheduled_at": row.scheduled_at.isoformat(),
                    "importance": row.importance,
                }
                for row in events
            ],
            "warnings": snapshot.warnings,
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_macro_workspace_drilldown",
                summary="Expanded the current macro workspace into snapshot, divergence, and catalyst sections.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_macro_series_history_summary(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        series_id = str(arguments.get("series_id") or "").strip()
        if not series_id:
            raise ValueError("series_id is required.")
        macro_context = self._macro_context_from_bundle(context)
        region = str(arguments.get("region") or "").strip() or macro_context.region
        history = self.macro_service.get_series_history(
            series_id,
            region=region,
            timeframe=macro_context.timeframe,
            force_refresh=False,
        )
        if history is None:
            raise ValueError(f"Macro series not found: {series_id}")
        source_id = f"macro.series.{history.series_id}:{history.region}:{macro_context.timeframe}"
        source = CopilotSourceRef(
            source_id=source_id,
            label=f"{history.title} history",
            kind="timeseries",
            provider=history.source_provider,
            origin=history.origin,
            description="Compact time-series summary for a requested macro series.",
            retrieved_at=history.retrieved_at,
        )
        return CopilotToolExecution(
            output=self._macro_series_summary(history),
            trace=CopilotToolTrace(
                tool_name="get_macro_series_history_summary",
                summary=f"Loaded {history.title} history for {history.region} over {macro_context.timeframe}.",
                arguments={"series_id": series_id, "region": region, "timeframe": macro_context.timeframe},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_commodities_workspace_summary(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        workspace = self._commodities_workspace_from_bundle(context)
        coverage = workspace.get("coverage") if isinstance(workspace.get("coverage"), dict) else {}
        source = CopilotSourceRef(
            source_id="commodities.workspace.drilldown",
            label="Commodities workspace drilldown",
            kind="workspace",
            provider=str(workspace.get("source_provider") or coverage.get("source_provider") or "gamma"),
            origin=str(workspace.get("origin") or "gamma.commodities.workspace"),
            description="Expanded read-only Commodities workspace context for the active research view.",
            retrieved_at=workspace.get("retrieved_at") or coverage.get("retrieved_at"),
        )
        return CopilotToolExecution(
            output=summarize_commodities_workspace(
                workspace,
                summary_limit=12,
                spread_limit=12,
                inventory_limit=12,
            )
            or {},
            trace=CopilotToolTrace(
                tool_name="get_commodities_workspace_summary",
                summary="Expanded the loaded Commodities workspace into market, curve, spread, inventory, event, and provenance context.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_inspect_commodity_curve_fundamentals(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        workspace = self._commodities_workspace_from_bundle(context)
        instrument_id = str(
            arguments.get("instrument_id")
            or workspace.get("selected_instrument_id")
            or "wti"
        ).strip().lower()
        max_curve_nodes = max(
            1,
            min(12, int(self._optional_float(arguments.get("max_curve_nodes")) or 8)),
        )
        max_inventory_points = max(
            1,
            min(12, int(self._optional_float(arguments.get("max_inventory_points")) or 6)),
        )
        coverage = workspace.get("coverage") if isinstance(workspace.get("coverage"), dict) else {}
        curves = [
            row
            for row in workspace.get("curves", [])
            if isinstance(row, dict) and str(row.get("instrument_id") or "") == instrument_id
        ]
        inventories = [
            row
            for row in workspace.get("inventories", [])
            if isinstance(row, dict)
            and str(
                (
                    row.get("metadata")
                    if isinstance(row.get("metadata"), dict)
                    else {}
                ).get("instrument_id")
                or ""
            )
            in {instrument_id, ""}
        ]
        events = [
            row
            for row in workspace.get("events", [])
            if isinstance(row, dict)
            and (
                instrument_id in list(row.get("linked_instrument_ids") or [])
                or not row.get("linked_instrument_ids")
            )
        ]
        reconciliations = [
            row
            for row in workspace.get("price_reconciliations", [])
            if isinstance(row, dict) and str(row.get("instrument_id") or "") == instrument_id
        ]
        curve = curves[0] if curves else None
        curve, depth_note = self._deepen_commodity_curve(curve, instrument_id, workspace, max_curve_nodes)
        curve_output = None
        if curve is not None:
            curve_output = {
                "instrument_id": instrument_id,
                "as_of": curve.get("as_of"),
                "shape_label": curve.get("shape_label"),
                "front_spread": curve.get("front_spread"),
                "front_spread_pct": curve.get("front_spread_pct"),
                "m1_m6_spread": curve.get("m1_m6_spread"),
                "curve_slope": curve.get("curve_slope"),
                "roll_yield_proxy_pct": curve.get("roll_yield_proxy_pct"),
                "summary": curve.get("summary"),
                "nodes": [
                    {
                        "contract_id": (node.get("contract") or {}).get("contract_id"),
                        "contract_symbol": (node.get("contract") or {}).get("symbol"),
                        "contract_month": (node.get("contract") or {}).get("contract_month"),
                        "expiry_date": (node.get("contract") or {}).get("expiry_date"),
                        "is_front_month": (node.get("contract") or {}).get("is_front_month"),
                        "price": node.get("price"),
                        "previous_price": node.get("previous_price"),
                        "change": node.get("change"),
                        "days_to_expiry": node.get("days_to_expiry"),
                        "source_provider": node.get("source_provider"),
                        "retrieved_at": node.get("retrieved_at"),
                        "origin": node.get("origin"),
                        "transformation_note": node.get("transformation_note"),
                    }
                    for node in list(curve.get("nodes") or [])[:max_curve_nodes]
                    if isinstance(node, dict) and isinstance(node.get("contract"), dict)
                ],
                "source_provider": curve.get("source_provider"),
                "retrieved_at": curve.get("retrieved_at"),
                "origin": curve.get("origin"),
                "transformation_note": curve.get("transformation_note"),
                "warnings": [*list(curve.get("warnings") or []), *([depth_note] if depth_note else [])],
            }
        inventory_output = []
        for row in inventories[:6]:
            metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
            points = [point for point in row.get("points", []) if isinstance(point, dict)]
            inventory_output.append(
                {
                    "series_id": metadata.get("series_id"),
                    "provider_series_id": metadata.get("provider_series_id"),
                    "instrument_id": metadata.get("instrument_id"),
                    "label": metadata.get("label"),
                    "unit": metadata.get("unit"),
                    "frequency": metadata.get("frequency"),
                    "latest_value": row.get("latest_value"),
                    "latest_change": row.get("latest_change"),
                    "seasonal_percentile": row.get("seasonal_percentile"),
                    "points": points[-max_inventory_points:],
                    "source_provider": row.get("source_provider") or metadata.get("source_provider"),
                    "retrieved_at": row.get("retrieved_at") or metadata.get("retrieved_at"),
                    "origin": row.get("origin") or metadata.get("origin"),
                    "transformation_note": row.get("transformation_note") or metadata.get("transformation_note"),
                    "warnings": list(row.get("warnings") or []),
                }
            )
        event_output = [
            {
                key: row.get(key)
                for key in (
                    "event_id",
                    "title",
                    "category",
                    "scheduled_at",
                    "importance",
                    "linked_instrument_ids",
                    "summary",
                    "source_provider",
                    "retrieved_at",
                    "origin",
                    "transformation_note",
                )
                if key in row
            }
            for row in events[:8]
        ]
        warnings = dedupe_warnings(
            workspace.get("warnings", []),
            coverage.get("caveats", []),
            curve.get("warnings", []) if isinstance(curve, dict) else [],
            *(row.get("warnings", []) for row in inventories),
        )
        if curve is None:
            warnings.append(f"Curve coverage is unavailable for `{instrument_id}`.")
        if not inventories:
            warnings.append(f"Inventory/fundamentals coverage is unavailable for `{instrument_id}`.")
        if not events:
            warnings.append(f"Commodity event coverage is unavailable for `{instrument_id}`.")
        status = "ready"
        if str(coverage.get("coverage_status") or "") == "unavailable":
            status = "unavailable"
        elif curve is None or not inventories or warnings:
            status = "degraded"

        sources = [
            CopilotSourceRef(
                source_id=f"commodities.instrument.{self._safe_source_id(instrument_id)}",
                label=f"{instrument_id.upper()} commodity context",
                kind="commodity_instrument",
                provider=str(workspace.get("source_provider") or coverage.get("source_provider") or "gamma"),
                origin=str(workspace.get("origin") or "gamma.commodities.workspace"),
                description="Bounded normalized commodity curve, inventory, event, and price-basis context.",
                retrieved_at=workspace.get("retrieved_at") or coverage.get("retrieved_at"),
                provider_native_id=instrument_id,
                navigation_supported=True,
                navigation_tab="commodities",
                navigation_mode="curves_spreads",
                navigation_context={"instrument_id": instrument_id},
            )
        ]
        if curve is not None:
            sources.append(
                CopilotSourceRef(
                    source_id=f"commodities.curve.{self._safe_source_id(instrument_id)}",
                    label=f"{instrument_id.upper()} futures curve",
                    kind="commodity_curve",
                    provider=str(curve.get("source_provider") or sources[0].provider),
                    origin=str(curve.get("origin") or "gamma.commodities.curve_analytics"),
                    description="Normalized futures curve with provider contract identifiers and transparent roll-yield heuristic.",
                    retrieved_at=curve.get("retrieved_at") or curve.get("as_of"),
                    provider_native_id=instrument_id,
                    navigation_supported=True,
                    navigation_tab="commodities",
                    navigation_mode="curves_spreads",
                    navigation_context={"instrument_id": instrument_id},
                )
            )
        for row in inventory_output:
            series_id = str(row.get("series_id") or "").strip()
            if not series_id:
                continue
            sources.append(
                CopilotSourceRef(
                    source_id=f"commodities.inventory.{self._safe_source_id(series_id)}",
                    label=str(row.get("label") or series_id),
                    kind="commodity_inventory",
                    provider=str(row.get("source_provider") or sources[0].provider),
                    origin=str(row.get("origin") or "gamma.commodities.inventory"),
                    description="Normalized commodity inventory/fundamentals series.",
                    retrieved_at=row.get("retrieved_at"),
                    provider_native_id=str(row.get("provider_series_id") or series_id),
                    navigation_supported=True,
                    navigation_tab="commodities",
                    navigation_mode="inventories_fundamentals",
                    navigation_context={
                        "instrument_id": instrument_id,
                        "series_id": series_id,
                    },
                )
            )
        output = {
            "status": status,
            "instrument_id": instrument_id,
            "coverage": coverage,
            "price_reconciliation": reconciliations[0] if reconciliations else None,
            "curve": curve_output,
            "inventories": inventory_output,
            "events": event_output,
            "assumptions": [
                "Curve shape and roll-yield fields are Gamma's existing transparent first-pass heuristics.",
                "Absent curve, inventory, or event records remain unavailable and are not imputed.",
            ],
            "source_ids": [source.source_id for source in sources],
            "warnings": warnings,
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="inspect_commodity_curve_fundamentals",
                summary=f"Inspected bounded commodity curve/fundamentals context for {instrument_id}; status={status}.",
                arguments={
                    "instrument_id": instrument_id,
                    "max_curve_nodes": max_curve_nodes,
                    "max_inventory_points": max_inventory_points,
                },
                source_ids=output["source_ids"],
            ),
            sources=sources,
        )

    def _tool_get_maritime_chokepoint_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        return self._maritime_context_execution(
            arguments,
            context,
            row_key="chokepoint_summaries",
            requested_key="chokepoint_id",
            tool_name="get_maritime_chokepoint_context",
        )

    def _tool_get_maritime_route_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        return self._maritime_context_execution(
            arguments,
            context,
            row_key="flow_summaries",
            requested_key="route_id",
            tool_name="get_maritime_route_context",
        )

    def _maritime_context_execution(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
        *,
        row_key: str,
        requested_key: str,
        tool_name: str,
    ) -> CopilotToolExecution:
        workspace = context.tool_state.get("workspace")
        if not isinstance(workspace, dict):
            warning = "Normalized Sealanes workspace is unavailable."
            return CopilotToolExecution(
                output={
                    "status": "unavailable",
                    "coverage": {
                        "coverage_status": "unavailable",
                        "freshness_label": "unavailable",
                    },
                    "chokepoints" if row_key == "chokepoint_summaries" else "routes": [],
                    "source_ids": [source.source_id for source in context.sources],
                    "warnings": dedupe_warnings(context.warnings, [warning]),
                },
                trace=CopilotToolTrace(
                    tool_name=tool_name,
                    summary=warning,
                    arguments=dict(arguments),
                    source_ids=[source.source_id for source in context.sources],
                ),
                sources=list(context.sources),
            )
        max_rows = max(1, min(12, int(self._optional_float(arguments.get("max_rows")) or 8)))
        requested_id = str(arguments.get(requested_key) or "").strip()
        id_field = "chokepoint_id" if row_key == "chokepoint_summaries" else "flow_id"
        rows = [row for row in workspace.get(row_key, []) if isinstance(row, dict)]
        if requested_id:
            rows = [row for row in rows if str(row.get(id_field) or "") == requested_id]
        rows = rows[:max_rows]
        coverage = workspace.get("coverage") if isinstance(workspace.get("coverage"), dict) else {}
        warnings = dedupe_warnings(
            context.warnings,
            workspace.get("warnings", []),
            coverage.get("caveats", []),
        )
        if requested_id and not rows:
            warnings.append(
                f"Requested Sealanes {requested_key.replace('_', ' ')} `{requested_id}` is unavailable in active provider coverage."
            )
        if not rows:
            warnings.append(
                "No normalized Sealanes chokepoint observations are available."
                if row_key == "chokepoint_summaries"
                else "No normalized Sealanes route/flow observations are available; historical routes were not inferred."
            )
        supports_historical = bool(coverage.get("supports_historical"))
        if row_key == "flow_summaries" and not supports_historical:
            warnings.append(
                "Historical AIS/route coverage is unavailable; returned flow rows are bounded current/sample groupings only."
            )
        output_rows: list[dict[str, Any]] = []
        for row in rows:
            if row_key == "chokepoint_summaries":
                output_rows.append(
                    {
                        "chokepoint_id": row.get("chokepoint_id"),
                        "name": row.get("name"),
                        "region": row.get("region"),
                        "coverage_status": row.get("coverage_status"),
                        "total_vessel_count": row.get("total_vessel_count"),
                        "vessel_count_by_type": row.get("vessel_count_by_type"),
                        "baseline_vessel_count": None,
                        "congestion_score": None,
                        "congestion_label": "unavailable",
                        "operational_risk": "unsupported",
                        "sanctions_status": "unsupported",
                        "ownership_risk": "unsupported",
                        "commodity_links": list(row.get("commodity_links") or []),
                        "methodology": row.get("methodology"),
                        "caveats": list(row.get("caveats") or []),
                        "source_provider": row.get("source_provider"),
                        "retrieved_at": row.get("retrieved_at"),
                        "origin": row.get("origin"),
                        "transformation_note": row.get("transformation_note"),
                    }
                )
            else:
                output_rows.append(
                    {
                        "route_id": row.get("flow_id"),
                        "label": row.get("label"),
                        "vessel_type": row.get("vessel_type"),
                        "route_label": row.get("route_label"),
                        "coverage_status": row.get("coverage_status"),
                        "vessel_count": row.get("vessel_count"),
                        "affected_chokepoint_ids": list(row.get("affected_chokepoint_ids") or []),
                        "inferred_commodity": row.get("inferred_commodity"),
                        "inference_confidence": row.get("inference_confidence"),
                        "inference_caveat": row.get("inference_caveat"),
                        "cargo_fact": "unsupported",
                        "vessel_risk": "unsupported",
                        "source_provider": row.get("source_provider"),
                        "retrieved_at": row.get("retrieved_at"),
                        "origin": row.get("origin"),
                        "transformation_note": row.get("transformation_note"),
                    }
                )
        coverage_status = str(coverage.get("coverage_status") or "unavailable")
        status = "unavailable" if not rows or coverage_status == "unavailable" else (
            "ready" if coverage_status == "live" else "degraded"
        )
        source_prefix = "maritime.chokepoint." if row_key == "chokepoint_summaries" else "maritime.route."
        row_ids = {
            str(row.get(id_field) or "")
            for row in rows
        }
        sources = [
            source
            for source in context.sources
            if source.source_id in {"maritime.workspace", "maritime.coverage"}
            or (
                source.source_id.startswith(source_prefix)
                and str(source.provider_native_id or "") in row_ids
            )
        ]
        output_key = "chokepoints" if row_key == "chokepoint_summaries" else "routes"
        output = {
            "status": status,
            "coverage": {
                "coverage_status": coverage_status,
                "freshness_label": coverage.get("freshness_label"),
                "provider_id": coverage.get("provider_id"),
                "source_timestamp": coverage.get("source_timestamp"),
                "retrieved_at": coverage.get("retrieved_at"),
                "supports_live": bool(coverage.get("supports_live")),
                "supports_historical": supports_historical,
                "caveats": list(coverage.get("caveats") or []),
            },
            output_key: output_rows,
            "source_ids": [source.source_id for source in sources],
            "warnings": warnings,
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name=tool_name,
                summary=f"Inspected {len(rows)} bounded Sealanes {output_key}; status={status}.",
                arguments={requested_key: requested_id or None, "max_rows": max_rows},
                source_ids=output["source_ids"],
            ),
            sources=sources,
        )

    def _tool_get_prediction_market_history_summary(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        market_id = self._prediction_market_id_from_bundle(context)
        range_key = _bounded_history_range(arguments.get("range"))
        resolution = _bounded_history_resolution(arguments.get("resolution_minutes"))
        outcome_id = str(arguments.get("outcome_id") or "").strip() or None

        history = self.prediction_market_service.get_history_series(
            market_id,
            range_key=range_key,
            resolution_minutes=resolution,
            outcome_id=outcome_id,
        )
        if history is None:
            raise ValueError(f"Prediction market history is unavailable for: {market_id}")

        source = CopilotSourceRef(
            source_id="prediction.history.drilldown",
            label="Prediction history drilldown",
            kind="timeseries",
            provider=history.source_provider or history.venue,
            origin=history.origin or "gamma.prediction.history",
            description=(
                f"Windowed probability history for {market_id} over the {history.requested_range} window."
            ),
            retrieved_at=history.retrieved_at,
        )
        return CopilotToolExecution(
            output=self._prediction_windowed_history_summary(history),
            trace=CopilotToolTrace(
                tool_name="get_prediction_market_history_summary",
                summary=(
                    f"Read {len(history.points)} probability observations for {market_id} over the "
                    f"{history.requested_range} window at {history.effective_resolution_minutes or 'auto'}-minute bars."
                ),
                arguments={"range": range_key, "resolution_minutes": resolution, "outcome_id": outcome_id},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_prediction_market_outcome_series(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        market_id = self._prediction_market_id_from_bundle(context)
        range_key = _bounded_history_range(arguments.get("range"))
        resolution = _bounded_history_resolution(arguments.get("resolution_minutes"))

        series = self.prediction_market_service.get_outcome_series(
            market_id,
            range_key=range_key,
            resolution_minutes=resolution,
        )
        warnings: list[str] = []
        for item in series:
            warnings.extend(item.warnings)
        source = CopilotSourceRef(
            source_id="prediction.outcome_series.drilldown",
            label="Prediction outcome ladder",
            kind="timeseries",
            provider=str(market_id.split(":", 1)[0]),
            origin="gamma.prediction.outcome_history",
            description=f"Per-outcome probability history for {market_id}.",
            retrieved_at=next(
                (point.retrieved_at for item in series for point in item.points if point.retrieved_at), None
            ),
        )
        output = {
            "market_id": market_id,
            "requested_range": range_key,
            "requested_resolution_minutes": resolution,
            "series": [
                {
                    "outcome_id": item.outcome_id,
                    "label": item.label,
                    "current_probability": item.probability,
                    "has_provider_token": item.token_id is not None,
                    "observations": len(item.points),
                    "first_probability": item.points[0].probability if item.points else None,
                    "last_probability": item.points[-1].probability if item.points else None,
                    "change": (
                        item.points[-1].probability - item.points[0].probability if len(item.points) > 1 else None
                    ),
                    "warnings": list(item.warnings),
                }
                for item in series
            ],
            "warnings": warnings,
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_prediction_market_outcome_series",
                summary=f"Read {len(series)} outcome series for {market_id} over the {range_key} window.",
                arguments={"range": range_key, "resolution_minutes": resolution},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    @staticmethod
    def _prompt_requests_prediction_comparison(prompt: str) -> bool:
        return bool(
            re.search(r"\bcompar(?:e|ison)\b", prompt, re.IGNORECASE)
            and re.search(r"\b(?:prediction|polymarket|kalshi)\b", prompt, re.IGNORECASE)
        )

    @staticmethod
    def _normalize_prediction_comparison_arguments(arguments: dict[str, Any]) -> dict[str, Any]:
        if set(arguments) != {"market_ids", "range", "resolution_minutes"}:
            raise ValueError("Comparison requires exact market_ids, range and resolution_minutes.")
        ids = arguments["market_ids"]
        if not isinstance(ids, list) or not 2 <= len(ids) <= MAX_COMPARISON_LEGS:
            raise ValueError(f"Specify 2-{MAX_COMPARISON_LEGS} exact prediction market IDs.")
        if any(
            not isinstance(item, str)
            or len(item) > 200
            or not re.fullmatch(r"(?:polymarket|kalshi):[A-Za-z0-9][A-Za-z0-9_.-]*", item)
            for item in ids
        ):
            raise ValueError("Use exact venue-prefixed prediction market IDs; names and URLs are not IDs.")
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate comparison IDs are not allowed.")
        if arguments["range"] not in HISTORY_RANGE_KEYS:
            raise ValueError("Unsupported prediction comparison range.")
        resolution = arguments["resolution_minutes"]
        if resolution is not None and (type(resolution) is not int or not 1 <= resolution <= 1440):
            raise ValueError("Comparison resolution must be null or an integer from 1 to 1440 minutes.")
        return {"market_ids": list(ids), "range": arguments["range"], "resolution_minutes": resolution}

    @classmethod
    def _explicit_prediction_comparison_arguments(cls, prompt: str) -> dict[str, Any] | None:
        # The deterministic fallback accepts explicit IDs and a range only.
        # General language translation belongs to the model, never hidden defaults.
        ids = re.findall(r"\b(?:polymarket|kalshi):[A-Za-z0-9][A-Za-z0-9_.-]*", prompt)
        window = re.search(r"\b(?:range|over)\s+(1d|1w|1m|3m|6m|1y|max)\b", prompt, re.IGNORECASE)
        resolution = re.search(r"\b(\d+)\s*(minutes?|mins?|hours?|hrs?)\b", prompt, re.IGNORECASE)
        if not window:
            return None
        if resolution:
            resolution_minutes = int(resolution.group(1)) * (60 if resolution.group(2).lower().startswith("h") else 1)
        elif re.search(r"\bhourly\b", prompt, re.IGNORECASE):
            resolution_minutes = 60
        elif re.search(r"\bdaily\b", prompt, re.IGNORECASE):
            resolution_minutes = 1440
        elif re.search(r"\b(?:bars?|resolution|seconds?)\b", prompt, re.IGNORECASE):
            # An explicit but unsupported cadence needs model translation or clarification.
            return None
        else:
            resolution_minutes = None
        try:
            return cls._normalize_prediction_comparison_arguments({
                "market_ids": ids, "range": window.group(1).lower(),
                "resolution_minutes": resolution_minutes,
            })
        except ValueError:
            return None

    def _tool_run_prediction_market_comparison(
        self, arguments: dict[str, Any], context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        inputs = self._normalize_prediction_comparison_arguments(arguments)
        comparison = self.prediction_market_service.compare_markets(
            inputs["market_ids"], range_key=inputs["range"],
            resolution_minutes=inputs["resolution_minutes"],
        )
        returned_ids = [leg.market_id for leg in comparison.legs]
        if len(set(returned_ids)) != len(returned_ids) or any(item not in inputs["market_ids"] for item in returned_ids):
            raise ValueError("Provider comparison returned unexpected contract identities.")
        missing_ids = [item for item in inputs["market_ids"] if item not in returned_ids]
        warnings = dedupe_warnings(
            comparison.warnings,
            *[leg.warnings for leg in comparison.legs],
            *[pair.warnings for pair in comparison.pairs],
            [f"Requested contract unavailable: {item}." for item in missing_ids],
        )
        retained = asdict(comparison)
        # Keep statistics from all observations; bound only retained chart geometry.
        sampled = False
        for rows, key, limit in ((retained["legs"], "points", 400), (retained["pairs"], "spread_series", 200)):
            for row in rows:
                points = row[key]
                if len(points) > limit:
                    row[key] = [points[round(index * (len(points) - 1) / (limit - 1))] for index in range(limit)]
                    sampled = True
        if sampled:
            warnings.append("Retained charts are sampled to 400 points per contract and 200 per spread; statistics use the full provider observations.")
        retained["warnings"] = warnings
        retained = json.loads(json.dumps(retained, default=lambda value: value.isoformat()))
        provider = ", ".join(sorted({leg.source_provider or leg.venue for leg in comparison.legs})) or "prediction_markets"
        source_id = f"prediction.comparison.{self._stable_working_identity(inputs)}"
        source = CopilotSourceRef(
            source_id=source_id, label="Exact prediction-market comparison", kind="analytics",
            provider=provider, origin="gamma.prediction.comparison",
            description=comparison.transformation_note, retrieved_at=comparison.retrieved_at,
        )
        usable = len(comparison.legs) >= 2
        output = {
            "status": "unavailable" if not usable else "degraded" if missing_ids or warnings else "ready",
            "inputs": inputs, "missing_market_ids": missing_ids, "comparison": retained,
            "warnings": warnings, "source_provider": provider,
            "retrieved_at": comparison.retrieved_at.isoformat() if comparison.retrieved_at else None,
            "origin": "gamma.prediction.comparison", "transformation_note": comparison.transformation_note,
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="run_prediction_market_comparison", arguments=inputs,
                summary=f"Compared {len(comparison.legs)} of {len(inputs['market_ids'])} exact contracts over {inputs['range']}; {len(missing_ids)} unavailable.",
                source_ids=[source_id],
            ),
            sources=[source],
        )

    def _tool_compare_prediction_markets(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        market_id = self._prediction_market_id_from_bundle(context)
        range_key = _bounded_history_range(arguments.get("range"))
        resolution = _bounded_history_resolution(arguments.get("resolution_minutes"))

        requested = [str(value).strip() for value in (arguments.get("market_ids") or []) if str(value or "").strip()]
        if not requested:
            # With no explicit basket, comparing the selected contract against
            # its resolved analogs is the question the tab exists to answer.
            related = self.prediction_market_service.get_related_markets(market_id, limit=MAX_COMPARISON_LEGS - 1)
            requested = [market_id, *[row.market_id for row in related]]
        elif market_id not in requested:
            requested = [market_id, *requested]
        requested = requested[:MAX_COMPARISON_LEGS]

        comparison = self.prediction_market_service.compare_markets(
            requested,
            range_key=range_key,
            resolution_minutes=resolution,
        )
        source = CopilotSourceRef(
            source_id="prediction.comparison.drilldown",
            label="Prediction comparison drilldown",
            kind="analytics",
            provider=", ".join(sorted({leg.venue for leg in comparison.legs})) or "prediction_markets",
            origin="gamma.prediction.comparison",
            description=f"Aligned comparison of {len(comparison.legs)} contracts over the {range_key} window.",
            retrieved_at=comparison.retrieved_at,
        )
        output = {
            "requested_range": comparison.requested_range,
            "effective_resolution_minutes": comparison.effective_resolution_minutes,
            "window_start": comparison.window_start.isoformat() if comparison.window_start else None,
            "window_end": comparison.window_end.isoformat() if comparison.window_end else None,
            "legs": [
                {
                    "market_id": leg.market_id,
                    "venue": leg.venue,
                    "title": leg.title,
                    "outcome_label": leg.outcome_label,
                    "status": leg.status,
                    "current_probability": leg.current_probability,
                    "end_time": leg.end_time.isoformat() if leg.end_time else None,
                    "observations": leg.stats.point_count if leg.stats else 0,
                    "change": leg.stats.change if leg.stats else None,
                    "high": leg.stats.high if leg.stats else None,
                    "low": leg.stats.low if leg.stats else None,
                    "daily_volatility": leg.stats.daily_volatility if leg.stats else None,
                    "coverage_start": leg.coverage_start.isoformat() if leg.coverage_start else None,
                    "coverage_end": leg.coverage_end.isoformat() if leg.coverage_end else None,
                    "warnings": list(leg.warnings),
                }
                for leg in comparison.legs
            ],
            "pairs": [
                {
                    "left_market_id": pair.left_market_id,
                    "right_market_id": pair.right_market_id,
                    "overlap_points": pair.overlap_points,
                    "current_spread": pair.current_spread,
                    "mean_spread": pair.mean_spread,
                    "min_spread": pair.min_spread,
                    "max_spread": pair.max_spread,
                    "spread_volatility": pair.spread_volatility,
                    "current_spread_percentile": pair.current_spread_percentile,
                    "change_correlation": pair.correlation,
                    "warnings": list(pair.warnings),
                }
                for pair in comparison.pairs
            ],
            "basket": (
                {
                    "leg_count": comparison.basket.leg_count,
                    "probability_sum": comparison.basket.probability_sum,
                    "implied_overround": comparison.basket.implied_overround,
                    "same_event": comparison.basket.same_event,
                    "same_venue": comparison.basket.same_venue,
                    "venues": list(comparison.basket.venues),
                    "note": comparison.basket.note,
                }
                if comparison.basket is not None
                else {}
            ),
            "method_note": comparison.transformation_note,
            "warnings": list(comparison.warnings),
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="compare_prediction_markets",
                summary=(
                    f"Aligned {len(comparison.legs)} contracts over the {range_key} window and computed "
                    f"{len(comparison.pairs)} pairwise spread comparisons."
                ),
                arguments={"market_ids": requested, "range": range_key, "resolution_minutes": resolution},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_prediction_market_calibration(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        market_id = self._prediction_market_id_from_bundle(context)
        lead_times = [
            int(value)
            for value in (arguments.get("lead_times_hours") or [])
            if isinstance(value, (int, float)) and int(value) in CALIBRATION_SUPPORTED_LEAD_TIMES_HOURS
        ] or None
        raw_sample = arguments.get("sample_size")
        sample_size = (
            max(1, min(int(raw_sample), CALIBRATION_MAX_SAMPLE_MARKETS))
            if isinstance(raw_sample, (int, float))
            else PREDICTION_CONTEXT_CALIBRATION_SAMPLE
        )

        calibration = self.prediction_market_service.get_calibration_summary(
            market_id,
            sample_size=sample_size,
            lead_times_hours=lead_times,
        )
        if calibration is None:
            raise ValueError(f"Prediction market calibration is unavailable for: {market_id}")

        source = CopilotSourceRef(
            source_id="prediction.calibration.drilldown",
            label="Prediction calibration drilldown",
            kind="analytics",
            provider=calibration.source_provider or calibration.venue,
            origin=calibration.origin,
            description=f"Lead-time calibration for {calibration.venue} over {calibration.markets_sampled} contracts.",
            retrieved_at=calibration.retrieved_at,
        )
        return CopilotToolExecution(
            output=self._prediction_calibration_summary(calibration),
            trace=CopilotToolTrace(
                tool_name="get_prediction_market_calibration",
                summary=(
                    f"Measured {calibration.venue} calibration with method {calibration.method} over "
                    f"{calibration.sample_size} lead-time observations."
                ),
                arguments={"lead_times_hours": lead_times, "sample_size": sample_size},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_prediction_market_flow_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        market_id = self._prediction_market_id_from_bundle(context)
        wallet = self.prediction_market_service.get_wallet_summary(market_id)
        related = self.prediction_market_service.get_related_markets(market_id)
        sources: list[CopilotSourceRef] = []
        source_ids: list[str] = []

        if wallet is not None:
            sources.append(
                CopilotSourceRef(
                    source_id="prediction.wallet.drilldown",
                    label="Prediction wallet drilldown",
                    kind="flow",
                    provider=wallet.source_provider,
                    origin=wallet.origin,
                    description="Expanded participant and flow context for the selected market.",
                    retrieved_at=wallet.retrieved_at,
                )
            )
            source_ids.append("prediction.wallet.drilldown")
        if related:
            sources.append(
                CopilotSourceRef(
                    source_id="prediction.related.drilldown",
                    label="Prediction related-market drilldown",
                    kind="consistency",
                    provider=related[0].source_provider,
                    origin=related[0].origin,
                    description="Expanded related-market comparisons for the selected market.",
                    retrieved_at=related[0].retrieved_at,
                )
            )
            source_ids.append("prediction.related.drilldown")

        output = {
            "wallet_summary": {
                "total_trades": wallet.total_trades if wallet else 0,
                "total_notional": wallet.total_notional if wallet else 0.0,
                "top_participant_share": wallet.top_participant_share if wallet else None,
                "concentration_hhi": wallet.concentration_hhi if wallet else None,
                "participants": [
                    {
                        "display_name": row.display_name,
                        "side": row.side,
                        "trade_count": row.trade_count,
                        "total_size": row.total_size,
                        "average_price": row.average_price,
                        "current_edge": row.current_edge,
                    }
                    for row in (wallet.participants if wallet else [])
                ],
                "warnings": list(wallet.warnings if wallet else []),
            },
            "related_markets": [
                {
                    "market_id": row.market_id,
                    "title": row.title,
                    "relationship": row.relationship,
                    "sibling_scope": getattr(row, "sibling_scope", None),
                    "probability": row.probability,
                    "price_gap": row.price_gap,
                    "note": row.note,
                }
                for row in _related_markets_for_model(related, analog_limit=8, sibling_limit=8)
            ],
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_prediction_market_flow_context",
                summary="Expanded flow and related-market context for the selected market.",
                arguments={},
                source_ids=source_ids,
            ),
            sources=sources,
        )

    def _tool_get_crypto_price_history_summary(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        token_id = self._crypto_token_id_from_bundle(context)
        history = self.crypto_service.get_price_history(token_id, days=30)
        source = CopilotSourceRef(
            source_id="crypto.history.drilldown",
            label="Crypto history drilldown",
            kind="timeseries",
            provider=history[-1].source_provider if history else "crypto",
            origin=history[-1].origin if history else "gamma.crypto.history",
            description="Expanded price, market-cap, and volume history for the selected crypto token.",
            retrieved_at=history[-1].retrieved_at if history else None,
        )
        return CopilotToolExecution(
            output=self._crypto_price_history_summary(history),
            trace=CopilotToolTrace(
                tool_name="get_crypto_price_history_summary",
                summary="Expanded the selected crypto token into a 30D price and liquidity history summary.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_crypto_liquidity_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        token_id = self._crypto_token_id_from_bundle(context)
        liquidity = self.crypto_service.get_dex_liquidity(token_id)
        if liquidity is None:
            raise ValueError(f"Crypto liquidity context is unavailable for: {token_id}")
        if liquidity.token_id != token_id:
            raise ValueError("Crypto liquidity provider returned a different token.")
        source = CopilotSourceRef(
            source_id="crypto.liquidity.drilldown",
            label="Crypto liquidity drilldown",
            kind="flow",
            provider=liquidity.source_provider,
            origin=liquidity.origin,
            description="Expanded DEX liquidity and pool-flow context for the selected crypto token.",
            retrieved_at=liquidity.retrieved_at,
        )
        output = {
            "lookup_strategy": liquidity.lookup_strategy,
            "matched_networks": list(liquidity.matched_networks),
            "total_reserve_usd": liquidity.total_reserve_usd,
            "total_volume_24h": liquidity.total_volume_24h,
            "total_buys_24h": liquidity.total_buys_24h,
            "total_sells_24h": liquidity.total_sells_24h,
            "total_buyers_24h": liquidity.total_buyers_24h,
            "total_sellers_24h": liquidity.total_sellers_24h,
            "dominant_dex": liquidity.dominant_dex,
            "warnings": list(liquidity.warnings),
            # Pools de la búsqueda que no son el token y no cuentan en los totales (GUA-20261203-1).
            "excluded_pool_count": liquidity.excluded_pool_count,
            "pools": [
                {
                    "network": row.network,
                    "dex": row.dex,
                    "pair_name": row.pair_name,
                    "quote_token_symbol": row.quote_token_symbol,
                    "reserve_usd": row.reserve_usd,
                    "volume_24h": row.volume_24h,
                    "price_change_pct_24h": row.price_change_pct_24h,
                    "buys_24h": row.buys_24h,
                    "sells_24h": row.sells_24h,
                }
                for row in liquidity.pools
            ],
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_crypto_liquidity_context",
                summary="Expanded the selected crypto token into DEX liquidity and pool-flow context.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_crypto_comparison_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        token_id = self._crypto_token_id_from_bundle(context)
        comparison = self.crypto_service.get_comparison(token_id)
        if comparison is None:
            raise ValueError(f"Crypto comparison is unavailable for: {token_id}")
        if comparison.subject_token_id != token_id:
            raise ValueError("Crypto comparison provider returned a different subject token.")
        source = CopilotSourceRef(
            source_id="crypto.comparison.drilldown",
            label="Crypto comparison drilldown",
            kind="analytics",
            provider=comparison.source_provider,
            origin=comparison.origin,
            description="Expanded comparison context for the selected crypto token.",
            retrieved_at=comparison.retrieved_at,
        )
        output = {
            "target_kind": comparison.target_kind,
            "target_id": comparison.target_id,
            "target_label": comparison.target_label,
            "shared_categories": list(comparison.shared_categories),
            "price_gap_pct_24h": comparison.price_gap_pct_24h,
            "price_gap_pct_7d": comparison.price_gap_pct_7d,
            "price_gap_pct_30d": comparison.price_gap_pct_30d,
            "market_cap_ratio": comparison.market_cap_ratio,
            "turnover_gap": comparison.turnover_gap,
            "summary": comparison.summary,
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_crypto_comparison_context",
                summary="Expanded the selected crypto token into a relative token or basket comparison.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_fundamentals_company_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        ticker = self._fundamentals_ticker_from_bundle(context)
        overview = self.fundamentals_service.get_overview(ticker)
        if overview is None:
            raise ValueError(f"Fundamentals company not found: {ticker}")
        source = CopilotSourceRef(
            source_id="fundamentals.company.drilldown",
            label="Fundamentals company drilldown",
            kind="workspace",
            provider=overview.company.source_provider,
            origin=overview.company.origin,
            description="Expanded company, headline metric, filing, and warning context.",
            retrieved_at=overview.company.retrieved_at,
        )
        output = {
            "company": {
                "ticker": overview.company.ticker,
                "name": overview.company.name,
                "exchange": overview.company.exchange,
                "sic": overview.company.sic,
                "sic_description": overview.company.sic_description,
                "filer_category": overview.company.filer_category,
                "latest_report_period": overview.company.latest_report_period.isoformat() if overview.company.latest_report_period else None,
                "latest_filing_date": overview.company.latest_filing_date.isoformat() if overview.company.latest_filing_date else None,
                "description": overview.company.description,
            },
            "headline_metrics": [
                {
                    "metric_id": metric.metric_id,
                    "label": metric.label,
                    "value": metric.value,
                    "display_value": metric.display_value,
                    "source_provider": metric.source_provider,
                    "origin": metric.origin,
                    "transformation_note": metric.transformation_note,
                }
                for metric in overview.headline_metrics
            ],
            "filings": [
                {
                    "form": filing.form,
                    "filing_date": filing.filing_date.isoformat(),
                    "report_period": filing.report_period.isoformat() if filing.report_period else None,
                    "accession_number": filing.accession_number,
                    "is_amendment": filing.is_amendment,
                }
                for filing in overview.filings[:8]
            ],
            "warnings": list(overview.warnings),
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_fundamentals_company_context",
                summary=f"Expanded Fundamentals company context for {ticker}.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_fundamentals_statement_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        ticker = self._fundamentals_ticker_from_bundle(context)
        financials = self.fundamentals_service.get_financials(ticker)
        reference = self.fundamentals_service.get_reference(ticker)
        if financials is None or reference is None:
            raise ValueError(f"Fundamentals statements not found: {ticker}")
        source = CopilotSourceRef(
            source_id="fundamentals.statements.drilldown",
            label="Fundamentals statement drilldown",
            kind="filing",
            provider=financials.annual_income_statement.source_provider,
            origin=financials.annual_income_statement.origin,
            description="Expanded normalized statement rows and source trace coverage.",
            retrieved_at=financials.annual_income_statement.retrieved_at,
        )
        output = {
            "annual_income": self._statement_summary(financials.annual_income_statement),
            "annual_balance": self._statement_summary(financials.annual_balance_sheet),
            "annual_cash_flow": self._statement_summary(financials.annual_cash_flow_statement),
            "annual_ratios": self._statement_summary(financials.annual_ratio_view),
            "trace_sample": [
                {
                    "statement": row.statement,
                    "basis": row.basis,
                    "line_key": row.line_key,
                    "period_label": row.period_label,
                    "display_value": row.display_value,
                    "concept_name": row.concept_name,
                    "accession_number": row.accession_number,
                    "filing_form": row.filing_form,
                    "is_amendment": row.is_amendment,
                    "source_provider": row.source_provider,
                    "transformation_note": row.transformation_note,
                }
                for row in (reference.inspection.traces[:24] if reference.inspection else [])
            ],
            "coverage_warnings": list(reference.inspection.warnings[:10] if reference.inspection else []),
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_fundamentals_statement_context",
                summary=f"Expanded normalized statements and raw-versus-normalized trace for {ticker}.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_fundamentals_peer_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        ticker = self._fundamentals_ticker_from_bundle(context)
        peers = self.fundamentals_service.get_peers(ticker)
        if peers is None:
            raise ValueError(f"Fundamentals peers not found: {ticker}")
        source = CopilotSourceRef(
            source_id="fundamentals.peers.drilldown",
            label="Fundamentals peer drilldown",
            kind="analytics",
            provider=peers.source_provider,
            origin=peers.origin,
            description="Expanded peer basket, heatmap, comparisons, and missing-data diagnostics.",
            retrieved_at=peers.retrieved_at,
        )
        output = {
            "peer_basket": {
                "label": peers.peer_basket.basket_label,
                "display_order": list(peers.peer_basket.display_order),
                "user_edited": peers.peer_basket.user_edited,
            },
            "metric_families": sorted({row.family for row in peers.peer_heatmap.rows}) if peers.peer_heatmap else [],
            "comparisons": [
                {
                    "ticker": row.ticker,
                    "name": row.name,
                    "selected": row.selected,
                    "metrics": [
                        {
                            "metric_id": metric.metric_id,
                            "label": metric.label,
                            "display_value": metric.display_value,
                        }
                        for metric in row.metrics[:10]
                    ],
                    "warnings": list(row.warnings),
                }
                for row in peers.comparisons
            ],
            "diagnostics": [
                {
                    "ticker": row.ticker,
                    "missing_metric_ids": list(row.missing_metric_ids),
                    "warning": row.warning,
                }
                for row in peers.diagnostics
            ],
            "warnings": list(peers.warnings),
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_fundamentals_peer_context",
                summary=f"Expanded peer comparison context for {ticker}.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_fundamentals_dcf_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        ticker = self._fundamentals_ticker_from_bundle(context)
        dcf = self.fundamentals_service.get_dcf_model(ticker)
        snapshots = self.fundamentals_service.list_dcf_snapshots(ticker) or []
        if dcf is None:
            raise ValueError(f"Fundamentals DCF model not found: {ticker}")
        source = CopilotSourceRef(
            source_id="fundamentals.dcf.drilldown",
            label="Fundamentals DCF drilldown",
            kind="analytics",
            provider=dcf.source_provider,
            origin=dcf.origin,
            description="Expanded Bear/Base/Bull DCF scenario context and saved snapshots.",
            retrieved_at=dcf.retrieved_at,
        )
        output = {
            "active_scenario_id": dcf.active_scenario_id,
            "projection_years": list(dcf.projection_years),
            "scenario_summaries": [
                self._fundamentals_dcf_summary(scenario.summary)
                for scenario in dcf.scenarios
                if scenario.summary is not None
            ],
            "active_assumptions": next(
                (
                    scenario.assumptions
                    for scenario in dcf.scenarios
                    if scenario.scenario_id == dcf.active_scenario_id
                ),
                {},
            ),
            "snapshots": [
                {
                    "snapshot_id": snapshot.snapshot_id,
                    "name": snapshot.name,
                    "created_at": snapshot.created_at.isoformat(),
                    "active_scenario_id": snapshot.active_scenario_id,
                }
                for snapshot in snapshots[:8]
            ],
            "warnings": list(dcf.warnings),
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_fundamentals_dcf_context",
                summary=f"Expanded DCF scenario and snapshot context for {ticker}.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_fundamentals_reverse_valuation_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        ticker = self._fundamentals_ticker_from_bundle(context)
        reverse = self.fundamentals_service.get_reverse_valuation(ticker)
        if reverse is None:
            raise ValueError(f"Fundamentals reverse valuation not found: {ticker}")
        source = CopilotSourceRef(
            source_id="fundamentals.reverse_valuation.drilldown",
            label="Fundamentals reverse valuation drilldown",
            kind="analytics",
            provider=reverse.source_provider,
            origin=reverse.origin,
            description="Expanded market-implied expectation and reverse-valuation context.",
            retrieved_at=reverse.retrieved_at,
        )
        output = {
            "current_price": reverse.current_price,
            "target_equity_value": reverse.target_equity_value,
            "target_enterprise_value": reverse.target_enterprise_value,
            "scenario_gap_metrics": [
                {
                    "metric_id": metric.metric_id,
                    "label": metric.label,
                    "display_value": metric.display_value,
                }
                for metric in reverse.scenario_gap_metrics
            ],
            "drivers": [
                {
                    "driver_id": driver.driver_id,
                    "label": driver.label,
                    "display_value": driver.display_value,
                    "base_display_value": driver.base_display_value,
                    "gap_display_value": driver.gap_display_value,
                    "success": driver.success,
                    "warnings": list(driver.warnings),
                }
                for driver in reverse.drivers
            ],
            "warnings": list(reverse.warnings),
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_fundamentals_reverse_valuation_context",
                summary=f"Expanded reverse-valuation context for {ticker}.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_run_fundamentals_reverse_valuation(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        ticker = str(arguments.get("ticker") or "").strip().upper() or self._fundamentals_ticker_from_bundle(context)
        reverse = self.fundamentals_service.get_reverse_valuation(ticker)
        if reverse is None:
            raise ValueError(f"Fundamentals reverse valuation is unavailable for: {ticker}")
        source = CopilotSourceRef(
            source_id="fundamentals.reverse_valuation.analysis",
            label="Fundamentals reverse-valuation analysis",
            kind="analytics",
            provider=reverse.source_provider,
            origin=reverse.origin,
            description="Read-only reverse valuation run for market-implied expectations.",
            retrieved_at=reverse.retrieved_at,
        )
        output = {
            "ticker": reverse.company.ticker,
            "company_name": reverse.company.name,
            "current_price": reverse.current_price,
            "target_equity_value": reverse.target_equity_value,
            "target_enterprise_value": reverse.target_enterprise_value,
            "base_case": self._fundamentals_dcf_summary(reverse.base_case_summary),
            "scenario_gap_metrics": [
                {
                    "metric_id": metric.metric_id,
                    "label": metric.label,
                    "display_value": metric.display_value,
                    "value": metric.value,
                    "source_provider": metric.source_provider,
                    "origin": metric.origin,
                    "transformation_note": metric.transformation_note,
                }
                for metric in reverse.scenario_gap_metrics
            ],
            "drivers": [
                {
                    "driver_id": driver.driver_id,
                    "label": driver.label,
                    "implied_value": driver.implied_value,
                    "display_value": driver.display_value,
                    "base_value": driver.base_value,
                    "base_display_value": driver.base_display_value,
                    "gap_to_base": driver.gap_to_base,
                    "gap_display_value": driver.gap_display_value,
                    "success": driver.success,
                    "warnings": list(driver.warnings),
                }
                for driver in reverse.drivers
            ],
            "sensitivity": {
                "wacc_values": list(reverse.sensitivity_matrix.wacc_values) if reverse.sensitivity_matrix else [],
                "terminal_growth_values": list(reverse.sensitivity_matrix.terminal_growth_values) if reverse.sensitivity_matrix else [],
                "rows": [
                    [
                        {
                            "wacc_pct": cell.wacc_pct,
                            "terminal_growth_pct": cell.terminal_growth_pct,
                            "implied_revenue_growth_pct": cell.implied_revenue_growth_pct,
                            "implied_ebit_margin_pct": cell.implied_ebit_margin_pct,
                            "implied_fcf_cagr_pct": cell.implied_fcf_cagr_pct,
                        }
                        for cell in row
                    ]
                    for row in (reverse.sensitivity_matrix.rows if reverse.sensitivity_matrix else [])
                ],
            },
            "warnings": list(reverse.warnings),
            "source_provider": reverse.source_provider,
            "origin": reverse.origin,
            "transformation_note": reverse.transformation_note,
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="run_fundamentals_reverse_valuation",
                summary=f"Ran read-only reverse valuation for {ticker}.",
                arguments={"ticker": ticker},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_risk_coverage_summary(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        result = self._risk_result_from_bundle(context)
        source = CopilotSourceRef(
            source_id="risk.coverage.drilldown",
            label="Risk coverage drilldown",
            kind="analytics",
            provider="gamma",
            origin="gamma.risk.compute",
            description="Expanded coverage, benchmark, and warning summary for the active risk result.",
            retrieved_at=None,
        )
        risk_summary = summarize_risk_result(result, contribution_limit=12, excluded_limit=12) or {}
        output = {
            "metrics": risk_summary.get("metrics"),
            "coverage": risk_summary.get("coverage"),
            "benchmark": risk_summary.get("benchmark"),
            "warnings": risk_summary.get("warnings", []),
            "excluded_assets": risk_summary.get("excluded_assets", []),
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_risk_coverage_summary",
                summary="Expanded the active risk result into coverage, benchmark, and warning context.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_run_risk_contribution_analysis(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        if self.risk_service is None:
            raise ValueError("Risk service is unavailable to Copilot.")
        snapshot, source_scope, data_provider, temporary_portfolio = self._risk_snapshot_for_operator(
            arguments,
            context,
        )
        normalization_warnings: list[str] = []
        top_n = self._bounded_int(
            arguments.get("top_n"),
            default=10,
            minimum=1,
            maximum=25,
            field_name="top_n",
            warnings=normalization_warnings,
        )
        include_monte_carlo = arguments.get("include_monte_carlo")
        if include_monte_carlo is None:
            include_monte_carlo = True
        else:
            include_monte_carlo = bool(include_monte_carlo)
        payload = self.risk_service.compute(
            RiskComputeRequest(
                snapshot=snapshot,
                alpha=0.95,
                lookback_days=(
                    int(temporary_portfolio["lookback_days"])
                    if temporary_portfolio is not None
                    else 252
                ),
                horizon_days=1,
                mc_horizon_days=10,
                mc_simulation_model="Gaussian",
                mc_num_simulations=2000,
                beta_window=126,
                benchmark_symbol=(
                    str(temporary_portfolio["benchmark_symbol"])
                    if temporary_portfolio is not None
                    else "SPY"
                ),
                base_currency=snapshot.base_currency,
                include_monte_carlo=include_monte_carlo,
            ),
            data_provider=data_provider,
        )
        summary = self._risk_compute_summary(payload, scenario_label="risk_contribution")
        metrics = dict(summary.get("metrics") or {})
        output = {
            "method": (
                "Gamma historical risk contribution analysis using the active snapshot. "
                "This is read-only and does not rebalance, trade, or modify saved research state."
            ),
            "source_scope": source_scope,
            "temporary_portfolio": temporary_portfolio,
            "top_n": top_n,
            "include_monte_carlo": include_monte_carlo,
            "metrics": metrics,
            "top_contributions": list(summary.get("top_contributions", []) or [])[:top_n],
            "excluded_assets": dict(summary.get("excluded_assets") or {}),
            "frontier_points": list(summary.get("frontier_points", []) or []),
            "warnings": dedupe_warnings(summary.get("warnings", []), normalization_warnings),
        }
        if not include_monte_carlo:
            output["monte_carlo"] = None
        else:
            output["monte_carlo"] = {
                "var": metrics.get("monte_carlo_var"),
                "cvar": metrics.get("monte_carlo_cvar"),
            }
        source = CopilotSourceRef(
            source_id="risk.contribution.analysis",
            label="Risk contribution analysis",
            kind="analytics",
            provider="gamma",
            origin="gamma.risk.compute",
            description="Read-only risk contribution computation run by the Research Operator.",
            retrieved_at=snapshot.timestamp,
        )
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="run_risk_contribution_analysis",
                summary=f"Ran read-only risk contribution analysis for the active {source_scope} snapshot.",
                arguments={
                    "source_scope": source_scope,
                    "top_n": top_n,
                    "include_monte_carlo": include_monte_carlo,
                    "temporary_portfolio": temporary_portfolio,
                },
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_run_risk_scenario_analysis(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        if self.risk_service is None:
            raise ValueError("Risk service is unavailable to Copilot.")
        snapshot, source_scope, data_provider, temporary_portfolio = self._risk_snapshot_for_operator(
            arguments,
            context,
        )
        scenario_label = str(arguments.get("scenario_label") or "baseline_risk").strip() or "baseline_risk"
        shock_spec, shock_warnings = self._normalize_risk_shock_arguments(
            snapshot,
            arguments,
            scenario_label=scenario_label,
        )
        payload = self.risk_service.compute(
            RiskComputeRequest(
                snapshot=snapshot,
                alpha=0.95,
                lookback_days=(
                    int(temporary_portfolio["lookback_days"])
                    if temporary_portfolio is not None
                    else 252
                ),
                horizon_days=1,
                mc_horizon_days=10,
                mc_simulation_model="Gaussian",
                mc_num_simulations=2000,
                beta_window=126,
                benchmark_symbol=(
                    str(temporary_portfolio["benchmark_symbol"])
                    if temporary_portfolio is not None
                    else "SPY"
                ),
                base_currency=snapshot.base_currency,
                include_monte_carlo=True,
            ),
            data_provider=data_provider,
        )
        result_summary = self._risk_compute_summary(
            payload,
            scenario_label=scenario_label,
            shock_spec=shock_spec,
            shock_warnings=shock_warnings,
        )
        result_summary["source_scope"] = source_scope
        result_summary["temporary_portfolio"] = temporary_portfolio
        source = CopilotSourceRef(
            source_id="risk.scenario.analysis",
            label="Risk scenario analysis",
            kind="analytics",
            provider="gamma",
            origin="gamma.risk.compute",
            description="Read-only risk computation run by the Research Operator.",
            retrieved_at=snapshot.timestamp,
        )
        return CopilotToolExecution(
            output=result_summary,
            trace=CopilotToolTrace(
                tool_name="run_risk_scenario_analysis",
                summary=f"Ran read-only risk scenario analysis for {scenario_label}.",
                arguments={
                    "scenario_label": scenario_label,
                    "source_scope": source_scope,
                    "scenario_type": shock_spec["scenario_type"],
                    "rate_shift_bps": shock_spec["rate_shift_bps"],
                    "equity_shock_pct": shock_spec["equity_shock_pct"],
                    "duration_proxy_years": shock_spec["duration_proxy_years"],
                    "symbol_shocks": list(shock_spec["symbol_shocks"]),
                    "temporary_portfolio": temporary_portfolio,
                },
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_risk_contribution_summary(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        result = self._risk_result_from_bundle(context)
        source = CopilotSourceRef(
            source_id="risk.contributions.drilldown",
            label="Risk contribution drilldown",
            kind="analytics",
            provider="gamma",
            origin="gamma.risk.contributions",
            description="Expanded contribution rank and Monte Carlo context for the active risk result.",
            retrieved_at=None,
        )
        risk_summary = summarize_risk_result(result, contribution_limit=14, excluded_limit=12) or {}
        output = {
            "top_contributions": risk_summary.get("top_contributions", []),
            "monte_carlo": risk_summary.get("monte_carlo"),
            "warnings": risk_summary.get("warnings", []),
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_risk_contribution_summary",
                summary="Expanded the active risk result into contribution and Monte Carlo context.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_iv_surface_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        surface = self._iv_surface_from_bundle(context)
        session = self._iv_session_from_bundle(context)
        active_surface = resolve_iv_surface(surface, session)
        source = CopilotSourceRef(
            source_id="iv.surface.drilldown",
            label="Options surface drilldown",
            kind="workspace",
            provider="gamma",
            origin="gamma.iv.surface",
            description="Expanded options implied-volatility surface and ATM term-structure context.",
            retrieved_at=(active_surface or {}).get("timestamp"),
        )
        return CopilotToolExecution(
            output=summarize_iv_state(surface, session, self._iv_workbench_from_bundle(context)) or {},
            trace=CopilotToolTrace(
                tool_name="get_iv_surface_context",
                summary="Expanded the active Options context into surface, front-slice, and term-structure summaries.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_inspect_options_structure(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        max_expiries = max(
            1,
            min(8, int(self._optional_float(arguments.get("max_expiries")) or 6)),
        )
        symbol = str(
            arguments.get("symbol")
            or context.summary_data.get("target_symbol")
            or context.tool_state.get("target_symbol")
            or ""
        ).strip().upper()
        try:
            normalized = self._normalize_options_realized_implied_arguments(
                {
                    "symbol": symbol or None,
                    "max_expiries": max_expiries,
                    "depth_preset": "compact",
                    "market_data_mode": None,
                },
                context,
            )
            surface, service_warnings, service_messages = self._options_surface_for_operator(
                normalized,
                context,
            )
        except Exception as exc:
            warning = f"Options structure is unavailable: {exc}"
            return CopilotToolExecution(
                output={
                    "status": "unavailable",
                    "symbol": symbol or None,
                    "surface_model": None,
                    "expiries": [],
                    "source_ids": [],
                    "warnings": [warning],
                },
                trace=CopilotToolTrace(
                    tool_name="inspect_options_structure",
                    summary=warning,
                    arguments={
                        "symbol": symbol or None,
                        "expiry": arguments.get("expiry"),
                        "max_expiries": max_expiries,
                    },
                    source_ids=[],
                ),
                sources=[],
            )
        symbol = str(surface.get("symbol") or normalized["symbol"]).strip().upper()
        requested_expiry = str(arguments.get("expiry") or "").strip()
        warnings = dedupe_warnings(
            surface.get("warnings", []),
            service_warnings,
            service_messages,
        )
        if not surface.get("snapshot_available", True):
            warnings.append("No normalized IV surface snapshot is available.")
        expiry_analytics = [
            row
            for row in surface.get("expiry_analytics", [])
            if isinstance(row, dict)
        ]
        contracts = [
            row
            for row in surface.get("contracts", [])
            if isinstance(row, dict)
        ]
        surface_expiries = [str(value) for value in surface.get("expiries", [])]
        expiry_ids = [
            str(row.get("expiry") or "")
            for row in expiry_analytics
            if str(row.get("expiry") or "")
        ] or surface_expiries
        expiry_ids = list(dict.fromkeys(expiry_ids))
        if requested_expiry:
            expiry_ids = [expiry for expiry in expiry_ids if expiry == requested_expiry]
            if not expiry_ids:
                warnings.append(
                    f"Requested Options expiry `{requested_expiry}` is unavailable in the normalized surface."
                )
        expiry_outputs: list[dict[str, Any]] = []
        for expiry in expiry_ids[:max_expiries]:
            analytics = next(
                (
                    row
                    for row in expiry_analytics
                    if str(row.get("expiry") or "") == expiry
                ),
                {},
            )
            expiry_contracts = [
                row
                for row in contracts
                if str(row.get("expiry") or row.get("last_trade_date") or "")[:10] == expiry[:10]
            ]
            expiry_outputs.append(
                {
                    "expiry": expiry,
                    "atm_strike": analytics.get("atm_strike"),
                    "atm_call_implied_volatility": analytics.get("atm_call_implied_volatility"),
                    "atm_put_implied_volatility": analytics.get("atm_put_implied_volatility"),
                    "atm_blended_implied_volatility": analytics.get("atm_blended_implied_volatility"),
                    "historical_volatility": analytics.get("historical_volatility"),
                    "implied_move": analytics.get("implied_move"),
                    "skew_25_delta": analytics.get("skew_25_delta"),
                    "term_slope": analytics.get("term_slope"),
                    "quality": analytics.get("quality"),
                    "contract_ids": [
                        str(row.get("contract_id"))
                        for row in expiry_contracts[:24]
                        if row.get("contract_id")
                    ],
                    "provider_contract_ids": [
                        str(
                            row.get("provider_contract_id")
                            or row.get("con_id")
                            or row.get("contract_id")
                        )
                        for row in expiry_contracts[:24]
                        if row.get("provider_contract_id")
                        or row.get("con_id")
                        or row.get("contract_id")
                    ],
                    "source_provider": analytics.get("source_provider") or surface.get("source_provider"),
                    "retrieved_at": analytics.get("retrieved_at") or surface.get("retrieved_at"),
                    "origin": analytics.get("origin") or surface.get("origin"),
                    "transformation_note": analytics.get("transformation_note"),
                    "warnings": list(analytics.get("warnings") or []),
                }
            )
        status = "ready"
        if not surface.get("snapshot_available", True) or not expiry_outputs:
            status = "unavailable"
        elif surface.get("delayed") or warnings or str(surface.get("freshness_label") or "") in {
            "delayed",
            "stale",
            "unknown",
        }:
            status = "degraded"
        surface_model = str(
            surface.get("surface_model")
            or (surface.get("surface_model_metadata") or {}).get("model")
            or "linear"
        )
        sources = [
            CopilotSourceRef(
                source_id=f"iv.structure.{self._safe_source_id(symbol)}",
                label=f"{symbol} Options/IV structure",
                kind="iv_structure",
                provider=str(surface.get("source_provider") or "gamma"),
                origin=str(surface.get("origin") or "gamma.iv.surface"),
                description="Bounded normalized Options surface, expiry analytics, contract identifiers, assumptions, and quality.",
                retrieved_at=surface.get("retrieved_at") or surface.get("timestamp"),
                provider_native_id=symbol,
                navigation_supported=True,
                navigation_tab="iv",
                navigation_mode="surface",
                navigation_context={"symbol": symbol},
            )
        ]
        for expiry_row in expiry_outputs:
            expiry = str(expiry_row["expiry"])
            first_contract_id = next(
                iter(expiry_row.get("contract_ids") or []),
                None,
            )
            navigation_context = {"symbol": symbol, "expiry": expiry}
            if first_contract_id:
                navigation_context["contract_id"] = str(first_contract_id)
            sources.append(
                CopilotSourceRef(
                    source_id=f"iv.expiry.{self._safe_source_id(symbol)}.{self._safe_source_id(expiry)}",
                    label=f"{symbol} {expiry} IV slice",
                    kind="iv_expiry",
                    provider=str(expiry_row.get("source_provider") or sources[0].provider),
                    origin=str(expiry_row.get("origin") or sources[0].origin),
                    description="Normalized expiry slice with ATM, skew, quality, and provider contract identifiers.",
                    retrieved_at=expiry_row.get("retrieved_at") or surface.get("retrieved_at"),
                    provider_native_id=first_contract_id or f"{symbol}:{expiry}",
                    navigation_supported=True,
                    navigation_tab="iv",
                    navigation_mode="surface",
                    navigation_context=navigation_context,
                )
            )
        output = {
            "status": status,
            "symbol": symbol,
            "surface_model": surface_model,
            "surface_model_status": surface.get("surface_model_status"),
            "surface_model_notes": list(surface.get("surface_model_notes") or []),
            "market_data_mode": (
                (context.tool_state.get("session") or {}).get("market_data_mode")
                if isinstance(context.tool_state.get("session"), dict)
                else normalized.get("market_data_mode")
            ),
            "timestamp": self._iso_or_value(surface.get("timestamp")),
            "retrieved_at": self._iso_or_value(surface.get("retrieved_at")),
            "freshness_label": surface.get("freshness_label"),
            "delayed": surface.get("delayed"),
            "spot": surface.get("spot"),
            "quality": surface.get("quality"),
            "collection": surface.get("collection"),
            "pricing_assumptions": surface.get("pricing_assumptions"),
            "expiries": expiry_outputs,
            "source_ids": [source.source_id for source in sources],
            "warnings": warnings,
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="inspect_options_structure",
                summary=f"Inspected {len(expiry_outputs)} bounded IV expiry slice(s) for {symbol}; status={status}.",
                arguments={
                    "symbol": symbol,
                    "expiry": requested_expiry or None,
                    "max_expiries": max_expiries,
                },
                source_ids=output["source_ids"],
            ),
            sources=sources,
        )

    def _tool_run_options_realized_implied_comparison(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        normalized = self._normalize_options_realized_implied_arguments(arguments, context)
        surface, service_warnings, service_messages = self._options_surface_for_operator(normalized, context)
        output = self._options_realized_implied_summary(
            surface=surface,
            normalized=normalized,
            service_warnings=service_warnings,
            service_messages=service_messages,
        )
        source = CopilotSourceRef(
            source_id=f"iv.realized_implied.{self._safe_source_id(output.get('symbol') or normalized['symbol'])}",
            label="Options realized versus implied comparison",
            kind="analytics",
            provider=str(output.get("source_provider") or "gamma"),
            origin=str(output.get("origin") or "gamma.iv.surface"),
            description="Read-only Research Operator comparison of available historical-volatility fields against ATM implied volatility.",
            retrieved_at=(
                self._coerce_source_datetime(output.get("retrieved_at"))
                or self._coerce_source_datetime(output.get("timestamp"))
                or now_utc()
            ),
        )
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="run_options_realized_implied_comparison",
                summary=(
                    f"Compared available historical volatility against ATM implied volatility for "
                    f"{output.get('symbol') or normalized['symbol']} across {len(output.get('expiry_comparisons') or [])} expiry row(s)."
                ),
                arguments=normalized,
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    @staticmethod
    def _prompt_requests_options_strategy_draft(
        prompt: str,
        context: CopilotRequestContext | None = None,
    ) -> bool:
        normalized = str(prompt or "").strip().lower()
        has_draft_verb = bool(
            re.search(r"\b(?:build|construct|create|draft|model|prepare|set\s+up)\b", normalized)
        )
        has_options_structure = bool(
            re.search(
                r"\b(?:option(?:s)?\s+(?:set|strategy|structure)|call\s+spread|put\s+spread|"
                r"straddle|strangle|collar|risk\s+reversal|iron\s+condor|butterfly)\b",
                normalized,
            )
        )
        if has_draft_verb and has_options_structure:
            return True
        return bool(
            has_draft_verb
            and context is not None
            and context.current_tab == "iv"
            and re.search(r"\b(?:strategy|structure|legs?)\b", normalized)
        )

    def _tool_draft_options_strategy(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        normalized = self._normalize_options_strategy_arguments(arguments, context)
        surface, service_warnings, service_messages = self._options_surface_for_operator(
            normalized,
            context,
        )
        output = self._options_strategy_draft_summary(
            surface=surface,
            normalized=normalized,
            service_warnings=service_warnings,
            service_messages=service_messages,
        )
        symbol = str(output.get("symbol") or normalized["symbol"]).strip().upper()
        source = CopilotSourceRef(
            source_id=f"iv.option_set.{self._safe_source_id(symbol)}",
            label=f"{symbol} temporary option-set draft",
            kind="analytics",
            provider=str(output.get("source_provider") or "gamma"),
            origin=str(output.get("origin") or "gamma.iv.option_set_draft"),
            description=(
                "Exact requested option legs resolved against Gamma's normalized provider-priced surface; "
                "temporary research state only."
            ),
            retrieved_at=(
                self._coerce_source_datetime(output.get("retrieved_at"))
                or self._coerce_source_datetime(output.get("timestamp"))
                or now_utc()
            ),
            provider_native_id=symbol,
            navigation_supported=True,
            navigation_tab="iv",
            navigation_mode="strategies",
            navigation_context={"symbol": symbol},
        )
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="draft_options_strategy",
                summary=(
                    f"Resolved {len(output.get('legs') or [])} of {len(normalized['legs'])} exact "
                    f"option leg(s) for the temporary {symbol} option set; status={output.get('status')}."
                ),
                arguments=normalized,
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_iv_session_status(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        session = self._iv_session_from_bundle(context) or {}
        source = CopilotSourceRef(
            source_id="iv.session.drilldown",
            label="Options session drilldown",
            kind="status",
            provider="gamma",
            origin="gamma.iv.session",
            description="Expanded Options session state and market-data-mode context.",
            retrieved_at=None,
        )
        output = {
            "running": bool(session.get("running")),
            "status_text": session.get("status_text"),
            "active_symbol": session.get("active_symbol"),
            "market_data_mode": session.get("market_data_mode"),
            "messages": list(session.get("messages", []) or []),
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_iv_session_status",
                summary="Expanded the active Options session state and market-data-mode context.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_external_context_summary(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        profile = context.tool_state.get("external_context_profile")
        if not isinstance(profile, dict):
            profile = self._external_context_profile(
                str(context.tool_state.get("prompt") or ""),
                [],
            )
        warnings = list(context.warnings)
        sources: dict[str, CopilotSourceRef] = {
            source.source_id: source for source in context.sources
        }
        if self.news_service is None:
            source = CopilotSourceRef(
                source_id="external_context.news_feed",
                label="External news/event feed unavailable",
                kind="news",
                provider="unavailable",
                origin="gamma.copilot.external_context.news",
                description="No approved news/event provider is configured for Copilot external context.",
                retrieved_at=now_utc(),
                navigation_supported=False,
                navigation_reason="No approved news/event provider is configured.",
            )
            sources[source.source_id] = source
            warnings.append("Skipped news/event external context because no NewsService is configured.")
            output = self._external_context_output(
                profile=profile,
                feed=None,
                items=[],
                item_source_ids=[],
                provider_boundaries=self._external_provider_boundaries(
                    news_configured=False,
                    news_freshness=FreshnessLabel.UNAVAILABLE,
                ),
                warnings=warnings,
            )
            return CopilotToolExecution(
                output=output,
                trace=CopilotToolTrace(
                    tool_name="get_external_context_summary",
                    summary="External context provider boundary was unavailable; no news/event items were fetched.",
                    arguments={},
                    source_ids=list(sources),
                ),
                sources=list(sources.values()),
            )

        try:
            feed = self.news_service.latest(limit=25, force_refresh=False)
        except Exception as exc:
            source = CopilotSourceRef(
                source_id="external_context.news_feed",
                label="External news/event feed failed",
                kind="news",
                provider="unavailable",
                origin="gamma.copilot.external_context.news",
                description="The configured news/event provider failed while serving Copilot external context.",
                retrieved_at=now_utc(),
                navigation_supported=False,
                navigation_reason="The configured news/event provider failed.",
            )
            sources[source.source_id] = source
            warnings.append(f"News/event external context provider failed: {exc}")
            output = self._external_context_output(
                profile=profile,
                feed=None,
                items=[],
                item_source_ids=[],
                provider_boundaries=self._external_provider_boundaries(
                    news_configured=True,
                    news_freshness=FreshnessLabel.UNAVAILABLE,
                ),
                warnings=warnings,
            )
            return CopilotToolExecution(
                output=output,
                trace=CopilotToolTrace(
                    tool_name="get_external_context_summary",
                    summary="Configured news/event external context provider failed.",
                    arguments={},
                    source_ids=list(sources),
                ),
                sources=list(sources.values()),
            )

        warnings.extend(feed.warnings)
        selected_items = self._select_external_news_items(feed.items, profile, limit=8)
        if not selected_items:
            warnings.append("No news/event items matched the Copilot external-context profile.")
        stale_warning = self._external_news_stale_warning(feed, selected_items)
        if stale_warning:
            warnings.append(stale_warning)

        feed_source = CopilotSourceRef(
            source_id="external_context.news_feed",
            label="External news/event feed",
            kind="news",
            provider=feed.source_provider,
            origin=feed.origin,
            description=f"Approved read-only news/event feed for Copilot external context; freshness={feed.freshness_label.value}.",
            retrieved_at=feed.retrieved_at,
            navigation_supported=False,
            navigation_reason="The feed aggregate is inspectable through item sources but has no standalone destination.",
        )
        sources[feed_source.source_id] = feed_source
        item_source_ids: list[str] = []
        for item in selected_items:
            source_id = f"external_context.news_item.{self._safe_source_id(item.normalized_id)}"
            item_source_ids.append(source_id)
            sources[source_id] = CopilotSourceRef(
                source_id=source_id,
                label=item.title[:120],
                kind="news_item",
                provider=item.source_provider,
                origin=item.origin,
                description=f"{item.source_name}; freshness={item.freshness_label.value}.",
                retrieved_at=item.retrieved_at,
                provider_native_id=item.provider_item_id or item.normalized_id,
                url=item.url,
                navigation_supported=True,
                navigation_reason=None,
                navigation_context={"news_item_id": item.normalized_id},
            )

        output = self._external_context_output(
            profile=profile,
            feed=feed,
            items=selected_items,
            item_source_ids=item_source_ids,
            provider_boundaries=self._external_provider_boundaries(
                news_configured=True,
                news_freshness=feed.freshness_label,
            ),
            warnings=warnings,
        )
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_external_context_summary",
                summary=(
                    f"Fetched {len(selected_items)} bounded external news/event items "
                    f"for {', '.join(profile.get('context_types', []) or ['general'])} context."
                ),
                arguments={},
                source_ids=list(sources),
            ),
            sources=list(sources.values()),
        )

    def _tool_get_news_items_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        limit = max(1, min(12, int(self._optional_float(arguments.get("limit")) or 8)))
        execution = self._tool_get_external_context_summary({}, context)
        base_output = execution.output if isinstance(execution.output, dict) else {}
        news = base_output.get("news") if isinstance(base_output.get("news"), dict) else {}
        items = [
            item
            for item in list(news.get("items") or [])[:limit]
            if isinstance(item, dict)
        ]
        freshness = str(news.get("freshness_label") or "unavailable").lower()
        warnings = dedupe_warnings(base_output.get("warnings", []))
        if not items:
            status = "unavailable"
            warnings.append(
                "No usable item-level news records matched the active context; this is missing coverage, not a neutral result."
            )
        elif freshness in {"stale", "unavailable", "unknown"}:
            status = "stale" if freshness == "stale" else "degraded"
        elif warnings or freshness in {"delayed", "historical", "mocked"}:
            status = "degraded"
        else:
            status = "ready"
        item_source_ids = {
            str(item.get("source_id") or "")
            for item in items
            if item.get("source_id")
        }
        sources = [
            source
            for source in execution.sources
            if source.source_id in item_source_ids
            or source.source_id in {
                "external_context.boundary",
                "external_context.news_feed",
            }
        ]
        output = {
            "status": status,
            "source_provider": news.get("source_provider"),
            "origin": news.get("origin"),
            "retrieved_at": news.get("retrieved_at"),
            "freshness_label": freshness,
            "items": items,
            "provider_boundaries": list(base_output.get("provider_boundaries") or []),
            "source_ids": [source.source_id for source in sources],
            "warnings": warnings,
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_news_items_context",
                summary=f"Loaded {len(items)} bounded item-level news record(s); status={status}.",
                arguments={"limit": limit},
                source_ids=output["source_ids"],
            ),
            sources=sources,
        )

    def _tool_get_synthesis_scope_summary(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        del arguments
        source = CopilotSourceRef(
            source_id="synthesis.scope.drilldown",
            label="Synthesis scope drilldown",
            kind="workspace",
            provider="gamma",
            origin="gamma.copilot.synthesis",
            description="Expanded included-domain scope for the active Gamma cross-context synthesis.",
            retrieved_at=None,
        )
        output = {
            "active_tab": context.summary_data.get("active_tab"),
            "scope_size": context.summary_data.get("scope_size"),
            "included_domains": list(context.summary_data.get("included_domains", []) or []),
            "included_contexts": list(context.summary_data.get("included_contexts", []) or []),
            "warnings": list(context.warnings),
        }
        return CopilotToolExecution(
            output=output,
            trace=CopilotToolTrace(
                tool_name="get_synthesis_scope_summary",
                summary="Expanded the current Gamma cross-context synthesis scope into included domains, fingerprints, warnings, and source references.",
                arguments={},
                source_ids=[source.source_id],
            ),
            sources=[source],
        )

    def _tool_get_synthesis_domain_context(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> CopilotToolExecution:
        domain = str(arguments.get("domain") or "").strip()
        if not domain:
            raise ValueError("domain is required.")

        included_bundles = self._synthesis_bundles_from_bundle(context)
        bundle = included_bundles.get(domain)
        if bundle is None:
            raise ValueError(f"Synthesis scope does not include domain: {domain}")

        drilldown: dict[str, Any] = {}
        sources: dict[str, CopilotSourceRef] = {
            source.source_id: source
            for source in bundle.sources
        }
        source_ids = [source.source_id for source in bundle.sources]

        for tool_name in self._synthesis_drilldown_tools_for_domain(domain):
            execution = self._execute_tool(tool_name, {}, bundle)
            drilldown[tool_name] = execution.output
            for source in execution.sources:
                sources[source.source_id] = source
            for source_id in execution.trace.source_ids:
                if source_id not in source_ids:
                    source_ids.append(source_id)

        if domain == "commodities":
            # Una inspección por instrumento en foco, no solo el seleccionado (GUA-20261021-6).
            selected = str(bundle.summary_data.get("selected_instrument_id") or "").lower()
            additional: dict[str, Any] = {}
            for instrument_id in list(bundle.tool_state.get("focus_instrument_ids") or []):
                if not instrument_id or instrument_id == selected:
                    continue
                execution = self._execute_tool(
                    "inspect_commodity_curve_fundamentals",
                    {"instrument_id": instrument_id, "max_curve_nodes": 12, "max_inventory_points": 6},
                    bundle,
                )
                additional[instrument_id] = execution.output
                for source in execution.sources:
                    sources[source.source_id] = source
                for source_id in execution.trace.source_ids:
                    if source_id not in source_ids:
                        source_ids.append(source_id)
            if additional:
                drilldown["inspect_commodity_curve_fundamentals.focus"] = additional

        domain_source = CopilotSourceRef(
            source_id=f"synthesis.domain.{domain}.drilldown",
            label=f"{domain.replace('_', ' ').title()} synthesis drilldown",
            kind="workspace",
            provider="gamma",
            origin="gamma.copilot.synthesis",
            description="Expanded one included Gamma domain inside the active synthesis scope.",
            retrieved_at=None,
        )
        sources[domain_source.source_id] = domain_source
        source_ids.append(domain_source.source_id)

        return CopilotToolExecution(
            output={
                "domain": domain,
                "summary": bundle.summary_data,
                "drilldown": drilldown,
                "warnings": list(bundle.warnings),
                "source_ids": [source.source_id for source in sources.values()],
            },
            trace=CopilotToolTrace(
                tool_name="get_synthesis_domain_context",
                summary=f"Expanded the included `{domain}` Gamma context inside the current synthesis scope.",
                arguments={"domain": domain},
                source_ids=source_ids,
            ),
            sources=list(sources.values()),
        )

    @staticmethod
    def _synthesis_bundles_from_bundle(context: CopilotContextBundle) -> dict[str, CopilotContextBundle]:
        bundles = context.tool_state.get("included_bundles")
        return bundles if isinstance(bundles, dict) else {}

    @staticmethod
    def _synthesis_drilldown_tools_for_domain(domain: str) -> tuple[str, ...]:
        return {
            "portfolio": (
                "get_portfolio_positions_summary",
                "get_portfolio_performance_context",
            ),
            "research": (
                "get_research_scope_summary",
                "get_research_coverage_context",
            ),
            "equity_research": (
                "get_research_scope_summary",
                "get_research_coverage_context",
            ),
            "strategy_lab": (
                "get_strategy_lab_handoff_context",
                "run_strategy_lab_backtest",
            ),
            "macro": ("get_macro_workspace_drilldown",),
            "commodities": (
                "get_commodities_workspace_summary",
                "inspect_commodity_curve_fundamentals",
            ),
            "maritime": (
                "get_maritime_chokepoint_context",
                "get_maritime_route_context",
            ),
            "prediction_markets": (
                "get_prediction_market_history_summary",
                "get_prediction_market_flow_context",
            ),
            "crypto": (
                "get_crypto_price_history_summary",
                "get_crypto_liquidity_context",
                "get_crypto_comparison_context",
            ),
            "fundamentals": (
                "get_fundamentals_company_context",
                "get_fundamentals_statement_context",
                "get_fundamentals_peer_context",
                "get_fundamentals_dcf_context",
                "get_fundamentals_reverse_valuation_context",
            ),
            "risk": (
                "get_risk_coverage_summary",
                "get_risk_contribution_summary",
            ),
            "iv": (
                "inspect_options_structure",
                "run_options_realized_implied_comparison",
                "get_iv_surface_context",
                "get_iv_session_status",
            ),
            "external_context": ("get_news_items_context",),
        }.get(domain, ())

    @staticmethod
    def _external_context_profile(
        prompt: str,
        entities: list[CopilotResearchPlanEntity],
    ) -> dict[str, Any]:
        prompt_lower = str(prompt or "").lower()
        context_types: list[str] = []

        def add_context_type(value: str) -> None:
            if value not in context_types:
                context_types.append(value)

        if any(entity.kind == "ticker" for entity in entities):
            add_context_type("company")
        if any(entity.kind == "commodity" for entity in entities):
            add_context_type("commodity")
        if any(term in prompt_lower for term in ("macro", "fed", "cpi", "inflation", "rate", "rates", "yield", "policy")):
            add_context_type("macro")
        if any(term in prompt_lower for term in ("event", "calendar", "catalyst", "week", "news", "latest", "going on")):
            add_context_type("event")
        if not context_types:
            add_context_type("event")

        query_terms = CopilotService._external_query_terms(prompt, entities)
        tags = CopilotService._external_profile_tags(context_types, query_terms)
        return {
            "context_types": context_types,
            "query_terms": query_terms,
            "tags": tags,
            "entities": [asdict(entity) for entity in entities],
        }

    @staticmethod
    def _external_query_terms(
        prompt: str,
        entities: list[CopilotResearchPlanEntity],
    ) -> list[str]:
        stopwords = {
            "the",
            "and",
            "for",
            "with",
            "into",
            "what",
            "going",
            "research",
            "quick",
            "deep",
            "full",
            "week",
            "this",
            "that",
            "from",
            "only",
            "use",
        }
        terms: list[str] = []
        for entity in entities:
            terms.append(str(entity.id or ""))
            if entity.label:
                terms.append(str(entity.label))
            if entity.kind == "commodity" and str(entity.id or "").lower() == "oil":
                terms.extend(["crude", "wti", "brent"])
        for match in re.findall(r"[a-zA-Z][a-zA-Z0-9.\-]{2,}", prompt):
            value = match.lower()
            if value not in stopwords:
                terms.append(value)
                if value == "oil":
                    terms.extend(["crude", "wti", "brent"])
                elif value == "fed":
                    terms.append("federal reserve")
        return list(dict.fromkeys(term.strip().lower() for term in terms if term.strip()))

    @staticmethod
    def _external_profile_tags(context_types: list[str], query_terms: list[str]) -> list[str]:
        tags: list[str] = []
        by_context = {
            "company": ("company", "equities", "fundamentals", "filings", "regulatory", "markets"),
            "macro": ("macro", "rates", "policy", "inflation", "growth", "official", "cross_asset"),
            "commodity": ("commodities", "commodity", "energy", "oil", "metals", "geopolitics"),
            "event": ("events", "event", "calendar", "official", "regulatory", "geopolitics", "markets"),
        }
        for context_type in context_types:
            tags.extend(by_context.get(context_type, ()))
        commodity_terms = {"oil", "crude", "wti", "brent", "gas", "gold", "copper"}
        if any(term in commodity_terms for term in query_terms):
            tags.extend(["commodities", "energy", "oil"])
        return list(dict.fromkeys(tags))

    @staticmethod
    def _select_external_news_items(
        items: list[NewsEventItem],
        profile: dict[str, Any],
        *,
        limit: int,
    ) -> list[NewsEventItem]:
        terms = [str(term).lower() for term in profile.get("query_terms", []) if str(term).strip()]
        tags = {str(tag).lower() for tag in profile.get("tags", []) if str(tag).strip()}
        entity_terms = {
            term
            for entity in profile.get("entities", []) or []
            for term in (
                str(entity.get("id") or "").lower() if isinstance(entity, dict) else "",
                str(entity.get("label") or "").lower() if isinstance(entity, dict) else "",
            )
            if term.strip()
        }
        if "oil" in entity_terms:
            entity_terms.update({"crude", "wti", "brent"})
        if "fed" in entity_terms:
            entity_terms.add("federal reserve")
        specific_terms = {
            term
            for term in terms
            if len(term) >= 3
            and term
            not in {
                "latest",
                "news",
                "event",
                "events",
                "macro",
                "market",
                "markets",
                "context",
            }
        }
        required_terms = entity_terms or specific_terms

        scored: list[tuple[int, datetime, int, NewsEventItem]] = []
        for index, item in enumerate(items):
            haystack = " ".join(
                [
                    item.title,
                    item.summary or "",
                    item.source_name,
                    " ".join(item.tags),
                    " ".join(entity.label for entity in item.detected_entities),
                    " ".join(entity.symbol or "" for entity in item.detected_entities),
                    " ".join(entity.normalized_id or "" for entity in item.detected_entities),
                ]
            ).lower()
            score = 0
            matched_specific = False
            item_tags = {tag.lower() for tag in item.tags}
            if tags.intersection(item_tags):
                score += 3
            for term in terms:
                if term and term in haystack:
                    matched_specific = matched_specific or term in required_terms
                    score += 6 if term in entity_terms else 3 if len(term) <= 5 else 2
            if required_terms and not matched_specific:
                continue
            if score > 0:
                scored.append((score, item.published_at, -index, item))

        if scored:
            scored.sort(key=lambda row: (row[0], row[1], row[2]), reverse=True)
            return [row[3] for row in scored[:limit]]
        return []

    @staticmethod
    def _external_news_stale_warning(feed: NewsEventFeed, items: list[NewsEventItem]) -> str | None:
        if feed.freshness_label in {FreshnessLabel.UNAVAILABLE, FreshnessLabel.STALE, FreshnessLabel.UNKNOWN}:
            return f"News/event external context freshness is {feed.freshness_label.value}."
        if not items:
            return None
        latest = max(item.published_at for item in items)
        age_seconds = (now_utc() - latest).total_seconds()
        if age_seconds > 72 * 60 * 60:
            return "Matched news/event external context is older than 72 hours and should be treated as stale."
        return None

    @staticmethod
    def _external_provider_boundaries(
        *,
        news_configured: bool,
        news_freshness: FreshnessLabel | str | None,
    ) -> list[dict[str, Any]]:
        normalized_news_freshness = (
            news_freshness.value if isinstance(news_freshness, FreshnessLabel) else str(news_freshness or "unknown")
        )
        return [
            {
                "provider": "news_events",
                "status": "available" if news_configured else "unavailable",
                "action_type": "fetch_external_context",
                "read_only": True,
                "freshness_label": normalized_news_freshness,
                "source_provider": "news_service" if news_configured else "unavailable",
                "fallback": "Return an empty item list with warnings when feeds are missing, stale, or failing.",
            },
            {
                "provider": "analyst_estimates",
                "status": "unavailable",
                "action_type": "fetch_external_context",
                "read_only": True,
                "freshness_label": FreshnessLabel.UNAVAILABLE.value,
                "source_provider": "unconfigured",
                "fallback": "Use Gamma fundamentals/market context and emit a missing-provider warning; do not synthesize consensus estimates.",
            },
            {
                "provider": "transcripts",
                "status": "unavailable",
                "action_type": "fetch_external_context",
                "read_only": True,
                "freshness_label": FreshnessLabel.UNAVAILABLE.value,
                "source_provider": "unconfigured",
                "fallback": "Use loaded filing/fundamentals context when available; do not invent transcript snippets.",
            },
            {
                "provider": "filing_deltas",
                "status": "unavailable",
                "action_type": "fetch_external_context",
                "read_only": True,
                "freshness_label": FreshnessLabel.UNAVAILABLE.value,
                "source_provider": "unconfigured",
                "fallback": "Rely on Gamma's SEC-backed Fundamentals context for filing chronology until a dedicated delta adapter exists.",
            },
        ]

    @staticmethod
    def _external_context_output(
        *,
        profile: dict[str, Any],
        feed: NewsEventFeed | None,
        items: list[NewsEventItem],
        item_source_ids: list[str],
        provider_boundaries: list[dict[str, Any]],
        warnings: list[str],
    ) -> dict[str, Any]:
        return {
            "context_types": list(profile.get("context_types", []) or []),
            "query_terms": list(profile.get("query_terms", []) or []),
            "target_entities": list(profile.get("entities", []) or []),
            "news": {
                "source_provider": feed.source_provider if feed is not None else "unavailable",
                "origin": feed.origin if feed is not None else "gamma.copilot.external_context.news",
                "retrieved_at": feed.retrieved_at.isoformat() if feed is not None else now_utc().isoformat(),
                "freshness_label": feed.freshness_label.value if feed is not None else FreshnessLabel.UNAVAILABLE.value,
                "items": [
                    {
                        "source_id": item_source_ids[index] if index < len(item_source_ids) else None,
                        "normalized_id": item.normalized_id,
                        "title": item.title,
                        "summary": item.summary,
                        "url": item.url,
                        "source_name": item.source_name,
                        "source_domain": item.source_domain,
                        "source_provider": item.source_provider,
                        "published_at": item.published_at.isoformat(),
                        "retrieved_at": item.retrieved_at.isoformat(),
                        "freshness_label": item.freshness_label.value,
                        "tags": list(item.tags),
                        "detected_entities": [
                            {
                                "label": entity.label,
                                "entity_type": entity.entity_type,
                                "normalized_id": entity.normalized_id,
                                "symbol": entity.symbol,
                            }
                            for entity in item.detected_entities
                        ],
                        "origin": item.origin,
                        "transformation_note": item.transformation_note,
                        "warnings": list(item.warnings),
                        "reporting_sources": [
                            {
                                "normalized_id": source.normalized_id,
                                "source_provider": source.source_provider,
                                "source_name": source.source_name,
                                "source_domain": source.source_domain,
                                "url": source.url,
                                "published_at": source.published_at.isoformat(),
                                "retrieved_at": source.retrieved_at.isoformat(),
                                "origin": source.origin,
                                "provider_item_id": source.provider_item_id,
                            }
                            for source in item.reporting_sources
                        ],
                    }
                    for index, item in enumerate(items)
                ],
            },
            "provider_boundaries": provider_boundaries,
            "fallback_behavior": [
                "Missing providers are represented as unavailable boundaries with warnings.",
                "Stale or unavailable feeds are passed through as freshness labels instead of being converted into confident claims.",
                "General web browsing is not used by this executor path.",
            ],
            "warnings": dedupe_warnings(warnings),
        }

    @staticmethod
    def _safe_source_id(value: str) -> str:
        safe = re.sub(r"[^a-zA-Z0-9_.-]+", "_", str(value or "").strip())
        return safe[:120] or "item"

    @staticmethod
    def _portfolio_snapshot_from_bundle(context: CopilotContextBundle) -> dict[str, Any]:
        snapshot = context.tool_state.get("snapshot")
        if not isinstance(snapshot, dict):
            raise ValueError("Portfolio context is missing the active snapshot.")
        return snapshot

    @staticmethod
    def _portfolio_snapshot_from_payload(payload: dict[str, Any]) -> PortfolioSnapshot:
        timestamp = CopilotService._coerce_source_datetime(payload.get("timestamp")) or now_utc()
        positions = [
            PositionItem(
                symbol=str(row.get("symbol") or ""),
                sec_type=str(row.get("sec_type") or "STK"),
                currency=str(row.get("currency") or payload.get("base_currency") or "USD"),
                quantity=float(row.get("quantity") or 0.0),
                avg_cost=CopilotService._optional_float(row.get("avg_cost")),
                market_price=CopilotService._optional_float(row.get("market_price")),
                market_value=CopilotService._optional_float(row.get("market_value")),
                unrealized_pnl=CopilotService._optional_float(row.get("unrealized_pnl")),
                weight=CopilotService._optional_float(row.get("weight")),
                base_market_value=CopilotService._optional_float(row.get("base_market_value")),
                fx_rate=CopilotService._optional_float(row.get("fx_rate")),
                instrument_id=row.get("instrument_id"),
                display_symbol=row.get("display_symbol"),
                exchange=row.get("exchange"),
                primary_exchange=row.get("primary_exchange"),
                provider=row.get("provider"),
                provider_id=row.get("provider_id"),
            )
            for row in payload.get("positions", [])
            if isinstance(row, dict)
        ]
        return PortfolioSnapshot(
            timestamp=timestamp,
            base_currency=str(payload.get("base_currency") or "USD"),
            account_summary=dict(payload.get("account_summary") or {}),
            positions=positions,
            total_market_value=CopilotService._optional_float(payload.get("total_market_value")),
            total_cash=CopilotService._optional_float(payload.get("total_cash")),
            net_liquidation=CopilotService._optional_float(payload.get("net_liquidation")),
            day_pnl=CopilotService._optional_float(payload.get("day_pnl")),
            day_pnl_pct=CopilotService._optional_float(payload.get("day_pnl_pct")),
            day_pnl_source=payload.get("day_pnl_source"),
            warnings=[str(item) for item in payload.get("warnings", [])],
        )

    def _risk_snapshot_for_operator(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> tuple[PortfolioSnapshot, str, Any, dict[str, Any] | None]:
        temporary_payload = arguments.get("temporary_portfolio")
        if isinstance(temporary_payload, dict):
            normalized = self._normalize_hypothetical_portfolio_arguments(
                {
                    **temporary_payload,
                    "include_risk_analysis": False,
                }
            )
            if self.research_provider is None:
                raise ValueError(
                    "Temporary portfolio Risk analysis requires the read-only research data provider."
                )
            return (
                self._hypothetical_portfolio_snapshot(normalized),
                "research",
                self.research_provider,
                {
                    "portfolio_label": normalized["portfolio_label"],
                    "benchmark_symbol": normalized["benchmark_symbol"],
                    "lookback_days": normalized["lookback_days"],
                    "min_observations": normalized["min_observations"],
                    "legs": list(normalized["legs"]),
                },
            )

        snapshot_payload = context.tool_state.get("snapshot")
        if not isinstance(snapshot_payload, dict):
            raise ValueError(
                "Risk analysis requires an active snapshot or explicit temporary_portfolio legs."
            )
        snapshot = self._portfolio_snapshot_from_payload(snapshot_payload)
        source_scope = str(
            arguments.get("source_scope")
            or context.summary_data.get("workspace_mode")
            or "portfolio"
        ).strip().lower()
        if source_scope not in {"portfolio", "research"}:
            source_scope = "portfolio"
        data_provider = self.research_provider if source_scope == "research" else self.portfolio_provider
        return snapshot, source_scope, data_provider, None

    @staticmethod
    def _optional_float(value: Any) -> float | None:
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _portfolio_history_from_bundle(context: CopilotContextBundle) -> dict[str, Any] | None:
        history = context.tool_state.get("history")
        return history if isinstance(history, dict) else None

    @staticmethod
    def _portfolio_performance_from_bundle(context: CopilotContextBundle) -> dict[str, Any] | None:
        performance = context.tool_state.get("performance")
        return performance if isinstance(performance, dict) else None

    @staticmethod
    def _research_result_from_bundle(context: CopilotContextBundle) -> dict[str, Any]:
        research = context.tool_state.get("result")
        if not isinstance(research, dict):
            raise ValueError("Research context is missing the active research result.")
        return research

    @classmethod
    def _default_research_scope_analysis_arguments(
        cls,
        context: CopilotContextBundle,
    ) -> dict[str, Any] | None:
        result = context.tool_state.get("result")
        if not isinstance(result, dict):
            return None
        scope_type = result.get("scope_type") or "auto"
        if isinstance(scope_type, ResearchScopeType):
            scope_type = scope_type.value
        return {
            "scope_type": scope_type,
            "primary_symbol": result.get("primary_symbol"),
            "benchmark_symbol": result.get("benchmark_symbol") or "SPY",
            "lookback_days": 252,
            "synthetic_positions": cls._synthetic_positions_from_research_payload(result),
        }

    @classmethod
    def _normalize_research_scope_analysis_arguments(
        cls,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> dict[str, Any]:
        result = context.tool_state.get("result")
        result_payload = result if isinstance(result, dict) else {}
        warnings: list[str] = []
        synthetic_positions = cls._normalize_research_synthetic_positions(
            arguments.get("synthetic_positions"),
            warnings=warnings,
        )
        if not synthetic_positions:
            synthetic_positions = cls._synthetic_positions_from_research_payload(result_payload)

        raw_scope_value = arguments.get("scope_type") or result_payload.get("scope_type") or "auto"
        raw_scope_type = raw_scope_value.value if isinstance(raw_scope_value, ResearchScopeType) else str(raw_scope_value)
        raw_scope_type = raw_scope_type.strip().lower()
        if raw_scope_type.startswith("researchscopetype."):
            raw_scope_type = raw_scope_type.split(".", 1)[1]
        if raw_scope_type in {"", "auto", "none"}:
            raw_scope_type = "synthetic_portfolio" if synthetic_positions else "single_ticker"
        try:
            scope_type = ResearchScopeType(raw_scope_type)
        except ValueError as exc:
            raise ValueError(f"Unsupported research scope_type: {raw_scope_type}") from exc
        if scope_type == ResearchScopeType.NONE:
            raise ValueError("Research scope analysis requires a configured research scope.")

        primary_symbol = str(arguments.get("primary_symbol") or result_payload.get("primary_symbol") or "").strip().upper()
        if scope_type == ResearchScopeType.SINGLE_TICKER and not primary_symbol:
            raise ValueError("Single-ticker research scope analysis requires primary_symbol.")
        if scope_type == ResearchScopeType.SYNTHETIC_PORTFOLIO and not synthetic_positions:
            raise ValueError("Synthetic research scope analysis requires at least one synthetic position.")

        benchmark_symbol = str(arguments.get("benchmark_symbol") or result_payload.get("benchmark_symbol") or "SPY").strip().upper() or "SPY"
        lookback_days = cls._bounded_int(
            arguments.get("lookback_days"),
            default=252,
            minimum=20,
            maximum=MAX_RISK_LOOKBACK_DAYS,
            field_name="lookback_days",
            warnings=warnings,
        )
        return {
            "scope_type": scope_type,
            "primary_symbol": primary_symbol if scope_type == ResearchScopeType.SINGLE_TICKER else "",
            "benchmark_symbol": benchmark_symbol[:32],
            "lookback_days": lookback_days,
            "synthetic_positions": synthetic_positions if scope_type == ResearchScopeType.SYNTHETIC_PORTFOLIO else [],
            "warnings": warnings,
        }

    @classmethod
    def _normalize_research_synthetic_positions(
        cls,
        raw_positions: Any,
        *,
        warnings: list[str],
    ) -> list[dict[str, Any]]:
        if not isinstance(raw_positions, list):
            return []
        positions: list[dict[str, Any]] = []
        for item in raw_positions[:100]:
            if not isinstance(item, dict):
                continue
            symbol = str(item.get("symbol") or "").strip().upper()
            if not symbol:
                continue
            weight = cls._bounded_optional_float(
                item.get("weight"),
                minimum=0.0,
                maximum=100.0,
                field_name=f"synthetic_positions.{symbol}.weight",
                warnings=warnings,
            )
            if weight is None or weight <= 0:
                continue
            positions.append(
                {
                    "symbol": symbol,
                    "weight": weight,
                    "instrument_id": cls._optional_clean_string_preserve_case(item.get("instrument_id")),
                    "display_symbol": cls._optional_clean_string(item.get("display_symbol")),
                    "sec_type": cls._optional_clean_string(item.get("sec_type")),
                    "currency": cls._optional_clean_string(item.get("currency")),
                    "exchange": cls._optional_clean_string(item.get("exchange")),
                    "primary_exchange": cls._optional_clean_string(item.get("primary_exchange")),
                    "provider": cls._optional_clean_string_preserve_case(item.get("provider")),
                    "provider_id": cls._optional_clean_string_preserve_case(item.get("provider_id")),
                }
            )
        if len(raw_positions) > 100:
            warnings.append("Research scope synthetic positions were truncated to the first 100 entries.")
        weight_sum = sum(float(position["weight"]) for position in positions)
        if weight_sum > 0:
            positions = [
                {
                    **position,
                    "weight": float(position["weight"]) / weight_sum,
                }
                for position in positions
            ]
        return positions

    @classmethod
    def _synthetic_positions_from_research_payload(cls, result: dict[str, Any]) -> list[dict[str, Any]]:
        weights = result.get("weights")
        if isinstance(weights, list) and weights:
            return cls._normalize_research_synthetic_positions(weights, warnings=[])
        snapshot = result.get("snapshot")
        if not isinstance(snapshot, dict):
            return []
        positions = snapshot.get("positions")
        if not isinstance(positions, list):
            return []
        rows: list[dict[str, Any]] = []
        for item in positions:
            if not isinstance(item, dict):
                continue
            rows.append(
                {
                    "symbol": item.get("symbol") or item.get("display_symbol"),
                    "weight": item.get("weight") or item.get("base_market_value") or item.get("market_value") or 0.0,
                    "instrument_id": item.get("instrument_id"),
                    "display_symbol": item.get("display_symbol"),
                    "sec_type": item.get("sec_type"),
                    "currency": item.get("currency"),
                    "exchange": item.get("exchange"),
                    "primary_exchange": item.get("primary_exchange"),
                    "provider": item.get("provider"),
                    "provider_id": item.get("provider_id"),
                }
            )
        return cls._normalize_research_synthetic_positions(rows, warnings=[])

    @staticmethod
    def _strategy_lab_active_result(
        context: CopilotContextBundle,
        requested_kind: Any,
    ) -> tuple[str, dict[str, Any]]:
        valid_kinds = ("imported_result", "composition", "compare_result")
        normalized_kind = str(requested_kind or "auto").strip()
        if normalized_kind in valid_kinds:
            result = context.tool_state.get(normalized_kind)
            if isinstance(result, dict):
                return normalized_kind, result
            raise ValueError(f"Strategy Lab context is missing `{normalized_kind}`.")
        for result_kind in ("composition", "imported_result", "compare_result"):
            result = context.tool_state.get(result_kind)
            if isinstance(result, dict):
                return result_kind, result
        raise ValueError("Strategy Lab context is missing an active imported, composition, or comparison result.")

    @staticmethod
    def _temporary_portfolio_input_schema() -> dict[str, Any]:
        """Strict entity-addressable input shared by the read-only Risk tools."""
        return {
            "type": ["object", "null"],
            "description": (
                "Optional temporary long-only portfolio used when no Gamma snapshot is loaded. "
                "It is session-ephemeral research state and never saves, rebalances, or trades."
            ),
            "properties": {
                "portfolio_label": {
                    "type": ["string", "null"],
                    "description": "Optional label for the temporary portfolio.",
                },
                "benchmark_symbol": {
                    "type": ["string", "null"],
                    "description": "Benchmark ticker. Defaults to SPY.",
                },
                "lookback_days": {
                    "type": ["integer", "null"],
                    "description": "Historical lookback in days, bounded to 20-2520.",
                },
                "min_observations": {
                    "type": ["integer", "null"],
                    "description": "Minimum aligned observations, bounded to 2-2520.",
                },
                "legs": {
                    "type": "array",
                    "description": "Exact temporary portfolio legs and user-specified non-negative weights.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "symbol": {"type": "string"},
                            "weight": {"type": "number"},
                            "sec_type": {"type": ["string", "null"]},
                            "currency": {"type": ["string", "null"]},
                            "exchange": {"type": ["string", "null"]},
                        },
                        "required": ["symbol", "weight", "sec_type", "currency", "exchange"],
                        "additionalProperties": False,
                    },
                },
            },
            "required": [
                "portfolio_label",
                "benchmark_symbol",
                "lookback_days",
                "min_observations",
                "legs",
            ],
            "additionalProperties": False,
        }

    @classmethod
    def _normalize_hypothetical_portfolio_arguments(cls, arguments: dict[str, Any]) -> dict[str, Any]:
        raw_legs = arguments.get("legs")
        if not isinstance(raw_legs, list):
            raw_legs = []
        warnings: list[str] = []
        legs: list[dict[str, Any]] = []
        for item in raw_legs[:25]:
            if not isinstance(item, dict):
                continue
            symbol = str(item.get("symbol") or "").strip().upper()
            if not symbol:
                continue
            weight = cls._bounded_optional_float(
                item.get("weight"),
                minimum=0.0,
                maximum=100.0,
                field_name=f"legs.{symbol}.weight",
                warnings=warnings,
            )
            if weight is None or weight <= 0:
                continue
            legs.append(
                {
                    "symbol": symbol,
                    "weight": weight,
                    "sec_type": cls._optional_clean_string(item.get("sec_type")),
                    "currency": cls._optional_clean_string(item.get("currency")),
                    "exchange": cls._optional_clean_string(item.get("exchange")),
                }
            )
        if len(raw_legs) > 25:
            warnings.append("Hypothetical portfolio legs were truncated to the first 25 entries.")
        if not legs:
            raise ValueError("Hypothetical portfolio comparison requires at least one positive-weight leg.")
        weight_sum = sum(float(item["weight"]) for item in legs)
        if weight_sum <= 0:
            raise ValueError("Hypothetical portfolio comparison requires positive total weight.")
        normalized_legs = [
            {
                **item,
                "weight": float(item["weight"]) / weight_sum,
            }
            for item in legs
        ]
        lookback_days = cls._bounded_int(
            arguments.get("lookback_days"),
            default=252,
            minimum=20,
            maximum=MAX_RISK_LOOKBACK_DAYS,
            field_name="lookback_days",
            warnings=warnings,
        )
        min_observations = cls._bounded_int(
            arguments.get("min_observations"),
            default=5,
            minimum=2,
            maximum=MAX_RISK_LOOKBACK_DAYS,
            field_name="min_observations",
            warnings=warnings,
        )
        include_risk_analysis = arguments.get("include_risk_analysis")
        include_risk_analysis = False if include_risk_analysis is None else bool(include_risk_analysis)
        benchmark_symbol = str(arguments.get("benchmark_symbol") or "SPY").strip().upper() or "SPY"
        portfolio_label = str(arguments.get("portfolio_label") or "").strip()
        if not portfolio_label:
            portfolio_label = "Hypothetical " + "/".join(item["symbol"] for item in normalized_legs[:4])
        return {
            "portfolio_label": portfolio_label[:128],
            "benchmark_symbol": benchmark_symbol[:24],
            "lookback_days": lookback_days,
            "min_observations": min_observations,
            "include_risk_analysis": include_risk_analysis,
            "legs": normalized_legs,
            "warnings": warnings,
        }

    @classmethod
    def _normalize_strategy_lab_portfolio_arguments(
        cls,
        arguments: dict[str, Any],
    ) -> dict[str, Any]:
        raw_legs = arguments.get("legs")
        if not isinstance(raw_legs, list) or not raw_legs:
            raise ValueError("Strategy Lab portfolio backtest requires at least one exact signed leg.")
        if len(raw_legs) > 25:
            raise ValueError("Strategy Lab portfolio backtest supports at most 25 exact signed legs.")
        allowed_asset_classes = {"equity", "etf", "commodity", "crypto"}
        legs: list[dict[str, Any]] = []
        for index, item in enumerate(raw_legs, start=1):
            if not isinstance(item, dict):
                raise ValueError(f"Strategy Lab leg {index} must be an object.")
            identifier = str(item.get("identifier") or "").strip().upper()
            if not identifier:
                raise ValueError(f"Strategy Lab leg {index} requires an exact identifier.")
            asset_class = str(item.get("asset_class") or "").strip().lower()
            if asset_class not in allowed_asset_classes:
                raise ValueError(
                    f"Strategy Lab leg {identifier} has unsupported asset_class `{asset_class or 'missing'}`."
                )
            try:
                weight = float(item.get("weight"))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Strategy Lab leg {identifier} requires a finite non-zero weight.") from exc
            if not math.isfinite(weight) or weight == 0:
                raise ValueError(f"Strategy Lab leg {identifier} requires a finite non-zero weight.")
            label = str(item.get("label") or "").strip() or (
                f"Long {identifier}" if weight > 0 else f"Short {identifier}"
            )
            legs.append(
                {
                    "label": label[:128],
                    "asset_class": asset_class,
                    "identifier": identifier[:64],
                    "weight": weight,
                }
            )
        lookback_raw = 756 if arguments.get("lookback_days") is None else arguments.get("lookback_days")
        min_observations_raw = 5 if arguments.get("min_observations") is None else arguments.get("min_observations")
        try:
            lookback_days = int(lookback_raw)
            min_observations = int(min_observations_raw)
        except (TypeError, ValueError) as exc:
            raise ValueError("Strategy Lab lookback_days and min_observations must be integers.") from exc
        if not 20 <= lookback_days <= MAX_RISK_LOOKBACK_DAYS:
            raise ValueError(f"Strategy Lab lookback_days must be between 20 and {MAX_RISK_LOOKBACK_DAYS}.")
        if not 2 <= min_observations <= min(lookback_days, MAX_RISK_LOOKBACK_DAYS):
            raise ValueError("Strategy Lab min_observations must be at least 2 and no greater than lookback_days.")
        benchmark_symbol = str(arguments.get("benchmark_symbol") or "SPY").strip().upper() or "SPY"
        name = str(arguments.get("name") or "").strip()
        if not name:
            name = "Temporary " + "/".join(leg["identifier"] for leg in legs[:4])
        return {
            "name": name[:128],
            "benchmark_symbol": benchmark_symbol[:64],
            "lookback_days": lookback_days,
            "min_observations": min_observations,
            "legs": legs,
            "warnings": [],
        }

    @classmethod
    def _default_strategy_lab_portfolio_arguments(
        cls,
        context: CopilotContextBundle,
    ) -> dict[str, Any] | None:
        """Parse only explicit signed percentage legs for the deterministic fallback.

        General natural-language translation remains the provider's job. The
        fallback refuses incomplete books instead of inventing weights or symbols.
        """
        prompt = str(context.tool_state.get("prompt") or context.summary_data.get("prompt") or "")
        legs: list[dict[str, Any]] = []
        occupied: list[tuple[int, int]] = []
        patterns = (
            re.compile(
                r"\b(\d+(?:\.\d+)?)\s*%\s*(long|short)\s+([A-Z]{1,8}(?:\.[A-Z])?)\b",
                flags=re.IGNORECASE,
            ),
            re.compile(
                r"\b(long|short)\s+([A-Z]{1,8}(?:\.[A-Z])?)(?:\s+(?:at|with))?\s+(\d+(?:\.\d+)?)\s*%",
                flags=re.IGNORECASE,
            ),
            re.compile(
                r"\b([A-Z]{1,8}(?:\.[A-Z])?)\s*([+-])\s*(\d+(?:\.\d+)?)\s*%",
                flags=re.IGNORECASE,
            ),
        )
        matches: list[tuple[int, int, str, str, float]] = []
        for pattern_index, pattern in enumerate(patterns):
            for match in pattern.finditer(prompt):
                if any(match.start() < end and match.end() > start for start, end in occupied):
                    continue
                if pattern_index == 0:
                    percentage, side, identifier = match.group(1), match.group(2), match.group(3)
                elif pattern_index == 1:
                    side, identifier, percentage = match.group(1), match.group(2), match.group(3)
                else:
                    identifier, sign, percentage = match.group(1), match.group(2), match.group(3)
                    side = "long" if sign == "+" else "short"
                occupied.append((match.start(), match.end()))
                matches.append((match.start(), match.end(), side.lower(), identifier.upper(), float(percentage)))
        for _, _, side, identifier, percentage in sorted(matches):
            if percentage <= 0:
                continue
            weight = percentage / 100.0
            if side == "short":
                weight = -weight
            legs.append(
                {
                    "label": f"{side.title()} {identifier}",
                    "asset_class": "etf",
                    "identifier": identifier,
                    "weight": weight,
                }
            )
        if not legs:
            return None
        benchmark_match = re.search(
            r"\b(?:vs\.?|versus|against|relative\s+to)\s+([A-Z]{1,8}(?:\.[A-Z])?)\b",
            prompt,
            flags=re.IGNORECASE,
        )
        benchmark_symbol = benchmark_match.group(1).upper() if benchmark_match else "SPY"
        lookback_days = 756
        years_match = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:years?|yrs?)\b", prompt, flags=re.IGNORECASE)
        days_match = re.search(r"\b(\d+)\s*(?:trading\s+)?days?\b", prompt, flags=re.IGNORECASE)
        if years_match:
            lookback_days = int(round(float(years_match.group(1)) * 252))
        elif days_match:
            lookback_days = int(days_match.group(1))
        min_match = re.search(
            r"\b(?:minimum|min(?:imum)?\s+overlap(?:\s+of)?|at\s+least)\s+(\d+)\s*(?:observations?|obs)?\b",
            prompt,
            flags=re.IGNORECASE,
        )
        min_observations = int(min_match.group(1)) if min_match else 5
        return {
            "name": "Temporary " + "/".join(leg["identifier"] for leg in legs[:4]),
            "benchmark_symbol": benchmark_symbol,
            "lookback_days": lookback_days,
            "min_observations": min_observations,
            "legs": legs,
        }

    @classmethod
    def _default_hypothetical_portfolio_arguments(
        cls,
        context: CopilotContextBundle,
    ) -> dict[str, Any] | None:
        prompt = str(context.summary_data.get("prompt") or context.tool_state.get("prompt") or "")
        tickers = [
            match.upper()
            for match in re.findall(r"\b[A-Z]{1,5}(?:\.[A-Z])?\b", prompt)
            if match.lower() not in {"cpi", "fed", "oil", "rate", "rates", "var"}
        ]
        if not tickers:
            return None
        benchmark_symbol = "SPY"
        benchmark_match = re.search(
            r"\b(?:to|vs\.?|versus|against|relative to)\s+([A-Z]{1,5}(?:\.[A-Z])?)\b",
            prompt,
        )
        if benchmark_match:
            benchmark_symbol = benchmark_match.group(1).upper()
        elif len(tickers) > 2:
            benchmark_symbol = tickers[-1]
        leg_symbols = [ticker for ticker in tickers if ticker != benchmark_symbol]
        if not leg_symbols:
            return None
        weights = cls._extract_ratio_weights(prompt, len(leg_symbols))
        if weights is None:
            weights = cls._extract_labeled_weights(prompt, leg_symbols)
        if weights is None:
            weights = [1.0 / len(leg_symbols)] * len(leg_symbols)
        include_risk_analysis = any(
            term in prompt.lower()
            for term in (
                "risk",
                "var",
                "volatility",
                "vol ",
                "drawdown",
                "contribution",
                "stress",
                "shock",
            )
        )
        return {
            "portfolio_label": "Hypothetical " + "/".join(leg_symbols[:4]),
            "benchmark_symbol": benchmark_symbol,
            "lookback_days": 252,
            "min_observations": 5,
            "include_risk_analysis": include_risk_analysis,
            "legs": [
                {
                    "symbol": symbol,
                    "weight": weights[index],
                    "sec_type": None,
                    "currency": None,
                    "exchange": None,
                }
                for index, symbol in enumerate(leg_symbols)
            ],
        }

    @classmethod
    def _default_temporary_portfolio_arguments(
        cls,
        context: CopilotContextBundle,
    ) -> dict[str, Any] | None:
        default = cls._default_hypothetical_portfolio_arguments(context)
        if default is None:
            return None
        return {
            "portfolio_label": default["portfolio_label"],
            "benchmark_symbol": default["benchmark_symbol"],
            "lookback_days": default["lookback_days"],
            "min_observations": default["min_observations"],
            "legs": list(default["legs"]),
        }

    @classmethod
    def _default_options_strategy_arguments(
        cls,
        context: CopilotContextBundle,
    ) -> dict[str, Any] | None:
        """Deterministic fallback for explicit canonical option-leg phrasing.

        Capable providers remain responsible for general natural-language to
        strict-schema translation. The fallback accepts only unambiguous
        `long|short [call|put] YYYY-MM-DD strike [call|put]` legs and otherwise
        stops for more precise input instead of inventing contracts.
        """
        prompt = str(context.tool_state.get("prompt") or context.summary_data.get("prompt") or "")
        # El símbolo llega del plan (ticker explícito del prompt) o del contexto de Opciones
        # adjunto. Antes de 2026-10-19 aquí siempre llegaba SPY por defecto, así que la búsqueda de
        # palabras en mayúsculas nunca se ejecutaba; no se reactiva para no adivinar subyacentes.
        symbol = str(context.summary_data.get("target_symbol") or "").strip().upper()
        leg_pattern = re.compile(
            r"(?:(\d+)\s*x?\s+)?\b(long|short)\s+"
            r"(?:(call|put)\s+)?(\d{4}-?\d{2}-?\d{2})\s+"
            r"(\d+(?:\.\d+)?)\s*(call|put)?\b",
            flags=re.IGNORECASE,
        )
        legs: list[dict[str, Any]] = []
        for match in leg_pattern.finditer(prompt):
            option_type = str(match.group(3) or match.group(6) or "").lower()
            if option_type not in {"call", "put"}:
                continue
            legs.append(
                {
                    "side": match.group(2).lower(),
                    "option_type": option_type,
                    "expiry": match.group(4),
                    "strike": float(match.group(5)),
                    "quantity": int(match.group(1) or 1),
                }
            )
        if not symbol or not legs:
            return None
        contracts_match = re.search(r"\b(\d+)\s+(?:contracts?|structures?)\b", prompt, flags=re.IGNORECASE)
        contracts = int(contracts_match.group(1)) if contracts_match else 1
        return {
            "symbol": symbol,
            "name": f"{symbol} temporary option set",
            "contracts": max(1, min(100, contracts)),
            "depth_preset": "compact",
            "market_data_mode": None,
            "legs": legs[:8],
        }

    @staticmethod
    def _extract_ratio_weights(prompt: str, expected_count: int) -> list[float] | None:
        for match in re.finditer(r"\b\d{1,3}(?:\s*/\s*\d{1,3})+\b", prompt):
            parts = [float(item) for item in re.findall(r"\d{1,3}", match.group(0))]
            if len(parts) == expected_count and sum(parts) > 0:
                return [value / sum(parts) for value in parts]
        return None

    @staticmethod
    def _extract_labeled_weights(prompt: str, symbols: list[str]) -> list[float] | None:
        """Read `60% AAPL / 40% TLT` and `AAPL 60%, TLT 40%` without reordering legs."""
        captured: dict[str, float] = {}
        for symbol in symbols:
            escaped = re.escape(symbol)
            patterns = (
                rf"(?<![\w.])(\d{{1,3}}(?:\.\d+)?)\s*%\s*(?:in\s+)?{escaped}(?![\w.])",
                rf"(?<![\w.]){escaped}(?![\w.])\s*(?:at|=|:)?\s*(\d{{1,3}}(?:\.\d+)?)\s*%",
            )
            for pattern in patterns:
                match = re.search(pattern, prompt, flags=re.IGNORECASE)
                if match:
                    captured[symbol] = float(match.group(1))
                    break
        if len(captured) != len(symbols):
            return None
        total = sum(captured.values())
        if total <= 0:
            return None
        return [captured[symbol] / total for symbol in symbols]

    @classmethod
    def _extract_risk_scenario_arguments(cls, prompt: str) -> dict[str, Any]:
        normalized = (
            str(prompt or "")
            .replace("\u2212", "-")
            .replace("\u2013", "-")
            .replace("\u2014", "-")
            .strip()
        )
        lower = normalized.lower()
        rate_match = re.search(
            r"([+-]?\d+(?:\.\d+)?)\s*(?:bps?|basis\s+points?)\b",
            lower,
        )
        rate_shift_bps = float(rate_match.group(1)) if rate_match else None

        equity_shock_pct = None
        equity_patterns = (
            r"([+-]?\d+(?:\.\d+)?)\s*%\s*(?:broad\s+)?(?:equity|stock|market)\s*(?:shock|drawdown|selloff)",
            r"(?:equity|stock|market)\s*(?:shock|drawdown|selloff)(?:\s+of|\s+by|\s+at|\s*=)?\s*([+-]?\d+(?:\.\d+)?)\s*%",
        )
        for pattern in equity_patterns:
            match = re.search(pattern, lower)
            if match:
                equity_shock_pct = float(match.group(1)) / 100.0
                break

        duration_proxy_years = None
        duration_match = re.search(
            r"(\d+(?:\.\d+)?)\s*(?:year|yr)s?\s+(?:duration|duration\s+proxy)",
            lower,
        )
        if duration_match:
            duration_proxy_years = float(duration_match.group(1))

        symbol_shocks: list[dict[str, Any]] = []
        shock_patterns = (
            r"\b([A-Z]{1,6}(?:\.[A-Z])?)\s+shock(?:\s+of|\s+by|\s+at|\s*=)?\s*([+-]?\d+(?:\.\d+)?)\s*%",
            r"\bshock\s+([A-Z]{1,6}(?:\.[A-Z])?)(?:\s+by|\s+at|\s*=)?\s*([+-]?\d+(?:\.\d+)?)\s*%",
        )
        seen_symbols: set[str] = set()
        for pattern in shock_patterns:
            for match in re.finditer(pattern, normalized):
                symbol = match.group(1).upper()
                if symbol in seen_symbols:
                    continue
                seen_symbols.add(symbol)
                symbol_shocks.append(
                    {"symbol": symbol, "price_shock_pct": float(match.group(2)) / 100.0}
                )

        has_rate_shock = rate_shift_bps is not None or bool(
            re.search(r"\b(?:rate|rates|yield|yields)\b", lower)
        )
        if has_rate_shock and rate_shift_bps is None:
            rate_shift_bps = 100.0

        if rate_shift_bps is not None:
            scenario_type = "rate_shock"
            scenario_label = f"rate_shock_{rate_shift_bps:+g}bps"
        elif equity_shock_pct is not None:
            scenario_type = "equity_drawdown"
            scenario_label = f"equity_shock_{equity_shock_pct * 100:+g}pct"
        elif symbol_shocks:
            scenario_type = "custom"
            scenario_label = "custom_symbol_shocks"
        else:
            scenario_type = "baseline"
            scenario_label = "baseline_risk"
        return {
            "scenario_label": scenario_label,
            "scenario_type": scenario_type,
            "rate_shift_bps": rate_shift_bps,
            "equity_shock_pct": equity_shock_pct,
            "duration_proxy_years": duration_proxy_years,
            "symbol_shocks": symbol_shocks,
        }

    @staticmethod
    def _bounded_int(
        value: Any,
        *,
        default: int,
        minimum: int,
        maximum: int,
        field_name: str,
        warnings: list[str],
    ) -> int:
        if value is None:
            return default
        try:
            numeric = int(value)
        except (TypeError, ValueError):
            warnings.append(f"Ignored non-integer {field_name}; using {default}.")
            return default
        if numeric < minimum:
            warnings.append(f"{field_name} was clipped to {minimum}.")
            return minimum
        if numeric > maximum:
            warnings.append(f"{field_name} was clipped to {maximum}.")
            return maximum
        return numeric

    @staticmethod
    def _optional_clean_string(value: Any) -> str | None:
        text = str(value or "").strip()
        return text.upper() if text else None

    @staticmethod
    def _optional_clean_string_preserve_case(value: Any) -> str | None:
        text = str(value or "").strip()
        return text if text else None

    @classmethod
    def _research_scope_analysis_operator_summary(
        cls,
        analysis: Any,
        *,
        normalized: dict[str, Any],
        constituent_limit: int = 12,
    ) -> dict[str, Any]:
        perf = analysis.perf
        benchmark = analysis.benchmark_returns
        metrics = cls._return_stream_metrics(perf, benchmark)
        weights = analysis.weights
        weight_values = [float(value) for value in weights.values] if not weights.empty else []
        hhi = sum(value * value for value in weight_values) if weight_values else None
        position_by_id = {
            position.resolved_instrument_id(): position
            for position in (analysis.snapshot.positions if analysis.snapshot is not None else [])
        }

        constituents: list[dict[str, Any]] = []
        ranked_weights = weights.abs().sort_values(ascending=False) if not weights.empty else weights
        for instrument_id, _abs_weight in ranked_weights.iloc[:constituent_limit].items():
            raw_weight = cls._series_get_float(weights, instrument_id)
            position = position_by_id.get(str(instrument_id))
            symbol = position.resolved_display_symbol() if position is not None else str(instrument_id)
            total_return = cls._series_get_float(analysis.constituent_total_returns, instrument_id)
            constituents.append(
                {
                    "symbol": symbol,
                    "instrument_id": str(instrument_id),
                    "weight": raw_weight,
                    "total_return": total_return,
                    "annual_vol": cls._series_get_float(analysis.constituent_annual_vol, instrument_id),
                    "max_drawdown": cls._series_get_float(analysis.constituent_max_drawdown, instrument_id),
                    "weighted_return": (raw_weight * total_return) if raw_weight is not None and total_return is not None else None,
                }
            )

        warnings = dedupe_warnings(analysis.warnings, normalized.get("warnings", []))
        return {
            "method": (
                "Gamma ResearchService scope analysis over normalized daily return history. "
                "This operator action is read-only and does not save, overwrite, rebalance, or trade any research object."
            ),
            "scope": {
                "scope_type": analysis.scope_type.value,
                "primary_symbol": analysis.primary_symbol,
                "benchmark_symbol": analysis.benchmark_symbol,
                "lookback_days": normalized["lookback_days"],
                "synthetic_position_count": len(normalized.get("synthetic_positions", [])),
            },
            "metrics": {
                **metrics,
                "observations_count": int(len(perf)),
            },
            "structure": {
                "total_weight": sum(weight_values) if weight_values else None,
                "top_weight": max(weight_values) if weight_values else None,
                "top5_weight": sum(sorted(weight_values, reverse=True)[:5]) if weight_values else None,
                "concentration_hhi": hhi,
                "effective_positions": (1.0 / hhi) if hhi and hhi > 0 else None,
                "aligned_symbol_count": int(len(weights)),
            },
            "coverage": {
                "available_symbols": list(analysis.available_symbols),
                "missing_symbols": list(analysis.missing_symbols),
                "benchmark_overlap_count": int(analysis.benchmark_overlap_count),
                "benchmark_available": not benchmark.empty,
            },
            "top_constituents": constituents,
            "provenance": {
                "source_provider": analysis.source_provider,
                "history_source_label": analysis.history_source_label,
                "freshness_label": analysis.freshness_label.value,
                "transformation_note": "ResearchService.analyze builds a scope snapshot, normalizes histories, computes weighted returns, and derives benchmark-relative diagnostics.",
            },
            "warnings": warnings,
        }

    @staticmethod
    def _return_stream_metrics(perf: Any, benchmark: Any) -> dict[str, Any]:
        if perf is None or perf.empty:
            return {
                "total_return": None,
                "annual_return": None,
                "annual_vol": None,
                "max_drawdown": None,
                "beta": None,
                "correlation": None,
            }
        clean = perf.dropna()
        if clean.empty:
            return {
                "total_return": None,
                "annual_return": None,
                "annual_vol": None,
                "max_drawdown": None,
                "beta": None,
                "correlation": None,
            }
        total_return = float((1.0 + clean).prod() - 1.0)
        annual_return = None
        if total_return > -1.0:
            annual_return = float((1.0 + total_return) ** (252.0 / max(len(clean), 1)) - 1.0)
        annual_vol = float(clean.std(ddof=1) * math.sqrt(252.0)) if len(clean) > 1 else None
        cumulative = (1.0 + clean).cumprod()
        drawdown = cumulative / cumulative.cummax() - 1.0
        max_dd = float(drawdown.min()) if not drawdown.empty else None
        beta = None
        correlation = None
        if benchmark is not None and not benchmark.empty:
            aligned = clean.align(benchmark.dropna(), join="inner")
            if len(aligned[0]) > 1:
                variance = float(aligned[1].var())
                if variance > 0:
                    beta = float(aligned[0].cov(aligned[1]) / variance)
                correlation_value = aligned[0].corr(aligned[1])
                if correlation_value == correlation_value:
                    correlation = float(correlation_value)
        return {
            "total_return": total_return,
            "annual_return": annual_return,
            "annual_vol": annual_vol,
            "max_drawdown": max_dd,
            "beta": beta,
            "correlation": correlation,
        }

    @classmethod
    def _hypothetical_portfolio_comparison_summary(
        cls,
        *,
        normalized: dict[str, Any],
        analysis: Any,
        comparison: Any,
    ) -> dict[str, Any]:
        row = comparison.comparison
        warnings = dedupe_warnings(
            normalized.get("warnings", []),
            analysis.warnings,
            comparison.warnings,
            [
                "Hypothetical portfolio comparison is read-only research; Gamma does not rebalance or modify broker portfolios.",
            ],
        )
        if row.aligned_observation_count < int(normalized["min_observations"]):
            warnings = dedupe_warnings(
                warnings,
                [
                    (
                        f"Aligned observations ({row.aligned_observation_count}) are below the requested "
                        f"minimum ({normalized['min_observations']}); treat comparison metrics as thin-window diagnostics."
                    )
                ],
            )
        return {
            "portfolio_label": normalized["portfolio_label"],
            "benchmark_symbol": normalized["benchmark_symbol"],
            "lookback_days": normalized["lookback_days"],
            "min_observations": normalized["min_observations"],
            "legs": list(normalized["legs"]),
            "coverage": {
                "left_observation_count": row.left_observation_count,
                "right_observation_count": row.right_observation_count,
                "aligned_observation_count": row.aligned_observation_count,
                "overlap_start": row.overlap_start,
                "overlap_end": row.overlap_end,
                "missing_symbols": list(getattr(analysis, "missing_symbols", []) or []),
                "available_symbols": list(getattr(analysis, "available_symbols", []) or []),
                "benchmark_overlap_count": getattr(analysis, "benchmark_overlap_count", None),
            },
            "left": {
                "label": row.left.label,
                "object_type": row.left.object_type,
                "metrics": cls._metrics_to_dict(row.left.metrics),
            },
            "right": {
                "label": row.right.label,
                "object_type": row.right.object_type,
                "metrics": cls._metrics_to_dict(row.right.metrics),
            },
            "relative": {
                "relative_return": row.relative_return,
                "volatility_difference": row.volatility_difference,
                "max_drawdown_difference": row.max_drawdown_difference,
                "correlation": row.correlation,
                "beta": row.beta,
            },
            "provenance": {
                "source_provider": comparison.source_provider,
                "retrieved_at": comparison.retrieved_at,
                "origin": comparison.origin,
                "transformation_note": comparison.transformation_note,
                "freshness_label": comparison.freshness_label,
                "history_source_label": getattr(analysis, "history_source_label", None),
            },
            "warnings": warnings,
        }

    def _hypothetical_portfolio_risk_handoff(
        self,
        normalized: dict[str, Any],
    ) -> tuple[dict[str, Any], CopilotSourceRef | None]:
        if self.risk_service is None:
            return (
                {
                    "status": "skipped",
                    "summary": "Optional Risk handoff was skipped because RiskService is unavailable.",
                    "warnings": ["Risk handoff unavailable: RiskService is not configured."],
                },
                None,
            )
        if self.research_provider is None:
            return (
                {
                    "status": "skipped",
                    "summary": "Optional Risk handoff was skipped because the research data provider is unavailable.",
                    "warnings": ["Risk handoff unavailable: research data provider is not configured."],
                },
                None,
            )
        snapshot = self._hypothetical_portfolio_snapshot(normalized)
        try:
            payload = self.risk_service.compute(
                RiskComputeRequest(
                    snapshot=snapshot,
                    alpha=0.95,
                    lookback_days=int(normalized["lookback_days"]),
                    horizon_days=1,
                    mc_horizon_days=10,
                    mc_simulation_model="Gaussian",
                    mc_num_simulations=1000,
                    beta_window=126,
                    benchmark_symbol=str(normalized["benchmark_symbol"]),
                    base_currency=snapshot.base_currency,
                    include_monte_carlo=False,
                    recommended_min_obs=max(20, min(60, int(normalized["min_observations"]))),
                ),
                data_provider=self.research_provider,
            )
        except Exception as exc:
            return (
                {
                    "status": "failed",
                    "summary": f"Optional Risk handoff failed: {exc.__class__.__name__}.",
                    "warnings": [f"Risk handoff failed: {exc.__class__.__name__}: {exc}"],
                },
                None,
            )

        summary = self._risk_compute_summary(payload, scenario_label="hypothetical_portfolio_risk")
        warnings = dedupe_warnings(
            summary.get("warnings", []),
            [
                "Risk handoff used a temporary fixed-notional hypothetical snapshot; no broker portfolio or saved research object was modified.",
                "Monte Carlo diagnostics are disabled for the optional hypothetical Risk handoff to keep the operator run bounded.",
            ],
        )
        source = CopilotSourceRef(
            source_id="risk.hypothetical_portfolio.operator_handoff",
            label="Hypothetical portfolio Risk handoff",
            kind="analytics",
            provider="gamma",
            origin="gamma.risk.compute",
            description="Read-only Risk analytics computed from a temporary hypothetical portfolio snapshot.",
            retrieved_at=snapshot.timestamp,
        )
        return (
            {
                "status": "completed",
                "summary": "Computed read-only Risk analytics from the temporary hypothetical portfolio snapshot.",
                "snapshot": {
                    "notional_value": snapshot.net_liquidation,
                    "base_currency": snapshot.base_currency,
                    "position_count": len(snapshot.positions),
                },
                "metrics": summary.get("metrics", {}),
                "top_contributions": list(summary.get("top_contributions", []) or [])[:10],
                "excluded_assets": dict(summary.get("excluded_assets") or {}),
                "frontier_points": list(summary.get("frontier_points", []) or []),
                "warnings": warnings,
            },
            source,
        )

    @staticmethod
    def _hypothetical_portfolio_snapshot(normalized: dict[str, Any]) -> PortfolioSnapshot:
        notional_value = 1_000_000.0
        positions: list[PositionItem] = []
        for leg in list(normalized.get("legs") or []):
            weight = float(leg.get("weight") or 0.0)
            market_value = notional_value * weight
            market_price = 100.0
            positions.append(
                PositionItem(
                    symbol=str(leg.get("symbol") or "").strip().upper(),
                    sec_type=str(leg.get("sec_type") or "STK"),
                    currency=str(leg.get("currency") or "USD"),
                    quantity=market_value / market_price,
                    avg_cost=market_price,
                    market_price=market_price,
                    market_value=market_value,
                    unrealized_pnl=0.0,
                    weight=weight,
                    base_market_value=market_value,
                    fx_rate=1.0,
                    display_symbol=str(leg.get("symbol") or "").strip().upper(),
                    exchange=leg.get("exchange") or "SMART",
                    provider="gamma_hypothetical",
                    provider_id=str(leg.get("symbol") or "").strip().upper(),
                )
            )
        return PortfolioSnapshot(
            timestamp=now_utc(),
            base_currency="USD",
            account_summary={
                "source": "temporary_hypothetical_research_snapshot",
                "mutation_behavior": "read_only_ephemeral",
            },
            positions=positions,
            total_market_value=notional_value,
            total_cash=0.0,
            net_liquidation=notional_value,
            warnings=[
                "Temporary hypothetical Risk handoff snapshot; not a broker account, saved portfolio, or rebalance instruction."
            ],
        )

    @staticmethod
    def _metrics_to_dict(metrics: Any) -> dict[str, Any]:
        if hasattr(metrics, "__dict__"):
            return {
                key: value
                for key, value in metrics.__dict__.items()
                if value is not None
            }
        return {}

    @classmethod
    def _strategy_lab_operator_summary(
        cls,
        result_kind: str,
        result: dict[str, Any],
    ) -> dict[str, Any]:
        metrics = result.get("metrics") if isinstance(result.get("metrics"), dict) else {}
        warnings = dedupe_warnings(
            result.get("warnings", []),
            [
                "Strategy Lab operator actions are read-only research summaries; Gamma does not execute strategy code.",
                "Raw uploaded CSV rows are not persisted by default, so this action uses the active normalized Strategy Lab result.",
            ],
        )
        if result_kind == "compare_result":
            return cls._strategy_lab_compare_summary(result, warnings)

        returns_points = cls._list_or_empty(result.get("returns_points") or result.get("return_points"))
        benchmark_points = cls._list_or_empty(result.get("benchmark_points"))
        rolling_points = cls._list_or_empty(result.get("rolling_points"))
        monthly_returns = cls._list_or_empty(result.get("monthly_returns"))
        annual_returns = cls._list_or_empty(result.get("annual_returns"))
        output: dict[str, Any] = {
            "result_kind": result_kind,
            "name": result.get("name") or result.get("label") or "Strategy Lab result",
            "value_kind": result.get("value_kind"),
            "benchmark": {
                "column": result.get("benchmark_column"),
                "value_kind": result.get("benchmark_value_kind"),
                "points": len(benchmark_points),
                "available": bool(benchmark_points),
            },
            "metrics": cls._select_metric_fields(
                metrics,
                (
                    "total_return",
                    "annual_return",
                    "annualized_return",
                    "annual_volatility",
                    "annualized_volatility",
                    "sharpe_ratio",
                    "sortino_ratio",
                    "max_drawdown",
                    "max_drawdown_duration",
                    "observation_count",
                    "frequency",
                    "periods_per_year",
                    "benchmark_beta",
                    "benchmark_correlation",
                    "upside_capture",
                    "downside_capture",
                ),
            ),
            "coverage": {
                "return_points": len(returns_points),
                "benchmark_points": len(benchmark_points),
                "rolling_points": len(rolling_points),
                "monthly_periods": len(monthly_returns),
                "annual_periods": len(annual_returns),
            },
            "period_returns": {
                "latest_month": cls._last_period_return(monthly_returns),
                "latest_year": cls._last_period_return(annual_returns),
                "best_year": cls._best_period_return(annual_returns, highest=True),
                "worst_year": cls._best_period_return(annual_returns, highest=False),
            },
            "provenance": cls._strategy_lab_provenance(result),
            "warnings": warnings,
        }
        if isinstance(result.get("leg_contributions"), dict):
            output["leg_contributions"] = dict(result.get("leg_contributions") or {})
        if isinstance(result.get("lenses"), list):
            output["lens_count"] = len(result.get("lenses") or [])
        if isinstance(result.get("overlays"), list):
            output["overlay_count"] = len(result.get("overlays") or [])
        return output

    @classmethod
    def _strategy_lab_compare_summary(
        cls,
        result: dict[str, Any],
        warnings: list[str],
    ) -> dict[str, Any]:
        comparison = result.get("comparison") if isinstance(result.get("comparison"), dict) else result
        left = comparison.get("left") if isinstance(comparison.get("left"), dict) else {}
        right = comparison.get("right") if isinstance(comparison.get("right"), dict) else {}
        return {
            "result_kind": "compare_result",
            "name": result.get("name") or "Strategy Lab comparison",
            "left": cls._strategy_lab_comparison_leg_summary(left),
            "right": cls._strategy_lab_comparison_leg_summary(right),
            "relative": cls._select_metric_fields(
                comparison,
                (
                    "relative_return",
                    "volatility_gap",
                    "max_drawdown_gap",
                    "rolling_correlation",
                    "rolling_beta",
                    "overlap_count",
                ),
            ),
            "provenance": cls._strategy_lab_provenance(result),
            "warnings": warnings,
        }

    @classmethod
    def _strategy_lab_comparison_leg_summary(cls, leg: dict[str, Any]) -> dict[str, Any]:
        metrics = leg.get("metrics") if isinstance(leg.get("metrics"), dict) else {}
        return {
            "label": leg.get("label"),
            "object_type": leg.get("object_type"),
            "metrics": cls._select_metric_fields(
                metrics,
                (
                    "total_return",
                    "annual_return",
                    "annual_volatility",
                    "sharpe_ratio",
                    "max_drawdown",
                    "observation_count",
                    "frequency",
                ),
            ),
        }

    @staticmethod
    def _strategy_lab_provenance(result: dict[str, Any]) -> dict[str, Any]:
        return {
            "source_provider": result.get("source_provider"),
            "retrieved_at": result.get("retrieved_at"),
            "origin": result.get("origin"),
            "transformation_note": result.get("transformation_note"),
            "freshness_label": result.get("freshness_label"),
        }

    @staticmethod
    def _select_metric_fields(metrics: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
        return {
            key: metrics.get(key)
            for key in keys
            if key in metrics and metrics.get(key) is not None
        }

    @staticmethod
    def _list_or_empty(value: Any) -> list[Any]:
        return value if isinstance(value, list) else []

    @classmethod
    def _last_period_return(cls, periods: list[Any]) -> dict[str, Any] | None:
        rows = [item for item in periods if isinstance(item, dict)]
        return rows[-1] if rows else None

    @classmethod
    def _best_period_return(cls, periods: list[Any], *, highest: bool) -> dict[str, Any] | None:
        rows = [
            item
            for item in periods
            if isinstance(item, dict) and cls._optional_float(item.get("value")) is not None
        ]
        if not rows:
            return None
        return max(rows, key=lambda item: cls._optional_float(item.get("value")) or 0.0) if highest else min(
            rows,
            key=lambda item: cls._optional_float(item.get("value")) or 0.0,
        )

    @staticmethod
    def _risk_result_from_bundle(context: CopilotContextBundle) -> dict[str, Any]:
        risk = context.tool_state.get("result")
        if not isinstance(risk, dict):
            raise ValueError("Risk context is missing the active risk result.")
        return risk

    @staticmethod
    def _risk_compute_summary(
        payload: Any,
        *,
        scenario_label: str,
        shock_spec: dict[str, Any] | None = None,
        shock_warnings: list[str] | None = None,
    ) -> dict[str, Any]:
        results = payload.results
        shock_spec = shock_spec or CopilotService._default_risk_shock_spec()
        shock_proxy = CopilotService._risk_shock_proxy_impact(payload.snapshot, shock_spec)
        warnings = dedupe_warnings(list(results.warnings), shock_warnings or [], shock_proxy.get("warnings", []))
        top_contributions = []
        contribution_symbols = list(payload.returns_df.columns)
        if not payload.contributions.empty:
            contribution_symbols.sort(
                key=lambda symbol: abs(float(payload.contributions.get(symbol, 0.0) or 0.0)),
                reverse=True,
            )
        for symbol in contribution_symbols[:10]:
            top_contributions.append(
                {
                    "symbol": str(symbol),
                    "weight": CopilotService._series_get_float(payload.weights, symbol),
                    "variance_contribution_pct": CopilotService._series_get_float(payload.contributions, symbol),
                    "marginal_contribution_to_risk": CopilotService._series_get_float(
                        payload.marginal_contribution_to_risk,
                        symbol,
                    ),
                    "component_var": CopilotService._series_get_float(payload.component_var, symbol),
                }
            )
        return {
            "scenario_label": scenario_label,
            "scenario_type": shock_spec["scenario_type"],
            "method": (
                "Current snapshot risk baseline plus a transparent bounded shock proxy. "
                "VaR, contribution, beta, and frontier metrics come from Gamma's existing historical risk engine; "
                "shock_proxy is a read-only position-level estimate, not a full curve or factor repricing model."
            ),
            "shock_parameters": {
                "scenario_type": shock_spec["scenario_type"],
                "rate_shift_bps": shock_spec["rate_shift_bps"],
                "equity_shock_pct": shock_spec["equity_shock_pct"],
                "duration_proxy_years": shock_spec["duration_proxy_years"],
                "symbol_shocks": list(shock_spec["symbol_shocks"]),
                "bounds": {
                    "rate_shift_bps": [-300.0, 300.0],
                    "equity_shock_pct": [-0.8, 0.8],
                    "duration_proxy_years": [0.0, 30.0],
                    "symbol_price_shock_pct": [-0.95, 5.0],
                },
            },
            "shock_proxy": shock_proxy,
            "metrics": {
                "portfolio_value": results.portfolio_value,
                "historical_var": results.historical_var,
                "historical_cvar": results.historical_cvar,
                "parametric_var": results.parametric_var,
                "daily_vol": results.daily_vol,
                "annual_vol": results.annual_vol,
                "max_drawdown": results.max_drawdown,
                "beta": results.beta,
                "correlation": results.correlation,
                "risk_coverage_ratio": results.risk_coverage_ratio,
                "covered_risk_basis_value": results.covered_risk_basis_value,
                "risk_basis_value": results.risk_basis_value,
                "monte_carlo_var": results.monte_carlo_var,
                "monte_carlo_cvar": results.monte_carlo_cvar,
                "aligned_obs_count": results.aligned_obs_count,
                "benchmark_overlap_count": results.benchmark_overlap_count,
                "concentration_hhi": results.concentration_hhi,
                "top5_weight": results.top5_weight,
                "effective_bets": results.effective_bets,
            },
            "top_contributions": top_contributions,
            "excluded_assets": dict(results.excluded_assets),
            "frontier_points": [
                {
                    "label": point.label,
                    "kind": point.kind,
                    "annual_return": point.annual_return,
                    "annual_vol": point.annual_vol,
                    "sharpe": point.sharpe,
                }
                for point in payload.frontier_points[:8]
            ],
            "warnings": warnings,
        }

    @staticmethod
    def _default_risk_shock_spec() -> dict[str, Any]:
        return {
            "scenario_type": "baseline",
            "rate_shift_bps": None,
            "equity_shock_pct": None,
            "duration_proxy_years": None,
            "symbol_shocks": [],
        }

    @classmethod
    def _normalize_risk_shock_arguments(
        cls,
        snapshot: PortfolioSnapshot,
        arguments: dict[str, Any],
        *,
        scenario_label: str,
    ) -> tuple[dict[str, Any], list[str]]:
        del snapshot
        warnings: list[str] = []
        allowed = {"baseline", "rate_shock", "equity_drawdown", "commodity_shock", "custom"}
        scenario_type = str(arguments.get("scenario_type") or "").strip().lower()
        if not scenario_type:
            label = scenario_label.lower()
            if "rate" in label or "yield" in label:
                scenario_type = "rate_shock"
            elif "drawdown" in label or "equity" in label:
                scenario_type = "equity_drawdown"
            else:
                scenario_type = "baseline"
        if scenario_type not in allowed:
            warnings.append(f"Unsupported scenario_type `{scenario_type}` was treated as custom.")
            scenario_type = "custom"

        rate_shift_bps = cls._bounded_optional_float(
            arguments.get("rate_shift_bps"),
            minimum=-300.0,
            maximum=300.0,
            field_name="rate_shift_bps",
            warnings=warnings,
        )
        if scenario_type == "rate_shock" and rate_shift_bps is None:
            rate_shift_bps = 100.0

        equity_shock_pct = cls._bounded_optional_float(
            arguments.get("equity_shock_pct"),
            minimum=-0.8,
            maximum=0.8,
            field_name="equity_shock_pct",
            warnings=warnings,
        )
        if scenario_type == "equity_drawdown" and equity_shock_pct is None:
            equity_shock_pct = -0.1

        duration_proxy_years = cls._bounded_optional_float(
            arguments.get("duration_proxy_years"),
            minimum=0.0,
            maximum=30.0,
            field_name="duration_proxy_years",
            warnings=warnings,
        )

        symbol_shocks = []
        raw_symbol_shocks = arguments.get("symbol_shocks")
        if isinstance(raw_symbol_shocks, list):
            for item in raw_symbol_shocks[:25]:
                if not isinstance(item, dict):
                    continue
                symbol = str(item.get("symbol") or "").strip().upper()
                if not symbol:
                    continue
                price_shock_pct = cls._bounded_optional_float(
                    item.get("price_shock_pct"),
                    minimum=-0.95,
                    maximum=5.0,
                    field_name=f"symbol_shocks.{symbol}.price_shock_pct",
                    warnings=warnings,
                )
                if price_shock_pct is None:
                    continue
                symbol_shocks.append({"symbol": symbol, "price_shock_pct": price_shock_pct})
            if len(raw_symbol_shocks) > 25:
                warnings.append("symbol_shocks was truncated to the first 25 entries.")

        return (
            {
                "scenario_type": scenario_type,
                "rate_shift_bps": rate_shift_bps,
                "equity_shock_pct": equity_shock_pct,
                "duration_proxy_years": duration_proxy_years,
                "symbol_shocks": symbol_shocks,
            },
            warnings,
        )

    @staticmethod
    def _bounded_optional_float(
        value: Any,
        *,
        minimum: float,
        maximum: float,
        field_name: str,
        warnings: list[str],
    ) -> float | None:
        if value is None:
            return None
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            warnings.append(f"Ignored non-numeric {field_name}.")
            return None
        if numeric < minimum:
            warnings.append(f"{field_name} was clipped to {minimum}.")
            return minimum
        if numeric > maximum:
            warnings.append(f"{field_name} was clipped to {maximum}.")
            return maximum
        return numeric

    @classmethod
    def _risk_shock_proxy_impact(
        cls,
        snapshot: PortfolioSnapshot,
        shock_spec: dict[str, Any],
    ) -> dict[str, Any]:
        scenario_type = str(shock_spec.get("scenario_type") or "baseline")
        explicit_shocks = {
            str(item.get("symbol") or "").strip().upper(): cls._optional_float(item.get("price_shock_pct"))
            for item in shock_spec.get("symbol_shocks", [])
            if isinstance(item, dict)
        }
        position_impacts: list[dict[str, Any]] = []
        warnings: list[str] = []
        total_pnl = 0.0
        shocked_count = 0
        for position in snapshot.positions:
            value = cls._position_base_value(position)
            if value is None:
                continue
            shock_pct, basis = cls._position_shock_pct(position, shock_spec, explicit_shocks)
            if shock_pct is None:
                continue
            pnl = value * shock_pct
            total_pnl += pnl
            shocked_count += 1
            position_impacts.append(
                {
                    "symbol": position.resolved_display_symbol(),
                    "instrument_id": position.resolved_instrument_id(),
                    "sec_type": position.sec_type,
                    "base_market_value": value,
                    "shock_pct": shock_pct,
                    "estimated_pnl": pnl,
                    "basis": basis,
                }
            )

        portfolio_value = (
            snapshot.net_liquidation
            or snapshot.total_market_value
            or sum(abs(cls._position_base_value(position) or 0.0) for position in snapshot.positions)
            or None
        )
        if scenario_type != "baseline" and shocked_count == 0:
            warnings.append("No positions matched the typed shock proxy; baseline risk metrics are still returned.")
        position_impacts.sort(key=lambda item: abs(float(item["estimated_pnl"])), reverse=True)
        return {
            "applied": shocked_count > 0,
            "method": cls._risk_shock_proxy_method(shock_spec),
            "portfolio_value": portfolio_value,
            "estimated_pnl": total_pnl if shocked_count else None,
            "estimated_return_pct": (total_pnl / portfolio_value) if shocked_count and portfolio_value else None,
            "shocked_position_count": shocked_count,
            "position_impacts": position_impacts[:12],
            "warnings": warnings,
        }

    @staticmethod
    def _position_base_value(position: PositionItem) -> float | None:
        value = position.base_market_value
        if value is None:
            value = position.market_value
        return CopilotService._optional_float(value)

    @classmethod
    def _position_shock_pct(
        cls,
        position: PositionItem,
        shock_spec: dict[str, Any],
        explicit_shocks: dict[str, float | None],
    ) -> tuple[float | None, str | None]:
        symbols = {
            str(position.symbol or "").strip().upper(),
            str(position.display_symbol or "").strip().upper(),
            position.resolved_symbol().upper(),
            position.resolved_display_symbol().upper(),
        }
        for symbol in symbols:
            if symbol in explicit_shocks and explicit_shocks[symbol] is not None:
                return explicit_shocks[symbol], "explicit_symbol_shock"

        scenario_type = str(shock_spec.get("scenario_type") or "baseline")
        if scenario_type == "rate_shock":
            rate_shift_bps = cls._optional_float(shock_spec.get("rate_shift_bps"))
            if rate_shift_bps is None:
                return None, None
            duration = cls._duration_proxy_for_position(position, shock_spec.get("duration_proxy_years"))
            if duration is not None:
                return -duration * (rate_shift_bps / 10000.0), "duration_proxy"
            equity_shock_pct = cls._optional_float(shock_spec.get("equity_shock_pct"))
            if equity_shock_pct is not None and cls._is_equity_like_position(position):
                return equity_shock_pct, "optional_equity_proxy"
            return None, None

        if scenario_type == "equity_drawdown":
            equity_shock_pct = cls._optional_float(shock_spec.get("equity_shock_pct"))
            if equity_shock_pct is not None and cls._is_equity_like_position(position):
                return equity_shock_pct, "equity_drawdown_proxy"
        return None, None

    @staticmethod
    def _duration_proxy_for_position(position: PositionItem, fallback: Any) -> float | None:
        symbol = position.resolved_display_symbol().upper()
        duration_by_symbol = {
            "SHY": 1.9,
            "VGSH": 1.9,
            "IEF": 7.0,
            "VGIT": 5.2,
            "TLT": 16.0,
            "VGLT": 15.0,
            "AGG": 6.0,
            "BND": 6.0,
            "LQD": 8.0,
            "HYG": 3.5,
            "JNK": 3.5,
            "TBT": -16.0,
            "TMV": -24.0,
            "UBT": 16.0,
        }
        if symbol in duration_by_symbol:
            return duration_by_symbol[symbol]
        normalized_sec_type = str(position.sec_type or "").strip().upper()
        fallback_value = CopilotService._optional_float(fallback)
        if normalized_sec_type in {"BOND", "BILL", "NOTE", "FIXED_INCOME"} and fallback_value is not None:
            return fallback_value
        return None

    @staticmethod
    def _is_equity_like_position(position: PositionItem) -> bool:
        return str(position.sec_type or "").strip().upper() in {"STK", "ETF", "FUND"}

    @staticmethod
    def _risk_shock_proxy_method(shock_spec: dict[str, Any]) -> str:
        scenario_type = str(shock_spec.get("scenario_type") or "baseline")
        if scenario_type == "rate_shock":
            return "Parallel-rate proxy: price shock ~= -duration_proxy_years * rate_shift_decimal; explicit symbol shocks override inferred duration proxies."
        if scenario_type == "equity_drawdown":
            return "Equity drawdown proxy: applies bounded equity_shock_pct to equity-like positions; explicit symbol shocks override inferred proxies."
        if scenario_type in {"commodity_shock", "custom"}:
            return "Custom proxy: applies only explicit per-symbol shocks."
        return "Baseline scenario: no proxy shock was applied."

    @staticmethod
    def _series_get_float(series: Any, key: str) -> float | None:
        try:
            value = series.get(key)
        except Exception:
            return None
        return CopilotService._optional_float(value)

    @staticmethod
    def _iv_surface_from_bundle(context: CopilotContextBundle) -> dict[str, Any] | None:
        surface = context.tool_state.get("surface")
        return surface if isinstance(surface, dict) else None

    @staticmethod
    def _iv_session_from_bundle(context: CopilotContextBundle) -> dict[str, Any] | None:
        session = context.tool_state.get("session")
        return session if isinstance(session, dict) else None

    @staticmethod
    def _iv_workbench_from_bundle(context: CopilotContextBundle) -> dict[str, Any] | None:
        workbench = context.tool_state.get("workbench")
        return workbench if isinstance(workbench, dict) else None

    @staticmethod
    def _iv_target_symbol_from_state(
        state: dict[str, Any],
        surface: dict[str, Any] | None,
        session: dict[str, Any] | None,
    ) -> str | None:
        active_surface = resolve_iv_surface(surface, session)
        candidates = [
            state.get("target_symbol"),
            (active_surface or {}).get("symbol") if isinstance(active_surface, dict) else None,
            (session or {}).get("active_symbol"),
            (surface or {}).get("symbol"),
        ]
        for candidate in candidates:
            symbol = str(candidate or "").strip().upper()
            if symbol:
                return symbol
        # Sin símbolo pedido, de la superficie ni de la sesión no hay subyacente: devolver uno
        # por defecto (antes SPY) analizaba un activo que el usuario no había pedido.
        return None

    def _normalize_options_realized_implied_arguments(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> dict[str, Any]:
        surface = self._iv_surface_from_bundle(context)
        session = self._iv_session_from_bundle(context)
        target_symbol = str(context.summary_data.get("target_symbol") or context.tool_state.get("target_symbol") or "")
        symbol = str(arguments.get("symbol") or target_symbol or "").strip().upper()
        if not symbol:
            symbol = self._iv_target_symbol_from_state({}, surface, session)
        if not symbol:
            raise ValueError(OPTIONS_SYMBOL_REQUIRED_MESSAGE)
        max_expiries = int(self._optional_float(arguments.get("max_expiries")) or 6)
        max_expiries = max(1, min(8, max_expiries))
        depth_preset = str(arguments.get("depth_preset") or "compact").strip().lower().replace("-", "_")
        if depth_preset not in {"compact", "standard", "deep", "front_deep", "max"}:
            depth_preset = "compact"
        market_data_mode = str(arguments.get("market_data_mode") or "").strip().lower() or None
        if self.iv_service is not None:
            market_data_mode = self.iv_service.normalize_market_data_mode(market_data_mode or self.iv_service.market_data_mode)
        elif market_data_mode not in {"live", "delayed", "auto"}:
            market_data_mode = None
        return {
            "symbol": symbol,
            "max_expiries": max_expiries,
            "depth_preset": depth_preset,
            "market_data_mode": market_data_mode,
        }

    def _normalize_options_strategy_arguments(
        self,
        arguments: dict[str, Any],
        context: CopilotContextBundle,
    ) -> dict[str, Any]:
        surface = self._iv_surface_from_bundle(context)
        session = self._iv_session_from_bundle(context)
        target_symbol = str(
            context.summary_data.get("target_symbol")
            or context.tool_state.get("target_symbol")
            or ""
        )
        symbol = str(arguments.get("symbol") or target_symbol or "").strip().upper()
        if not symbol:
            symbol = self._iv_target_symbol_from_state({}, surface, session)
        if not symbol:
            # Un borrador sobre un subyacente que nadie pidió se retendría como análisis de trabajo.
            raise ValueError(OPTIONS_SYMBOL_REQUIRED_MESSAGE)
        contracts = self._bounded_int(
            arguments.get("contracts"),
            default=1,
            minimum=1,
            maximum=100,
            field_name="contracts",
            warnings=[],
        )
        depth_preset = str(arguments.get("depth_preset") or "compact").strip().lower().replace("-", "_")
        if depth_preset not in {"compact", "standard", "deep", "front_deep", "max"}:
            depth_preset = "compact"
        market_data_mode = str(arguments.get("market_data_mode") or "").strip().lower() or None
        if self.iv_service is not None:
            market_data_mode = self.iv_service.normalize_market_data_mode(
                market_data_mode or self.iv_service.market_data_mode
            )
        elif market_data_mode not in {"live", "delayed", "auto"}:
            market_data_mode = None

        legs: list[dict[str, Any]] = []
        for item in list(arguments.get("legs") or [])[:8]:
            if not isinstance(item, dict):
                continue
            side = str(item.get("side") or "").strip().lower()
            option_type = str(item.get("option_type") or "").strip().lower()
            expiry = str(item.get("expiry") or "").strip()
            strike = self._optional_float(item.get("strike"))
            quantity = self._bounded_int(
                item.get("quantity"),
                default=1,
                minimum=1,
                maximum=100,
                field_name="legs.quantity",
                warnings=[],
            )
            if (
                side not in {"long", "short"}
                or option_type not in {"call", "put"}
                or not re.fullmatch(r"\d{4}-?\d{2}-?\d{2}", expiry)
                or strike is None
                or strike <= 0
            ):
                continue
            legs.append(
                {
                    "side": side,
                    "option_type": option_type,
                    "expiry": expiry,
                    "strike": float(strike),
                    "quantity": quantity,
                }
            )
        if not legs:
            raise ValueError("Option-set drafting requires at least one valid explicit option leg.")
        name = str(arguments.get("name") or "").strip()[:128] or f"{symbol} option set"
        return {
            "symbol": symbol,
            "name": name,
            "contracts": contracts,
            "depth_preset": depth_preset,
            "market_data_mode": market_data_mode,
            "legs": legs,
        }

    @staticmethod
    def _canonical_option_expiry(value: Any) -> str:
        return re.sub(r"[^0-9]", "", str(value or ""))[:8]

    def _options_strategy_draft_summary(
        self,
        *,
        surface: dict[str, Any],
        normalized: dict[str, Any],
        service_warnings: list[str],
        service_messages: list[str],
    ) -> dict[str, Any]:
        warnings = dedupe_warnings(
            surface.get("warnings", []) if isinstance(surface.get("warnings"), list) else [],
            service_warnings,
            service_messages,
        )
        pairs = [item for item in surface.get("pairs", []) or [] if isinstance(item, dict)]
        resolved_legs: list[dict[str, Any]] = []
        unresolved_legs: list[dict[str, Any]] = []
        for index, requested in enumerate(normalized["legs"], start=1):
            requested_expiry = self._canonical_option_expiry(requested["expiry"])
            requested_strike = float(requested["strike"])
            pair = next(
                (
                    item
                    for item in pairs
                    if self._canonical_option_expiry(item.get("expiry")) == requested_expiry
                    and self._optional_float(item.get("strike")) is not None
                    and abs(float(item["strike"]) - requested_strike) <= 1e-6
                ),
                None,
            )
            option_type = str(requested["option_type"])
            if pair is None:
                unresolved_legs.append({**requested, "reason": "exact_contract_unavailable"})
                warnings.append(
                    f"Leg {index}: exact {requested['expiry']} {requested_strike:g} {option_type} is unavailable; Gamma did not substitute a nearby contract."
                )
                continue
            prefix = "call" if option_type == "call" else "put"
            premium = self._first_optional_float(
                pair.get(f"{prefix}_price"),
                pair.get(f"{prefix}_midpoint"),
                pair.get(f"{prefix}_mark_price"),
            )
            if premium is None or premium <= 0:
                unresolved_legs.append({**requested, "reason": "provider_price_unavailable"})
                warnings.append(
                    f"Leg {index}: exact {requested['expiry']} {requested_strike:g} {option_type} has no positive provider display price."
                )
                continue
            resolved_legs.append(
                {
                    "leg_id": f"leg_{index:02d}",
                    "side": requested["side"],
                    "option_type": option_type,
                    "requested_expiry": requested["expiry"],
                    "expiry": str(pair.get("expiry") or requested["expiry"]),
                    "requested_strike": requested_strike,
                    "strike": float(pair.get("strike") or requested_strike),
                    "quantity": int(requested["quantity"]),
                    "premium": float(premium),
                    "price_source": pair.get(f"{prefix}_price_source"),
                    "contract_id": pair.get(f"{prefix}_contract_id"),
                    "implied_volatility": pair.get(f"{prefix}_implied_volatility"),
                    "delta": pair.get(f"{prefix}_delta"),
                }
            )

        net_premium = sum(
            (1.0 if leg["side"] == "short" else -1.0)
            * float(leg["premium"])
            * int(leg["quantity"])
            for leg in resolved_legs
        )
        status = "ready"
        if not surface.get("snapshot_available", True) or not pairs:
            status = "unavailable"
        elif unresolved_legs:
            status = "incomplete"
        elif surface.get("delayed") or warnings or str(surface.get("freshness_label") or "") in {
            "delayed",
            "stale",
            "unknown",
        }:
            status = "degraded"
        quality = surface.get("quality") if isinstance(surface.get("quality"), dict) else {}
        collection = surface.get("collection") if isinstance(surface.get("collection"), dict) else {}
        requested_payload = deepcopy(normalized)
        return {
            "status": status,
            "symbol": str(surface.get("symbol") or normalized["symbol"]).strip().upper(),
            "name": normalized["name"],
            "timestamp": self._iso_or_value(surface.get("timestamp")),
            "retrieved_at": self._iso_or_value(surface.get("retrieved_at")),
            "snapshot_available": bool(surface.get("snapshot_available", True)),
            "spot": self._optional_float(surface.get("spot")),
            "contracts": normalized["contracts"],
            "contract_multiplier": 100,
            "requested": requested_payload,
            "legs": resolved_legs,
            "unresolved_legs": unresolved_legs,
            "summary": {
                "requested_leg_count": len(normalized["legs"]),
                "resolved_leg_count": len(resolved_legs),
                "net_premium_per_share": net_premium,
                "net_premium_total": net_premium * normalized["contracts"] * 100,
                "premium_direction": "credit" if net_premium > 0 else "debit" if net_premium < 0 else "flat",
            },
            "quality": {
                "expected_surface_cells": quality.get("expected_surface_cells"),
                "observed_surface_cells": quality.get("observed_surface_cells"),
                "interpolated_surface_cells": quality.get("interpolated_surface_cells"),
                "interpolation_ratio": quality.get("interpolation_ratio"),
                "pairs_with_both_sides": quality.get("pairs_with_both_sides"),
            },
            "collection": {
                "depth_preset": collection.get("depth_preset") or normalized["depth_preset"],
                "market_data_mode": collection.get("market_data_mode") or normalized["market_data_mode"],
                "selected_expiry_count": collection.get("selected_expiry_count"),
                "selected_strike_count": collection.get("selected_strike_count"),
                "contract_selection_note": collection.get("contract_selection_note"),
            },
            "pricing_assumptions": deepcopy(surface.get("pricing_assumptions")),
            "warnings": dedupe_warnings(warnings),
            "source_provider": surface.get("source_provider"),
            "origin": surface.get("origin") or "gamma.iv.surface",
            "transformation_note": (
                "Gamma matched exact requested expiry/strike/right legs to normalized option pairs and retained provider display prices; no nearby-contract substitution was permitted."
            ),
            "freshness_label": surface.get("freshness_label"),
            "delayed": surface.get("delayed"),
        }

    def _options_surface_for_operator(
        self,
        normalized: dict[str, Any],
        context: CopilotContextBundle,
    ) -> tuple[dict[str, Any], list[str], list[str]]:
        requested_symbol = str(normalized.get("symbol") or "").strip().upper()
        surface = self._iv_surface_from_bundle(context)
        session = self._iv_session_from_bundle(context)
        active_surface = resolve_iv_surface(surface, session)
        if isinstance(active_surface, dict) and active_surface.get("snapshot_available", True):
            active_symbol = str(active_surface.get("symbol") or "").strip().upper()
            if not requested_symbol or active_symbol == requested_symbol:
                return active_surface, [], []

        if self.iv_service is None:
            if isinstance(active_surface, dict):
                return active_surface, [], []
            raise ValueError("Options IV service is unavailable and no active IV surface is loaded.")
        if not requested_symbol:
            raise ValueError(OPTIONS_SYMBOL_REQUIRED_MESSAGE)

        result = self.iv_service.get_surface(
            IVSurfaceRequest(
                symbol=requested_symbol,
                market_data_mode=str(normalized.get("market_data_mode") or self.iv_service.market_data_mode),
                wait_seconds=20.0,
                depth_preset=str(normalized.get("depth_preset") or "compact"),
            )
        )
        if result.snapshot is None:
            return {
                "symbol": requested_symbol,
                "timestamp": now_utc(),
                "retrieved_at": now_utc(),
                "snapshot_available": False,
                "warnings": list(result.warnings),
                "messages": list(result.messages),
                "source_provider": "iv_service",
                "origin": "gamma.iv.surface",
                "freshness_label": "unavailable",
            }, list(result.warnings), list(result.messages)
        snapshot = result.snapshot
        iv_grid = snapshot.iv_grid.tolist() if hasattr(snapshot.iv_grid, "tolist") else list(snapshot.iv_grid)
        return {
            "symbol": snapshot.symbol,
            "timestamp": snapshot.timestamp,
            "retrieved_at": now_utc(),
            "snapshot_available": True,
            "spot": snapshot.spot,
            "expiries": list(snapshot.expiries),
            "strikes": [float(strike) for strike in snapshot.strikes],
            "iv_grid": iv_grid,
            "delayed": snapshot.delayed,
            "points": snapshot.points,
            "warnings": list(result.warnings),
            "messages": list(result.messages),
            "source_provider": snapshot.source_provider,
            "origin": snapshot.origin,
            "transformation_note": snapshot.transformation_note,
            "freshness_label": snapshot.freshness_label,
            "contracts": [asdict(item) for item in snapshot.contracts],
            "pairs": [asdict(item) for item in snapshot.pairs],
            "collection": asdict(snapshot.collection) if snapshot.collection is not None else None,
            "quality": asdict(snapshot.quality) if snapshot.quality is not None else None,
            "surface_model": snapshot.surface_model.model if snapshot.surface_model is not None else "linear",
            "surface_model_label": snapshot.surface_model.label if snapshot.surface_model is not None else "Line interpolation",
            "surface_model_status": snapshot.surface_model.status if snapshot.surface_model is not None else "applied",
            "surface_model_notes": list(snapshot.surface_model.notes) if snapshot.surface_model is not None else [],
            "expiry_analytics": [asdict(item) for item in snapshot.expiry_analytics],
            "underlying_historical_volatility": snapshot.underlying_historical_volatility,
            "pricing_assumptions": asdict(snapshot.pricing_assumptions) if snapshot.pricing_assumptions is not None else None,
        }, list(result.warnings), list(result.messages)

    def _options_realized_implied_summary(
        self,
        *,
        surface: dict[str, Any],
        normalized: dict[str, Any],
        service_warnings: list[str],
        service_messages: list[str],
    ) -> dict[str, Any]:
        warnings = dedupe_warnings(
            surface.get("warnings", []) if isinstance(surface.get("warnings"), list) else [],
            service_warnings,
            service_messages,
        )
        if not surface.get("snapshot_available", True):
            warnings = dedupe_warnings(warnings, ["No IV surface snapshot was available for realized-versus-implied comparison."])
            return {
                "symbol": surface.get("symbol") or normalized["symbol"],
                "timestamp": self._iso_or_value(surface.get("timestamp")),
                "retrieved_at": self._iso_or_value(surface.get("retrieved_at")),
                "snapshot_available": False,
                "requested": dict(normalized),
                "expiry_comparisons": [],
                "summary": {
                    "expiry_count": 0,
                    "ok_count": 0,
                    "missing_historical_volatility_count": 0,
                    "missing_implied_volatility_count": 0,
                },
                "quality": surface.get("quality"),
                "warnings": warnings,
                "source_provider": surface.get("source_provider"),
                "origin": surface.get("origin"),
                "transformation_note": surface.get("transformation_note"),
                "freshness_label": surface.get("freshness_label"),
            }

        expiry_rows = [row for row in surface.get("expiry_analytics", []) or [] if isinstance(row, dict)]
        contracts = [row for row in surface.get("contracts", []) or [] if isinstance(row, dict)]
        rows: list[dict[str, Any]] = []
        for row in expiry_rows[: int(normalized["max_expiries"])]:
            expiry = str(row.get("expiry") or "")
            implied_vol = self._first_optional_float(
                row.get("atm_blended_implied_volatility"),
                row.get("atm_call_implied_volatility"),
                row.get("atm_put_implied_volatility"),
            )
            underlying_hv = self._optional_float(surface.get("underlying_historical_volatility"))
            if underlying_hv is not None and (not math.isfinite(underlying_hv) or underlying_hv <= 0):
                underlying_hv = None
            historical_vol = underlying_hv if underlying_hv is not None and underlying_hv > 0 else self._expiry_historical_volatility(
                expiry=expiry,
                atm_strike=self._optional_float(row.get("atm_strike")),
                contracts=contracts,
            )
            comparison_status = "ok"
            if implied_vol is None and historical_vol is None:
                comparison_status = "insufficient_data"
            elif implied_vol is None:
                comparison_status = "missing_implied_volatility"
            elif historical_vol is None:
                comparison_status = "missing_historical_volatility"
            rows.append(
                {
                    "expiry": expiry,
                    "days_to_expiry": row.get("days_to_expiry"),
                    "atm_strike": row.get("atm_strike"),
                    "atm_implied_volatility": implied_vol,
                    "historical_volatility": historical_vol,
                    "historical_volatility_basis": (
                        "IBKR underlying stock 30-day historical volatility, generic tick 104; "
                        "provider estimator and observation dates are not supplied. Backward-looking "
                        "30-day measure is not matched to the forward expiry horizon."
                        if underlying_hv is not None and underlying_hv > 0
                        else "Contract provider historical-volatility field; window/methodology unavailable."
                        if historical_vol is not None else None
                    ),
                    "volatility_premium": implied_vol - historical_vol if implied_vol is not None and historical_vol is not None else None,
                    "implied_to_historical_ratio": implied_vol / historical_vol if implied_vol is not None and historical_vol not in {None, 0.0} else None,
                    "implied_move_pct": row.get("implied_move_pct"),
                    "atm_straddle_midpoint": row.get("atm_straddle_midpoint"),
                    "pair_count": row.get("pair_count"),
                    "pair_count_with_both_sides": row.get("pair_count_with_both_sides"),
                    "comparison_status": comparison_status,
                }
            )

        if not rows:
            warnings = dedupe_warnings(warnings, ["IV surface contained no expiry analytics rows for comparison."])
        if any(row.get("historical_volatility_basis", "") and "30-day" in row["historical_volatility_basis"] for row in rows):
            warnings = dedupe_warnings(warnings, [
                "IBKR supplies a backward-looking 30-day underlying historical-volatility measure; "
                "its estimator and observation dates are unavailable and its horizon differs from each forward option expiry."
            ])
        if any(row["comparison_status"] == "missing_historical_volatility" for row in rows):
            warnings = dedupe_warnings(
                warnings,
                ["One or more expiry rows lack provider historical-volatility fields; Gamma did not infer realized volatility from price history."],
            )
        quality = surface.get("quality") if isinstance(surface.get("quality"), dict) else {}
        collection = surface.get("collection") if isinstance(surface.get("collection"), dict) else {}
        return {
            "symbol": surface.get("symbol") or normalized["symbol"],
            "timestamp": self._iso_or_value(surface.get("timestamp")),
            "retrieved_at": self._iso_or_value(surface.get("retrieved_at")),
            "snapshot_available": True,
            "requested": dict(normalized),
            "spot": self._optional_float(surface.get("spot")),
            "delayed": surface.get("delayed"),
            "surface_points": surface.get("points"),
            "expiry_comparisons": rows,
            "summary": {
                "expiry_count": len(rows),
                "ok_count": sum(1 for row in rows if row["comparison_status"] == "ok"),
                "missing_historical_volatility_count": sum(1 for row in rows if row["comparison_status"] == "missing_historical_volatility"),
                "missing_implied_volatility_count": sum(1 for row in rows if row["comparison_status"] == "missing_implied_volatility"),
                "insufficient_data_count": sum(1 for row in rows if row["comparison_status"] == "insufficient_data"),
                "average_volatility_premium": self._average_optional(
                    row.get("volatility_premium") for row in rows if row.get("volatility_premium") is not None
                ),
            },
            "quality": {
                "expected_surface_cells": quality.get("expected_surface_cells"),
                "observed_surface_cells": quality.get("observed_surface_cells"),
                "interpolated_surface_cells": quality.get("interpolated_surface_cells"),
                "interpolation_ratio": quality.get("interpolation_ratio"),
                "pairs_with_both_sides": quality.get("pairs_with_both_sides"),
                "contracts_with_provider_greeks": quality.get("contracts_with_provider_greeks"),
                "contracts_with_derived_greeks": quality.get("contracts_with_derived_greeks"),
            },
            "collection": {
                "depth_preset": collection.get("depth_preset"),
                "market_data_mode": collection.get("market_data_mode"),
                "selected_expiry_count": collection.get("selected_expiry_count"),
                "selected_strike_count": collection.get("selected_strike_count"),
                "subscribed_contract_count": collection.get("subscribed_contract_count"),
                "market_data_line_utilization": collection.get("market_data_line_utilization"),
                "contract_selection_note": collection.get("contract_selection_note"),
            },
            "warnings": warnings,
            "source_provider": surface.get("source_provider"),
            "origin": surface.get("origin"),
            "transformation_note": surface.get("transformation_note"),
            "freshness_label": surface.get("freshness_label"),
        }

    @classmethod
    def _expiry_historical_volatility(
        cls,
        *,
        expiry: str,
        atm_strike: float | None,
        contracts: list[dict[str, Any]],
    ) -> float | None:
        expiry_contracts = [row for row in contracts if str(row.get("expiry") or "") == expiry]
        if not expiry_contracts:
            return None
        if atm_strike is not None:
            expiry_contracts = sorted(
                expiry_contracts,
                key=lambda row: abs((cls._optional_float(row.get("strike")) or atm_strike) - atm_strike),
            )
            nearest_distance = abs((cls._optional_float(expiry_contracts[0].get("strike")) or atm_strike) - atm_strike)
            expiry_contracts = [
                row
                for row in expiry_contracts
                if abs((cls._optional_float(row.get("strike")) or atm_strike) - atm_strike) <= max(nearest_distance, 0.01)
            ]
        values = [cls._optional_float(row.get("historical_volatility")) for row in expiry_contracts]
        clean_values = [value for value in values if value is not None and value > 0]
        return cls._average_optional(clean_values)

    @staticmethod
    def _first_optional_float(*values: Any) -> float | None:
        for value in values:
            normalized = CopilotService._optional_float(value)
            if normalized is not None:
                return normalized
        return None

    @staticmethod
    def _average_optional(values: Any) -> float | None:
        clean = [float(value) for value in values if value is not None]
        return sum(clean) / len(clean) if clean else None

    @staticmethod
    def _iso_or_value(value: Any) -> Any:
        return value.isoformat() if hasattr(value, "isoformat") else value

    @classmethod
    def _compact_operator_output(cls, output: Any) -> Any:
        if isinstance(output, list):
            return {"kind": "list", "count": len(output), "items": output[:5]}
        if not isinstance(output, dict):
            return {"kind": type(output).__name__, "value": output}
        summary: dict[str, Any] = {
            "kind": "dict",
            "keys": list(output.keys())[:12],
        }
        for key in (
            "symbol",
            "ticker",
            "scenario_label",
            "scenario_type",
            "scope_type",
            "result_kind",
            "portfolio_label",
            "benchmark_symbol",
            "snapshot_available",
            "source_provider",
            "origin",
            "freshness_label",
        ):
            if key in output:
                summary[key] = output.get(key)
        nested_summary = output.get("summary")
        if isinstance(nested_summary, dict):
            summary["summary"] = {
                key: value
                for key, value in nested_summary.items()
                if isinstance(value, (str, int, float, bool)) or value is None
            }
        metrics = output.get("metrics")
        if isinstance(metrics, dict):
            summary["metrics"] = {
                key: value
                for key, value in metrics.items()
                if isinstance(value, (str, int, float, bool)) or value is None
            }
        for list_key in (
            "warnings",
            "legs",
            "unresolved_legs",
            "expiry_comparisons",
            "top_contributions",
            "relative_metrics",
            "coverage",
            "constituents",
        ):
            value = output.get(list_key)
            if isinstance(value, list):
                summary[f"{list_key}_count"] = len(value)
            elif isinstance(value, dict):
                summary[list_key] = {
                    key: item
                    for key, item in value.items()
                    if isinstance(item, (str, int, float, bool)) or item is None
                }
        return summary

    @classmethod
    def _bounded_operator_outputs(
        cls,
        outputs: dict[str, Any],
        output_summaries: dict[str, Any],
        *,
        max_bytes: int = MAX_OPERATOR_FINAL_OUTPUT_BYTES,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        estimated_bytes = cls._json_size_bytes(outputs)
        retention = {
            "mode": "full",
            "reason": None,
            "output_count": len(outputs),
            "estimated_full_output_bytes": estimated_bytes,
            "max_full_output_bytes": max_bytes,
        }
        if estimated_bytes <= max_bytes:
            return outputs, retention
        compact_outputs = {
            step_id: {
                "truncated": True,
                "retention_reason": "full_output_exceeded_payload_budget",
                "output_summary": output_summaries.get(step_id) or cls._compact_operator_output(output),
            }
            for step_id, output in outputs.items()
        }
        # One oversized observation must not erase the analytical values in
        # every smaller result. Retain exact smaller outputs under the shared
        # bound; full mutations and working analyses have their own stores.
        for step_id, output in sorted(outputs.items(), key=lambda item: cls._json_size_bytes(item[1])):
            candidate = {**compact_outputs, step_id: output}
            if cls._json_size_bytes(candidate) <= max_bytes:
                compact_outputs = candidate
        retention["mode"] = "compact"
        retention["reason"] = "full_output_exceeded_payload_budget"
        return compact_outputs, retention

    @staticmethod
    def _json_size_bytes(value: Any) -> int:
        try:
            return len(json.dumps(value, ensure_ascii=True, default=str).encode("utf-8"))
        except (TypeError, ValueError):
            return len(str(value).encode("utf-8"))

    @staticmethod
    def _macro_context_from_bundle(context: CopilotContextBundle) -> MacroCopilotContext:
        return MacroCopilotContext(
            mode=str(context.summary_data.get("mode") or "snapshot"),
            region=str(context.summary_data.get("region") or "US"),
            timeframe=str(context.summary_data.get("timeframe") or "3M"),
            theme=str(context.summary_data.get("theme") or "all"),
            comparison_region=context.summary_data.get("comparison_region"),
        )

    def _deepen_commodity_curve(
        self,
        curve: dict[str, Any] | None,
        instrument_id: str,
        workspace: dict[str, Any],
        max_curve_nodes: int,
    ) -> tuple[dict[str, Any] | None, str | None]:
        """Curva completa de un instrumento no seleccionado (GUA-20261027-3).

        El workspace de la vista solo trae los nodos de amplitud (dos) de los instrumentos que no
        están seleccionados: el Operator leyó Brent con 2 nodos de 12 pedidos. Si faltan nodos, se
        pide la curva de ese instrumento al CommoditiesService (solo lectura, con su caché).
        """
        loaded_nodes = len(list((curve or {}).get("nodes") or []))
        selected = str(workspace.get("selected_instrument_id") or "").strip().lower()
        # Solo se sustituye una curva de amplitud; una curva real del snapshot se respeta.
        if (
            self.commodities_service is None
            or not selected
            or instrument_id == selected
            or loaded_nodes >= max_curve_nodes
            or loaded_nodes > _COMMODITY_BREADTH_CURVE_NODES
        ):
            return curve, None
        try:
            deeper = self.commodities_service.get_curve(instrument_id)
        except Exception:  # noqa: BLE001 - la curva cargada sigue siendo válida
            return curve, None
        if deeper is None or len(deeper.nodes) <= loaded_nodes:
            return curve, None
        note = (
            f"The loaded Commodities workspace held {loaded_nodes} breadth node(s) for {instrument_id}; "
            f"Gamma read {len(deeper.nodes)} node(s) from the read-only Commodities service for this inspection."
        )
        return asdict(deeper), note

    @staticmethod
    def _commodities_workspace_from_bundle(context: CopilotContextBundle) -> dict[str, Any]:
        workspace = context.tool_state.get("workspace")
        if not isinstance(workspace, dict):
            raise ValueError("Commodities context is missing the loaded workspace.")
        return workspace

    @staticmethod
    def _prediction_market_id_from_bundle(context: CopilotContextBundle) -> str:
        market_id = str(context.summary_data.get("market_id") or "").strip()
        if not market_id:
            raise ValueError("Prediction market context is missing the selected market id.")
        return market_id

    @staticmethod
    def _crypto_token_id_from_bundle(context: CopilotContextBundle) -> str:
        token_id = str(context.summary_data.get("token_id") or "").strip()
        if not token_id:
            raise ValueError("Crypto context is missing the selected token id.")
        return token_id

    @staticmethod
    def _fundamentals_ticker_from_request(request: CopilotResearchCardRequest) -> str:
        ticker = str(request.context.fundamentals_ticker or "").strip().upper()
        if not ticker and isinstance(request.context.fundamentals_state, dict):
            ticker = str(
                request.context.fundamentals_state.get("ticker")
                or request.context.fundamentals_state.get("selected_ticker")
                or ""
            ).strip().upper()
        if not ticker:
            raise ValueError("Fundamentals copilot requires a selected ticker.")
        return ticker

    @staticmethod
    def _fundamentals_ticker_from_bundle(context: CopilotContextBundle) -> str:
        ticker = str(context.tool_state.get("ticker") or context.summary_data.get("ticker") or "").strip().upper()
        if not ticker:
            raise ValueError("Fundamentals context is missing the selected ticker.")
        return ticker

    @staticmethod
    def _fundamentals_dcf_summary(summary: Any) -> dict[str, Any]:
        if summary is None:
            return {}
        return {
            "scenario_id": summary.scenario_id,
            "label": summary.label,
            "enterprise_value": summary.enterprise_value,
            "equity_value": summary.equity_value,
            "implied_value_per_share": summary.implied_value_per_share,
            "upside_downside_pct": summary.upside_downside_pct,
            "current_price": summary.current_price,
            "source_provider": summary.source_provider,
            "origin": summary.origin,
            "retrieved_at": summary.retrieved_at.isoformat() if summary.retrieved_at else None,
            "transformation_note": summary.transformation_note,
        }

    @staticmethod
    def _statement_summary(statement: Any) -> dict[str, Any]:
        return {
            "statement": statement.statement,
            "basis": statement.basis,
            "periods": [period.label for period in statement.periods],
            "rows": [
                {
                    "line_key": line.line_key,
                    "label": line.label,
                    "latest": line.cells[-1].display_value if line.cells else None,
                    "source_provider": line.source_provider,
                    "origin": line.origin,
                    "transformation_note": line.transformation_note,
                }
                for line in statement.lines
            ],
            "source_provider": statement.source_provider,
            "origin": statement.origin,
            "transformation_note": statement.transformation_note,
        }

    @staticmethod
    def _macro_card_summary(card: Any) -> dict[str, Any]:
        return {
            "card_id": card.card_id,
            "title": card.title,
            "subtitle": card.subtitle,
            "summary": card.summary,
            "why_now": card.why_now,
            "mode_target": card.mode_target,
            "target_theme": card.target_theme,
            "metrics": [CopilotService._metric_summary(metric) for metric in card.metrics[:5]],
            "linked_markets": [CopilotService._linked_market_context(row) for row in card.linked_markets[:4]],
        }

    @staticmethod
    def _linked_market_context(row: Any) -> dict[str, Any]:
        """Contrato enlazado con su estado y su cierre (GUA-20261105-2).

        Sin ``status`` ni ``end_time`` el modelo no distingue un contrato abierto de uno ya
        resuelto, que fue lo que dio el falso "Easier" de la auditoría del 2026-11-05.
        """
        end_time = getattr(row, "end_time", None)
        return {
            "market_id": row.market_id,
            "title": row.title,
            "venue": row.venue,
            "status": getattr(row, "status", None),
            "end_time": end_time.isoformat() if end_time is not None else None,
            "current_probability": row.current_probability,
            "macro_stance": getattr(row, "macro_stance", None),
            "macro_alignment": row.macro_alignment,
            "macro_alignment_summary": row.macro_alignment_summary,
        }

    @staticmethod
    def _rates_table_context(summary: Any) -> dict[str, Any]:
        """La tabla Rates tal como la ve el usuario en SITREP y en Macro (GUA-20261105-7).

        Son datos que Gamma ya tiene en pantalla, así que viajan en el contexto en vez de
        obligar al modelo a pedirlos con una herramienta; si faltan, se dice por qué.
        """
        if summary is None:
            return {
                "curve": [],
                "policy_metrics": [],
                "note": "Rates & Policy is not loaded, so the rates table is unavailable in this context.",
            }
        retrieved_at = getattr(summary, "retrieved_at", None)
        table: dict[str, Any] = {
            "source_provider": summary.source_provider,
            "retrieved_at": retrieved_at.isoformat() if retrieved_at is not None else None,
            # Columnas de la tabla: último, anterior al inicio de la ventana y cambio en pb.
            "curve": [
                {
                    "tenor": node.tenor,
                    "current_pct": node.current_value,
                    "prior_pct": node.prior_value,
                    "change_bps": node.change_bps,
                }
                for node in list(summary.curve_nodes)[:8]
            ],
            "policy_metrics": [CopilotService._metric_summary(metric) for metric in summary.policy_metrics[:6]],
        }
        if not table["curve"] and not table["policy_metrics"]:
            table["note"] = "The rates table has no rows: the curve and policy series did not load."
        return table

    @staticmethod
    def _macro_rates_policy_summary(summary: Any) -> dict[str, Any] | None:
        if summary is None:
            return None
        return {
            "headline": summary.headline,
            "summary": summary.summary,
            "path_headline": summary.path_headline,
            "path_summary": summary.path_summary,
            "market_alignment_label": summary.market_alignment_label,
            "market_alignment_summary": summary.market_alignment_summary,
            "curve": CopilotService._rates_table_context(summary)["curve"],
            "linked_markets": [CopilotService._linked_market_context(row) for row in summary.linked_markets[:4]],
            "policy_metrics": [CopilotService._metric_summary(metric) for metric in summary.policy_metrics[:6]],
            "real_yield_metrics": [CopilotService._metric_summary(metric) for metric in summary.real_yield_metrics[:4]],
            "events": [
                {
                    "event_id": row.event_id,
                    "title": row.title,
                    "scheduled_at": row.scheduled_at.isoformat(),
                    "importance": row.importance,
                }
                for row in summary.events[:4]
            ],
        }

    @staticmethod
    def _metric_summary(metric: MacroMetricRecord) -> dict[str, Any]:
        return {
            "metric_id": metric.metric_id,
            "label": metric.label,
            "display_value": metric.display_value,
            "delta_display": metric.delta_display,
            "series_id": metric.series_id,
            "comparison_display_value": metric.comparison_display_value,
            "gap_display": metric.gap_display,
        }

    @staticmethod
    def _macro_series_summary(history: MacroSeriesHistory) -> dict[str, Any]:
        points = history.points
        latest = points[-1] if points else None
        first = points[0] if points else None
        values = [point.value for point in points]
        return {
            "series_id": history.series_id,
            "title": history.title,
            "region": history.region,
            "unit": history.unit,
            "frequency": history.frequency,
            "timeframe_points": [
                {"timestamp": point.timestamp.isoformat(), "value": point.value}
                for point in points[-12:]
            ],
            "latest": {"timestamp": latest.timestamp.isoformat(), "value": latest.value} if latest else None,
            "start": {"timestamp": first.timestamp.isoformat(), "value": first.value} if first else None,
            "change": (latest.value - first.value) if latest and first else None,
            "min_value": min(values) if values else None,
            "max_value": max(values) if values else None,
            "observations": len(points),
            "source_provider": history.source_provider,
            "origin": history.origin,
            "retrieved_at": history.retrieved_at.isoformat() if history.retrieved_at else None,
            "transformation_note": history.transformation_note,
        }

    @staticmethod
    def _prediction_calibration_summary(calibration: CalibrationSummary | None) -> dict[str, Any]:
        """Flatten a calibration summary without letting the model overclaim.

        `method`, `is_validated`, and the per-curve `is_plottable` flag travel
        with the numbers, because a curve measured on a settlement print or on
        eleven contracts must not be described as a calibration result.
        """
        if calibration is None:
            return {
                "venue": None,
                "method": None,
                "is_validated": False,
                "sample_size": 0,
                "curves": [],
                "warnings": ["Calibration is unavailable for this venue."],
            }
        return {
            "venue": calibration.venue,
            "method": calibration.method,
            "is_validated": calibration.is_validated,
            "sample_size": calibration.sample_size,
            "lead_times_hours": list(calibration.lead_times_hours),
            "minimum_bucket_sample": calibration.minimum_bucket_sample,
            "minimum_curve_sample": calibration.minimum_curve_sample,
            "resolved_markets_considered": calibration.resolved_markets_considered,
            "markets_sampled": calibration.markets_sampled,
            "sample_period_start": (
                calibration.sample_period_start.isoformat() if calibration.sample_period_start else None
            ),
            "sample_period_end": (
                calibration.sample_period_end.isoformat() if calibration.sample_period_end else None
            ),
            "curves": [
                {
                    "lead_time_hours": curve.lead_time_hours,
                    "label": curve.label,
                    "sample_size": curve.sample_size,
                    "is_plottable": curve.is_plottable,
                    "brier_score": curve.brier_score,
                    "mean_signed_error": curve.mean_signed_error,
                    "buckets": [
                        {
                            "label": bucket.label,
                            "sample_size": bucket.sample_size,
                            "meets_minimum": bucket.meets_minimum,
                            "average_probability": bucket.average_probability,
                            "realized_frequency": bucket.realized_frequency,
                        }
                        for bucket in curve.buckets
                    ],
                    "warnings": list(curve.warnings),
                }
                for curve in calibration.curves
            ],
            "settlement_convergence": (
                {
                    "sample_size": calibration.convergence.sample_size,
                    "average_distance_to_outcome": calibration.convergence.average_distance_to_outcome,
                    "share_within_five_points": calibration.convergence.share_within_five_points,
                    "note": calibration.convergence.note,
                }
                if calibration.convergence is not None
                else None
            ),
            "transformation_note": calibration.transformation_note,
            "warnings": list(calibration.warnings),
        }

    @staticmethod
    def _prediction_windowed_history_summary(history: PredictionProbabilityHistory) -> dict[str, Any]:
        """Flatten a windowed history without losing what the window actually was.

        The requested-versus-effective range, the windowing label, and the
        provider-limit warnings travel with the points, so a clipped series can
        never be described as a full history.
        """
        stats = history.stats
        return {
            "market_id": history.market_id,
            "venue": history.venue,
            "outcome_id": history.outcome_id,
            "outcome_label": history.outcome_label,
            "window": {
                "requested_range": history.requested_range,
                "effective_range": history.effective_range,
                "requested_resolution_minutes": history.requested_resolution_minutes,
                "effective_resolution_minutes": history.effective_resolution_minutes,
                "window_start": history.window_start.isoformat() if history.window_start else None,
                "window_end": history.window_end.isoformat() if history.window_end else None,
                "coverage_start": history.coverage_start.isoformat() if history.coverage_start else None,
                "coverage_end": history.coverage_end.isoformat() if history.coverage_end else None,
                "windowing": history.windowing,
            },
            "stats": {
                "observations": stats.point_count if stats else 0,
                "first_probability": stats.first_probability if stats else None,
                "last_probability": stats.last_probability if stats else None,
                "change": stats.change if stats else None,
                "high": stats.high if stats else None,
                "low": stats.low if stats else None,
                "range_width": stats.range_width if stats else None,
                "percentile_of_range": stats.percentile_of_range if stats else None,
                "max_move": stats.max_move if stats else None,
                "max_move_at": stats.max_move_at.isoformat() if stats and stats.max_move_at else None,
                "daily_volatility": stats.daily_volatility if stats else None,
                "share_above_half": stats.share_above_half if stats else None,
                "span_days": stats.span_days if stats else None,
                "largest_gap_seconds": stats.largest_gap_seconds if stats else None,
            },
            "points": [
                {"timestamp": point.timestamp.isoformat(), "probability": point.probability}
                for point in history.points[-48:]
            ],
            "transformation_note": history.transformation_note,
            "warnings": list(history.warnings),
        }

    @staticmethod
    def _prediction_history_summary(points: list[PredictionProbabilityPoint]) -> dict[str, Any]:
        if not points:
            return {
                "observations": 0,
                "latest_probability": None,
                "start_probability": None,
                "change": None,
                "high_probability": None,
                "low_probability": None,
                "points": [],
            }
        latest = points[-1]
        first = points[0]
        probabilities = [point.probability for point in points]
        return {
            "observations": len(points),
            "latest_probability": latest.probability,
            "latest_timestamp": latest.timestamp.isoformat(),
            "start_probability": first.probability,
            "start_timestamp": first.timestamp.isoformat(),
            "change": latest.probability - first.probability,
            "high_probability": max(probabilities),
            "low_probability": min(probabilities),
            "points": [
                {"timestamp": point.timestamp.isoformat(), "probability": point.probability}
                for point in points[-24:]
            ],
        }

    @staticmethod
    def _crypto_price_history_summary(points: list[Any]) -> dict[str, Any]:
        if not points:
            return {
                "observations": 0,
                "latest_price": None,
                "start_price": None,
                "change_pct": None,
                "high_price": None,
                "low_price": None,
                "latest_market_cap": None,
                "latest_total_volume": None,
                "points": [],
            }
        latest = points[-1]
        first = points[0]
        prices = [point.price for point in points]
        change_pct = None
        if first.price not in {None, 0}:
            change_pct = ((latest.price / first.price) - 1.0) * 100.0
        return {
            "observations": len(points),
            "latest_price": latest.price,
            "latest_timestamp": latest.timestamp.isoformat(),
            "start_price": first.price,
            "start_timestamp": first.timestamp.isoformat(),
            "change_pct": change_pct,
            "high_price": max(prices),
            "low_price": min(prices),
            "latest_market_cap": latest.market_cap,
            "latest_total_volume": latest.total_volume,
            "points": [
                {
                    "timestamp": point.timestamp.isoformat(),
                    "price": point.price,
                    "market_cap": point.market_cap,
                    "total_volume": point.total_volume,
                }
                for point in points[-24:]
            ],
        }
