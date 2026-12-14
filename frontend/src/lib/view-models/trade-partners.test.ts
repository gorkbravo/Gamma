import { afterEach, describe, expect, it } from "vitest";
import { FLAG_CODES, flagFallbackLabel, flagShapes, starPath } from "../flags";
import {
  NETWORK_GEOMETRY,
  flowLines,
  formatBalance,
  formatChange,
  formatShare,
  formatUsdBn,
  hhiBand,
  mirrorLines,
  monthLabel,
  monthlyTotals,
  networkBadge,
  networkLayout,
  recallTradePartnersSession,
  relationshipSummary,
  rememberTradePartnersSession,
  resetTradePartnersSession,
  toneFor,
} from "./trade-partners";
import { makeTradeNetwork } from "./trade-partners.fixture";

describe("trade partner formatting", () => {
  it("prints USD billions with true minus signs and scale suffixes", () => {
    expect(formatUsdBn(380.26)).toBe("$380.3bn");
    expect(formatUsdBn(-224.3)).toBe("−$224.3bn");
    expect(formatUsdBn(5900)).toBe("$5.90tn");
    expect(formatUsdBn(4.5)).toBe("$4.50bn");
    expect(formatUsdBn(0.45)).toBe("$450m");
    expect(formatUsdBn(null)).toBe("N/A");
    expect(formatBalance(152.9)).toBe("+$152.9bn");
    expect(formatBalance(-46.8)).toBe("−$46.8bn");
  });

  it("formats shares, changes, tones and months", () => {
    expect(formatShare(0.165)).toBe("16.5%");
    expect(formatShare(0.0004)).toBe("<0.1%");
    expect(formatShare(null)).toBe("N/A");
    expect(formatChange(0.059)).toBe("+5.9%");
    expect(formatChange(-0.245)).toBe("−24.5%");
    expect(formatChange(-0.0001)).toBe("0.0%");
    expect(formatChange(null)).toBeNull();
    expect(toneFor(-1)).toBe("negative");
    expect(toneFor(0)).toBe("neutral");
    expect(monthLabel("2026-08")).toBe("Aug 2026");
    expect(hhiBand(631)).toBe("diversified");
    expect(hhiBand(1500)).toBe("moderate");
    expect(hhiBand(2500)).toBe("concentrated");
  });
});

describe("network layout", () => {
  it("places partners clockwise from the top with ribbons sized by total trade", () => {
    const network = makeTradeNetwork();
    const nodes = networkLayout(network.partners);

    expect(nodes.map((node) => node.code)).toEqual(["MEX", "CAN", "CHN", "TWN", "XKX"]);
    expect(nodes[0].angle).toBe(-90);
    expect(nodes[0].x).toBeCloseTo(NETWORK_GEOMETRY.width / 2);
    expect(nodes[0].y).toBeCloseTo(NETWORK_GEOMETRY.height / 2 - NETWORK_GEOMETRY.ring);
    expect(nodes[0].r).toBeGreaterThan(nodes[4].r);
    expect(nodes[0].exportPath).toMatch(/^M[\d.-]+,[\d.-]+Q.+L.+Q.+Z$/);
    expect(nodes[0].importPath).toMatch(/Z$/);
    // Etiquetas a la derecha empiezan en el nodo; a la izquierda terminan en él.
    expect(nodes[1].anchor).toBe("start");
    expect(nodes[3].anchor).toBe("end");
  });

  it("returns no nodes for an empty network", () => {
    expect(networkLayout([])).toEqual([]);
  });
});

describe("relationship content", () => {
  it("draws monthly flow lines and totals from the history", () => {
    const partner = makeTradeNetwork().partners[0];
    const lines = flowLines(partner.history, 200, 40);

    expect(lines).not.toBeNull();
    expect(lines?.exports.split(" ")).toHaveLength(24);
    expect(lines?.first).toBe("2024-09");
    expect(lines?.last).toBe("2026-08");
    expect(monthlyTotals(partner.history)).toHaveLength(24);
    expect(flowLines(partner.history.slice(0, 1), 200, 40)).toBeNull();
  });

  it("compares the partner's own report with the reporter's", () => {
    const network = makeTradeNetwork();
    const china = network.partners[2];

    const lines = mirrorLines(network, china);
    expect(lines.map((line) => line.label)).toEqual(["China exports to United States", "China imports from United States"]);
    expect(lines[0].partnerValue).toBe("$438.3bn");
    expect(lines[0].reporterValue).toBe("$272.9bn");
    expect(lines[0].gap).toBe("+60.6%");
    expect(mirrorLines(network, network.partners[1])).toEqual([]);
    expect(relationshipSummary(network, china)).toContain("United States – China, rank 3");
    expect(relationshipSummary(network, china)).toContain("−24.5% on the year");
  });

  it("marks the badge partial when a source is unavailable", () => {
    const badge = networkBadge(makeTradeNetwork());

    expect(badge.provider).toContain("IMF IMTS");
    expect(badge.state).toBe("stale");
    expect(badge.qualityLabel).toBe("partial");
  });
});

describe("trade partners session", () => {
  afterEach(() => resetTradePartnersSession());

  it("restores the reporter only for the same Macro region", () => {
    rememberTradePartnersSession({ region: "US", reporterId: "CN", partnerCount: 16, pinnedCode: "USA" });

    expect(recallTradePartnersSession("US")).toEqual({ region: "US", reporterId: "CN", partnerCount: 16, pinnedCode: "USA" });
    expect(recallTradePartnersSession("EU")).toBeNull();
  });
});

describe("flags", () => {
  it("draws every major reporter and partner, plus the EU and the world", () => {
    for (const code of ["US", "EU", "CN", "JP", "DE", "GB", "FR", "IT", "ES", "CA", "MX", "KR", "IN", "BR", "AU", "CH", "TW", "VN", "WORLD"]) {
      expect(flagShapes(code), code).not.toBeNull();
    }
    expect(flagShapes("ea")).toEqual(flagShapes("EU"));
    expect(flagShapes("Global")).toEqual(flagShapes("WORLD"));
    expect(flagShapes("XK")).toBeNull();
    expect(flagFallbackLabel("xkx")).toBe("XKX");
    expect(FLAG_CODES.length).toBeGreaterThan(90);
  });

  it("keeps every shape inside the 30 × 20 box with a colour", () => {
    for (const code of FLAG_CODES) {
      for (const shape of flagShapes(code) ?? []) {
        if (shape.kind === "rect") {
          expect(shape.x, code).toBeGreaterThanOrEqual(0);
          expect(shape.x + shape.w, code).toBeLessThanOrEqual(30.1);
          expect(shape.y + shape.h, code).toBeLessThanOrEqual(20.1);
        }
        expect(shape.fill, code).toMatch(/^(#[0-9a-f]{6}|none)$/);
      }
    }
  });

  it("builds closed star paths with twice as many vertices as points", () => {
    const path = starPath(15, 10, 5);

    expect(path.startsWith("M")).toBe(true);
    expect(path.endsWith("Z")).toBe(true);
    expect(path.split("L")).toHaveLength(10);
  });
});
