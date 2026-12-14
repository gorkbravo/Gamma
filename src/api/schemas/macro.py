from __future__ import annotations

from dataclasses import asdict
from datetime import datetime

from pydantic import BaseModel, Field

from src.application.macro_country_compare import CountryCompareRequest
from src.application.macro_service import MacroSnapshotRequest
from src.models.macro import (
    MacroCoherenceProfile,
    MacroCountryCompareMatrix,
    MacroCountryHistory,
    MacroCountryCompareRow,
    MacroCountryCompareSummary,
    MacroCurveNode,
    MacroDivergenceRecord,
    MacroDivergenceSignal,
    MacroEventRecord,
    MacroEventReactionSignal,
    MacroEventStudy,
    MacroLeadLagSignal,
    MacroLinkedPredictionMarket,
    MacroMetricRecord,
    MacroPolicyMeetingPathRow,
    MacroPolicyMeetingPathSummary,
    MacroRatesPolicySummary,
    MacroSeriesHistory,
    MacroSeriesPoint,
    MacroSnapshotCard,
    MacroSnapshotFocusItem,
    MacroSnapshotPayload,
    MacroThemeComparison,
    MacroTradeNetwork,
    MacroTradePartnerRow,
    MacroTradePartnerSummary,
)


class MacroSnapshotRequestModel(BaseModel):
    region: str = "US"
    timeframe: str = "3M"
    theme: str = "all"
    comparison_region: str | None = None
    force_refresh: bool = False

    def to_domain(self) -> MacroSnapshotRequest:
        return MacroSnapshotRequest(
            region=self.region,
            timeframe=self.timeframe,
            theme=self.theme,
            comparison_region=self.comparison_region,
            force_refresh=self.force_refresh,
        )


class MacroSeriesPointModel(BaseModel):
    timestamp: datetime
    value: float
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, point: MacroSeriesPoint) -> "MacroSeriesPointModel":
        return cls(**point.__dict__)


class MacroMetricModel(BaseModel):
    metric_id: str
    label: str
    value: float | None = None
    display_value: str | None = None
    unit: str | None = None
    delta_value: float | None = None
    delta_display: str | None = None
    series_id: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None
    comparison_region: str | None = None
    comparison_label: str | None = None
    comparison_value: float | None = None
    comparison_display_value: str | None = None
    comparison_delta_value: float | None = None
    comparison_delta_display: str | None = None
    gap_value: float | None = None
    gap_display: str | None = None

    @classmethod
    def from_domain(cls, row: MacroMetricRecord) -> "MacroMetricModel":
        return cls(**row.__dict__)


class MacroCurveNodeModel(BaseModel):
    tenor: str
    current_value: float | None = None
    prior_value: float | None = None
    change_bps: float | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroCurveNode) -> "MacroCurveNodeModel":
        return cls(**row.__dict__)


class MacroEventModel(BaseModel):
    event_id: str
    title: str
    category: str
    region: str
    scheduled_at: datetime
    relative_label: str | None = None
    importance: str
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroEventRecord) -> "MacroEventModel":
        return cls(**row.__dict__)


class MacroEventReactionSignalModel(BaseModel):
    role: str
    tone: str
    signal_score: float
    signal_score_display: str
    move_value: float | None = None
    move_display: str | None = None
    before_display_value: str | None = None
    after_display_value: str | None = None
    observed_at: datetime | None = None
    observed_label: str | None = None
    lag_days: float | None = None
    lag_label: str | None = None
    interpretation: str
    metric: MacroMetricModel
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroEventReactionSignal) -> "MacroEventReactionSignalModel":
        payload = dict(row.__dict__)
        payload["metric"] = MacroMetricModel.from_domain(row.metric)
        return cls(**payload)


