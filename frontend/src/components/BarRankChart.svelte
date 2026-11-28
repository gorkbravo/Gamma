<script module lang="ts">
  // Tipo público: se declara en el script de módulo para poder importarlo desde otros ficheros.
  export interface RankBarItem {
    label: string;
    value: number;
    tone?: "positive" | "negative" | "neutral";
    meta?: string;
  }
</script>

<script lang="ts">
export let items: RankBarItem[] = [];
export let emptyMessage = "No ranked data";
export let formatValue: (value: number) => string = (value) => value.toFixed(2);
let maxAbs = 1;

function barWidth(value: number, maxAbs: number) {
  return `${(Math.abs(value) / Math.max(maxAbs, 1e-6)) * 100}%`;
}

  $: maxAbs = Math.max(...items.map((item) => Math.abs(item.value)), 1);
</script>

{#if items.length}
  <div class="chart">
    {#each items as item}
      <div class="row">
        <div class="head">
          <span>{item.label}</span>
          <strong>{formatValue(item.value)}</strong>
        </div>
        <div class="track">
          <div class={`fill ${item.tone ?? "neutral"}`} style={`width:${barWidth(item.value, maxAbs)}`}></div>
        </div>
        {#if item.meta}
          <small>{item.meta}</small>
        {/if}
      </div>
    {/each}
  </div>
{:else}
  <div class="empty">{emptyMessage}</div>
{/if}

<style>
  .chart {
    display: grid;
    gap: var(--space-3);
  }

  .row {
    display: grid;
    gap: var(--space-2);
  }

  .head {
    display: flex;
    justify-content: space-between;
    gap: var(--space-5);
    font-size: var(--text-sm);
  }

  .track {
    height: 0.55rem;
    background: color-mix(in srgb, var(--track) 80%, transparent);
    overflow: hidden;
  }

  .fill {
    height: 100%;
    background: color-mix(in srgb, var(--accent) 76%, transparent);
  }

  .fill.positive {
    background: var(--positive);
  }

  .fill.negative {
    background: var(--negative);
  }

  span,
  small,
  .empty {
    color: var(--text-2);
  }

  small {
    font-size: var(--text-xs);
  }

  strong {
    color: var(--text-0);
  }

  .empty {
    text-transform: var(--label-case);
    letter-spacing: 0;
    font-size: var(--text-xs);
    padding: var(--space-4) var(--space-5);
  }

  /* Figures outside tables take the data role (tokens.css), so the Data
     figures setting reaches them while their labels stay on --font-ui. */
  .head strong {
    font-family: var(--font-num);
  }
</style>
