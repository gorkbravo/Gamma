// Red de ejemplo para los tests de Trade Partners (forma real de GET /macro/trade-partners).
// Cifras ilustrativas del orden de magnitud real (12 meses a ago-2026), no datos oficiales.
import type { MacroTradeMonth, MacroTradeNetwork, MacroTradePartnerLink } from "../api/types";

function months(exports: number, imports: number, count = 24): MacroTradeMonth[] {
  return Array.from({ length: count }, (_, index) => {
    const month = 9 + index; // sep-2024 … ago-2026
    const year = 2024 + Math.floor((month - 1) / 12);
    const period = `${year}-${String(((month - 1) % 12) + 1).padStart(2, "0")}`;
    return { period, exports: exports / 12 + index * 0.1, imports: imports / 12 + index * 0.2 };
  });
}

function link(
  rank: number,
  partner_code: string,
  flag_code: string | null,
  partner_name: string,
  exports: number,
  imports: number,
  extra: Partial<MacroTradePartnerLink> = {},
): MacroTradePartnerLink {
  const total = exports + imports;
  return {
    partner_code,
    flag_code,
    partner_name,
    rank,
    exports,
    imports,
    total,
    balance: exports - imports,
    share_of_total: total / 5900,
    exports_yoy: 0.05,
    imports_yoy: 0.08,
    total_yoy: 0.07,
    share_of_gdp: total / 32600,
    months_covered: 12,
    history: months(exports, imports),
    mirror: null,
    context: [],
    country_compare_id: null,
    source_provider: "imf",
    retrieved_at: "2026-12-14T10:00:00",
    origin: "macro_trade_partners.us",
    transformation_note: null,
    ...extra,
  };
}

export function makeTradeNetwork(overrides: Partial<MacroTradeNetwork> = {}): MacroTradeNetwork {
  const reporters = [
    { reporter_id: "US", label: "United States", imts_code: "USA", flag_code: "US", is_aggregate: false, country_compare_id: "US" },
    { reporter_id: "EU", label: "European Union", imts_code: "G998", flag_code: "EU", is_aggregate: true, country_compare_id: null },
    { reporter_id: "CN", label: "China", imts_code: "CHN", flag_code: "CN", is_aggregate: false, country_compare_id: "CN" },
    { reporter_id: "WORLD", label: "World", imts_code: "G001", flag_code: "WORLD", is_aggregate: true, country_compare_id: null },
  ];
  return {
    reporter: reporters[0],
    reporters,
    window_start: "2025-09",
    window_end: "2026-08",
    window_label: "12 months to Aug 2026",
    totals: {
      exports: 2390,
      imports: 3510,
      total: 5900,
      balance: -1120,
      exports_yoy: 0.031,
      imports_yoy: 0.079,
      total_yoy: 0.059,
      gdp_usd_bn: 32642.4,
      gdp_year: 2026,
      gdp_status: "projection",
      trade_to_gdp: 0.181,
      partner_count: 204,
      top5_share: 0.455,
      hhi: 631,
      rest_exports: 1500,
      rest_imports: 1900,
      history: months(2390, 3510),
    },
    partners: [
      link(1, "MEX", "MX", "Mexico", 375.0, 599.3, {
        mirror: { partner_reported_exports: 659.1, partner_reported_imports: 330.2, imports_gap: 0.1, exports_gap: -0.12, note: null },
        context: [
          { indicator_id: "gdp_yoy", label: "GDP y/y", value: 3.3, display: "3.3%", period: "2026-Q3", status: "ok", note: null, source_provider: "oecd" },
          { indicator_id: "policy_rate", label: "Policy rate", value: 6.25, display: "6.25%", period: "2026-12-11", status: "ok", note: null, source_provider: "bis" },
        ],
        country_compare_id: "MX",
      }),
      link(2, "CAN", "CA", "Canada", 346.0, 392.8, { total_yoy: -0.001 }),
      link(3, "CHN", "CN", "China", 106.6, 272.9, {
        exports_yoy: -0.31,
        imports_yoy: -0.22,
        total_yoy: -0.245,
        mirror: { partner_reported_exports: 438.3, partner_reported_imports: 144.7, imports_gap: 0.606, exports_gap: 0.357, note: null },
        country_compare_id: "CN",
      }),
      link(4, "TWN", "TW", "Taiwan", 58.7, 269.1, { total_yoy: null, months_covered: 10 }),
      link(5, "XKX", null, "Kosovo", 0.4, 0.2),
    ],
    providers: [
      { provider: "imf", label: "IMF IMTS, as reported", dataset: "IMTS/USA", freshness: "live", retrieved_at: "2026-12-14T10:00:00", vintage: null, url: null, warnings: [] },
      { provider: "imf", label: "IMF IMTS, partner reports (mirror)", dataset: "IMTS/*→USA", freshness: "cached", retrieved_at: "2026-12-14T09:00:00", vintage: null, url: null, warnings: [] },
      { provider: "imf", label: "IMF WEO nominal GDP", dataset: "WEO/NGDPD", freshness: "unavailable", retrieved_at: null, vintage: null, url: null, warnings: ["IMF WEO timed out"] },
    ],
    warnings: [],
    caveats: ["Goods only: services trade is not in IMF IMTS."],
    methodology: ["Values: sum of the last 12 published months of goods exports (FOB) and imports (CIF)."],
    source_provider: "imf",
    retrieved_at: "2026-12-14T10:00:00",
    origin: "macro_trade_partners.us",
    transformation_note: "IMF IMTS monthly goods trade summed over 12 months.",
    ...overrides,
  };
}
