// Matriz de ejemplo para los tests de Country Compare (forma real de POST /macro/country-compare).
import type {
  MacroCountryCompareCell,
  MacroCountryCompareMatrix,
  MacroCountryIndicator,
  MacroCountryProfile,
} from "../api/types";

function profile(country_id: string, label: string, extra: Partial<MacroCountryProfile> = {}): MacroCountryProfile {
  return {
    country_id,
    label,
    group: "G7",
    currency: null,
    central_bank: null,
    is_aggregate: false,
    imf_code: null,
    oecd_code: null,
    bis_code: null,
    eurostat_code: null,
    euro_member: false,
    ...extra,
  };
}

function indicator(indicator_id: string, short_label: string, block: "latest" | "weo", extra: Partial<MacroCountryIndicator> = {}): MacroCountryIndicator {
  return {
    indicator_id,
    label: short_label,
    short_label,
    block,
    category: "policy",
    unit: "pct",
    decimals: 2,
    frequency_label: block === "weo" ? "Annual" : "Monthly",
    source_provider: block === "weo" ? "imf" : "bis",
    dataset: "fixture",
    description: "fixture",
    methodology: "fixture methodology",
    vintage: block === "weo" ? "World Economic Outlook (October 2026)" : null,
    reference_period: block === "weo" ? "2025" : null,
    is_projection: false,
    derived: false,
    ...extra,
  };
}

function cell(country_id: string, indicator_id: string, value: number | null, extra: Partial<MacroCountryCompareCell> = {}): MacroCountryCompareCell {
  return {
    country_id,
    indicator_id,
    value,
    display: value === null ? "Not covered" : `${value}%`,
    period: value === null ? null : "2026-11",
    period_end: value === null ? null : "2026-11-30T00:00:00",
    frequency: "M",
    status: value === null ? "not_covered" : "ok",
    status_note: value === null ? "Not covered by the source." : null,
    flags: [],
    in_stats: value !== null,
    percentile: null,
    rank: null,
    gap_to_base: null,
    gap_display: null,
    source_provider: "bis",
    retrieved_at: "2026-12-14T10:00:00",
    origin: "fixture",
    transformation_note: null,
    ...extra,
  };
}