class MacroLinkedPredictionMarketModel(BaseModel):
    market_id: str
    venue: str
    title: str
    status: str
    category: str | None = None
    end_time: datetime | None = None
    current_probability: float | None = None
    probability_label: str | None = None
    recent_price_change: float | None = None
    change_display: str | None = None
    research_score: float | None = None
    macro_stance: str | None = None
    macro_alignment: str
    macro_alignment_summary: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroLinkedPredictionMarket) -> "MacroLinkedPredictionMarketModel":
        return cls(**row.__dict__)


class MacroSeriesHistoryResponseModel(BaseModel):
    series_id: str
    title: str
    region: str
    unit: str | None = None
    frequency: str
    theme: str
    mode_tags: list[str] = Field(default_factory=list)
    points: list[MacroSeriesPointModel] = Field(default_factory=list)
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroSeriesHistory) -> "MacroSeriesHistoryResponseModel":
        payload = dict(row.__dict__)
        payload["points"] = [MacroSeriesPointModel.from_domain(point) for point in row.points]
        return cls(**payload)


class MacroSnapshotCardModel(BaseModel):
    card_id: str
    title: str
    subtitle: str | None = None
    summary: str
    why_now: str | None = None
    mode_target: str
    target_theme: str | None = None
    signal_label: str | None = None
    drilldown_label: str | None = None
    metrics: list[MacroMetricModel] = Field(default_factory=list)
    linked_markets: list[MacroLinkedPredictionMarketModel] = Field(default_factory=list)
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroSnapshotCard) -> "MacroSnapshotCardModel":
        payload = dict(row.__dict__)
        payload["metrics"] = [MacroMetricModel.from_domain(metric) for metric in row.metrics]
        payload["linked_markets"] = [MacroLinkedPredictionMarketModel.from_domain(item) for item in row.linked_markets]
        return cls(**payload)


class MacroDivergenceSignalModel(BaseModel):
    role: str
    tone: str
    signal_score: float
    signal_score_display: str
    interpretation: str
    metric: MacroMetricModel
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroDivergenceSignal) -> "MacroDivergenceSignalModel":
        payload = dict(row.__dict__)
        payload["metric"] = MacroMetricModel.from_domain(row.metric)
        return cls(**payload)


class MacroLeadLagSignalModel(BaseModel):
    label: str
    series_id: str | None = None
    role: str
    tone: str
    signal_score: float
    signal_score_display: str | None = None
    move_value: float | None = None
    move_display: str | None = None
    observed_at: datetime | None = None
    observed_label: str | None = None
    lag_days: float | None = None
    lag_label: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroLeadLagSignal) -> "MacroLeadLagSignalModel":
        return cls(**row.__dict__)


class MacroCoherenceProfileModel(BaseModel):
    theme: str
    direction_label: str
    coherence_label: str
    supporting_signals: int
    opposing_signals: int
    neutral_signals: int
    lead_signal: MacroLeadLagSignalModel | None = None
    lag_signal: MacroLeadLagSignalModel | None = None
    lag_span_days: float | None = None
    lag_span_display: str | None = None
    summary: str
    methodology: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroCoherenceProfile) -> "MacroCoherenceProfileModel":
        payload = dict(row.__dict__)
        payload["lead_signal"] = MacroLeadLagSignalModel.from_domain(row.lead_signal) if row.lead_signal is not None else None
        payload["lag_signal"] = MacroLeadLagSignalModel.from_domain(row.lag_signal) if row.lag_signal is not None else None
        return cls(**payload)


class MacroDivergenceModel(BaseModel):
    divergence_id: str
    theme: str
    region: str
    headline: str
    summary: str
    score: float
    label: str
    metrics: list[MacroMetricModel] = Field(default_factory=list)
    series_ids: list[str] = Field(default_factory=list)
    primary_driver: MacroDivergenceSignalModel | None = None
    counter_signal: MacroDivergenceSignalModel | None = None
    coherence: MacroCoherenceProfileModel | None = None
    research_focus: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None
    comparison_region: str | None = None
    comparison_score: float | None = None
    score_gap: float | None = None
    score_gap_display: str | None = None

    @classmethod
    def from_domain(cls, row: MacroDivergenceRecord) -> "MacroDivergenceModel":
        payload = dict(row.__dict__)
        payload["metrics"] = [MacroMetricModel.from_domain(metric) for metric in row.metrics]
        payload["primary_driver"] = MacroDivergenceSignalModel.from_domain(row.primary_driver) if row.primary_driver is not None else None
        payload["counter_signal"] = MacroDivergenceSignalModel.from_domain(row.counter_signal) if row.counter_signal is not None else None
        payload["coherence"] = MacroCoherenceProfileModel.from_domain(row.coherence) if row.coherence is not None else None
        return cls(**payload)


