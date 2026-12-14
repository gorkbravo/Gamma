<script lang="ts">
  import MacroSnapshot from "../components/MacroSnapshot.svelte";
  import MacroCrossAsset from "../components/MacroCrossAsset.svelte";
  import MacroRatesPolicy from "../components/MacroRatesPolicy.svelte";
  import MacroEventsRegimes from "../components/MacroEventsRegimes.svelte";
  import MacroTradePartners from "../components/MacroTradePartners.svelte";
  import MacroCountryCompare from "../components/MacroCountryCompare.svelte";
  import type { ChartSeries } from "../components/TimeSeriesChart.svelte";
  import { chartTimeFromTimestamp } from "../lib/chart-data";
  import type {
    MacroContextState,
    MacroDivergenceListResponse,
    MacroEventsResponse,
    MacroMode,
    MacroSeriesHistory,
    MacroSnapshot as MacroSnapshotType,
    MacroTheme,
    StrategyLabHandoffEnvelope,
  } from "../lib/api/types";
  import { macroContext, setMacroContext } from "../lib/stores/app";
  import { buildMacroStrategyLensHandoff } from "../lib/view-models/research";

  export let snapshot: MacroSnapshotType | null = null;
  export let divergences: MacroDivergenceListResponse | null = null;
  export let events: MacroEventsResponse | null = null;
  export let histories: Record<string, MacroSeriesHistory> = {};
  export let loading = false;
  export let onLoadWorkspace: (options?: Partial<MacroContextState> & { forceRefresh?: boolean }) => Promise<unknown> | void;
  export let onLoadSeries: (seriesId: string, options?: Partial<MacroContextState> & { forceRefresh?: boolean }) => Promise<unknown> | void;
  export let onSendToStrategyLab:
    | ((handoff: StrategyLabHandoffEnvelope, options?: { open?: boolean }) => Promise<unknown> | void)
    | undefined = undefined;

  /* ── Mode definitions ── */
  const modes: Array<{ id: MacroMode; label: string }> = [
    { id: "snapshot", label: "Snapshot" },
    { id: "cross_asset", label: "Cross-Asset" },
    { id: "rates_policy", label: "Rates & Policy" },
    { id: "events_regimes", label: "Events / Regimes" },
    { id: "trade_partners", label: "Trade Partners" },
    { id: "country_compare", label: "Country Compare" },
  ];
  const themeLabels: Record<MacroTheme, string> = {
    all: "All", growth: "Growth", inflation: "Inflation",
    policy: "Policy", recession_risk: "Recession Risk",
  };

  /* ── Chart series configuration ── */
  const regionModeSeries: Record<MacroContextState["region"], Record<MacroMode, string[]>> = {
    US: {
      snapshot: [], cross_asset: ["us-cpi-yoy", "us-5y-breakeven", "us-dollar-broad", "us-hy-oas"],
      rates_policy: ["us-fed-funds", "us-2y-yield", "us-10y-yield", "us-real-10y-yield", "us-5y-breakeven"],
      events_regimes: [],
      trade_partners: [],
      country_compare: [],
    },
    EU: {
      snapshot: [], cross_asset: ["eu-hicp-yoy", "eu-eurusd", "eu-10y-yield", "eu-industrial-production-yoy"],
      rates_policy: ["eu-policy-rate", "eu-3m-rate", "eu-10y-yield", "eu-hicp-yoy", "eu-eurusd"],
      events_regimes: [],
      trade_partners: [],
      country_compare: [],
    },
    Global: {
      snapshot: [], cross_asset: ["us-cpi-yoy", "us-5y-breakeven", "us-dollar-broad", "us-hy-oas"],
      rates_policy: ["us-fed-funds", "us-2y-yield", "us-10y-yield", "us-real-10y-yield", "us-5y-breakeven"],
      events_regimes: [],
      trade_partners: [],
      country_compare: [],
    },
  };
  const chartComparisonPairs: Record<string, string> = {
    "us-2y-yield": "eu-3m-rate", "us-10y-yield": "eu-10y-yield",
    "us-real-10y-yield": "eu-hicp-yoy", "us-5y-breakeven": "eu-eurusd",
    "eu-3m-rate": "us-2y-yield", "eu-10y-yield": "us-10y-yield",
    "eu-hicp-yoy": "us-cpi-yoy", "eu-eurusd": "us-dollar-broad",
  };
  const rateChartSeriesByRegion: Record<MacroContextState["region"], string[]> = {
    US: ["us-2y-yield", "us-10y-yield"], EU: ["eu-3m-rate", "eu-10y-yield"], Global: ["us-2y-yield", "us-10y-yield"],
  };
  const inflationChartSeriesByRegion: Record<MacroContextState["region"], string[]> = {
    US: ["us-real-10y-yield", "us-5y-breakeven"], EU: ["eu-hicp-yoy", "eu-eurusd"], Global: ["us-real-10y-yield", "us-5y-breakeven"],
  };

  /* ── FX strip ── */
  const fxPairOptions: Array<{ id: string; label: string; seriesId: string }> = [
    { id: "eurusd", label: "EUR/USD", seriesId: "fx-eurusd" },
    { id: "usdeur", label: "USD/EUR", seriesId: "fx-usdeur" },
    { id: "gbpusd", label: "GBP/USD", seriesId: "fx-gbpusd" },
    { id: "usdgbp", label: "USD/GBP", seriesId: "fx-usdgbp" },
    { id: "eurgbp", label: "EUR/GBP", seriesId: "fx-eurgbp" },
    { id: "eurchf", label: "EUR/CHF", seriesId: "fx-eurchf" },
    { id: "usdjpy", label: "USD/JPY", seriesId: "fx-usdjpy" },
    { id: "jpyusd", label: "JPY/USD", seriesId: "fx-jpyusd" },
    { id: "usdchf", label: "USD/CHF", seriesId: "fx-usdchf" },
    { id: "chfusd", label: "CHF/USD", seriesId: "fx-chfusd" },
    { id: "usdcnh", label: "USD/CNH", seriesId: "fx-usdcnh" },
    { id: "usdcad", label: "USD/CAD", seriesId: "fx-usdcad" },
    { id: "cadusd", label: "CAD/USD", seriesId: "fx-cadusd" },
    { id: "audusd", label: "AUD/USD", seriesId: "fx-audusd" },
    { id: "usdaud", label: "USD/AUD", seriesId: "fx-usdaud" },
  ];
  let fxPair0 = "eurusd";
  let fxPair1 = "gbpusd";
  let fxPair2 = "usdjpy";

  /* ── Utility functions ── */
  type MacroChartContext = Pick<MacroContextState, "region" | "timeframe" | "comparisonRegion">;

  function historyKey(seriesId: string, timeframe: MacroContextState["timeframe"], region: MacroContextState["region"]) {
    return `${region}:${timeframe}:${seriesId}`;
  }

  function deltaClass(display: string | null | undefined): string {
    if (!display) return "";
    const trimmed = display.trim();
    if (trimmed.startsWith("+") || trimmed.startsWith("▲")) return "positive";
    if (trimmed.startsWith("-") || trimmed.startsWith("−") || trimmed.startsWith("▼")) return "negative";
    return "";
  }

  function shortDate(value: string | null | undefined) {
    return value ? new Date(value).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }) : "N/A";
  }

  /* ── Navigation ── */
  async function refreshContext(next: Partial<MacroContextState>) {
    setMacroContext(next);
    await onLoadWorkspace(next);
  }

  async function drillTo(mode: MacroMode, theme?: string | null) {
    await refreshContext({ mode, ...(theme ? { theme: theme as MacroTheme } : {}) });
  }

  function sendMacroLensToStrategyLab(open = false) {
    if (!onSendToStrategyLab) {
      return;
    }
    const handoff = buildMacroStrategyLensHandoff({
      context: $macroContext,
      snapshot,
      events
    });
    onSendToStrategyLab(handoff, { open });
  }

  /* ── Series loading ── */
  async function ensureSeries(seriesIds: string[]) {
    const requests: Array<Promise<unknown> | void> = [];
    const requested = new Set<string>();
    for (const seriesId of seriesIds) {
      const localKey = historyKey(seriesId, $macroContext.timeframe, $macroContext.region);
      if (!histories[localKey] && !requested.has(localKey)) {
        requested.add(localKey);
        requests.push(onLoadSeries(seriesId));
      }
      // Copia local para que TypeScript conserve el estrechamiento (no nulo) hasta la llamada.
      const comparisonRegion = $macroContext.comparisonRegion;
      const comparisonSeriesId = comparisonRegion && $macroContext.region !== "Global" ? chartComparisonPairs[seriesId] : null;
      const comparisonKey = comparisonSeriesId && comparisonRegion ? historyKey(comparisonSeriesId, $macroContext.timeframe, comparisonRegion) : null;
      if (comparisonRegion && comparisonSeriesId && comparisonKey && !histories[comparisonKey] && !requested.has(comparisonKey)) {
        requested.add(comparisonKey);
        requests.push(onLoadSeries(comparisonSeriesId, { region: comparisonRegion }));
      }
    }
    if (requests.length) await Promise.all(requests);
  }

  /* ── Chart builders ── */
  function chartFromSeries(
    seriesMap: Record<string, MacroSeriesHistory>, context: MacroChartContext,
    seriesId: string, color: string,
    options?: { region?: MacroContextState["region"]; lineStyle?: "solid" | "dashed"; labelSuffix?: string }
  ): ChartSeries[] {
    const region = options?.region ?? context.region;
    const history = seriesMap[historyKey(seriesId, context.timeframe, region)];
    if (!history?.points?.length) return [];
    return [{
      id: `${region}:${seriesId}`, label: `${history.title}${options?.labelSuffix ?? ""}`,
      color, type: "line", lineStyle: options?.lineStyle,
      data: history.points.map((point) => ({ time: chartTimeFromTimestamp(point.timestamp), value: point.value }))
    }];
  }

  function buildChart(seriesMap: Record<string, MacroSeriesHistory>, context: MacroChartContext, seriesIds: string[], colors: string[]) {
    const rows: ChartSeries[] = [];
    seriesIds.forEach((seriesId, index) => {
      rows.push(...chartFromSeries(seriesMap, context, seriesId, colors[index] ?? "var(--chart-primary)"));
      if (context.comparisonRegion && context.region !== "Global") {
        const comparisonSeriesId = chartComparisonPairs[seriesId];
        if (comparisonSeriesId) {
          rows.push(...chartFromSeries(seriesMap, context, comparisonSeriesId, colors[index] ?? "var(--chart-primary)", {
            region: context.comparisonRegion, lineStyle: "dashed", labelSuffix: ` (${context.comparisonRegion})`
          }));
        }
      }
    });
    return rows;
  }

  /* ── FX helpers ── */
  function fxLastPrice(series: ChartSeries[]): string | null {
    const pts = series[0]?.data;
    const lastPoint = pts?.at(-1);
    // Las series FX son de línea; un punto de velas no tiene `value` y no da precio.
    if (!lastPoint || !("value" in lastPoint)) return null;
    const last = lastPoint.value;
    return last.toFixed(last >= 100 ? 2 : 4);
  }

  /* ── Reactive series loading ── */
  $: if ($macroContext.mode === "rates_policy") { void ensureSeries(regionModeSeries[$macroContext.region].rates_policy); }
  $: if ($macroContext.mode === "cross_asset") { void ensureSeries(regionModeSeries[$macroContext.region].cross_asset); }

  /* ── Chart reactives ── */
  $: chartContext = { region: $macroContext.region, timeframe: $macroContext.timeframe, comparisonRegion: $macroContext.comparisonRegion } satisfies MacroChartContext;
  $: ratesChart = buildChart(histories, chartContext, rateChartSeriesByRegion[chartContext.region], ["var(--chart-primary)", "var(--cat-5)"]);
  $: inflationChart = buildChart(histories, chartContext, inflationChartSeriesByRegion[chartContext.region], ["var(--chart-primary)", "var(--cat-5)"]);

  /* ── FX reactives ── */
  $: fxPair0SeriesId = fxPairOptions.find((p) => p.id === fxPair0)?.seriesId ?? "fx-eurusd";
  $: fxPair1SeriesId = fxPairOptions.find((p) => p.id === fxPair1)?.seriesId ?? "fx-gbpusd";
  $: fxPair2SeriesId = fxPairOptions.find((p) => p.id === fxPair2)?.seriesId ?? "fx-usdjpy";
  $: fxSeriesIds = Array.from(new Set([fxPair0SeriesId, fxPair1SeriesId, fxPair2SeriesId]));
  $: if ($macroContext.mode === "snapshot") { void ensureSeries(fxSeriesIds); }
  $: fxChart1 = chartFromSeries(histories, chartContext, fxPair0SeriesId, "var(--chart-primary)");
  $: fxChart2 = chartFromSeries(histories, chartContext, fxPair1SeriesId, "var(--chart-primary)");
  $: fxChart3 = chartFromSeries(histories, chartContext, fxPair2SeriesId, "var(--chart-primary)");
  $: fxLast0 = fxLastPrice(fxChart1);
  $: fxLast1 = fxLastPrice(fxChart2);
  $: fxLast2 = fxLastPrice(fxChart3);
  $: fxEmpty1 = fxEmptyMessage(histories, chartContext, fxPair0SeriesId);
  $: fxEmpty2 = fxEmptyMessage(histories, chartContext, fxPair1SeriesId);
  $: fxEmpty3 = fxEmptyMessage(histories, chartContext, fxPair2SeriesId);

  // A history that came back without points is unavailable, not still loading.
  // The pairs come from IBKR; without TWS they return empty and the charts read
  // "Loading FX data" for good (V6 live audit, 2026-11-05).
  function fxEmptyMessage(seriesMap: Record<string, MacroSeriesHistory>, context: MacroChartContext, seriesId: string): string {
    return seriesMap[historyKey(seriesId, context.timeframe, context.region)] ? "FX history unavailable" : "Loading FX data";
  }

  /* ── Headline KPI strip ── */
  const headlineSeriesUS = ["us-cpi-yoy", "us-fed-funds", "us-2s10s-slope", "us-dollar-broad"];
  const headlineSeriesEU = ["eu-hicp-yoy", "eu-policy-rate", "eu-3m10y-slope", "eu-eurusd"];
  type HeadlineKPI = { label: string; displayValue: string; delta: string | null; deltaClass: string };

  function pickHeadlineKPIs(snap: MacroSnapshotType | null, region: string): HeadlineKPI[] {
    if (!snap?.snapshot_cards?.length) return [];
    const target = region === "EU" ? headlineSeriesEU : headlineSeriesUS;
    const allMetrics = snap.snapshot_cards.flatMap((c) => c.metrics);
    const result: HeadlineKPI[] = [];
    for (const sid of target) {
      const m = allMetrics.find((metric) => metric.series_id === sid);
      if (m?.display_value) result.push({ label: m.label, displayValue: m.display_value, delta: m.delta_display ?? null, deltaClass: deltaClass(m.delta_display) });
    }
    return result;
  }

  $: headlineKPIs = pickHeadlineKPIs(snapshot, $macroContext.region);
  $: nextEvent = (events?.events ?? snapshot?.upcoming_events ?? [])[0] ?? null;
  $: coverageNote = $macroContext.region === "Global" ? "Global is a light V1 comparative lens. Some analytics reuse US-first coverage."
    : $macroContext.region === "EU" ? "EU is a lighter but structurally compatible region in Macro V1."
    : "US is the primary regional implementation in Macro V1.";
  $: compareOptions = $macroContext.region === "Global" ? [] : (["US", "EU"] as Array<MacroContextState["region"]>).filter((r) => r !== $macroContext.region);
  $: maxSnapshotMetrics = Math.max(...(snapshot?.snapshot_cards ?? []).map((c) => c.metrics.length), 0);
