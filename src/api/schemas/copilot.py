from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from src.api.schemas.iv import IVSessionStatusResponseModel, IVSurfaceResponseModel
from src.api.schemas.portfolio import (
    PortfolioHistoryResponseModel,
    PortfolioPerformanceResponseModel,
    PortfolioSnapshotModel,
)
from src.api.schemas.research import ResearchAnalyzeResponseModel
from src.api.schemas.risk import RiskComputeResponseModel
from src.models.copilot import (
    CopilotArtifact,
    CopilotArtifactProviderMetadata,
    CopilotArtifactReference,
    CopilotConfirmationState,
    CopilotContextSnapshot,
    CopilotDeleteResult,
    CopilotDraftMutation,
    CopilotEntityResolution,
    CopilotEntityResolutionCandidate,
    CopilotMemo,
    CopilotDiagnostics,
    CopilotModelCapabilities,
    CopilotModelPolicyResolution,
    CopilotMutationApplyResult,
    CopilotMutationDiffEntry,
    CopilotOperatorConfirmationCheckpoint,
    CopilotOperatorPlan,
    CopilotOperatorPlanStep,
    CopilotOperatorProgressEvent,
    CopilotRequestContext,
    CopilotResearchCardRequest,
    CopilotResearchCardResult,
    CopilotResearchActionDefinition,
    CopilotResearchPlan,
    CopilotResearchPlanDomainDecision,
    CopilotResearchPlanDomain,
    CopilotResearchPlanEntity,
    CopilotResearchReport,
    CopilotReportWarningProvenance,
    CopilotReportToolTraceSummary,
    CopilotRunEvent,
    CopilotRunObservability,
    CopilotSafeProviderError,
    CopilotSession,
    CopilotShelfPromotion,
    CopilotShelfPromotionRequest,
    CopilotShelfSourceEntry,
    CopilotStorageStatus,
    CopilotStorageWarning,
    CopilotSynthesisRequest,
    CopilotSynthesisScope,
    CopilotSourceRef,
    CopilotTurn,
    CopilotToolTrace,
    CopilotTraceState,
    MacroCopilotContext,
    ResearchCard,
    ResearchClaim,
    CopilotUsageRecord,
    CopilotWorkingAnalysis,
    CopilotProviderStoragePolicy,
    CopilotProfileCapabilityState,
)


class MacroCountryCompareViewModel(BaseModel):
    """Selección visible en Macro › Country Compare; el servicio la valida de nuevo."""

    country_ids: list[str] = Field(default_factory=list, max_length=20)
    base_country_id: str | None = Field(default=None, max_length=8)
    weo_year: int | None = Field(default=None, ge=1990, le=2100)
    indicator_id: str | None = Field(default=None, max_length=40)


class MacroTradePartnersViewModel(BaseModel):
    """Selección visible en Macro › Trade Partners; el servicio la valida de nuevo."""

    reporter_id: str = Field(max_length=8)
    partner_count: int | None = Field(default=None, ge=1, le=40)
    pinned_partner_code: str | None = Field(default=None, max_length=3)


class MacroCopilotContextModel(BaseModel):
    mode: str = "snapshot"
    region: str = "US"
    timeframe: str = "3M"
    theme: str = "all"
    comparison_region: str | None = None
    country_compare: MacroCountryCompareViewModel | None = None
    trade_partners: MacroTradePartnersViewModel | None = None

    def to_domain(self) -> MacroCopilotContext:
        return MacroCopilotContext(
            mode=self.mode,
            region=self.region,
            timeframe=self.timeframe,
            theme=self.theme,
            comparison_region=self.comparison_region,
            country_compare=self.country_compare.model_dump() if self.country_compare is not None else None,
            trade_partners=self.trade_partners.model_dump() if self.trade_partners is not None else None,
        )


class CopilotPortfolioStateModel(BaseModel):
    snapshot: PortfolioSnapshotModel | None = None
    history: PortfolioHistoryResponseModel | None = None
    performance: PortfolioPerformanceResponseModel | None = None


class CopilotResearchStateModel(BaseModel):
    overview: dict[str, object] | None = None
    result: ResearchAnalyzeResponseModel | None = None
    strategy_result: dict[str, object] | None = None
    strategy_composition: dict[str, object] | None = None
    strategy_lab_handoffs: dict[str, object] | None = None


class CopilotRiskStateModel(BaseModel):
    snapshot: PortfolioSnapshotModel | None = None
    result: RiskComputeResponseModel | None = None


class CopilotIvStateModel(BaseModel):
    surface: IVSurfaceResponseModel | None = None
    session: IVSessionStatusResponseModel | None = None
    # What the Options workbench is showing: submode, selected expiry, strategy
    # legs and payoff, and the realized-vs-implied windows (GUA-20260903-2).
    workbench: dict[str, object] | None = None


class CopilotRequestContextModel(BaseModel):
    current_tab: str = "portfolio"
    workspace_mode: str | None = None
    macro: MacroCopilotContextModel | None = None
    prediction_market_id: str | None = None
    crypto_token_id: str | None = None
    fundamentals_ticker: str | None = None
    fundamentals_state: dict[str, object] | None = None
    commodities_state: dict[str, object] | None = None
    portfolio_state: CopilotPortfolioStateModel | None = None
    research_state: CopilotResearchStateModel | None = None
    strategy_lab_state: dict[str, object] | None = None
    risk_state: CopilotRiskStateModel | None = None
    iv_state: CopilotIvStateModel | None = None
    maritime_state: dict[str, object] | None = None
    idea_id: str | None = Field(default=None, max_length=80)

    def to_domain(self) -> CopilotRequestContext:
        return CopilotRequestContext(
            current_tab=self.current_tab,
            workspace_mode=self.workspace_mode,
            macro=self.macro.to_domain() if self.macro is not None else None,
            prediction_market_id=self.prediction_market_id,
            crypto_token_id=self.crypto_token_id,
            fundamentals_ticker=self.fundamentals_ticker,
            fundamentals_state=self.fundamentals_state,
            commodities_state=self.commodities_state,
            portfolio_state=self.portfolio_state.model_dump(mode="python") if self.portfolio_state is not None else None,
            research_state=self.research_state.model_dump(mode="python") if self.research_state is not None else None,
            strategy_lab_state=self.strategy_lab_state,
            risk_state=self.risk_state.model_dump(mode="python") if self.risk_state is not None else None,
            iv_state=self.iv_state.model_dump(mode="python") if self.iv_state is not None else None,
            maritime_state=self.maritime_state,
            idea_id=self.idea_id,
        )


