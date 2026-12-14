from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import uuid4

from src.models.copilot_context import CopilotScopeContextContract, default_copilot_read_only_safety
from src.utils.time import now_utc


COPILOT_MODEL_POLICY_VERSION = "copilot.model-policy.v1"
COPILOT_PROVIDER_STORAGE_POLICY_VERSION = "copilot.provider-storage.v1"
COPILOT_SHELF_PROMOTION_VERSION = "copilot.shelf-promotion.v1"
COPILOT_WORKING_ANALYSIS_VERSION = "copilot.working-analysis.v1"


@dataclass(frozen=True)
class CopilotModelCapabilities:
    structured_output: bool
    tool_use: bool
    streaming: bool
    reasoning: bool
    cancellation: bool
    provider_storage: bool


@dataclass(frozen=True)
class CopilotProviderStoragePolicy:
    policy_version: str = COPILOT_PROVIDER_STORAGE_POLICY_VERSION
    requested: str = "disabled"
    effective: str = "disabled"
    status: str = "supported"
    reason: str = (
        "Provider response storage is disabled; Gamma reconstructs continuation "
        "from its local session record."
    )


@dataclass(frozen=True)
class CopilotModelPolicyResolution:
    policy_version: str
    selected_profile: str
    resolved_profile: str
    selection_source: str
    status: str
    provider: str
    model: str | None
    reasoning_mode: str
    reasoning_effort: str | None
    orchestration_path: str
    capabilities: CopilotModelCapabilities
    routing_reason: str
    provider_storage: CopilotProviderStoragePolicy
    degradation_reason: str | None = None


@dataclass(frozen=True)
class CopilotSafeProviderError:
    category: str
    diagnostic_id: str
    message: str
    guidance: str
    retryable: bool
    created_at: datetime = field(default_factory=now_utc)


@dataclass(frozen=True)
class CopilotRunObservability:
    selected_profile: str | None = None
    resolved_provider: str | None = None
    resolved_model: str | None = None
    model_policy_version: str | None = None
    routing_reason: str | None = None
    reasoning_mode: str | None = None
    reasoning_effort: str | None = None
    orchestration_path: str | None = None
    total_latency_ms: int | None = None
    provider_latency_ms: int | None = None
    cancellation_outcome: str | None = None
    cancellation_boundary: str | None = None
    provider_error_category: str | None = None
    diagnostic_id: str | None = None


@dataclass(frozen=True)
class CopilotLocalContinuationTurn:
    turn_id: str
    role: str
    prompt: str
    assistant_result: dict[str, Any]


@dataclass(frozen=True)
class CopilotShelfSourceEntry:
    turn_index: int
    prompt: str
    response_id: str | None = None


@dataclass(frozen=True)
class CopilotShelfPromotionRequest:
    source_session_id: str
    source_domain: str
    context_fingerprint: str | None
    entries: list[CopilotShelfSourceEntry] = field(default_factory=list)
    selected_scope_domains: list[str] = field(default_factory=list)
    role: str = "research_agent"
    selected_profile: str | None = None


@dataclass(frozen=True)
class CopilotShelfPromotion:
    promotion_id: str
    contract_version: str
    status: str
    source_session_id: str
    source_domain: str
    source_turn_ids: list[str] = field(default_factory=list)
    source_snapshot_ids: list[str] = field(default_factory=list)
    context_fingerprint: str | None = None
    context_contract_versions: list[str] = field(default_factory=list)
    selected_scope_domains: list[str] = field(default_factory=list)
    role: str = "research_agent"
    selected_profile: str | None = None
    message: str = ""
    already_promoted: bool = False
    created_at: datetime = field(default_factory=now_utc)


@dataclass(frozen=True)
class CopilotProfileCapabilityState:
    profile: str
    status: str
    provider: str
    model: str | None
    capabilities: CopilotModelCapabilities
    guidance: str | None = None


