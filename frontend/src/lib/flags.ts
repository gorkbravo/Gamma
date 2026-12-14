/* Banderas simplificadas en SVG (Macro › Trade Partners).

   Las banderas emoji no se dibujan en Windows (salen como dos letras), así que Gamma
   dibuja las suyas: formas planas en una caja de 30 × 20 (proporción 3:2), reconocibles
   a 16–28 px. Los escudos y emblemas complejos se reducen a su forma dominante. No son
   reproducciones oficiales: sirven para identificar la economía de un vistazo.

   Los colores son literales a propósito: una bandera es un dato con colores propios, no
   tema de la interfaz (el gate raw-colors solo vigila .svelte y primitives.css). */

export const FLAG_WIDTH = 30;
export const FLAG_HEIGHT = 20;

export type FlagShape =
  | { kind: "rect"; x: number; y: number; w: number; h: number; fill: string }
  | { kind: "circle"; cx: number; cy: number; r: number; fill: string; stroke?: string; strokeWidth?: number }
  | { kind: "path"; d: string; fill: string; stroke?: string; strokeWidth?: number };

// ── Paleta (aproximaciones habituales de los colores nacionales) ────────────
const RED = "#d52b1e";
const DARK_RED = "#b22234";
const WHITE = "#ffffff";
const BLUE = "#0039a6";
const NAVY = "#012169";
const GREEN = "#009246";
const DARK_GREEN = "#006c35";
const YELLOW = "#ffcd00";
const GOLD = "#fcd116";
const BLACK = "#1f1f1f";
const ORANGE = "#ff9933";
const SKY = "#75aadb";

// ── Constructores ───────────────────────────────────────────────────────────

function rect(x: number, y: number, w: number, h: number, fill: string): FlagShape {
  return { kind: "rect", x, y, w, h, fill };
}

function circle(cx: number, cy: number, r: number, fill: string, stroke?: string, strokeWidth?: number): FlagShape {
  return { kind: "circle", cx, cy, r, fill, stroke, strokeWidth };
}

function path(d: string, fill: string, stroke?: string, strokeWidth?: number): FlagShape {
  return { kind: "path", d, fill, stroke, strokeWidth };
}

/** Franjas horizontales; `weights` reparte la altura (por defecto, iguales). */
function horizontal(colors: string[], weights: number[] = colors.map(() => 1)): FlagShape[] {
  const total = weights.reduce((sum, weight) => sum + weight, 0);
  let y = 0;
  return colors.map((color, index) => {
    const h = (weights[index] / total) * FLAG_HEIGHT;
    const shape = rect(0, y, FLAG_WIDTH, h + 0.05, color);
    y += h;
    return shape;
  });
}

/** Franjas verticales iguales. */
function vertical(colors: string[]): FlagShape[] {
  const w = FLAG_WIDTH / colors.length;
  return colors.map((color, index) => rect(index * w, 0, w + 0.05, FLAG_HEIGHT, color));
}

/** Cruz nórdica, desplazada hacia el asta. */
function nordic(background: string, cross: string, inner?: string): FlagShape[] {
  const shapes = [rect(0, 0, FLAG_WIDTH, FLAG_HEIGHT, background), rect(8, 0, 5, 20, cross), rect(0, 7.5, 30, 5, cross)];
  if (inner) shapes.push(rect(9.5, 0, 2, 20, inner), rect(0, 9, 30, 2, inner));
  return shapes;
}

/** Estrella de `points` puntas como trazado cerrado. */
export function starPath(cx: number, cy: number, r: number, points = 5, innerRatio = 0.4, rotation = -90): string {
  const coords: string[] = [];
  for (let index = 0; index < points * 2; index += 1) {
    const radius = index % 2 === 0 ? r : r * innerRatio;
    const angle = ((rotation + (index * 180) / points) * Math.PI) / 180;
    coords.push(`${(cx + radius * Math.cos(angle)).toFixed(2)},${(cy + radius * Math.sin(angle)).toFixed(2)}`);
  }
  return `M${coords.join("L")}Z`;
}