class MacroThemeComparisonModel(BaseModel):
    theme: str
    headline: str
    summary: str
    agreement_label: str
    metrics: list[MacroMetricModel] = Field(default_factory=list)
    linked_markets: list[MacroLinkedPredictionMarketModel] = Field(default_factory=list)
    primary_driver: MacroDivergenceSignalModel | None = None
    counter_signal: MacroDivergenceSignalModel | None = None
    coherence: MacroCoherenceProfileModel | None = None
    divergence_score: float | None = None
    research_focus: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None
    comparison_region: str | None = None
    comparison_summary: str | None = None

    @classmethod
    def from_domain(cls, row: MacroThemeComparison) -> "MacroThemeComparisonModel":
        payload = dict(row.__dict__)
        payload["metrics"] = [MacroMetricModel.from_domain(metric) for metric in row.metrics]
        payload["linked_markets"] = [MacroLinkedPredictionMarketModel.from_domain(item) for item in row.linked_markets]
        payload["primary_driver"] = MacroDivergenceSignalModel.from_domain(row.primary_driver) if row.primary_driver is not None else None
        payload["counter_signal"] = MacroDivergenceSignalModel.from_domain(row.counter_signal) if row.counter_signal is not None else None
        payload["coherence"] = MacroCoherenceProfileModel.from_domain(row.coherence) if row.coherence is not None else None
        return cls(**payload)


class MacroRatesPolicySummaryModel(BaseModel):
    headline: str
    summary: str
    policy_metrics: list[MacroMetricModel] = Field(default_factory=list)
    curve_nodes: list[MacroCurveNodeModel] = Field(default_factory=list)
    real_yield_metrics: list[MacroMetricModel] = Field(default_factory=list)
    events: list[MacroEventModel] = Field(default_factory=list)
    linked_markets: list[MacroLinkedPredictionMarketModel] = Field(default_factory=list)
    path_headline: str | None = None
    path_summary: str | None = None
    path_metrics: list[MacroMetricModel] = Field(default_factory=list)
    path_research_focus: str | None = None
    expectation_metrics: list[MacroMetricModel] = Field(default_factory=list)
    expectation_summary: str | None = None
    expectation_caveat: str | None = None
    meeting_path: MacroPolicyMeetingPathSummaryModel | None = None
    market_alignment_label: str | None = None
    market_alignment_summary: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None
    comparison_region: str | None = None
    comparison_summary: str | None = None

    @classmethod
    def from_domain(cls, row: MacroRatesPolicySummary) -> "MacroRatesPolicySummaryModel":
        payload = dict(row.__dict__)
        payload["policy_metrics"] = [MacroMetricModel.from_domain(metric) for metric in row.policy_metrics]
        payload["curve_nodes"] = [MacroCurveNodeModel.from_domain(node) for node in row.curve_nodes]
        payload["real_yield_metrics"] = [MacroMetricModel.from_domain(metric) for metric in row.real_yield_metrics]
        payload["events"] = [MacroEventModel.from_domain(event) for event in row.events]
        payload["linked_markets"] = [MacroLinkedPredictionMarketModel.from_domain(item) for item in row.linked_markets]
        payload["path_metrics"] = [MacroMetricModel.from_domain(metric) for metric in row.path_metrics]
        payload["expectation_metrics"] = [MacroMetricModel.from_domain(metric) for metric in row.expectation_metrics]
        payload["meeting_path"] = (
            MacroPolicyMeetingPathSummaryModel.from_domain(row.meeting_path) if row.meeting_path is not None else None
        )
        return cls(**payload)


