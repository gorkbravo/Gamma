import { render } from "svelte/server";
import { describe, expect, it } from "vitest";
import { placeMarkerLabels } from "../lib/distribution-labels";
import DistributionChart from "./DistributionChart.svelte";

describe("DistributionChart marker labels (GUA-20261105-10)", () => {
  it("puts the left label on the far side of its line so neither label crosses a line", () => {
    // ES y VaR a 30 px: con las dos etiquetas a la derecha, el VaR atravesaba "MC ES".
    const placed = placeMarkerLabels(
      [
        { label: "MC VaR", value: -0.031, color: "var(--warning)", lineX: 226 },
        { label: "MC ES", value: -0.042, color: "var(--chart-negative)", lineX: 196 }
      ],
      660,
      28
    );

    expect(placed.map((marker) => [marker.label, marker.anchor, marker.row, marker.labelX])).toEqual([
      ["MC ES", "end", 0, 192],
      ["MC VaR", "start", 0, 230]
    ]);
  });

  it("stacks a label on the next row when neither side of its line is free", () => {
    // ES pegado al borde izquierdo: no cabe a la izquierda y a la derecha cruza el VaR.
    const placed = placeMarkerLabels(
      [
        { label: "MC ES", value: -0.09, color: "var(--chart-negative)", lineX: 30 },
        { label: "MC VaR", value: -0.08, color: "var(--warning)", lineX: 45 }
      ],
      660,
      28
    );

    expect(placed.map((marker) => [marker.label, marker.anchor, marker.row])).toEqual([
      ["MC ES", "start", 0],
      ["MC VaR", "start", 1]
    ]);
  });

  it("keeps distant labels on one row, to the right of their lines", () => {
    const placed = placeMarkerLabels(
      [
        { label: "Hist ES", value: -0.05, color: "var(--chart-negative)", lineX: 120 },
        { label: "Hist VaR", value: -0.02, color: "var(--warning)", lineX: 260 }
      ],
      624,
      28
    );

    expect(placed.map((marker) => [marker.anchor, marker.row])).toEqual([
      ["start", 0],
      ["start", 0]
    ]);
  });

  it("puts a label that would cross the right edge on the left of its line", () => {
    const [placed] = placeMarkerLabels([{ label: "MC VaR", value: 0.2, color: "var(--warning)", lineX: 610 }], 624, 28);

    expect(placed.anchor).toBe("end");
    expect(placed.labelX).toBe(606);
  });

  it("draws in pixels instead of stretching a fixed viewBox", () => {
    const { body } = render(DistributionChart, {
      props: {
        values: [-0.05, -0.02, 0, 0.01, 0.02, 0.03],
        markers: [
          { label: "MC VaR", value: -0.03, color: "var(--warning)" },
          { label: "MC ES", value: -0.04, color: "var(--chart-negative)" }
        ],
        height: 200
      }
    });

    expect(body).not.toContain('preserveAspectRatio="none"');
    expect(body).toContain('viewBox="0 0 640 200"');
    expect(body).toContain("MC VaR");
    expect(body).toContain("MC ES");
  });
});
