import { get, writable } from "svelte/store";
import { getJson } from "./api/client";

// Workstream 11 (beta): reiniciar el backend desde la app tras guardar claves o cambiar entre
// demo y live. En la app de escritorio el shell Tauri para el backend de forma ordenada, lo
// vuelve a lanzar con el mismo puerto y token y responde cuando /health contesta; aquí se
// comprueba /system/status con el token de sesión y se recarga la página para leer el estado
// nuevo. En un navegador no hay shell: se dice que hay que reiniciar a mano, sin fingir.

/** Fases visibles del reinicio. */
export type BackendRestartPhase = "idle" | "restarting" | "checking" | "reloading" | "failed";

export interface BackendRestartState {
  phase: BackendRestartPhase;
  /** Qué falló, tal como lo cuenta el shell o la comprobación de /system/status. */
  error: string | null;
  /** Carpeta de logs del backend (logs/ en la carpeta de datos de la app), si se conoce. */
  logDir: string | null;
}

/** Respuesta del comando `restart_backend` del shell (frontend/src-tauri/src/main.rs). */
export interface DesktopRestartOutcome {
  apiBase: string;
  logDir: string;
  previousBackend: "graceful" | "forced" | "not-running";
}

export interface BackendRestartDependencies {
  tauriAvailable?: boolean;
  invokeCommand?: (command: string, args?: Record<string, unknown>) => Promise<unknown>;
  /** Una petición autenticada a /system/status; debe rechazar si el backend no responde bien. */
  checkStatus?: (signal: AbortSignal) => Promise<unknown>;
  reload?: () => void;
  sleep?: (ms: number) => Promise<void>;
  now?: () => number;
  statusTimeoutMs?: number;
  statusAttemptMs?: number;
  statusIntervalMs?: number;
}

export const RESTART_COMMAND = "restart_backend";

export const MANUAL_RESTART_MESSAGE =
  "Only the Gamma desktop app can restart the backend from here. Stop the backend process yourself " +
  "(for example the uvicorn command), start it again, then reload this page.";

const STATUS_TIMEOUT_MS = 30_000;
const STATUS_ATTEMPT_MS = 5_000;
const STATUS_INTERVAL_MS = 500;
const GENERIC_FAILURE = "The backend restart failed.";

function idleState(): BackendRestartState {
  return { phase: "idle", error: null, logDir: null };
}

export const backendRestart = writable<BackendRestartState>(idleState());

/** True dentro de la app de escritorio (Tauri), la única que puede relanzar el backend. */
export function desktopRestartAvailable(tauriAvailable?: boolean): boolean {
  return tauriAvailable ?? (typeof window !== "undefined" && window.__TAURI_INTERNALS__ != null);
}

export function restartInProgress(state: BackendRestartState): boolean {
  return state.phase === "restarting" || state.phase === "checking" || state.phase === "reloading";
}

/**
 * El shell rechaza con `{ message, logDir }`; un shell antiguo o un fallo de IPC rechaza con un
 * texto o un Error. Siempre se devuelve un mensaje legible.
 */
export function describeRestartFailure(error: unknown): { message: string; logDir: string | null } {
  if (typeof error === "string") {
    return { message: error.trim() || GENERIC_FAILURE, logDir: null };
  }
  if (error && typeof error === "object") {
    const record = error as { message?: unknown; logDir?: unknown };
    const message = typeof record.message === "string" ? record.message.trim() : "";
    const logDir = typeof record.logDir === "string" && record.logDir.trim() ? record.logDir.trim() : null;
    return { message: message || GENERIC_FAILURE, logDir };
  }
  return { message: GENERIC_FAILURE, logDir: null };
}

async function resolveInvoke(dependencies: BackendRestartDependencies) {
  if (dependencies.invokeCommand) {
    return dependencies.invokeCommand;
  }
  const { invoke } = await import("@tauri-apps/api/core");
  return invoke;
}

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

async function waitForStatus(dependencies: BackendRestartDependencies): Promise<void> {
  const checkStatus =
    dependencies.checkStatus ?? ((signal: AbortSignal) => getJson<unknown>("/system/status", { signal }));
  const sleep = dependencies.sleep ?? ((ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms)));
  const now = dependencies.now ?? (() => Date.now());
  const timeoutMs = dependencies.statusTimeoutMs ?? STATUS_TIMEOUT_MS;
  const attemptMs = dependencies.statusAttemptMs ?? STATUS_ATTEMPT_MS;
  const intervalMs = dependencies.statusIntervalMs ?? STATUS_INTERVAL_MS;
  const deadline = now() + timeoutMs;
  for (;;) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), attemptMs);
    let lastError: string;
    try {
      await checkStatus(controller.signal);
      return;
    } catch (error) {
      lastError = controller.signal.aborted ? `no answer within ${Math.round(attemptMs / 1000)} s` : errorText(error);
    } finally {
      clearTimeout(timer);
    }
    if (now() >= deadline) {
      throw new Error(
        `The backend restarted but /system/status did not answer within ${Math.round(timeoutMs / 1000)} s. ` +
          `Last error: ${lastError}`
      );
    }
    await sleep(intervalMs);
  }
}

/**
 * Reinicia el backend y recarga la app. Un segundo clic mientras dura no lanza otro reinicio.
 * Devuelve el estado final (en caso de éxito, `reloading` justo antes de recargar).
 */
export async function requestBackendRestart(
  dependencies: BackendRestartDependencies = {}
): Promise<BackendRestartState> {
  const current = get(backendRestart);
  if (restartInProgress(current)) {
    return current;
  }
  const finish = (state: BackendRestartState) => {
    backendRestart.set(state);
    return state;
  };
  if (!desktopRestartAvailable(dependencies.tauriAvailable)) {
    return finish({ phase: "failed", error: MANUAL_RESTART_MESSAGE, logDir: null });
  }

  backendRestart.set({ phase: "restarting", error: null, logDir: null });
  let logDir: string | null = null;
  try {
    const invoke = await resolveInvoke(dependencies);
    const outcome = (await invoke(RESTART_COMMAND)) as Partial<DesktopRestartOutcome> | null;
    logDir = typeof outcome?.logDir === "string" ? outcome.logDir : null;
    if (outcome?.previousBackend === "forced") {
      console.warn("[Gamma restart] The previous backend did not stop in time and was ended by force.");
    }
  } catch (error) {
    const failure = describeRestartFailure(error);
    return finish({ phase: "failed", error: failure.message, logDir: failure.logDir });
  }

  backendRestart.set({ phase: "checking", error: null, logDir });
  try {
    await waitForStatus(dependencies);
  } catch (error) {
    return finish({ phase: "failed", error: errorText(error), logDir });
  }

  const reloading = finish({ phase: "reloading", error: null, logDir });
  // Una recarga completa es lo más fiable: todas las vistas y cachés vuelven a leer del
  // backend nuevo. El token y la URL de la API no cambian (el shell los reinyecta al cargar).
  (dependencies.reload ?? (() => window.location.reload()))();
  return reloading;
}

/** Cierra el aviso de fallo; el backend sigue como lo dejó el último intento. */
export function dismissBackendRestart(): void {
  if (!restartInProgress(get(backendRestart))) {
    backendRestart.set(idleState());
  }
}