@dataclass(frozen=True)
class CopilotDiagnostics:
    provider_state: str
    provider: str
    provider_label: str
    model_policy_version: str
    profiles: list[CopilotProfileCapabilityState]
    default_resolution: CopilotModelPolicyResolution
    operator_resolution: CopilotModelPolicyResolution
    local_storage: str
    provider_storage: CopilotProviderStoragePolicy
    last_error: CopilotSafeProviderError | None = None


@dataclass(frozen=True)
class MacroCopilotContext:
    mode: str = "snapshot"
    region: str = "US"
    timeframe: str = "3M"
    theme: str = "all"
    comparison_region: str | None = None
    # Selección visible en Country Compare (cesta, base, año WEO, indicador del gráfico) y en
    # Trade Partners (declarante, número de socios, socio fijado). Solo identidades, sin valores.
    country_compare: dict[str, Any] | None = None
    trade_partners: dict[str, Any] | None = None


@dataclass(frozen=True)
class CopilotRequestContext:
    current_tab: str = "portfolio"
    workspace_mode: str | None = None
    macro: MacroCopilotContext | None = None
    prediction_market_id: str | None = None
    crypto_token_id: str | None = None
    fundamentals_ticker: str | None = None
    fundamentals_state: dict[str, Any] | None = None
    commodities_state: dict[str, Any] | None = None
    portfolio_state: dict[str, Any] | None = None
    research_state: dict[str, Any] | None = None
    strategy_lab_state: dict[str, Any] | None = None
    risk_state: dict[str, Any] | None = None
    iv_state: dict[str, Any] | None = None
    maritime_state: dict[str, Any] | None = None
    # I5 (Ideas): la idea abierta en la pestaña Ideas, para el contexto de Copilot.
    idea_id: str | None = None


@dataclass(frozen=True)
class CopilotSynthesisScope:
    domain: str
    label: str | None = None
    context_fingerprint: str | None = None
    context: CopilotRequestContext = field(default_factory=CopilotRequestContext)


@dataclass(frozen=True)
class CopilotSynthesisRequest:
    active_tab: str | None = None
    included_scopes: list[CopilotSynthesisScope] = field(default_factory=list)


@dataclass(frozen=True)
class CopilotResearchCardRequest:
    domain: str
    prompt: str | None = None
    previous_response_id: str | None = None
    user_session_id: str | None = None
    context_fingerprint: str | None = None
    session_title: str | None = None
    reasoning_effort: str | None = None
    selected_profile: str | None = None
    role: str = "research_agent"
    selected_scope_domains: list[str] = field(default_factory=list)
    requested_provider: str | None = None
    requested_model: str | None = None
    model_resolution: CopilotModelPolicyResolution | None = None
    local_continuation: list[CopilotLocalContinuationTurn] = field(default_factory=list)
    context: CopilotRequestContext = field(default_factory=CopilotRequestContext)
    synthesis: CopilotSynthesisRequest | None = None
    entity_resolution: "CopilotEntityResolution | None" = None
    # "expanded" lo pide Continue tras un corte por max_output_tokens; el servidor fija el techo
    # (GUA-20261021-6).
    output_budget: str | None = None


@dataclass(frozen=True)
class CopilotResearchPlanEntity:
    kind: str
    id: str
    label: str | None = None
    confidence: float | None = None


@dataclass(frozen=True)
class CopilotEntityResolutionCandidate:
    kind: str
    id: str
    label: str
    provider_id: str | None = None
    exchange: str | None = None
    source_provider: str = "sec"
    origin: str = "fundamentals.sec.reference_tickers"
    confidence: float | None = None
    match_reason: str | None = None


