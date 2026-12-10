import { describe, expect, it } from "vitest";
import type { CryptoDexPool, CryptoToken } from "../api/types";
import {
  buildLayerTreemap,
  cryptoAssetClassLabel,
  cryptoCategoryChips,
  cryptoNotices,
  flowExclusionNote,
  flowLeaders,
  formatCryptoPrice,
  poolTapeContext,
  poolTapeMeta,
  poolTapeRows,
  poolVenuePrice,
  treemapArea
} from "./crypto";

describe("buildLayerTreemap", () => {
  it("sizes tiles by market cap inside a layer", () => {
    const [section] = buildLayerTreemap(
      [
        makeToken({ token_id: "bitcoin", symbol: "btc", name: "Bitcoin", market_cap: 1_600_000_000_000, turnover_ratio_24h: 0.02 }),
        makeToken({ token_id: "ethereum", symbol: "eth", name: "Ethereum", market_cap: 320_000_000_000, turnover_ratio_24h: 0.04 }),
        makeToken({ token_id: "solana", symbol: "sol", name: "Solana", market_cap: 80_000_000_000, turnover_ratio_24h: 0.09 })
      ],
      "market_cap_desc"
    );

    const btcArea = treemapArea(section.tiles.find((tile) => tile.token.token_id === "bitcoin")!.rect);
    const ethArea = treemapArea(section.tiles.find((tile) => tile.token.token_id === "ethereum")!.rect);
    const solArea = treemapArea(section.tiles.find((tile) => tile.token.token_id === "solana")!.rect);

    expect(btcArea).toBeGreaterThan(ethArea);
    expect(ethArea).toBeGreaterThan(solArea);
  });

  it("re-sizes the same layer when the active sort metric changes", () => {
    const tokens = [
      makeToken({ token_id: "bitcoin", symbol: "btc", name: "Bitcoin", market_cap: 1_600_000_000_000, turnover_ratio_24h: 0.02 }),
      makeToken({ token_id: "ethereum", symbol: "eth", name: "Ethereum", market_cap: 320_000_000_000, turnover_ratio_24h: 0.04 }),
      makeToken({ token_id: "solana", symbol: "sol", name: "Solana", market_cap: 80_000_000_000, turnover_ratio_24h: 0.09 })
    ];
    const [marketCapSection] = buildLayerTreemap(tokens, "market_cap_desc");
    const [turnoverSection] = buildLayerTreemap(tokens, "turnover_desc");

    const btcMarketCapArea = treemapArea(marketCapSection.tiles.find((tile) => tile.token.token_id === "bitcoin")!.rect);
    const solMarketCapArea = treemapArea(marketCapSection.tiles.find((tile) => tile.token.token_id === "solana")!.rect);
    const btcTurnoverArea = treemapArea(turnoverSection.tiles.find((tile) => tile.token.token_id === "bitcoin")!.rect);
    const solTurnoverArea = treemapArea(turnoverSection.tiles.find((tile) => tile.token.token_id === "solana")!.rect);

    expect(btcMarketCapArea).toBeGreaterThan(solMarketCapArea);
    expect(solTurnoverArea).toBeGreaterThan(btcTurnoverArea);
  });

  it("keeps smaller layers explorable even when layer 1 dominates the raw metric", () => {
    const sections = buildLayerTreemap([
      makeToken({ token_id: "bitcoin", symbol: "btc", name: "Bitcoin", layer_bucket: "Layer 1", market_cap: 1_600_000_000_000 }),
      makeToken({ token_id: "ethereum", symbol: "eth", name: "Ethereum", layer_bucket: "Layer 1", market_cap: 320_000_000_000 }),
      makeToken({ token_id: "arbitrum", symbol: "arb", name: "Arbitrum", layer_bucket: "Layer 2", market_cap: 2_200_000_000 }),
      makeToken({ token_id: "optimism", symbol: "op", name: "Optimism", layer_bucket: "Layer 2", market_cap: 1_800_000_000 }),
      makeToken({ token_id: "eigenlayer", symbol: "eigen", name: "EigenLayer", layer_bucket: "Layer 3", market_cap: 1_400_000_000 })
    ]);

    const layer1Area = treemapArea(sections.find((section) => section.label === "Layer 1")!.rect);
    const layer2Area = treemapArea(sections.find((section) => section.label === "Layer 2")!.rect);
    const layer3Area = treemapArea(sections.find((section) => section.label === "Layer 3")!.rect);

    expect(layer1Area).toBeLessThan(80_00);
    expect(layer2Area).toBeGreaterThan(9_00);
    expect(layer3Area).toBeGreaterThan(8_00);
  });
});