export function makeCountryCompareMatrix(): MacroCountryCompareMatrix {
  const countries = [
    profile("US", "United States"),
    profile("EA", "Euro area", { is_aggregate: true, group: "Euro area" }),
    profile("DE", "Germany", { euro_member: true, group: "Euro area" }),
    profile("JP", "Japan"),
  ];
  return {
    base_country_id: "US",
    country_ids: countries.map((row) => row.country_id),
    countries,
    available_countries: [...countries, profile("WORLD", "World (IMF)", { is_aggregate: true, group: "Aggregate" })],
    presets: { All: ["US", "EA", "DE", "JP"], Majors: ["US", "EA", "JP"] },
    indicators: [
      indicator("policy_rate", "Policy rate", "latest"),
      indicator("cpi_yoy", "CPI y/y", "latest", { category: "inflation", decimals: 1 }),
      indicator("weo_gov_debt", "Gross debt", "weo", { category: "fiscal", unit: "pct_gdp", decimals: 1 }),
    ],
    cells: [
      cell("US", "policy_rate", 4.125, { period: "2026-12-10", percentile: 1, rank: 1 }),
      cell("EA", "policy_rate", 2.5, { period: "2026-12-10", percentile: 0.5, rank: 2, gap_to_base: -1.625, gap_display: "-1.62 pp" }),
      cell("DE", "policy_rate", 2.5, { period: "2026-12-10", in_stats: false, flags: ["ecb_rate", "shared_rate"], status_note: "Euro area member: the ECB deposit facility rate applies. The ECB rate counts once in the median and ranks." }),
      cell("JP", "policy_rate", 1.25, { period: "2026-12-10", percentile: 0, rank: 3, gap_display: "-2.88 pp" }),
      cell("US", "cpi_yoy", 3.7, { percentile: 1, rank: 1 }),
      cell("EA", "cpi_yoy", 3.7, { in_stats: false, flags: ["hicp", "aggregate"], status: "estimate", status_note: "Euro area aggregate: shown for reference because member states are in the basket." }),
      cell("DE", "cpi_yoy", 2.7, { percentile: 0, rank: 2, status: "provisional", status_note: "The provider marks this observation as provisional." }),
      cell("JP", "cpi_yoy", -0.5, { period: "2021-06", status: "lagging", in_stats: false, flags: ["excluded"], status_note: "Latest print is 2021-06, 65 months behind the newest in this column; left out of the median and ranks." }),
      cell("US", "weo_gov_debt", 124.4, { period: "2025", status: "estimate", percentile: 0.5, rank: 2 }),
      cell("EA", "weo_gov_debt", 87.3, { period: "2025", status: "estimate", in_stats: false, flags: ["aggregate"] }),
      cell("DE", "weo_gov_debt", 62.7, { period: "2025", status: "estimate", percentile: 0, rank: 3 }),
      cell("JP", "weo_gov_debt", null),
    ],
    stats: [
      { indicator_id: "policy_rate", count: 3, median: 2.5, minimum: 1.25, maximum: 4.125, highest_country_id: "US", lowest_country_id: "JP", base_value: 4.125, base_rank: 1, base_gap_to_median: 1.625, base_zscore: null, latest_period: "2026-12-10", excluded_country_ids: ["DE"], summary: "United States 4.125% is +1.62 pp above the basket median (2.50%); 1st highest of 3." },
      { indicator_id: "cpi_yoy", count: 2, median: 3.2, minimum: 2.7, maximum: 3.7, highest_country_id: "US", lowest_country_id: "DE", base_value: 3.7, base_rank: null, base_gap_to_median: 0.5, base_zscore: null, latest_period: "2026-11", excluded_country_ids: ["EA", "JP"], summary: "United States 3.7%; fewer than 3 comparable readings in this basket." },
      { indicator_id: "weo_gov_debt", count: 2, median: 93.55, minimum: 62.7, maximum: 124.4, highest_country_id: "US", lowest_country_id: "DE", base_value: 124.4, base_rank: null, base_gap_to_median: 30.85, base_zscore: null, latest_period: "2025", excluded_country_ids: ["EA"], summary: "United States 124.4% GDP; fewer than 3 comparable readings in this basket." },
    ],
    providers: [
      { provider: "imf", label: "IMF World Economic Outlook", dataset: "WEO/GGXWDG_NGDP", freshness: "live", retrieved_at: "2026-12-14T10:00:00", vintage: "World Economic Outlook (October 2026)", url: null, warnings: [] },
      { provider: "bis", label: "BIS central bank policy rates", dataset: "WS_CBPOL", freshness: "cached", retrieved_at: "2026-12-14T09:00:00", vintage: null, url: null, warnings: [] },
      { provider: "oecd", label: "OECD consumer prices (CPI, y/y)", dataset: "DSD_PRICES@DF_PRICES_ALL", freshness: "unavailable", retrieved_at: null, vintage: null, url: null, warnings: ["OECD consumer prices (CPI, y/y): the provider's rate limit was reached (HTTP 429); no stored copy from the last 21 days."] },
    ],
    weo_year: 2025,
    weo_year_options: [2024, 2025, 2026, 2027],
    weo_vintage: "World Economic Outlook (October 2026)",
    warnings: ["OECD consumer prices (CPI, y/y): the provider's rate limit was reached (HTTP 429); no stored copy from the last 21 days."],
    caveats: ["Medians, ranks and z-scores describe the selected basket only."],
    methodology: [],
    source_provider: "official",
    retrieved_at: "2026-12-14T09:00:00",
    origin: "macro_country_compare.matrix",
    transformation_note: "Official series.",
  };
}
