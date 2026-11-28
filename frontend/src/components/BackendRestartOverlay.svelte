<script lang="ts">
  // Workstream 11: progreso y fallo del reinicio del backend. Cubre toda la app (también el
  // asistente de Setup) mientras el backend está parado, porque cualquier petición fallaría.
  // Si el backend no vuelve, dice qué pasó y dónde están los logs, y permite reintentar.
  import { tick } from "svelte";
  import {
    backendRestart,
    dismissBackendRestart,
    requestBackendRestart,
    restartInProgress,
    type BackendRestartState
  } from "../lib/backend-restart";

  // Inyectables para los arneses; por defecto, el reinicio real.
  export let onRetry: () => void = () => void requestBackendRestart();
  export let onDismiss: () => void = dismissBackendRestart;

  const TITLES: Record<Exclude<BackendRestartState["phase"], "idle">, string> = {
    restarting: "Restarting Gamma",
    checking: "Restarting Gamma",
    reloading: "Reloading Gamma",
    failed: "Gamma could not restart the backend"
  };

  const STEPS: Record<"restarting" | "checking" | "reloading", string> = {
    restarting: "Stopping the backend cleanly and starting it again with the saved settings. This usually takes a few seconds.",
    checking: "The backend is running again. Checking that it answers before reloading.",
    reloading: "The backend is ready. Reloading the app."
  };

  let panelEl: HTMLDivElement | null = null;
  let headingEl: HTMLHeadingElement | null = null;
  let lastPhase: BackendRestartState["phase"] = "idle";

  $: restart = $backendRestart;
  $: busy = restartInProgress(restart);
  // El foco va al título al abrirse y al pasar a fallo, para que un lector de pantalla lo anuncie.
  $: if (restart.phase !== lastPhase) {
    const opened = lastPhase === "idle" || restart.phase === "failed";
    lastPhase = restart.phase;
    if (opened && restart.phase !== "idle") void tick().then(() => headingEl?.focus());
  }

  function handleKeydown(event: KeyboardEvent) {
    // Mientras el backend está parado no hay nada detrás que usar: Escape solo cierra el fallo.
    if (event.key === "Escape" && restart.phase === "failed") {
      event.preventDefault();
      event.stopPropagation();
      onDismiss();
      return;
    }
    if (event.key !== "Tab") return;
    // El foco no sale del aviso: durante el reinicio se queda en el título.
    const items = Array.from(panelEl?.querySelectorAll<HTMLElement>("button:not([disabled])") ?? []);
    if (!items.length) {
      event.preventDefault();
      return;
    }
    const first = items[0];
    const last = items[items.length - 1];
    if (event.shiftKey && (document.activeElement === first || document.activeElement === headingEl)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }
</script>

{#if restart.phase !== "idle"}
  <div class="backdrop">
    <div
      class="panel"
      role={restart.phase === "failed" ? "alertdialog" : "dialog"}
      aria-modal="true"
      aria-labelledby="backend-restart-title"
      aria-describedby="backend-restart-detail"
      aria-busy={busy ? "true" : undefined}
      tabindex="-1"
      bind:this={panelEl}
      on:keydown={handleKeydown}
    >
      <h2 id="backend-restart-title" tabindex="-1" bind:this={headingEl}>{TITLES[restart.phase]}</h2>
      {#if restart.phase === "failed"}
        <div id="backend-restart-detail" class="detail">
          <p>The backend did not come back, so Gamma cannot load data until it runs again. What happened:</p>
          <pre class="error">{restart.error ?? "No detail was reported."}</pre>
          {#if restart.logDir}
            <p>
              Logs: <span class="mono path">{restart.logDir}</span>
              <span class="hint">(backend-stderr.log, backend-failure.txt and shell-restart-failure.txt)</span>
            </p>
          {/if}
          <p class="hint">Try again, or close Gamma and open it again. Report a problem needs the backend running.</p>
        </div>
        <div class="actions">
          <button type="button" class="btn is-ghost" on:click={onDismiss}>Close</button>
          <button type="button" class="btn is-primary" on:click={onRetry}>Try again</button>
        </div>
      {:else}
        <p id="backend-restart-detail" class="detail" role="status">{STEPS[restart.phase]}</p>
      {/if}
    </div>
  </div>
{/if}

<style>
  .backdrop {
    position: fixed;
    inset: 0;
    /* Por encima del asistente de Setup y los diálogos (100), por debajo de los tooltips (200). */
    z-index: 150;
    display: grid;
    place-items: center;
    padding: var(--space-6);
    background: var(--scrim);
  }

  /* Superficie de overlay: el único caso en que el modelo de planos admite sombra. */
  .panel {
    width: min(40rem, 100%);
    max-height: calc(100vh - 2 * var(--space-6));
    display: grid;
    gap: var(--space-5);
    padding: var(--space-6);
    overflow: auto;
    border: 1px solid var(--panel-border);
    border-radius: var(--overlay-radius);
    background: var(--surface-0);
    box-shadow: var(--overlay-shadow);
    color: var(--text-1);
    font-family: var(--font-ui);
    font-size: var(--text-base);
    line-height: var(--leading-normal);
    outline: none;
  }

  h2 {
    margin: 0;
    color: var(--text-0);
    font-family: var(--font-ui);
    font-size: var(--text-lg);
    line-height: var(--leading-tight);
    outline: none;
  }

  p {
    margin: 0;
  }

  .detail {
    display: grid;
    gap: var(--space-4);
  }

  .error {
    max-height: 14rem;
    margin: 0;
    padding: var(--space-4) var(--space-5);
    overflow: auto;
    border-radius: var(--panel-radius);
    background: var(--warning-soft);
    color: var(--warning);
    font-family: var(--font-num);
    font-size: var(--text-xs);
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }

  .mono {
    font-family: var(--font-num);
  }

  .path {
    word-break: break-all;
  }

  .hint {
    color: var(--text-2);
    font-size: var(--text-sm);
  }

  .actions {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: var(--space-4);
  }

  .actions .btn {
    font-family: var(--font-ui);
    font-size: var(--text-sm);
  }

  @media (max-width: 640px) {
    .backdrop {
      padding: var(--space-4);
    }

    .panel {
      max-height: calc(100vh - 2 * var(--space-4));
      padding: var(--space-5);
    }
  }
</style>
