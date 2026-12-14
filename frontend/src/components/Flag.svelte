<script lang="ts">
  /* Bandera simplificada (lib/flags.ts). Sirve igual en línea con el texto que anidada en
     otro SVG (pasa x/y): siempre es un <svg> propio, así el espacio de nombres es correcto
     en ambos casos. Sin dibujo para el código, un recuadro con el código hace de reserva. */
  import { FLAG_HEIGHT, FLAG_WIDTH, flagFallbackLabel, flagShapes, nextFlagClipId } from "../lib/flags";

  /** ISO 3166 alfa-2, "EU" o "WORLD". */
  export let code: string | null = null;
  /** Nombre accesible; sin él (o con decorative) la bandera queda fuera del árbol accesible. */
  export let label: string | null = null;
  export let decorative = true;
  /** Alto en px (en unidades del SVG padre cuando va anidada). */
  export let size = 14;
  export let shape: "rect" | "round" = "rect";
  /** Posición dentro de un SVG padre (esquina superior izquierda). */
  export let x: number | null = null;
  export let y: number | null = null;

  const clipId = nextFlagClipId();

  $: shapes = flagShapes(code);
  $: round = shape === "round";
  $: width = round ? size : (size * FLAG_WIDTH) / FLAG_HEIGHT;
  $: viewBox = round ? "5 0 20 20" : `0 0 ${FLAG_WIDTH} ${FLAG_HEIGHT}`;
  $: hidden = decorative || !label;
</script>

<svg
  class="flag"
  class:is-round={round}
  x={x ?? undefined}
  y={y ?? undefined}
  {width}
  height={size}
  {viewBox}
  role={hidden ? undefined : "img"}
  aria-hidden={hidden ? "true" : undefined}
  aria-label={hidden ? undefined : label}
  focusable="false"
>
  <defs>
    <clipPath id={clipId}>
      {#if round}
        <circle cx="15" cy="10" r="10" />
      {:else}
        <rect x="0" y="0" width={FLAG_WIDTH} height={FLAG_HEIGHT} rx="2.6" />
      {/if}
    </clipPath>
  </defs>
  <g clip-path={`url(#${clipId})`}>
    {#if shapes}
      {#each shapes as item}
        {#if item.kind === "rect"}
          <rect x={item.x} y={item.y} width={item.w} height={item.h} fill={item.fill} />
        {:else if item.kind === "circle"}
          <circle cx={item.cx} cy={item.cy} r={item.r} fill={item.fill} stroke={item.stroke} stroke-width={item.strokeWidth} />
        {:else}
          <path d={item.d} fill={item.fill} stroke={item.stroke} stroke-width={item.strokeWidth} stroke-linejoin="round" />
        {/if}
      {/each}
    {:else}
      <rect class="fallback" x="0" y="0" width={FLAG_WIDTH} height={FLAG_HEIGHT} />
      <text class="fallback-text" x="15" y="10.4">{flagFallbackLabel(code)}</text>
    {/if}
  </g>
  {#if round}
    <circle class="edge" cx="15" cy="10" r="9.75" />
  {:else}
    <rect class="edge" x="0.25" y="0.25" width={FLAG_WIDTH - 0.5} height={FLAG_HEIGHT - 0.5} rx="2.4" />
  {/if}
</svg>

<style>
  .flag {
    display: inline-block;
    flex: none;
    vertical-align: middle;
    overflow: hidden;
  }

  /* Filo fino para que las banderas blancas (Japón, Corea) no se pierdan sobre la hoja. */
  .edge {
    fill: none;
    stroke: color-mix(in srgb, var(--text-0) 22%, transparent);
    stroke-width: 1px;
    vector-effect: non-scaling-stroke;
  }

  .fallback {
    fill: var(--bg-2);
  }

  .fallback-text {
    fill: var(--text-1);
    font-family: var(--font-num);
    font-size: 9px;
    font-weight: 600;
    text-anchor: middle;
    dominant-baseline: central;
  }
</style>