@dataclass(frozen=True)
class CopilotEntityResolution:
    status: str
    query: str | None = None
    kind: str = "ticker"
    resolved: CopilotEntityResolutionCandidate | None = None
    candidates: list[CopilotEntityResolutionCandidate] = field(default_factory=list)
    method: str = "sec_reference"
    source_provider: str = "gamma_entity_resolver"
    origin: str = "copilot.entity_resolution"
    model_proposal: str | None = None
    proposal_provider: str | None = None
    proposal_model: str | None = None
    proposal_confidence: float | None = None
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CopilotEquityEntityProposal:
    mention: str | None = None
    ticker: str | None = None
    issuer_name: str | None = None
    exchange: str | None = None
    confidence: float | None = None
    reason: str | None = None
    provider: str | None = None
    model: str | None = None
    usage: "CopilotUsageRecord" = field(default_factory=lambda: CopilotUsageRecord())


@dataclass(frozen=True)
class CopilotResearchPlanDomain:
    domain: str
    depth: str
    reason: str
    action_type: str = "read_context"
    planned_tools: list[str] = field(default_factory=list)
    required_context: list[str] = field(default_factory=list)
    estimated_tool_calls: int = 0
    estimated_provider_calls: int = 0
    estimated_latency_ms: int = 0


@dataclass(frozen=True)
class CopilotResearchPlanDomainDecision:
    domain: str
    used: bool
    reason: str
    classification: str = "irrelevant"
    selected_depth: str | None = None
    planned_tools: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CopilotResearchPlan:
    intent: str
    target_entities: list[CopilotResearchPlanEntity] = field(default_factory=list)
    entity_resolution: CopilotEntityResolution | None = None
    depth_profile: str = "standard"
    domain_plan: list[CopilotResearchPlanDomain] = field(default_factory=list)
    domain_decisions: list[CopilotResearchPlanDomainDecision] = field(default_factory=list)
    max_tool_calls: int = 0
    max_provider_calls: int = 0
    max_elapsed_ms: int = 0
    requires_confirmation: bool = False
    expected_artifacts: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    generated_at: datetime = field(default_factory=now_utc)
    source_provider: str = "gamma_planner"
    origin: str = "copilot_service.plan_research"
    transformation_note: str | None = "Deterministic planner-only Copilot V2 prototype; no tools were executed."


@dataclass(frozen=True)
class CopilotResearchActionDefinition:
    tool_id: str
    domains: list[str]
    action_type: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any] = field(default_factory=dict)
    read_only: bool = True
    mutates_local_state: bool = False
    requires_confirmation: bool = False
    external_provider: str | None = None
    timeout_seconds: float = 30.0
    request_limit: int = 1
    failure_modes: list[str] = field(default_factory=list)
    permission_policy: str = "automatic"
    provenance_behavior: str = "Returns Gamma source references and warnings where available."
    retry_policy: str = "retry_safe_if_read_only"
    can_call_external_providers: bool = False
    test_coverage_owner: str | None = None


@dataclass(frozen=True)
class CopilotOperatorPlanStep:
    step_id: str
    order: int
    title: str
    domain: str
    action_type: str
    tool_id: str | None = None
    status: str = "planned"
    permission_policy: str = "automatic"
    requires_confirmation: bool = False
    expected_artifacts: list[str] = field(default_factory=list)
    rationale: str | None = None
    stop_conditions: list[str] = field(default_factory=list)
    estimated_latency_ms: int = 0
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CopilotOperatorConfirmationCheckpoint:
    checkpoint_id: str
    after_step_id: str
    reason: str
    required_for_tool_ids: list[str] = field(default_factory=list)
    default_policy: str = "confirmation_required"


