// Macro › Country Compare V2: lógica pura de la matriz de economías (orden, tinte por rango,
// marcadores de celda, notas de columna y series del gráfico histórico). El componente solo
// pinta lo que devuelven estas funciones, y los tests las cubren sin montar Svelte.

import type { UTCTimestamp } from "lightweight-charts";
import type {
  MacroCountryCompareCell,
  MacroCountryCompareMatrix,
  MacroCountryHistory,
  MacroCountryIndicator,
  MacroCountryIndicatorStats,
  MacroCountryProfile,
  MacroCountryProviderStatus,
} from "../api/types";
import { parseApiTimestampToUtcSeconds } from "../chart-data";
import { toProvenanceBadge, type ProvenanceBadgeData } from "../provenance";

// Formas que esperan TimeSeriesChart (ChartSeries) y BarRankChart (RankBarItem). Se repiten
// aquí, como en hero-price-chart.ts, porque tsc no lee los tipos exportados por un .svelte.
export interface CountryChartSeries {
  id: string;
  label: string;
  color: string;
  type: "line";
  lineStyle?: "solid" | "dashed";
  breakOnGaps?: boolean;
  valueFormat: "percent";
  data: Array<{ time: UTCTimestamp; value: number }>;
}

export interface CountryRankBar {
  label: string;
  value: number;
  tone?: "positive" | "negative" | "neutral";
  meta?: string;
}

export type CellIndex = Map<string, MacroCountryCompareCell>;

export interface CountryCompareSort {
  indicatorId: string | null;
  direction: "desc" | "asc";
}

/** Estado de la sesión: la cesta, la base, el año del WEO y la columna elegida sobreviven a
 * los cambios de modo de Macro (el componente se desmonta al salir de Country Compare). */
export interface CountryCompareSessionState {
  countries: string[];
  base: string;
  weoYear: number | null;
  indicatorId: string;
  sort: CountryCompareSort;
  chartCountries: string[];
}

let sessionState: CountryCompareSessionState | null = null;

export function rememberCountryCompareSession(state: CountryCompareSessionState): void {
  sessionState = state;
}

export function recallCountryCompareSession(): CountryCompareSessionState | null {
  return sessionState;
}

/** Solo para tests: vuelve al estado de una sesión nueva. */
export function resetCountryCompareSession(): void {
  sessionState = null;
}

/** Marcador corto dentro de una celda; la leyenda bajo la tabla los explica. */
export interface CellMarker {
  code: string;
  label: string;
  tone: "warning" | "muted";
}

export interface ColumnNote {
  countryId: string;
  countryLabel: string;
  display: string;
  period: string | null;
  note: string;
  tone: "warning" | "muted";
}

/** Serie de color por posición: la economía base siempre lleva el primer color categórico. */
export const COUNTRY_SERIES_COLORS = [
  "var(--cat-1)",
  "var(--cat-2)",
  "var(--cat-3)",
  "var(--cat-5)",
  "var(--cat-6)",
  "var(--cat-4)",
];
export const MAX_CHART_COUNTRIES = COUNTRY_SERIES_COLORS.length;

export const MARKER_LEGEND: CellMarker[] = [
  { code: "old", label: "More than six months behind the newest print; not ranked", tone: "warning" },
  { code: "ref", label: "Shown for reference, not ranked (aggregate or shared ECB rate)", tone: "muted" },
  { code: "q", label: "Quarterly print in a monthly column", tone: "muted" },
  { code: "e", label: "Provider marks the value as estimated", tone: "muted" },
  { code: "p", label: "Provider marks the value as provisional", tone: "muted" },
];

export function cellKey(countryId: string, indicatorId: string): string {
  return `${countryId}::${indicatorId}`;
}

export function indexCells(cells: readonly MacroCountryCompareCell[]): CellIndex {
  const index: CellIndex = new Map();
  for (const cell of cells) index.set(cellKey(cell.country_id, cell.indicator_id), cell);
  return index;
}

export function statsFor(
  matrix: MacroCountryCompareMatrix | null,
  indicatorId: string | null,
): MacroCountryIndicatorStats | null {
  if (!matrix || !indicatorId) return null;
  return matrix.stats.find((row) => row.indicator_id === indicatorId) ?? null;
}

