<script module lang="ts">
  // Tipo público: se reexporta desde el módulo para poder importarlo desde otros ficheros.
  export type { DistributionMarker } from "../lib/distribution-labels";
</script>

<script lang="ts">
  import { placeMarkerLabels, type DistributionMarker, type PlottedMarker } from "../lib/distribution-labels";

  export let values: number[] = [];
  export let markers: DistributionMarker[] = [];
  export let height = 220;
  export let emptyMessage = "No distribution data";
  export let xLabel = "Return";

  // Se dibuja en píxeles del contenedor (medido abajo), así el texto conserva su tamaño de
  // token. Antes un viewBox fijo de 640 se estiraba con preserveAspectRatio="none" y
  // deformaba etiquetas y marcas, como el diagrama de Commodities en GUA-20261105-8.
  let measuredWidth = 0;
  $: width = Math.max(measuredWidth || 640, 160);
  const padding = { top: 16, right: 16, bottom: 34, left: 28 };
  // Alto de la caja de una etiqueta a --text-sm (15 px medidos): las filas no se tocan.
  const LABEL_ROW_HEIGHT = 15;

  function clamp(value: number, min: number, max: number) {
    return Math.min(Math.max(value, min), max);
  }

  let bins: Array<{ x0: number; x1: number; count: number }> = [];
  let maxCount = 0;
  let domainMin = -1;
  let domainMax = 1;
  let visibleMarkers: Array<PlottedMarker> = [];
  let hoveredBin: { x0: number; x1: number; count: number } | null = null;
  let hoveredMarker: PlottedMarker | null = null;

  $: {
    const clean = values.filter((value) => Number.isFinite(value));
    if (!clean.length) {
      bins = [];
      maxCount = 0;
      domainMin = -1;
      domainMax = 1;
      visibleMarkers = [];
    } else {
      const min = Math.min(...clean);
      const max = Math.max(...clean);
      const spread = Math.max(max - min, 1e-6);
      domainMin = min - spread * 0.05;
      domainMax = max + spread * 0.05;
      const bucketCount = clamp(Math.round(Math.sqrt(clean.length) * 1.8), 10, 28);
      const step = (domainMax - domainMin) / bucketCount;
      bins = Array.from({ length: bucketCount }, (_, index) => ({
        x0: domainMin + index * step,
        x1: domainMin + (index + 1) * step,
        count: 0
      }));
      for (const value of clean) {
        const index = clamp(Math.floor((value - domainMin) / step), 0, bucketCount - 1);
        bins[index].count += 1;
      }
      maxCount = Math.max(...bins.map((bin) => bin.count), 1);
      visibleMarkers = markers
        .filter((marker): marker is PlottedMarker => Number.isFinite(marker.value ?? NaN))
        .map((marker) => ({ ...marker, value: Number(marker.value) }));
    }
  }

  function xScale(value: number, chartWidth: number = width) {
    const usableWidth = chartWidth - padding.left - padding.right;
    return padding.left + ((value - domainMin) / Math.max(domainMax - domainMin, 1e-6)) * usableWidth;
  }

  function yScale(value: number) {
    const usableHeight = height - padding.top - padding.bottom;
    return height - padding.bottom - (value / Math.max(maxCount, 1)) * usableHeight;
  }

  function fmt(value: number) {
    return `${(value * 100).toFixed(1)}%`;
  }

  function tooltipX(value: number) {
    return clamp(xScale(value), 96, width - 96);
  }

  function tooltipY(value: number) {
    return clamp(yScale(value) - 12, 30, height - 52);
  }

  $: placedLabels = placeMarkerLabels(
    visibleMarkers.map((marker) => ({ ...marker, lineX: xScale(marker.value, width) })),
    width - padding.right,
    padding.left
  );
</script>