function makeToken(overrides: Partial<CryptoToken>): CryptoToken {
  return {
    token_id: "token",
    symbol: "tok",
    name: "Token",
    image_url: null,
    chain: "Ethereum",
    asset_platform_id: "ethereum",
    geckoterminal_network: "eth",
    contract_address: null,
    market_cap_rank: 10,
    current_price: 10,
    market_cap: 10_000_000_000,
    fully_diluted_valuation: 12_000_000_000,
    total_volume: 1_000_000_000,
    circulating_supply: 1_000_000,
    total_supply: 1_200_000,
    max_supply: null,
    price_change_pct_24h: 1.5,
    price_change_pct_7d: 6,
    price_change_pct_30d: 15,
    market_cap_change_pct_24h: 1.2,
    high_24h: 11,
    low_24h: 9,
    homepage_url: null,
    description: "Token description.",
    categories: ["Layer 1"],
    narrative_labels: ["Layer 1"],
    layer_bucket: "Layer 1",
    turnover_ratio_24h: 0.1,
    fdv_premium_ratio: 0.2,
    screen_score: 80,
    screen_rationale: "turnover 0.10x | 24H volume $1.0B",
    source_provider: "coingecko",
    retrieved_at: "2026-04-08T17:00:00Z",
    origin: "coingecko.markets",
    transformation_note: "Gamma heuristic.",
    ...overrides
  };
}

// GUA-20261202-4: PEPE (3,44e-6) se leía "$0.00" en la tabla y en Deep Dive.
describe("formatCryptoPrice", () => {
  it("keeps four significant figures below one cent", () => {
    expect(formatCryptoPrice(3.44e-6)).toBe("$0.00000344");
    expect(formatCryptoPrice(3.4e-6)).toBe("$0.0000034");
    expect(formatCryptoPrice(0.0012345)).toBe("$0.001235");
  });

  it("uses up to four decimals below 5 USD and two above", () => {
    expect(formatCryptoPrice(0.5123)).toBe("$0.5123");
    expect(formatCryptoPrice(1.2)).toBe("$1.20");
    expect(formatCryptoPrice(59573.42)).toBe("$59,573.42");
  });

  it("separates a zero price from a missing one", () => {
    expect(formatCryptoPrice(0)).toBe("$0.00");
    expect(formatCryptoPrice(null)).toBe("N/A");
    expect(formatCryptoPrice(Number.NaN)).toBe("N/A");
  });
});

// GUA-20261202-9: la narrativa "Meme" y la categoría "Meme" de CoinGecko salían como dos chips.
describe("cryptoCategoryChips", () => {
  it("drops categories that repeat a narrative label", () => {
    expect(cryptoCategoryChips(["Meme", "Ethereum Ecosystem", "meme"], ["Meme"])).toEqual(["Ethereum Ecosystem"]);
    expect(cryptoCategoryChips(null, ["Meme"])).toEqual([]);
  });
});

// GUA-20261202-10: los avisos del token se suman a los de la pantalla sin repetirse.
describe("cryptoNotices", () => {
  it("merges screen, detail and history warnings once each", () => {
    const stored = "CoinGecko is rate-limiting requests (HTTP 429); showing the copy stored at 2026-12-02 16:05 UTC.";
    expect(cryptoNotices(["Screen note"], [stored], [stored, ""], undefined)).toEqual(["Screen note", stored]);
  });
});