@dataclass(frozen=True)
class CopilotOperatorProgressEvent:
    run_id: str
    event_id: str
    sequence: int
    event_type: str
    timestamp: datetime = field(default_factory=now_utc)
    step_id: str | None = None
    tool_id: str | None = None
    title: str | None = None
    message: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    source_ids: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CopilotOperatorPlan:
    intent: str
    target_entities: list[CopilotResearchPlanEntity] = field(default_factory=list)
    depth_profile: str = "standard"
    role: str = "research_operator"
    research_plan: CopilotResearchPlan | None = None
    steps: list[CopilotOperatorPlanStep] = field(default_factory=list)
    confirmation_checkpoints: list[CopilotOperatorConfirmationCheckpoint] = field(default_factory=list)
    max_tool_calls: int = 0
    max_provider_calls: int = 0
    max_elapsed_ms: int = 0
    requires_confirmation: bool = False
    expected_artifacts: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    generated_at: datetime = field(default_factory=now_utc)
    source_provider: str = "gamma_operator_planner"
    origin: str = "copilot_service.plan_research_operator"
    transformation_note: str | None = "Deterministic Research Operator plan; no tools were executed."


@dataclass(frozen=True)
class CopilotMutationDiffEntry:
    path: str
    label: str
    before: Any = None
    after: Any = None
    unit: str | None = None
    change_type: str = "update"


@dataclass(frozen=True)
class CopilotDraftMutation:
    mutation_id: str
    domain: str
    tool_id: str
    action_type: str
    target_id: str
    target_label: str
    status: str
    requires_confirmation: bool
    confirmation_token: str
    apply_tool_id: str | None = None
    session_id: str | None = None
    workflow_id: str | None = None
    run_id: str | None = None
    checkpoint_id: str | None = None
    context_fingerprint: str | None = None
    proposal_hash: str | None = None
    diff: list[CopilotMutationDiffEntry] = field(default_factory=list)
    rendered_diff: list[str] = field(default_factory=list)
    proposed_payload: dict[str, Any] = field(default_factory=dict)
    rationale: str | None = None
    warnings: list[str] = field(default_factory=list)
    source_ids: list[str] = field(default_factory=list)
    rollback_snapshot_id: str | None = None
    created_at: datetime = field(default_factory=now_utc)
    expires_at: datetime | None = None
    confirmed_at: datetime | None = None
    rejected_at: datetime | None = None
    applied_at: datetime | None = None
    source_provider: str = "gamma_copilot"
    origin: str = "copilot_service.mutation"
    transformation_note: str | None = "Gamma draft mutation generated for explicit confirmation before local research-state changes are applied."


@dataclass(frozen=True)
class CopilotMutationApplyResult:
    mutation: CopilotDraftMutation
    artifact: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CopilotSourceRef:
    source_id: str
    label: str
    kind: str
    provider: str
    origin: str
    description: str | None = None
    retrieved_at: datetime | None = None
    provider_native_id: str | None = None
    url: str | None = None
    navigation_supported: bool | None = None
    navigation_reason: str | None = None
    navigation_tab: str | None = None
    navigation_mode: str | None = None
    navigation_context: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class CopilotToolTrace:
    tool_name: str
    summary: str
    arguments: dict[str, Any] = field(default_factory=dict)
    source_ids: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ResearchClaim:
    claim: str
    evidence_refs: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ResearchCard:
    title: str
    hypothesis: str
    rationale: str
    required_data: list[str] = field(default_factory=list)
    proposed_test: str = ""
    confounders: list[str] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)
    caveats: list[str] = field(default_factory=list)
    source_backed_claims: list[ResearchClaim] = field(default_factory=list)
    inferred_claims: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CopilotContextBundle:
    domain: str
    current_tab: str
    summary_data: dict[str, Any]
    tool_state: dict[str, Any] = field(default_factory=dict)
    sources: list[CopilotSourceRef] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    read_only_safety: dict[str, Any] = field(default_factory=default_copilot_read_only_safety)
    context_contract: CopilotScopeContextContract | None = None


@dataclass(frozen=True)
class CopilotToolExecution:
    output: dict[str, Any] | list[Any] | str
    trace: CopilotToolTrace
    sources: list[CopilotSourceRef] = field(default_factory=list)


