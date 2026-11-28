import { render } from "svelte/server";
import { afterEach, describe, expect, it } from "vitest";
import { backendRestart } from "../lib/backend-restart";
import BackendRestartOverlay from "./BackendRestartOverlay.svelte";

describe("BackendRestartOverlay (Workstream 11)", () => {
  afterEach(() => {
    backendRestart.set({ phase: "idle", error: null, logDir: null });
  });

  it("renders nothing while no restart is running", () => {
    const { body } = render(BackendRestartOverlay);
    expect(body).not.toContain("backend-restart-title");
  });

  it("covers the app with a busy status while the backend restarts", () => {
    backendRestart.set({ phase: "restarting", error: null, logDir: null });
    const { body } = render(BackendRestartOverlay);

    expect(body).toContain('role="dialog"');
    expect(body).toContain('aria-modal="true"');
    expect(body).toContain('aria-busy="true"');
    expect(body).toContain("Restarting Gamma");
    expect(body).toContain("Stopping the backend cleanly");
    // Sin botones: no hay nada que hacer hasta que el backend vuelva.
    expect(body).not.toContain("<button");
  });

  it("says what happened and where the logs are when the backend does not come back", () => {
    backendRestart.set({
      phase: "failed",
      error: "Backend exited early with status exit code: 1.",
      logDir: "C:/Users/tester/AppData/Roaming/com.gamma.shell/runtime/logs"
    });
    const { body } = render(BackendRestartOverlay);

    expect(body).toContain('role="alertdialog"');
    expect(body).toContain("Gamma could not restart the backend");
    expect(body).toContain("Backend exited early with status exit code: 1.");
    expect(body).toContain("C:/Users/tester/AppData/Roaming/com.gamma.shell/runtime/logs");
    expect(body).toContain("shell-restart-failure.txt");
    expect(body).toContain("Try again");
    expect(body).toContain("Close");
  });
});