class CopilotSynthesisScopeModel(BaseModel):
    domain: str
    label: str | None = None
    context_fingerprint: str | None = None
    context: CopilotRequestContextModel = Field(default_factory=CopilotRequestContextModel)

    def to_domain(self) -> CopilotSynthesisScope:
        return CopilotSynthesisScope(
            domain=self.domain,
            label=self.label,
            context_fingerprint=self.context_fingerprint,
            context=self.context.to_domain(),
        )


class CopilotSynthesisRequestModel(BaseModel):
    active_tab: str | None = None
    included_scopes: list[CopilotSynthesisScopeModel] = Field(default_factory=list)

    def to_domain(self) -> CopilotSynthesisRequest:
        return CopilotSynthesisRequest(
            active_tab=self.active_tab,
            included_scopes=[item.to_domain() for item in self.included_scopes],
        )


class CopilotResearchCardRequestModel(BaseModel):
    domain: str
    prompt: str | None = None
    previous_response_id: str | None = None
    user_session_id: str | None = None
    context_fingerprint: str | None = None
    session_title: str | None = None
    reasoning_effort: str | None = None
    selected_profile: str | None = None
    role: str = "research_agent"
    selected_scope_domains: list[str] = Field(default_factory=list)
    requested_provider: str | None = None
    requested_model: str | None = None
    # Optional client-supplied run id for streamed runs so Stop can target the
    # run before the first event arrives. The server generates one when omitted.
    run_id: str | None = None
    # Reconnect cursor. Only events with a greater sequence are replayed.
    last_seen_sequence: int | None = Field(default=None, ge=-1)
    context: CopilotRequestContextModel = Field(default_factory=CopilotRequestContextModel)
    synthesis: CopilotSynthesisRequestModel | None = None
    # Continue tras un corte por max_output_tokens pide "expanded"; el techo lo fija el servidor
    # (GUA-20261021-6).
    output_budget: Literal["standard", "expanded"] | None = None

    def to_domain(self) -> CopilotResearchCardRequest:
        return CopilotResearchCardRequest(
            domain=self.domain,
            prompt=self.prompt,
            previous_response_id=self.previous_response_id,
            user_session_id=self.user_session_id,
            context_fingerprint=self.context_fingerprint,
            session_title=self.session_title,
            reasoning_effort=self.reasoning_effort,
            selected_profile=self.selected_profile,
            role=self.role,
            selected_scope_domains=list(self.selected_scope_domains),
            requested_provider=self.requested_provider,
            requested_model=self.requested_model,
            context=self.context.to_domain(),
            synthesis=self.synthesis.to_domain() if self.synthesis is not None else None,
            output_budget=self.output_budget,
        )


class CopilotSourceRefModel(BaseModel):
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
    navigation_context: dict[str, str] = Field(default_factory=dict)

    @classmethod
    def from_domain(cls, row: CopilotSourceRef) -> "CopilotSourceRefModel":
        return cls(**row.__dict__)


class CopilotToolTraceModel(BaseModel):
    tool_name: str
    summary: str
    arguments: dict[str, object] = Field(default_factory=dict)
    source_ids: list[str] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, row: CopilotToolTrace) -> "CopilotToolTraceModel":
        return cls(**row.__dict__)


class CopilotOperatorProgressEventModel(BaseModel):
    run_id: str
    event_id: str
    sequence: int
    event_type: str
    timestamp: datetime
    step_id: str | None = None
    tool_id: str | None = None
    title: str | None = None
    message: str | None = None
    payload: dict[str, object] = Field(default_factory=dict)
    source_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, row: CopilotOperatorProgressEvent) -> "CopilotOperatorProgressEventModel":
        return cls(
            run_id=row.run_id,
            event_id=row.event_id,
            sequence=row.sequence,
            event_type=row.event_type,
            timestamp=row.timestamp,
            step_id=row.step_id,
            tool_id=row.tool_id,
            title=row.title,
            message=row.message,
            payload=dict(row.payload),
            source_ids=list(row.source_ids),
            warnings=list(row.warnings),
        )


class ResearchClaimModel(BaseModel):
    claim: str
    evidence_refs: list[str] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, row: ResearchClaim) -> "ResearchClaimModel":
        return cls(**row.__dict__)


class ResearchCardModel(BaseModel):
    title: str
    hypothesis: str
    rationale: str
    required_data: list[str] = Field(default_factory=list)
    proposed_test: str
    confounders: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)
    source_backed_claims: list[ResearchClaimModel] = Field(default_factory=list)
    inferred_claims: list[str] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, row: ResearchCard) -> "ResearchCardModel":
        return cls(
            title=row.title,
            hypothesis=row.hypothesis,
            rationale=row.rationale,
            required_data=list(row.required_data),
            proposed_test=row.proposed_test,
            confounders=list(row.confounders),
            next_steps=list(row.next_steps),
            caveats=list(row.caveats),
            source_backed_claims=[ResearchClaimModel.from_domain(item) for item in row.source_backed_claims],
            inferred_claims=list(row.inferred_claims),
        )


class CopilotResearchCardResponseModel(BaseModel):
    domain: str
    current_tab: str
    status: str
    provider: str
    model: str | None = None
    response_id: str | None = None
    message: str | None = None
    card: ResearchCardModel | None = None
    sources: list[CopilotSourceRefModel] = Field(default_factory=list)
    tool_traces: list[CopilotToolTraceModel] = Field(default_factory=list)
    operator_events: list[CopilotOperatorProgressEventModel] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    research_plan: dict[str, object] | None = None
    context_contracts: list[dict[str, object]] = Field(default_factory=list)
    context_budget: dict[str, object] = Field(default_factory=dict)
    model_resolution: CopilotModelPolicyResolutionModel | None = None
    usage: "CopilotUsageRecordModel" = Field(
        default_factory=lambda: CopilotUsageRecordModel()
    )
    observability: CopilotRunObservabilityModel = Field(
        default_factory=lambda: CopilotRunObservabilityModel()
    )
    safe_provider_error: CopilotSafeProviderErrorModel | None = None
    proposal_ids: list[str] = Field(default_factory=list)
    proposals: list["CopilotDraftMutationModel"] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, row: CopilotResearchCardResult) -> "CopilotResearchCardResponseModel":
        return cls(
            domain=row.domain,
            current_tab=row.current_tab,
            status=row.status,
            provider=row.provider,
            model=row.model,
            response_id=row.response_id,
            message=row.message,
            card=ResearchCardModel.from_domain(row.card) if row.card is not None else None,
            sources=[CopilotSourceRefModel.from_domain(item) for item in row.sources],
            tool_traces=[CopilotToolTraceModel.from_domain(item) for item in row.tool_traces],
            operator_events=[CopilotOperatorProgressEventModel.from_domain(item) for item in row.operator_events],
            warnings=list(row.warnings),
            research_plan=(
                CopilotResearchPlanModel.from_domain(row.research_plan).model_dump(mode="json")
                if row.research_plan is not None
                else None
            ),
            context_contracts=[item.to_dict() for item in row.context_contracts],
            context_budget=dict(row.context_budget),
            model_resolution=(
                CopilotModelPolicyResolutionModel.from_domain(row.model_resolution)
                if row.model_resolution
                else None
            ),
            usage=CopilotUsageRecordModel.from_domain(row.usage),
            observability=CopilotRunObservabilityModel.from_domain(row.observability),
            safe_provider_error=(
                CopilotSafeProviderErrorModel.from_domain(row.safe_provider_error)
                if row.safe_provider_error
                else None
            ),
            proposal_ids=list(row.proposal_ids),
            proposals=[CopilotDraftMutationModel.from_domain(item) for item in row.proposals],
        )


