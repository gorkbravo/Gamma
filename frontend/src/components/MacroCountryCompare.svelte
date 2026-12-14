<script lang="ts">
  import { onMount } from "svelte";
  import BarRankChart from "./BarRankChart.svelte";
  import ProvenanceBadge from "./ProvenanceBadge.svelte";
  import TimeSeriesChart from "./TimeSeriesChart.svelte";
  import { getJson, postJson } from "../lib/api/client";
  import type {
    MacroContextState,
    MacroCountryCompareMatrix,
    MacroCountryCompareRequest,
    MacroCountryHistory,
    MacroCountryIndicator,
  } from "../lib/api/types";
  import {
    COUNTRY_SERIES_COLORS,
    MARKER_LEGEND,
    MAX_CHART_COUNTRIES,
    cellKey,
    cellMarkers,
    cellTint,
    cellTitle,
    columnNotes,
    defaultChartCountries,
    formatCellNumber,
    formatGap,
    formatIndicatorValue,
    historyChartSeries,
    indexCells,
    indicatorFor,
    matchingPreset,
    matrixBadge,
    nextSort,
    periodMarker,
    recallCountryCompareSession,
    rememberCountryCompareSession,
    providerBadge,
    rankBars,
    shortVintage,
    sortCountries,
    statsFor,
    toggleChartCountry,
    weoGroupLabel,
    weoYearOptionLabel,
  } from "../lib/view-models/country-compare";
  import type { CountryCompareSort } from "../lib/view-models/country-compare";

  export let region: MacroContextState["region"] = "US";
  /** Matriz ya cargada (tests, render en servidor); sin ella se pide al montar. */
  export let initialMatrix: MacroCountryCompareMatrix | null = null;
  export let initialHistory: MacroCountryHistory | null = null;

  const REGION_BASE: Record<MacroContextState["region"], string> = { US: "US", EU: "EA", Global: "US" };

  let matrix: MacroCountryCompareMatrix | null = initialMatrix;
  let history: MacroCountryHistory | null = initialHistory;
  const sessionState = recallCountryCompareSession();
  let basket: string[] = sessionState?.countries ?? initialMatrix?.country_ids ?? [];
  let baseId: string = sessionState?.base ?? initialMatrix?.base_country_id ?? REGION_BASE[region] ?? "US";
  let weoYear: number | null = sessionState?.weoYear ?? initialMatrix?.weo_year ?? null;
  let indicatorId: string = sessionState?.indicatorId ?? "policy_rate";
  let sort: CountryCompareSort = sessionState?.sort ?? { indicatorId: null, direction: "desc" };
  let chartCountries: string[] =
    sessionState?.chartCountries ?? (initialMatrix ? defaultChartCountries(initialMatrix.country_ids, baseId) : [baseId]);
  let loading = false;
  let historyLoading = false;
  let error = "";
  let historyError = "";
  let matrixSeq = 0;
  let historySeq = 0;

  $: index = matrix ? indexCells(matrix.cells) : new Map();
  $: indicators = matrix?.indicators ?? [];
  $: latestIndicators = indicators.filter((indicator) => indicator.block === "latest");
  $: weoIndicators = indicators.filter((indicator) => indicator.block === "weo");
  $: orderedIndicators = [...latestIndicators, ...weoIndicators];
  $: rows = matrix ? sortCountries(matrix.countries, index, sort) : [];
  $: selectedIndicator = indicatorFor(matrix, indicatorId) ?? orderedIndicators[0] ?? null;
  $: selectedStats = statsFor(matrix, selectedIndicator?.indicator_id ?? null);
  $: activePreset = matrix ? matchingPreset(matrix.country_ids, matrix.presets) : null;
  $: addable = matrix ? matrix.available_countries.filter((country) => !matrix?.country_ids.includes(country.country_id)) : [];
  $: notes = matrix && selectedIndicator ? columnNotes(matrix, index, selectedIndicator) : [];
  $: bars = matrix && selectedIndicator ? rankBars(matrix, index, selectedIndicator) : [];
  $: chartSeries = historyChartSeries(history, chartCountries);
  $: badge = matrix ? matrixBadge(matrix) : null;
  $: unavailableSources = matrix?.providers.filter((provider) => provider.freshness === "unavailable").length ?? 0;
  $: countryLabels = new Map((matrix?.available_countries ?? []).map((country) => [country.country_id, country.label]));
  $: baseLabel = countryLabels.get(baseId) ?? baseId;
  $: historyMatches = history?.indicator_id === selectedIndicator?.indicator_id;
  $: rememberCountryCompareSession({ countries: basket, base: baseId, weoYear, indicatorId, sort, chartCountries });

  onMount(() => {
    if (!matrix) void loadMatrix();
    else if (!history) void loadHistory();
  });

  async function loadMatrix(forceRefresh = false) {
    const seq = ++matrixSeq;
    loading = true;
    error = "";
    const request: MacroCountryCompareRequest = {
      countries: basket,
      base_country: baseId,
      weo_year: weoYear,
      force_refresh: forceRefresh,
    };
    try {
      const next = await postJson<MacroCountryCompareMatrix>("/macro/country-compare", request);
      if (seq !== matrixSeq) return;
      matrix = next;
      basket = next.country_ids;
      baseId = next.base_country_id;
      weoYear = next.weo_year;
      chartCountries = [baseId, ...chartCountries.filter((id) => id !== baseId && next.country_ids.includes(id))].slice(0, MAX_CHART_COUNTRIES);
      if (chartCountries.length === 1) chartCountries = defaultChartCountries(next.country_ids, baseId);
      await loadHistory(forceRefresh);
    } catch (caught) {
      if (seq !== matrixSeq) return;
      error = caught instanceof Error ? caught.message : "Country series request failed.";
    } finally {
      if (seq === matrixSeq) loading = false;
    }
  }

  async function loadHistory(forceRefresh = false) {
    const indicator = indicatorFor(matrix, indicatorId) ?? matrix?.indicators[0];
    if (!indicator || chartCountries.length === 0) return;
    const seq = ++historySeq;
    historyLoading = true;
    historyError = "";
    const params = new URLSearchParams({
      indicator_id: indicator.indicator_id,
      countries: chartCountries.join(","),
      years: indicator.block === "weo" ? "8" : "6",
      force_refresh: String(forceRefresh),
    });
    try {
      const next = await getJson<MacroCountryHistory>(`/macro/country-compare/history?${params.toString()}`);
      if (seq !== historySeq) return;
      history = next;
    } catch (caught) {
      if (seq !== historySeq) return;
      historyError = caught instanceof Error ? caught.message : "History request failed.";
    } finally {
      if (seq === historySeq) historyLoading = false;
    }
  }

  function applyPreset(name: string) {
    const members = matrix?.presets[name];
    if (!members) return;
    basket = members.includes(baseId) ? [...members] : [baseId, ...members];
    void loadMatrix();
  }

  function removeCountry(countryId: string) {
    if (countryId === baseId || basket.length <= 2) return;
    basket = basket.filter((id) => id !== countryId);
    chartCountries = chartCountries.filter((id) => id !== countryId);
    void loadMatrix();
  }

  function addCountry(event: Event) {
    const select = event.currentTarget as HTMLSelectElement;
    const countryId = select.value;
    select.value = "";
    if (!countryId || basket.includes(countryId)) return;
    basket = [...basket, countryId];
    void loadMatrix();
  }

  function setBase(event: Event) {
    baseId = (event.currentTarget as HTMLSelectElement).value;
    chartCountries = [baseId, ...chartCountries.filter((id) => id !== baseId)].slice(0, MAX_CHART_COUNTRIES);
    void loadMatrix();
  }

  function setWeoYear(year: number) {
    if (year === weoYear) return;
    weoYear = year;
    void loadMatrix();
  }

  function selectColumn(indicator: MacroCountryIndicator | null) {
    sort = nextSort(sort, indicator?.indicator_id ?? null);
    if (!indicator || indicator.indicator_id === indicatorId) return;
    indicatorId = indicator.indicator_id;
    void loadHistory();
  }

  function toggleChart(countryId: string) {
    const next = toggleChartCountry(chartCountries, countryId, baseId);
    if (next.join(",") === chartCountries.join(",")) return;
    chartCountries = next;
    void loadHistory();
  }

  function chartColor(countryId: string): string | null {
    const position = chartCountries.indexOf(countryId);
    return position < 0 ? null : COUNTRY_SERIES_COLORS[position % COUNTRY_SERIES_COLORS.length];
  }

  function sortState(indicator: MacroCountryIndicator): "ascending" | "descending" | "none" {
    if (sort.indicatorId !== indicator.indicator_id) return "none";
    return sort.direction === "desc" ? "descending" : "ascending";
  }

  function unitLabel(indicator: MacroCountryIndicator): string {
    return indicator.unit === "pct_gdp" ? "% GDP" : "%";
  }

  function median(indicator: MacroCountryIndicator): string {
    const stats = statsFor(matrix, indicator.indicator_id);
    return stats?.median === null || stats?.median === undefined ? "N/A" : formatCellNumber(stats.median, indicator);
  }