export function indicatorFor(
  matrix: MacroCountryCompareMatrix | null,
  indicatorId: string | null,
): MacroCountryIndicator | null {
  if (!matrix || !indicatorId) return null;
  return matrix.indicators.find((row) => row.indicator_id === indicatorId) ?? null;
}

/** Nombre del preajuste que coincide exactamente con la cesta (sin importar el orden). */
export function matchingPreset(basket: readonly string[], presets: Record<string, string[]>): string | null {
  const wanted = [...basket].sort().join(",");
  for (const [name, members] of Object.entries(presets)) {
    if ([...members].sort().join(",") === wanted) return name;
  }
  return null;
}

/**
 * Economías en el orden de la tabla. Sin columna de orden, el de la cesta. Con columna, por
 * valor; las celdas sin valor van siempre al final, sea cual sea la dirección.
 */
export function sortCountries(
  countries: readonly MacroCountryProfile[],
  index: CellIndex,
  sort: CountryCompareSort,
): MacroCountryProfile[] {
  if (!sort.indicatorId) return [...countries];
  const indicatorId = sort.indicatorId;
  const sign = sort.direction === "desc" ? -1 : 1;
  return [...countries]
    .map((country, position) => ({ country, position, value: index.get(cellKey(country.country_id, indicatorId))?.value ?? null }))
    .sort((left, right) => {
      if (left.value === null && right.value === null) return left.position - right.position;
      if (left.value === null) return 1;
      if (right.value === null) return -1;
      if (left.value === right.value) return left.position - right.position;
      return sign * (left.value - right.value);
    })
    .map((row) => row.country);
}

export function nextSort(current: CountryCompareSort, indicatorId: string | null): CountryCompareSort {
  if (indicatorId === null) return { indicatorId: null, direction: "desc" };
  if (current.indicatorId === indicatorId) {
    return { indicatorId, direction: current.direction === "desc" ? "asc" : "desc" };
  }
  return { indicatorId, direction: "desc" };
}

/**
 * Fondo de la celda: el acento mezclado según el percentil dentro de la cesta (más intenso =
 * valor más alto). Codifica posición, no juicio: una inflación alta no es "mala" en el color.
 * Sin percentil (fuera de la estadística, sin dato o cesta corta) no hay tinte.
 */
export function cellTint(cell: MacroCountryCompareCell | undefined): string | null {
  if (!cell || !cell.in_stats || cell.percentile === null || cell.percentile === undefined) return null;
  const strength = Math.round(4 + Math.max(0, Math.min(1, cell.percentile)) * 26);
  return `color-mix(in srgb, var(--accent) ${strength}%, transparent)`;
}

export function cellMarkers(cell: MacroCountryCompareCell | undefined, indicator: MacroCountryIndicator | null): CellMarker[] {
  if (!cell || cell.value === null) return [];
  const markers: CellMarker[] = [];
  const flags = new Set(cell.flags);
  if (flags.has("excluded")) markers.push(MARKER_LEGEND[0]);
  else if (flags.has("aggregate") || flags.has("shared_rate")) markers.push(MARKER_LEGEND[1]);
  if (flags.has("quarterly")) markers.push(MARKER_LEGEND[2]);
  // En el WEO, "estimate" afecta a toda la columna (último año histórico) y lo dice la cabecera.
  if (indicator?.block === "latest") {
    if (cell.status === "estimate") markers.push(MARKER_LEGEND[3]);
    if (cell.status === "provisional") markers.push(MARKER_LEGEND[4]);
  }
  return markers;
}

/** El periodo se escribe en la celda solo cuando no es el más reciente de su columna. */
export function periodMarker(
  cell: MacroCountryCompareCell | undefined,
  stats: MacroCountryIndicatorStats | null,
  indicator: MacroCountryIndicator | null,
): string | null {
  if (!cell || cell.value === null || !cell.period || indicator?.block !== "latest") return null;
  if (stats?.latest_period && cell.period === stats.latest_period) return null;
  // Los tipos diarios del BIS se actualizan en días distintos y un tipo oficial no cambia
  // entre reuniones: unos días de diferencia son ruido. Solo se muestra si está retrasado.
  if (cell.frequency === "D" && !cell.flags.some((flag) => flag === "lagging" || flag === "excluded")) return null;
  return cell.period;
}