class CopilotModelCapabilitiesModel(BaseModel):
    structured_output: bool
    tool_use: bool
    streaming: bool
    reasoning: bool
    cancellation: bool
    provider_storage: bool

    @classmethod
    def from_domain(cls, row: CopilotModelCapabilities) -> "CopilotModelCapabilitiesModel":
        return cls(**row.__dict__)


class CopilotProviderStoragePolicyModel(BaseModel):
    policy_version: str
    requested: str
    effective: str
    status: str
    reason: str

    @classmethod
    def from_domain(
        cls,
        row: CopilotProviderStoragePolicy,
    ) -> "CopilotProviderStoragePolicyModel":
        return cls(**row.__dict__)


class CopilotModelPolicyResolutionModel(BaseModel):
    policy_version: str
    selected_profile: str
    resolved_profile: str
    selection_source: str
    status: str
    provider: str
    model: str | None = None
    reasoning_mode: str
    reasoning_effort: str | None = None
    orchestration_path: str
    capabilities: CopilotModelCapabilitiesModel
    routing_reason: str
    provider_storage: CopilotProviderStoragePolicyModel
    degradation_reason: str | None = None

    @classmethod
    def from_domain(
        cls,
        row: CopilotModelPolicyResolution,
    ) -> "CopilotModelPolicyResolutionModel":
        return cls(
            policy_version=row.policy_version,
            selected_profile=row.selected_profile,
            resolved_profile=row.resolved_profile,
            selection_source=row.selection_source,
            status=row.status,
            provider=row.provider,
            model=row.model,
            reasoning_mode=row.reasoning_mode,
            reasoning_effort=row.reasoning_effort,
            orchestration_path=row.orchestration_path,
            capabilities=CopilotModelCapabilitiesModel.from_domain(row.capabilities),
            routing_reason=row.routing_reason,
            provider_storage=CopilotProviderStoragePolicyModel.from_domain(
                row.provider_storage
            ),
            degradation_reason=row.degradation_reason,
        )


class CopilotSafeProviderErrorModel(BaseModel):
    category: str
    diagnostic_id: str
    message: str
    guidance: str
    retryable: bool
    created_at: datetime

    @classmethod
    def from_domain(
        cls,
        row: CopilotSafeProviderError,
    ) -> "CopilotSafeProviderErrorModel":
        return cls(**row.__dict__)


class CopilotRunObservabilityModel(BaseModel):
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

    @classmethod
    def from_domain(
        cls,
        row: CopilotRunObservability,
    ) -> "CopilotRunObservabilityModel":
        return cls(**row.__dict__)


class CopilotShelfSourceEntryModel(BaseModel):
    turn_index: int
    prompt: str
    response_id: str | None = None

    def to_domain(self) -> CopilotShelfSourceEntry:
        return CopilotShelfSourceEntry(**self.model_dump(mode="python"))


class CopilotShelfPromotionRequestModel(BaseModel):
    source_session_id: str
    source_domain: str
    context_fingerprint: str | None = None
    entries: list[CopilotShelfSourceEntryModel] = Field(default_factory=list)
    selected_scope_domains: list[str] = Field(default_factory=list)
    role: str = "research_agent"
    selected_profile: str | None = None

    def to_domain(self) -> CopilotShelfPromotionRequest:
        return CopilotShelfPromotionRequest(
            source_session_id=self.source_session_id,
            source_domain=self.source_domain,
            context_fingerprint=self.context_fingerprint,
            entries=[item.to_domain() for item in self.entries],
            selected_scope_domains=list(self.selected_scope_domains),
            role=self.role,
            selected_profile=self.selected_profile,
        )


class CopilotShelfPromotionModel(BaseModel):
    promotion_id: str
    contract_version: str
    status: str
    source_session_id: str
    source_domain: str
    source_turn_ids: list[str] = Field(default_factory=list)
    source_snapshot_ids: list[str] = Field(default_factory=list)
    context_fingerprint: str | None = None
    context_contract_versions: list[str] = Field(default_factory=list)
    selected_scope_domains: list[str] = Field(default_factory=list)
    role: str
    selected_profile: str | None = None
    message: str
    already_promoted: bool
    created_at: datetime

    @classmethod
    def from_domain(cls, row: CopilotShelfPromotion) -> "CopilotShelfPromotionModel":
        return cls(**row.__dict__)


class CopilotProfileCapabilityStateModel(BaseModel):
    profile: str
    status: str
    provider: str
    model: str | None = None
    capabilities: CopilotModelCapabilitiesModel
    guidance: str | None = None

    @classmethod
    def from_domain(
        cls,
        row: CopilotProfileCapabilityState,
    ) -> "CopilotProfileCapabilityStateModel":
        return cls(
            profile=row.profile,
            status=row.status,
            provider=row.provider,
            model=row.model,
            capabilities=CopilotModelCapabilitiesModel.from_domain(row.capabilities),
            guidance=row.guidance,
        )


