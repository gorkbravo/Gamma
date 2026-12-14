import { render } from "svelte/server";
import { afterEach, describe, expect, it } from "vitest";
import MacroCountryCompare from "./MacroCountryCompare.svelte";
import { resetCountryCompareSession } from "../lib/view-models/country-compare";
import { makeCountryCompareMatrix } from "../lib/view-models/country-compare.fixture";

describe("MacroCountryCompare", () => {
  afterEach(() => resetCountryCompareSession());

  it("renders the official matrix with blocks, units, base and medians", () => {
    const { body } = render(MacroCountryCompare, { props: { region: "US", initialMatrix: makeCountryCompareMatrix() } });

    expect(body).toContain("Latest prints");
    expect(body).toContain("IMF WEO 2025");
    expect(body).toContain("% GDP");
    expect(body).toContain("United States");
    expect(body).toContain(">Base<");
    // La Fed lleva tres cifras; la unidad va en la cabecera, no en la celda.
    expect(body).toContain(">4.125<");
    expect(body).toContain(">124.4<");
    expect(body).toContain("Basket median");
    expect(body).toContain(">93.5<");
  });

  it("shows old prints with their period and an explicit marker, and missing cells as N/A", () => {
    const { body } = render(MacroCountryCompare, { props: { region: "US", initialMatrix: makeCountryCompareMatrix() } });

    expect(body).toContain("2021-06");
    expect(body).toMatch(/class="marker warning[^"]*">old</);
    expect(body).toMatch(/class="absent[^"]*">N\/A</);
    expect(body).toContain("−0.5");
  });

  it("names unavailable sources and the WEO edition", () => {
    const { body } = render(MacroCountryCompare, { props: { region: "US", initialMatrix: makeCountryCompareMatrix() } });

    expect(body).toContain("1 source unavailable");
    expect(body).toContain("WEO Oct 2026");
    expect(body).toContain("2026 proj.");
    expect(body).toContain("Methodology and caveats");
  });

  it("states that it is loading before the first matrix arrives", () => {
    const { body } = render(MacroCountryCompare, { props: { region: "EU" } });

    expect(body).toContain("Loading official country series…");
  });
});
