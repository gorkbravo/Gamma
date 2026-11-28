import { get } from "svelte/store";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  backendRestart,
  describeRestartFailure,
  desktopRestartAvailable,
  dismissBackendRestart,
  MANUAL_RESTART_MESSAGE,
  requestBackendRestart,
  RESTART_COMMAND,
  type BackendRestartPhase
} from "./backend-restart";

const OUTCOME = { apiBase: "http://127.0.0.1:8000", logDir: "C:/Gamma/runtime/logs", previousBackend: "graceful" };

function recordPhases() {
  const phases: BackendRestartPhase[] = [];
  const unsubscribe = backendRestart.subscribe((state) => phases.push(state.phase));
  return { phases, unsubscribe };
}

describe("backend restart (Workstream 11)", () => {
  beforeEach(() => {
    backendRestart.set({ phase: "idle", error: null, logDir: null });
  });

  it("is only available inside the desktop shell", () => {
    expect(desktopRestartAvailable(true)).toBe(true);
    expect(desktopRestartAvailable(false)).toBe(false);
    // Los tests corren en node, sin window ni Tauri.
    expect(desktopRestartAvailable()).toBe(false);
  });

  it("does not pretend to restart in a plain browser", async () => {
    const invokeCommand = vi.fn();
    const reload = vi.fn();

    const state = await requestBackendRestart({ tauriAvailable: false, invokeCommand, reload });

    expect(state).toEqual({ phase: "failed", error: MANUAL_RESTART_MESSAGE, logDir: null });
    expect(invokeCommand).not.toHaveBeenCalled();
    expect(reload).not.toHaveBeenCalled();
  });

  it("asks the shell to restart, waits for /system/status and reloads", async () => {
    const { phases, unsubscribe } = recordPhases();
    const invokeCommand = vi.fn(async () => OUTCOME);
    const checkStatus = vi.fn(async () => ({ ok: true }));
    const reload = vi.fn();

    const state = await requestBackendRestart({ tauriAvailable: true, invokeCommand, checkStatus, reload });
    unsubscribe();

    expect(invokeCommand).toHaveBeenCalledWith(RESTART_COMMAND);
    expect(checkStatus).toHaveBeenCalledTimes(1);
    expect(reload).toHaveBeenCalledTimes(1);
    expect(state).toEqual({ phase: "reloading", error: null, logDir: OUTCOME.logDir });
    expect(phases).toEqual(["idle", "restarting", "checking", "reloading"]);
  });

  it("keeps polling /system/status until the backend answers", async () => {
    const checkStatus = vi
      .fn<(signal: AbortSignal) => Promise<unknown>>()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockRejectedValueOnce(new Error("401 Unauthorized"))
      .mockResolvedValue({ ok: true });
    const sleep = vi.fn(async () => {});
    const reload = vi.fn();

    const state = await requestBackendRestart({
      tauriAvailable: true,
      invokeCommand: async () => OUTCOME,
      checkStatus,
      sleep,
      reload
    });

    expect(state.phase).toBe("reloading");
    expect(checkStatus).toHaveBeenCalledTimes(3);
    expect(sleep).toHaveBeenCalledTimes(2);
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("reports a backend that restarted but never answered, with the log folder", async () => {
    let clock = 0;
    const reload = vi.fn();

    const state = await requestBackendRestart({
      tauriAvailable: true,
      invokeCommand: async () => OUTCOME,
      checkStatus: async () => {
        throw new Error("503 Service Unavailable");
      },
      now: () => clock,
      sleep: async (ms) => {
        clock += ms;
      },
      statusTimeoutMs: 2_000,
      statusIntervalMs: 500,
      reload
    });

    expect(state.phase).toBe("failed");
    expect(state.error).toContain("/system/status did not answer within 2 s");
    expect(state.error).toContain("503 Service Unavailable");
    expect(state.logDir).toBe(OUTCOME.logDir);
    expect(reload).not.toHaveBeenCalled();
  });

  it("shows what the shell reported when the backend does not come back", async () => {
    const checkStatus = vi.fn();
    const reload = vi.fn();
    const failure = {
      message: "Backend exited early with status exit code: 1.\n\nFailure report: C:/Gamma/runtime/logs/backend-failure.txt",
      logDir: "C:/Gamma/runtime/logs"
    };

    const state = await requestBackendRestart({
      tauriAvailable: true,
      invokeCommand: async () => {
        throw failure;
      },
      checkStatus,
      reload
    });

    expect(state).toEqual({ phase: "failed", error: failure.message, logDir: failure.logDir });
    expect(checkStatus).not.toHaveBeenCalled();
    expect(reload).not.toHaveBeenCalled();
  });

  it("ignores a second click while a restart is running", async () => {
    let resolveRestart: (value: unknown) => void = () => {};
    const invokeCommand = vi.fn(() => new Promise((resolve) => (resolveRestart = resolve)));
    const dependencies = { tauriAvailable: true, invokeCommand, checkStatus: async () => ({}), reload: vi.fn() };

    const first = requestBackendRestart(dependencies);
    const second = await requestBackendRestart(dependencies);
    expect(second.phase).toBe("restarting");
    resolveRestart(OUTCOME);
    await first;

    expect(invokeCommand).toHaveBeenCalledTimes(1);
    expect(dependencies.reload).toHaveBeenCalledTimes(1);
  });

  it("can retry after a failure and dismiss the failure notice", async () => {
    await requestBackendRestart({
      tauriAvailable: true,
      invokeCommand: async () => {
        throw "Command restart_backend not found";
      }
    });
    expect(get(backendRestart)).toEqual({ phase: "failed", error: "Command restart_backend not found", logDir: null });

    dismissBackendRestart();
    expect(get(backendRestart).phase).toBe("idle");

    backendRestart.set({ phase: "restarting", error: null, logDir: null });
    dismissBackendRestart();
    expect(get(backendRestart).phase).toBe("restarting");
  });

  it("always turns a rejection into a readable message", () => {
    expect(describeRestartFailure({ message: "boom", logDir: "C:/logs" })).toEqual({ message: "boom", logDir: "C:/logs" });
    expect(describeRestartFailure(new Error("ipc down"))).toEqual({ message: "ipc down", logDir: null });
    expect(describeRestartFailure("  ")).toEqual({ message: "The backend restart failed.", logDir: null });
    expect(describeRestartFailure(null)).toEqual({ message: "The backend restart failed.", logDir: null });
    expect(describeRestartFailure({ logDir: 7 })).toEqual({ message: "The backend restart failed.", logDir: null });
  });
});