@dataclass(frozen=True)
class CopilotWorkingAnalysis:
    """Session-scoped analytical state that can be inspected by an owning tab.

    Working analyses are durable enough to survive an app restart, but remain
    explicitly ephemeral product state. Materializing one only opens a typed
    view of the result; it never silently creates or edits a saved Gamma model.
    """

    analysis_id: str
    session_id: str
    run_id: str | None
    tool_id: str
    domain: str
    analysis_type: str
    title: str
    status: str = "active"
    state_scope: str = "session_ephemeral"
    entity: dict[str, Any] = field(default_factory=dict)
    inputs: dict[str, Any] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)
    source_ids: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    context_fingerprint: str | None = None
    owning_tab: str = "fundamentals"
    owning_mode: str = "reverse_valuation"
    materialization: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=now_utc)
    updated_at: datetime = field(default_factory=now_utc)
    expires_at: datetime | None = None
    materialized_at: datetime | None = None
    discarded_at: datetime | None = None
    read_only_safety: dict[str, Any] = field(default_factory=default_copilot_read_only_safety)
    source_provider: str = "gamma_copilot"
    origin: str = "copilot.working_analysis"
    transformation_note: str | None = None
    contract_version: str = COPILOT_WORKING_ANALYSIS_VERSION


@dataclass(frozen=True)
class CopilotResearchCardResult:
    domain: str
    current_tab: str
    status: str
    provider: str
    model: str | None = None
    response_id: str | None = None
    message: str | None = None
    card: ResearchCard | None = None
    sources: list[CopilotSourceRef] = field(default_factory=list)
    tool_traces: list[CopilotToolTrace] = field(default_factory=list)
    operator_events: list[CopilotOperatorProgressEvent] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    research_plan: CopilotResearchPlan | None = None
    context_contracts: list[CopilotScopeContextContract] = field(default_factory=list)
    context_budget: dict[str, Any] = field(default_factory=dict)
    model_resolution: CopilotModelPolicyResolution | None = None
    usage: "CopilotUsageRecord" = field(default_factory=lambda: CopilotUsageRecord())
    observability: CopilotRunObservability = field(default_factory=CopilotRunObservability)
    safe_provider_error: CopilotSafeProviderError | None = None
    # I5: propuestas pendientes (borradores de idea) que el usuario acepta o rechaza; se guardan por id.
    proposal_ids: list[str] = field(default_factory=list)
    proposals: list["CopilotDraftMutation"] = field(default_factory=list)


COPILOT_RUN_EVENT_TYPES = {
    "run.created",
    "run.paused",
    "run.resumed",
    "text.delta",
    "function.arguments",
    "tool.call",
    "tool.result",
    "plan",
    "artifact.created",
    "report",
    "warning",
    "confirmation.needed",
    "refusal",
    "incomplete",
    "provider.error",
    "provider.progress",
    "usage",
    "cancelled",
    "failed",
    "completed",
}

COPILOT_RUN_TERMINAL_EVENT_TYPES = {"cancelled", "failed", "completed"}


@dataclass(frozen=True)
class CopilotRunEvent:
    """One semantic event in a streamed Copilot run.

    `sequence` is monotonically increasing per run. Exactly one terminal event
    (`completed`, `failed`, or `cancelled`) ends a run; terminal events carry
    the final persisted result so replay and live consumption converge.
    """

    run_id: str
    sequence: int
    event_type: str
    timestamp: datetime = field(default_factory=now_utc)
    data: dict[str, Any] = field(default_factory=dict)
    result: CopilotResearchCardResult | None = None

    @property
    def is_terminal(self) -> bool:
        return self.event_type in COPILOT_RUN_TERMINAL_EVENT_TYPES