class MacroPolicyMeetingPathRowModel(BaseModel):
    meeting_id: str
    title: str
    scheduled_at: datetime
    meeting_index: int
    implied_policy_rate: float | None = None
    implied_policy_rate_display: str | None = None
    incremental_change_bps: float | None = None
    incremental_change_display: str | None = None
    cumulative_change_bps: float | None = None
    cumulative_change_display: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroPolicyMeetingPathRow) -> "MacroPolicyMeetingPathRowModel":
        return cls(**row.__dict__)


class MacroPolicyMeetingPathSummaryModel(BaseModel):
    headline: str
    summary: str
    window_label: str
    metrics: list[MacroMetricModel] = Field(default_factory=list)
    meetings: list[MacroPolicyMeetingPathRowModel] = Field(default_factory=list)
    research_focus: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroPolicyMeetingPathSummary) -> "MacroPolicyMeetingPathSummaryModel":
        payload = dict(row.__dict__)
        payload["metrics"] = [MacroMetricModel.from_domain(metric) for metric in row.metrics]
        payload["meetings"] = [MacroPolicyMeetingPathRowModel.from_domain(meeting) for meeting in row.meetings]
        return cls(**payload)


class MacroTradePartnerRowModel(BaseModel):
    partner_code: str
    partner_name: str
    rank: int
    export_value: float | None = None
    import_value: float | None = None
    total_trade_value: float | None = None
    trade_balance: float | None = None
    share_of_total: float | None = None
    export_value_display: str | None = None
    import_value_display: str | None = None
    total_trade_value_display: str | None = None
    trade_balance_display: str | None = None
    share_of_total_display: str | None = None
    interpretation: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroTradePartnerRow) -> "MacroTradePartnerRowModel":
        return cls(**row.__dict__)


class MacroTradePartnerSummaryModel(BaseModel):
    region: str
    headline: str
    summary: str
    partners: list[MacroTradePartnerRowModel] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)
    research_focus: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroTradePartnerSummary) -> "MacroTradePartnerSummaryModel":
        payload = dict(row.__dict__)
        payload["partners"] = [MacroTradePartnerRowModel.from_domain(partner) for partner in row.partners]
        return cls(**payload)


class MacroCountryCompareRowModel(BaseModel):
    metric_id: str
    label: str
    base_region: str
    comparison_region: str
    base_value: float | None = None
    comparison_value: float | None = None
    gap_value: float | None = None
    unit: str | None = None
    base_value_display: str | None = None
    comparison_value_display: str | None = None
    gap_display: str | None = None
    interpretation: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None
    base_period: str | None = None
    comparison_period: str | None = None

    @classmethod
    def from_domain(cls, row: MacroCountryCompareRow) -> "MacroCountryCompareRowModel":
        return cls(**row.__dict__)


class MacroCountryCompareSummaryModel(BaseModel):
    base_region: str
    comparison_region: str
    headline: str
    summary: str
    rows: list[MacroCountryCompareRowModel] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)
    research_focus: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroCountryCompareSummary) -> "MacroCountryCompareSummaryModel":
        payload = dict(row.__dict__)
        payload["rows"] = [MacroCountryCompareRowModel.from_domain(item) for item in row.rows]
        return cls(**payload)


