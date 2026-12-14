import { render } from "svelte/server";
import { afterEach, describe, expect, it } from "vitest";
import MacroTradePartners from "./MacroTradePartners.svelte";
import { resetTradePartnersSession } from "../lib/view-models/trade-partners";
import { makeTradeNetwork } from "../lib/view-models/trade-partners.fixture";

describe("MacroTradePartners", () => {
  afterEach(() => resetTradePartnersSession());

  it("renders the network with flags, KPI totals and a legend", () => {
    const { body } = render(MacroTradePartners, { props: { region: "US", initialNetwork: makeTradeNetwork() } });

    expect(body).toContain("United States goods trade network");
    expect(body).toContain("Exports to partner");
    expect(body).toContain("Imports from partner");
    expect(body).toContain("Total goods trade");
    expect(body).toContain("$5.90tn");
    expect(body).toContain("−$1.12tn");
    expect(body).toContain("HHI · diversified");
    expect(body).toContain("12 months to Aug 2026");
    // Banderas dibujadas, no emoji (Windows no las muestra).
    expect(body).not.toContain("🇺🇸");
    expect(body.match(/class="flag/g)?.length ?? 0).toBeGreaterThan(10);
    // Socio sin bandera en el catálogo: recuadro con el código.
    expect(body).toContain(">XKX<");
  });

  it("pins the top partner by default with mirror and macro context", () => {
    const { body } = render(MacroTradePartners, { props: { region: "US", initialNetwork: makeTradeNetwork() } });

    expect(body).toContain("Rank 1 · 16.5% of trade");
    expect(body).toContain("As reported by Mexico");
    expect(body).toContain("Mexico exports to United States");
    expect(body).toContain("$659.1bn");
    expect(body).toContain("Mexico macro context");
    expect(body).toContain("6.25%");
    expect(body).toContain("Monthly flows");
  });

  it("lists partners with balance tones, partial windows and the relationship labels", () => {
    const { body } = render(MacroTradePartners, { props: { region: "US", initialNetwork: makeTradeNetwork() } });

    expect(body).toContain("Partners");
    expect(body).toMatch(/class="num negative[^"]*">−\$166\.3bn/);
    expect(body).toContain(">Partial<");
    expect(body).toContain("United States – China, rank 3");
    expect(body).toContain("Sources and method");
    expect(body).toContain("IMF WEO timed out");
    expect(body).toContain("1 source unavailable");
  });

  it("shows a stable loading state before the network arrives", () => {
    const { body } = render(MacroTradePartners, { props: { region: "EU" } });

    expect(body).toContain("Loading official trade flows…");
    expect(body).not.toContain("Total goods trade");
  });

  it("says why there are no flows instead of drawing placeholders", () => {
    const network = makeTradeNetwork({ partners: [], warnings: ["IMF IMTS (USA): the source did not respond."] });
    const { body } = render(MacroTradePartners, { props: { region: "US", initialNetwork: network } });

    expect(body).toContain("No official partner flows for United States: IMF IMTS (USA): the source did not respond.");
    expect(body).toContain("Retry");
  });
});