class CopilotDiagnosticsModel(BaseModel):
    provider_state: str
    provider: str
    provider_label: str
    model_policy_version: str
    profiles: list[CopilotProfileCapabilityStateModel] = Field(default_factory=list)
    default_resolution: CopilotModelPolicyResolutionModel
    operator_resolution: CopilotModelPolicyResolutionModel
    local_storage: str
    provider_storage: CopilotProviderStoragePolicyModel
    last_error: CopilotSafeProviderErrorModel | None = None

    @classmethod
    def from_domain(cls, row: CopilotDiagnostics) -> "CopilotDiagnosticsModel":
        return cls(
            provider_state=row.provider_state,
            provider=row.provider,
            provider_label=row.provider_label,
            model_policy_version=row.model_policy_version,
            profiles=[
                CopilotProfileCapabilityStateModel.from_domain(item)
                for item in row.profiles
            ],
            default_resolution=CopilotModelPolicyResolutionModel.from_domain(
                row.default_resolution
            ),
            operator_resolution=CopilotModelPolicyResolutionModel.from_domain(
                row.operator_resolution
            ),
            local_storage=row.local_storage,
            provider_storage=CopilotProviderStoragePolicyModel.from_domain(
                row.provider_storage
            ),
            last_error=(
                CopilotSafeProviderErrorModel.from_domain(row.last_error)
                if row.last_error
                else None
            ),
        )


class CopilotRunEventModel(BaseModel):
    run_id: str
    sequence: int
    event: str
    timestamp: datetime
    data: dict[str, object] = Field(default_factory=dict)
    result: CopilotResearchCardResponseModel | None = None

    @classmethod
    def from_domain(cls, row: CopilotRunEvent) -> "CopilotRunEventModel":
        return cls(
            run_id=row.run_id,
            sequence=row.sequence,
            event=row.event_type,
            timestamp=row.timestamp,
            data=dict(row.data),
            result=CopilotResearchCardResponseModel.from_domain(row.result) if row.result is not None else None,
        )


class CopilotRunCancelResponseModel(BaseModel):
    run_id: str
    found: bool
    cancelled: bool
    status: str


class CopilotResearchPlanEntityModel(BaseModel):
    kind: str
    id: str
    label: str | None = None
    confidence: float | None = None

    @classmethod
    def from_domain(cls, row: CopilotResearchPlanEntity) -> "CopilotResearchPlanEntityModel":
        return cls(**row.__dict__)


class CopilotEntityResolutionCandidateModel(BaseModel):
    kind: str
    id: str
    label: str
    provider_id: str | None = None
    exchange: str | None = None
    source_provider: str
    origin: str
    confidence: float | None = None
    match_reason: str | None = None

    @classmethod
    def from_domain(
        cls,
        row: CopilotEntityResolutionCandidate,
    ) -> "CopilotEntityResolutionCandidateModel":
        return cls(**row.__dict__)


class CopilotEntityResolutionModel(BaseModel):
    status: str
    query: str | None = None
    kind: str
    resolved: CopilotEntityResolutionCandidateModel | None = None
    candidates: list[CopilotEntityResolutionCandidateModel] = Field(default_factory=list)
    method: str
    source_provider: str
    origin: str
    model_proposal: str | None = None
    proposal_provider: str | None = None
    proposal_model: str | None = None
    proposal_confidence: float | None = None
    warnings: list[str] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, row: CopilotEntityResolution) -> "CopilotEntityResolutionModel":
        return cls(
            status=row.status,
            query=row.query,
            kind=row.kind,
            resolved=(
                CopilotEntityResolutionCandidateModel.from_domain(row.resolved)
                if row.resolved is not None
                else None
            ),
            candidates=[
                CopilotEntityResolutionCandidateModel.from_domain(item)
                for item in row.candidates
            ],
            method=row.method,
            source_provider=row.source_provider,
            origin=row.origin,
            model_proposal=row.model_proposal,
            proposal_provider=row.proposal_provider,
            proposal_model=row.proposal_model,
            proposal_confidence=row.proposal_confidence,
            warnings=list(row.warnings),
        )


class CopilotResearchPlanDomainModel(BaseModel):
    domain: str
    depth: str
    reason: str
    action_type: str
    planned_tools: list[str] = Field(default_factory=list)
    required_context: list[str] = Field(default_factory=list)
    estimated_tool_calls: int = 0
    estimated_provider_calls: int = 0
    estimated_latency_ms: int = 0

    @classmethod
    def from_domain(cls, row: CopilotResearchPlanDomain) -> "CopilotResearchPlanDomainModel":
        return cls(
            domain=row.domain,
            depth=row.depth,
            reason=row.reason,
            action_type=row.action_type,
            planned_tools=list(row.planned_tools),
            required_context=list(row.required_context),
            estimated_tool_calls=row.estimated_tool_calls,
            estimated_provider_calls=row.estimated_provider_calls,
            estimated_latency_ms=row.estimated_latency_ms,
        )


class CopilotResearchPlanDomainDecisionModel(BaseModel):
    domain: str
    used: bool
    reason: str
    classification: str = "irrelevant"
    selected_depth: str | None = None
    planned_tools: list[str] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, row: CopilotResearchPlanDomainDecision) -> "CopilotResearchPlanDomainDecisionModel":
        return cls(**row.__dict__)


class CopilotResearchPlanModel(BaseModel):
    intent: str
    target_entities: list[CopilotResearchPlanEntityModel] = Field(default_factory=list)
    entity_resolution: CopilotEntityResolutionModel | None = None
    depth_profile: str
    domain_plan: list[CopilotResearchPlanDomainModel] = Field(default_factory=list)
    domain_decisions: list[CopilotResearchPlanDomainDecisionModel] = Field(default_factory=list)
    max_tool_calls: int = 0
    max_provider_calls: int = 0
    max_elapsed_ms: int = 0
    requires_confirmation: bool
    expected_artifacts: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    generated_at: datetime
    source_provider: str
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: CopilotResearchPlan) -> "CopilotResearchPlanModel":
        return cls(
            intent=row.intent,
            target_entities=[CopilotResearchPlanEntityModel.from_domain(item) for item in row.target_entities],
            entity_resolution=(
                CopilotEntityResolutionModel.from_domain(row.entity_resolution)
                if row.entity_resolution is not None
                else None
            ),
            depth_profile=row.depth_profile,
            domain_plan=[CopilotResearchPlanDomainModel.from_domain(item) for item in row.domain_plan],
            domain_decisions=[CopilotResearchPlanDomainDecisionModel.from_domain(item) for item in row.domain_decisions],
            max_tool_calls=row.max_tool_calls,
            max_provider_calls=row.max_provider_calls,
            max_elapsed_ms=row.max_elapsed_ms,
            requires_confirmation=row.requires_confirmation,
            expected_artifacts=list(row.expected_artifacts),
            warnings=list(row.warnings),
            generated_at=row.generated_at,
            source_provider=row.source_provider,
            origin=row.origin,
            transformation_note=row.transformation_note,
        )


