/* Macro › Trade Partners V2: formatos, geometría del diagrama radial y contenido del tooltip.

   La red llega de GET /macro/trade-partners (FMI IMTS, comercio de bienes, 12 meses). Aquí no
   se calcula ningún dato económico nuevo: solo se da forma a lo que ya trae la respuesta. */

import type {
  MacroContextState,
  MacroTradeMonth,
  MacroTradeNetwork,
  MacroTradePartnerLink,
} from "../api/types";
import { toProvenanceBadge, type ProvenanceBadgeData } from "../provenance";

export const PARTNER_COUNT_OPTIONS = [8, 12, 16, 20] as const;
export const DEFAULT_PARTNER_COUNT = 12;

/** Declarante por defecto para cada región de Macro. */
export const REGION_REPORTER: Record<MacroContextState["region"], string> = { US: "US", EU: "EU", Global: "WORLD" };

const MINUS = "−";
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// ── Formatos ────────────────────────────────────────────────────────────────

/** "$380.3bn", "$1.21tn", "$450m"; "N/A" sin dato. Los importes llegan en miles de millones. */
export function formatUsdBn(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "N/A";
  const sign = value < 0 ? MINUS : "";
  const magnitude = Math.abs(value);
  if (magnitude >= 1000) return `${sign}$${(magnitude / 1000).toFixed(2)}tn`;
  if (magnitude >= 10) return `${sign}$${magnitude.toFixed(1)}bn`;
  if (magnitude >= 1) return `${sign}$${magnitude.toFixed(2)}bn`;
  return `${sign}$${Math.round(magnitude * 1000)}m`;
}

/** Saldo con signo explícito: "+$152.9bn" / "−$224.3bn". */
export function formatBalance(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "N/A";
  return value > 0 ? `+${formatUsdBn(value)}` : formatUsdBn(value);
}

/** Proporción (0–1) como porcentaje: "16.5%", "<0.1%". */
export function formatShare(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "N/A";
  const percent = value * 100;
  if (percent > 0 && percent < 10 ** -digits) return `<${(10 ** -digits).toFixed(digits)}%`;
  return `${percent.toFixed(digits)}%`;
}

/** Variación (0–1) con signo verdadero: "+5.9%" / "−24.5%"; null sin comparación. */
export function formatChange(value: number | null | undefined, digits = 1): string | null {
  if (value === null || value === undefined || !Number.isFinite(value)) return null;
  const percent = value * 100;
  const text = Math.abs(percent).toFixed(digits);
  if (Number(text) === 0) return `0.${"0".repeat(digits)}%`;
  return `${percent > 0 ? "+" : MINUS}${text}%`;
}

export type Tone = "positive" | "negative" | "neutral";

export function toneFor(value: number | null | undefined): Tone {
  if (value === null || value === undefined || !Number.isFinite(value) || value === 0) return "neutral";
  return value > 0 ? "positive" : "negative";
}

/** "2026-08" -> "Aug 2026". */
export function monthLabel(period: string | null | undefined): string {
  const match = period?.match(/^(\d{4})-(\d{2})$/);
  if (!match) return period ?? "";
  return `${MONTHS[Number(match[2]) - 1] ?? match[2]} ${match[1]}`;
}

/** Concentración HHI con su lectura habitual (umbrales de las guías de competencia de EE. UU.). */
export function hhiBand(hhi: number | null | undefined): string | null {
  if (hhi === null || hhi === undefined) return null;
  if (hhi < 1000) return "diversified";
  if (hhi < 1800) return "moderate";
  return "concentrated";
}

// ── Geometría del diagrama ──────────────────────────────────────────────────

export interface NetworkGeometry {
  width: number;
  height: number;
  ring: number;
  hubRadius: number;
}

export const NETWORK_GEOMETRY: NetworkGeometry = { width: 760, height: 580, ring: 212, hubRadius: 30 };

export interface NetworkNode {
  partner: MacroTradePartnerLink;
  code: string;
  x: number;
  y: number;
  r: number;
  /** Ángulo en grados (0 = derecha, sentido horario). */
  angle: number;
  labelX: number;
  labelY: number;
  anchor: "start" | "middle" | "end";
  /** Cinta de exportaciones (declarante -> socio) y de importaciones (socio -> declarante). */
  exportPath: string;
  importPath: string;
  /** Punto medio de la cinta: ancla del tooltip con teclado. */
  midX: number;
  midY: number;
}

const MIN_NODE = 10;
const MAX_NODE = 19;
const MIN_RIBBON = 2;
const MAX_RIBBON = 30;
const HUB_TAPER = 0.34;
const BEND = 0.1;

function point(x: number, y: number): string {
  return `${x.toFixed(1)},${y.toFixed(1)}`;
}

