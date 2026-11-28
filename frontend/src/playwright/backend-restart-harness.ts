import "../lib/theme/tokens.css";
import { mount } from "svelte";
import BackendRestartHarness from "./backend-restart-harness.svelte";

// Arnés de «Restart now» (Workstream 11). Simula el shell Tauri antes de montar:
// @tauri-apps/api/core llama a window.__TAURI_INTERNALS__.invoke, así que el componente usa la
// ruta real de escritorio. sessionStorage cuenta las cargas (para ver la recarga) y las llamadas.
const view = new URLSearchParams(window.location.search).get("view") ?? "desktop";
const LOADS_KEY = "backend-restart-harness-loads";
const CALLS_KEY = "backend-restart-harness-calls";
const loads = Number(sessionStorage.getItem(LOADS_KEY) ?? "0") + 1;
sessionStorage.setItem(LOADS_KEY, String(loads));

function recordCall(command: string) {
  const calls = JSON.parse(sessionStorage.getItem(CALLS_KEY) ?? "[]") as string[];
  calls.push(command);
  sessionStorage.setItem(CALLS_KEY, JSON.stringify(calls));
  document.querySelector('[data-testid="calls"]')!.textContent = calls.join("\n");
}

if (view !== "browser") {
  window.__TAURI_INTERNALS__ = {
    invoke: async (command: string) => {
      recordCall(command);
      // El shell real tarda unos segundos (parada ordenada y /health).
      await new Promise((resolve) => setTimeout(resolve, 400));
      if (view === "desktop-fail") {
        throw {
          message:
            "Backend exited early with status exit code: 1.\n\nFailure report: C:/Gamma/runtime/logs/backend-failure.txt\n" +
            "stderr tail:\nRuntimeError: sample failure",
          logDir: "C:/Gamma/runtime/logs"
        };
      }
      return { apiBase: "http://127.0.0.1:8000", logDir: "C:/Gamma/runtime/logs", previousBackend: "graceful" };
    }
  };
}

mount(BackendRestartHarness, {
  target: document.getElementById("app")!,
  props: {
    loads,
    calls: (JSON.parse(sessionStorage.getItem(CALLS_KEY) ?? "[]") as string[]).join("\n")
  }
});