@dataclass(frozen=True)
class CopilotContextSnapshot:
    snapshot_id: str
    domain: str
    context_fingerprint: str | None
    current_tab: str
    workspace_mode: str | None
    summary: dict[str, Any] = field(default_factory=dict)
    request_context: dict[str, Any] = field(default_factory=dict)
    selected_scope_domains: list[str] = field(default_factory=list)
    source_ids: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=now_utc)
    read_only_safety: dict[str, Any] = field(default_factory=default_copilot_read_only_safety)
    context_contract: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CopilotTurn:
    turn_id: str
    session_id: str
    turn_index: int
    domain: str
    prompt: str
    context_snapshot_id: str
    result: CopilotResearchCardResult
    created_at: datetime = field(default_factory=now_utc)
    role: str = "research_agent"
    reasoning_effort: str | None = None
    selected_profile: str | None = None
    selected_scope_domains: list[str] = field(default_factory=list)
    context_fingerprint: str | None = None
    requested_provider: str | None = None
    requested_model: str | None = None
    resolved_provider: str | None = None
    resolved_model: str | None = None
    run_id: str | None = None
    terminal_status: str | None = None
    cancellation_outcome: str | None = None
    cancellation_boundary: str | None = None
    model_resolution: CopilotModelPolicyResolution | None = None
    observability: CopilotRunObservability = field(default_factory=CopilotRunObservability)
    safe_provider_error: CopilotSafeProviderError | None = None
    usage: "CopilotUsageRecord" = field(default_factory=lambda: CopilotUsageRecord())
    research_plan: CopilotResearchPlan | None = None
    operator_plan: CopilotOperatorPlan | None = None
    run_events: list[CopilotRunEvent] = field(default_factory=list)
    confirmations: list["CopilotConfirmationState"] = field(default_factory=list)
    artifact_refs: list["CopilotArtifactReference"] = field(default_factory=list)
    mutation_refs: list["CopilotArtifactReference"] = field(default_factory=list)
    trace_state: "CopilotTraceState" = field(default_factory=lambda: CopilotTraceState())


@dataclass(frozen=True)
class CopilotSession:
    session_id: str
    title: str
    created_at: datetime
    updated_at: datetime
    active_domain: str | None = None
    active_context_fingerprint: str | None = None
    turn_count: int = 0
    memo_count: int = 0
    report_count: int = 0
    artifact_count: int = 0
    warnings: list[str] = field(default_factory=list)
    archived_at: datetime | None = None
    # Modo de datos en que se creó la sesión: "demo" o "live". None en sesiones anteriores a
    # 2026-12-02, cuyo modo el almacén infiere de sus turnos (GUA-20261105-12).
    data_mode: str | None = None


@dataclass(frozen=True)
class CopilotUsageRecord:
    input_tokens: int | None = None
    output_tokens: int | None = None
    reasoning_tokens: int | None = None
    total_tokens: int | None = None
    cache_read_tokens: int | None = None
    cache_write_tokens: int | None = None
    provider_calls: int | None = None
    tool_calls: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CopilotConfirmationState:
    checkpoint_id: str
    status: str
    required_for_tool_ids: list[str] = field(default_factory=list)
    mutation_id: str | None = None
    confirmation_token: str | None = None
    rollback_snapshot_id: str | None = None
    context_fingerprint: str | None = None
    proposal_hash: str | None = None
    created_at: datetime | None = None
    expires_at: datetime | None = None
    resolved_at: datetime | None = None
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CopilotArtifactReference:
    artifact_id: str
    artifact_type: str
    status: str = "created"
    mutation_id: str | None = None
    rollback_snapshot_id: str | None = None


@dataclass(frozen=True)
class CopilotTraceState:
    event_count: int = 0
    tool_trace_count: int = 0
    operator_event_count: int = 0
    source_count: int = 0
    warning_count: int = 0
    bounded: bool = True
    replay_complete: bool = True


@dataclass(frozen=True)
class CopilotMemo:
    memo_id: str
    session_id: str
    title: str
    body: str
    source_turn_ids: list[str] = field(default_factory=list)
    source_snapshot_ids: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=now_utc)
    updated_at: datetime = field(default_factory=now_utc)
    warnings: list[str] = field(default_factory=list)
    source_provider: str = "gamma_copilot"
    origin: str = "copilot_store.memo"
    transformation_note: str | None = "Gamma memo generated from persisted read-only Copilot turns."