function star(cx: number, cy: number, r: number, fill: string, points = 5): FlagShape {
  return path(starPath(cx, cy, r, points), fill);
}

/** Triángulo desde el asta, de ancho `depth`. */
function hoistTriangle(depth: number, fill: string): FlagShape {
  return path(`M0,0L${depth},10L0,20Z`, fill);
}

/** Union Jack reducido (también para cantones). */
function unionJack(scale = 1): FlagShape[] {
  const s = (value: number) => +(value * scale).toFixed(2);
  const w = s(30);
  const h = s(20);
  return [
    rect(0, 0, w, h, NAVY),
    path(`M0,0L${w},${h}M${w},0L0,${h}`, "none", WHITE, s(4)),
    path(`M0,0L${w},${h}M${w},0L0,${h}`, "none", "#c8102e", s(1.4)),
    rect(s(12), 0, s(6), h, WHITE),
    rect(0, s(7), w, s(6), WHITE),
    rect(s(13.2), 0, s(3.6), h, "#c8102e"),
    rect(0, s(8.2), w, s(3.6), "#c8102e"),
  ];
}

/** Anillo de estrellas (UE). */
function starRing(cx: number, cy: number, radius: number, count: number, size: number, fill: string): FlagShape[] {
  return Array.from({ length: count }, (_, index) => {
    const angle = (index / count) * Math.PI * 2 - Math.PI / 2;
    return star(cx + radius * Math.cos(angle), cy + radius * Math.sin(angle), size, fill);
  });
}

// Hoja de arce muy simplificada (Canadá), centrada en (15, 10).
const MAPLE_LEAF =
  "M15,3.2L16.2,5.6L17.6,4.9L17.1,8.2L19.1,6.3L19.6,7.6L21.6,7.2L20.9,9.4L22,10L18.3,12.8L18.8,14.3L15.4,13.8L15.4,16.8L14.6,16.8L14.6,13.8L11.2,14.3L11.7,12.8L8,10L9.1,9.4L8.4,7.2L10.4,7.6L10.9,6.3L12.9,8.2L12.4,4.9L13.8,5.6Z";

// ── Catálogo ────────────────────────────────────────────────────────────────

