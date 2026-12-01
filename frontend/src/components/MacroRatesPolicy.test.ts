import { render } from "svelte/server";
import { describe, expect, it } from "vitest";
import type { MacroSnapshot } from "../lib/api/types";
import MacroRatesPolicy from "./MacroRatesPolicy.svelte";

const OUTAGE_WARNING =
  "Treasury curve: Daily Treasury Par Yield Curve Rates 2026 unavailable (HTTP 404 from home.treasury.gov).";
const STALE_WARNING =
  "Treasury curve: Daily Treasury Par Yield Curve Rates 2026 refresh failed (HTTP 404 from home.treasury.gov); showing the copy retrieved 2026-11-30 21:00 UTC.";

// Solo los campos que lee el componente; el resto del snapshot no interviene.
function snapshotWith(curveNodes: unknown[], warnings: string[]): MacroSnapshot {
  return {
    warnings,
    rates_policy: {
      headline: "Front-end policy path proxy",
      summary: "Rates & Policy summary",
      policy_metrics: [],
      real_yield_metrics: [],
      path_metrics: [],
      expectation_metrics: [],
      linked_markets: [],
      events: [],
      curve_nodes: curveNodes,
    },
  } as unknown as MacroSnapshot;
}

describe("MacroRatesPolicy curve panel", () => {
  it("renders the rest of Rates & Policy and names the outage when the Treasury curve is missing", () => {
    const snapshot = snapshotWith([], ["Global mode is a light comparative lens in V1.", OUTAGE_WARNING]);

    const { body } = render(MacroRatesPolicy, { props: { snapshot } });

    expect(body).toContain("Front-end policy path proxy");
    expect(body).not.toContain("Rates context loading");
    expect(body).toContain("Daily Treasury Par Yield Curve Rates 2026 unavailable (HTTP 404 from home.treasury.gov).");
    expect(body).not.toContain("Treasury curve:");
    expect(body).toContain("No Treasury curve available.");
    expect(body).not.toContain("light comparative lens");
  });

  it("keeps the curve table and shows the stale-copy warning above it", () => {
    const node = {
      tenor: "10Y",
      current_value: 4.93,
      prior_value: 4.79,
      change_bps: 14,
      source_provider: "treasury",
      retrieved_at: "2026-11-30T21:00:00",
      origin: "treasury.daily_treasury_yield_curve",
      transformation_note: null,
    };

    const { body } = render(MacroRatesPolicy, { props: { snapshot: snapshotWith([node], [STALE_WARNING]) } });

    expect(body).toContain("showing the copy retrieved 2026-11-30 21:00 UTC.");
    expect(body).toContain("4.93");
    expect(body).toContain("+14 bps");
    expect(body).not.toContain("No Treasury curve available.");
  });
});