describe("flow rankings without stablecoins (GUA-20261202-6)", () => {
  const token = (token_id: string, turnover: number, asset_class: CryptoToken["asset_class"] = null) =>
    ({
      token_id,
      symbol: token_id,
      asset_class,
      turnover_ratio_24h: turnover,
      price_change_pct_24h: 1,
      total_volume: 1_000_000
    }) as CryptoToken;

  it("leaves stablecoins and tokenized assets out of the flow ranking", () => {
    const tokens = [token("tether", 0.66, "stablecoin"), token("pepe", 0.2), token("paxg", 0.9, "tokenized_asset"), token("doge", 0.3)];
    expect(flowLeaders(tokens, 5).map((row) => row.token_id)).toEqual(["doge", "pepe"]);
    expect(flowExclusionNote(tokens)).toBe("excludes 1 stablecoin and 1 tokenized asset");
    expect(flowExclusionNote([token("a", 1, "stablecoin"), token("b", 1, "stablecoin")])).toBe("excludes 2 stablecoins");
    expect(flowExclusionNote([token("pepe", 0.2)])).toBeNull();
  });

  it("labels the asset class", () => {
    expect(cryptoAssetClassLabel({ asset_class: "stablecoin" })).toBe("Stablecoin");
    expect(cryptoAssetClassLabel({ asset_class: "tokenized_asset" })).toBe("Tokenized asset");
    expect(cryptoAssetClassLabel({ asset_class: null })).toBeNull();
    expect(cryptoAssetClassLabel(null)).toBeNull();
  });
});

describe("pool venue price (GUA-20261202-8)", () => {
  it("shows the token's price in the pool and its deviation from the aggregate", () => {
    expect(poolVenuePrice({ venue_price_usd: 0.00000341, venue_price_deviation_pct: 0.2941, venue_price_basis: "contract" })).toEqual({
      price: "$0.00000341",
      meta: "+0.29% vs agg.",
      tone: ""
    });
  });

  it("marks a large deviation and a symbol-only match", () => {
    expect(poolVenuePrice({ venue_price_usd: 81194.61, venue_price_deviation_pct: 49.43, venue_price_basis: "symbol" })).toEqual({
      price: "$81,194.61",
      meta: "+49.4% vs agg. | symbol match",
      tone: "warning"
    });
  });

  it("says when the pair side is unclear", () => {
    expect(poolVenuePrice({ venue_price_usd: null, venue_price_deviation_pct: null, venue_price_basis: null })).toEqual({
      price: "N/A",
      meta: "pair side unclear",
      tone: ""
    });
  });
});


describe("pool tape rows (GUA-20261203-1)", () => {
  const pool = (pair_name: string, excluded_reason: string | null = null) =>
    ({ pair_name, network: "solana", excluded_reason }) as CryptoDexPool;

  it("lists the counted pools first and the left-out pools after them", () => {
    const counted = Array.from({ length: 10 }, (_, index) => pool(`BTC / X${index}`));
    const left = [pool("BTC / USDC", "price more than 10% from the aggregate")];
    const rows = poolTapeRows({ pools: counted, excluded_pools: left });
    expect(rows).toHaveLength(9);
    expect(rows.at(-1)?.pair_name).toBe("BTC / USDC");
    expect(poolTapeRows(null)).toEqual([]);
  });

  it("says why a pool is not counted", () => {
    expect(poolTapeContext(pool("BTC / USDC", "neither side is BTC"))).toBe("solana | not counted: neither side is BTC");
    expect(poolTapeContext(pool("BTC / RUNE"))).toBe("solana");
    expect(poolTapeMeta({ dominant_dex: "thorchain", excluded_pool_count: 3 })).toBe("thorchain | 3 not counted");
    expect(poolTapeMeta({ dominant_dex: "uniswap_v2", excluded_pool_count: 0 })).toBe("uniswap_v2");
    expect(poolTapeMeta(null)).toBe("N/A");
  });
});