const FLAGS: Record<string, FlagShape[]> = {
  US: [
    ...horizontal(Array.from({ length: 13 }, (_, index) => (index % 2 === 0 ? DARK_RED : WHITE))),
    rect(0, 0, 13, 10.8, "#3c3b6e"),
    ...[2.2, 5.4, 8.6].flatMap((y) => [2.2, 5.2, 8.2, 11.2].map((x) => star(x - 0.6, y, 0.9, WHITE))),
  ],
  EU: [rect(0, 0, 30, 20, "#003399"), ...starRing(15, 10, 6, 12, 1.05, YELLOW)],
  CN: [
    rect(0, 0, 30, 20, "#de2910"),
    star(5, 5, 3, "#ffde00"),
    star(10, 2, 1, "#ffde00"),
    star(12, 4, 1, "#ffde00"),
    star(12, 7, 1, "#ffde00"),
    star(10, 9, 1, "#ffde00"),
  ],
  JP: [rect(0, 0, 30, 20, WHITE), circle(15, 10, 6, "#bc002d")],
  DE: horizontal([BLACK, "#dd0000", "#ffce00"]),
  GB: unionJack(),
  UK: unionJack(),
  FR: vertical(["#0055a4", WHITE, "#ef4135"]),
  IT: vertical([GREEN, WHITE, "#ce2b37"]),
  ES: [...horizontal(["#aa151b", "#f1bf00", "#aa151b"], [1, 2, 1]), rect(6, 7.5, 3.5, 5, "#aa151b")],
  CA: [rect(0, 0, 30, 20, WHITE), rect(0, 0, 7.5, 20, RED), rect(22.5, 0, 7.5, 20, RED), path(MAPLE_LEAF, RED)],
  MX: [
    ...vertical(["#006847", WHITE, "#ce1126"]),
    circle(15, 10, 3, "#8c6239"),
    path("M12.6,11.6Q15,14.4 17.4,11.6", "none", "#006847", 0.9),
  ],
  KR: [
    rect(0, 0, 30, 20, WHITE),
    path("M10,10A5,5 0 0 1 20,10A2.5,2.5 0 0 1 15,10A2.5,2.5 0 0 0 10,10Z", "#cd2e3a"),
    path("M10,10A5,5 0 0 0 20,10A2.5,2.5 0 0 0 15,10A2.5,2.5 0 0 1 10,10Z", "#0047a0"),
    path("M3.6,5.2L6.4,2.4M4.4,6L7.2,3.2M5.2,6.8L8,4", "none", BLACK, 0.6),
    path("M22,4L24.8,6.8M22.8,3.2L25.6,6M23.6,2.4L26.4,5.2", "none", BLACK, 0.6),
    path("M3.6,14.8L6.4,17.6M4.4,14L7.2,16.8M5.2,13.2L8,16", "none", BLACK, 0.6),
    path("M22,16L24.8,13.2M22.8,16.8L25.6,14M23.6,17.6L26.4,14.8", "none", BLACK, 0.6),
  ],
  IN: [...horizontal([ORANGE, WHITE, "#138808"]), circle(15, 10, 2.6, "none", "#000080", 0.7), circle(15, 10, 0.6, "#000080")],
  BR: [
    rect(0, 0, 30, 20, "#009c3b"),
    path("M15,2.2L27.4,10L15,17.8L2.6,10Z", "#ffdf00"),
    circle(15, 10, 4.6, "#002776"),
    path("M10.6,9.2Q15,8 19.4,10.8", "none", WHITE, 0.8),
  ],
  AU: [
    rect(0, 0, 30, 20, "#00008b"),
    ...unionJack(0.5),
    star(7.5, 15, 2.2, WHITE, 7),
    star(22.5, 4, 1, WHITE, 7),
    star(19, 9, 1, WHITE, 7),
    star(25.5, 8, 1, WHITE, 7),
    star(22.5, 16, 1.1, WHITE, 7),
  ],
  NZ: [
    rect(0, 0, 30, 20, "#00247d"),
    ...unionJack(0.5),
    star(22.5, 5, 1.2, "#cc142b"),
    star(20, 10, 1.2, "#cc142b"),
    star(25, 9, 1.2, "#cc142b"),
    star(22.5, 15.5, 1.3, "#cc142b"),
  ],
  CH: [rect(0, 0, 30, 20, "#da291c"), rect(13.5, 4.5, 3, 11, WHITE), rect(9.5, 8.5, 11, 3, WHITE)],
  TW: [rect(0, 0, 30, 20, "#fe0000"), rect(0, 0, 15, 10, "#000095"), circle(7.5, 5, 2.4, WHITE), star(7.5, 5, 3.6, WHITE, 12)],
  VN: [rect(0, 0, 30, 20, "#da251d"), star(15, 10.5, 5.5, "#ffff00")],
  NL: horizontal(["#ae1c28", WHITE, "#21468b"]),
  BE: vertical([BLACK, "#fae042", "#ed2939"]),
  IE: vertical([GREEN, WHITE, ORANGE]),
  AT: horizontal(["#ed2939", WHITE, "#ed2939"]),
  PL: horizontal([WHITE, "#dc143c"]),
  SE: nordic("#006aa7", "#fecc00"),
  NO: nordic("#ba0c2f", WHITE, "#00205b"),
  DK: nordic("#c8102e", WHITE),
  FI: nordic(WHITE, "#002f6c"),
  PT: [rect(0, 0, 12, 20, "#006600"), rect(12, 0, 18, 20, "#ff0000"), circle(12, 10, 3.6, "#ffcc00"), circle(12, 10, 2.2, WHITE, "#ff0000", 0.8)],
  GR: [
    ...horizontal(Array.from({ length: 9 }, (_, index) => (index % 2 === 0 ? "#0d5eaf" : WHITE))),
    rect(0, 0, 11.1, 11.1, "#0d5eaf"),
    rect(4.45, 0, 2.2, 11.1, WHITE),
    rect(0, 4.45, 11.1, 2.2, WHITE),
  ],
  CZ: [rect(0, 0, 30, 10, WHITE), rect(0, 10, 30, 10, "#d7141a"), hoistTriangle(15, "#11457e")],
  SK: [...horizontal([WHITE, "#0b4ea2", "#ee1c25"]), path("M6,5.5H13V12Q9.5,15.5 6,12Z", "#ee1c25", WHITE, 0.6)],
  HU: horizontal(["#ce2939", WHITE, "#477050"]),
  RO: vertical(["#002b7f", "#fcd116", "#ce1126"]),
  BG: horizontal([WHITE, "#00966e", "#d62612"]),
  HR: [...horizontal(["#ff0000", WHITE, "#171796"]), path("M12.5,6H17.5V11Q15,14 12.5,11Z", "#ff0000", WHITE, 0.5)],
  SI: [...horizontal([WHITE, "#005da4", "#ed1c24"]), path("M6,4H11V9Q8.5,11.5 6,9Z", "#005da4", "#ed1c24", 0.5)],
  LU: horizontal(["#ed2939", WHITE, "#00a1de"]),
  LT: horizontal(["#fdb913", "#006a44", "#c1272d"]),
  LV: horizontal(["#9e3039", WHITE, "#9e3039"], [2, 1, 2]),
  EE: horizontal(["#0072ce", BLACK, WHITE]),
  CY: [rect(0, 0, 30, 20, WHITE), path("M8,8L12,6L19,6.5L22,8.5L18,11L12,10.5Z", "#d57800")],
  MT: [rect(0, 0, 15, 20, WHITE), rect(15, 0, 15, 20, "#cf142b"), rect(2.5, 2.5, 3, 3, "#a0a0a0")],
  RU: horizontal([WHITE, "#0039a6", "#d52b1e"]),
  UA: horizontal(["#0057b7", "#ffd700"]),
  TR: [rect(0, 0, 30, 20, "#e30a17"), circle(11, 10, 5, WHITE), circle(12.3, 10, 4, "#e30a17"), star(17, 10, 2.4, WHITE)],
  IL: [
    rect(0, 0, 30, 20, WHITE),
    rect(0, 2, 30, 2.6, "#0038b8"),
    rect(0, 15.4, 30, 2.6, "#0038b8"),
    path("M15,6.2L18.3,12H11.7ZM15,13.8L11.7,8H18.3Z", "none", "#0038b8", 0.8),
  ],
  SA: [rect(0, 0, 30, 20, DARK_GREEN), rect(8, 6.5, 14, 2.4, WHITE), rect(9, 12.2, 12, 1, WHITE)],
  AE: [...horizontal(["#00732f", WHITE, BLACK]), rect(0, 0, 8, 20, "#ff0000")],
  QA: [rect(0, 0, 30, 20, "#8a1538"), path("M0,0H9L11.5,1.1L9,2.2L11.5,3.3L9,4.4L11.5,5.5L9,6.6L11.5,7.7L9,8.8L11.5,10L9,11.1L11.5,12.2L9,13.3L11.5,14.4L9,15.5L11.5,16.6L9,17.7L11.5,18.8L9,20H0Z", WHITE)],
  KW: [...horizontal(["#007a3d", WHITE, "#ce1126"]), path("M0,0L7.5,6.7V13.3L0,20Z", BLACK)],
  OM: [...horizontal([WHITE, "#db161b", "#008000"]), rect(0, 0, 8, 20, "#db161b")],
  IQ: [...horizontal(["#ce1126", WHITE, BLACK]), path("M10,9.2H20V10.8H10Z", "#007a3d")],
  IR: [...horizontal(["#239f40", WHITE, "#da0000"]), circle(15, 10, 1.8, "none", "#da0000", 0.7)],
  EG: [...horizontal(["#ce1126", WHITE, BLACK]), circle(15, 10, 1.6, "#c09300")],
  ZA: [
    rect(0, 0, 30, 20, WHITE),
    rect(0, 0, 30, 6.7, "#e03c31"),
    rect(0, 13.3, 30, 6.7, "#001489"),
    path("M0,0L13,10L0,20", "none", WHITE, 4.4),
    path("M0,1.5L13,10L30,10M13,10L0,18.5", "none", "#007749", 2.8),
    path("M0,3.5L8.7,10L0,16.5Z", "#ffb81c"),
    path("M0,5.2L6.5,10L0,14.8Z", BLACK),
  ],
  NG: vertical(["#008751", WHITE, "#008751"]),
  MA: [rect(0, 0, 30, 20, "#c1272d"), path(starPath(15, 10.4, 4.4, 5, 0.38), "none", "#006233", 0.8)],
  DZ: [rect(0, 0, 15, 20, "#006633"), rect(15, 0, 15, 20, WHITE), circle(15.5, 10, 4.2, "#d21034"), circle(16.6, 10, 3.4, WHITE), star(17.6, 10, 2, "#d21034")],
  KZ: [rect(0, 0, 30, 20, "#00afca"), circle(15, 9, 3.6, "#fec50c"), rect(2, 2, 1.4, 16, "#fec50c")],
  PK: [rect(0, 0, 30, 20, "#01411c"), rect(0, 0, 7.5, 20, WHITE), circle(18.5, 10, 5, WHITE), circle(19.8, 9, 4.2, "#01411c"), star(21.5, 7.5, 1.8, WHITE)],
  BD: [rect(0, 0, 30, 20, "#006a4e"), circle(13.5, 10, 5, "#f42a41")],
  LK: [rect(0, 0, 30, 20, "#ffb700"), rect(2, 2, 3, 16, "#005f56"), rect(5, 2, 3, 16, "#eb7400"), rect(9.5, 2, 18.5, 16, "#8d153a")],
  TH: horizontal(["#a51931", WHITE, "#2d2a4a", WHITE, "#a51931"], [1, 1, 2, 1, 1]),
  MY: [
    ...horizontal(Array.from({ length: 14 }, (_, index) => (index % 2 === 0 ? "#cc0001" : WHITE))),
    rect(0, 0, 15, 11.4, "#010066"),
    circle(6, 5.7, 3.6, "#ffcc00"),
    circle(7.2, 5.7, 3, "#010066"),
    star(11.2, 5.7, 2.2, "#ffcc00", 14),
  ],
  SG: [rect(0, 0, 30, 10, "#ef3340"), rect(0, 10, 30, 10, WHITE), circle(6, 5, 3.2, WHITE), circle(7.2, 5, 3, "#ef3340")],
  ID: horizontal(["#ff0000", WHITE]),
  PH: [rect(0, 0, 30, 10, "#0038a8"), rect(0, 10, 30, 10, "#ce1126"), hoistTriangle(17.3, WHITE), circle(5.8, 10, 2.2, "#fcd116")],
  HK: [rect(0, 0, 30, 20, "#de2910"), ...[0, 72, 144, 216, 288].map((angle) => {
    const radians = ((angle - 90) * Math.PI) / 180;
    return circle(15 + 3 * Math.cos(radians), 10 + 3 * Math.sin(radians), 2, WHITE);
  }), circle(15, 10, 0.9, "#de2910")],
  MO: [rect(0, 0, 30, 20, "#00785e"), circle(15, 11, 3.6, WHITE), star(15, 5, 1.4, "#fbd116")],
  KH: [...horizontal(["#032ea1", "#e00025", "#032ea1"], [1, 2, 1]), rect(11.5, 8, 7, 4.5, WHITE)],
  MM: [...horizontal(["#fecb00", "#34b233", "#ea2839"]), star(15, 10.6, 6.5, WHITE)],
  AR: [...horizontal([SKY, WHITE, SKY]), circle(15, 10, 2, "#f6b40e")],
  CL: [rect(0, 0, 30, 10, WHITE), rect(0, 10, 30, 10, "#d52b1e"), rect(0, 0, 10, 10, "#0039a6"), star(5, 5, 2.6, WHITE)],
  CO: horizontal(["#fcd116", "#003893", "#ce1126"], [2, 1, 1]),
  PE: vertical(["#d91023", WHITE, "#d91023"]),
  EC: [...horizontal(["#ffdd00", "#034ea2", "#ed1c24"], [2, 1, 1]), circle(15, 10, 2.6, "#8c6239")],
  VE: [...horizontal(["#ffcc00", "#00247d", "#cf142b"]), ...starRing(15, 12.6, 4, 8, 0.8, WHITE).slice(0, 8)],
  UY: [
    ...horizontal(Array.from({ length: 9 }, (_, index) => (index % 2 === 0 ? WHITE : "#0038a8"))),
    rect(0, 0, 11.1, 11.1, WHITE),
    star(5.55, 5.55, 3.6, "#fcd116", 16),
    circle(5.55, 5.55, 2, "#fcd116"),
  ],
  PY: [...horizontal(["#d52b1e", WHITE, "#0038a8"]), circle(15, 10, 2, "none", "#009b3a", 0.6)],
  BO: horizontal(["#d52b1e", "#f9e300", "#007934"]),
  CR: horizontal(["#002b7f", WHITE, "#ce1126", WHITE, "#002b7f"], [1, 1, 2, 1, 1]),
  PA: [rect(0, 0, 15, 10, WHITE), rect(15, 0, 15, 10, "#da121a"), rect(0, 10, 15, 10, "#072357"), rect(15, 10, 15, 10, WHITE), star(7.5, 5, 2.4, "#072357"), star(22.5, 15, 2.4, "#da121a")],
  DO: [rect(0, 0, 30, 20, WHITE), rect(0, 0, 13, 8, "#002d62"), rect(17, 0, 13, 8, "#ce1126"), rect(0, 12, 13, 8, "#ce1126"), rect(17, 12, 13, 8, "#002d62")],
  GT: vertical(["#4997d0", WHITE, "#4997d0"]),
  CU: [...horizontal(Array.from({ length: 5 }, (_, index) => (index % 2 === 0 ? "#002a8f" : WHITE))), hoistTriangle(13, "#cf142b"), star(4.6, 10, 2.6, WHITE)],
  IS: nordic("#02529c", WHITE, "#dc1e35"),
  RS: [...horizontal(["#c6363c", "#0c4076", WHITE]), path("M8,4H13V10Q10.5,13 8,10Z", "#c6363c", WHITE, 0.5)],
  BY: [...horizontal(["#c8313e", "#4aa657"], [2, 1]), rect(0, 0, 3.2, 20, WHITE)],
  GE: [rect(0, 0, 30, 20, WHITE), rect(13, 0, 4, 20, "#ff0000"), rect(0, 8, 30, 4, "#ff0000")],
  AZ: horizontal(["#00b5e2", "#ef3340", "#509e2f"]),
  UZ: horizontal(["#0099b5", WHITE, "#1eb53a"]),
  KE: [...horizontal([BLACK, "#bb0000", "#006600"]), rect(0, 6.2, 30, 0.8, WHITE), rect(0, 13, 30, 0.8, WHITE), path("M15,3.5Q19,10 15,16.5Q11,10 15,3.5Z", "#bb0000", BLACK, 0.6)],
  ET: [...horizontal(["#078930", "#fcdd09", "#da121a"]), circle(15, 10, 3.4, "#0f47af"), star(15, 10, 2.4, "#fcdd09")],
  GH: [...horizontal(["#ce1126", "#fcd116", "#006b3f"]), star(15, 10, 3, BLACK)],
  CI: vertical(["#f77f00", WHITE, "#009e60"]),
  AO: [...horizontal(["#cc092f", BLACK]), circle(15, 10, 3, "none", "#ffcb00", 0.9)],
  TN: [rect(0, 0, 30, 20, "#e70013"), circle(15, 10, 5, WHITE), circle(15.4, 10, 3.6, "#e70013"), circle(16.4, 10, 2.9, WHITE), star(16.4, 10, 1.9, "#e70013")],
  LY: [...horizontal(["#e70013", BLACK, "#239e46"], [1, 2, 1]), circle(14.5, 10, 2.6, WHITE), circle(15.3, 10, 2.1, BLACK)],
  JO: [...horizontal([BLACK, WHITE, "#007a3d"]), path("M0,0L14,10L0,20Z", "#ce1126"), star(5, 10, 1.4, WHITE, 7)],
  LB: [...horizontal(["#ed1c24", WHITE, "#ed1c24"], [1, 2, 1]), path("M15,5L19,14H11Z", "#00a650")],
  BH: [rect(0, 0, 30, 20, "#ce1126"), path("M0,0H9L12,2L9,4L12,6L9,8L12,10L9,12L12,14L9,16L12,18L9,20H0Z", WHITE)],
  MN: [...vertical(["#c4272f", "#015197", "#c4272f"]), rect(4, 5, 2, 10, "#f9cf02")],
  NP: [rect(0, 0, 30, 20, WHITE), path("M8,1L20,11H12L20,19H8Z", "#dc143c", "#003893", 0.8)],
  WORLD: [
    rect(0, 0, 30, 20, "#2e6f9e"),
    circle(15, 10, 7.4, "#4a90c2", "#d8e8f3", 0.7),
    path("M15,2.6V17.4M7.6,10H22.4", "none", "#d8e8f3", 0.6),
    path("M15,2.6Q10.4,10 15,17.4M15,2.6Q19.6,10 15,17.4", "none", "#d8e8f3", 0.6),
    path("M8.6,6.4Q15,8.2 21.4,6.4M8.6,13.6Q15,11.8 21.4,13.6", "none", "#d8e8f3", 0.6),
  ],
};

// Alias de códigos que usa Gamma (región "Global", zona euro de Country Compare).
const ALIASES: Record<string, string> = { GLOBAL: "WORLD", EA: "EU", EZ: "EU", EURO: "EU", W00: "WORLD" };

/** Formas de la bandera del código (ISO 3166 alfa-2, "EU" o "WORLD"); null si no hay dibujo. */
export function flagShapes(code: string | null | undefined): FlagShape[] | null {
  if (!code) return null;
  const key = code.trim().toUpperCase();
  return FLAGS[ALIASES[key] ?? key] ?? null;
}

/** Texto del recuadro de reserva cuando no hay dibujo: el propio código, en mayúsculas. */
export function flagFallbackLabel(code: string | null | undefined): string {
  const key = (code ?? "").trim().toUpperCase();
  return key ? key.slice(0, 3) : "?";
}

export const FLAG_CODES: readonly string[] = Object.keys(FLAGS);

let clipCounter = 0;

/** Identificador único para el clipPath de una bandera anidada en otro SVG. */
export function nextFlagClipId(): string {
  clipCounter += 1;
  return `gamma-flag-clip-${clipCounter}`;
}
