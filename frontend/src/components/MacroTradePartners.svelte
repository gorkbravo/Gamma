<script lang="ts">
  /* Macro › Trade Partners V2: red de comercio de bienes de una economía (FMI IMTS, 12 meses),
     con banderas, cintas exportación/importación, tooltip por relación, panel de la relación
     fijada, tabla de socios y fuentes. Solo lectura: no hay ninguna acción de mercado. */
  import { onMount } from "svelte";
  import Flag from "./Flag.svelte";
  import ProvenanceBadge from "./ProvenanceBadge.svelte";
  import Sparkline from "./Sparkline.svelte";
  import { getJson } from "../lib/api/client";
  import type { MacroContextState, MacroTradeNetwork, MacroTradePartnerLink } from "../lib/api/types";
  import {
    DEFAULT_PARTNER_COUNT,
    NETWORK_GEOMETRY,
    PARTNER_COUNT_OPTIONS,
    REGION_REPORTER,
    flowLines,
    formatBalance,
    formatChange,
    formatShare,
    formatUsdBn,
    hhiBand,
    mirrorLines,
    monthLabel,
    monthlyTotals,
    networkBadge,
    networkLayout,
    pairLabel,
    recallTradePartnersSession,
    relationshipSummary,
    rememberTradePartnersSession,
    shortName,
    toneFor,
  } from "../lib/view-models/trade-partners";

  export let region: MacroContextState["region"] = "US";
  /** Red ya cargada (tests, render en servidor); sin ella se pide al montar. */
  export let initialNetwork: MacroTradeNetwork | null = null;

  // Se piden siempre 20 socios: cambiar entre 8/12/16/20 no vuelve a llamar al backend.
  const FETCH_PARTNERS = 20;
  const TIP_OFFSET = 16;
  const { width: VIEW_W, height: VIEW_H, ring: RING, hubRadius: HUB } = NETWORK_GEOMETRY;

  const session = recallTradePartnersSession(region);
  let network: MacroTradeNetwork | null = initialNetwork;
  let reporterId: string = session?.reporterId ?? initialNetwork?.reporter.reporter_id ?? REGION_REPORTER[region] ?? "US";
  let partnerCount: number = session?.partnerCount ?? DEFAULT_PARTNER_COUNT;
  let pinnedCode: string | null = session?.pinnedCode ?? null;
  let hoverCode: string | null = null;
  let tip: { code: string; x: number; y: number } | null = null;
  let tipWidth = 0;
  let tipHeight = 0;
  let viewportWidth = 1280;
  let viewportHeight = 800;
  let loading = false;
  let error = "";
  let seq = 0;
  let lastRegion = region;

  $: partners = network?.partners.slice(0, partnerCount) ?? [];
  $: nodes = networkLayout(partners);
  $: reporter = network?.reporter ?? null;
  $: pinned = partners.find((partner) => partner.partner_code === pinnedCode) ?? partners[0] ?? null;
  $: tipPartner = tip ? partners.find((partner) => partner.partner_code === tip?.code) ?? null : null;
  $: tipFlow = tipPartner ? flowLines(tipPartner.history, 216, 38) : null;
  // Líneas del tooltip compuestas aquí: Svelte recorta el espacio inicial de un bloque {#if}.
  $: tipShareLine = tipPartner && network ? shareLine(network, tipPartner) : "";
  $: tipContext = tipPartner ? tipPartner.context.filter((item) => item.value !== null).slice(0, 4) : [];
  $: tipMirror = tipPartner && network ? mirrorSentence(network, tipPartner) : null;
  $: tipSource = tipPartner && network ? sourceLine(network, tipPartner) : "";
  $: pinnedFlow = pinned ? flowLines(pinned.history, 320, 96, 3) : null;
  $: totals = network?.totals ?? null;
  $: badge = network ? networkBadge(network) : null;
  $: unavailable = network?.providers.filter((provider) => provider.freshness === "unavailable").length ?? 0;
  $: tipLeft = tip ? placeTip(tip.x, tipWidth, viewportWidth) : 0;
  $: tipTop = tip ? Math.max(8, Math.min(tip.y + TIP_OFFSET, viewportHeight - tipHeight - 8)) : 0;
  $: rememberTradePartnersSession({ region, reporterId, partnerCount, pinnedCode });
  $: if (region !== lastRegion) followRegion(region);

  onMount(() => {
    if (!network || network.reporter.reporter_id !== reporterId) void load();
  });

  async function load(forceRefresh = false) {
    const current = ++seq;
    loading = true;
    error = "";
    const params = new URLSearchParams({ reporter: reporterId, partners: String(FETCH_PARTNERS), force_refresh: String(forceRefresh) });
    try {
      const next = await getJson<MacroTradeNetwork>(`/macro/trade-partners?${params.toString()}`);
      if (current !== seq) return;
      network = next;
      if (pinnedCode && !next.partners.some((partner) => partner.partner_code === pinnedCode)) pinnedCode = null;
    } catch (caught) {
      if (current !== seq) return;
      error = caught instanceof Error ? caught.message : "Trade partner request failed.";
    } finally {
      if (current === seq) loading = false;
    }
  }

  function followRegion(next: MacroContextState["region"]) {
    lastRegion = next;
    const target = REGION_REPORTER[next] ?? "US";
    if (target === reporterId) return;
    reporterId = target;
    pinnedCode = null;
    void load();
  }

  function setReporter(event: Event) {
    const next = (event.currentTarget as HTMLSelectElement).value;
    if (!next || next === reporterId) return;
    reporterId = next;
    pinnedCode = null;
    tip = null;
    void load();
  }

  function placeTip(x: number, width: number, viewport: number): number {
    const right = x + TIP_OFFSET;
    if (right + width + 8 <= viewport) return right;
    return Math.max(8, x - TIP_OFFSET - width);
  }

  function showTip(code: string, event: PointerEvent) {
    hoverCode = code;
    tip = { code, x: event.clientX, y: event.clientY };
  }

  function focusTip(code: string, event: FocusEvent) {
    const box = (event.currentTarget as Element).getBoundingClientRect();
    hoverCode = code;
    tip = { code, x: box.right, y: box.top };
  }

  function clearTip() {
    hoverCode = null;
    tip = null;
  }

  function pin(code: string) {
    pinnedCode = code;
  }

  function onNodeKey(code: string, event: KeyboardEvent) {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      pin(code);
    } else if (event.key === "Escape") {
      clearTip();
    }
  }

  function shareLine(current: MacroTradeNetwork, partner: MacroTradePartnerLink): string {
    const parts = [`${formatShare(partner.share_of_total)} of ${current.reporter.label} goods trade`];
    if (partner.share_of_gdp !== null) parts.push(`${formatShare(partner.share_of_gdp, 2)} of its GDP`);
    return parts.join(" · ");
  }

  function mirrorSentence(current: MacroTradeNetwork, partner: MacroTradePartnerLink): string | null {
    const reported = partner.mirror?.partner_reported_exports;
    if (reported === null || reported === undefined) return null;
    const gap = formatChange(partner.mirror?.imports_gap);
    const base = `${partner.partner_name} reports ${formatUsdBn(reported)} of exports to ${current.reporter.label}; ${current.reporter.label} reports ${formatUsdBn(partner.imports)} of imports`;
    return gap ? `${base} (${gap})` : base;
  }

  function sourceLine(current: MacroTradeNetwork, partner: MacroTradePartnerLink): string {
    const parts = ["IMF IMTS", current.window_label];
    if (partner.months_covered < 12) parts.push(`${partner.months_covered} of 12 months`);
    return parts.join(" · ");
  }

  function isDim(code: string, active: string | null): boolean {
    return active !== null && active !== code;
  }

  function partnerFlag(partner: MacroTradePartnerLink): string {
    return partner.flag_code ?? partner.partner_code;
  }
