<script lang="ts">
  import type { CopilotDiagnostics, ProviderUsageResponse, SystemStatus, WorkspaceMode } from "../lib/api/types";
  import { getWorkspaceLabel } from "../lib/navigation";
  import {
    DATA_FIGURE_FONTS,
    DEFAULT_DATA_FIGURES_LABEL,
    dataFigureFont,
    setDataFigureFont,
    setThemePreference,
    themePreference,
    type DataFigureFont,
    type ThemePreference
  } from "../lib/stores/appearance";
  import type { RequestMetricSnapshot } from "../lib/request-metrics";
  import {
    buildProviderHealthView,
    buildProviderUsageView,
    providerUsageRowDetail
  } from "../lib/view-models/provider-usage";

  export let status: SystemStatus | null = null;
  export let providerUsage: ProviderUsageResponse | null = null;
  export let copilotDiagnostics: CopilotDiagnostics | null = null;
  export let requestMetrics: RequestMetricSnapshot | null = null;
  export let pollingState: { system: boolean; providerUsage: boolean; iv: boolean } = {
    system: false,
    providerUsage: false,
    iv: false
  };
  export let workspaceMode: WorkspaceMode = "portfolio";
  export let busy = false;
  export let settingsOpen = false;
  export let onToggleConnection: () => void;
  export let onBaseCurrencyChange: (currency: string) => void;
  export let onMarketDataModeChange: (mode: string) => void;
  export let onRefresh: () => void;
  export let onChangeView: () => void;
  export let onToggleSettings: () => void = () => {};
  export let onOpenKeyBindings: () => void = () => {};
  export let onOpenSetup: () => void = () => {};
  export let onOpenGuide: (section: "guide" | "privacy") => void = () => {};
  export let onReportProblem: () => void = () => {};

  const baseCurrencyOptions = ["USD", "EUR", "GBP", "CHF", "JPY", "CAD", "AUD"];
  let selectedBaseCurrency = status?.base_currency ?? "USD";
  let selectedMarketDataMode = status?.market_data_mode ?? "delayed";
  let workspaceLabel = getWorkspaceLabel("portfolio");
  let copiedDiagnosticId = "";

  $: if (status?.base_currency) {
    selectedBaseCurrency = status.base_currency;
  }

  $: if (status?.market_data_mode) {
    selectedMarketDataMode = status.market_data_mode;
  }

  $: workspaceLabel = getWorkspaceLabel(workspaceMode);

  // GUA-20260903-10: todas las filas (antes solo 4) y sin atribuir explícito; suman el total.
  $: usageView = buildProviderUsageView(providerUsage);
  $: healthView = buildProviderHealthView(providerUsage);

  function providerHealthTone(status: string) {
    if (status === "healthy") return "positive";
    if (status === "degraded" || status === "unavailable" || status === "needs_config") return "warning";
    return "neutral";
  }

  async function copyCopilotDiagnosticId() {
    const diagnosticId = copilotDiagnostics?.last_error?.diagnostic_id;
    if (!diagnosticId || !navigator.clipboard?.writeText) return;
    try {
      await navigator.clipboard.writeText(diagnosticId);
      copiedDiagnosticId = diagnosticId;
    } catch {
      copiedDiagnosticId = "";
    }
  }
</script>

