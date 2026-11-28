import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { render } from "svelte/server";
import { describe, expect, it } from "vitest";
import { setupReportFixture } from "../lib/setup-wizard.fixture";
import SetupWizard from "./SetupWizard.svelte";

const handlers = {
  onClose: () => {},
  onSkip: async () => true,
  onFinish: async () => ({ ok: true, lines: [], error: null, currencyChanged: false, restartRequired: false }),
  onTestConnection: async () => {},
  onRetry: () => {}
};

describe("SetupWizard", () => {
  it("renders an accessible modal that opens on the data-mode choice", () => {
    const { body } = render(SetupWizard, {
      props: { ...handlers, report: setupReportFixture(), status: null, firstRun: true }
    });

    expect(body).toContain('role="dialog"');
    expect(body).toContain('aria-modal="true"');
    expect(body).toContain('aria-labelledby="setup-title"');
    expect(body).toContain("First-run setup");
    expect(body).toContain("How do you want to start?");
    expect(body).toContain('aria-current="step"');
    // Demo omite el paso Broker.
    expect(body).not.toContain("Broker");
    expect(body).toContain('name="setup-data-mode"');
    expect(body).toContain("Skip setup");
    expect(body).toContain("Next: Preferences");
    expect(body).toContain("never places orders");
  });

  it("locks the mode choice when the environment fixes it", () => {
    const report = setupReportFixture({
      data_mode: { ...setupReportFixture().data_mode, source: "environment", locked_by: "MOCK_DATA" },
      warnings: ["The saved live preference is ignored because MOCK_DATA is set in the environment."]
    });
    const { body } = render(SetupWizard, { props: { ...handlers, report, status: null, firstRun: false } });

    expect(body).toMatch(/<fieldset[^>]*disabled/);
    expect(body).toContain("Set by MOCK_DATA in the environment or .env file.");
    expect(body).toContain("is ignored because MOCK_DATA");
    expect(body).not.toContain("Skip setup");
  });

  it("can open directly on the SEC identity step and says what needs it", () => {
    const { body } = render(SetupWizard, {
      props: { ...handlers, report: setupReportFixture(), status: null, firstRun: false, initialStep: "identity" }
    });

    expect(body).toContain("SEC EDGAR identity");
    expect(body).toContain('autocomplete="email"');
    expect(body).toContain("Required for Fundamentals");
    expect(body).not.toContain("development identity");
  });

  it("offers a masked field per key and marks keys saved but not yet loaded (beta)", () => {
    const base = setupReportFixture();
    const report = setupReportFixture({
      copilot: { ...base.copilot, pending_restart: true },
      providers: [{ ...base.providers[0], pending_restart: true }]
    });
    const { body } = render(SetupWizard, {
      props: { ...handlers, report, status: null, firstRun: false, initialStep: "sources" }
    });

    expect(body.match(/type="password"/g)?.length).toBe(2);
    expect(body).toContain('autocomplete="off"');
    expect(body).toContain("OPENAI_API_KEY");
    expect(body).toContain("FRED_API_KEY");
    expect(body.match(/Restart to apply/g)?.length).toBe(2);
    expect(body).toContain("Save key");
    expect(body).toContain("C:/Gamma/.env");
    expect(body).toContain("(created on first save)");
    expect(body).toContain("takes precedence over the file");
    expect(body).not.toContain("never stores them");
  });

  it("offers Restart now for saved keys only inside the desktop app (Workstream 11)", () => {
    const base = setupReportFixture();
    const report = setupReportFixture({ providers: [{ ...base.providers[0], configured: true, pending_restart: true }] });

    const desktop = render(SetupWizard, {
      props: { ...handlers, report, status: null, firstRun: true, initialStep: "sources", restartAvailable: true }
    });
    expect(desktop.body).toContain("Restart now");
    expect(desktop.body).toContain("starts it again with the saved settings and reloads Gamma");
    // En el primer arranque el asistente vuelve a abrirse tras recargar: se avisa.
    expect(desktop.body).toContain("Setup then opens again from the first step");
    expect(desktop.body).not.toContain("Only the Gamma desktop app can restart");

    const browser = render(SetupWizard, {
      props: { ...handlers, report, status: null, firstRun: false, initialStep: "sources", restartAvailable: false }
    });
    expect(browser.body).not.toContain("Restart now");
    expect(browser.body).toContain("Only the Gamma desktop app can restart the backend from here.");
    expect(browser.body).toContain("then reload this page");
  });

  it("shows no restart action while every saved key is already loaded", () => {
    const { body } = render(SetupWizard, {
      props: { ...handlers, report: setupReportFixture(), status: null, initialStep: "sources", restartAvailable: true }
    });

    expect(body).not.toContain("Restart now");
    expect(body).not.toContain("Only the Gamma desktop app can restart");
  });

  it("warns on Review what an empty SEC identity disables even with no changes (GUA-20261021-14b)", () => {
    const { body } = render(SetupWizard, {
      props: { ...handlers, report: setupReportFixture(), status: null, firstRun: true, initialStep: "review" }
    });

    expect(body).toContain("No changes.");
    expect(body).toContain("Unavailable after you finish");
    expect(body).toContain("Fundamentals, Copilot company lookup");
    expect(body).toContain("Add your name and email in the SEC identity step.");
  });

  it("closes on Finish and never leaves a blocking backdrop behind (GUA-20261021-14d)", () => {
    const source = readFileSync(fileURLToPath(new URL("./SetupWizard.svelte", import.meta.url)), "utf8");

    // Con claves guardadas sin cargar, el resumen se queda para ofrecer «Restart now».
    expect(source).toContain("if (closesOnFinish(outcome) && !keysPending)");
    expect(source).toContain("class:passthrough={result != null}");
    expect(source).toMatch(/\.backdrop\.passthrough\s*\{\s*pointer-events: none;/);
    expect(source).toContain("on:pointerdown|capture={handleWindowPointerDown}");
  });

  it("states loading and failure without a draft", () => {
    const loading = render(SetupWizard, { props: { ...handlers, report: null, loading: true } });
    expect(loading.body).toContain("Reading setup status");
    expect(loading.body).toContain("Loading…");

    const failed = render(SetupWizard, { props: { ...handlers, report: null, loadError: "HTTP 500" } });
    expect(failed.body).toContain("Setup unavailable");
    expect(failed.body).toContain("HTTP 500");
    expect(failed.body).toContain("Retry");
  });
});
