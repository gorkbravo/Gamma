export type WorkspaceMode = "portfolio" | "research";

export type TabId =
  | "portfolio"
  | "sitrep"
  | "ideas"
  | "equity_research"
  | "strategy_lab"
  | "macro"
  | "commodities"
  | "maritime"
  | "prediction_markets"
  | "crypto"
  | "fundamentals"
  | "maritime"
  | "copilot"
  | "risk"
  | "iv";

export interface WorkspaceTabDefinition {
  id: TabId;
  label: string;
  pinned: boolean;
  defaultIndex: number;
}

export type WorkspaceTabOrderState = Record<WorkspaceMode, TabId[]>;

export type ActionKeybindingId =
  | "toggle_sidebar"
  | "refresh_view"
  | "open_settings"
  | "dismiss_surface"
  | "switch_portfolio_workspace"
  | "switch_research_workspace"
  | "previous_tab"
  | "next_tab"
  | "previous_mode"
  | "next_mode";

export interface ShortcutCombo {
  id: string;
  label: string;
  key: string;
  ctrl?: boolean;
  shift?: boolean;
  alt?: boolean;
  meta?: boolean;
}

export interface ActionKeybindingDefinition {
  id: ActionKeybindingId;
  label: string;
  description: string;
  combos: ShortcutCombo[];
}

export type MacroMode = "snapshot" | "cross_asset" | "rates_policy" | "events_regimes" | "trade_partners" | "country_compare";
export type EquityResearchMode =
  | "overview"
  | "scope_analysis"
  | "comparables"
  | "scenario_context"
  | "saved_equity_research";
export type StrategyLabMode = "composer" | "script" | "backtest_analyze" | "regime_stress" | "imports" | "saved_runs";

export type ResearchScriptRunStatus =
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "cancelled"
  | "timed_out"
  | "expired"
  | "unavailable"
  | "incomplete";

export type ResearchScriptOutputKind =
  | "log"
  | "error"
  | "metric"
  | "table"
  | "image"
  | "file"
  | "summary"
  | "warning";

export interface ResearchScript {
  script_id: string;
  session_id: string;
  title: string;
  language: "python";
  status: "draft" | "active" | "archived" | "discarded";
  canonical_revision_id: string;
  created_by: "operator" | "user";
  created_at: string;
  updated_at: string;
  source_provider: string;
  origin: string;
  transformation_note: string | null;
  contract_version: string;
}

export interface ResearchScriptRevision {
  revision_id: string;
  script_id: string;
  revision_number: number;
  source: string;
  source_sha256: string;
  created_by: "operator" | "user";
  created_at: string;
  parent_revision_id: string | null;
  status: "canonical" | "staged" | "superseded" | "rejected";
  change_summary: string | null;
  operator_run_id: string | null;
  expected_parent_sha256: string | null;
  input_snapshot_id?: string | null;
  contract_version: string;
}

export interface ResearchScriptDetail {
  script: ResearchScript;
  revisions: ResearchScriptRevision[];
}

export interface ResearchScriptInputFile {
  logical_filename: string;
  media_type: string;
  byte_size: number;
  content_sha256: string;
  gamma_object_id: string | null;
  provider_id: string | null;
  source_timestamp: string | null;
  retrieved_at: string;
  transformation_note: string | null;
  source_kind: "gamma_state" | "provider" | "user_upload";
  artifact_ref: string;
}

export interface ResearchScriptInputSnapshot {
  snapshot_id: string;
  script_id: string;
  created_at: string;
  files: ResearchScriptInputFile[];
  dataset_refs: Array<Record<string, unknown>>;
  source_refs: Array<Record<string, unknown>>;
  warnings: string[];
  manifest_sha256: string;
  total_bytes: number;
  source_provider: string;
  origin: string;
  transformation_note: string | null;
  contract_version: string;
}

export interface ResearchScriptOutput {
  content_sha256?: string | null;
  run_association_verified?: boolean;
  output_id: string;
  kind: ResearchScriptOutputKind;
  sequence: number;
  media_type: string;
  byte_size: number;
  created_at: string;
  artifact_ref: string | null;
  provider_native_ref: string | null;
  text: string | null;
  metric_name: string | null;
  metric_value: number | string | null;
  unit: string | null;
  columns: string[];
  rows: Array<Record<string, unknown>>;
  filename: string | null;
  alt_text: string | null;
  source_provider: string;
  origin: string;
  transformation_note: string | null;
  generated: boolean;
  contract_version: string;
}

export interface ResearchScriptRun {
  run_id: string;
  script_id: string;
  revision_id: string;
  source_sha256: string;
  input_snapshot_id: string;
  input_manifest_sha256: string;
  input_file_count: number;
  input_total_bytes: number;
  runtime_provider: string;
  runtime_kind: string;
  provider_container_id: string | null;
  provider_response_id: string | null;
  status: ResearchScriptRunStatus;
  started_at: string;
  completed_at: string | null;
  outputs: ResearchScriptOutput[];
  source_refs: Array<Record<string, unknown>>;
  warnings: string[];
  usage: Record<string, unknown>;
  limits: Record<string, number>;
  source_provider: string;
  origin: string;
  transformation_note: string | null;
  contract_version: string;
  /** E5: parámetros separados de la fuente (null en ejecuciones sin parámetros o heredadas). */
  parameters?: Record<string, ResearchScriptParameterValue> | null;
  parameters_sha256?: string | null;
  sweep_id?: string | null;
  sweep_point_index?: number | null;
}

export type ResearchScriptParameterValue = string | number | boolean | null;

export interface ResearchScriptListResponse {
  items: ResearchScript[];
}

export interface ResearchScriptRunListResponse {
  items: ResearchScriptRun[];
}

export interface ResearchScriptRuntimeCapabilities {
  configured_runtime: string;
  provider: string;
  runtime_kind: string;
  available: boolean;
  executes_source: boolean;
  network_access: boolean;
  supported_output_types: string[];
  supports_cancellation: boolean;
  max_duration_seconds: number;
  active_limits: Record<string, number>;
  model: string | null;
  sanitized_provider_status: string;
}

export interface ResearchScriptRunComparison {
  base_run_id: string;
  comparison_run_id: string;
  same_revision: boolean;
  same_input_snapshot: boolean;
  status_changed: boolean;
  duration_delta_seconds: number | null;
  input_token_delta: number | null;
  output_token_delta: number | null;
  output_count_delta: number;
  warning_count_delta: number;
  metric_deltas: Array<Record<string, unknown>>;
  contract_version: string;
  same_parameters?: boolean;
  parameter_changes?: Array<{ name: string; base: ResearchScriptParameterValue; comparison: ResearchScriptParameterValue; base_present: boolean; comparison_present: boolean }>;
}

export interface ResearchScriptStorageDiagnostics {
  script_count: number;
  archived_script_count: number;
  revision_count: number;
  input_snapshot_count: number;
  run_count: number;
  retained_output_count: number;
  retained_output_bytes: number;
  missing_output_count: number;
  orphan_output_count: number;
  storage_warnings: string[];
  contract_version: string;
}
export type MacroRegion = "US" | "EU" | "Global";
export type MacroTimeframe = "1M" | "3M" | "6M" | "1Y";
export type MacroTheme = "all" | "growth" | "inflation" | "policy" | "recession_risk";

export type CommodityMode =
  | "overview"
  | "energy"
  | "metals"
  | "curves_spreads"
  | "inventories_fundamentals"
  | "events_cross_domain";

export interface MacroContextState {
  mode: MacroMode;
  region: MacroRegion;
  timeframe: MacroTimeframe;
  theme: MacroTheme;
  comparisonRegion: MacroRegion | null;
}

export interface ConnectionState {
  connected: boolean;
  status_text: string;
  action_text: string;
  action_enabled: boolean;
  active_account: string | null;
}

export interface SystemStatus {
  healthy: boolean;
  app_name: string;
  backend: string;
  mock_mode: boolean;
  base_currency: string;
  market_data_mode: string;
  connection: ConnectionState;
  cached_symbols: string[];
}

export interface BaseCurrencyResponse extends SystemStatus {
  lines: string[];
}

// Asistente de primer arranque (GET/POST /system/setup). Nunca contiene valores de claves de API.
export type SetupDataMode = "demo" | "live";
export type SetupValueSource = "argument" | "environment" | "setup" | "default";
export type SetupCoverageSource = "sample" | "public" | "broker" | "mixed" | "model" | "unavailable";

export interface SetupDataModeState {
  current: SetupDataMode;
  preference: SetupDataMode | null;
  source: SetupValueSource;
  restart_required: boolean;
  locked_by: string | null;
  detail: string;
}

export interface SetupValueState {
  current: string;
  source: SetupValueSource;
  locked_by: string | null;
  options: string[];
}

export interface SetupIbkrState {
  status: "demo" | "connected" | "disconnected";
  host: string;
  port: number;
  client_id: number;
  account_configured: boolean;
  detail: string;
  steps: string[];
}

export interface SetupSecIdentityState {
  status: "configured" | "missing";
  source: "environment" | "setup" | "missing";
  locked_by: string | null;
  name: string | null;
  email: string | null;
  detail: string;
}

export interface SetupCopilotState {
  status: "configured" | "demo" | "missing_key" | "disabled" | "unavailable";
  provider: string;
  detail: string;
  env_vars: string[];
  /** La clave está guardada en el .env pero este backend arrancó sin ella. */
  pending_restart?: boolean;
}

export interface SetupProviderRow {
  provider_id: string;
  display_name: string;
  configured: boolean;
  env_vars: string[];
  unlocks: string;
  pending_restart?: boolean;
}

export interface SetupCoverageRow {
  tab_id: TabId;
  label: string;
  source: SetupCoverageSource;
  detail: string;
}

export interface SetupReport {
  generated_at: string;
  schema_version: number;
  first_run: boolean;
  completed_at: string | null;
  data_mode: SetupDataModeState;
  base_currency: SetupValueState;
  market_data_mode: SetupValueState;
  ibkr: SetupIbkrState;
  sec_identity: SetupSecIdentityState;
  copilot: SetupCopilotState;
  providers: SetupProviderRow[];
  coverage_by_mode: Record<SetupDataMode, SetupCoverageRow[]>;
  config: {
    env_file_path: string | null;
    env_file_present: boolean;
    setup_file_path: string;
  };
  warnings: string[];
}

export interface SetupUpdateRequest {
  data_mode?: SetupDataMode;
  base_currency?: string;
  market_data_mode?: string;
  sec_identity?: { name: string; email: string };
  clear_sec_identity?: boolean;
  complete?: boolean;
}

export interface SetupUpdateResponse extends SetupReport {
  lines: string[];
}

/** Informe de «Report a problem»: solo estado no sensible, generado en local (ver diagnostic_report.py). */
export interface DiagnosticReport {
  schema: string;
  generated_at: string;
  excluded: string[];
  note: string | null;
  [key: string]: unknown;
}

export interface DiagnosticReportResponse {
  report: DiagnosticReport;
  path: string | null;
}

export interface DiagnosticsResponse {
  generated_at: string;
  mock_mode: boolean;
  base_currency: string;
  market_data_mode: string;
  connection: ConnectionState;
  history_cache: Record<string, number>;
  local_history_entries: number;
  local_history_path: string;
  recent_errors: string[];
  cached_symbols: string[];
  research_scope_type: string;
  research_primary_symbol: string | null;
  research_synthetic_count: number;
  iv_running: boolean;
  iv_status_text: string;
  iv_active_symbol: string | null;
}

export interface ProviderUsageCall {
  provider_id: string;
  endpoint: string;
  status: string;
  cache_status: string | null;
  duration_ms: number;
  recorded_at: string;
  message: string | null;
  /** "http" para peticiones salientes registradas en urllib (GUA-20260903-10). */
  kind?: "provider" | "http" | string;
}

export interface ProviderUsageSummary {
  provider_id: string;
  call_count: number;
  success_count: number;
  unavailable_count: number;
  error_count: number;
  cache_hit_count: number;
  cache_miss_count: number;
  average_duration_ms: number;
  last_status: string | null;
  last_message: string | null;
  last_error: string | null;
  last_called_at: string | null;
  endpoints: string[];
  incomplete_count?: number;
  /** Peticiones HTTP incluidas en call_count (GUA-20260903-10). */
  http_request_count?: number;
}

export interface ProviderUsageHealth {
  provider_id: string;
  display_name: string;
  health_status: string;
  health_label: string;
  expected_when: string;
  reason: string;
  action_label: string | null;
  call_count: number;
  success_count: number;
  unavailable_count: number;
  error_count: number;
  last_called_at: string | null;
}

export interface ProviderUsageResponse {
  generated_at: string;
  providers: ProviderUsageSummary[];
  health: ProviderUsageHealth[];
  recent_calls: ProviderUsageCall[];
  total_calls: number;
  /** Todo lo registrado desde el arranque; total_calls es la ventana retenida (GUA-20260903-10). */
  lifetime_calls?: number;
  retained_limit?: number;
  source_provider: string;
  origin: string;
  transformation_note: string | null;
}

export interface NewsEventEntity {
  label: string;
  entity_type: string;
  normalized_id: string | null;
  symbol: string | null;
  metadata: Record<string, unknown>;
}

export interface NewsReportingSource {
  normalized_id: string;
  source_provider: string;
  source_name: string;
  url: string;
  published_at: string;
  retrieved_at: string;
  origin: string;
  provider_item_id: string | null;
  source_domain: string | null;
}

export interface NewsEventItem {
  normalized_id: string;
  title: string;
  url: string;
  source_provider: string;
  source_name: string;
  published_at: string;
  retrieved_at: string;
  origin: string;
  summary: string | null;
  source_domain: string | null;
  provider_item_id: string | null;
  detected_entities: NewsEventEntity[];
  tags: string[];
  freshness_label: string;
  source_reliability?: string;
  warnings: string[];
  transformation_note: string | null;
  reporting_sources?: NewsReportingSource[];
}

export interface NewsEventFeedResponse {
  items: NewsEventItem[];
  source_provider: string;
  retrieved_at: string;
  origin: string;
  freshness_label: string;
  warnings: string[];
  transformation_note: string | null;
}

export interface SitrepWorkspaceResponse {
  equities_overview: ResearchOverviewResponse | null;
  indices_overview: ResearchOverviewResponse | null;
  macro_snapshot: MacroSnapshot | null;
  commodities: CommodityWorkspaceResponse | null;
  prediction_markets: PredictionMarketListResponse | null;
  news: NewsEventFeedResponse | null;
  sections: string[];
  section_warnings: string[];
  source_provider: string;
  retrieved_at: string;
  origin: string;
  transformation_note: string | null;
}

export interface TimeSeriesPoint {
  timestamp: string;
  value: number;
  open?: number | null;
  high?: number | null;
  low?: number | null;
  close?: number | null;
  volume?: number | null;
}

export interface IvUnderlyingHistoryResponse {
  symbol: string;
  lookback_days: number;
  points: TimeSeriesPoint[];
  source_provider: string;
  source_label: string;
  origin: string;
  freshness_label: string;
  retrieved_at: string;
  warnings: string[];
  transformation_note: string | null;
}

export interface Position {
  symbol: string;
  sec_type: string;
  currency: string;
  quantity: number;
  avg_cost: number | null;
  market_price: number | null;
  market_value: number | null;
  unrealized_pnl: number | null;
  weight: number | null;
  base_market_value: number | null;
  fx_rate: number | null;
  instrument_id: string | null;
  display_symbol: string | null;
  exchange: string | null;
  primary_exchange: string | null;
  provider: string | null;
  provider_id: string | null;
}

export interface PortfolioSnapshot {
  timestamp: string;
  base_currency: string;
  account_summary: Record<string, string>;
  positions: Position[];
  total_market_value: number | null;
  total_cash: number | null;
  net_liquidation: number | null;
  day_pnl: number | null;
  day_pnl_pct: number | null;
  day_pnl_source: string | null;
  warnings: string[];
  state?: "ready" | "partial" | "empty" | "unavailable" | "failed";
  source_provider?: string;
  retrieved_at?: string | null;
  origin?: string;
  freshness_label?: string;
  transformation_note?: string | null;
  quote_mode?: string;
  market_data_mode?: string;
  complete?: boolean;
  connection_ready?: boolean;
  account_summary_available?: boolean;
  account_subscription_usable?: boolean;
  requested_position_count?: number;
  quoted_position_count?: number;
  missing_quote_count?: number;
  missing_quote_symbols?: string[];
  cached_quote_count?: number;
  cached_quote_symbols?: string[];
  delayed_quote_count?: number;
  delayed_quote_symbols?: string[];
  /** GUA-20261202-15: quotes that are a previous session's close, not a mark from this one. */
  close_quote_symbols?: string[];
  available_value_count?: number;
  history_store_health?: PortfolioHistoryHealth | null;
}

export interface PortfolioHistoryPoint {
  timestamp: string;
  portfolio_value: number;
  net_liquidation: number | null;
  market_value: number | null;
  cash: number | null;
  base_currency: string | null;
}

export interface PortfolioHistoryResponse {
  source: string;
  points: PortfolioHistoryPoint[];
  state?: "ready" | "empty" | "recovered" | "degraded" | "failed";
  source_provider?: string;
  retrieved_at?: string | null;
  origin?: string;
  freshness_label?: string;
  transformation_note?: string | null;
  warnings?: string[];
  health?: PortfolioHistoryHealth;
}

export interface PortfolioHistoryHealth {
  status: "ready" | "empty" | "recovered" | "degraded" | "failed";
  point_count: number;
  base_currency: string | null;
  first_timestamp: string | null;
  last_timestamp: string | null;
  malformed_row_count: number;
  duplicate_row_count: number;
  recovery_archive_name: string | null;
  last_write_at: string | null;
  warnings: string[];
}