class CopilotResearchActionDefinitionModel(BaseModel):
    tool_id: str
    domains: list[str] = Field(default_factory=list)
    action_type: str
    description: str
    input_schema: dict[str, object] = Field(default_factory=dict)
    output_schema: dict[str, object] = Field(default_factory=dict)
    read_only: bool = True
    mutates_local_state: bool = False
    requires_confirmation: bool = False
    external_provider: str | None = None
    timeout_seconds: float = 30.0
    request_limit: int = 1
    failure_modes: list[str] = Field(default_factory=list)
    permission_policy: str = "automatic"
    provenance_behavior: str
    retry_policy: str
    can_call_external_providers: bool = False
    test_coverage_owner: str | None = None

    @classmethod
    def from_domain(cls, row: CopilotResearchActionDefinition) -> "CopilotResearchActionDefinitionModel":
        return cls(
            tool_id=row.tool_id,
            domains=list(row.domains),
            action_type=row.action_type,
            description=row.description,
            input_schema=dict(row.input_schema),
            output_schema=dict(row.output_schema),
            read_only=row.read_only,
            mutates_local_state=row.mutates_local_state,
            requires_confirmation=row.requires_confirmation,
            external_provider=row.external_provider,
            timeout_seconds=row.timeout_seconds,
            request_limit=row.request_limit,
            failure_modes=list(row.failure_modes),
            permission_policy=row.permission_policy,
            provenance_behavior=row.provenance_behavior,
            retry_policy=row.retry_policy,
            can_call_external_providers=row.can_call_external_providers,
            test_coverage_owner=row.test_coverage_owner,
        )


class CopilotOperatorPlanStepModel(BaseModel):
    step_id: str
    order: int
    title: str
    domain: str
    action_type: str
    tool_id: str | None = None
    status: str = "planned"
    permission_policy: str = "automatic"
    requires_confirmation: bool = False
    expected_artifacts: list[str] = Field(default_factory=list)
    rationale: str | None = None
    stop_conditions: list[str] = Field(default_factory=list)
    estimated_latency_ms: int = 0
    warnings: list[str] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, row: CopilotOperatorPlanStep) -> "CopilotOperatorPlanStepModel":
        return cls(
            step_id=row.step_id,
            order=row.order,
            title=row.title,
            domain=row.domain,
            action_type=row.action_type,
            tool_id=row.tool_id,
            status=row.status,
            permission_policy=row.permission_policy,
            requires_confirmation=row.requires_confirmation,
            expected_artifacts=list(row.expected_artifacts),
            rationale=row.rationale,
            stop_conditions=list(row.stop_conditions),
            estimated_latency_ms=row.estimated_latency_ms,
            warnings=list(row.warnings),
        )


class CopilotOperatorConfirmationCheckpointModel(BaseModel):
    checkpoint_id: str
    after_step_id: str
    reason: str
    required_for_tool_ids: list[str] = Field(default_factory=list)
    default_policy: str = "confirmation_required"

    @classmethod
    def from_domain(
        cls,
        row: CopilotOperatorConfirmationCheckpoint,
    ) -> "CopilotOperatorConfirmationCheckpointModel":
        return cls(
            checkpoint_id=row.checkpoint_id,
            after_step_id=row.after_step_id,
            reason=row.reason,
            required_for_tool_ids=list(row.required_for_tool_ids),
            default_policy=row.default_policy,
        )


class CopilotOperatorPlanModel(BaseModel):
    intent: str
    target_entities: list[CopilotResearchPlanEntityModel] = Field(default_factory=list)
    depth_profile: str
    role: str = "research_operator"
    research_plan: CopilotResearchPlanModel | None = None
    steps: list[CopilotOperatorPlanStepModel] = Field(default_factory=list)
    confirmation_checkpoints: list[CopilotOperatorConfirmationCheckpointModel] = Field(default_factory=list)
    max_tool_calls: int = 0
    max_provider_calls: int = 0
    max_elapsed_ms: int = 0
    requires_confirmation: bool = False
    expected_artifacts: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    generated_at: datetime
    source_provider: str
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: CopilotOperatorPlan) -> "CopilotOperatorPlanModel":
        return cls(
            intent=row.intent,
            target_entities=[CopilotResearchPlanEntityModel.from_domain(item) for item in row.target_entities],
            depth_profile=row.depth_profile,
            role=row.role,
            research_plan=CopilotResearchPlanModel.from_domain(row.research_plan) if row.research_plan else None,
            steps=[CopilotOperatorPlanStepModel.from_domain(item) for item in row.steps],
            confirmation_checkpoints=[
                CopilotOperatorConfirmationCheckpointModel.from_domain(item)
                for item in row.confirmation_checkpoints
            ],
            max_tool_calls=row.max_tool_calls,
            max_provider_calls=row.max_provider_calls,
            max_elapsed_ms=row.max_elapsed_ms,
            requires_confirmation=row.requires_confirmation,
            expected_artifacts=list(row.expected_artifacts),
            warnings=list(row.warnings),
            generated_at=row.generated_at,
            source_provider=row.source_provider,
            origin=row.origin,
            transformation_note=row.transformation_note,
        )


class CopilotSessionModel(BaseModel):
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
    warnings: list[str] = Field(default_factory=list)
    archived_at: datetime | None = None
    data_mode: str | None = None

    @classmethod
    def from_domain(cls, row: CopilotSession) -> "CopilotSessionModel":
        return cls(**row.__dict__)