@dataclass(frozen=True)
class CopilotArtifactProviderMetadata:
    turn_id: str
    role: str
    reasoning_effort: str | None = None
    requested_provider: str | None = None
    requested_model: str | None = None
    resolved_provider: str | None = None
    resolved_model: str | None = None
    run_id: str | None = None
    terminal_status: str | None = None


@dataclass(frozen=True)
class CopilotArtifact:
    """One authoritative persisted memo/report artifact contract."""

    artifact_id: str
    session_id: str
    artifact_type: str
    template: str
    title: str
    body: str
    source_turn_ids: list[str] = field(default_factory=list)
    source_memo_ids: list[str] = field(default_factory=list)
    source_snapshot_ids: list[str] = field(default_factory=list)
    unavailable_source_turn_ids: list[str] = field(default_factory=list)
    context_fingerprints: list[str] = field(default_factory=list)
    source_backed_claims: list[ResearchClaim] = field(default_factory=list)
    inferred_claims: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    missing_data: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    warning_provenance: list["CopilotReportWarningProvenance"] = field(default_factory=list)
    tool_trace_summary: list["CopilotReportToolTraceSummary"] = field(default_factory=list)
    sources: list[CopilotSourceRef] = field(default_factory=list)
    provider_metadata: list[CopilotArtifactProviderMetadata] = field(default_factory=list)
    created_at: datetime = field(default_factory=now_utc)
    updated_at: datetime = field(default_factory=now_utc)
    source_provider: str = "gamma_copilot"
    origin: str = "copilot_store.artifact"
    transformation_note: str | None = (
        "Gamma artifact generated from persisted read-only Copilot turns; edits preserve the source snapshot."
    )


@dataclass(frozen=True)
class CopilotReportToolTraceSummary:
    tool_name: str
    summary: str
    source_ids: list[str] = field(default_factory=list)
    status: str = "recorded"
    step_id: str | None = None
    event_type: str | None = None
    output_summary: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CopilotReportWarningProvenance:
    warning: str
    source_ids: list[str] = field(default_factory=list)
    tool_name: str | None = None
    step_id: str | None = None
    event_type: str | None = None
    event_id: str | None = None
    sequence: int | None = None


@dataclass(frozen=True)
class CopilotResearchReport:
    report_id: str
    session_id: str
    title: str
    source_turn_ids: list[str] = field(default_factory=list)
    source_memo_ids: list[str] = field(default_factory=list)
    source_backed_claims: list[ResearchClaim] = field(default_factory=list)
    inferred_claims: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    missing_data: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    warning_provenance: list[CopilotReportWarningProvenance] = field(default_factory=list)
    tool_trace_summary: list[CopilotReportToolTraceSummary] = field(default_factory=list)
    sources: list[CopilotSourceRef] = field(default_factory=list)
    generated_at: datetime = field(default_factory=now_utc)
    source_provider: str = "gamma_copilot"
    origin: str = "copilot_report_service.generate_report"
    transformation_note: str | None = "Gamma research report generated from persisted read-only Copilot session traces."


@dataclass(frozen=True)
class CopilotStorageWarning:
    warning_id: str
    record_type: str
    action: str
    message: str
    path: str
    created_at: datetime = field(default_factory=now_utc)


@dataclass(frozen=True)
class CopilotStorageStatus:
    current_schema_version: int
    supported_legacy_versions: list[int] = field(default_factory=list)
    warnings: list[CopilotStorageWarning] = field(default_factory=list)


@dataclass(frozen=True)
class CopilotDeleteResult:
    deleted_id: str
    deleted_type: str
    recoverable: bool
    archived_path: str | None = None
    deleted_counts: dict[str, int] = field(default_factory=dict)


def new_copilot_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"