class MacroEventStudyModel(BaseModel):
    study_id: str
    theme: str
    timing: str
    headline: str
    summary: str
    window_label: str
    window_start: datetime | None = None
    window_end: datetime | None = None
    window_start_label: str | None = None
    window_end_label: str | None = None
    event: MacroEventModel
    reactions: list[MacroEventReactionSignalModel] = Field(default_factory=list)
    primary_reaction: MacroEventReactionSignalModel | None = None
    counter_reaction: MacroEventReactionSignalModel | None = None
    coherence: MacroCoherenceProfileModel | None = None
    linked_markets: list[MacroLinkedPredictionMarketModel] = Field(default_factory=list)
    research_focus: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroEventStudy) -> "MacroEventStudyModel":
        payload = dict(row.__dict__)
        payload["event"] = MacroEventModel.from_domain(row.event)
        payload["reactions"] = [MacroEventReactionSignalModel.from_domain(signal) for signal in row.reactions]
        payload["primary_reaction"] = (
            MacroEventReactionSignalModel.from_domain(row.primary_reaction) if row.primary_reaction is not None else None
        )
        payload["counter_reaction"] = (
            MacroEventReactionSignalModel.from_domain(row.counter_reaction) if row.counter_reaction is not None else None
        )
        payload["coherence"] = MacroCoherenceProfileModel.from_domain(row.coherence) if row.coherence is not None else None
        payload["linked_markets"] = [MacroLinkedPredictionMarketModel.from_domain(item) for item in row.linked_markets]
        return cls(**payload)


class MacroSnapshotFocusItemModel(BaseModel):
    focus_id: str
    title: str
    summary: str
    why_now: str
    mode_target: str
    target_theme: str | None = None
    signal_label: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroSnapshotFocusItem) -> "MacroSnapshotFocusItemModel":
        return cls(**row.__dict__)


class MacroSnapshotResponseModel(BaseModel):
    region: str
    timeframe: str
    theme: str
    comparison_region: str | None = None
    available_regions: list[str] = Field(default_factory=list)
    available_timeframes: list[str] = Field(default_factory=list)
    available_themes: list[str] = Field(default_factory=list)
    focus_items: list[MacroSnapshotFocusItemModel] = Field(default_factory=list)
    snapshot_cards: list[MacroSnapshotCardModel] = Field(default_factory=list)
    rates_policy: MacroRatesPolicySummaryModel | None = None
    cross_asset: list[MacroThemeComparisonModel] = Field(default_factory=list)
    trade_partners: MacroTradePartnerSummaryModel | None = None
    country_compare: MacroCountryCompareSummaryModel | None = None
    top_divergences: list[MacroDivergenceModel] = Field(default_factory=list)
    event_studies: list[MacroEventStudyModel] = Field(default_factory=list)
    upcoming_events: list[MacroEventModel] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, row: MacroSnapshotPayload) -> "MacroSnapshotResponseModel":
        payload = dict(row.__dict__)
        payload["focus_items"] = [MacroSnapshotFocusItemModel.from_domain(item) for item in row.focus_items]
        payload["snapshot_cards"] = [MacroSnapshotCardModel.from_domain(card) for card in row.snapshot_cards]
        payload["rates_policy"] = (
            MacroRatesPolicySummaryModel.from_domain(row.rates_policy) if row.rates_policy is not None else None
        )
        payload["cross_asset"] = [MacroThemeComparisonModel.from_domain(item) for item in row.cross_asset]
        payload["trade_partners"] = (
            MacroTradePartnerSummaryModel.from_domain(row.trade_partners) if row.trade_partners is not None else None
        )
        payload["country_compare"] = (
            MacroCountryCompareSummaryModel.from_domain(row.country_compare) if row.country_compare is not None else None
        )
        payload["top_divergences"] = [MacroDivergenceModel.from_domain(item) for item in row.top_divergences]
        payload["event_studies"] = [MacroEventStudyModel.from_domain(item) for item in row.event_studies]
        payload["upcoming_events"] = [MacroEventModel.from_domain(item) for item in row.upcoming_events]
        return cls(**payload)


class MacroDivergenceListResponseModel(BaseModel):
    region: str
    timeframe: str
    theme: str
    comparison_region: str | None = None
    divergences: list[MacroDivergenceModel] = Field(default_factory=list)

    @classmethod
    def from_domain(
        cls,
        *,
        region: str,
        timeframe: str,
        theme: str,
        comparison_region: str | None,
        rows: list[MacroDivergenceRecord],
    ) -> "MacroDivergenceListResponseModel":
        return cls(
            region=region,
            timeframe=timeframe,
            theme=theme,
            comparison_region=comparison_region,
            divergences=[MacroDivergenceModel.from_domain(row) for row in rows],
        )