class CopilotTurnModel(BaseModel):
    turn_id: str
    session_id: str
    turn_index: int
    domain: str
    prompt: str
    context_snapshot_id: str
    result: CopilotResearchCardResponseModel
    created_at: datetime
    role: str = "research_agent"
    reasoning_effort: str | None = None
    selected_profile: str | None = None
    selected_scope_domains: list[str] = Field(default_factory=list)
    context_fingerprint: str | None = None
    requested_provider: str | None = None
    requested_model: str | None = None
    resolved_provider: str | None = None
    resolved_model: str | None = None
    run_id: str | None = None
    terminal_status: str | None = None
    cancellation_outcome: str | None = None
    cancellation_boundary: str | None = None
    model_resolution: CopilotModelPolicyResolutionModel | None = None
    observability: CopilotRunObservabilityModel = Field(
        default_factory=CopilotRunObservabilityModel
    )
    safe_provider_error: CopilotSafeProviderErrorModel | None = None
    usage: "CopilotUsageRecordModel" = Field(default_factory=lambda: CopilotUsageRecordModel())
    research_plan: CopilotResearchPlanModel | None = None
    operator_plan: CopilotOperatorPlanModel | None = None
    run_events: list[CopilotRunEventModel] = Field(default_factory=list)
    confirmations: list["CopilotConfirmationStateModel"] = Field(default_factory=list)
    artifact_refs: list["CopilotArtifactReferenceModel"] = Field(default_factory=list)
    mutation_refs: list["CopilotArtifactReferenceModel"] = Field(default_factory=list)
    trace_state: "CopilotTraceStateModel" = Field(default_factory=lambda: CopilotTraceStateModel())

    @classmethod
    def from_domain(cls, row: CopilotTurn) -> "CopilotTurnModel":
        return cls(
            turn_id=row.turn_id,
            session_id=row.session_id,
            turn_index=row.turn_index,
            domain=row.domain,
            prompt=row.prompt,
            context_snapshot_id=row.context_snapshot_id,
            result=CopilotResearchCardResponseModel.from_domain(row.result),
            created_at=row.created_at,
            role=row.role,
            reasoning_effort=row.reasoning_effort,
            selected_profile=row.selected_profile,
            selected_scope_domains=list(row.selected_scope_domains),
            context_fingerprint=row.context_fingerprint,
            requested_provider=row.requested_provider,
            requested_model=row.requested_model,
            resolved_provider=row.resolved_provider,
            resolved_model=row.resolved_model,
            run_id=row.run_id,
            terminal_status=row.terminal_status,
            cancellation_outcome=row.cancellation_outcome,
            cancellation_boundary=row.cancellation_boundary,
            model_resolution=(
                CopilotModelPolicyResolutionModel.from_domain(row.model_resolution)
                if row.model_resolution
                else None
            ),
            observability=CopilotRunObservabilityModel.from_domain(row.observability),
            safe_provider_error=(
                CopilotSafeProviderErrorModel.from_domain(row.safe_provider_error)
                if row.safe_provider_error
                else None
            ),
            usage=CopilotUsageRecordModel.from_domain(row.usage),
            research_plan=CopilotResearchPlanModel.from_domain(row.research_plan) if row.research_plan else None,
            operator_plan=CopilotOperatorPlanModel.from_domain(row.operator_plan) if row.operator_plan else None,
            run_events=[CopilotRunEventModel.from_domain(item) for item in row.run_events],
            confirmations=[CopilotConfirmationStateModel.from_domain(item) for item in row.confirmations],
            artifact_refs=[CopilotArtifactReferenceModel.from_domain(item) for item in row.artifact_refs],
            mutation_refs=[CopilotArtifactReferenceModel.from_domain(item) for item in row.mutation_refs],
            trace_state=CopilotTraceStateModel.from_domain(row.trace_state),
        )


class CopilotSessionDetailModel(BaseModel):
    session: CopilotSessionModel
    turns: list[CopilotTurnModel] = Field(default_factory=list)
    memos: list["CopilotMemoModel"] = Field(default_factory=list)
    context_snapshots: list["CopilotContextSnapshotModel"] = Field(default_factory=list)
    artifacts: list["CopilotArtifactModel"] = Field(default_factory=list)
    mutations: list["CopilotDraftMutationModel"] = Field(default_factory=list)
    working_analyses: list["CopilotWorkingAnalysisModel"] = Field(default_factory=list)
    storage_warnings: list["CopilotStorageWarningModel"] = Field(default_factory=list)


class CopilotUsageRecordModel(BaseModel):
    input_tokens: int | None = None
    output_tokens: int | None = None
    reasoning_tokens: int | None = None
    total_tokens: int | None = None
    cache_read_tokens: int | None = None
    cache_write_tokens: int | None = None
    provider_calls: int | None = None
    tool_calls: int | None = None
    raw: dict[str, object] = Field(default_factory=dict)

    @classmethod
    def from_domain(cls, row: CopilotUsageRecord) -> "CopilotUsageRecordModel":
        return cls(**row.__dict__)


class CopilotConfirmationStateModel(BaseModel):
    checkpoint_id: str
    status: str
    required_for_tool_ids: list[str] = Field(default_factory=list)
    mutation_id: str | None = None
    confirmation_token: str | None = None
    rollback_snapshot_id: str | None = None
    context_fingerprint: str | None = None
    proposal_hash: str | None = None
    created_at: datetime | None = None
    expires_at: datetime | None = None
    resolved_at: datetime | None = None
    warnings: list[str] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, row: CopilotConfirmationState) -> "CopilotConfirmationStateModel":
        return cls(**row.__dict__)


class CopilotArtifactReferenceModel(BaseModel):
    artifact_id: str
    artifact_type: str
    status: str = "created"
    mutation_id: str | None = None
    rollback_snapshot_id: str | None = None

    @classmethod
    def from_domain(cls, row: CopilotArtifactReference) -> "CopilotArtifactReferenceModel":
        return cls(**row.__dict__)


class CopilotTraceStateModel(BaseModel):
    event_count: int = 0
    tool_trace_count: int = 0
    operator_event_count: int = 0
    source_count: int = 0
    warning_count: int = 0
    bounded: bool = True
    replay_complete: bool = True

    @classmethod
    def from_domain(cls, row: CopilotTraceState) -> "CopilotTraceStateModel":
        return cls(**row.__dict__)


class CopilotContextSnapshotModel(BaseModel):
    snapshot_id: str
    domain: str
    context_fingerprint: str | None = None
    current_tab: str
    workspace_mode: str | None = None
    summary: dict[str, object] = Field(default_factory=dict)
    request_context: dict[str, object] = Field(default_factory=dict)
    selected_scope_domains: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime
    read_only_safety: dict[str, object] = Field(default_factory=dict)
    context_contract: dict[str, object] = Field(default_factory=dict)

    @classmethod
    def from_domain(cls, row: CopilotContextSnapshot) -> "CopilotContextSnapshotModel":
        return cls(**row.__dict__)


class CopilotWorkingAnalysisModel(BaseModel):
    analysis_id: str
    session_id: str
    run_id: str | None = None
    tool_id: str
    domain: str
    analysis_type: str
    title: str
    status: str
    state_scope: str
    entity: dict[str, object] = Field(default_factory=dict)
    inputs: dict[str, object] = Field(default_factory=dict)
    outputs: dict[str, object] = Field(default_factory=dict)
    source_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    context_fingerprint: str | None = None
    owning_tab: str
    owning_mode: str
    materialization: dict[str, object] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
    expires_at: datetime | None = None
    materialized_at: datetime | None = None
    discarded_at: datetime | None = None
    read_only_safety: dict[str, object] = Field(default_factory=dict)
    source_provider: str
    origin: str
    transformation_note: str | None = None
    contract_version: str

    @classmethod
    def from_domain(cls, row: CopilotWorkingAnalysis) -> "CopilotWorkingAnalysisModel":
        return cls(**row.__dict__)


