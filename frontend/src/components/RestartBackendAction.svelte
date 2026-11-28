<script lang="ts">
  // Workstream 11: «Restart now» donde un cambio solo se aplica al reiniciar (claves guardadas,
  // cambio demo/live). En la app de escritorio pide el reinicio al shell; el progreso y los
  // fallos los muestra BackendRestartOverlay. En un navegador lo dice y no muestra el botón.
  import {
    backendRestart,
    desktopRestartAvailable,
    MANUAL_RESTART_MESSAGE,
    requestBackendRestart,
    restartInProgress
  } from "../lib/backend-restart";

  // Inyectables para los tests y los arneses; por defecto, el shell real.
  export let available: boolean = desktopRestartAvailable();
  export let onRestart: () => void = () => void requestBackendRestart();
  // Frase opcional tras la explicación (p. ej. qué pasa con el asistente al recargar).
  export let hint = "";

  $: busy = restartInProgress($backendRestart);
</script>

{#if available}
  <div class="restart-action">
    <button type="button" class="btn" disabled={busy} on:click={onRestart}>
      {busy ? "Restarting…" : "Restart now"}
    </button>
    <span class="note">
      Stops the backend, starts it again with the saved settings and reloads Gamma.{hint ? ` ${hint}` : ""}
    </span>
  </div>
{:else}
  <p class="note manual">{MANUAL_RESTART_MESSAGE}</p>
{/if}

<style>
  .restart-action {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-3) var(--space-4);
  }

  .restart-action .btn {
    flex-shrink: 0;
    font-family: var(--font-ui);
    font-size: var(--text-sm);
  }

  .note {
    margin: 0;
    color: var(--text-2);
    font-family: var(--font-ui);
    font-size: var(--text-sm);
    line-height: var(--leading-normal);
  }

  .restart-action .note {
    flex: 1 1 16rem;
  }
</style>