</script>

<div class="country-compare">
  <article class="panel controls-panel" aria-label="Country Compare controls">
    {#if matrix}
      <div class="segmented" role="group" aria-label="Basket preset">
        {#each Object.keys(matrix.presets) as name}
          <button type="button" aria-pressed={activePreset === name} disabled={loading} on:click={() => applyPreset(name)}>{name}</button>
        {/each}
      </div>
      <label class="control">
        <span>Base</span>
        <select class="form-control is-small" value={baseId} disabled={loading} on:change={setBase}>
          {#each matrix.countries as country}
            <option value={country.country_id}>{country.label}</option>
          {/each}
        </select>
      </label>
      <div class="control">
        <span id="weo-year-label">IMF WEO year</span>
        <div class="segmented" role="group" aria-labelledby="weo-year-label">
          {#each matrix.weo_year_options as year}
            <button type="button" aria-pressed={matrix.weo_year === year} disabled={loading} on:click={() => setWeoYear(year)}>
              {weoYearOptionLabel(year, matrix)}
            </button>
          {/each}
        </div>
      </div>
      {#if addable.length}
        <label class="control">
          <span>Add</span>
          <select class="form-control is-small" disabled={loading} on:change={addCountry} aria-label="Add an economy">
            <option value="">Economy…</option>
            {#each addable as country}
              <option value={country.country_id}>{country.label}</option>
            {/each}
          </select>
        </label>
      {/if}
    {/if}
    <div class="controls-end">
      {#if loading && matrix}<span class="tag accent">Refreshing</span>{/if}
      {#if unavailableSources}<span class="tag warning">{unavailableSources} {unavailableSources === 1 ? "source" : "sources"} unavailable</span>{/if}
      {#if badge}<ProvenanceBadge data={badge} />{/if}
      <button type="button" class="btn is-small is-ghost" disabled={loading} on:click={() => loadMatrix(true)}>Refresh</button>
    </div>
  </article>

  <article class="panel is-flush matrix-panel">
    <header class="panel-title">
      <span>Country Compare</span>
      {#if matrix}
        <span class="header-meta">{matrix.countries.length} economies · base {baseLabel} · {weoGroupLabel(matrix)}</span>
      {/if}
    </header>
    {#if matrix}
      <div class="table-scroll">
        <table class="data-table is-nowrap matrix">
          <thead>
            <tr class="group-row">
              <th scope="col"></th>
              <th scope="colgroup" colspan={latestIndicators.length} class="group">Latest prints</th>
              <th scope="colgroup" colspan={weoIndicators.length} class="group weo-start">{weoGroupLabel(matrix)}</th>
            </tr>
            <tr>
              <th scope="col" aria-sort={sort.indicatorId === null ? "other" : "none"}>
                <button type="button" class="col-btn" on:click={() => selectColumn(null)} title="Basket order">Economy</button>
              </th>
              {#each orderedIndicators as indicator, position}
                <th
                  scope="col"
                  class="num"
                  class:weo-start={position === latestIndicators.length}
                  class:selected-col={indicator.indicator_id === selectedIndicator?.indicator_id}
                  aria-sort={sortState(indicator)}
                >
                  <button type="button" class="col-btn" on:click={() => selectColumn(indicator)} title={indicator.label}>
                    {indicator.short_label}<span class="unit">{unitLabel(indicator)}</span>{#if sort.indicatorId === indicator.indicator_id}<span class="sort-mark" aria-hidden="true">{sort.direction === "desc" ? "▼" : "▲"}</span>{/if}
                  </button>
                </th>
              {/each}
            </tr>
          </thead>
          <tbody>
            {#each rows as country (country.country_id)}
              {@const color = chartColor(country.country_id)}
              <tr class:base-row={country.country_id === baseId}>
                <th scope="row">
                  <div class="economy">
                  <button
                    type="button"
                    class="row-toggle"
                    aria-pressed={color !== null}
                    disabled={country.country_id === baseId}
                    title={country.country_id === baseId ? "Base economy, always charted" : color ? "Remove from the history chart" : "Add to the history chart"}
                    on:click={() => toggleChart(country.country_id)}
                  >
                    <span class="swatch" class:off={color === null} style:background={color ?? null} aria-hidden="true"></span>
                    <strong>{country.label}</strong>
                  </button>
                  {#if country.country_id === baseId}<span class="tag accent">Base</span>{/if}
                  {#if country.country_id !== baseId && basket.length > 2}
                    <button type="button" class="row-remove" aria-label={`Remove ${country.label}`} disabled={loading} on:click={() => removeCountry(country.country_id)}>×</button>
                  {/if}
                  </div>
                </th>
                {#each orderedIndicators as indicator, position}
                  {@const cell = index.get(cellKey(country.country_id, indicator.indicator_id))}
                  {@const stats = statsFor(matrix, indicator.indicator_id)}
                  {@const period = periodMarker(cell, stats, indicator)}
                  <td
                    class="num cell"
                    class:weo-start={position === latestIndicators.length}
                    class:missing={!cell || cell.value === null}
                    style:background={cellTint(cell)}
                    title={cellTitle(cell, country, indicator)}
                  >
                    {#if !cell || cell.value === null}
                      <span class="absent">{cell?.status === "unavailable" ? "Unavailable" : "N/A"}</span>
                    {:else}
                      {#if period}<span class="period" class:lagging={cell.flags.includes("lagging") || cell.flags.includes("excluded")}>{period}</span>{/if}
                      {#each cellMarkers(cell, indicator) as marker}<span class="marker {marker.tone}">{marker.code}</span>{/each}
                      <span class="value" class:unranked={!cell.in_stats}>{formatCellNumber(cell.value, indicator)}</span>
                    {/if}
                  </td>
                {/each}
              </tr>
            {/each}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row"><span class="median-label">Basket median</span></th>
              {#each orderedIndicators as indicator, position}
                <td class="num" class:weo-start={position === latestIndicators.length}>
                  {median(indicator)}
                </td>
              {/each}
            </tr>
          </tfoot>
        </table>
      </div>
      <ul class="legend" aria-label="Cell markers">
        <li><span class="tint-ramp" aria-hidden="true"></span>Shade: position within the basket, lowest to highest</li>
        {#each MARKER_LEGEND as marker}
          <li><span class="marker {marker.tone}">{marker.code}</span>{marker.label}</li>
        {/each}
        <li><span class="period">2026-08</span>Period of a print older than the column's newest; daily policy rates only when stale</li>
      </ul>
    {:else if error}
      <p class="state">Country series unavailable: {error} <button type="button" class="btn is-small" on:click={() => loadMatrix()}>Retry</button></p>
    {:else}
      <p class="state">Loading official country series…</p>
    {/if}
  </article>

  {#if matrix && selectedIndicator}
    <div class="workspace-grid detail-grid">
      <div class="primary-column">
        <article class="panel is-flush chart-panel">
          <header class="panel-title">
            <span>{selectedIndicator.label}</span>
            <span class="header-meta">
              {selectedIndicator.frequency_label} · {selectedIndicator.unit === "pct_gdp" ? "% of GDP" : "percent"}{#if selectedIndicator.block === "weo"} · dashed = IMF projection{/if}{#if historyLoading} · Loading…{/if}
            </span>
          </header>
          {#if historyError}
            <p class="state">History unavailable: {historyError}</p>
          {:else if historyMatches && chartSeries.length}
            <TimeSeriesChart series={chartSeries} height={260} showLegend />
          {:else}
            <p class="state chart-state">{historyLoading || !history ? "Loading…" : "No history for the charted economies"}</p>
          {/if}
        </article>

        <article class="panel rank-panel">
          <header class="panel-title">
            <span>Ranked in basket</span>
            <span class="header-meta">{bars.length} ranked{#if selectedStats?.excluded_country_ids.length} · {selectedStats.excluded_country_ids.length} shown, not ranked{/if}</span>
          </header>
          <BarRankChart items={bars} emptyMessage="Fewer than three comparable readings" formatValue={(value) => formatIndicatorValue(value, selectedIndicator)} />
        </article>
      </div>

      <div class="support-column">
        <article class="panel">
          <header class="panel-title">
            <span>{selectedIndicator.short_label} · {baseLabel}</span>
            {#if selectedIndicator.reference_period}<span class="header-meta">{selectedIndicator.reference_period}{selectedIndicator.is_projection ? " projection" : ""}</span>{/if}
          </header>
          <div class="stats">
            <div class="stat"><span>Median</span><strong>{formatIndicatorValue(selectedStats?.median, selectedIndicator)}</strong></div>
            <div class="stat">
              <span>Range</span>
              <strong>{formatIndicatorValue(selectedStats?.minimum, selectedIndicator)} – {formatIndicatorValue(selectedStats?.maximum, selectedIndicator)}</strong>
            </div>
            <div class="stat"><span>Base rank</span><strong class:absent={!selectedStats?.base_rank}>{selectedStats?.base_rank ? `${selectedStats.base_rank} of ${selectedStats.count}` : "N/A"}</strong></div>
            <div class="stat"><span>Base vs median</span><strong class:absent={selectedStats?.base_gap_to_median == null}>{formatGap(selectedStats?.base_gap_to_median)}</strong></div>
            <div class="stat">
              <span>Base z-score</span>
              <strong class:absent={selectedStats?.base_zscore == null}>{selectedStats?.base_zscore == null ? "N/A" : selectedStats.base_zscore.toFixed(2)}</strong>
            </div>
          </div>
          {#if selectedStats?.summary}<p class="summary">{selectedStats.summary}</p>{/if}
          {#if notes.length}
            <ul class="notes" aria-label="Column notes">
              {#each notes as note}
                <li class={note.tone}><strong>{note.countryLabel}</strong> {note.note}</li>
              {/each}
            </ul>
          {/if}
        </article>

        <article class="panel is-flush sources-panel">
          <header class="panel-title"><span>Sources</span><span class="header-meta">{shortVintage(matrix.weo_vintage) ?? "WEO edition unknown"}</span></header>
          <table class="data-table sources">
            <tbody>
              {#each matrix.providers as provider}
                <tr>
                  <td><strong>{provider.label}</strong><span class="meta">{provider.dataset}</span></td>
                  <td class="num"><ProvenanceBadge data={providerBadge(provider)} variant="dot" label={provider.freshness} /></td>
                </tr>
              {/each}
            </tbody>
          </table>
        </article>

        <article class="panel">
          <details>
            <summary>Methodology and caveats</summary>
            <p class="summary"><strong>{selectedIndicator.label}.</strong> {selectedIndicator.methodology}</p>
            <ul class="caveats">
              {#each matrix.caveats as caveat}
                <li>{caveat}</li>
              {/each}
            </ul>
          </details>
        </article>
      </div>
    </div>
  {/if}
</div>

<style>
  .country-compare {
    display: grid;
    gap: var(--space-4);
    min-width: 0;
  }

  .controls-panel {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-4) var(--space-5);
    padding: var(--space-4) var(--space-5);
  }

  .control {
    display: inline-flex;
    align-items: center;
    gap: var(--space-3);
  }

  .control > span {
    color: var(--text-2);
    font-family: var(--font-label);
    font-size: var(--text-xs);
    font-weight: 500;
    text-transform: var(--label-case);
  }

  .controls-end {
    display: inline-flex;
    align-items: center;
    gap: var(--space-3);
    margin-left: auto;
  }

  .matrix-panel {
    min-width: 0;
  }

  /* Solo desplaza: la hoja contiene la tabla. */
  .table-scroll {
    overflow-x: auto;
  }

  .matrix th.num,
  .matrix td.num {
    min-width: 4.4rem;
  }

  .group-row th {
    padding-top: var(--space-2);
    padding-bottom: 0;
    color: var(--text-1);
  }

  .group-row .group {
    text-align: left;
  }

  /* Regla estructural entre los dos bloques: separa "últimas lecturas" del año común del WEO. */
  .weo-start {
    border-left: 1px solid var(--divider);
  }

  .col-btn {
    display: inline-flex;
    align-items: baseline;
    gap: var(--space-2);
    padding: 0;
    border: 0;
    background: transparent;
    color: inherit;
    font: inherit;
    cursor: pointer;
  }

  .col-btn:hover {
    color: var(--text-0);
  }

  .col-btn:focus-visible,
  .row-toggle:focus-visible,
  .row-remove:focus-visible {
    outline: 1px solid var(--accent);
    outline-offset: 1px;
    border-radius: var(--radius-sm);
  }

  .col-btn .unit {
    color: var(--text-2);
    font-weight: 400;
  }

  .sort-mark {
    font-size: var(--text-2xs);
    color: var(--accent);
  }

  th.selected-col .col-btn {
    color: var(--text-0);
    font-weight: 600;
  }

  /* Columna cuyo detalle se muestra debajo: subrayado de acento en su cabecera. */
  th.selected-col {
    border-bottom: 2px solid var(--accent);
  }

  .economy {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    text-align: left;
    font-weight: 400;
  }

  .row-toggle {
    display: inline-flex;
    align-items: center;
    gap: var(--space-3);
    padding: 0;
    border: 0;
    background: transparent;
    color: var(--text-0);
    font-family: var(--font-ui);
    font-size: var(--text-sm);
    cursor: pointer;
  }

  .row-toggle:disabled {
    cursor: default;
  }

  .row-toggle strong {
    font-weight: 500;
  }

  .base-row .row-toggle strong {
    font-weight: 600;
  }

  /* Muestra del color de la serie en el gráfico (marca que codifica datos). */
  .swatch {
    box-sizing: border-box;
    width: 8px;
    height: 8px;
    border-radius: var(--radius-sm);
    flex: none;
  }

  .swatch.off {
    background: transparent;
    border: 1px solid var(--panel-strong);
  }

  .row-remove {
    margin-left: auto;
    padding: 0 var(--space-2);
    border: 0;
    background: transparent;
    color: var(--text-2);
    font-family: var(--font-ui);
    font-size: var(--text-sm);
    line-height: 1;
    cursor: pointer;
    opacity: 0;
  }

  tr:hover .row-remove,
  .row-remove:focus-visible {
    opacity: 1;
  }

  .row-remove:hover {
    color: var(--text-0);
  }

  .cell {
    color: var(--heat-text);
  }

  .cell .value.unranked {
    color: var(--text-1);
  }

  .cell.missing {
    background: transparent;
  }

  .period {
    margin-right: var(--space-2);
    color: var(--text-2);
    font-family: var(--font-num);
    font-size: var(--text-2xs);
  }

  .period.lagging {
    color: var(--warning);
  }

  .marker {
    margin-right: var(--space-1);
    font-family: var(--font-num);
    font-size: var(--text-2xs);
    font-weight: 600;
  }

  .marker.warning {
    color: var(--warning);
  }

  .marker.muted {
    color: var(--text-2);
  }

  tfoot td,
  tfoot th {
    border-top: 1px solid var(--divider);
    color: var(--text-1);
  }

  .median-label {
    color: var(--text-2);
    font-family: var(--font-label);
    font-size: var(--text-xs);
    font-weight: 500;
  }

  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2) var(--space-5);
    margin: 0;
    padding: var(--space-3) var(--space-5) var(--space-4);
    list-style: none;
    color: var(--text-2);
    font-size: var(--text-2xs);
  }

  .legend li {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
  }

  /* La rampa codifica datos: es la escala del tinte de las celdas. */
  .tint-ramp {
    width: 36px;
    height: 8px;
    border-radius: var(--radius-sm);
    background: linear-gradient(
      90deg,
      color-mix(in srgb, var(--accent) 4%, transparent),
      color-mix(in srgb, var(--accent) 30%, transparent)
    );
  }

  .state {
    margin: 0;
    padding: var(--space-5);
    color: var(--text-1);
    font-size: var(--text-base);
  }

  .chart-state {
    min-height: 260px;
  }

  .detail-grid {
    min-width: 0;
  }

  .rank-panel :global(.chart) {
    max-height: 420px;
    overflow-y: auto;
  }

  .stats {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(7.5rem, 1fr));
    gap: var(--space-3) var(--space-5);
  }

  .summary,
  .notes,
  .caveats {
    margin: 0;
    color: var(--text-1);
    font-size: var(--text-sm);
    line-height: 1.45;
  }

  .notes,
  .caveats {
    display: grid;
    gap: var(--space-2);
    padding-left: var(--space-6);
  }

  .notes li.warning strong {
    color: var(--warning);
  }

  /* Los códigos de dataset del WEO forman una lista larga: se parten en la segunda línea para
     que la columna de estado no salga del panel. */
  .sources .meta {
    display: block;
    overflow-wrap: anywhere;
  }

  .sources td.num {
    width: 1%;
    white-space: nowrap;
  }

  details summary {
    color: var(--text-1);
    font-size: var(--text-title);
    font-weight: 600;
    cursor: pointer;
  }

  details[open] summary {
    margin-bottom: var(--space-3);
  }

  details[open] .summary {
    margin-bottom: var(--space-3);
  }
</style>