class MacroEventsResponseModel(BaseModel):
    region: str
    events: list[MacroEventModel] = Field(default_factory=list)
    # Un aviso por cada calendario oficial que no aportó datos frescos (fuente nombrada).
    warnings: list[str] = Field(default_factory=list)

    @classmethod
    def from_domain(
        cls,
        *,
        region: str,
        rows: list[MacroEventRecord],
        warnings: list[str] | None = None,
    ) -> "MacroEventsResponseModel":
        return cls(region=region, events=[MacroEventModel.from_domain(row) for row in rows], warnings=list(warnings or []))


# ── Country Compare V2 ──────────────────────────────────────────────────────


class MacroCountryCompareRequestModel(BaseModel):
    countries: list[str] = Field(default_factory=list, max_length=24)
    base_country: str = Field(default="US", max_length=12)
    weo_year: int | None = Field(default=None, ge=1980, le=2100)
    force_refresh: bool = False

    def to_domain(self) -> CountryCompareRequest:
        return CountryCompareRequest(
            country_ids=tuple(str(item)[:12] for item in self.countries),
            base_country_id=self.base_country.strip().upper(),
            weo_year=self.weo_year,
            force_refresh=self.force_refresh,
        )


class MacroCountryProfileModel(BaseModel):
    country_id: str
    label: str
    group: str
    currency: str | None = None
    central_bank: str | None = None
    is_aggregate: bool = False
    imf_code: str | None = None
    oecd_code: str | None = None
    bis_code: str | None = None
    eurostat_code: str | None = None
    euro_member: bool = False


class MacroCountryIndicatorModel(BaseModel):
    indicator_id: str
    label: str
    short_label: str
    block: str
    category: str
    unit: str
    decimals: int
    frequency_label: str
    source_provider: str
    dataset: str
    description: str
    methodology: str
    vintage: str | None = None
    reference_period: str | None = None
    is_projection: bool = False
    derived: bool = False


class MacroCountryCompareCellModel(BaseModel):
    country_id: str
    indicator_id: str
    value: float | None = None
    display: str
    period: str | None = None
    period_end: datetime | None = None
    frequency: str | None = None
    status: str
    status_note: str | None = None
    flags: list[str] = Field(default_factory=list)
    in_stats: bool = False
    percentile: float | None = None
    rank: int | None = None
    gap_to_base: float | None = None
    gap_display: str | None = None
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None


class MacroCountryIndicatorStatsModel(BaseModel):
    indicator_id: str
    count: int
    median: float | None = None
    minimum: float | None = None
    maximum: float | None = None
    highest_country_id: str | None = None
    lowest_country_id: str | None = None
    base_value: float | None = None
    base_rank: int | None = None
    base_gap_to_median: float | None = None
    base_zscore: float | None = None
    latest_period: str | None = None
    excluded_country_ids: list[str] = Field(default_factory=list)
    summary: str


class MacroCountryProviderStatusModel(BaseModel):
    provider: str
    label: str
    dataset: str
    freshness: str
    retrieved_at: datetime | None = None
    vintage: str | None = None
    url: str | None = None
    warnings: list[str] = Field(default_factory=list)


class MacroCountryCompareMatrixModel(BaseModel):
    base_country_id: str
    country_ids: list[str]
    countries: list[MacroCountryProfileModel]
    available_countries: list[MacroCountryProfileModel]
    presets: dict[str, list[str]]
    indicators: list[MacroCountryIndicatorModel]
    cells: list[MacroCountryCompareCellModel]
    stats: list[MacroCountryIndicatorStatsModel]
    providers: list[MacroCountryProviderStatusModel]
    weo_year: int | None = None
    weo_year_options: list[int] = Field(default_factory=list)
    weo_vintage: str | None = None
    warnings: list[str] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)
    methodology: list[str] = Field(default_factory=list)
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, matrix: MacroCountryCompareMatrix) -> "MacroCountryCompareMatrixModel":
        return cls.model_validate(asdict(matrix))