</script>

<section class="view">
  <!-- ── Header shell ── -->
  <article class="panel header-panel">
    <div class="header-top">
      <span class="title">Macro Research</span>
      <span class="subtitle">{$macroContext.region} · {$macroContext.timeframe} · {themeLabels[$macroContext.theme] ?? $macroContext.theme}</span>
      {#if loading}<span class="tag accent">Refreshing</span>{/if}
      <div class="handoff-actions" aria-label="Strategy Lab macro lens actions">
        <button
          type="button"
          class="btn is-small is-ghost"
          on:click={() => sendMacroLensToStrategyLab(false)}
          disabled={loading || !onSendToStrategyLab}
        >
          Use as Lens
        </button>
        <button class="btn is-small"
          type="button"
          on:click={() => sendMacroLensToStrategyLab(true)}
          disabled={loading || !onSendToStrategyLab}
        >
          Lens &amp; Open
        </button>
      </div>
      {#if nextEvent}
        <span class="next-event">
          <span class="next-event-label">Next</span>
          <span class="next-event-title">{nextEvent.title}</span>
          <span class="next-event-date" class:absent={shortDate(nextEvent.scheduled_at) === "N/A"}>{shortDate(nextEvent.scheduled_at)}</span>
        </span>
      {/if}
    </div>

    <div class="mode-kpi-row">
      <div class="mode-bar" role="tablist" aria-label="Macro modes">
        {#each modes as mode}
          <button class="mode-btn" class:selected={mode.id === $macroContext.mode} role="tab" aria-selected={mode.id === $macroContext.mode} type="button" on:click={() => refreshContext({ mode: mode.id })}>
            {mode.label}
          </button>
        {/each}
      </div>
      {#if headlineKPIs.length}
        <div class="header-kpis">
          {#each headlineKPIs as kpi}
            <div class="header-kpi">
              <span>{kpi.label}</span>
              <strong>{kpi.displayValue}{#if kpi.delta} <small class="headline-kpi-delta {kpi.deltaClass}">{kpi.delta}</small>{/if}</strong>
            </div>
          {/each}
        </div>
      {/if}
    </div>

    <div class="context-bar">
      <div class="context-group">
        <label><span>Region</span>
          <select class="form-control is-small" value={$macroContext.region} on:change={(e) => refreshContext({ region: (e.currentTarget as HTMLSelectElement).value as MacroContextState["region"] })}>
            <option value="US">US</option><option value="EU">EU</option><option value="Global">Global</option>
          </select>
        </label>
        <label><span>Timeframe</span>
          <select class="form-control is-small" value={$macroContext.timeframe} on:change={(e) => refreshContext({ timeframe: (e.currentTarget as HTMLSelectElement).value as MacroContextState["timeframe"] })}>
            <option value="1M">1M</option><option value="3M">3M</option><option value="6M">6M</option><option value="1Y">1Y</option>
          </select>
        </label>
      </div>
      <div class="context-group">
        <label><span>Theme</span>
          <select class="form-control is-small" value={$macroContext.theme} on:change={(e) => refreshContext({ theme: (e.currentTarget as HTMLSelectElement).value as MacroTheme })}>
            {#each Object.entries(themeLabels) as [value, label]}<option value={value}>{label}</option>{/each}
          </select>
        </label>
        <label><span>Compare</span>
          <select class="form-control is-small" value={$macroContext.comparisonRegion ?? ""} disabled={$macroContext.region === "Global"} on:change={(e) => refreshContext({ comparisonRegion: ((e.currentTarget as HTMLSelectElement).value || null) as MacroContextState["comparisonRegion"] })}>
            <option value="">None</option>
            {#each compareOptions as region}<option value={region}>{region}</option>{/each}
          </select>
        </label>
      </div>
    </div>
    {#if $macroContext.region !== "US"}<p class="coverage-note">{coverageNote}</p>{/if}
  </article>

  <!-- ── Mode content ── -->
  {#if $macroContext.mode === "snapshot"}
    <MacroSnapshot
      {snapshot} {events} {loading}
      {fxChart1} {fxChart2} {fxChart3}
      {fxLast0} {fxLast1} {fxLast2}
      {fxEmpty1} {fxEmpty2} {fxEmpty3}
      {fxPairOptions}
      bind:fxPair0 bind:fxPair1 bind:fxPair2
      {maxSnapshotMetrics}
      onDrillTo={drillTo}
    />
  {:else if $macroContext.mode === "cross_asset"}
    <MacroCrossAsset {snapshot} {divergences} theme={$macroContext.theme} />
  {:else if $macroContext.mode === "rates_policy"}
    <MacroRatesPolicy {snapshot} {ratesChart} {inflationChart} region={$macroContext.region} />
  {:else if $macroContext.mode === "events_regimes"}
    <MacroEventsRegimes {snapshot} {events} />
  {:else if $macroContext.mode === "trade_partners"}
    <MacroTradePartners region={$macroContext.region} />
  {:else if $macroContext.mode === "country_compare"}
    <MacroCountryCompare region={$macroContext.region} />
  {/if}
</section>

<style>
  .view {
    display: grid;
    gap: var(--space-4);
  }

  /* ── Header panel ── */


  .handoff-actions {
    display: inline-flex;
    align-items: center;
    gap: var(--space-3);
    flex: 0 0 auto;
  }

  /* The Strategy Lab handoff buttons are .btn.is-small from primitives.css
     (the first adds .is-ghost) in the interface font. `font: inherit` resets
     the size, so .is-small's 11px is repeated here. */
  .handoff-actions button {
    font: inherit;
    font-family: var(--font-ui);
    font-size: var(--text-xs);
    white-space: nowrap;
  }

  /* ── Headline KPI strip ── .header-kpis / .header-kpi from primitives.css;
     the inline delta after a value stays local. */
  .header-kpi span {
    white-space: nowrap;
  }

  .headline-kpi-delta {
    color: var(--text-2);
    font-size: var(--text-2xs);
    font-weight: 400;
    margin-left: var(--space-2);
    white-space: nowrap;
  }

  .headline-kpi-delta.positive { color: var(--positive); }
  .headline-kpi-delta.negative { color: var(--negative); }

  /* ── Next event (inline in header-top) ── */
  .next-event {
    display: inline-flex;
    align-items: baseline;
    gap: var(--space-3);
    white-space: nowrap;
    margin-left: auto;
    padding-left: var(--space-4);
    border-left: 1px solid var(--divider);
    color: var(--text-2);
  }

  .next-event-label {
    text-transform: var(--label-case);
    letter-spacing: 0;
    font-size: var(--text-xs);
    color: var(--text-2);
  }

  .next-event-title { color: var(--text-1); font-size: var(--text-xs); }

  .next-event-date { color: var(--text-2); font-size: var(--text-xs); }

  .next-event-date::before { content: "·"; margin-right: var(--space-3); opacity: 0.5; }

  /* ── Loading pill ── */
  @keyframes pulse-opacity {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.5; }
  }

  /* ── Mode bar ── */

  /* ── Context bar ── */
  .context-bar { display: flex; gap: var(--space-3); flex-wrap: wrap; }
  .context-group { display: flex; gap: var(--space-3); }
  .context-bar label { display: grid; gap: var(--space-1); }

  .context-bar label > span {
    color: var(--text-2);
    text-transform: var(--label-case);
    letter-spacing: 0;
    font-size: var(--text-xs);
    font-weight: 500;
  }

  /* Context pickers are .form-control.is-small from primitives.css and keep
     the view's font. */
  .context-bar select {
    min-width: 5rem;
    font: inherit;
    font-size: var(--text-sm);
  }

  .coverage-note {
    color: var(--text-2);
    font-size: var(--text-sm);
    margin: 0;
    line-height: 1.35;
  }

  /* ── Typography ── */

  p, small { margin: 0; }

  /* ── Responsive ── */
  @media (max-width: 640px) {
    .mode-bar {
      grid-template-columns: 1fr;
      max-width: 100%;
    }

    .mode-bar button {
      border-right: 0;
      border-bottom: 1px solid var(--panel-strong);
    }

    .mode-bar button:last-child { border-bottom: 0; }

    .context-group { flex-direction: column; width: 100%; }
    .context-bar select { width: 100%; }

    .header-top { flex-direction: column; gap: var(--space-3); }
    .header-kpis, .next-event { display: none; }
  }
</style>