export function cellTitle(
  cell: MacroCountryCompareCell | undefined,
  country: MacroCountryProfile,
  indicator: MacroCountryIndicator,
): string {
  if (!cell) return `${country.label} · ${indicator.label}: no data`;
  const parts = [`${country.label} · ${indicator.label}: ${cell.display}`];
  if (cell.period) parts.push(`Period ${cell.period}`);
  if (cell.rank !== null) parts.push(`Rank ${cell.rank}`);
  if (cell.gap_display) parts.push(`${cell.gap_display} vs base`);
  if (cell.status_note) parts.push(cell.status_note);
  return parts.join(" · ");
}

/**
 * Celdas de la columna elegida que necesitan una nota: sin dato, fuera de la estadística,
 * retrasadas, trimestrales o provisionales. Lo que la celda solo insinúa con un marcador.
 */
export function columnNotes(
  matrix: MacroCountryCompareMatrix,
  index: CellIndex,
  indicator: MacroCountryIndicator,
): ColumnNote[] {
  const notes: ColumnNote[] = [];
  for (const country of matrix.countries) {
    const cell = index.get(cellKey(country.country_id, indicator.indicator_id));
    if (!cell) continue;
    const interesting =
      cell.value === null ||
      !cell.in_stats ||
      cell.flags.some((flag) => flag === "lagging" || flag === "quarterly" || flag === "ecb_rate") ||
      (indicator.block === "latest" && (cell.status === "estimate" || cell.status === "provisional"));
    if (!interesting || !cell.status_note) continue;
    notes.push({
      countryId: country.country_id,
      countryLabel: country.label,
      display: cell.display,
      period: cell.period,
      note: cell.status_note,
      tone: cell.value === null || cell.flags.includes("excluded") || cell.flags.includes("lagging") ? "warning" : "muted",
    });
  }
  return notes;
}

export function rankBars(
  matrix: MacroCountryCompareMatrix,
  index: CellIndex,
  indicator: MacroCountryIndicator,
): CountryRankBar[] {
  const labels = new Map(matrix.countries.map((country) => [country.country_id, country.label]));
  return matrix.countries
    .map((country) => index.get(cellKey(country.country_id, indicator.indicator_id)))
    .filter((cell): cell is MacroCountryCompareCell => Boolean(cell && cell.in_stats && cell.value !== null))
    .sort((left, right) => (right.value ?? 0) - (left.value ?? 0))
    .map((cell) => ({
      label: labels.get(cell.country_id) ?? cell.country_id,
      value: cell.value as number,
      tone: "neutral" as const,
      meta: cell.country_id === matrix.base_country_id ? "Base" : cell.gap_display ? `${cell.gap_display} vs base` : undefined,
    }));
}

/**
 * Decimales de un valor: los del indicador, salvo en el tipo oficial, donde el punto medio
 * del rango de la Fed (4.125) necesita la tercera cifra para no mostrar un tipo que no existe.
 */
export function valueDecimals(value: number, indicator: MacroCountryIndicator | null): number {
  const decimals = indicator?.decimals ?? 1;
  if (indicator?.indicator_id !== "policy_rate") return decimals;
  return Math.abs(Number(value.toFixed(3)) - Number(value.toFixed(decimals))) > 1e-9 ? 3 : decimals;
}

/** Cifra sin unidad (la unidad va en la cabecera de la columna), con signo menos tipográfico. */
export function formatCellNumber(value: number | null | undefined, indicator: MacroCountryIndicator | null): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "N/A";
  return `${value < 0 ? "−" : ""}${Math.abs(value).toFixed(valueDecimals(value, indicator))}`;
}

export function formatIndicatorValue(value: number | null | undefined, indicator: MacroCountryIndicator | null): string {
  const number = formatCellNumber(value, indicator);
  if (number === "N/A") return number;
  return `${number}${indicator?.unit === "pct_gdp" ? "% GDP" : "%"}`;
}

export function formatGap(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "N/A";
  if (Math.abs(value) < 0.005) return "0.00 pp";
  return `${value > 0 ? "+" : "−"}${Math.abs(value).toFixed(2)} pp`;
}

export function defaultChartCountries(basket: readonly string[], baseId: string): string[] {
  const ordered = [baseId, ...basket.filter((countryId) => countryId !== baseId)];
  return ordered.slice(0, 4);
}

/** Alterna una economía en el gráfico; la base no se puede quitar y hay un máximo. */
export function toggleChartCountry(selected: readonly string[], countryId: string, baseId: string): string[] {
  if (countryId === baseId) return [...selected];
  if (selected.includes(countryId)) return selected.filter((value) => value !== countryId);
  if (selected.length >= MAX_CHART_COUNTRIES) return [...selected];
  return [...selected, countryId];
}