<div class="shell" style={`height:${height}px`} bind:clientWidth={measuredWidth}>
  {#if bins.length}
    <svg viewBox={`0 0 ${width} ${height}`} width={width} height={height} aria-label="Distribution chart">
      <line class="axis" x1={padding.left} y1={height - padding.bottom} x2={width - padding.right} y2={height - padding.bottom} />
      {#each bins as bin}
        <rect
          class="bar"
          role="presentation"
          aria-hidden="true"
          x={xScale(bin.x0)}
          y={yScale(bin.count)}
          width={Math.max(xScale(bin.x1) - xScale(bin.x0) - 2, 1)}
          height={Math.max(height - padding.bottom - yScale(bin.count), 1)}
          rx="2"
          on:mouseenter={() => {
            hoveredBin = bin;
            hoveredMarker = null;
          }}
          on:mouseleave={() => (hoveredBin = null)}
        />
      {/each}
      {#each placedLabels as marker}
        <line
          class="marker"
          role="presentation"
          aria-hidden="true"
          x1={marker.lineX}
          y1={padding.top}
          x2={marker.lineX}
          y2={height - padding.bottom}
          stroke={marker.color}
          on:mouseenter={() => {
            hoveredMarker = marker;
            hoveredBin = null;
          }}
          on:mouseleave={() => (hoveredMarker = null)}
        />
        <text
          class="marker-label"
          x={marker.labelX}
          y={padding.top + 12 + marker.row * LABEL_ROW_HEIGHT}
          text-anchor={marker.anchor}
        >
          {marker.label}
        </text>
      {/each}
      {#if hoveredBin}
        <g class="tooltip">
          <rect x={tooltipX((hoveredBin.x0 + hoveredBin.x1) / 2) - 74} y={tooltipY(hoveredBin.count) - 18} width="148" height="34" rx="4" />
          <text x={tooltipX((hoveredBin.x0 + hoveredBin.x1) / 2)} y={tooltipY(hoveredBin.count) - 5} text-anchor="middle">
            {fmt(hoveredBin.x0)} to {fmt(hoveredBin.x1)} | {hoveredBin.count}
          </text>
        </g>
      {/if}
      {#if hoveredMarker}
        <g class="tooltip">
          <rect x={tooltipX(hoveredMarker.value) - 64} y={padding.top + 18} width="128" height="34" rx="4" />
          <text x={tooltipX(hoveredMarker.value)} y={padding.top + 31} text-anchor="middle">
            {hoveredMarker.label}: {fmt(hoveredMarker.value)}
          </text>
        </g>
      {/if}
      <text class="tick" x={padding.left} y={height - 10}>{fmt(domainMin)}</text>
      <text class="tick" x={padding.left + (width - padding.left - padding.right) / 2} y={height - 10} text-anchor="middle">{xLabel}</text>
      <text class="tick" x={width - padding.right} y={height - 10} text-anchor="end">{fmt(domainMax)}</text>
    </svg>
  {:else}
    <div class="empty">{emptyMessage}</div>
  {/if}
</div>

<style>
  .shell {
    border: 0;
    background: transparent;
    position: relative;
    overflow: hidden;
  }

  /* Posición absoluta: el svg no realimenta la medida del contenedor. */
  svg {
    position: absolute;
    inset: 0;
    display: block;
  }

  .axis {
    stroke: var(--panel-strong);
    stroke-width: 1;
  }

  .bar {
    fill: color-mix(in srgb, var(--accent) 76%, transparent);
  }

  .marker {
    stroke-width: 1.5;
    stroke-dasharray: 4 4;
  }

  .marker-label,
  .tick,
  .empty {
    font-size: var(--text-sm);
    fill: var(--text-2);
    color: var(--text-2);
  }

  .empty {
    position: absolute;
    inset: 0;
    display: grid;
    place-items: center;
    text-transform: var(--label-case);
    letter-spacing: 0;
  }

  .tooltip rect {
    fill: color-mix(in srgb, var(--chart-halo) 96%, transparent);
    stroke: var(--panel-border);
  }

  .tooltip text {
    fill: var(--text-0);
    font-size: var(--text-xs);
  }
</style>
