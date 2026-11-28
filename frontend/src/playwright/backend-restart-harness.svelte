<script lang="ts">
  // Arnés de «Restart now» (Workstream 11): el paso de claves del asistente con una clave
  // guardada sin cargar y el aviso global de reinicio, como en App.svelte.
  import BackendRestartOverlay from "../components/BackendRestartOverlay.svelte";
  import SetupWizard from "../components/SetupWizard.svelte";
  import { setupReportFixture } from "../lib/setup-wizard.fixture";

  export let loads = 1;
  export let calls = "";

  const base = setupReportFixture();
  const report = setupReportFixture({ providers: [{ ...base.providers[0], configured: true, pending_restart: true }] });
</script>

<SetupWizard
  {report}
  initialStep="sources"
  onClose={() => {}}
  onSkip={async () => true}
  onFinish={async () => ({ ok: true, lines: [], error: null, currencyChanged: false, restartRequired: false })}
  onTestConnection={async () => {}}
  onRetry={() => {}}
/>
<BackendRestartOverlay />

<span data-testid="loads">{loads}</span>
<pre data-testid="calls">{calls}</pre>