</script>

<svelte:window
  bind:innerWidth={viewportWidth}
  bind:innerHeight={viewportHeight}
  on:scroll={() => (tip = null)}
/>

<div class="trade-partners">
  <article class="panel controls-panel" aria-label="Trade Partners controls">
    <label class="control">
      <span>Reporter</span>
      {#if reporter}<Flag code={reporter.flag_code} size={14} />{/if}
      <select class="form-control is-small" value={reporterId} disabled={loading && !network} on:change={setReporter}>
        {#each network?.reporters ?? [] as option}
          <option value={option.reporter_id}>{option.label}</option>
        {:else}
          <option value={reporterId}>{reporterId}</option>
        {/each}
      </select>
    </label>
    <div class="control">
      <span id="partner-count-label">Partners</span>
      <div class="segmented" role="group" aria-labelledby="partner-count-label">
        {#each PARTNER_COUNT_OPTIONS as option}
          <button type="button" aria-pressed={partnerCount === option} on:click={() => (partnerCount = option)}>{option}</button>
        {/each}
      </div>
    </div>
    {#if network?.window_label}<span class="window">{network.window_label}</span>{/if}
    <div class="controls-end">
      {#if loading && network}<span class="tag accent">Refreshing</span>{/if}
      {#if unavailable}<span class="tag warning">{unavailable} {unavailable === 1 ? "source" : "sources"} unavailable</span>{/if}
      {#if badge}<ProvenanceBadge data={badge} />{/if}
      <button type="button" class="btn is-small is-ghost" disabled={loading} on:click={() => load(true)}>Refresh</button>
    </div>
  </article>

  {#if network && totals && partners.length}
    <article class="panel kpi-panel" aria-label={`${network.reporter.label} goods trade totals`}>
      <div class="stats">
        <div class="stat">
          <span>Total goods trade</span>
          <strong>{formatUsdBn(totals.total)}</strong>
          {#if formatChange(totals.total_yoy)}<small class={toneFor(totals.total_yoy)}>{formatChange(totals.total_yoy)} y/y</small>{/if}
        </div>
        <div class="stat">
          <span>Exports</span>
          <strong>{formatUsdBn(totals.exports)}</strong>
          {#if formatChange(totals.exports_yoy)}<small class={toneFor(totals.exports_yoy)}>{formatChange(totals.exports_yoy)} y/y</small>{/if}
        </div>
        <div class="stat">
          <span>Imports</span>
          <strong>{formatUsdBn(totals.imports)}</strong>
          {#if formatChange(totals.imports_yoy)}<small class={toneFor(totals.imports_yoy)}>{formatChange(totals.imports_yoy)} y/y</small>{/if}
        </div>
        <div class="stat">
          <span>Balance</span>
          <strong class={toneFor(totals.balance)}>{formatBalance(totals.balance)}</strong>
        </div>
        <div class="stat">
          <span>Trade / GDP</span>
          <strong class:absent={totals.trade_to_gdp === null}>{formatShare(totals.trade_to_gdp)}</strong>
          {#if totals.gdp_year}<small>GDP {totals.gdp_year}{totals.gdp_status === "projection" ? " IMF proj." : ""}</small>{/if}
        </div>
        <div class="stat">
          <span>Top 5 share</span>
          <strong>{formatShare(totals.top5_share)}</strong>
          <small>of {totals.partner_count} partners</small>
        </div>
        <div class="stat">
          <span>Concentration</span>
          <strong class:absent={totals.hhi === null}>{totals.hhi === null ? "N/A" : Math.round(totals.hhi).toLocaleString("en-US")}</strong>
          {#if hhiBand(totals.hhi)}<small>HHI · {hhiBand(totals.hhi)}</small>{/if}
        </div>
        {#if totals.history.length >= 2}
          <div class="stat">
            <span>Monthly trade</span>
            <strong class="spark"><Sparkline values={monthlyTotals(totals.history)} sessions={24} width={96} height={22} /></strong>
            <small>{monthLabel(totals.history[0].period)} – {monthLabel(totals.history.at(-1)?.period)}</small>
          </div>
        {/if}
      </div>
    </article>
  {/if}

  <div class="workspace-grid network-grid">
    <article class="panel is-flush network-panel">
      <header class="panel-title">
        <span>{reporter ? `${reporter.label} goods trade network` : "Goods trade network"}</span>
        <span class="header-meta legend" aria-label="Legend">
          <span class="key exports" aria-hidden="true"></span>Exports to partner
          <span class="key imports" aria-hidden="true"></span>Imports from partner
          <span class="legend-note">Width: total trade</span>
        </span>
      </header>
      {#if network && partners.length}
        <div class="network-scroll">
          <svg
            class="network"
            viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
            role="group"
            aria-label={`${network.reporter.label} top ${partners.length} goods trade partners, ${network.window_label}`}
            on:pointerleave={clearTip}
          >
            <circle class="ring" cx={VIEW_W / 2} cy={VIEW_H / 2} r={RING} />
            {#each nodes as node (node.code)}
              {@const dim = isDim(node.code, hoverCode)}
              {@const active = hoverCode === node.code || (hoverCode === null && pinned?.partner_code === node.code)}
              <g class="ribbon-group" class:is-dim={dim} class:is-active={active}>
                <path class="ribbon exports" d={node.exportPath} />
                <path class="ribbon imports" d={node.importPath} />
              </g>
            {/each}
            {#each nodes as node (node.code)}
              {@const dim = isDim(node.code, hoverCode)}
              <g
                class="link"
                class:is-dim={dim}
                class:is-pinned={pinned?.partner_code === node.code}
                role="button"
                tabindex="0"
                aria-pressed={pinned?.partner_code === node.code}
                aria-label={relationshipSummary(network, node.partner)}
                on:pointerenter={(event) => showTip(node.code, event)}
                on:pointermove={(event) => showTip(node.code, event)}
                on:pointerleave={clearTip}
                on:focus={(event) => focusTip(node.code, event)}
                on:blur={clearTip}
                on:click={() => pin(node.code)}
                on:keydown={(event) => onNodeKey(node.code, event)}
              >
                <path class="hit" d={node.exportPath} />
                <path class="hit" d={node.importPath} />
                <circle class="halo" cx={node.x} cy={node.y} r={node.r + 2.5} />
                <Flag code={partnerFlag(node.partner)} shape="round" size={node.r * 2} x={node.x - node.r} y={node.y - node.r} />
                <text class="node-label" x={node.labelX} y={node.labelY} text-anchor={node.anchor}>
                  <tspan class="node-name">{shortName(node.partner.partner_name)}</tspan>
                  <tspan class="node-value" x={node.labelX} dy="12">{formatUsdBn(node.partner.total)} · {formatShare(node.partner.share_of_total)}</tspan>
                </text>
              </g>
            {/each}
            <circle class="hub-halo" cx={VIEW_W / 2} cy={VIEW_H / 2} r={HUB + 3} />
            <Flag
              code={network.reporter.flag_code}
              label={network.reporter.label}
              decorative={false}
              shape="round"
              size={HUB * 2}
              x={VIEW_W / 2 - HUB}
              y={VIEW_H / 2 - HUB}
            />
          </svg>
        </div>
        <p class="network-foot">Hover a relationship for detail; click or press Enter to pin it.</p>
      {:else if error}
        <p class="state">Trade flows unavailable: {error} <button type="button" class="btn is-small" on:click={() => load()}>Retry</button></p>
      {:else if network && !partners.length}
        <p class="state">
          No official partner flows for {network.reporter.label}{network.warnings[0] ? `: ${network.warnings[0]}` : "."}
          <button type="button" class="btn is-small" disabled={loading} on:click={() => load(true)}>Retry</button>
        </p>
      {:else}
        <p class="state">Loading official trade flows…</p>
      {/if}
    </article>

    <article class="panel relation-panel" aria-live="polite">
      {#if network && pinned}
        <header class="panel-title">
          <span class="pair">
            <Flag code={network.reporter.flag_code} size={14} />
            <span>{network.reporter.label}</span>
            <span class="pair-dash" aria-hidden="true">–</span>
            <Flag code={partnerFlag(pinned)} size={14} />
            <span>{pinned.partner_name}</span>
          </span>
          <span class="header-meta">Rank {pinned.rank} · {formatShare(pinned.share_of_total)} of trade</span>
        </header>
        <div class="stats relation-stats">
          <div class="stat">
            <span>Exports</span>
            <strong>{formatUsdBn(pinned.exports)}</strong>
            {#if formatChange(pinned.exports_yoy)}<small class={toneFor(pinned.exports_yoy)}>{formatChange(pinned.exports_yoy)} y/y</small>{:else}<small>No y/y</small>{/if}
          </div>
          <div class="stat">
            <span>Imports</span>
            <strong>{formatUsdBn(pinned.imports)}</strong>
            {#if formatChange(pinned.imports_yoy)}<small class={toneFor(pinned.imports_yoy)}>{formatChange(pinned.imports_yoy)} y/y</small>{:else}<small>No y/y</small>{/if}
          </div>
          <div class="stat">
            <span>Total</span>
            <strong>{formatUsdBn(pinned.total)}</strong>
            {#if formatChange(pinned.total_yoy)}<small class={toneFor(pinned.total_yoy)}>{formatChange(pinned.total_yoy)} y/y</small>{:else}<small>No y/y</small>{/if}
          </div>
          <div class="stat">
            <span>Balance</span>
            <strong class={toneFor(pinned.balance)}>{formatBalance(pinned.balance)}</strong>
            <small>{(pinned.balance ?? 0) >= 0 ? "surplus" : "deficit"}</small>
          </div>
        </div>

        <div class="flow-chart">
          <div class="flow-head">
            <span class="flow-title">Monthly flows{pinnedFlow ? ` · peak ${formatUsdBn(pinnedFlow.max)}` : ""}</span>
            <span class="flow-keys"><span class="key exports" aria-hidden="true"></span>Exports<span class="key imports" aria-hidden="true"></span>Imports</span>
          </div>
          {#if pinnedFlow}
            <div class="flow-body">
              <svg viewBox="0 0 320 96" preserveAspectRatio="none" aria-hidden="true">
                <line class="baseline" x1="0" y1="95" x2="320" y2="95" />
                <polyline class="line exports" points={pinnedFlow.exports} />
                <polyline class="line imports" points={pinnedFlow.imports} />
              </svg>
            </div>
            <div class="flow-axis"><span>{monthLabel(pinnedFlow.first)}</span><span>{monthLabel(pinnedFlow.last)}</span></div>
          {:else}
            <p class="state">Too few months to chart</p>
          {/if}
        </div>

        <dl class="facts">
          <div><dt>Share of {network.reporter.label} goods trade</dt><dd>{formatShare(pinned.share_of_total)}</dd></div>
          <div><dt>Relative to {network.reporter.label} GDP</dt><dd class:absent={pinned.share_of_gdp === null}>{formatShare(pinned.share_of_gdp, 2)}</dd></div>
          <div><dt>Months in window</dt><dd class:warning={pinned.months_covered < 12}>{pinned.months_covered} of 12</dd></div>
        </dl>

        <section class="relation-section" aria-label="Mirror statistics">
          <h4>As reported by {pinned.partner_name}</h4>
          {#if mirrorLines(network, pinned).length}
            <table class="data-table is-compact mirror">
              <thead>
                <tr><th scope="col">Flow</th><th scope="col" class="num">Partner</th><th scope="col" class="num">{network.reporter.label}</th><th scope="col" class="num">Gap</th></tr>
              </thead>
              <tbody>
                {#each mirrorLines(network, pinned) as line}
                  <tr><td>{line.label}</td><td class="num">{line.partnerValue}</td><td class="num">{line.reporterValue}</td><td class="num">{line.gap ?? "N/A"}</td></tr>
                {/each}
              </tbody>
            </table>
          {:else}
            <p class="muted">{pinned.partner_name} does not report this relationship to the IMF.</p>
          {/if}
        </section>

        <section class="relation-section" aria-label="Partner macro context">
          <h4>{pinned.partner_name} macro context</h4>
          {#if pinned.context.length}
            <dl class="context">
              {#each pinned.context as item}
                <div title={item.note ?? undefined}>
                  <dt>{item.label}</dt>
                  <dd class:absent={item.value === null} class:warning={item.status === "lagging"}>{item.display}</dd>
                  {#if item.period}<small>{item.period}</small>{/if}
                </div>
              {/each}
            </dl>
          {:else}
            <p class="muted">Outside Country Compare coverage.</p>
          {/if}
        </section>
      {:else}
        <header class="panel-title"><span>Relationship</span></header>
        <p class="state">{loading ? "Loading…" : "No relationship selected"}</p>
      {/if}
    </article>
  </div>

  {#if network && partners.length}
    <article class="panel is-flush">
      <header class="panel-title">
        <span>Partners</span>
        <span class="header-meta">{network.window_label} · USD · goods</span>
      </header>
      <div class="table-scroll">
        <table class="data-table is-nowrap partners-table">
          <thead>
            <tr>
              <th scope="col" class="num">#</th>
              <th scope="col">Partner</th>
              <th scope="col" class="num">Exports</th>
              <th scope="col" class="num">Imports</th>
              <th scope="col" class="num">Total</th>
              <th scope="col" class="num">Balance</th>
              <th scope="col" class="num">Share</th>
              <th scope="col" class="num">Total y/y</th>
              <th scope="col" class="num">% of GDP</th>
              <th scope="col">24 months</th>
              <th scope="col" class="num" title="Partner-reported exports against the reporter's imports">Mirror gap</th>
            </tr>
          </thead>
          <tbody>
            {#each partners as partner (partner.partner_code)}
              <tr
                class:selected={pinned?.partner_code === partner.partner_code}
                on:pointerenter={() => (hoverCode = partner.partner_code)}
                on:pointerleave={() => (hoverCode = null)}
              >
                <td class="num rank">{partner.rank}</td>
                <td>
                  <button type="button" class="partner-btn" aria-pressed={pinned?.partner_code === partner.partner_code} on:click={() => pin(partner.partner_code)}>
                    <Flag code={partnerFlag(partner)} size={13} />
                    <strong>{partner.partner_name}</strong>
                    <span class="code">{partner.partner_code}</span>
                  </button>
                </td>
                <td class="num">{formatUsdBn(partner.exports)}</td>
                <td class="num">{formatUsdBn(partner.imports)}</td>
                <td class="num strong">{formatUsdBn(partner.total)}</td>
                <td class="num {toneFor(partner.balance)}">{formatBalance(partner.balance)}</td>
                <td class="num">{formatShare(partner.share_of_total)}</td>
                <td class="num {toneFor(partner.total_yoy)}">
                  {#if formatChange(partner.total_yoy)}{formatChange(partner.total_yoy)}{:else}<span class="absent" title={`${partner.months_covered} of 12 months`}>Partial</span>{/if}
                </td>
                <td class="num">{formatShare(partner.share_of_gdp, 2)}</td>
                <td class="spark-cell"><Sparkline values={monthlyTotals(partner.history)} sessions={24} width={72} height={16} /></td>
                <td class="num">{formatChange(partner.mirror?.imports_gap) ?? "N/A"}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    </article>
  {/if}

  {#if network}
    <article class="panel is-flush sources-panel">
      <header class="panel-title">
        <span>Sources and method</span>
        <span class="header-meta">{network.providers.length} datasets</span>
      </header>
      <div class="table-scroll">
        <table class="data-table sources">
          <thead>
            <tr><th scope="col">Source</th><th scope="col">Status</th><th scope="col" class="num">Retrieved</th></tr>
          </thead>
          <tbody>
            {#each network.providers as provider}
              <tr>
                <td>
                  <strong>{provider.label}</strong>
                  <span class="meta">{[provider.dataset, provider.vintage].filter(Boolean).join(" · ")}</span>
                  {#each provider.warnings as warning}<span class="meta warning">{warning}</span>{/each}
                </td>
                <td><span class="tag" class:warning={provider.freshness === "stale" || provider.freshness === "unavailable"} class:accent={provider.freshness === "live"}>{provider.freshness}</span></td>
                <td class="num">{provider.retrieved_at ? provider.retrieved_at.slice(0, 16).replace("T", " ") : "N/A"}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
      <div class="notes-grid">
        <section>
          <h4>Caveats</h4>
          <ul>{#each network.caveats as caveat}<li>{caveat}</li>{/each}</ul>
        </section>
        <section>
          <h4>Method</h4>
          <ul>{#each network.methodology as line}<li>{line}</li>{/each}</ul>
        </section>
      </div>
    </article>
  {/if}
</div>

{#if tip && tipPartner && network}
  <div
    class="trade-tip"
    role="tooltip"
    style:left={`${tipLeft}px`}
    style:top={`${tipTop}px`}
    bind:clientWidth={tipWidth}
    bind:clientHeight={tipHeight}
  >
    <div class="tip-head">
      <span class="tip-flags">
        <Flag code={network.reporter.flag_code} size={14} />
        <Flag code={partnerFlag(tipPartner)} size={14} />
      </span>
      <strong>{pairLabel(network, tipPartner)}</strong>
      <span class="tip-rank">#{tipPartner.rank}</span>
    </div>
    <div class="tip-grid">
      <span>Exports</span><strong>{formatUsdBn(tipPartner.exports)}</strong><em class={toneFor(tipPartner.exports_yoy)}>{formatChange(tipPartner.exports_yoy) ?? ""}</em>
      <span>Imports</span><strong>{formatUsdBn(tipPartner.imports)}</strong><em class={toneFor(tipPartner.imports_yoy)}>{formatChange(tipPartner.imports_yoy) ?? ""}</em>
      <span>Total</span><strong>{formatUsdBn(tipPartner.total)}</strong><em class={toneFor(tipPartner.total_yoy)}>{formatChange(tipPartner.total_yoy) ?? ""}</em>
      <span>Balance</span><strong class={toneFor(tipPartner.balance)}>{formatBalance(tipPartner.balance)}</strong><em></em>
    </div>
    <p class="tip-line">{tipShareLine}</p>
    {#if tipFlow}
      <svg class="tip-chart" viewBox="0 0 216 38" preserveAspectRatio="none" aria-hidden="true">
        <polyline class="line exports" points={tipFlow.exports} />
        <polyline class="line imports" points={tipFlow.imports} />
      </svg>
      <div class="tip-axis"><span>{monthLabel(tipFlow.first)}</span><span>Monthly, peak {formatUsdBn(tipFlow.max)}</span><span>{monthLabel(tipFlow.last)}</span></div>
    {/if}
    {#if tipContext.length}
      <div class="tip-context">
        <span class="tip-label">{tipPartner.partner_name}</span>
        {#each tipContext as item}<span>{item.label} <strong>{item.display}</strong></span>{/each}
      </div>
    {/if}
    {#if tipMirror}<p class="tip-line">{tipMirror}</p>{/if}
    <p class="tip-source">{tipSource}</p>
  </div>
{/if}

<style>
  .trade-partners {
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

  .window {
    color: var(--text-2);
    font-size: var(--text-xs);
  }

  .controls-end {
    display: inline-flex;
    align-items: center;
    gap: var(--space-3);
    margin-left: auto;
  }

  .kpi-panel {
    padding: var(--space-3) var(--space-5);
  }

  .stats {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2) var(--space-6);
  }

  /* El hueco lo da el gap: así una fila que salta de línea queda alineada a la izquierda. */
  .stats .stat {
    padding-inline: 0;
  }

  .stat small.positive,
  .tip-grid em.positive,
  td.positive,
  strong.positive {
    color: var(--positive);
  }

  .stat small.negative,
  .tip-grid em.negative,
  td.negative,
  strong.negative {
    color: var(--negative);
  }

  .stat .spark {
    display: flex;
    align-items: center;
    min-height: 1.4rem;
  }

  .absent {
    color: var(--text-2);
    font-weight: 500;
  }

  .network-grid {
    grid-template-columns: minmax(0, 1.55fr) minmax(21rem, 1fr);
  }

  @media (max-width: 1240px) {
    .network-grid {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  .legend {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    flex-wrap: wrap;
  }

  .legend-note {
    margin-left: var(--space-3);
  }

  .key {
    display: inline-block;
    width: 10px;
    height: 10px;
    border-radius: var(--radius-sm);
    margin-left: var(--space-2);
  }

  .key.exports {
    background: var(--cat-1);
  }

  .key.imports {
    background: var(--cat-3);
  }

  /* Solo desplaza: en ventanas estrechas el diagrama conserva un ancho legible. */
  .network-scroll {
    overflow-x: auto;
  }

  .network {
    display: block;
    width: 100%;
    min-width: 34rem;
    height: auto;
    max-height: 640px;
  }

  .ring {
    fill: none;
    stroke: var(--divider);
    stroke-dasharray: 2 4;
  }

  .ribbon {
    fill-opacity: 0.62;
    transition: fill-opacity var(--motion-fast), opacity var(--motion-fast);
  }

  .ribbon.exports {
    fill: var(--cat-1);
  }

  .ribbon.imports {
    fill: var(--cat-3);
  }

  .ribbon-group.is-active .ribbon {
    fill-opacity: 0.92;
  }

  .ribbon-group.is-dim .ribbon {
    opacity: 0.16;
  }

  .link {
    cursor: pointer;
    outline: none;
    transition: opacity var(--motion-fast);
  }

  .link.is-dim {
    opacity: 0.38;
  }

  /* Zona sensible: la cinta entera, aunque sea fina, invisible. */
  .hit {
    fill: transparent;
    stroke: transparent;
    stroke-width: 8px;
  }

  .halo {
    fill: var(--panel-bg);
    stroke: var(--panel-border);
    stroke-width: 1px;
  }

  .link.is-pinned .halo {
    stroke: var(--accent);
    stroke-width: 2px;
  }

  .link:focus-visible .halo {
    stroke: var(--focus-ring);
    stroke-width: 3px;
  }

  .hub-halo {
    fill: var(--panel-bg);
    stroke: var(--panel-strong);
    stroke-width: 1px;
  }

  .node-label {
    pointer-events: none;
  }

  .node-name {
    fill: var(--text-0);
    font-family: var(--font-ui);
    font-size: 11.5px;
    font-weight: 600;
  }

  .node-value {
    fill: var(--text-2);
    font-family: var(--font-num);
    font-size: 10.5px;
  }

  .network-foot {
    margin: 0;
    padding: 0 var(--space-5) var(--space-4);
    color: var(--text-2);
    font-size: var(--text-2xs);
  }

  .state {
    margin: 0;
    padding: var(--space-5);
    color: var(--text-2);
    font-size: var(--text-sm);
  }

  .relation-panel {
    display: grid;
    gap: var(--space-4);
    align-content: start;
  }

  .pair {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    min-width: 0;
  }

  .pair-dash {
    color: var(--text-2);
  }

  .flow-chart {
    display: grid;
    gap: var(--space-2);
  }

  .flow-head,
  .flow-axis,
  .tip-axis {
    display: flex;
    justify-content: space-between;
    gap: var(--space-3);
  }

  .flow-title,
  .relation-section h4,
  .notes-grid h4 {
    margin: 0;
    color: var(--text-2);
    font-family: var(--font-label);
    font-size: var(--text-xs);
    font-weight: 500;
    text-transform: var(--label-case);
  }

  .flow-keys {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    color: var(--text-2);
    font-size: var(--text-xs);
  }

  .flow-body svg {
    display: block;
    width: 100%;
    height: 96px;
  }

  .flow-axis,
  .tip-axis {
    color: var(--text-2);
    font-family: var(--font-num);
    font-size: var(--text-2xs);
  }

  .baseline {
    stroke: var(--panel-strong);
    stroke-width: 1px;
    vector-effect: non-scaling-stroke;
  }

  .line {
    fill: none;
    stroke-width: 1.5px;
    stroke-linejoin: round;
    vector-effect: non-scaling-stroke;
  }

  .line.exports {
    stroke: var(--cat-1);
  }

  .line.imports {
    stroke: var(--cat-3);
  }

  .facts {
    display: grid;
    gap: var(--space-1);
    margin: 0;
  }

  .facts div {
    display: flex;
    justify-content: space-between;
    gap: var(--space-4);
    padding: var(--space-1) 0;
    border-bottom: 1px solid var(--divider);
    font-size: var(--text-sm);
  }

  .facts dt {
    color: var(--text-1);
  }

  .facts dd {
    margin: 0;
    color: var(--text-0);
    font-family: var(--font-num);
  }

  .facts dd.warning,
  .context dd.warning {
    color: var(--warning);
  }

  .relation-section {
    display: grid;
    gap: var(--space-2);
  }

  .mirror td:first-child {
    white-space: normal;
  }

  .muted {
    margin: 0;
    color: var(--text-2);
    font-size: var(--text-sm);
  }

  .context {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(6.5rem, 1fr));
    gap: var(--space-3);
    margin: 0;
  }

  .context div {
    display: grid;
    gap: 0.05rem;
    padding: var(--space-2) var(--space-3);
    border-radius: var(--panel-radius);
    background: var(--tint);
  }

  .context dt {
    color: var(--text-2);
    font-size: var(--text-xs);
  }

  .context dd {
    margin: 0;
    color: var(--text-0);
    font-family: var(--font-num);
    font-size: var(--text-kpi);
    font-weight: 600;
  }

  .context small {
    color: var(--text-2);
    font-family: var(--font-num);
    font-size: var(--text-2xs);
  }

  .table-scroll {
    overflow-x: auto;
  }

  .partners-table .rank {
    width: 1%;
    color: var(--text-2);
  }

  .partners-table td.strong {
    color: var(--text-0);
    font-weight: 600;
  }

  .partner-btn {
    display: inline-flex;
    align-items: center;
    gap: var(--space-3);
    padding: 0;
    border: 0;
    background: none;
    color: inherit;
    font: inherit;
    cursor: pointer;
  }

  .partner-btn:focus-visible {
    outline: 2px solid var(--focus-ring);
    outline-offset: 2px;
  }

  .partner-btn .code {
    color: var(--text-2);
    font-size: var(--text-2xs);
  }

  .spark-cell {
    width: 1%;
  }

  .sources .meta {
    display: block;
    color: var(--text-2);
    font-size: var(--text-2xs);
    overflow-wrap: anywhere;
  }

  .sources .meta.warning {
    color: var(--warning);
  }

  .sources td.num {
    width: 1%;
    white-space: nowrap;
  }

  .notes-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(18rem, 1fr));
    gap: var(--space-4) var(--space-6);
    padding: var(--space-4) var(--space-5) var(--space-5);
  }

  .notes-grid ul {
    display: grid;
    gap: var(--space-2);
    margin: var(--space-2) 0 0;
    padding-left: var(--space-5);
    color: var(--text-1);
    font-size: var(--text-sm);
  }

  /* Tooltip de relación: mismo contrato que la burbuja compartida (overlay flotante). */
  .trade-tip {
    position: fixed;
    z-index: 200;
    display: grid;
    gap: var(--space-2);
    width: max-content;
    max-width: 19rem;
    padding: var(--space-3) var(--space-4);
    background: var(--surface-0);
    border: 1px solid var(--panel-border);
    border-radius: var(--overlay-radius);
    box-shadow: var(--overlay-shadow);
    color: var(--text-1);
    font-size: var(--text-xs);
    line-height: var(--leading-normal);
    pointer-events: none;
  }

  .tip-head {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    color: var(--text-0);
    font-size: var(--text-sm);
  }

  .tip-flags {
    display: inline-flex;
    gap: 3px;
  }

  .tip-rank {
    margin-left: auto;
    color: var(--text-2);
    font-family: var(--font-num);
  }

  .tip-grid {
    display: grid;
    grid-template-columns: auto auto auto;
    gap: 2px var(--space-4);
    align-items: baseline;
  }

  .tip-grid span {
    color: var(--text-2);
  }

  .tip-grid strong {
    color: var(--text-0);
    font-family: var(--font-num);
    font-size: var(--text-sm);
    text-align: right;
  }

  .tip-grid em {
    font-family: var(--font-num);
    font-style: normal;
    text-align: right;
  }

  .tip-line,
  .tip-context,
  .tip-source {
    margin: 0;
  }

  .tip-context {
    display: flex;
    flex-wrap: wrap;
    gap: 2px var(--space-3);
  }

  .tip-context strong {
    color: var(--text-0);
    font-family: var(--font-num);
  }

  .tip-label {
    color: var(--text-2);
  }

  .tip-chart {
    display: block;
    width: 100%;
    height: 38px;
  }

  .tip-source {
    color: var(--text-2);
    font-size: var(--text-2xs);
  }
</style>
