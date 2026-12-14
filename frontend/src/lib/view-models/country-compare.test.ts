import { describe, expect, it } from "vitest";
import type { MacroCountryHistory } from "../api/types";
import {
  cellKey,
  cellMarkers,
  cellTint,
  columnNotes,
  defaultChartCountries,
  formatCellNumber,
  formatGap,
  formatIndicatorValue,
  historyChartSeries,
  indexCells,
  indicatorFor,
  matchingPreset,
  matrixBadge,
  nextSort,
  periodMarker,
  rankBars,
  shortVintage,
  sortCountries,
  statsFor,
  toggleChartCountry,
  weoGroupLabel,
  weoYearOptionLabel,
} from "./country-compare";
import { makeCountryCompareMatrix } from "./country-compare.fixture";

describe("country compare view-model", () => {
  const matrix = makeCountryCompareMatrix();
  const index = indexCells(matrix.cells);

  it("sorts by a column with missing values last in both directions", () => {
    const desc = sortCountries(matrix.countries, index, { indicatorId: "weo_gov_debt", direction: "desc" });
    expect(desc.map((row) => row.country_id)).toEqual(["US", "EA", "DE", "JP"]);
    const asc = sortCountries(matrix.countries, index, { indicatorId: "weo_gov_debt", direction: "asc" });
    expect(asc.map((row) => row.country_id)).toEqual(["DE", "EA", "US", "JP"]);
    const basketOrder = sortCountries(matrix.countries, index, { indicatorId: null, direction: "desc" });
    expect(basketOrder.map((row) => row.country_id)).toEqual(["US", "EA", "DE", "JP"]);
  });

  it("toggles sort direction on the same column and resets on a new one", () => {
    const first = nextSort({ indicatorId: null, direction: "desc" }, "policy_rate");
    expect(first).toEqual({ indicatorId: "policy_rate", direction: "desc" });
    expect(nextSort(first, "policy_rate")).toEqual({ indicatorId: "policy_rate", direction: "asc" });
    expect(nextSort(first, "cpi_yoy")).toEqual({ indicatorId: "cpi_yoy", direction: "desc" });
    expect(nextSort(first, null)).toEqual({ indicatorId: null, direction: "desc" });
  });

  it("tints only ranked cells, stronger for higher percentiles", () => {
    expect(cellTint(index.get(cellKey("US", "policy_rate")))).toBe("color-mix(in srgb, var(--accent) 30%, transparent)");
    expect(cellTint(index.get(cellKey("JP", "policy_rate")))).toBe("color-mix(in srgb, var(--accent) 4%, transparent)");
    // Fuera de la estadística (tipo del BCE compartido, lectura vieja) o sin dato: sin tinte.
    expect(cellTint(index.get(cellKey("DE", "policy_rate")))).toBeNull();
    expect(cellTint(index.get(cellKey("JP", "cpi_yoy")))).toBeNull();
    expect(cellTint(index.get(cellKey("JP", "weo_gov_debt")))).toBeNull();
  });

  it("marks old, reference-only and provisional cells but not the WEO-wide estimate", () => {
    const cpi = indicatorFor(matrix, "cpi_yoy");
    const debt = indicatorFor(matrix, "weo_gov_debt");
    expect(cellMarkers(index.get(cellKey("JP", "cpi_yoy")), cpi).map((marker) => marker.code)).toEqual(["old"]);
    expect(cellMarkers(index.get(cellKey("EA", "cpi_yoy")), cpi).map((marker) => marker.code)).toEqual(["ref", "e"]);
    expect(cellMarkers(index.get(cellKey("DE", "cpi_yoy")), cpi).map((marker) => marker.code)).toEqual(["p"]);
    expect(cellMarkers(index.get(cellKey("US", "weo_gov_debt")), debt)).toEqual([]);
  });

  it("writes the period only when it is older than the column's newest print", () => {
    const cpi = indicatorFor(matrix, "cpi_yoy");
    const stats = statsFor(matrix, "cpi_yoy");
    expect(periodMarker(index.get(cellKey("US", "cpi_yoy")), stats, cpi)).toBeNull();
    expect(periodMarker(index.get(cellKey("JP", "cpi_yoy")), stats, cpi)).toBe("2021-06");
    expect(periodMarker(index.get(cellKey("US", "weo_gov_debt")), statsFor(matrix, "weo_gov_debt"), indicatorFor(matrix, "weo_gov_debt"))).toBeNull();
  });

  it("hides a few days' difference between daily policy rates unless the print is stale", () => {
    const policy = indicatorFor(matrix, "policy_rate");
    const stats = statsFor(matrix, "policy_rate");
    const base = index.get(cellKey("US", "policy_rate"))!;
    const recent = { ...base, period: "2026-12-03", frequency: "D" };
    const stale = { ...recent, period: "2026-10-18", flags: ["lagging"] };
    expect(periodMarker(recent, stats, policy)).toBeNull();
    expect(periodMarker(stale, stats, policy)).toBe("2026-10-18");
  });

  it("collects column notes for cells the matrix only hints at", () => {
    const notes = columnNotes(matrix, index, indicatorFor(matrix, "cpi_yoy")!);
    expect(notes.map((note) => [note.countryId, note.tone])).toEqual([
      ["EA", "muted"],
      ["DE", "muted"],
      ["JP", "warning"],
    ]);
  });

  it("ranks only cells inside the basket statistics and labels the base", () => {
    const bars = rankBars(matrix, index, indicatorFor(matrix, "policy_rate")!);
    expect(bars.map((bar) => [bar.label, bar.value, bar.meta])).toEqual([
      ["United States", 4.125, "Base"],
      ["Euro area", 2.5, "-1.62 pp vs base"],
      ["Japan", 1.25, "-2.88 pp vs base"],
    ]);
  });

  it("formats values, gaps and vintages with true minus signs", () => {
    expect(formatIndicatorValue(-3.84, indicatorFor(matrix, "weo_gov_debt"))).toBe("−3.8% GDP");
    expect(formatIndicatorValue(null, null)).toBe("N/A");
    // Tercera cifra solo en el tipo oficial (punto medio de la Fed), nunca en el tipo real.
    const policy = indicatorFor(matrix, "policy_rate")!;
    expect(formatCellNumber(4.125, policy)).toBe("4.125");
    expect(formatCellNumber(2.5, policy)).toBe("2.50");
    expect(formatIndicatorValue(4.125, policy)).toBe("4.125%");
    expect(formatCellNumber(0.448, { ...policy, indicator_id: "real_policy_rate" })).toBe("0.45");
    expect(formatCellNumber(-0.063, { ...policy, indicator_id: "real_policy_rate" })).toBe("−0.06");
    expect(formatGap(1.625)).toBe("+1.63 pp");
    expect(formatGap(-0.5)).toBe("−0.50 pp");
    expect(formatGap(0)).toBe("0.00 pp");
    expect(shortVintage("World Economic Outlook (October 2026)")).toBe("WEO Oct 2026");
  });

  it("matches presets regardless of order and labels projection years", () => {
    expect(matchingPreset(["JP", "US", "EA"], matrix.presets)).toBe("Majors");
    expect(matchingPreset(["US", "JP"], matrix.presets)).toBeNull();
    expect(weoYearOptionLabel(2025, matrix)).toBe("2025");
    expect(weoYearOptionLabel(2026, matrix)).toBe("2026 proj.");
    expect(weoGroupLabel(matrix)).toBe("IMF WEO 2025");
  });

  it("keeps the base charted and caps the chart selection", () => {
    expect(defaultChartCountries(["EA", "US", "DE", "JP", "GB"], "US")).toEqual(["US", "EA", "DE", "JP"]);
    expect(toggleChartCountry(["US", "EA"], "US", "US")).toEqual(["US", "EA"]);
    expect(toggleChartCountry(["US", "EA"], "EA", "US")).toEqual(["US"]);
    expect(toggleChartCountry(["US"], "JP", "US")).toEqual(["US", "JP"]);
    const full = ["US", "A", "B", "C", "D", "E"];
    expect(toggleChartCountry(full, "F", "US")).toEqual(full);
  });

  it("splits WEO projections into a dashed series bridged from the last actual year", () => {
    const history: MacroCountryHistory = {
      indicator_id: "weo_gov_debt",
      label: "Gross debt",
      unit: "pct_gdp",
      vintage: "World Economic Outlook (October 2026)",
      warnings: [],
      source_provider: "imf",
      retrieved_at: null,
      origin: "fixture",
      transformation_note: null,
      series: [
        {
          country_id: "US",
          label: "United States",
          frequency: "A",
          source_provider: "imf",
          origin: "fixture",
          note: null,
          points: [
            { period: "2024", timestamp: "2024-12-31T00:00:00", value: 121, is_projection: false, status: "A" },
            { period: "2025", timestamp: "2025-12-31T00:00:00", value: 124.4, is_projection: false, status: "E" },
            { period: "2026", timestamp: "2026-12-31T00:00:00", value: 126, is_projection: true, status: "F" },
          ],
        },
      ],
    };
    const series = historyChartSeries(history, ["US", "EA"]);
    expect(series.map((row) => [row.id, row.lineStyle ?? "solid", row.data.length, row.color])).toEqual([
      ["US-actual", "solid", 2, "var(--cat-1)"],
      ["US-projection", "dashed", 2, "var(--cat-1)"],
    ]);
    // Las fechas de la API son UTC sin zona: medianoche UTC del 31 de diciembre.
    expect(series[0].data[0].time).toBe(Date.UTC(2024, 11, 31) / 1000);
    expect(historyChartSeries(null, ["US"])).toEqual([]);
  });

  it("reports a partial matrix when one source is unavailable", () => {
    const badge = matrixBadge(matrix);
    expect(badge.state).toBe("stale");
    expect(badge.qualityLabel).toBe("partial");
    expect(badge.warnings).toHaveLength(1);
  });
});