<section class="rail">
  <div class="actions">
    <div
      class="conn-chip"
      title={status?.mock_mode
        ? "Demo mode: sample portfolio and synthetic prices. Public research sources stay live when reachable."
        : status?.connection.status_text ?? "Waiting for backend status"}
    >
      <span class="conn-dot" class:on={status?.connection.connected}></span>
      <span class="conn-label" class:mock={status?.mock_mode}>{status?.mock_mode ? "Demo" : "Live"}</span>
    </div>
    <button class="ghost" on:click={onChangeView}>Change View</button>
    <button class="accent" on:click={onRefresh} disabled={busy}>{busy ? "Refreshing…" : "Refresh"}</button>
    <div class="settings-menu">
      <button
        type="button"
        class="ghost settings-toggle"
        class:open={settingsOpen}
        on:click={onToggleSettings}
        aria-expanded={settingsOpen}
        aria-haspopup="dialog"
      >
        Settings
      </button>
      {#if settingsOpen}
      <div class="settings-popover">
        <div class="settings-section">
          <div class="settings-head">
            <span class="label">Connection</span>
            <strong class:positive={status?.connection.connected}>{status?.connection.status_text ?? "Status: Loading"}</strong>
          </div>
          <small>{status?.connection.active_account ?? "No active account"}</small>
          <button class="ghost wide" on:click={onToggleConnection} disabled={busy || !status?.connection.action_enabled}>
            {busy ? "Working…" : status?.connection.action_text ?? "Connect"}
          </button>
        </div>

        <div class="settings-section">
          <div class="settings-head">
            <span class="label">Frontend Requests</span>
            <strong>{requestMetrics?.totals.network_request ?? 0} network</strong>
          </div>
          <div class="row"><span>Cache / stale</span><strong>{requestMetrics?.totals.cache_hit ?? 0} / {requestMetrics?.totals.stale_hit ?? 0}</strong></div>
          <div class="row"><span>Coalesced / cancelled</span><strong>{requestMetrics?.totals.coalesced ?? 0} / {requestMetrics?.totals.cancelled ?? 0}</strong></div>
          <div class="row"><span>Slow / failed</span><strong>{requestMetrics?.totals.slow_request ?? 0} / {requestMetrics?.totals.network_error ?? 0}</strong></div>
          {#if requestMetrics?.startup}
            <div class="row"><span>Startup usable</span><strong>{requestMetrics.startup.durationMs.toFixed(0)} ms / {requestMetrics.startup.networkRequests} req</strong></div>
          {/if}
          <small>Polling: system {pollingState.system ? "active" : "paused"}; provider {pollingState.providerUsage ? "active" : "paused"}; Options {pollingState.iv ? "active" : "paused"}. Hidden windows pause adaptive pollers.</small>
        </div>

        <div class="settings-section">
          <div class="row">
            <span class="label">Workspace</span>
            <strong>{workspaceLabel}</strong>
          </div>
          <div class="row">
            <span class="label">Mode</span>
            <strong>{status?.mock_mode ? "Demo" : "Live"}</strong>
          </div>
          <small>Choose demo or live data, check providers and set your SEC identity.</small>
          <button class="ghost wide" type="button" on:click={onOpenSetup}>Run Setup</button>
        </div>

        <div class="settings-section">
          <span class="label">Help</span>
          <small>Workflows to try, what stays on this computer, and a problem report you send yourself.</small>
          <div class="help-actions">
            <button class="ghost" type="button" on:click={() => onOpenGuide("guide")}>Getting started</button>
            <button class="ghost" type="button" on:click={() => onOpenGuide("privacy")}>Privacy</button>
            <button class="ghost" type="button" on:click={onReportProblem}>Report a problem</button>
          </div>
        </div>

        <div class="settings-section">
          <div class="settings-head">
            <span class="label">Copilot Provider</span>
            <strong class:positive={copilotDiagnostics?.provider_state === "configured"}>
              {copilotDiagnostics?.provider_state?.replaceAll("_", " ") ?? "Loading"}
            </strong>
          </div>
          <div class="row">
            <span>Agent route</span>
            <strong>
              {copilotDiagnostics?.default_resolution.selected_profile ?? "—"}
              · {copilotDiagnostics?.default_resolution.model ?? "unavailable"}
            </strong>
          </div>
          <div class="row">
            <span>Operator path</span>
            <strong>{copilotDiagnostics?.operator_resolution.orchestration_path?.replaceAll("_", " ") ?? "—"}</strong>
          </div>
          <small>{copilotDiagnostics?.default_resolution.routing_reason ?? "Copilot routing diagnostics are loading."}</small>
          <small>{copilotDiagnostics?.local_storage ?? "Gamma local storage diagnostics are loading."}</small>
          <small>
            Provider storage:
            {copilotDiagnostics?.provider_storage.effective?.replaceAll("_", " ") ?? "unavailable"}.
            {copilotDiagnostics?.provider_storage.reason ?? ""}
          </small>
          {#if copilotDiagnostics?.last_error}
            <div class="copilot-error">
              <strong>{copilotDiagnostics.last_error.category.replaceAll("_", " ")}</strong>
              <small>{copilotDiagnostics.last_error.guidance}</small>
              <code>{copilotDiagnostics.last_error.diagnostic_id}</code>
              <button
                class="ghost wide"
                type="button"
                on:click={copyCopilotDiagnosticId}
                aria-label={`Copy diagnostic ID ${copilotDiagnostics.last_error.diagnostic_id}`}
              >
                {copiedDiagnosticId === copilotDiagnostics.last_error.diagnostic_id ? "Diagnostic ID copied" : "Copy diagnostic ID"}
              </button>
            </div>
          {/if}
        </div>

        <div class="settings-section field">
          <!-- Etiquetas asociadas: los selectores no tenían nombre accesible (GUA-20261105-12). -->
          <label class="label" for="status-rail-base-currency">Base Currency</label>
          <select
            id="status-rail-base-currency"
            bind:value={selectedBaseCurrency}
            disabled={busy}
            on:change={() => onBaseCurrencyChange(selectedBaseCurrency)}
          >
            {#each baseCurrencyOptions as option}
              <option value={option}>{option}</option>
            {/each}
          </select>
          <small>Changing base currency clears local portfolio history and recomputes analytics in the selected currency.</small>
          <small>When historical FX is unavailable, portfolio, research, and risk will show explicit spot-FX fallback warnings.</small>
        </div>

        <div class="settings-section field">
          <label class="label" for="status-rail-market-data">Market Data</label>
          <select
            id="status-rail-market-data"
            bind:value={selectedMarketDataMode}
            disabled={busy}
            on:change={() => onMarketDataModeChange(selectedMarketDataMode)}
          >
            <option value="delayed">Delayed</option>
            <option value="live">Live</option>
            <option value="auto">Auto</option>
          </select>
        </div>

        <div class="settings-section">
          <div class="settings-head">
            <span class="label">Provider Usage</span>
            <strong>{usageView.headline}</strong>
          </div>
          {#if usageView.rows.length}
            <div class="usage-list" aria-label="Provider calls by provider">
              {#each usageView.rows as row (row.providerId)}
                <div class="usage-row" class:unattributed={row.unattributed} title={row.endpoints.join(", ")}>
                  <strong>{row.label}</strong>
                  <span class:warning={row.failed > 0}>{row.calls}</span>
                  <small>{providerUsageRowDetail(row)}</small>
                </div>
              {/each}
              <div class="usage-row total">
                <strong>Total</strong>
                <span>{usageView.rowSum}</span>
                <small>
                  {usageView.failed ? `${usageView.failed} failed` : "No failed calls"}{usageView.windowNote
                    ? ` · ${usageView.windowNote}`
                    : ""}
                </small>
              </div>
            </div>
          {:else}
            <small>No provider calls recorded since backend startup.</small>
          {/if}
          {#if healthView.attention.length || healthView.summary}
            <div class="health-list">
              {#each healthView.attention as row (row.provider_id)}
                <div class="health-row" title={row.expected_when}>
                  <strong>{row.display_name}</strong>
                  <span class={providerHealthTone(row.health_status)}>{row.health_label}</span>
                  <small>{row.action_label ?? row.reason}</small>
                </div>
              {/each}
              {#if healthView.summary}
                <small>{healthView.attention.length ? "Others: " : "All providers: "}{healthView.summary}</small>
              {/if}
            </div>
          {/if}
        </div>

        <div class="settings-section field">
          <label class="label" for="status-rail-theme">Theme</label>
          <select
            id="status-rail-theme"
            value={$themePreference}
            on:change={(event) => setThemePreference(event.currentTarget.value as ThemePreference)}
          >
            <option value="system">System (Default)</option>
            <option value="light">Light</option>
            <option value="dark">Dark</option>
          </select>
          <small>System follows the operating system's light or dark setting.</small>
        </div>

        <div class="settings-section field">
          <label class="label" for="status-rail-data-figures">Data Figures</label>
          <select
            id="status-rail-data-figures"
            value={$dataFigureFont}
            on:change={(event) => setDataFigureFont(event.currentTarget.value as DataFigureFont)}
          >
            <option value="">{DEFAULT_DATA_FIGURES_LABEL}</option>
            {#each DATA_FIGURE_FONTS as font}
              <option value={font}>{font}</option>
            {/each}
          </select>
          <small>The typeface of figures in tables, stats and charts. Code keeps its own font.</small>
        </div>

        <div class="settings-section">
          <div class="settings-head">
            <span class="label">Navigation</span>
            <strong>Keyboard</strong>
          </div>
          <small>Open the dedicated key bindings window to review default and derived shortcuts.</small>
          <button class="ghost wide" type="button" on:click={onOpenKeyBindings}>Key Bindings</button>
        </div>
      </div>
      {/if}
    </div>
  </div>
</section>

<style>
  .rail {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    align-items: center;
    gap: var(--space-4);
    min-width: 0;
    width: 100%;
  }

  .label {
    display: block;
    color: var(--text-2);
    font-size: var(--text-xs);
    text-transform: var(--label-case);
    letter-spacing: 0;
  }

  strong {
    color: var(--text-0);
    font-size: var(--text-base);
    font-weight: 600;
  }

  small {
    display: block;
    margin-top: var(--space-1);
    color: var(--text-2);
    font-size: var(--text-xs);
  }

  .positive {
    color: var(--positive);
  }

  select,
  button,
  .settings-toggle {
    background: var(--tint);
    border: 1px solid transparent;
    border-radius: var(--radius-control);
    color: var(--text-0);
    padding: var(--space-2) var(--space-4);
    font: inherit;
    font-family: var(--font-ui);
    font-size: var(--text-sm);
    cursor: pointer;
    transition: border-color 120ms ease, background 120ms ease, color 120ms ease;
  }

  /* Buttons sit a step above the field tint, as .btn does. */
  button,
  .settings-toggle {
    background: var(--button-bg);
  }

  button:hover:not(:disabled) {
    border-color: color-mix(in srgb, var(--accent) 42%, var(--panel-strong));
  }

  .actions {
    display: flex;
    align-items: stretch;
    gap: var(--space-4);
    min-width: 0;
    flex-wrap: wrap;
    justify-content: flex-end;
  }

  .conn-chip {
    display: inline-flex;
    align-items: center;
    gap: var(--space-3);
    padding: 0 var(--space-4);
    white-space: nowrap;
  }

  .conn-dot {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: var(--text-2);
    flex-shrink: 0;
  }

  .conn-dot.on {
    background: var(--positive);
  }

  .conn-label {
    color: var(--text-2);
    font-family: var(--font-label);
    font-size: var(--text-xs);
    font-weight: 600;
    text-transform: var(--label-case);
    letter-spacing: 0;
  }

  .conn-label.mock {
    color: var(--warning);
  }

  .actions button,
  .settings-toggle {
    min-width: 5.8rem;
  }

  /* Secondary actions keep the tint: with no edge, a transparent ghost
     reads as plain text on the canvas. */
  .ghost {
    background: var(--tint);
  }

  .accent {
    border-color: color-mix(in srgb, var(--accent) 45%, transparent);
    background: var(--accent-soft);
    color: var(--accent);
  }

  .settings-menu {
    position: relative;
  }

  .settings-toggle.open {
    border-color: color-mix(in srgb, var(--accent) 50%, transparent);
    color: var(--accent);
  }

  .settings-toggle {
    display: flex;
    align-items: center;
    justify-content: center;
    list-style: none;
    user-select: none;
    text-align: center;
  }

  .settings-toggle::-webkit-details-marker {
    display: none;
  }

  .settings-popover {
    position: absolute;
    top: calc(100% + 0.45rem);
    right: 0;
    z-index: 20;
    width: min(21rem, calc(100vw - 2rem));
    display: grid;
    gap: var(--space-5);
    padding: var(--space-6);
    border: 1px solid var(--panel-border);
    border-radius: var(--overlay-radius);
    background: var(--popover-bg);
    box-shadow: var(--overlay-shadow);
  }

  .settings-section {
    display: grid;
    gap: var(--space-3);
  }

  .settings-section + .settings-section {
    border-top: 1px solid color-mix(in srgb, var(--rule-navy) 52%, transparent);
    padding-top: var(--space-5);
  }

  .settings-head,
  .row {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: var(--space-5);
  }

  .field {
    gap: var(--space-2);
  }

  .wide {
    width: 100%;
  }

  .help-actions {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-3);
  }

  .usage-list {
    display: grid;
    gap: var(--space-3);
    /* Con todos los proveedores visibles la lista se desplaza en lugar de alargar el menú. */
    max-height: 18rem;
    overflow-y: auto;
  }

  .usage-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: var(--space-2) var(--space-4);
    align-items: baseline;
    padding: var(--space-3) 0;
    border-top: 1px solid color-mix(in srgb, var(--rule-navy) 36%, transparent);
  }

  .usage-row:first-child {
    border-top: 0;
    padding-top: 0;
  }

  .usage-row strong {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .usage-row span {
    color: var(--text-1);
    font-size: var(--text-sm);
  }

  .usage-row small {
    grid-column: 1 / -1;
    margin-top: 0;
  }

  .usage-row span.warning,
  .usage-row.unattributed strong {
    color: var(--warning);
  }

  .usage-row.total {
    border-top-style: dashed;
  }

  .usage-row.total strong,
  .usage-row.total span {
    color: var(--text-1);
  }

  .health-list {
    display: grid;
    gap: var(--space-3);
    padding-top: var(--space-3);
    border-top: 1px dashed color-mix(in srgb, var(--rule-navy) 42%, transparent);
  }

  .health-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: var(--space-2) var(--space-4);
    align-items: baseline;
  }

  .health-row strong {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .health-row span {
    font-size: var(--text-xs);
    text-transform: var(--label-case);
    letter-spacing: 0;
  }

  .health-row small {
    grid-column: 1 / -1;
    margin-top: 0;
  }

  .health-row .positive {
    color: var(--positive);
  }

  .health-row .warning {
    color: var(--warning);
  }

  .health-row .neutral {
    color: var(--text-2);
  }

  .copilot-error {
    display: grid;
    gap: var(--space-2);
    padding: var(--space-3);
    border-left: 2px solid var(--warning);
    background: var(--warning-soft);
  }

  .copilot-error > strong {
    color: var(--warning);
    text-transform: capitalize;
  }

  .copilot-error code {
    padding: var(--space-2);
    background: var(--tint);
    color: var(--accent);
    font-size: var(--text-xs);
    overflow-wrap: anywhere;
    border-radius: var(--radius-control);
  }

  @media (max-width: 960px) {
    .rail,
    .actions {
      justify-content: stretch;
    }

    .actions {
      width: 100%;
    }

    .actions button,
    .settings-menu,
    .settings-toggle {
      width: 100%;
    }

    .settings-popover {
      left: 0;
      right: auto;
      width: 100%;
    }
  }
</style>