/**
 * Series del gráfico: una línea por economía, la base primero. En el WEO, los años de
 * proyección van en una segunda línea discontinua que arranca en el último dato histórico,
 * para que la continuidad no confunda una proyección con un dato publicado.
 */
export function historyChartSeries(history: MacroCountryHistory | null, order: readonly string[]): CountryChartSeries[] {
  if (!history) return [];
  const byCountry = new Map(history.series.map((row) => [row.country_id, row]));
  const series: CountryChartSeries[] = [];
  order.forEach((countryId, position) => {
    const row = byCountry.get(countryId);
    if (!row || row.points.length === 0) return;
    const color = COUNTRY_SERIES_COLORS[position % COUNTRY_SERIES_COLORS.length];
    const points = row.points
      .map((point) => ({ time: parseApiTimestampToUtcSeconds(point.timestamp), value: point.value, projection: point.is_projection }))
      .filter((point): point is { time: NonNullable<typeof point.time>; value: number; projection: boolean } => point.time !== null);
    const actual = points.filter((point) => !point.projection);
    const projected = points.filter((point) => point.projection);
    if (actual.length) {
      series.push({
        id: `${countryId}-actual`,
        label: row.label,
        color,
        type: "line",
        valueFormat: "percent",
        breakOnGaps: false,
        data: actual.map(({ time, value }) => ({ time, value })),
      });
    }
    if (projected.length) {
      const bridge = actual.length ? [actual[actual.length - 1]] : [];
      series.push({
        id: `${countryId}-projection`,
        label: `${row.label} (IMF projection)`,
        color,
        type: "line",
        lineStyle: "dashed",
        valueFormat: "percent",
        data: [...bridge, ...projected].map(({ time, value }) => ({ time, value })),
      });
    }
  });
  return series;
}

export function providerBadge(status: MacroCountryProviderStatus): ProvenanceBadgeData {
  return toProvenanceBadge(
    {
      source_provider: status.provider,
      freshness_label: status.freshness,
      retrieved_at: status.retrieved_at,
      warnings: status.warnings,
      transformation_note: status.vintage,
    },
    { qualityLabel: status.vintage ? shortVintage(status.vintage) : null },
  );
}

/** "World Economic Outlook (October 2026)" -> "WEO Oct 2026". */
export function shortVintage(vintage: string | null | undefined): string | null {
  if (!vintage) return null;
  const match = vintage.match(/World Economic Outlook \((\w+) (\d{4})\)/);
  if (match) return `WEO ${match[1].slice(0, 3)} ${match[2]}`;
  return vintage.length > 32 ? `${vintage.slice(0, 31)}…` : vintage;
}

/** Estado de procedencia agregado de la matriz: manda la peor fuente que respondió. */
export function matrixBadge(matrix: MacroCountryCompareMatrix): ProvenanceBadgeData {
  const order = ["unavailable", "stale", "cached", "live"];
  const states = matrix.providers.map((provider) => provider.freshness);
  const usable = states.filter((state) => state !== "unavailable");
  const worst = usable.length
    ? usable.reduce((left, right) => (order.indexOf(left) <= order.indexOf(right) ? left : right))
    : "unavailable";
  const partial = usable.length > 0 && usable.length < states.length;
  return toProvenanceBadge(
    {
      source_provider: "IMF · OECD · BIS · Eurostat",
      freshness_label: partial ? "stale" : worst,
      retrieved_at: matrix.retrieved_at,
      warnings: matrix.warnings,
      transformation_note: matrix.transformation_note,
    },
    { qualityLabel: partial ? "partial" : null },
  );
}

export function weoGroupLabel(matrix: MacroCountryCompareMatrix): string {
  const projection = matrix.indicators.some((indicator) => indicator.block === "weo" && indicator.is_projection);
  return `IMF WEO ${matrix.weo_year ?? ""}${projection ? " · projection" : ""}`.trim();
}

export function weoYearOptionLabel(year: number, matrix: MacroCountryCompareMatrix): string {
  const vintageYear = Number(matrix.weo_vintage?.match(/(\d{4})/)?.[1] ?? NaN);
  if (Number.isFinite(vintageYear) && year >= vintageYear) return `${year} proj.`;
  return String(year);
}