class MacroCountryHistoryPointModel(BaseModel):
    period: str
    timestamp: datetime
    value: float
    is_projection: bool = False
    status: str | None = None


class MacroCountryHistorySeriesModel(BaseModel):
    country_id: str
    label: str
    frequency: str | None = None
    points: list[MacroCountryHistoryPointModel] = Field(default_factory=list)
    source_provider: str
    origin: str
    note: str | None = None


class MacroCountryHistoryModel(BaseModel):
    indicator_id: str
    label: str
    unit: str
    series: list[MacroCountryHistorySeriesModel] = Field(default_factory=list)
    vintage: str | None = None
    warnings: list[str] = Field(default_factory=list)
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, history: MacroCountryHistory) -> "MacroCountryHistoryModel":
        return cls.model_validate(asdict(history))


# ── Macro › Trade Partners V2 ────────────────────────────────────────────────


class MacroTradeReporterModel(BaseModel):
    reporter_id: str
    label: str
    imts_code: str
    flag_code: str
    is_aggregate: bool = False
    country_compare_id: str | None = None


class MacroTradeMonthModel(BaseModel):
    period: str
    exports: float | None = None
    imports: float | None = None


class MacroTradeContextItemModel(BaseModel):
    indicator_id: str
    label: str
    value: float | None = None
    display: str
    period: str | None = None
    status: str = "ok"
    note: str | None = None
    source_provider: str = ""


class MacroTradeMirrorModel(BaseModel):
    partner_reported_exports: float | None = None
    partner_reported_imports: float | None = None
    imports_gap: float | None = None
    exports_gap: float | None = None
    note: str | None = None


class MacroTradePartnerLinkModel(BaseModel):
    partner_code: str
    flag_code: str | None = None
    partner_name: str
    rank: int
    exports: float | None = None
    imports: float | None = None
    total: float | None = None
    balance: float | None = None
    share_of_total: float | None = None
    exports_yoy: float | None = None
    imports_yoy: float | None = None
    total_yoy: float | None = None
    share_of_gdp: float | None = None
    months_covered: int = 0
    history: list[MacroTradeMonthModel] = Field(default_factory=list)
    mirror: MacroTradeMirrorModel | None = None
    context: list[MacroTradeContextItemModel] = Field(default_factory=list)
    country_compare_id: str | None = None
    source_provider: str = ""
    retrieved_at: datetime | None = None
    origin: str = ""
    transformation_note: str | None = None


class MacroTradeTotalsModel(BaseModel):
    exports: float | None = None
    imports: float | None = None
    total: float | None = None
    balance: float | None = None
    exports_yoy: float | None = None
    imports_yoy: float | None = None
    total_yoy: float | None = None
    gdp_usd_bn: float | None = None
    gdp_year: int | None = None
    gdp_status: str | None = None
    trade_to_gdp: float | None = None
    partner_count: int = 0
    top5_share: float | None = None
    hhi: float | None = None
    rest_exports: float | None = None
    rest_imports: float | None = None
    history: list[MacroTradeMonthModel] = Field(default_factory=list)


class MacroTradeNetworkModel(BaseModel):
    reporter: MacroTradeReporterModel
    reporters: list[MacroTradeReporterModel]
    window_start: str | None = None
    window_end: str | None = None
    window_label: str
    totals: MacroTradeTotalsModel
    partners: list[MacroTradePartnerLinkModel] = Field(default_factory=list)
    providers: list[MacroCountryProviderStatusModel] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)
    methodology: list[str] = Field(default_factory=list)
    source_provider: str
    retrieved_at: datetime | None = None
    origin: str
    transformation_note: str | None = None

    @classmethod
    def from_domain(cls, network: MacroTradeNetwork) -> "MacroTradeNetworkModel":
        return cls.model_validate(asdict(network))