export interface PortfolioPerformanceResponse {
  benchmark_symbol: string;
  benchmark_source: string;
  benchmark_source_provider?: "mock" | "ibkr" | "gamma_cash_0" | "unavailable" | string;
  performance_points: TimeSeriesPoint[];
  benchmark_points: TimeSeriesPoint[];
  portfolio_base_value: number | null;
  missing_symbols: string[];
  day_pnl: number | null;
  day_pnl_pct: number | null;
  day_pnl_source: string | null;
  message: string | null;
  warnings: string[];
  state?: "ready" | "partial" | "unavailable" | "failed";
  source_provider?: string;
  retrieved_at?: string | null;
  origin?: string;
  freshness_label?: string;
  transformation_note?: string | null;
  complete?: boolean;
  requested_position_count?: number;
  covered_position_count?: number;
  history_coverage_ratio?: number | null;
  missing_history_symbols?: string[];
  missing_fx_symbols?: string[];
  history_source?: string;
  history_source_provider?: string;
  history_freshness_label?: string;
  history_transformation_note?: string | null;
  history_point_count?: number;
  benchmark_freshness_label?: string;
  benchmark_transformation_note?: string | null;
}

export interface PortfolioHistoryClearResponse {
  success: boolean;
  lines: string[];
  archived: boolean;
  archive_name: string | null;
}

export interface ResearchWeightPoint {
  symbol: string;
  weight: number;
  instrument_id: string | null;
  display_symbol: string | null;
}

export interface ResearchSummary {
  total_return: number | null;
  annual_return: number | null;
  annual_vol: number | null;
  max_drawdown: number | null;
  beta: number | null;
  correlation: number | null;
}

export interface ResearchStructure {
  total_weight: number | null;
  top_weight: number | null;
  top5_weight: number | null;
  concentration_hhi: number | null;
  effective_positions: number | null;
  aligned_symbol_count: number;
}

export interface ResearchCoverage {
  available_symbols: string[];
  missing_symbols: string[];
  benchmark_overlap_count: number;
}

export interface ResearchConstituent {
  symbol: string;
  weight: number;
  instrument_id: string | null;
  display_symbol: string | null;
  total_return: number | null;
  annual_vol: number | null;
  max_drawdown: number | null;
  weighted_return: number | null;
}

export interface ResearchResult {
  scope_type: string;
  benchmark_symbol: string;
  primary_symbol: string | null;
  observations_count: number;
  latest_daily_return: number | null;
  latest_daily_return_at: string | null;
  latest_price: number | null;
  latest_price_at: string | null;
  snapshot: PortfolioSnapshot | null;
  performance_points: TimeSeriesPoint[];
  benchmark_points: TimeSeriesPoint[];
  primary_price_points: TimeSeriesPoint[];
  weights: ResearchWeightPoint[];
  summary: ResearchSummary;
  structure: ResearchStructure;
  coverage: ResearchCoverage;
  constituents: ResearchConstituent[];
  warnings: string[];
  source_provider?: string;
  history_source_label?: string | null;
  freshness_label?: string;
}

export type ResearchOverviewMetricId = "return" | "volatility" | "beta" | "drawdown" | "relative_return";
export type ResearchOverviewSortId =
  | "market_cap_desc"
  | "universe_weight_desc"
  | "return_desc"
  | "volatility_desc"
  | "beta_desc"
  | "drawdown_desc";

export interface ResearchOverviewUniverseInstrument {
  symbol: string;
  label: string;
  group: string;
  sector: string;
  industry: string | null;
  weight: number;
  market_cap_usd: number | null;
  index_weight: number | null;
  sort_rank: number | null;
  currency: string;
  exchange: string;
  sec_type: string;
}

export interface ResearchOverviewUniverse {
  universe_id: string;
  label: string;
  description: string;
  instruments: ResearchOverviewUniverseInstrument[];
  limitations: string[];
  metadata_source_label: string;
  coverage_label: string;
  is_complete_universe: boolean;
}

export interface ResearchOverviewMetricOption {
  metric_id: ResearchOverviewMetricId;
  label: string;
  description: string;
}

export interface ResearchOverviewSortOption {
  sort_id: ResearchOverviewSortId;
  label: string;
  description: string;
}

export interface ResearchOverviewMetrics {
  total_return: number | null;
  latest_daily_return?: number | null;
  latest_daily_return_at?: string | null;
  annual_volatility: number | null;
  beta: number | null;
  max_drawdown: number | null;
  relative_return: number | null;
  latest_price: number | null;
  observation_count: number;
}

export interface ResearchOverviewNode {
  node_id: string;
  normalized_id: string;
  label: string;
  level: "group" | "instrument" | string;
  parent_id: string | null;
  group: string | null;
  sector: string | null;
  industry: string | null;
  symbol: string | null;
  instrument_id: string | null;
  weight: number | null;
  market_cap_usd: number | null;
  index_weight: number | null;
  sort_rank: number | null;
  size: number;
  metrics: ResearchOverviewMetrics;
  source_provider: string;
  retrieved_at: string;
  origin: string;
  transformation_note: string | null;
  freshness_label: string;
  warnings: string[];
}

export interface ResearchOverviewCoverage {
  instrument_count: number;
  priced_count: number;
  missing_symbols: string[];
  benchmark_symbol: string;
  benchmark_available: boolean;
  benchmark_observation_count: number;
  coverage_ratio: number;
  missing_count: number;
  thin_history_symbols: string[];
  min_observation_count: number;
  max_observation_count: number;
  coverage_label: string;
  history_source_label: string;
  metadata_source_label: string;
}

export interface ResearchOverviewRankItem {
  node_id: string;
  label: string;
  group: string | null;
  symbol: string | null;
  value: number | null;
}

export interface ResearchOverviewRankings {
  leaders: ResearchOverviewRankItem[];
  laggards: ResearchOverviewRankItem[];
  highest_volatility: ResearchOverviewRankItem[];
  highest_beta: ResearchOverviewRankItem[];
  largest_drawdowns: ResearchOverviewRankItem[];
}

export interface ResearchOverviewSummary {
  leading_group: ResearchOverviewRankItem | null;
  lagging_group: ResearchOverviewRankItem | null;
  highest_volatility_group: ResearchOverviewRankItem | null;
  coverage_note: string | null;
}

export interface ResearchOverviewResponse {
  universe_id: string;
  universe_label: string;
  universe_description: string;
  timeframe: string;
  lookback_days: number;
  benchmark_symbol: string;
  available_universes: ResearchOverviewUniverse[];
  available_timeframes: string[];
  metric_options: ResearchOverviewMetricOption[];
  sort_options: ResearchOverviewSortOption[];
  nodes: ResearchOverviewNode[];
  coverage: ResearchOverviewCoverage;
  rankings: ResearchOverviewRankings;
  summary: ResearchOverviewSummary;
  warnings: string[];
  source_provider: string;
  retrieved_at: string;
  origin: string;
  transformation_note: string | null;
  freshness_label: string;
  history_source_label: string;
  metadata_source_label: string;
  coverage_label: string;
}

export interface ResearchReturnMetrics {
  total_return: number | null;
  annual_return: number | null;
  annual_volatility: number | null;
  sharpe_ratio: number | null;
  sortino_ratio: number | null;
  max_drawdown: number | null;
  max_drawdown_duration: number | null;
  observation_count: number;
  frequency: string;
  periods_per_year: number;
  start_date: string | null;
  end_date: string | null;
  benchmark_beta: number | null;
  benchmark_correlation: number | null;
  upside_capture: number | null;
  downside_capture: number | null;
  /** Observations per rolling window, so rolling columns can name their horizon. */
  rolling_window?: number | null;
}

export interface ResearchRollingPoint {
  timestamp: string;
  rolling_return: number | null;
  rolling_volatility: number | null;
  rolling_beta: number | null;
  rolling_correlation: number | null;
}

export interface ResearchPeriodReturn {
  period: string;
  value: number | null;
}

export interface StrategyLabResult {
  analytical_provenance?: Record<string, unknown> | null;
  name: string;
  value_kind: "return" | "level" | string;
  benchmark_column: string | null;
  benchmark_value_kind: "return" | "level" | string;
  metrics: ResearchReturnMetrics;
  returns_points: TimeSeriesPoint[];
  equity_curve_points: TimeSeriesPoint[];
  drawdown_points: TimeSeriesPoint[];
  benchmark_points: TimeSeriesPoint[];
  benchmark_equity_curve_points: TimeSeriesPoint[];
  rolling_points: ResearchRollingPoint[];
  monthly_returns: ResearchPeriodReturn[];
  annual_returns: ResearchPeriodReturn[];
  warnings: string[];
  source_provider: string;
  retrieved_at: string;
  origin: string;
  transformation_note: string | null;
  freshness_label: string;
}

export type ResearchObjectResolverCapability = "return_leg" | "benchmark" | "lens" | "overlay" | "reference_only";

export interface ResearchObjectReturnPoint {
  timestamp: string;
  value: number;
}

export interface ResearchBookRiskLeg {
  leg_id: string;
  label: string;
  symbol: string;
  instrument_id: string;
  weight: number;
  return_points: ResearchObjectReturnPoint[];
  source_provider: string | null;
  warnings: string[];
}

export interface GammaResearchObject {
  object_id: string;
  object_type: string;
  display_name: string;
  source_tab: string;
  source_mode: string | null;
  resolver_capabilities: ResearchObjectResolverCapability[];
  symbols: string[];
  constituents: Record<string, unknown>[];
  weights: Record<string, unknown>[];
  available_start: string | null;
  available_end: string | null;
  provider_summary: string | null;
  provenance: Record<string, unknown>;
  warnings: string[];
  return_points: ResearchObjectReturnPoint[];
  risk_legs?: ResearchBookRiskLeg[];
}

export interface StrategyLabCompositionLegInput {
  object: GammaResearchObject;
  weight: number;
}

export type StrategyLabPortfolioLegAssetClass =
  | "equity"
  | "etf"
  | "commodity"
  | "prediction_contract"
  | "crypto"
  | "custom_stream"
  | string;

export interface StrategyLabPortfolioLegInput {
  label: string;
  asset_class: StrategyLabPortfolioLegAssetClass;
  identifier: string;
  weight: number;
  value_kind: "return" | "level";
  return_points: ResearchObjectReturnPoint[];
  object?: GammaResearchObject | null;
}

export interface StrategyLabCompositionResult extends StrategyLabResult {
  portfolio_inputs?: StrategyLabPortfolioInputs | null;
  leg_contributions: Record<string, number>;
  risk_legs?: ResearchBookRiskLeg[];
  lenses: GammaResearchObject[];
  overlays: GammaResearchObject[];
  alignment_diagnostics: Record<string, unknown>;
}

export interface StrategyLabPortfolioInputs {
  name: string;
  legs: StrategyLabPortfolioLegInput[];
  lenses: GammaResearchObject[];
  overlays: GammaResearchObject[];
  benchmark_symbol: string | null;
  benchmark_object: GammaResearchObject | null;
  lookback_days: number;
  min_observations: number;
}

export interface StrategyLabBookValidation {
  valid: boolean;
  errors: string[];
  warnings: string[];
  usable_leg_count: number;
  requested_leg_count: number;
  aligned_observation_count: number;
  min_observations: number;
  alignment_diagnostics: Record<string, unknown>;
  retrieved_at: string;
  origin: string;
}

export interface ResearchComparisonLegResult {
  label: string;
  object_type: string;
  metrics: ResearchReturnMetrics;
  returns_points: TimeSeriesPoint[];
  normalized_nav_points: TimeSeriesPoint[];
  drawdown_points: TimeSeriesPoint[];
}

export interface ResearchCompareResult {
  left: ResearchComparisonLegResult;
  right: ResearchComparisonLegResult;
  left_observation_count: number;
  right_observation_count: number;
  aligned_observation_count: number;
  overlap_start: string | null;
  overlap_end: string | null;
  relative_return: number | null;
  volatility_difference: number | null;
  max_drawdown_difference: number | null;
  correlation: number | null;
  beta: number | null;
  relative_nav_points: TimeSeriesPoint[];
  relative_drawdown_points: TimeSeriesPoint[];
  warnings: string[];
  source_provider: string;
  retrieved_at: string;
  origin: string;
  transformation_note: string | null;
  freshness_label: string;
}