class CopilotArtifactProviderMetadataModel(BaseModel):
    turn_id: str
    role: str
    reasoning_effort: str | None = None
    requested_provider: str | None = None
    requested_model: str | None = None
    resolved_provider: str | None = None
    resolved_model: str | None = None
    run_id: str | None = None
    terminal_status: str | None = None

    @classmethod
    def from_domain(
        cls,
        row: CopilotArtifactProviderMetadata,
    ) -> "CopilotArtifactProviderMetadataModel":
        return cls(**row.__dict__)


class CopilotArtifactModel(BaseModel):
    artifact_id: str
    session_id: str
    artifact_type: str
    template: str
    title: str
    body: str
    source_turn_ids: list[str] = Field(default_factory=list)
    source_memo_ids: list[str] = Field(default_factory=list)
    source_snapshot_ids: list[str] = Field(default_factory=list)
    unavailable_source_turn_ids: list[str] = Field(default_factory=list)
    context_fingerprints: list[str] = Field(default_factory=list)
    source_backed_claims: list[ResearchClaimModel] = Field(default_factory=list)
    inferred_claims: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    missing_data: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    warning_provenance: list["CopilotReportWarningProvenanceModel"] = Field(default_factory=list)
    tool_trace_summary: list["CopilotReportToolTraceSummaryModel"] = Field(default_factory=list)
    sources: list[CopilotSourceRefModel] = Field(default_factory=list)
    provider_metadata: list[CopilotArtifactProviderMetadataModel] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    source_provider: str
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: CopilotArtifact) -> "CopilotArtifactModel":
        return cls(
            artifact_id=row.artifact_id,
            session_id=row.session_id,
            artifact_type=row.artifact_type,
            template=row.template,
            title=row.title,
            body=row.body,
            source_turn_ids=list(row.source_turn_ids),
            source_memo_ids=list(row.source_memo_ids),
            source_snapshot_ids=list(row.source_snapshot_ids),
            unavailable_source_turn_ids=list(row.unavailable_source_turn_ids),
            context_fingerprints=list(row.context_fingerprints),
            source_backed_claims=[ResearchClaimModel.from_domain(item) for item in row.source_backed_claims],
            inferred_claims=list(row.inferred_claims),
            assumptions=list(row.assumptions),
            missing_data=list(row.missing_data),
            warnings=list(row.warnings),
            warning_provenance=[
                CopilotReportWarningProvenanceModel.from_domain(item)
                for item in row.warning_provenance
            ],
            tool_trace_summary=[
                CopilotReportToolTraceSummaryModel.from_domain(item)
                for item in row.tool_trace_summary
            ],
            sources=[CopilotSourceRefModel.from_domain(item) for item in row.sources],
            provider_metadata=[
                CopilotArtifactProviderMetadataModel.from_domain(item)
                for item in row.provider_metadata
            ],
            created_at=row.created_at,
            updated_at=row.updated_at,
            source_provider=row.source_provider,
            origin=row.origin,
            transformation_note=row.transformation_note,
        )


class CopilotStorageWarningModel(BaseModel):
    warning_id: str
    record_type: str
    action: str
    message: str
    path: str
    created_at: datetime

    @classmethod
    def from_domain(cls, row: CopilotStorageWarning) -> "CopilotStorageWarningModel":
        return cls(**row.__dict__)


class CopilotStorageStatusModel(BaseModel):
    current_schema_version: int
    supported_legacy_versions: list[int] = Field(default_factory=list)
    warnings: list[CopilotStorageWarningModel] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, row: CopilotStorageStatus) -> "CopilotStorageStatusModel":
        return cls(
            current_schema_version=row.current_schema_version,
            supported_legacy_versions=list(row.supported_legacy_versions),
            warnings=[CopilotStorageWarningModel.from_domain(item) for item in row.warnings],
        )


class CopilotDeleteResultModel(BaseModel):
    deleted_id: str
    deleted_type: str
    recoverable: bool
    archived_path: str | None = None
    deleted_counts: dict[str, int] = Field(default_factory=dict)

    @classmethod
    def from_domain(cls, row: CopilotDeleteResult) -> "CopilotDeleteResultModel":
        return cls(**row.__dict__)


class CopilotSessionUpdateRequestModel(BaseModel):
    title: str = Field(min_length=1, max_length=96)
    expected_updated_at: datetime | None = None


class CopilotSessionCreateRequestModel(BaseModel):
    """Request one authoritative empty session.

    `session_id` is optional and idempotent: repeating the same id reattaches to
    the blank session instead of creating a duplicate.
    """

    title: str | None = Field(default=None, max_length=96)
    session_id: str | None = Field(default=None, max_length=128)


class CopilotArtifactCreateRequestModel(BaseModel):
    artifact_type: str
    template: str
    title: str | None = Field(default=None, max_length=140)
    body: str | None = None
    source_turn_ids: list[str] = Field(default_factory=list)
    source_memo_ids: list[str] = Field(default_factory=list)


class CopilotArtifactUpdateRequestModel(BaseModel):
    title: str | None = Field(default=None, max_length=140)
    body: str | None = None
    expected_updated_at: datetime | None = None


class CopilotArtifactDuplicateRequestModel(BaseModel):
    title: str | None = Field(default=None, max_length=140)


class CopilotMemoModel(BaseModel):
    memo_id: str
    session_id: str
    title: str
    body: str
    source_turn_ids: list[str] = Field(default_factory=list)
    source_snapshot_ids: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    warnings: list[str] = Field(default_factory=list)
    source_provider: str
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: CopilotMemo) -> "CopilotMemoModel":
        return cls(**row.__dict__)


class CopilotMemoCreateRequestModel(BaseModel):
    session_id: str
    title: str | None = None
    notes: str | None = None
    source_turn_ids: list[str] = Field(default_factory=list)


class CopilotMemoUpdateRequestModel(BaseModel):
    title: str | None = None
    body: str | None = None


class CopilotReportToolTraceSummaryModel(BaseModel):
    tool_name: str
    summary: str
    source_ids: list[str] = Field(default_factory=list)
    status: str = "recorded"
    step_id: str | None = None
    event_type: str | None = None
    output_summary: dict[str, object] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, row: CopilotReportToolTraceSummary) -> "CopilotReportToolTraceSummaryModel":
        return cls(**row.__dict__)