/** Banda entre dos desplazamientos laterales de una curva cuadrática S -> C -> E. */
function band(
  start: [number, number],
  control: [number, number],
  end: [number, number],
  normal: [number, number],
  offsets: { start: [number, number]; control: [number, number]; end: [number, number] },
): string {
  const at = (base: [number, number], offset: number) => point(base[0] + normal[0] * offset, base[1] + normal[1] * offset);
  return [
    `M${at(start, offsets.start[0])}`,
    `Q${at(control, offsets.control[0])} ${at(end, offsets.end[0])}`,
    `L${at(end, offsets.end[1])}`,
    `Q${at(control, offsets.control[1])} ${at(start, offsets.start[1])}`,
    "Z",
  ].join("");
}

/**
 * Coloca los socios en un anillo, por rango y en sentido horario desde arriba. Cada socio
 * tiene una cinta desde el centro cuyo ancho en su extremo es proporcional al comercio total
 * (lineal, comparable entre socios) y se estrecha hacia el centro. La cinta se parte en dos a
 * lo largo: exportaciones a un lado e importaciones al otro, en proporción a cada flujo, de
 * modo que la asimetría muestra el saldo.
 */
export function networkLayout(partners: MacroTradePartnerLink[], geometry: NetworkGeometry = NETWORK_GEOMETRY): NetworkNode[] {
  const cx = geometry.width / 2;
  const cy = geometry.height / 2;
  const totals = partners.map((partner) => Math.max(0, partner.total ?? 0));
  const maxTotal = Math.max(...totals, 1e-9);
  const count = Math.max(partners.length, 1);

  return partners.map((partner, index) => {
    const total = totals[index];
    const scale = total / maxTotal;
    const angle = -90 + (360 / count) * index;
    const radians = (angle * Math.PI) / 180;
    const unit: [number, number] = [Math.cos(radians), Math.sin(radians)];
    const normal: [number, number] = [-unit[1], unit[0]];
    const r = MIN_NODE + (MAX_NODE - MIN_NODE) * Math.sqrt(scale);
    const x = cx + unit[0] * geometry.ring;
    const y = cy + unit[1] * geometry.ring;

    const start: [number, number] = [cx + unit[0] * (geometry.hubRadius + 2), cy + unit[1] * (geometry.hubRadius + 2)];
    const end: [number, number] = [x - unit[0] * (r + 3), y - unit[1] * (r + 3)];
    const length = Math.hypot(end[0] - start[0], end[1] - start[1]);
    const control: [number, number] = [
      (start[0] + end[0]) / 2 + normal[0] * length * BEND,
      (start[1] + end[1]) / 2 + normal[1] * length * BEND,
    ];

    const widthEnd = MIN_RIBBON + (MAX_RIBBON - MIN_RIBBON) * scale;
    const widthStart = Math.max(1.2, widthEnd * HUB_TAPER);
    const widthControl = (widthStart + widthEnd) / 2;
    const exportsShare = total > 0 ? Math.min(1, Math.max(0, (partner.exports ?? 0) / total)) : 0.5;
    // Desplazamientos laterales [borde, división] a lo ancho de la cinta en cada punto.
    const split = (width: number): [number, number, number] => [-width / 2, -width / 2 + width * exportsShare, width / 2];
    const [s0, s1, s2] = split(widthStart);
    const [c0, c1, c2] = split(widthControl);
    const [e0, e1, e2] = split(widthEnd);

    const labelRadius = geometry.ring + r + 9;
    const labelX = cx + unit[0] * labelRadius;
    const labelY = cy + unit[1] * labelRadius;
    const anchor = unit[0] > 0.3 ? "start" : unit[0] < -0.3 ? "end" : "middle";
    // Arriba, la etiqueta sube para no pisar la bandera; abajo, baja.
    const labelShift = unit[1] < -0.6 ? -12 : unit[1] > 0.6 ? 6 : -3;

    return {
      partner,
      code: partner.partner_code,
      x,
      y,
      r,
      angle,
      labelX,
      labelY: labelY + labelShift,
      anchor,
      exportPath: band(start, control, end, normal, { start: [s0, s1], control: [c0, c1], end: [e0, e1] }),
      importPath: band(start, control, end, normal, { start: [s1, s2], control: [c1, c2], end: [e1, e2] }),
      midX: control[0],
      midY: control[1],
    };
  });
}

// ── Series cortas (tooltip, tabla, panel de relación) ───────────────────────

export interface FlowLine {
  exports: string;
  imports: string;
  max: number;
  first: string | null;
  last: string | null;
}

/** Dos polilíneas (exportaciones e importaciones mensuales) en una caja `width` × `height`. */
export function flowLines(history: MacroTradeMonth[], width: number, height: number, pad = 2): FlowLine | null {
  const rows = history.filter((row) => row.exports !== null || row.imports !== null);
  if (rows.length < 2) return null;
  const max = Math.max(...rows.flatMap((row) => [row.exports ?? 0, row.imports ?? 0]), 1e-9);
  const step = (width - pad * 2) / (rows.length - 1);
  const line = (pick: (row: MacroTradeMonth) => number | null) =>
    rows
      .map((row, index) => {
        const value = pick(row);
        if (value === null) return null;
        return point(pad + index * step, pad + (1 - value / max) * (height - pad * 2));
      })
      .filter((item): item is string => item !== null)
      .join(" ");
  return {
    exports: line((row) => row.exports),
    imports: line((row) => row.imports),
    max,
    first: rows[0]?.period ?? null,
    last: rows.at(-1)?.period ?? null,
  };
}