export interface SavedResearchItem {
  id: string;
  schema_version: number;
  object_type: string;
  title: string;
  notes: string;
  payload: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface SavedResearchListResponse {
  items: SavedResearchItem[];
}

export interface SavedResearchDeleteResponse {
  success: boolean;
}

export interface RiskMetrics {
  alpha: number;
  lookback_days: number;
  horizon_days: number;
  portfolio_value: number;
  historical_var: number | null;
  historical_cvar: number | null;
  parametric_var: number | null;
  daily_vol: number | null;
  annual_vol: number | null;
  max_drawdown: number | null;
  beta: number | null;
  correlation: number | null;
  alpha_annual: number | null;
  covered_portfolio_value: number | null;
  covered_risk_basis_value: number | null;
  risk_basis_value: number | null;
  risk_coverage_ratio: number | null;
  historical_var_total_estimate: number | null;
  historical_cvar_total_estimate: number | null;
  parametric_var_total_estimate: number | null;
  monte_carlo_model: string | null;
  monte_carlo_horizon_days: number | null;
  monte_carlo_num_simulations: number | null;
  monte_carlo_var: number | null;
  monte_carlo_cvar: number | null;
  monte_carlo_var_total_estimate: number | null;
  monte_carlo_cvar_total_estimate: number | null;
  aligned_obs_count: number | null;
  requested_lookback_days?: number | null;
  effective_start_date?: string | null;
  effective_end_date?: string | null;
  effective_span_calendar_days?: number | null;
  raw_observation_count?: number | null;
  dropped_observation_count?: number | null;
  return_calendar_basis?: string | null;
  benchmark_overlap_count: number | null;
  concentration_hhi: number | null;
  top5_weight: number | null;
  effective_bets: number | null;
}

export interface RiskContribution {
  symbol: string;
  instrument_id: string | null;
  display_symbol: string | null;
  weight: number | null;
  daily_vol: number | null;
  variance_contribution_pct: number | null;
  marginal_contribution_to_risk: number | null;
  component_var: number | null;
  // Contribución al CVaR histórico (moneda base); suma el CVaR histórico de la cartera.
  component_es?: number | null;
}

export interface IndexedValuePoint {
  index: number;
  value: number;
}

export interface RiskMonteCarloCharts {
  terminal_returns: number[];
  fan_percentiles: Record<string, IndexedValuePoint[]>;
  sample_paths: Record<string, IndexedValuePoint[]>;
}

export interface RiskFrontierWeight {
  symbol: string;
  instrument_id: string | null;
  display_symbol: string | null;
  weight: number;
}

export interface RiskFrontierPoint {
  label: string;
  kind:
    | "current"
    | "candidate"
    | "frontier"
    | "asset"
    | "risk_free"
    | "universe_frontier"
    | "universe_asset"
    | "universe_candidate"
    | "cached_equity_asset"
    | "cached_equity_frontier"
    | "cached_equity_candidate"
    | "cml"
    | "portfolio_cml"
    | string;
  annual_return: number;
  annual_vol: number;
  sharpe: number | null;
  weights: RiskFrontierWeight[];
  history_rows?: number | null;
  history_start?: string | null;
  history_end?: string | null;
  source_provider?: string | null;
}

export interface RiskCorrelationAsset {
  // Columna a la que se refieren las celdas; en libros de investigación es el leg_id.
  key?: string | null;
  symbol: string;
  instrument_id: string | null;
  display_symbol: string | null;
}

export interface RiskCorrelationCell {
  row: string;
  column: string;
  correlation: number | null;
}

export interface RiskCorrelationMatrix {
  assets: RiskCorrelationAsset[];
  cells: RiskCorrelationCell[];
}

export interface RiskDependencyNetworkNode {
  symbol: string;
  label: string;
  cluster_id: number;
  is_portfolio: boolean;
  portfolio_weight: number | null;
  risk_contribution: number | null;
  annual_vol: number | null;
  degree: number;
  strength: number;
  centrality: number;
  source_provider: string | null;
}

export interface RiskDependencyNetworkEdge {
  source: string;
  target: string;
  partial_correlation: number;
  strength: number;
  sign: number;
}

export interface RiskDependencyNetworkCluster {
  cluster_id: number;
  label: string;
  node_count: number;
  portfolio_node_count: number;
  portfolio_weight: number;
  average_annual_vol: number | null;
  density: number;
  top_symbols: string[];
  central_symbols: string[];
}

export interface RiskDependencyNetwork {
  nodes: RiskDependencyNetworkNode[];
  edges: RiskDependencyNetworkEdge[];
  clusters: RiskDependencyNetworkCluster[];
  methodology: string | null;
  universe_size: number;
  observation_count: number;
  edge_threshold: number | null;
  warnings: string[];
  source_provider: string;
}

export interface ExcludedAsset {
  symbol: string;
  instrument_id: string | null;
  display_symbol: string | null;
  reason: string;
}

export interface RiskResult {
  source_scope: "portfolio" | "research" | "research_book" | string;
  source_label: string | null;
  source_object_id: string | null;
  source_origin: string | null;
  metrics: RiskMetrics;
  portfolio_return_points: TimeSeriesPoint[];
  benchmark_return_points: TimeSeriesPoint[];
  contributions: RiskContribution[];
  monte_carlo: RiskMonteCarloCharts;
  frontier_points: RiskFrontierPoint[];
  correlation_matrix: RiskCorrelationMatrix;
  dependency_network: RiskDependencyNetwork;
  excluded_assets: ExcludedAsset[];
  warnings: string[];
  // Días de cola sobre los que se reparte el CVaR histórico.
  component_es_tail_days?: number | null;
  // Riesgo en días tranquilos frente a días de alta volatilidad del benchmark.
  regime_analysis?: RiskRegimeAnalysis;
}

export interface RiskRegimeStats {
  regime: "calm" | "stressed" | string;
  observation_count: number;
  annual_vol: number | null;
  historical_var: number | null;
  historical_cvar: number | null;
  benchmark_correlation: number | null;
  benchmark_annual_vol: number | null;
}

export interface RiskRegimeAnalysis {
  status: "available" | "unavailable" | string;
  window_days: number;
  threshold_annual_vol: number | null;
  regimes: RiskRegimeStats[];
  observation_count: number;
  note: string | null;
  method: string | null;
}

export interface RiskStressLeg {
  symbol: string;
  instrument_id: string | null;
  display_symbol: string | null;
  weight: number;
  status: "covered" | "missing" | string;
  episode_return: number | null;
  pnl: number | null;
  contribution_share: number | null;
  start_price_date: string | null;
  end_price_date: string | null;
  note: string | null;
}

export interface RiskStressEpisode {
  episode_id: string;
  label: string;
  start: string;
  end: string;
  description: string;
  // Tipo de episodio y serie que fija la ventana (GUA-20261021-9).
  kind?: "equity" | "commodity" | string;
  anchor?: string | null;
  status: "full" | "partial" | "unavailable" | string;
  book_return: number | null;
  book_pnl: number | null;
  benchmark_return: number | null;
  active_return: number | null;
  max_drawdown: number | null;
  worst_day_return: number | null;
  worst_day_date: string | null;
  covered_gross_weight: number;
  gross_weight: number;
  observation_count: number;
  legs: RiskStressLeg[];
  /** "net": share of the book result; "gross": share of Σ|leg P&L| when legs offset. */
  contribution_basis?: "net" | "gross" | string;
  note: string | null;
}

export interface RiskStressReplay {
  episodes: RiskStressEpisode[];
  portfolio_value: number;
  base_currency: string;
  benchmark_symbol: string;
  lookback_days: number;
  method: string;
  warnings: string[];
  // Ventana de precios disponible y resumen de una línea si ningún episodio queda cubierto.
  history_start?: string | null;
  history_end?: string | null;
  coverage_summary?: string | null;
}

export interface PredictionMarketOutcome {
  outcome_id: string;
  label: string;
  probability: number | null;
  token_id: string | null;
  resolved: boolean | null;
  winner: boolean | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface PredictionMarketFreshness {
  status: string;
  is_stale: boolean;
  is_broken: boolean;
  reason: string | null;
  last_history_point_at: string | null;
  retrieval_age_seconds: number | null;
  history_lag_seconds: number | null;
}

export interface PredictionMarket {
  market_id: string;
  venue: string;
  title: string;
  subtitle: string | null;
  description: string | null;
  status: string;
  category: string | null;
  event_id: string | null;
  event_title: string | null;
  series_id: string | null;
  series_title: string | null;
  provider_market_id: string;
  provider_condition_id: string | null;
  provider_event_id: string | null;
  provider_series_id: string | null;
  slug: string | null;
  end_time: string | null;
  open_time: string | null;
  close_time: string | null;
  current_probability: number | null;
  probability_label: string | null;
  volume: number | null;
  volume_24h: number | null;
  liquidity: number | null;
  open_interest: number | null;
  best_bid: number | null;
  best_ask: number | null;
  spread: number | null;
  recent_price_change: number | null;
  resolved_probability: number | null;
  resolution_outcome: boolean | null;
  image_url: string | null;
  resolution_source: string | null;
  outcomes: PredictionMarketOutcome[];
  tags: string[];
  freshness: PredictionMarketFreshness | null;
  research_score: number | null;
  research_rationale: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface PredictionVenueStatus {
  venue: string;
  status: string;
  message: string | null;
  total_markets: number;
  matched_markets: number;
  visible_markets: number;
  stale_markets: number;
  broken_markets: number;
  retrieved_at: string | null;
}

export interface PredictionMarketListResponse {
  markets: PredictionMarket[];
  venues: PredictionVenueStatus[];
  warnings: string[];
}

export interface PredictionProbabilityPoint {
  timestamp: string;
  probability: number;
  volume: number | null;
  open_interest: number | null;
  bid: number | null;
  ask: number | null;
  spread: number | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export type PredictionMarketsMode = "screener" | "contract" | "compare" | "calibration";

export type PredictionHistoryRange = "1d" | "1w" | "1m" | "3m" | "6m" | "1y" | "max";

export interface PredictionHistoryStats {
  point_count: number;
  first_timestamp: string | null;
  last_timestamp: string | null;
  span_days: number | null;
  first_probability: number | null;
  last_probability: number | null;
  change: number | null;
  high: number | null;
  low: number | null;
  range_width: number | null;
  percentile_of_range: number | null;
  max_move: number | null;
  max_move_at: string | null;
  daily_volatility: number | null;
  share_above_half: number | null;
  median_gap_seconds: number | null;
  largest_gap_seconds: number | null;
}

export interface PredictionProbabilityHistoryResponse {
  market_id: string;
  points: PredictionProbabilityPoint[];
  venue: string;
  outcome_id: string | null;
  outcome_label: string | null;
  requested_range: string;
  effective_range: string;
  requested_resolution_minutes: number | null;
  effective_resolution_minutes: number | null;
  window_start: string | null;
  window_end: string | null;
  coverage_start: string | null;
  coverage_end: string | null;
  windowing: string;
  stats: PredictionHistoryStats | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface PredictionOutcomeSeries {
  outcome_id: string;
  label: string;
  probability: number | null;
  token_id: string | null;
  points: PredictionProbabilityPoint[];
  warnings: string[];
}

export interface PredictionOutcomeSeriesResponse {
  market_id: string;
  requested_range: string;
  series: PredictionOutcomeSeries[];
}

export interface PredictionComparisonLeg {
  market_id: string;
  venue: string;
  title: string;
  outcome_label: string | null;
  current_probability: number | null;
  status: string;
  end_time: string | null;
  event_id: string | null;
  event_title: string | null;
  points: PredictionProbabilityPoint[];
  stats: PredictionHistoryStats | null;
  coverage_start: string | null;
  coverage_end: string | null;
  warnings: string[];
  source_provider: string;
  origin: string;
}

export interface PredictionSpreadPoint {
  timestamp: string;
  spread: number;
}

export interface PredictionPairAnalytics {
  left_market_id: string;
  right_market_id: string;
  overlap_points: number;
  overlap_start: string | null;
  overlap_end: string | null;
  current_spread: number | null;
  mean_spread: number | null;
  max_spread: number | null;
  min_spread: number | null;
  spread_volatility: number | null;
  current_spread_percentile: number | null;
  correlation: number | null;
  spread_series: PredictionSpreadPoint[];
  warnings: string[];
}

export interface PredictionBasketSummary {
  leg_count: number;
  probability_sum: number | null;
  implied_overround: number | null;
  same_event: boolean;
  same_venue: boolean;
  venues: string[];
  note: string | null;
}

export interface PredictionMarketComparison {
  requested_range: string;
  effective_resolution_minutes: number | null;
  window_start: string | null;
  window_end: string | null;
  legs: PredictionComparisonLeg[];
  pairs: PredictionPairAnalytics[];
  basket: PredictionBasketSummary | null;
  warnings: string[];
  retrieved_at: string | null;
  transformation_note: string | null;
}

export interface PredictionWalletActivity {
  participant_id: string;
  display_name: string;
  venue: string;
  side: string;
  outcome_label: string | null;
  trade_count: number;
  total_size: number;
  average_price: number | null;
  first_seen: string | null;
  last_seen: string | null;
  current_edge: number | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface PredictionWalletSummary {
  market_id: string;
  venue: string;
  concentration_hhi: number | null;
  top_participant_share: number | null;
  total_trades: number;
  total_notional: number;
  participants: PredictionWalletActivity[];
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface RelatedPredictionMarket {
  market_id: string;
  venue: string;
  title: string;
  probability: number | null;
  price_gap: number | null;
  relationship: string;
  note: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
  // GUA-20261021-15: hermanos por agrupación del venue (null en análogos).
  sibling_scope?: "same_event" | "same_series" | null;
  sibling_order?: number | null;
  sibling_label?: string | null;
  group_id?: string | null;
  group_title?: string | null;
  end_time?: string | null;
}

export interface RelatedPredictionMarketListResponse {
  market_id: string;
  related: RelatedPredictionMarket[];
  /** Fuentes de RELATED que fallaron (p. ej. la consulta de series del venue). */
  warnings?: string[];
}

export interface PredictionBookLevel {
  price: number;
  size: number;
  notional: number;
  cumulative_size: number;
  cumulative_notional: number;
}

/** Read-only resting depth. Gamma reads the book; it never routes an order. */
export interface PredictionOrderBookDepth {
  market_id: string;
  venue: string;
  outcome_id: string | null;
  outcome_label: string | null;
  token_id: string | null;
  best_bid: number | null;
  best_ask: number | null;
  mid: number | null;
  spread: number | null;
  bids: PredictionBookLevel[];
  asks: PredictionBookLevel[];
  depth_band: number;
  bid_notional_within_band: number | null;
  ask_notional_within_band: number | null;
  total_bid_notional: number | null;
  total_ask_notional: number | null;
  depth_imbalance: number | null;
  reference_clip_notional: number;
  bid_slippage_reference: number | null;
  ask_slippage_reference: number | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface PredictionSavedWatchlistEntry {
  id: string;
  market_id: string;
  venue: string;
  title: string;
  probability: number | null;
  note: string;
  saved_at: string | null;
  updated_at: string | null;
}

export interface PredictionComparisonSet {
  id: string;
  name: string;
  market_ids: string[];
  range_key: string;
  resolution_minutes: number | null;
  note: string;
  saved_at: string | null;
  updated_at: string | null;
}

export interface PredictionSavedResearch {
  schema_version: number;
  watchlist: PredictionSavedWatchlistEntry[];
  comparison_sets: PredictionComparisonSet[];
  watchlist_limit: number;
  comparison_set_limit: number;
  warnings: string[];
}

export interface PredictionEventBookLeg {
  market_id: string;
  venue: string;
  title: string;
  subtitle: string | null;
  outcome_label: string | null;
  probability: number | null;
  best_bid: number | null;
  best_ask: number | null;
  spread: number | null;
  volume: number | null;
  liquidity: number | null;
  open_interest: number | null;
  status: string;
  end_time: string | null;
  resolution_source: string | null;
  is_anchor: boolean;
  divergence_flags: string[];
  /** Solo en escaleras: el peldaño contradice a otro anidado con él. */
  ladder_flags: string[];
}

export interface PredictionEventBookCompleteness {
  status: "complete" | "truncated" | "partial_pricing" | "unavailable";
  legs_returned: number;
  legs_priced: number;
  cap: number;
  truncated: boolean;
  note: string;
}

export interface PredictionEventBook {
  venue: string;
  anchor_market_id: string;
  event_id: string | null;
  event_title: string | null;
  provider_event_id: string | null;
  legs: PredictionEventBookLeg[];
  probability_sum: number | null;
  implied_overround: number | null;
  favorite_market_id: string | null;
  /** "venue_grouped_candidates", "cumulative_ladder" o "unverified". */
  exclusivity_signal: string;
  /** Only when the book is complete, fully priced, and venue-grouped as candidates. */
  overround_is_meaningful: boolean;
  /** Escalera acumulativa: sin suma ni overround; se revisa la monotonicidad. */
  ladder_kind: "date" | "threshold" | null;
  ladder_inversions: number;
  completeness: PredictionEventBookCompleteness | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface PredictionCalibrationBucket {
  label: string;
  sample_size: number;
  average_probability: number | null;
  realized_frequency: number | null;
  lead_time_hours: number;
  meets_minimum: boolean;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface PredictionCalibrationObservation {
  market_id: string;
  title: string;
  probability: number;
  outcome: boolean;
  settled_at: string | null;
  lead_time_hours: number;
  observed_at: string | null;
  observation_lag_hours: number | null;
  settlement_probability: number | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface PredictionCalibrationCurve {
  lead_time_hours: number;
  label: string;
  sample_size: number;
  buckets: PredictionCalibrationBucket[];
  brier_score: number | null;
  mean_signed_error: number | null;
  is_plottable: boolean;
  warnings: string[];
}

export interface PredictionCalibrationConvergence {
  sample_size: number;
  average_settlement_probability: number | null;
  average_distance_to_outcome: number | null;
  share_within_five_points: number | null;
  note: string;
}

/** `lead_time_history` is the measured method; the settlement variant is a labeled fallback. */
export type PredictionCalibrationMethod = "lead_time_history" | "settlement_last_trade_deprecated";

export interface PredictionCalibrationSummary {
  venue: string;
  sample_size: number;
  method: PredictionCalibrationMethod;
  is_validated: boolean;
  lead_times_hours: number[];
  curves: PredictionCalibrationCurve[];
  minimum_bucket_sample: number;
  minimum_curve_sample: number;
  resolved_markets_considered: number;
  markets_sampled: number;
  markets_without_history: number;
  sample_period_start: string | null;
  sample_period_end: string | null;
  /** Research-category composition of the measured sample. */
  sample_categories: Record<string, number>;
  research_share: number | null;
  convergence: PredictionCalibrationConvergence | null;
  observations: PredictionCalibrationObservation[];
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CryptoBasketConstituent {
  token_id: string;
  name: string | null;
  symbol: string | null;
  image_url: string | null;
}

export interface CryptoNarrativeBasket {
  basket_id: string;
  label: string;
  description: string | null;
  market_cap: number | null;
  market_cap_change_pct_24h: number | null;
  volume_24h: number | null;
  top_tokens: CryptoBasketConstituent[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
  /** "category_members": membership from the category's member list; "top_tokens": its top three names only. */
  membership_basis: "category_members" | "top_tokens";
  member_count: number | null;
  member_list_capped: boolean;
  members_retrieved_at: string | null;
}

export interface CryptoToken {
  token_id: string;
  symbol: string;
  name: string;
  image_url: string | null;
  chain: string | null;
  asset_platform_id: string | null;
  geckoterminal_network: string | null;
  contract_address: string | null;
  market_cap_rank: number | null;
  current_price: number | null;
  market_cap: number | null;
  fully_diluted_valuation: number | null;
  total_volume: number | null;
  circulating_supply: number | null;
  total_supply: number | null;
  max_supply: number | null;
  price_change_pct_24h: number | null;
  price_change_pct_7d: number | null;
  price_change_pct_30d: number | null;
  market_cap_change_pct_24h: number | null;
  high_24h: number | null;
  low_24h: number | null;
  homepage_url: string | null;
  description: string | null;
  categories: string[];
  narrative_labels: string[];
  layer_bucket: string | null;
  /** Stablecoin o activo tokenizado: no puntúa ni entra en los rankings de flujo (GUA-20261202-6). */
  asset_class?: "stablecoin" | "tokenized_asset" | null;
  turnover_ratio_24h: number | null;
  fdv_premium_ratio: number | null;
  screen_score: number | null;
  screen_rationale: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
  /** Avisos visibles: copia guardada servida o detalle no disponible (GUA-20261202-10). */
  warnings?: string[];
}

export interface CryptoWorkspaceResponse {
  tokens: CryptoToken[];
  narratives: CryptoNarrativeBasket[];
  warnings: string[];
}

export interface CryptoPricePoint {
  timestamp: string;
  price: number;
  market_cap: number | null;
  total_volume: number | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CryptoPriceHistoryResponse {
  token_id: string;
  points: CryptoPricePoint[];
  /** Copia guardada servida porque CoinGecko falló (GUA-20261202-10). */
  warnings?: string[];
}

export interface CryptoDexPool {
  pool_id: string;
  network: string;
  dex: string;
  pair_name: string;
  address: string;
  quote_token_symbol: string | null;
  base_token_price_usd: number | null;
  fdv_usd: number | null;
  market_cap_usd: number | null;
  reserve_usd: number | null;
  volume_24h: number | null;
  price_change_pct_24h: number | null;
  buys_24h: number;
  sells_24h: number;
  buyers_24h: number;
  sellers_24h: number;
  pool_created_at: string | null;
  base_address?: string | null;
  quote_address?: string | null;
  quote_price_usd?: number | null;
  /** Precio del token elegido en este pool, del lado del par en el que está (GUA-20261202-8). */
  venue_side?: "base" | "quote" | null;
  venue_price_usd?: number | null;
  venue_price_basis?: "contract" | "symbol" | null;
  venue_price_deviation_pct?: number | null;
  /** Por qué este pool de la búsqueda no cuenta en los totales (GUA-20261203-1). */
  excluded_reason?: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CryptoDexLiquiditySummary {
  token_id: string;
  lookup_strategy: string;
  matched_networks: string[];
  total_reserve_usd: number | null;
  total_volume_24h: number | null;
  total_buys_24h: number;
  total_sells_24h: number;
  total_buyers_24h: number;
  total_sellers_24h: number;
  dominant_dex: string | null;
  pools: CryptoDexPool[];
  /** Pools que la búsqueda emparejó pero que no son el token de forma comprobable (GUA-20261203-1). */
  excluded_pools?: CryptoDexPool[];
  excluded_pool_count?: number;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CryptoComparison {
  subject_token_id: string;
  target_kind: string;
  target_id: string;
  target_label: string;
  shared_categories: string[];
  subject_price_change_pct_24h: number | null;
  target_price_change_pct_24h: number | null;
  price_gap_pct_24h: number | null;
  subject_price_change_pct_7d: number | null;
  target_price_change_pct_7d: number | null;
  price_gap_pct_7d: number | null;
  subject_price_change_pct_30d: number | null;
  target_price_change_pct_30d: number | null;
  price_gap_pct_30d: number | null;
  subject_market_cap: number | null;
  target_market_cap: number | null;
  market_cap_ratio: number | null;
  subject_turnover_ratio_24h: number | null;
  target_turnover_ratio_24h: number | null;
  turnover_gap: number | null;
  summary: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CryptoFlowSummary {
  token_id: string;
  pool_count: number;
  matched_networks: string[];
  total_reserve_usd: number | null;
  total_volume_24h: number | null;
  dex_volume_share_of_total_volume: number | null;
  reserve_to_market_cap_ratio: number | null;
  top_pool_reserve_share: number | null;
  top_pool_volume_share: number | null;
  buy_pressure_pct: number | null;
  active_trader_proxy_24h: number;
  buy_sell_ratio: number | null;
  participant_balance_ratio: number | null;
  reserve_volume_ratio_24h: number | null;
  slippage_proxy_label: string | null;
  liquidity_concentration_label: string;
  flow_signal_label: string;
  summary: string | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CryptoPortfolioConstituent {
  token_id: string;
  symbol: string;
  name: string;
  input_weight: number;
  normalized_weight: number;
  market_cap: number | null;
  turnover_ratio_24h: number | null;
  narrative_labels: string[];
  layer_bucket: string | null;
}

export interface CryptoPortfolioNarrativeExposure {
  label: string;
  normalized_weight: number;
  constituent_count: number;
}

export interface CryptoPortfolioPoint {
  timestamp: string;
  value: number;
}

export interface CryptoSyntheticPortfolio {
  lookback_days: number;
  benchmark_token_id: string;
  benchmark_label: string;
  constituents: CryptoPortfolioConstituent[];
  narrative_exposures: CryptoPortfolioNarrativeExposure[];
  portfolio_points: CryptoPortfolioPoint[];
  benchmark_points: CryptoPortfolioPoint[];
  cumulative_return_pct: number | null;
  benchmark_return_pct: number | null;
  relative_return_pct: number | null;
  annualized_volatility_pct: number | null;
  weighted_turnover_ratio_24h: number | null;
  weighted_market_cap: number | null;
  concentration_hhi: number | null;
  effective_positions: number | null;
  summary: string | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsSearchResult {
  ticker: string;
  name: string;
  cik: string;
  exchange: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsSearchResponse {
  results: FundamentalsSearchResult[];
}

export interface FundamentalsMetric {
  metric_id: string;
  label: string;
  value: number | null;
  display_value: string | null;
  unit: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsPricePoint {
  timestamp: string;
  price: number;
  open?: number | null;
  high?: number | null;
  low?: number | null;
  close?: number | null;
  volume?: number | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsFiling {
  form: string;
  filing_date: string;
  report_period: string | null;
  acceptance_datetime: string | null;
  accession_number: string | null;
  primary_document: string | null;
  is_amendment: boolean;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsCompany {
  ticker: string;
  cik: string;
  name: string;
  exchange: string | null;
  sic: string | null;
  sic_description: string | null;
  filer_category: string | null;
  fiscal_year_end: string | null;
  state_of_incorporation: string | null;
  phone: string | null;
  website: string | null;
  investor_website: string | null;
  description: string | null;
  latest_report_period: string | null;
  latest_filing_date: string | null;
  classification_labels: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsCompanySummary {
  ticker: string;
  summary: string | null;
  source_form: string | null;
  accession_number: string | null;
  filing_date: string | null;
  report_period: string | null;
  primary_document: string | null;
  section: string | null;
  source_url: string | null;
  model_provider: string | null;
  model: string | null;
  generated_at: string | null;
  confidence: number | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsPeriod {
  period_key: string;
  label: string;
  fiscal_year: number | null;
  fiscal_period: string | null;
  start_date: string | null;
  end_date: string | null;
  filing_date: string | null;
  form: string | null;
  accession_number: string | null;
  is_amendment: boolean;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsStatementCell {
  period_key: string;
  value: number | null;
  display_value: string | null;
  start_date: string | null;
  end_date: string | null;
  filing_date: string | null;
  form: string | null;
  accession_number: string | null;
  is_amendment: boolean;
  concept_name: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsStatementLine {
  line_key: string;
  label: string;
  statement: string;
  unit: string;
  cells: FundamentalsStatementCell[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsStatementView {
  statement: string;
  basis: string;
  periods: FundamentalsPeriod[];
  lines: FundamentalsStatementLine[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsPeerCandidate {
  ticker: string;
  name: string;
  reason: string | null;
  exchange: string | null;
  classification_label: string | null;
  market_cap: number | null;
  revenue: number | null;
  selected: boolean;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsPeerBasket {
  focal_ticker: string;
  basket_label: string;
  peer_tickers: string[];
  display_order: string[];
  user_edited: boolean;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsPeerHeatmapCell {
  ticker: string;
  value: number | null;
  display_value: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsPeerHeatmapMetricRow {
  metric_id: string;
  label: string;
  family: string;
  cells: FundamentalsPeerHeatmapCell[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsPeerHeatmapView {
  tickers: string[];
  rows: FundamentalsPeerHeatmapMetricRow[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsPeerComparison {
  ticker: string;
  name: string;
  selected: boolean;
  candidate_reason: string | null;
  metrics: FundamentalsMetric[];
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsPeerDiagnostics {
  ticker: string;
  missing_metric_ids: string[];
  warning: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsPeers {
  company: FundamentalsCompany;
  peer_basket: FundamentalsPeerBasket;
  peer_candidates: FundamentalsPeerCandidate[];
  peer_heatmap: FundamentalsPeerHeatmapView | null;
  comparisons: FundamentalsPeerComparison[];
  diagnostics: FundamentalsPeerDiagnostics[];
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsDcfRow {
  line_key: string;
  label: string;
  unit: string;
  values: Array<number | null>;
  display_values: Array<string | null>;
  editable: boolean;
  overridden: boolean[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsDcfValuationSummary {
  scenario_id: string;
  label: string;
  enterprise_value: number | null;
  equity_value: number | null;
  implied_value_per_share: number | null;
  implied_value_low: number | null;
  implied_value_high: number | null;
  upside_downside_pct: number | null;
  terminal_value: number | null;
  discounted_terminal_value: number | null;
  discounted_cash_flow_value: number | null;
  current_price: number | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsDcfBridgeRow {
  row_id: string;
  label: string;
  value: number | null;
  display_value: string | null;
  unit: string | null;
  note: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsDcfSanityCheck {
  check_id: string;
  label: string;
  severity: "ok" | "warning" | "error" | string;
  value: number | null;
  display_value: string | null;
  benchmark: string | null;
  message: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsDcfSensitivityCell {
  wacc_pct: number;
  terminal_growth_pct: number;
  implied_value_per_share: number | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsDcfSensitivityMatrix {
  wacc_values: number[];
  terminal_growth_values: number[];
  rows: FundamentalsDcfSensitivityCell[][];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsDcfScenario {
  scenario_id: string;
  label: string;
  assumptions: Record<string, unknown>;
  overrides: Record<string, Array<number | null>>;
  assumption_rows: FundamentalsDcfRow[];
  projection_rows: FundamentalsDcfRow[];
  cost_of_capital_rows: FundamentalsDcfBridgeRow[];
  valuation_bridge_rows: FundamentalsDcfBridgeRow[];
  sanity_checks: FundamentalsDcfSanityCheck[];
  summary: FundamentalsDcfValuationSummary | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsDcfModel {
  ticker: string;
  company_name: string;
  active_scenario_id: string;
  historical_year_labels: string[];
  projection_years: number[];
  actual_rows: FundamentalsDcfRow[];
  scenarios: FundamentalsDcfScenario[];
  sensitivity_matrix: FundamentalsDcfSensitivityMatrix | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsDcfSnapshot {
  snapshot_id: string;
  ticker: string;
  name: string;
  created_at: string;
  active_scenario_id: string;
  projection_years: number[];
  scenario_summaries: FundamentalsDcfValuationSummary[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsDcfSnapshotList {
  snapshots: FundamentalsDcfSnapshot[];
}

export interface FundamentalsSourceTrace {
  statement: string;
  basis: string;
  line_key: string;
  line_label: string;
  period_key: string;
  period_label: string | null;
  normalized_value: number | null;
  display_value: string | null;
  unit: string | null;
  concept_name: string | null;
  accession_number: string | null;
  filing_form: string | null;
  fiscal_year: number | null;
  fiscal_period: string | null;
  filing_date: string | null;
  report_period: string | null;
  is_amendment: boolean;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsCoverage {
  statement: string;
  basis: string;
  line_key: string;
  line_label: string;
  concept_names: string[];
  observed_periods: number;
  missing_periods: number;
  derived_observations: number;
  coverage_ratio: number | null;
  warning: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsRawNormalizedInspection {
  company: FundamentalsCompany;
  traces: FundamentalsSourceTrace[];
  coverage: FundamentalsCoverage[];
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsReference {
  company: FundamentalsCompany;
  filings: FundamentalsFiling[];
  inspection: FundamentalsRawNormalizedInspection | null;
  provider_warnings: string[];
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsReverseValuationDriver {
  driver_id: string;
  label: string;
  implied_value: number | null;
  display_value: string | null;
  base_value: number | null;
  base_display_value: string | null;
  gap_to_base: number | null;
  gap_display_value: string | null;
  target_enterprise_value: number | null;
  solved_enterprise_value: number | null;
  success: boolean;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsReverseValuationSensitivityCell {
  wacc_pct: number;
  terminal_growth_pct: number;
  implied_revenue_growth_pct: number | null;
  implied_ebit_margin_pct: number | null;
  implied_fcf_cagr_pct: number | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsReverseValuationSensitivityMatrix {
  wacc_values: number[];
  terminal_growth_values: number[];
  rows: FundamentalsReverseValuationSensitivityCell[][];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsReverseValuation {
  company: FundamentalsCompany;
  current_price: number | null;
  shares_outstanding: number | null;
  net_debt: number | null;
  target_equity_value: number | null;
  target_enterprise_value: number | null;
  base_case_summary: FundamentalsDcfValuationSummary | null;
  scenario_gap_metrics: FundamentalsMetric[];
  drivers: FundamentalsReverseValuationDriver[];
  sensitivity_matrix: FundamentalsReverseValuationSensitivityMatrix | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface FundamentalsOverview {
  company: FundamentalsCompany;
  company_summary: FundamentalsCompanySummary | null;
  headline_metrics: FundamentalsMetric[];
  price_history: FundamentalsPricePoint[];
  filings: FundamentalsFiling[];
  peer_candidates: FundamentalsPeerCandidate[];
  peer_basket: FundamentalsPeerBasket | null;
  peer_heatmap: FundamentalsPeerHeatmapView | null;
  dcf_summary: FundamentalsDcfValuationSummary[];
  warnings: string[];
}

export interface FundamentalsFinancials {
  company: FundamentalsCompany;
  annual_income_statement: FundamentalsStatementView;
  annual_balance_sheet: FundamentalsStatementView;
  annual_cash_flow_statement: FundamentalsStatementView;
  quarterly_income_statement: FundamentalsStatementView;
  quarterly_balance_sheet: FundamentalsStatementView;
  quarterly_cash_flow_statement: FundamentalsStatementView;
  annual_ratio_view: FundamentalsStatementView;
  quarterly_ratio_view: FundamentalsStatementView;
  filings: FundamentalsFiling[];
  warnings: string[];
}

export interface MacroSeriesPoint {
  timestamp: string;
  value: number;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroMetric {
  metric_id: string;
  label: string;
  value: number | null;
  display_value: string | null;
  unit: string | null;
  delta_value: number | null;
  delta_display: string | null;
  series_id: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
  comparison_region: string | null;
  comparison_label: string | null;
  comparison_value: number | null;
  comparison_display_value: string | null;
  comparison_delta_value: number | null;
  comparison_delta_display: string | null;
  gap_value: number | null;
  gap_display: string | null;
}

export interface MacroCurveNode {
  tenor: string;
  current_value: number | null;
  prior_value: number | null;
  change_bps: number | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroEvent {
  event_id: string;
  title: string;
  category: string;
  region: string;
  scheduled_at: string;
  relative_label: string | null;
  importance: string;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroLinkedPredictionMarket {
  market_id: string;
  venue: string;
  title: string;
  status: string;
  category: string | null;
  end_time: string | null;
  current_probability: number | null;
  probability_label: string | null;
  recent_price_change: number | null;
  change_display: string | null;
  research_score: number | null;
  macro_stance?: string | null;
  macro_alignment: string;
  macro_alignment_summary: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroEventReactionSignal {
  role: string;
  tone: string;
  signal_score: number;
  signal_score_display: string;
  move_value: number | null;
  move_display: string | null;
  before_display_value: string | null;
  after_display_value: string | null;
  observed_at?: string | null;
  observed_label?: string | null;
  lag_days?: number | null;
  lag_label?: string | null;
  interpretation: string;
  metric: MacroMetric;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroSeriesHistory {
  series_id: string;
  title: string;
  region: string;
  unit: string | null;
  frequency: string;
  theme: string;
  mode_tags: string[];
  points: MacroSeriesPoint[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroSnapshotCard {
  card_id: string;
  title: string;
  subtitle: string | null;
  summary: string;
  why_now?: string | null;
  mode_target: string;
  target_theme: string | null;
  signal_label?: string | null;
  drilldown_label?: string | null;
  metrics: MacroMetric[];
  linked_markets: MacroLinkedPredictionMarket[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroDivergenceSignal {
  role: string;
  tone: string;
  signal_score: number;
  signal_score_display: string;
  interpretation: string;
  metric: MacroMetric;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroLeadLagSignal {
  label: string;
  series_id?: string | null;
  role: string;
  tone: string;
  signal_score: number;
  signal_score_display?: string | null;
  move_value?: number | null;
  move_display?: string | null;
  observed_at?: string | null;
  observed_label?: string | null;
  lag_days?: number | null;
  lag_label?: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroCoherenceProfile {
  theme: string;
  direction_label: string;
  coherence_label: string;
  supporting_signals: number;
  opposing_signals: number;
  neutral_signals: number;
  lead_signal?: MacroLeadLagSignal | null;
  lag_signal?: MacroLeadLagSignal | null;
  lag_span_days?: number | null;
  lag_span_display?: string | null;
  summary: string;
  methodology?: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroDivergence {
  divergence_id: string;
  theme: string;
  region: string;
  headline: string;
  summary: string;
  score: number;
  label: string;
  metrics: MacroMetric[];
  series_ids: string[];
  primary_driver: MacroDivergenceSignal | null;
  counter_signal: MacroDivergenceSignal | null;
  coherence?: MacroCoherenceProfile | null;
  research_focus: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
  comparison_region: string | null;
  comparison_score: number | null;
  score_gap: number | null;
  score_gap_display: string | null;
}

export interface MacroThemeComparison {
  theme: string;
  headline: string;
  summary: string;
  agreement_label: string;
  metrics: MacroMetric[];
  linked_markets: MacroLinkedPredictionMarket[];
  primary_driver: MacroDivergenceSignal | null;
  counter_signal: MacroDivergenceSignal | null;
  coherence?: MacroCoherenceProfile | null;
  divergence_score: number | null;
  research_focus: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
  comparison_region: string | null;
  comparison_summary: string | null;
}

export interface MacroPolicyMeetingPathRow {
  meeting_id: string;
  title: string;
  scheduled_at: string;
  meeting_index: number;
  implied_policy_rate: number | null;
  implied_policy_rate_display: string | null;
  incremental_change_bps: number | null;
  incremental_change_display: string | null;
  cumulative_change_bps: number | null;
  cumulative_change_display: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroPolicyMeetingPathSummary {
  headline: string;
  summary: string;
  window_label: string;
  metrics: MacroMetric[];
  meetings: MacroPolicyMeetingPathRow[];
  research_focus: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroRatesPolicySummary {
  headline: string;
  summary: string;
  policy_metrics: MacroMetric[];
  curve_nodes: MacroCurveNode[];
  real_yield_metrics: MacroMetric[];
  events: MacroEvent[];
  linked_markets: MacroLinkedPredictionMarket[];
  path_headline: string | null;
  path_summary: string | null;
  path_metrics: MacroMetric[];
  path_research_focus: string | null;
  expectation_metrics?: MacroMetric[];
  expectation_summary?: string | null;
  expectation_caveat?: string | null;
  meeting_path: MacroPolicyMeetingPathSummary | null;
  market_alignment_label: string | null;
  market_alignment_summary: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
  comparison_region: string | null;
  comparison_summary: string | null;
}

export interface MacroTradePartnerRow {
  partner_code: string;
  partner_name: string;
  rank: number;
  export_value: number | null;
  import_value: number | null;
  total_trade_value: number | null;
  trade_balance: number | null;
  share_of_total: number | null;
  export_value_display: string | null;
  import_value_display: string | null;
  total_trade_value_display: string | null;
  trade_balance_display: string | null;
  share_of_total_display: string | null;
  interpretation: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroTradePartnerSummary {
  region: string;
  headline: string;
  summary: string;
  partners: MacroTradePartnerRow[];
  caveats: string[];
  research_focus: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroCountryCompareRow {
  metric_id: string;
  label: string;
  base_region: string;
  comparison_region: string;
  base_value: number | null;
  comparison_value: number | null;
  gap_value: number | null;
  unit: string | null;
  base_value_display: string | null;
  comparison_value_display: string | null;
  gap_display: string | null;
  interpretation: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
  /** Reference period of each side ("2026-11", "2026-Q3", "2025"); the two can differ. */
  base_period?: string | null;
  comparison_period?: string | null;
}

/* ── Country Compare V2 (POST /macro/country-compare) ── */

export interface MacroCountryProfile {
  country_id: string;
  label: string;
  group: string;
  currency: string | null;
  central_bank: string | null;
  is_aggregate: boolean;
  imf_code: string | null;
  oecd_code: string | null;
  bis_code: string | null;
  eurostat_code: string | null;
  euro_member: boolean;
}

export type MacroCountryIndicatorBlock = "latest" | "weo";

export interface MacroCountryIndicator {
  indicator_id: string;
  label: string;
  short_label: string;
  block: MacroCountryIndicatorBlock;
  category: string;
  unit: "pct" | "pct_gdp" | string;
  decimals: number;
  frequency_label: string;
  source_provider: string;
  dataset: string;
  description: string;
  methodology: string;
  vintage: string | null;
  reference_period: string | null;
  is_projection: boolean;
  derived: boolean;
}

export type MacroCountryCellStatus =
  | "ok"
  | "estimate"
  | "provisional"
  | "projection"
  | "lagging"
  | "not_covered"
  | "unavailable";

export interface MacroCountryCompareCell {
  country_id: string;
  indicator_id: string;
  value: number | null;
  display: string;
  period: string | null;
  period_end: string | null;
  frequency: string | null;
  status: MacroCountryCellStatus | string;
  status_note: string | null;
  flags: string[];
  in_stats: boolean;
  percentile: number | null;
  rank: number | null;
  gap_to_base: number | null;
  gap_display: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroCountryIndicatorStats {
  indicator_id: string;
  count: number;
  median: number | null;
  minimum: number | null;
  maximum: number | null;
  highest_country_id: string | null;
  lowest_country_id: string | null;
  base_value: number | null;
  base_rank: number | null;
  base_gap_to_median: number | null;
  base_zscore: number | null;
  latest_period: string | null;
  excluded_country_ids: string[];
  summary: string;
}

export interface MacroCountryProviderStatus {
  provider: string;
  label: string;
  dataset: string;
  freshness: "live" | "cached" | "stale" | "unavailable" | string;
  retrieved_at: string | null;
  vintage: string | null;
  url: string | null;
  warnings: string[];
}

/* ── Trade Partners V2 (GET /macro/trade-partners) ── */

export interface MacroTradeReporter {
  reporter_id: string;
  label: string;
  imts_code: string;
  /** ISO 3166 alfa-2, "EU" o "WORLD". */
  flag_code: string;
  is_aggregate: boolean;
  country_compare_id: string | null;
}

/** Un mes de comercio de bienes, en miles de millones de USD. */
export interface MacroTradeMonth {
  period: string;
  exports: number | null;
  imports: number | null;
}

export interface MacroTradeContextItem {
  indicator_id: string;
  label: string;
  value: number | null;
  display: string;
  period: string | null;
  status: string;
  note: string | null;
  source_provider: string;
}

export interface MacroTradeMirror {
  partner_reported_exports: number | null;
  partner_reported_imports: number | null;
  imports_gap: number | null;
  exports_gap: number | null;
  note: string | null;
}

export interface MacroTradePartnerLink {
  partner_code: string;
  flag_code: string | null;
  partner_name: string;
  rank: number;
  exports: number | null;
  imports: number | null;
  total: number | null;
  balance: number | null;
  share_of_total: number | null;
  exports_yoy: number | null;
  imports_yoy: number | null;
  total_yoy: number | null;
  share_of_gdp: number | null;
  months_covered: number;
  history: MacroTradeMonth[];
  mirror: MacroTradeMirror | null;
  context: MacroTradeContextItem[];
  country_compare_id: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroTradeTotals {
  exports: number | null;
  imports: number | null;
  total: number | null;
  balance: number | null;
  exports_yoy: number | null;
  imports_yoy: number | null;
  total_yoy: number | null;
  gdp_usd_bn: number | null;
  gdp_year: number | null;
  gdp_status: string | null;
  trade_to_gdp: number | null;
  partner_count: number;
  top5_share: number | null;
  hhi: number | null;
  rest_exports: number | null;
  rest_imports: number | null;
  history: MacroTradeMonth[];
}

export interface MacroTradeNetwork {
  reporter: MacroTradeReporter;
  reporters: MacroTradeReporter[];
  window_start: string | null;
  window_end: string | null;
  window_label: string;
  totals: MacroTradeTotals;
  partners: MacroTradePartnerLink[];
  providers: MacroCountryProviderStatus[];
  warnings: string[];
  caveats: string[];
  methodology: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroCountryCompareMatrix {
  base_country_id: string;
  country_ids: string[];
  countries: MacroCountryProfile[];
  available_countries: MacroCountryProfile[];
  presets: Record<string, string[]>;
  indicators: MacroCountryIndicator[];
  cells: MacroCountryCompareCell[];
  stats: MacroCountryIndicatorStats[];
  providers: MacroCountryProviderStatus[];
  weo_year: number | null;
  weo_year_options: number[];
  weo_vintage: string | null;
  warnings: string[];
  caveats: string[];
  methodology: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroCountryCompareRequest {
  countries: string[];
  base_country: string;
  weo_year?: number | null;
  force_refresh?: boolean;
}

export interface MacroCountryHistoryPoint {
  period: string;
  timestamp: string;
  value: number;
  is_projection: boolean;
  status: string | null;
}

export interface MacroCountryHistorySeries {
  country_id: string;
  label: string;
  frequency: string | null;
  points: MacroCountryHistoryPoint[];
  source_provider: string;
  origin: string;
  note: string | null;
}

export interface MacroCountryHistory {
  indicator_id: string;
  label: string;
  unit: string;
  series: MacroCountryHistorySeries[];
  vintage: string | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroCountryCompareSummary {
  base_region: string;
  comparison_region: string;
  headline: string;
  summary: string;
  rows: MacroCountryCompareRow[];
  caveats: string[];
  research_focus: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroEventStudy {
  study_id: string;
  theme: string;
  timing: string;
  headline: string;
  summary: string;
  window_label: string;
  window_start?: string | null;
  window_end?: string | null;
  window_start_label?: string | null;
  window_end_label?: string | null;
  event: MacroEvent;
  reactions: MacroEventReactionSignal[];
  primary_reaction: MacroEventReactionSignal | null;
  counter_reaction: MacroEventReactionSignal | null;
  coherence?: MacroCoherenceProfile | null;
  linked_markets: MacroLinkedPredictionMarket[];
  research_focus: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroSnapshotFocusItem {
  focus_id: string;
  title: string;
  summary: string;
  why_now: string;
  mode_target: string;
  target_theme?: string | null;
  signal_label?: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroSnapshot {
  region: string;
  timeframe: string;
  theme: string;
  comparison_region: string | null;
  available_regions: string[];
  available_timeframes: string[];
  available_themes: string[];
  focus_items?: MacroSnapshotFocusItem[];
  snapshot_cards: MacroSnapshotCard[];
  rates_policy: MacroRatesPolicySummary | null;
  cross_asset: MacroThemeComparison[];
  trade_partners?: MacroTradePartnerSummary | null;
  country_compare?: MacroCountryCompareSummary | null;
  top_divergences: MacroDivergence[];
  event_studies: MacroEventStudy[];
  upcoming_events: MacroEvent[];
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MacroDivergenceListResponse {
  region: string;
  timeframe: string;
  theme: string;
  comparison_region: string | null;
  divergences: MacroDivergence[];
}

export interface MacroEventsResponse {
  region: string;
  events: MacroEvent[];
  warnings?: string[];
}

export interface CommodityCoverageMetadata {
  coverage_status: "sample" | "mock" | "official_partial" | "partial" | "live" | "unavailable" | string;
  provider_id: string;
  provider_label: string;
  freshness_label: string;
  instruments: string[];
  regions: string[];
  as_of: string | null;
  source_timestamp: string | null;
  caveats: string[];
  credential_env_vars: string[];
  supports_prices: boolean;
  supports_curves: boolean;
  supports_inventories: boolean;
  supports_events: boolean;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityInstrument {
  instrument_id: string;
  symbol: string;
  name: string;
  family: string;
  subgroup: string;
  quote_unit: string;
  currency: string;
  exchange: string | null;
  front_symbol: string | null;
  provider_symbols: Record<string, string>;
  aliases: string[];
  description: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityPricePoint {
  instrument_id: string;
  timestamp: string;
  value: number;
  unit: string;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityPriceHistory {
  instrument_id: string;
  label: string;
  unit: string;
  points: CommodityPricePoint[];
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityFuturesContract {
  contract_id: string;
  instrument_id: string;
  symbol: string;
  contract_month: string;
  expiry_date: string | null;
  is_front_month: boolean;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityCurveNode {
  quote_field?: string | null;
  delayed?: boolean | null;
  freshness_label?: string;
  contract: CommodityFuturesContract;
  price: number | null;
  previous_price: number | null;
  change: number | null;
  days_to_expiry: number | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityCurveSnapshot {
  instrument_id: string;
  as_of: string;
  nodes: CommodityCurveNode[];
  previous_as_of: string | null;
  shape_label: string;
  front_spread: number | null;
  front_spread_pct: number | null;
  m1_m6_spread: number | null;
  curve_slope: number | null;
  roll_yield_proxy_pct: number | null;
  summary: string | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityPriceBasis {
  basis_id: string;
  instrument_id: string;
  role: string;
  basis_type: string;
  display_label: string;
  provider: string;
  value: number | null;
  previous_value: number | null;
  change: number | null;
  change_pct: number | null;
  unit: string | null;
  timestamp: string | null;
  source_timestamp: string | null;
  previous_source_timestamp: string | null;
  contract_month: string | null;
  contract_symbol: string | null;
  provider_symbol: string | null;
  freshness_label: string | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

/** GUA-20261021-4: comparación fechada y con unidades de una referencia frente al titular. */
export interface CommodityBasisComparison {
  basis_id: string;
  display_label: string;
  kind: "same_series" | "aligned" | "basis" | "conflict" | "stale_reference" | "units_differ" | string;
  provider: string;
  value: number | null;
  unit: string | null;
  observed_at: string | null;
  headline_value: number | null;
  headline_unit: string | null;
  headline_observed_at: string | null;
  converted_value: number | null;
  age_days: number | null;
  difference: number | null;
  difference_pct: number | null;
  note: string;
}

export interface CommodityPriceReconciliation {
  instrument_id: string;
  status: string;
  headline: CommodityPriceBasis | null;
  observations: CommodityPriceBasis[];
  summary: string | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
  comparisons?: CommodityBasisComparison[];
  stale_after_days?: number | null;
}

export interface CommoditySpreadDefinition {
  spread_id: string;
  label: string;
  spread_type: string;
  left_leg_id: string;
  right_leg_id: string;
  unit: string;
  formula: string;
  rationale: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommoditySpreadPoint {
  spread_id: string;
  timestamp: string;
  value: number;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommoditySpreadSnapshot {
  definition: CommoditySpreadDefinition;
  value: number | null;
  previous_value: number | null;
  change: number | null;
  z_score: number | null;
  percentile: number | null;
  interpretation: string | null;
  history: CommoditySpreadPoint[];
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
  /** GUA-20261021-2: fecha de la última observación alineada; retrieved_at no lo es. */
  observed_at?: string | null;
  leg_observed_at?: Record<string, string | null>;
  observation_lag_days?: number | null;
  freshness?: "current" | "stale" | "unknown" | string;
  stale_after_days?: number | null;
  current_value?: number | null;
  current_value_as_of?: string | null;
  current_value_source?: string | null;
}

export interface CommodityInventorySeriesMetadata {
  series_id: string;
  instrument_id: string | null;
  label: string;
  category: string;
  unit: string;
  frequency: string;
  provider_series_id: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityInventoryPoint {
  series_id: string;
  timestamp: string;
  value: number;
  change: number | null;
  seasonal_percentile: number | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityInventorySeries {
  metadata: CommodityInventorySeriesMetadata;
  points: CommodityInventoryPoint[];
  latest_value: number | null;
  latest_change: number | null;
  seasonal_percentile: number | null;
  interpretation: string | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityMarketSummary {
  instrument: CommodityInstrument;
  latest_price: number | null;
  latest_change: number | null;
  latest_change_pct: number | null;
  quote_basis: CommodityPriceBasis | null;
  curve_state: string;
  front_spread: number | null;
  inventory_signal: string | null;
  summary: string | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityOverviewMarketBreadth {
  total_markets: number;
  counts_by_family: Record<string, number>;
  backwardation_count: number;
  contango_count: number;
  flat_count: number;
  unavailable_curve_count: number;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityOverviewMatrixRow {
  instrument_id: string;
  family: string;
  symbol: string;
  name: string;
  quote_unit: string;
  latest_price: number | null;
  latest_change: number | null;
  latest_change_pct: number | null;
  quote_basis: CommodityPriceBasis | null;
  curve_state: string;
  front_spread: number | null;
  front_basis: number | null;
  roll_yield_proxy_pct: number | null;
  inventory_signal: string | null;
  inventory_seasonal_percentile: number | null;
  price_source_provider: string | null;
  curve_source_provider: string | null;
  inventory_source_provider: string | null;
  provenance_summary: string[];
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityOverviewScatterPoint {
  instrument_id: string;
  symbol: string;
  name: string;
  family: string;
  x_value: number;
  y_value: number;
  display_label: string;
  x_source_provider: string | null;
  y_source_provider: string | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityOverviewScatter {
  points: CommodityOverviewScatterPoint[];
  x_methodology_label: string;
  y_methodology_label: string;
  caveats: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityOverviewRankingItem {
  item_id: string;
  label: string;
  value: number | null;
  instrument_id: string | null;
  family: string | null;
  display_value: string | null;
  unit: string | null;
  direction: string | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityOverviewRankings {
  strongest_backwardation: CommodityOverviewRankingItem[];
  deepest_contango: CommodityOverviewRankingItem[];
  inventory_outliers: CommodityOverviewRankingItem[];
  spread_z_score_outliers: CommodityOverviewRankingItem[];
  largest_movers: CommodityOverviewRankingItem[];
  caveats: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityOverviewTermStructure {
  selected_instrument_id: string;
  current_curve: CommodityCurveSnapshot | null;
  previous_curve_snapshots: CommodityCurveSnapshot[];
  current_curve_methodology: string | null;
  previous_curve_methodology: string | null;
  caveats: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityOverviewAnalytics {
  market_breadth: CommodityOverviewMarketBreadth;
  matrix_rows: CommodityOverviewMatrixRow[];
  scatter: CommodityOverviewScatter | null;
  rankings: CommodityOverviewRankings | null;
  term_structure: CommodityOverviewTermStructure | null;
  caveats: string[];
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityEventRecord {
  event_id: string;
  title: string;
  category: string;
  scheduled_at: string | null;
  relative_label: string | null;
  importance: string;
  linked_instrument_ids: string[];
  summary: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface CommodityCrossDomainLink {
  link_id: string;
  target_domain: string;
  target_label: string;
  relationship: string;
  linked_instrument_ids: string[];
  summary: string | null;
  confidence: number | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
  /** GUA-20261021-7: destino navegable del enlace. */
  target_tab?: string | null;
  target_mode?: string | null;
  target_ids?: Record<string, string>;
}

export interface CommodityWorkspaceResponse {
  mode: CommodityMode | string;
  selected_instrument_id: string;
  available_modes: string[];
  coverage: CommodityCoverageMetadata;
  instruments: CommodityInstrument[];
  market_summaries: CommodityMarketSummary[];
  price_reconciliations: CommodityPriceReconciliation[];
  price_histories: CommodityPriceHistory[];
  curves: CommodityCurveSnapshot[];
  spreads: CommoditySpreadSnapshot[];
  inventories: CommodityInventorySeries[];
  events: CommodityEventRecord[];
  cross_domain_links: CommodityCrossDomainLink[];
  overview?: CommodityOverviewAnalytics | null;
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export type MaritimeMode = "live_map" | "chokepoints" | "trade_flows" | "fleet_monitoring" | "event_replay";

export interface MaritimeCoverageMetadata {
  coverage_status: "sample" | "mock" | "historical" | "partial" | "live" | "unavailable" | string;
  provider_id: string;
  provider_label: string;
  freshness_label: string;
  regions: string[];
  as_of: string | null;
  source_timestamp: string | null;
  caveats: string[];
  credential_env_vars: string[];
  supports_live: boolean;
  supports_historical: boolean;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
  /** Ventana del muestreo AIS en segundos; null si no se tomó muestra (GUA-20261021-7). */
  sample_window_seconds?: number | null;
}

export interface MaritimeVesselIdentity {
  vessel_id: string;
  mmsi: string;
  imo: string | null;
  callsign: string | null;
  normalized_id: string | null;
}

export interface MaritimeVesselStatic {
  vessel_id: string;
  name: string;
  identity: MaritimeVesselIdentity;
  vessel_type: string;
  vessel_class: string;
  flag: string | null;
  owner_operator: string | null;
  length_m: number | null;
  beam_m: number | null;
  deadweight_tons: number | null;
  cargo_inference: string | null;
  cargo_inference_confidence: number | null;
  cargo_inference_caveat: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MaritimeAisPosition {
  position_id: string;
  vessel_id: string;
  mmsi: string;
  timestamp: string;
  latitude: number;
  longitude: number;
  speed_knots: number | null;
  course_degrees: number | null;
  heading_degrees: number | null;
  navigation_status: string | null;
  destination: string | null;
  draught_m: number | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MaritimeTrackSnippet {
  track_id: string;
  vessel_id: string;
  label: string;
  start_port_id: string | null;
  end_port_id: string | null;
  chokepoint_ids: string[];
  points: MaritimeAisPosition[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MaritimePort {
  port_id: string;
  name: string;
  country: string;
  region: string;
  latitude: number;
  longitude: number;
  unlocode: string | null;
  terminal_type: string | null;
  commodity_links: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MaritimeBoundingBox {
  min_latitude: number;
  max_latitude: number;
  min_longitude: number;
  max_longitude: number;
}

export interface MaritimeChokepointDefinition {
  chokepoint_id: string;
  name: string;
  region: string;
  latitude: number;
  longitude: number;
  bounding_box: MaritimeBoundingBox;
  strategic_commodities: string[];
  description: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MaritimeChokepointSummary {
  chokepoint_id: string;
  name: string;
  region: string;
  coverage_status: string;
  total_vessel_count: number;
  vessel_count_by_type: Record<string, number>;
  baseline_vessel_count: number | null;
  congestion_score: number | null;
  congestion_label: string;
  commodity_links: string[];
  methodology: string | null;
  caveats: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
  /** Estado de la muestra AIS en la caja, p. ej. "No live AIS positions in last 6 s sample" (GUA-20261021-7). */
  position_sample_note?: string | null;
}

export interface MaritimeFlowSummary {
  flow_id: string;
  label: string;
  vessel_type: string;
  route_label: string;
  coverage_status: string;
  vessel_count: number;
  affected_chokepoint_ids: string[];
  inferred_commodity: string | null;
  inference_confidence: number | null;
  inference_caveat: string | null;
  summary: string | null;
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MaritimeEventWindow {
  event_id: string;
  title: string;
  event_type: string;
  region: string;
  start_at: string;
  end_at: string;
  summary: string;
  linked_chokepoint_ids: string[];
  linked_commodity_flows: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MaritimeFleetWatchlist {
  watchlist_id: string;
  label: string;
  description: string;
  vessel_ids: string[];
  vessel_type_filters: string[];
  caveats: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MaritimeWorkspaceResponse {
  mode: MaritimeMode | string;
  available_modes: string[];
  coverage: MaritimeCoverageMetadata;
  vessels: MaritimeVesselStatic[];
  positions: MaritimeAisPosition[];
  tracks: MaritimeTrackSnippet[];
  ports: MaritimePort[];
  chokepoints: MaritimeChokepointDefinition[];
  chokepoint_summaries: MaritimeChokepointSummary[];
  flow_summaries: MaritimeFlowSummary[];
  event_windows: MaritimeEventWindow[];
  watchlists: MaritimeFleetWatchlist[];
  warnings: string[];
  source_provider: string;
  retrieved_at: string | null;
  origin: string;
  transformation_note: string | null;
}

export interface MaritimeTrackResponse {
  vessel_id: string;
  track: MaritimeTrackSnippet | null;
}

export type CopilotBaseDomain =
  | "portfolio"
  | "sitrep"
  | "research"
  | "equity_research"
  | "strategy_lab"
  | "macro"
  | "commodities"
  | "maritime"
  | "prediction_markets"
  | "crypto"
  | "fundamentals"
  | "risk"
  | "iv"
  | "ideas";
export type CopilotDomain = CopilotBaseDomain | "synthesis";
export type CopilotReasoningEffort = "minimal" | "low" | "medium" | "high" | "xhigh";
export type CopilotProfile = "auto" | "quick" | "standard" | "deep";

export interface CopilotModelCapabilities {
  structured_output: boolean;
  tool_use: boolean;
  streaming: boolean;
  reasoning: boolean;
  cancellation: boolean;
  provider_storage: boolean;
}

export interface CopilotProviderStoragePolicy {
  policy_version: string;
  requested: "enabled" | "disabled" | string;
  effective: "enabled" | "disabled" | "not_applicable" | "unavailable" | string;
  status: "supported" | "degraded" | string;
  reason: string;
}

export interface CopilotModelPolicyResolution {
  policy_version: string;
  selected_profile: CopilotProfile | string;
  resolved_profile: CopilotProfile | string;
  selection_source: string;
  status: string;
  provider: string;
  model: string | null;
  reasoning_mode: string;
  reasoning_effort: CopilotReasoningEffort | null;
  orchestration_path: string;
  capabilities: CopilotModelCapabilities;
  routing_reason: string;
  provider_storage: CopilotProviderStoragePolicy;
  degradation_reason: string | null;
}

export interface CopilotSafeProviderError {
  category: string;
  diagnostic_id: string;
  message: string;
  guidance: string;
  retryable: boolean;
  created_at: string;
}

export interface CopilotRunObservability {
  selected_profile?: CopilotProfile | string | null;
  resolved_provider: string | null;
  resolved_model: string | null;
  model_policy_version: string | null;
  routing_reason: string | null;
  reasoning_mode: string | null;
  reasoning_effort: CopilotReasoningEffort | null;
  orchestration_path: string | null;
  total_latency_ms: number | null;
  provider_latency_ms: number | null;
  cancellation_outcome: string | null;
  cancellation_boundary: string | null;
  provider_error_category: string | null;
  diagnostic_id: string | null;
}

export interface CopilotSourceRef {
  source_id: string;
  label: string;
  kind: string;
  provider: string;
  origin: string;
  description: string | null;
  retrieved_at: string | null;
  provider_native_id?: string | null;
  url?: string | null;
  navigation_supported?: boolean | null;
  navigation_reason?: string | null;
  navigation_tab?: TabId | null;
  navigation_mode?: string | null;
  navigation_context?: Record<string, string>;
}

export interface CopilotToolTrace {
  tool_name: string;
  summary: string;
  arguments: Record<string, unknown>;
  source_ids: string[];
}

export interface CopilotOperatorProgressEvent {
  run_id: string;
  event_id: string;
  sequence: number;
  event_type:
    | "plan"
    | "step-start"
    | "tool-result"
    | "warning"
    | "confirmation-needed"
    | "artifact-created"
    | "final-report"
    | string;
  timestamp: string;
  step_id: string | null;
  tool_id: string | null;
  title: string | null;
  message: string | null;
  payload: Record<string, unknown>;
  source_ids: string[];
  warnings: string[];
}

export interface ResearchClaim {
  claim: string;
  evidence_refs: string[];
}

export interface ResearchCard {
  title: string;
  hypothesis: string;
  rationale: string;
  required_data: string[];
  proposed_test: string;
  confounders: string[];
  next_steps: string[];
  caveats: string[];
  source_backed_claims: ResearchClaim[];
  inferred_claims: string[];
}

export interface CopilotResearchCardResult {
  domain: CopilotDomain;
  current_tab: string;
  status: string;
  provider: string;
  model: string | null;
  response_id: string | null;
  message: string | null;
  card: ResearchCard | null;
  sources: CopilotSourceRef[];
  tool_traces: CopilotToolTrace[];
  operator_events: CopilotOperatorProgressEvent[];
  warnings: string[];
  research_plan?: CopilotResearchPlan | null;
  context_contracts?: Array<Record<string, unknown>>;
  context_budget?: Record<string, unknown>;
  model_resolution?: CopilotModelPolicyResolution | null;
  usage?: CopilotUsageRecord;
  observability?: CopilotRunObservability;
  safe_provider_error?: CopilotSafeProviderError | null;
  /** I5: pending idea drafts the user accepts or rejects; ids survive a session reload. */
  proposal_ids?: string[];
  proposals?: CopilotDraftMutation[];
}

export interface CopilotResearchPlanEntity {
  kind: string;
  id: string;
  label: string | null;
  confidence: number | null;
}

export interface CopilotEntityResolutionCandidate {
  kind: string;
  id: string;
  label: string;
  provider_id: string | null;
  exchange: string | null;
  source_provider: string;
  origin: string;
  confidence: number | null;
  match_reason: string | null;
}

export interface CopilotEntityResolution {
  status: "resolved" | "ambiguous" | "not_found" | string;
  query: string | null;
  kind: string;
  resolved: CopilotEntityResolutionCandidate | null;
  candidates: CopilotEntityResolutionCandidate[];
  method: string;
  source_provider: string;
  origin: string;
  model_proposal: string | null;
  proposal_provider: string | null;
  proposal_model: string | null;
  proposal_confidence: number | null;
  warnings: string[];
}

export interface CopilotResearchPlanDomain {
  domain: string;
  depth: string;
  reason: string;
  action_type: string;
  planned_tools: string[];
  required_context: string[];
  estimated_tool_calls: number;
  estimated_provider_calls: number;
  estimated_latency_ms: number;
}

export interface CopilotResearchPlanDomainDecision {
  domain: string;
  used: boolean;
  reason: string;
  classification?:
    | "selected"
    | "irrelevant"
    | "unavailable_data"
    | "missing_provider_access"
    | "stale_context"
    | "unsupported_scope"
    | "budget_omission"
    | string;
  selected_depth?: string | null;
  planned_tools?: string[];
}

export interface CopilotResearchPlan {
  intent: string;
  target_entities: CopilotResearchPlanEntity[];
  entity_resolution?: CopilotEntityResolution | null;
  depth_profile: string;
  domain_plan: CopilotResearchPlanDomain[];
  domain_decisions: CopilotResearchPlanDomainDecision[];
  max_tool_calls: number;
  max_provider_calls: number;
  max_elapsed_ms: number;
  requires_confirmation: boolean;
  expected_artifacts: string[];
  warnings: string[];
  generated_at: string;
  source_provider: string;
  origin: string;
  transformation_note: string | null;
}

export interface CopilotResearchActionDefinition {
  tool_id: string;
  domains: string[];
  action_type: string;
  description: string;
  input_schema: Record<string, unknown>;
  output_schema: Record<string, unknown>;
  read_only: boolean;
  mutates_local_state: boolean;
  requires_confirmation: boolean;
  external_provider: string | null;
  timeout_seconds: number;
  request_limit: number;
  failure_modes: string[];
  permission_policy: string;
  provenance_behavior: string;
  retry_policy: string;
  can_call_external_providers: boolean;
  test_coverage_owner: string | null;
}

export interface CopilotOperatorPlanStep {
  step_id: string;
  order: number;
  title: string;
  domain: string;
  action_type: string;
  tool_id: string | null;
  status: string;
  permission_policy: string;
  requires_confirmation: boolean;
  expected_artifacts: string[];
  rationale: string | null;
  stop_conditions: string[];
  estimated_latency_ms: number;
  warnings: string[];
}

export interface CopilotOperatorConfirmationCheckpoint {
  checkpoint_id: string;
  after_step_id: string;
  reason: string;
  required_for_tool_ids: string[];
  default_policy: string;
}

export interface CopilotOperatorPlan {
  intent: string;
  target_entities: CopilotResearchPlanEntity[];
  depth_profile: string;
  role: "research_operator" | string;
  research_plan: CopilotResearchPlan | null;
  steps: CopilotOperatorPlanStep[];
  confirmation_checkpoints: CopilotOperatorConfirmationCheckpoint[];
  max_tool_calls: number;
  max_provider_calls: number;
  max_elapsed_ms: number;
  requires_confirmation: boolean;
  expected_artifacts: string[];
  warnings: string[];
  generated_at: string;
  source_provider: string;
  origin: string;
  transformation_note: string | null;
}

export interface CopilotReportToolTraceSummary {
  tool_name: string;
  summary: string;
  source_ids: string[];
  status: string;
  step_id: string | null;
  event_type: string | null;
  output_summary: Record<string, unknown>;
  warnings: string[];
}

export interface CopilotReportWarningProvenance {
  warning: string;
  source_ids: string[];
  tool_name: string | null;
  step_id: string | null;
  event_type: string | null;
  event_id: string | null;
  sequence: number | null;
}

export interface CopilotResearchReport {
  report_id: string;
  session_id: string;
  title: string;
  source_turn_ids: string[];
  source_memo_ids: string[];
  source_backed_claims: ResearchClaim[];
  inferred_claims: string[];
  assumptions: string[];
  missing_data: string[];
  warnings: string[];
  warning_provenance: CopilotReportWarningProvenance[];
  tool_trace_summary: CopilotReportToolTraceSummary[];
  sources: CopilotSourceRef[];
  generated_at: string;
  source_provider: string;
  origin: string;
  transformation_note: string | null;
}

export interface CopilotMutationDiffEntry {
  path: string;
  label: string;
  before: unknown;
  after: unknown;
  unit: string | null;
  change_type: string;
}

export interface CopilotDraftMutation {
  mutation_id: string;
  domain: string;
  tool_id: string;
  action_type: string;
  target_id: string;
  target_label: string;
  status: string;
  requires_confirmation: boolean;
  confirmation_token: string;
  apply_tool_id?: string | null;
  session_id?: string | null;
  workflow_id?: string | null;
  run_id?: string | null;
  checkpoint_id?: string | null;
  context_fingerprint?: string | null;
  proposal_hash?: string | null;
  diff: CopilotMutationDiffEntry[];
  rendered_diff: string[];
  proposed_payload: Record<string, unknown>;
  rationale: string | null;
  warnings: string[];
  source_ids: string[];
  rollback_snapshot_id: string | null;
  created_at: string;
  expires_at: string | null;
  confirmed_at?: string | null;
  rejected_at?: string | null;
  applied_at: string | null;
  source_provider: string;
  origin: string;
  transformation_note: string | null;
}

export type CopilotRunEventType =
  | "run.paused"
  | "run.resumed"
  | "run.created"
  | "text.delta"
  | "function.arguments"
  | "tool.call"
  | "tool.result"
  | "plan"
  | "artifact.created"
  | "report"
  | "warning"
  | "confirmation.needed"
  | "refusal"
  | "incomplete"
  | "provider.error"
  | "provider.progress"
  | "usage"
  | "cancelled"
  | "failed"
  | "completed"
  | string;

/** One NDJSON line from POST /copilot/research-card/stream. */
export interface CopilotRunEvent {
  run_id: string;
  sequence: number;
  event: CopilotRunEventType;
  timestamp: string;
  data: Record<string, unknown>;
  /** Present on terminal events; wire shape — normalize before use. */
  result: unknown | null;
}

export interface CopilotThreadEntry {
  entryId: string;
  turnIndex: number;
  prompt: string;
  continuedFromResponseId: string | null;
  result: CopilotResearchCardResult;
}

export interface CopilotThreadState {
  domain: CopilotDomain;
  sourceSessionId?: string | null;
  contextFingerprint: string | null;
  latestResponseId: string | null;
  entries: CopilotThreadEntry[];
}

export interface CopilotSessionSummary {
  session_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  active_domain: string | null;
  active_context_fingerprint: string | null;
  turn_count: number;
  memo_count: number;
  report_count: number;
  artifact_count: number;
  warnings: string[];
  archived_at: string | null;
  // "demo" o "live" según el modo en que se creó; null en hilos anteriores a 2026-12-02.
  data_mode?: "demo" | "live" | null;
}

export interface CopilotMutationApplyResult {
  mutation: CopilotDraftMutation;
  artifact: Record<string, unknown>;
  warnings: string[];
}

export interface CopilotUsageRecord {
  input_tokens: number | null;
  output_tokens: number | null;
  reasoning_tokens: number | null;
  total_tokens: number | null;
  cache_read_tokens: number | null;
  cache_write_tokens: number | null;
  provider_calls: number | null;
  tool_calls: number | null;
  raw: Record<string, unknown>;
}

export interface CopilotConfirmationState {
  checkpoint_id: string;
  status: string;
  required_for_tool_ids: string[];
  mutation_id: string | null;
  confirmation_token: string | null;
  rollback_snapshot_id: string | null;
  context_fingerprint?: string | null;
  proposal_hash?: string | null;
  created_at: string | null;
  expires_at?: string | null;
  resolved_at: string | null;
  warnings: string[];
}

export interface CopilotArtifactReference {
  artifact_id: string;
  artifact_type: string;
  status: string;
  mutation_id: string | null;
  rollback_snapshot_id: string | null;
}

export interface CopilotTraceState {
  event_count: number;
  tool_trace_count: number;
  operator_event_count: number;
  source_count: number;
  warning_count: number;
  bounded: boolean;
  replay_complete: boolean;
}

export interface CopilotTurnRecord {
  turn_id: string;
  session_id: string;
  turn_index: number;
  domain: string;
  prompt: string;
  context_snapshot_id: string;
  result: CopilotResearchCardResult;
  created_at: string;
  role: string;
  reasoning_effort: string | null;
  selected_profile?: CopilotProfile | string | null;
  selected_scope_domains: string[];
  context_fingerprint: string | null;
  requested_provider: string | null;
  requested_model: string | null;
  resolved_provider: string | null;
  resolved_model: string | null;
  run_id: string | null;
  terminal_status: string | null;
  cancellation_outcome: string | null;
  cancellation_boundary?: string | null;
  model_resolution?: CopilotModelPolicyResolution | null;
  observability?: CopilotRunObservability;
  safe_provider_error?: CopilotSafeProviderError | null;
  usage: CopilotUsageRecord;
  research_plan: CopilotResearchPlan | null;
  operator_plan: CopilotOperatorPlan | null;
  run_events: CopilotRunEvent[];
  confirmations: CopilotConfirmationState[];
  artifact_refs: CopilotArtifactReference[];
  mutation_refs: CopilotArtifactReference[];
  trace_state: CopilotTraceState;
}

export interface CopilotMemo {
  memo_id: string;
  session_id: string;
  title: string;
  body: string;
  source_turn_ids: string[];
  source_snapshot_ids: string[];
  created_at: string;
  updated_at: string;
  warnings: string[];
  source_provider: string;
  origin: string;
  transformation_note: string | null;
}

export interface CopilotSessionDetail {
  session: CopilotSessionSummary;
  turns: CopilotTurnRecord[];
  memos: CopilotMemo[];
  context_snapshots: CopilotContextSnapshot[];
  artifacts: CopilotArtifact[];
  mutations?: CopilotDraftMutation[];
  working_analyses?: CopilotWorkingAnalysis[];
  storage_warnings: CopilotStorageWarning[];
}

export interface CopilotWorkingAnalysis {
  analysis_id: string;
  session_id: string;
  run_id: string | null;
  tool_id: string;
  domain: string;
  analysis_type: string;
  title: string;
  status: "active" | "expired" | "discarded" | string;
  state_scope: "session_ephemeral" | string;
  entity: Record<string, unknown>;
  inputs: Record<string, unknown>;
  outputs: Record<string, unknown>;
  source_ids: string[];
  warnings: string[];
  context_fingerprint: string | null;
  owning_tab: string;
  owning_mode: string;
  materialization: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  expires_at: string | null;
  materialized_at: string | null;
  discarded_at: string | null;
  read_only_safety: Record<string, unknown>;
  source_provider: string;
  origin: string;
  transformation_note: string | null;
  contract_version: string;
}

export interface CopilotShelfPromotion {
  promotion_id: string;
  contract_version: string;
  status: "promoted" | "already_promoted" | "incomplete" | "stale" | "unavailable" | string;
  source_session_id: string;
  source_domain: string;
  source_turn_ids: string[];
  source_snapshot_ids: string[];
  context_fingerprint: string | null;
  context_contract_versions: string[];
  selected_scope_domains: string[];
  role: string;
  selected_profile: CopilotProfile | string | null;
  message: string;
  already_promoted: boolean;
  created_at: string;
}

export interface CopilotProfileCapabilityState {
  profile: CopilotProfile | string;
  status: string;
  provider: string;
  model: string | null;
  capabilities: CopilotModelCapabilities;
  guidance: string | null;
}

export interface CopilotDiagnostics {
  provider_state: "configured" | "unconfigured" | "disabled" | "unavailable" | string;
  provider: string;
  provider_label: string;
  model_policy_version: string;
  profiles: CopilotProfileCapabilityState[];
  default_resolution: CopilotModelPolicyResolution;
  operator_resolution: CopilotModelPolicyResolution;
  local_storage: string;
  provider_storage: CopilotProviderStoragePolicy;
  last_error: CopilotSafeProviderError | null;
}

export interface CopilotContextSnapshot {
  snapshot_id: string;
  domain: string;
  context_fingerprint: string | null;
  current_tab: string;
  workspace_mode: string | null;
  summary: Record<string, unknown>;
  request_context: Record<string, unknown>;
  selected_scope_domains: string[];
  source_ids: string[];
  warnings: string[];
  created_at: string;
  read_only_safety: Record<string, unknown>;
  context_contract: Record<string, unknown>;
}

export interface CopilotArtifactProviderMetadata {
  turn_id: string;
  role: string;
  reasoning_effort: string | null;
  requested_provider: string | null;
  requested_model: string | null;
  resolved_provider: string | null;
  resolved_model: string | null;
  run_id: string | null;
  terminal_status: string | null;
}

export interface CopilotArtifact {
  artifact_id: string;
  session_id: string;
  artifact_type: "memo" | "report" | string;
  template: "concise_memo" | "research_report" | string;
  title: string;
  body: string;
  source_turn_ids: string[];
  source_memo_ids: string[];
  source_snapshot_ids: string[];
  unavailable_source_turn_ids: string[];
  context_fingerprints: string[];
  source_backed_claims: ResearchClaim[];
  inferred_claims: string[];
  assumptions: string[];
  missing_data: string[];
  warnings: string[];
  warning_provenance: CopilotReportWarningProvenance[];
  tool_trace_summary: CopilotReportToolTraceSummary[];
  sources: CopilotSourceRef[];
  provider_metadata: CopilotArtifactProviderMetadata[];
  created_at: string;
  updated_at: string;
  source_provider: string;
  origin: string;
  transformation_note: string | null;
}

export interface CopilotStorageWarning {
  warning_id: string;
  record_type: string;
  action: string;
  message: string;
  path: string;
  created_at: string;
}

export interface CopilotStorageStatus {
  current_schema_version: number;
  supported_legacy_versions: number[];
  warnings: CopilotStorageWarning[];
}

export interface CopilotDeleteResult {
  deleted_id: string;
  deleted_type: string;
  recoverable: boolean;
  archived_path: string | null;
  deleted_counts: Record<string, number>;
}

export interface CrossTabHandoffEntity {
  entity_type: string;
  label: string;
  normalized_id: string;
  provider_id: string | null;
  native_id: string | null;
  metadata: Record<string, unknown>;
}

export interface CrossTabHandoffTimeframe {
  label: string;
  start: string | null;
  end: string | null;
}

export interface CrossTabHandoffSeriesPoint {
  timestamp: string;
  value: number;
}

/** The series the originating tab had on screen, carried so a resolver that
 *  re-reads its provider cannot silently hand over less than was displayed. */
export interface CrossTabHandoffSeries {
  label: string;
  value_kind: StrategyLabHandoffValueKind;
  points: CrossTabHandoffSeriesPoint[];
  source_provider: string | null;
  contract_symbol: string | null;
  unit: string | null;
  retrieved_at: string | null;
  origin: string | null;
  transformation_note: string | null;
}

export interface CrossTabHandoffEnvelope {
  source_tab: TabId | string;
  source_mode: string | null;
  selected_entity: CrossTabHandoffEntity | null;
  selected_timeframe: CrossTabHandoffTimeframe | null;
  loaded_series?: CrossTabHandoffSeries | null;
  provider: string | null;
  source: Record<string, unknown> | null;
  warnings: string[];
  normalized_ids: Record<string, string>;
  timestamp: string;
  intended_target_tab: TabId | string;
  intended_target_mode: string | null;
}

export type StrategyLabResolverCapability = ResearchObjectResolverCapability;
export type StrategyLabHandoffAssetClass =
  | "equity"
  | "etf"
  | "commodity"
  | "crypto"
  | "prediction_market"
  | "macro"
  | "fundamental"
  | "rates"
  | "fx"
  | "other";
export type StrategyLabHandoffValueKind = "return" | "level" | "probability" | "price" | "spread" | "context";
export type StrategyLabHandoffDefaultSide = "long" | "short" | "long_yes" | "long_no" | "none";

export interface StrategyLabHandoffEnvelope extends CrossTabHandoffEnvelope {
  intended_target_tab: "strategy_lab" | string;
  intended_target_mode: "composer" | "benchmark" | "lens" | string | null;
  selected_entity: CrossTabHandoffEntity;
  resolver_capability: StrategyLabResolverCapability;
  asset_class: StrategyLabHandoffAssetClass;
  value_kind: StrategyLabHandoffValueKind;
  default_side: StrategyLabHandoffDefaultSide;
  default_weight: number | null;
}

export interface StrategyLabHandoffResolveRequest {
  handoff: StrategyLabHandoffEnvelope;
}

export interface StrategyLabResolvedHandoff {
  handoff_id: string;
  envelope: StrategyLabHandoffEnvelope;
  status: "resolved" | "unsupported" | string;
  resolved_capability: StrategyLabResolverCapability;
  composer_draft_leg: StrategyLabPortfolioLegInput | null;
  benchmark_draft: GammaResearchObject | null;
  lens: GammaResearchObject | null;
  overlay: GammaResearchObject | null;
  date_coverage: CrossTabHandoffTimeframe | null;
  provider_summary: string | null;
  provenance: Record<string, unknown>;
  warnings: string[];
  unsupported_reason: string | null;
}

export interface StrategyLabHandoffQueueItem {
  id: string;
  handoff: StrategyLabHandoffEnvelope;
  status: "pending" | "resolving" | "resolved" | "unsupported" | "error";
  resolved: StrategyLabResolvedHandoff | null;
  error: string | null;
  enqueued_at: string;
  updated_at: string;
  /** Restored from an earlier session past the expiry window; excluded from auto-resolve. */
  stale?: boolean;
}

export interface IvSurfaceCollection {
  depth_preset: string;
  market_data_mode: string;
  include_calls: boolean;
  include_puts: boolean;
  max_expiries: number;
  strike_band_pct: number;
  configured_max_contracts: number;
  configured_market_data_line_budget: number;
  reserved_market_data_lines: number;
  underlying_market_data_lines: number;
  option_market_data_line_budget: number;
  selected_expiry_count: number;
  selected_strike_count: number;
  requested_contract_count: number;
  subscribed_contract_count: number;
  estimated_total_market_data_lines: number;
  market_data_line_utilization: number | null;
  contract_selection_note: string | null;
}

export interface IvSurfaceQuality {
  expected_surface_cells: number;
  observed_surface_cells: number;
  interpolated_surface_cells: number;
  interpolation_ratio: number | null;
  contracts_with_bid_ask: number;
  contracts_with_volume: number;
  contracts_with_open_interest: number;
  contracts_with_provider_greeks: number;
  contracts_with_derived_greeks: number;
  call_contract_count: number;
  put_contract_count: number;
  pairs_with_both_sides: number;
}

export interface IvOptionPair {
  pair_id: string;
  expiry: string;
  strike: number;
  days_to_expiry: number | null;
  call_contract_id: string | null;
  put_contract_id: string | null;
  call_midpoint: number | null;
  put_midpoint: number | null;
  call_mark_price: number | null;
  put_mark_price: number | null;
  call_price: number | null;
  put_price: number | null;
  call_price_source: string | null;
  put_price_source: string | null;
  call_implied_volatility: number | null;
  put_implied_volatility: number | null;
  blended_implied_volatility: number | null;
  call_delta: number | null;
  put_delta: number | null;
  call_open_interest: number | null;
  put_open_interest: number | null;
  call_volume: number | null;
  put_volume: number | null;
  straddle_midpoint: number | null;
  synthetic_forward_price: number | null;
  implied_move_pct: number | null;
  call_put_parity_gap: number | null;
}

export interface IvSurface {
  pricing_assumptions?: { spot_reference: number | null; risk_free_rate: number | null; dividend_yield: number | null; fallback_greeks_methodology: string | null; notes: string[] } | null;
  symbol: string;
  timestamp: string;
  retrieved_at: string;
  snapshot_available: boolean;
  spot: number | null;
  expiries: string[];
  strikes: number[];
  iv_grid: number[][];
  cell_sources?: string[][];
  delayed: boolean | null;
  points: number;
  warnings: string[];
  messages: string[];
  source_provider: string;
  origin: string;
  transformation_note: string | null;
  freshness_label: string;
  surface_model?: string;
  surface_model_label?: string;
  surface_model_status?: string;
  surface_model_notes?: string[];
  surface_model_discontinuities?: string[];
  collection: IvSurfaceCollection | null;
  quality: IvSurfaceQuality | null;
  pairs: IvOptionPair[];
  /** GUA-20261021-10: sesión USA al tomar la foto ("regular" / "closed"); null si se desconoce. */
  market_session?: string | null;
}

export interface ActionResponse {
  success: boolean;
  lines: string[];
}

export interface IvSessionStatus {
  running: boolean;
  status_text: string;
  active_symbol: string | null;
  market_data_mode: string;
  surface: IvSurface;
  messages: string[];
}

// ── Ideas (Workstream 12, checkpoint I1) ────────────────────────────────────

export type IdeaStance = "long" | "short" | "relative" | "event" | "neutral";
export type IdeaStatus = "draft" | "active" | "closed" | "archived";
export type IdeaEvidenceStance = "supports" | "challenges" | "context";
export type IdeaEvidenceKind =
  | "metric"
  | "series"
  | "table"
  | "filing"
  | "news"
  | "prediction_contract"
  | "research_card"
  | "script_output"
  | "backtest"
  | "risk_result"
  | "note";
export type IdeaOriginKind = "manual" | "sitrep_follow_up" | "copilot" | "handoff" | "import";
export type IdeaJournalKind =
  | "note"
  | "decision"
  | "created"
  | "edited"
  | "status_changed"
  | "evidence_pinned"
  | "evidence_unpinned"
  | "criterion_added"
  | "criterion_edited"
  | "criterion_removed"
  | "criterion_triggered"
  | "criterion_acknowledged"
  | "tracking_segment"
  | "tracking_settings"
  | "test_refreshed"
  | "risk_refreshed";

export type IdeaCriterionKind = "invalidate" | "confirm" | "review";
export type IdeaCriterionCondition =
  | "above"
  | "below"
  | "crosses_above"
  | "crosses_below"
  | "change_over_window"
  | "date_reached"
  | "event_occurs";
export type IdeaCriterionCadence = "on_open" | "daily_close" | "intraday";
export type IdeaCriterionState = "pending" | "holding" | "triggered" | "unavailable" | "stale";
export type IdeaCriterionWindow = "1d" | "5d" | "1m" | "3m" | "6m" | "1y";

export interface IdeaObservableRef {
  observable_id: string;
  params: Record<string, string>;
  label: string;
}

export interface IdeaCriterionEvaluation {
  state: Exclude<IdeaCriterionState, "pending">;
  evaluated_at: string;
  value: number | null;
  value_display: string | null;
  as_of: string | null;
  met_value: number | null;
  met_display: string | null;
  reference_value: number | null;
  change: number | null;
  first_met_at: string | null;
  reason: string | null;
  effective_cadence: IdeaCriterionCadence;
  cadence_note: string | null;
  provenance: IdeaProvenanceRecord | null;
  warnings: string[];
  /** event_occurs: the event had already resolved at the first reading after arming, so the rule cannot trigger. */
  known_at_arming?: boolean;
}

export interface IdeaCriterion {
  schema_version: number;
  criterion_id: string;
  idea_id: string;
  kind: IdeaCriterionKind;
  label: string;
  observable: IdeaObservableRef;
  condition: IdeaCriterionCondition;
  threshold: number | null;
  window: IdeaCriterionWindow | null;
  cadence: IdeaCriterionCadence;
  state: IdeaCriterionState;
  last_evaluation: IdeaCriterionEvaluation | null;
  trigger_evaluation: IdeaCriterionEvaluation | null;
  triggered_at: string | null;
  acknowledged_at: string | null;
  armed_at: string;
  created_at: string;
  /** Newest observation already known when the rule was armed; later ones count even if dated earlier. */
  baseline_as_of?: string | null;
  baseline_for?: string | null;
}

export interface IdeaCriterionPayload {
  kind: IdeaCriterionKind;
  observable: IdeaObservableRef;
  condition: IdeaCriterionCondition;
  threshold: number | null;
  window: IdeaCriterionWindow | null;
  cadence: IdeaCriterionCadence;
  label?: string | null;
}

export interface IdeaCriterionResponse {
  idea: Idea;
  criterion: IdeaCriterion;
}

export interface IdeaObservableParam {
  name: string;
  label: string;
  kind: string;
  required: boolean;
  placeholder: string | null;
  options: Array<{ value: string; label: string; unit?: string | null }>;
}

export interface IdeaObservableDefinition {
  observable_id: string;
  label: string;
  group: string;
  source: string;
  params: IdeaObservableParam[];
  conditions: IdeaCriterionCondition[];
  cadences: IdeaCriterionCadence[];
  change_unit: "percent" | "points";
  value_unit: string;
  needs_tws: boolean;
  needs_keys: string[];
  intraday_capable: boolean;
  available: boolean;
  unavailable_reason: string | null;
  dependency_label: string | null;
  order: number;
}

export interface IdeaObservableRegistryResponse {
  items: IdeaObservableDefinition[];
  tws_connected: boolean;
  source_provider: string;
  retrieved_at: string;
  origin: string;
}

export interface IdeaObservablePreview {
  observable: IdeaObservableRef;
  available: boolean;
  value: number | null;
  value_display: string | null;
  as_of: string | null;
  reason: string | null;
  stale_reason: string | null;
  history_points: number;
  event_time: string | null;
  event_released: boolean | null;
  provenance: IdeaProvenanceRecord | null;
  warnings: string[];
  retrieved_at: string;
}

export interface IdeaNotification {
  notification_id: string;
  kind: "criterion_triggered" | "review_due";
  idea_id: string;
  idea_title: string;
  created_at: string;
  criterion_id: string | null;
  criterion_kind: IdeaCriterionKind | null;
  label: string;
  value_display: string | null;
  first_met_at: string | null;
  review_date: string | null;
  days_overdue: number | null;
  provenance: IdeaProvenanceRecord | null;
}

export interface IdeaNotificationsResponse {
  items: IdeaNotification[];
  triggered: number;
  reviews_due: number;
  evaluation_running: boolean;
  last_pass: Record<string, unknown> | null;
  limitation: string;
  source_provider: string;
  retrieved_at: string;
  origin: string;
}

export interface IdeaExplanation {
  key: string;
  title: string;
  measures: string;
  why: Record<IdeaStance, string>;
  computed: string;
  source: string | null;
}

export interface IdeaExplanationsResponse {
  items: IdeaExplanation[];
  retrieved_at: string;
  source_provider: string;
  origin: string;
}

export interface IdeaLeg {
  entity: CrossTabHandoffEntity;
  weight: number | null;
}

export interface IdeaHorizon {
  review_date: string | null;
  holding_window: string | null;
}

export interface IdeaOrigin {
  kind: IdeaOriginKind;
  source_ref: string | null;
  label: string | null;
  handoff: CrossTabHandoffEnvelope | null;
}

/** One frozen metric row inside a pin's captured values. */
export interface IdeaCapturedMetric {
  label: string;
  value?: number | string | boolean | null;
  display?: string | null;
  unit?: string | null;
}

/** The capture convention the Ideas tab renders; other keys are kept as-is. */
export interface IdeaCapturedValues {
  metrics?: IdeaCapturedMetric[];
  table?: { columns: string[]; rows: Array<Array<string | number | null>> };
  series?: {
    label: string;
    points: Array<{ timestamp: string; value: number | null }>;
    downsampling?: { method: string; original_points: number; kept_points: number };
  };
  text?: string;
  [key: string]: unknown;
}

export interface IdeaProvenanceRecord {
  source_provider: string;
  retrieved_at: string;
  origin: string;
  transformation_note: string | null;
}

export interface IdeaFreshnessRecord {
  label: string;
  retrieved_at: string | null;
  source_timestamp: string | null;
  evaluated_at: string | null;
  age_seconds: number | null;
  ttl_seconds: number | null;
  is_stale: boolean;
  warnings: string[];
}

export interface IdeaEvidence {
  schema_version: number;
  evidence_id: string;
  idea_id: string;
  kind: IdeaEvidenceKind;
  stance: IdeaEvidenceStance;
  title: string;
  captured_values: IdeaCapturedValues;
  provenance: IdeaProvenanceRecord | null;
  freshness: IdeaFreshnessRecord | null;
  reopen: CrossTabHandoffEnvelope | null;
  captured_at: string;
  note: string;
}

export interface IdeaJournalEntry {
  schema_version: number;
  entry_id: string;
  idea_id: string;
  kind: IdeaJournalKind;
  author: "user" | "system";
  body: string;
  created_at: string;
  details: Record<string, unknown>;
}

export interface Idea {
  schema_version: number;
  idea_id: string;
  title: string;
  thesis: string;
  notes: string;
  stance: IdeaStance;
  legs: IdeaLeg[];
  horizon: IdeaHorizon;
  status: IdeaStatus;
  origin: IdeaOrigin;
  tags: string[];
  created_at: string;
  updated_at: string;
  closed_at: string | null;
  evidence: IdeaEvidence[];
  criteria: IdeaCriterion[];
  journal: IdeaJournalEntry[];
  evidence_counts: Record<IdeaEvidenceStance, number>;
  criteria_counts: Record<IdeaCriterionState, number>;
  /** I3a: segments, cost assumptions and the last headline; the series comes from /tracking. */
  tracking?: IdeaTrackingRecord | null;
  /** I3b: reviews written at close; the last one is the current close's when the idea is closed. */
  reviews?: IdeaReview[];
  /** I3c: test and risk snapshots, oldest first; recomputed only when the user asks. */
  tests?: IdeaTestSnapshot[];
  risks?: IdeaRiskSnapshot[];
  /** I4: attached signals (only grow; the current one is the last not detached) and the trial ledger. */
  signals?: IdeaSignal[];
  current_signal_id?: string | null;
  trials?: IdeaTrial[];
  trial_count?: number;
  trials_lower_bound?: boolean;
  provenance: { source_provider: string; retrieved_at: string; origin: string; transformation_note: string | null };
}

// ── Ideas: quant layer (Workstream 12, I4a) ─────────────────────────────────

export type IdeaSignalSource = "script" | "import";
export type IdeaSignalOutputKind = "positions" | "weights" | "returns";

export interface IdeaSignalLeg {
  entity: CrossTabHandoffEntity;
  /** Share of NAV for a weights signal; share of a fully invested gross book for positions. */
  weight: number;
  instrument_id: string;
  units: number | null;
  price: number | null;
  price_date: string | null;
  key: string;
}

export interface IdeaSuppliedSeries {
  label: string;
  window_start: string | null;
  window_end: string | null;
  observations: number;
  metrics: Record<string, number | null>;
  curve: Array<[string, number]>;
  warnings: string[];
  drives_tracking: false;
}

export interface IdeaValidationFold {
  fold: number;
  train_start: string;
  train_end: string;
  test_start: string;
  test_end: string;
  test_observations: number;
  selected_point: number;
  test_return: number | null;
  partial: boolean;
}

export interface IdeaValidationSnapshot {
  kind: "walk_forward";
  snapshot_id: string;
  created_at: string;
  sweep_id: string;
  definition_sha256: string;
  report_sha256: string;
  target: "weight_book" | "returns_result";
  result_id: string | null;
  execution_lag: number | null;
  cost_bps: number | null;
  /** true: Gamma charged turnover costs; false: none; null: the script's own costs, unknown to Gamma. */
  costs_included: boolean | null;
  trials: number;
  train_observations: number;
  test_observations: number;
  window: "anchored" | "rolling";
  selection_metric: "sharpe" | "total_return";
  window_start: string | null;
  window_end: string | null;
  observations: number;
  folds: IdeaValidationFold[];
  out_of_sample: Record<string, number | null>;
  oos_start: string | null;
  oos_end: string | null;
  oos_curve: Array<[string, number]>;
  in_sample_value: number | null;
  in_sample_point: number | null;
  in_sample_label: string;
  distinct_selections: number;
  causality_verified: boolean;
  warnings: string[];
  provenance: { source_provider: string; retrieved_at: string; origin: string; transformation_note: string | null } | null;
}

export interface IdeaSignal {
  signal_id: string;
  idea_id: string;
  attached_at: string;
  source: IdeaSignalSource;
  output_kind: IdeaSignalOutputKind;
  label: string;
  source_ref: Record<string, unknown>;
  as_of: string | null;
  legs: IdeaSignalLeg[];
  supplied: IdeaSuppliedSeries | null;
  validation: IdeaValidationSnapshot | null;
  trial_count: number;
  trial_count_lower_bound: boolean;
  detached_at: string | null;
  warnings: string[];
  provenance: { source_provider: string; retrieved_at: string; origin: string; transformation_note: string | null } | null;
  current: boolean;
  drives_tracking: boolean;
}

export interface IdeaTrial {
  key: string;
  kind: "script_run" | "sweep_point" | "import" | "legs";
  recorded_at: string;
  label: string;
  signal_id: string | null;
}

/** I4c: a book attached from Strategy Lab's composer or Risk's research book; the backend recomputes it. */
export interface IdeaAttachedBook {
  source: "strategy_lab" | "risk_tab";
  label: string;
  legs: Array<{ entity_type: "equity" | "etf" | "crypto"; symbol: string; weight: number; label?: string | null }>;
  benchmark?: string | null;
  lookback_days?: number | null;
}

export interface IdeaSignalInstrument {
  symbol: string;
  entity_type: "equity" | "etf" | "crypto";
  label?: string | null;
}

export interface IdeaSignalPayload {
  source: IdeaSignalSource;
  output_kind: IdeaSignalOutputKind;
  label?: string | null;
  run_id?: string | null;
  result_id?: string | null;
  validation?: {
    sweep_id: string;
    train_observations: number;
    test_observations: number;
    window?: "anchored" | "rolling";
    selection_metric?: "sharpe" | "total_return";
    cost_bps?: number | null;
  } | null;
  rows?: Array<Record<string, string>>;
  date_column?: string | null;
  columns?: string[];
  value_column?: string | null;
  value_kind?: "return" | "level";
  instruments?: Record<string, IdeaSignalInstrument>;
}

export interface IdeaLegSummary {
  label: string;
  entity_type: string;
  normalized_id: string;
  weight: number | null;
}

export interface IdeaSummary {
  idea_id: string;
  title: string;
  thesis: string;
  stance: IdeaStance;
  status: IdeaStatus;
  tags: string[];
  legs: IdeaLegSummary[];
  evidence_counts: Record<IdeaEvidenceStance, number>;
  evidence_total: number;
  last_evidence_at: string | null;
  journal_count: number;
  origin_kind: IdeaOriginKind;
  origin_ref: string | null;
  review_date: string | null;
  created_at: string;
  updated_at: string;
  criteria_counts: Record<IdeaCriterionState, number>;
  criteria_total: number;
  unacknowledged_triggers: number;
  /** I3a: Board headline ("forward return since activation"), hypothetical. */
  tracking?: IdeaTrackingHeadline | null;
  /** I3b: the review of the current close (closed, or archived after closing). */
  review?: IdeaReviewHeadline | null;
}

export interface IdeaStorageWarning {
  action: string;
  file_name: string;
  message: string;
  created_at: string;
}

export interface IdeaListResponse {
  items: IdeaSummary[];
  total: number;
  status_counts: Record<IdeaStatus, number>;
  tags: string[];
  storage_warnings: IdeaStorageWarning[];
  source_provider: string;
  retrieved_at: string;
  origin: string;
  transformation_note: string | null;
}

export interface IdeaCreatePayload {
  title: string;
  thesis?: string;
  notes?: string;
  stance?: IdeaStance;
  legs?: IdeaLeg[];
  horizon?: IdeaHorizon | null;
  tags?: string[];
  origin?: IdeaOrigin | null;
}

export type IdeaPatchPayload = Partial<Pick<Idea, "title" | "thesis" | "notes" | "stance" | "legs" | "horizon" | "tags">>;

/** What a panel offers to pin: everything except the stance the user picks. */
export interface IdeaPinDraft {
  kind: IdeaEvidenceKind;
  title: string;
  captured_values: IdeaCapturedValues;
  provenance: IdeaProvenanceRecord | null;
  freshness: Partial<IdeaFreshnessRecord> | null;
  reopen: CrossTabHandoffEnvelope | null;
}

export interface IdeaEvidenceCreatePayload extends IdeaPinDraft {
  stance: IdeaEvidenceStance;
  note?: string;
}

export interface IdeaPinResponse {
  idea: Idea;
  evidence: IdeaEvidence;
}

// ── Ideas: hypothetical forward tracking (Workstream 12, I3a) ────────────────

export type IdeaTrackingStatus = "not_started" | "waiting" | "tracking" | "stopped" | "unavailable";
export type IdeaTrackingSegmentStatus =
  | "untracked"
  | "unavailable"
  | "waiting"
  | "never_entered"
  | "tracking"
  | "exiting"
  | "closed";
export type IdeaTrackingCostClass =
  | "us_equity_liquid"
  | "equity_other"
  | "futures"
  | "options"
  | "crypto_spot"
  | "prediction_contract"
  | "non_tradable";

export interface IdeaTrackingSnapshot {
  status: IdeaTrackingStatus;
  computed_at: string;
  as_of: string | null;
  net_return: number | null;
  gross_return: number | null;
  benchmark_return: number | null;
  benchmark: string | null;
  sessions: number;
  gaps: number;
  partial: boolean;
  final?: boolean;
  /** The provider's last close when it stopped answering; the record stops there. */
  stale_since?: string | null;
}

export interface IdeaTrackingHeadline {
  label: string;
  segments: number;
  open: boolean;
  started_at: string;
  snapshot: IdeaTrackingSnapshot | null;
}

export interface IdeaTrackedLeg {
  entity: CrossTabHandoffEntity;
  stated_weight: number | null;
  weight: number | null;
  weight_source: "stated" | "stance" | "signal";
  asset_class: IdeaTrackingCostClass;
  market: string;
  key: string;
}

export interface IdeaTrackingSegmentRecord {
  segment_id: string;
  number: number;
  started_at: string;
  start_reason: string;
  start_note: string;
  stance: IdeaStance;
  legs: IdeaTrackedLeg[];
  ended_at: string | null;
  end_reason: string | null;
  end_note: string;
  untracked_reason: string | null;
  /** I4: the signal whose book this segment froze, and whether it entered by rebalancing. */
  signal_id?: string | null;
  rebalance?: boolean;
}

export interface IdeaTrackingRecord {
  label: string;
  benchmark: string;
  cost_model: {
    per_side_bp: Record<string, number>;
    leg_classes: Record<string, string>;
    leg_bp?: Record<string, number>;
    updated_at: string | null;
  };
  segments: IdeaTrackingSegmentRecord[];
  snapshot: IdeaTrackingSnapshot | null;
}

export interface IdeaTrackingCostClassView {
  asset_class: IdeaTrackingCostClass;
  label: string;
  basis: string;
  per_side_bp: number | null;
  default_bp: number | null;
  editable: boolean;
  source: "stated" | "quote" | "none";
  edited: boolean;
}

export interface IdeaTrackingSegmentLeg {
  key: string;
  label: string;
  entity_type: string;
  normalized_id: string;
  stated_weight: number | null;
  weight: number | null;
  weight_source: "stated" | "stance" | "signal";
  asset_class: IdeaTrackingCostClass;
  detected_class: IdeaTrackingCostClass;
  cost_bp: number | null;
  market: string;
  entry_price: number | null;
  last_price: number | null;
  /** I4: "leg" when the leg has its own per-side cost, "class" when it takes its class's. */
  cost_source?: "leg" | "class";
}

export interface IdeaTrackingSegment {
  segment_id: string;
  number: number;
  status: IdeaTrackingSegmentStatus;
  reason: string | null;
  started_at: string;
  start_reason: string;
  start_note: string;
  ended_at: string | null;
  end_reason: string | null;
  stance: IdeaStance;
  entry_session: string | null;
  exit_session: string | null;
  last_session: string | null;
  sessions: number;
  gaps: number;
  gross_return: number | null;
  net_return: number | null;
  entry_cost: number | null;
  exit_cost: number | null;
  cost: number | null;
  benchmark_return: number | null;
  excess_return: number | null;
  max_drawdown: number | null;
  /** I4: a segment opened by a signal change enters by rebalancing (turnover cost). */
  signal_id?: string | null;
  rebalanced?: boolean;
  turnover?: number | null;
  exit_rebalanced?: boolean;
  legs: IdeaTrackingSegmentLeg[];
}

export interface IdeaTrackingPoint {
  session: string;
  segment: number;
  net_return: number | null;
  gross_return: number | null;
  benchmark_return: number | null;
  drawdown: number | null;
  gap: boolean;
  missing: string[];
}

export interface IdeaTrackingProvenance {
  key: string;
  label: string;
  role: "leg" | "benchmark";
  source_provider: string | null;
  retrieved_at: string | null;
  origin: string | null;
  transformation_note: string | null;
  available: boolean;
}

export interface IdeaTrackingResponse {
  idea_id: string;
  label: string;
  status: IdeaTrackingStatus;
  status_reason: string | null;
  methodology: string;
  summary: {
    net_return: number | null;
    gross_return: number | null;
    cost_drag: number | null;
    benchmark_return: number | null;
    excess_return: number | null;
    max_drawdown: number | null;
    sessions: number;
    gaps: number;
    partial: boolean;
    final?: boolean;
    stale_since?: string | null;
    first_session: string | null;
    as_of: string | null;
  };
  benchmark: { symbol: string; available: boolean; reason: string | null };
  cost_model: {
    classes: IdeaTrackingCostClassView[];
    leg_classes: Record<string, string>;
    leg_bp?: Record<string, number>;
    updated_at: string | null;
    edited: boolean;
  };
  segments: IdeaTrackingSegment[];
  points: IdeaTrackingPoint[];
  warnings: string[];
  provenance: IdeaTrackingProvenance[];
  computed_at: string;
  source_provider: string;
  origin: string;
  transformation_note: string | null;
  /** I3d: the intraday layer (IBKR marks while TWS is connected); never part of the daily series. */
  intraday?: IdeaIntradayView | null;
}

/** How TWS served a mark: live, delayed, frozen (last price at or before the close) or both. */
export type IdeaIntradayQuality = "live" | "delayed" | "frozen" | "delayed_frozen";

export interface IdeaIntradayPoint {
  at: string;
  segment: number;
  net_return: number | null;
  gross_return: number | null;
  today_return: number | null;
  drawdown: number | null;
  quality: IdeaIntradayQuality | null;
  gap: boolean;
  state: "priced" | "gap" | "before_entry";
  missing: string[];
  carried: string[];
}

export interface IdeaIntradayGap {
  start: string;
  end: string | null;
  kind: "disconnected" | "skipped" | "not_running" | "not_recorded";
  reason: string;
}

export interface IdeaIntradayLeg {
  key: string;
  label: string;
  price: number | null;
  field: string | null;
  md_type: number | null;
  quality: IdeaIntradayQuality | null;
  carried: boolean;
  reference_close: number | null;
  move: number | null;
  missing_reason: string | null;
}

export interface IdeaIntradayView {
  label: string;
  available: boolean;
  status: "recording" | "idle" | "no_marks" | "demo" | "not_tracked";
  status_reason: string | null;
  tws_connected: boolean;
  session: string | null;
  sessions: string[];
  reference: { session: string; net_return: number | null } | null;
  summary: {
    as_of: string | null;
    today_return: number | null;
    net_return: number | null;
    intraday_drawdown: number | null;
    quality: IdeaIntradayQuality | null;
    qualities: IdeaIntradayQuality[];
    marks: number;
    gaps: number;
    segment: number | null;
  };
  points: IdeaIntradayPoint[];
  gaps: IdeaIntradayGap[];
  legs: IdeaIntradayLeg[];
  warnings: string[];
  methodology: string;
  cadence_seconds: number;
  closed_cadence_seconds: number;
  source_provider: string;
  origin: string;
  transformation_note: string | null;
}

export interface IdeaTrackingSettingsPayload {
  per_side_bp?: Record<string, number>;
  leg_classes?: Record<string, string | null>;
  benchmark?: string;
  /** I4: a leg's own per-side cost; null returns it to its class's cost. */
  leg_bp?: Record<string, number | null>;
}

// ── Ideas: close and review (Workstream 12, I3b) ─────────────────────────────

export type IdeaReviewOutcome = "confirmed" | "invalidated" | "abandoned" | "expired";
export type IdeaEvidenceVerdict = "held" | "failed" | "unclear";

export interface IdeaReview {
  review_id: string;
  outcome: IdeaReviewOutcome;
  lesson: string;
  expected: string;
  realized_note: string;
  opened_at: string;
  closed_at: string;
  holding_days: number;
  evidence_verdicts: Array<{ evidence_id: string; verdict: IdeaEvidenceVerdict; title: string; stance: IdeaEvidenceStance }>;
  criteria_at_close: Array<{
    criterion_id: string;
    kind: IdeaCriterionKind;
    label: string;
    state: IdeaCriterionState;
    triggered_at: string | null;
    first_met_at: string | null;
  }>;
  realized: IdeaTrackingSnapshot | null;
  first_invalidation_at: string | null;
}

export interface IdeaReviewHeadline {
  review_id: string;
  outcome: IdeaReviewOutcome;
  opened_at: string;
  closed_at: string;
  holding_days: number;
  expected: string;
  lesson: string;
  invalidation_criteria: number;
  first_invalidation_at: string | null;
  evidence_verdicts: Record<IdeaEvidenceVerdict, number>;
  realized_at_close: IdeaTrackingSnapshot | null;
}

export interface IdeaClosePayload {
  outcome: IdeaReviewOutcome;
  lesson: string;
  expected?: string | null;
  realized_note?: string;
  evidence_verdicts?: Record<string, IdeaEvidenceVerdict>;
}

export interface IdeaReviewRow {
  idea_id: string;
  title: string;
  stance: IdeaStance;
  status: IdeaStatus;
  tags: string[];
  outcome: IdeaReviewOutcome;
  opened_at: string;
  closed_at: string;
  holding_days: number;
  expected: string;
  lesson: string;
  net_return: number | null;
  benchmark: string | null;
  benchmark_return: number | null;
  excess_return: number | null;
  realized_final: boolean;
  realized_as_of: string | null;
  tracked: boolean;
  invalidation_criteria: number;
  first_invalidation_at: string | null;
  evidence_verdicts: Record<string, number>;
}

export interface IdeaReviewStatsResponse {
  rows: IdeaReviewRow[];
  outcomes: Record<IdeaReviewOutcome, number>;
  holding_days: {
    count: number;
    median: number | null;
    mean: number | null;
    min: number | null;
    max: number | null;
    median_by_outcome: Record<IdeaReviewOutcome, number | null>;
  };
  realized: {
    count: number;
    untracked: number;
    median_net: number | null;
    median_excess: number | null;
    excess_count: number;
    positive: number;
    negative: number;
    median_net_by_outcome: Record<IdeaReviewOutcome, number | null>;
  };
  invalidation: {
    losses: number;
    losses_with_invalidation_criteria: number;
    losses_with_trigger_before_close: number;
    share_of_losses: number | null;
    share_of_losses_with_criteria: number | null;
  };
  label: string;
  source_provider: string;
  retrieved_at: string;
  origin: string;
  transformation_note: string | null;
}

// ── Ideas: test and risk snapshots (Workstream 12, I3c) ──────────────────────

interface IdeaSnapshotBase {
  snapshot_id: string;
  created_at: string;
  legs: IdeaTrackedLeg[];
  benchmark: string;
  lookback_days: number;
  window_start: string | null;
  window_end: string | null;
  observations: number;
  source: "idea_legs" | "strategy_lab" | "risk_tab";
  source_ids: Record<string, string>;
  provenance: { source_provider: string; retrieved_at: string; origin: string; transformation_note: string | null } | null;
  warnings: string[];
  /** Why the snapshot no longer describes the idea (legs changed, or run days ago), or null. */
  stale_reason: string | null;
}

export interface IdeaTestSnapshot extends IdeaSnapshotBase {
  metrics: Record<string, number | null>;
  leg_contributions: Record<string, number | null>;
  equity_curve: Array<[string, number]>;
  benchmark_curve: Array<[string, number]>;
  costs_included: boolean;
  sample: "in_sample";
  /** I4: size of the idea's trial ledger when the backtest ran; null before I4. */
  trial_count?: number | null;
  trial_count_lower_bound?: boolean;
}

export interface IdeaRiskEpisode {
  episode_id: string;
  label: string;
  start: string;
  end: string;
  status: "full" | "partial" | "unavailable";
  book_return: number | null;
  benchmark_return: number | null;
  max_drawdown: number | null;
  /** Share of gross exposure with history in the episode (a partial replay treats the rest as flat). */
  coverage?: number | null;
}

export interface IdeaRiskSnapshot extends IdeaSnapshotBase {
  alpha: number;
  horizon_days: number;
  metrics: Record<string, number | null>;
  episodes: IdeaRiskEpisode[];
  worst_episode_id: string | null;
}