class CopilotReportWarningProvenanceModel(BaseModel):
    warning: str
    source_ids: list[str] = Field(default_factory=list)
    tool_name: str | None = None
    step_id: str | None = None
    event_type: str | None = None
    event_id: str | None = None
    sequence: int | None = None

    @classmethod
    def from_domain(cls, row: CopilotReportWarningProvenance) -> "CopilotReportWarningProvenanceModel":
        return cls(**row.__dict__)


class CopilotResearchReportModel(BaseModel):
    report_id: str
    session_id: str
    title: str
    source_turn_ids: list[str] = Field(default_factory=list)
    source_memo_ids: list[str] = Field(default_factory=list)
    source_backed_claims: list[ResearchClaimModel] = Field(default_factory=list)
    inferred_claims: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    missing_data: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    warning_provenance: list[CopilotReportWarningProvenanceModel] = Field(default_factory=list)
    tool_trace_summary: list[CopilotReportToolTraceSummaryModel] = Field(default_factory=list)
    sources: list[CopilotSourceRefModel] = Field(default_factory=list)
    generated_at: datetime
    source_provider: str
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: CopilotResearchReport) -> "CopilotResearchReportModel":
        return cls(
            report_id=row.report_id,
            session_id=row.session_id,
            title=row.title,
            source_turn_ids=list(row.source_turn_ids),
            source_memo_ids=list(row.source_memo_ids),
            source_backed_claims=[ResearchClaimModel.from_domain(item) for item in row.source_backed_claims],
            inferred_claims=list(row.inferred_claims),
            assumptions=list(row.assumptions),
            missing_data=list(row.missing_data),
            warnings=list(row.warnings),
            warning_provenance=[
                CopilotReportWarningProvenanceModel.from_domain(item)
                for item in row.warning_provenance
            ],
            tool_trace_summary=[CopilotReportToolTraceSummaryModel.from_domain(item) for item in row.tool_trace_summary],
            sources=[CopilotSourceRefModel.from_domain(item) for item in row.sources],
            generated_at=row.generated_at,
            source_provider=row.source_provider,
            origin=row.origin,
            transformation_note=row.transformation_note,
        )


class CopilotResearchReportRequestModel(BaseModel):
    title: str | None = None
    notes: str | None = None
    source_turn_ids: list[str] = Field(default_factory=list)
    source_memo_ids: list[str] = Field(default_factory=list)


class CopilotMutationDiffEntryModel(BaseModel):
    path: str
    label: str
    before: object | None = None
    after: object | None = None
    unit: str | None = None
    change_type: str = "update"

    @classmethod
    def from_domain(cls, row: CopilotMutationDiffEntry) -> "CopilotMutationDiffEntryModel":
        return cls(**row.__dict__)


class CopilotDraftMutationModel(BaseModel):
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
    diff: list[CopilotMutationDiffEntryModel] = Field(default_factory=list)
    rendered_diff: list[str] = Field(default_factory=list)
    proposed_payload: dict[str, object] = Field(default_factory=dict)
    rationale: str | None = None
    warnings: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    rollback_snapshot_id: str | None = None
    created_at: datetime
    expires_at: datetime | None = None
    confirmed_at: datetime | None = None
    rejected_at: datetime | None = None
    applied_at: datetime | None = None
    source_provider: str
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: CopilotDraftMutation) -> "CopilotDraftMutationModel":
        return cls(
            mutation_id=row.mutation_id,
            domain=row.domain,
            tool_id=row.tool_id,
            action_type=row.action_type,
            target_id=row.target_id,
            target_label=row.target_label,
            status=row.status,
            requires_confirmation=row.requires_confirmation,
            confirmation_token=row.confirmation_token,
            apply_tool_id=row.apply_tool_id,
            session_id=row.session_id,
            workflow_id=row.workflow_id,
            run_id=row.run_id,
            checkpoint_id=row.checkpoint_id,
            context_fingerprint=row.context_fingerprint,
            proposal_hash=row.proposal_hash,
            diff=[CopilotMutationDiffEntryModel.from_domain(item) for item in row.diff],
            rendered_diff=list(row.rendered_diff),
            proposed_payload=dict(row.proposed_payload),
            rationale=row.rationale,
            warnings=list(row.warnings),
            source_ids=list(row.source_ids),
            rollback_snapshot_id=row.rollback_snapshot_id,
            created_at=row.created_at,
            expires_at=row.expires_at,
            confirmed_at=row.confirmed_at,
            rejected_at=row.rejected_at,
            applied_at=row.applied_at,
            source_provider=row.source_provider,
            origin=row.origin,
            transformation_note=row.transformation_note,
        )


class CopilotFundamentalsDcfMutationScenarioModel(BaseModel):
    assumptions: dict[str, object] = Field(default_factory=dict)
    overrides: dict[str, list[float | None]] = Field(default_factory=dict)


class CopilotFundamentalsDcfMutationRequestModel(BaseModel):
    ticker: str
    scenario_id: str = "base"
    active_scenario_id: str | None = None
    assumptions: dict[str, object] = Field(default_factory=dict)
    overrides: dict[str, list[float | None]] = Field(default_factory=dict)
    rationale: str | None = None
    user_session_id: str | None = None
    workflow_id: str | None = None
    run_id: str | None = None
    checkpoint_id: str | None = None
    context_fingerprint: str | None = None


class CopilotRunDecisionRequestModel(BaseModel):
    mutation_id: str = Field(min_length=1, max_length=160)
    user_session_id: str = Field(min_length=1, max_length=160)
    role: Literal["research_agent", "research_operator"]
    decision: Literal["approve", "reject", "recover"]
    confirmation_token: str | None = None
    context_fingerprint: str | None = None
    proposal_hash: str | None = None


class CopilotMutationApplyRequestModel(BaseModel):
    confirmation_token: str
    user_session_id: str | None = None
    context_fingerprint: str | None = None
    proposal_hash: str | None = None


class CopilotMutationRejectRequestModel(BaseModel):
    user_session_id: str | None = None


class CopilotMutationApplyResultModel(BaseModel):
    mutation: CopilotDraftMutationModel
    artifact: dict[str, object] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, row: CopilotMutationApplyResult) -> "CopilotMutationApplyResultModel":
        return cls(
            mutation=CopilotDraftMutationModel.from_domain(row.mutation),
            artifact=dict(row.artifact),
            warnings=list(row.warnings),
        )