/** Comercio total mensual, para la sparkline de la tabla. */
export function monthlyTotals(history: MacroTradeMonth[]): number[] {
  return history
    .filter((row) => row.exports !== null || row.imports !== null)
    .map((row) => (row.exports ?? 0) + (row.imports ?? 0));
}

// ── Textos de la relación ───────────────────────────────────────────────────

/** "United States – China". */
export function pairLabel(network: MacroTradeNetwork, partner: MacroTradePartnerLink): string {
  return `${network.reporter.label} – ${partner.partner_name}`;
}

/** Nombre corto para las etiquetas del diagrama. */
export function shortName(name: string): string {
  const short: Record<string, string> = {
    "United States": "United States",
    "United Kingdom": "UK",
    "United Arab Emirates": "UAE",
    "South Korea": "S. Korea",
    "Hong Kong": "Hong Kong",
    "Saudi Arabia": "Saudi Arabia",
    "Czech Republic": "Czechia",
    "Russian Federation": "Russia",
  };
  if (short[name]) return short[name];
  return name.length > 14 ? `${name.slice(0, 13)}…` : name;
}

export interface MirrorLine {
  label: string;
  partnerValue: string;
  reporterValue: string;
  gap: string | null;
  tone: Tone;
}

/** Cómo declara el socio la misma relación, frente a la declarante. */
export function mirrorLines(network: MacroTradeNetwork, partner: MacroTradePartnerLink): MirrorLine[] {
  const mirror = partner.mirror;
  if (!mirror) return [];
  const lines: MirrorLine[] = [];
  if (mirror.partner_reported_exports !== null) {
    lines.push({
      label: `${partner.partner_name} exports to ${network.reporter.label}`,
      partnerValue: formatUsdBn(mirror.partner_reported_exports),
      reporterValue: formatUsdBn(partner.imports),
      gap: formatChange(mirror.imports_gap),
      tone: "neutral",
    });
  }
  if (mirror.partner_reported_imports !== null) {
    lines.push({
      label: `${partner.partner_name} imports from ${network.reporter.label}`,
      partnerValue: formatUsdBn(mirror.partner_reported_imports),
      reporterValue: formatUsdBn(partner.exports),
      gap: formatChange(mirror.exports_gap),
      tone: "neutral",
    });
  }
  return lines;
}

/** Lectura accesible de una relación, para el aria-label del nodo. */
export function relationshipSummary(network: MacroTradeNetwork, partner: MacroTradePartnerLink): string {
  const parts = [
    `${pairLabel(network, partner)}, rank ${partner.rank}`,
    `total ${formatUsdBn(partner.total)}`,
    `exports ${formatUsdBn(partner.exports)}`,
    `imports ${formatUsdBn(partner.imports)}`,
    `balance ${formatBalance(partner.balance)}`,
    `${formatShare(partner.share_of_total)} of ${network.reporter.label} trade`,
  ];
  const change = formatChange(partner.total_yoy);
  if (change) parts.push(`${change} on the year`);
  return parts.join(", ");
}

// ── Procedencia ─────────────────────────────────────────────────────────────

/** Estado agregado: manda la peor fuente que respondió; "partial" si alguna faltó. */
export function networkBadge(network: MacroTradeNetwork): ProvenanceBadgeData {
  const order = ["unavailable", "stale", "cached", "live"];
  const states = network.providers.map((provider) => provider.freshness);
  const usable = states.filter((state) => state !== "unavailable");
  const worst = usable.length
    ? usable.reduce((left, right) => (order.indexOf(left) <= order.indexOf(right) ? left : right))
    : "unavailable";
  const partial = usable.length > 0 && usable.length < states.length;
  return toProvenanceBadge(
    {
      source_provider: "IMF IMTS",
      freshness_label: partial ? "stale" : worst,
      retrieved_at: network.retrieved_at,
      warnings: network.warnings,
      transformation_note: network.transformation_note,
    },
    { qualityLabel: partial ? "partial" : null },
  );
}

// ── Estado de sesión ────────────────────────────────────────────────────────
// Se conserva al cambiar de modo dentro de Macro; si la región cambió entre medias, manda la región.

export interface TradePartnersSessionState {
  region: MacroContextState["region"];
  reporterId: string;
  partnerCount: number;
  pinnedCode: string | null;
}

let sessionState: TradePartnersSessionState | null = null;

export function rememberTradePartnersSession(state: TradePartnersSessionState): void {
  sessionState = { ...state };
}

export function recallTradePartnersSession(region: MacroContextState["region"]): TradePartnersSessionState | null {
  if (!sessionState || sessionState.region !== region) return null;
  return { ...sessionState };
}

export function resetTradePartnersSession(): void {
  sessionState = null;
}
