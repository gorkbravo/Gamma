from __future__ import annotations

import threading
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.application.crypto_service import CryptoService
from src.models.crypto import (
    CryptoBasketConstituent,
    CryptoDexLiquiditySummary,
    CryptoDexPoolRecord,
    CryptoNarrativeBasketRecord,
    CryptoPricePoint,
    CryptoSyntheticPortfolioRequest,
    CryptoSyntheticPositionRequest,
    CryptoScreenerRequest,
    CryptoTokenRecord,
)
from src.services.cache import CacheService
from src.services.crypto_adapters import CoinGeckoAdapter, CryptoProviderUnavailableError, GeckoTerminalAdapter


def test_crypto_service_filters_workspace_and_attaches_network_context():
    service = CryptoService(
        market_adapter=_FakeMarketAdapter(),
        dex_adapter=_FakeDexAdapter(),
    )

    result = service.get_workspace(
        CryptoScreenerRequest(
            narrative="Layer 1",
            min_turnover_ratio=0.04,
            sort_by="screen_score_desc",
            limit=10,
        )
    )

    assert [row.token_id for row in result.tokens] == ["solana"]
    assert result.tokens[0].screen_score is not None
    assert result.tokens[0].geckoterminal_network == "solana"
    assert result.tokens[0].screen_rationale is not None
    assert [row.label for row in result.narratives] == ["Layer 1", "DeFi"]


def test_crypto_service_falls_back_to_internal_layer_baskets_when_narratives_fail():
    service = CryptoService(
        market_adapter=_FailingNarrativeMarketAdapter(),
        dex_adapter=_FakeDexAdapter(),
    )

    result = service.get_workspace(CryptoScreenerRequest(limit=10))

    layer_map = {row.token_id: row.layer_bucket for row in result.tokens}
    assert layer_map["bitcoin"] == "Layer 1"
    assert layer_map["solana"] == "Layer 1"
    # Uniswap es un token DeFi: su tamaño no lo convierte en "Layer 2" (GUA-20261202-1).
    assert layer_map["uniswap"] is None
    assert [row.label for row in result.narratives] == ["Layer 1"]
    assert any("fell back to internal layer baskets" in warning for warning in result.warnings)


def test_crypto_service_defaults_comparison_to_matching_narrative_basket():
    service = CryptoService(
        market_adapter=_FakeMarketAdapter(),
        dex_adapter=_FakeDexAdapter(),
    )

    comparison = service.get_comparison("solana")

    assert comparison is not None
    assert comparison.target_kind == "basket"
    assert comparison.target_label == "Layer 1"
    assert comparison.target_id == "layer-1"
    assert comparison.summary is not None


def test_crypto_service_builds_flow_summary_from_dex_proxy_data():
    service = CryptoService(
        market_adapter=_FakeMarketAdapter(),
        dex_adapter=_FakeDexAdapter(),
    )

    summary = service.get_flow_summary("solana")

    assert summary is not None
    assert summary.pool_count == 2
    assert summary.flow_signal_label == "accumulation"
    assert summary.liquidity_concentration_label in {"moderately concentrated", "highly concentrated"}
    assert summary.slippage_proxy_label in {"deep", "workable", "thin", "fragile"}
    assert summary.summary is not None


def test_crypto_service_builds_synthetic_portfolio_from_symbol_inputs():
    service = CryptoService(
        market_adapter=_FakeMarketAdapter(),
        dex_adapter=_FakeDexAdapter(),
    )

    result = service.analyze_synthetic_portfolio(
        CryptoSyntheticPortfolioRequest(
            positions=[
                CryptoSyntheticPositionRequest(identifier="SOL", weight=0.6),
                CryptoSyntheticPositionRequest(identifier="UNI", weight=0.4),
            ],
            benchmark_token_id="bitcoin",
            lookback_days=30,
        )
    )

    assert result is not None
    assert result.benchmark_token_id == "bitcoin"
    assert [row.token_id for row in result.constituents] == ["solana", "uniswap"]
    assert len(result.portfolio_points) >= 2
    assert result.relative_return_pct is not None
    assert result.effective_positions is not None
    assert any(exposure.label == "Layer 1" for exposure in result.narrative_exposures)
    assert any(exposure.label == "DeFi" for exposure in result.narrative_exposures)


class _FakeMarketAdapter:
    provider = "coingecko"

    def __init__(self) -> None:
        retrieved_at = datetime(2026, 4, 5, 10, 0, tzinfo=timezone.utc)
        self._tokens = {
            "bitcoin": _token(
                token_id="bitcoin",
                symbol="btc",
                name="Bitcoin",
                chain="Bitcoin",
                asset_platform_id="bitcoin",
                market_cap_rank=1,
                market_cap=1_600_000_000_000,
                total_volume=35_000_000_000,
                price_change_pct_24h=2.0,
                price_change_pct_7d=6.0,
                price_change_pct_30d=12.0,
                turnover_ratio_24h=0.022,
                categories=["Layer 1"],
                retrieved_at=retrieved_at,
            ),
            "solana": _token(
                token_id="solana",
                symbol="sol",
                name="Solana",
                chain="Solana",
                asset_platform_id="solana",
                market_cap_rank=5,
                market_cap=78_000_000_000,
                total_volume=5_200_000_000,
                price_change_pct_24h=4.3,
                price_change_pct_7d=12.1,
                price_change_pct_30d=18.4,
                turnover_ratio_24h=0.067,
                categories=["Layer 1", "Smart Contract Platform"],
                retrieved_at=retrieved_at,
            ),
            "uniswap": _token(
                token_id="uniswap",
                symbol="uni",
                name="Uniswap",
                chain="Ethereum",
                asset_platform_id="ethereum",
                market_cap_rank=28,
                market_cap=8_000_000_000,
                total_volume=320_000_000,
                price_change_pct_24h=1.5,
                price_change_pct_7d=4.0,
                price_change_pct_30d=7.2,
                turnover_ratio_24h=0.04,
                categories=["DeFi"],
                retrieved_at=retrieved_at,
            ),
        }
        self._narratives = [
            CryptoNarrativeBasketRecord(
                basket_id="layer-1",
                label="Layer 1",
                description="Base-layer chains.",
                market_cap=1_700_000_000_000,
                market_cap_change_pct_24h=2.2,
                volume_24h=40_000_000_000,
                top_tokens=[
                    CryptoBasketConstituent(token_id="bitcoin", name="Bitcoin", symbol="BTC"),
                    CryptoBasketConstituent(token_id="solana", name="Solana", symbol="SOL"),
                ],
                source_provider="coingecko",
                retrieved_at=retrieved_at,
                origin="coingecko.categories",
            ),
            CryptoNarrativeBasketRecord(
                basket_id="defi",
                label="DeFi",
                description="DeFi protocols.",
                market_cap=60_000_000_000,
                market_cap_change_pct_24h=1.0,
                volume_24h=3_000_000_000,
                top_tokens=[
                    CryptoBasketConstituent(token_id="uniswap", name="Uniswap", symbol="UNI"),
                ],
                source_provider="coingecko",
                retrieved_at=retrieved_at,
                origin="coingecko.categories",
            ),
        ]

    def list_tokens(self, *, limit: int = 40, force_refresh: bool = False):
        del force_refresh
        return list(self._tokens.values())[:limit]

    def search_tokens(self, query: str, *, limit: int = 40, force_refresh: bool = False):
        del force_refresh
        normalized = query.lower()
        rows = [
            row
            for row in self._tokens.values()
            if normalized in row.token_id or normalized in row.name.lower() or normalized in row.symbol.lower()
        ]
        return rows[:limit]

    def get_token(self, token_id: str, *, force_refresh: bool = False):
        del force_refresh
        return self._tokens.get(token_id)

    def cached_market_row(self, token_id: str):
        # Por defecto no hay fila de mercado reciente: el detalle se queda con su propia base.
        return getattr(self, "market_rows", {}).get(token_id)

    def get_asset_class_members(self):
        # Por defecto no hay listas guardadas de stablecoins ni de activos tokenizados.
        return getattr(self, "asset_class_members", {})

    def get_market_rows(self, token_ids, *, force_refresh: bool = False):
        del force_refresh
        self.market_row_requests.append(list(token_ids))
        return [row for token_id in token_ids if (row := getattr(self, "extra_rows", {}).get(token_id)) is not None]

    @property
    def market_row_requests(self) -> list[list[str]]:
        if not hasattr(self, "_market_row_requests"):
            self._market_row_requests: list[list[str]] = []
        return self._market_row_requests

    def get_price_history_result(self, token_id: str, *, days: int = 30, force_refresh: bool = False):
        return self.get_price_history(token_id, days=days, force_refresh=force_refresh), []

    def get_price_history(self, token_id: str, *, days: int = 30, force_refresh: bool = False):
        del days, force_refresh
        token = self._tokens[token_id]
        return [
            CryptoPricePoint(
                timestamp=datetime(2026, 3, 15, tzinfo=timezone.utc),
                price=(token.current_price or 0.0) * 0.9,
                market_cap=token.market_cap,
                total_volume=token.total_volume,
                source_provider="coingecko",
                retrieved_at=token.retrieved_at,
                origin="coingecko.market_chart",
            ),
            CryptoPricePoint(
                timestamp=datetime(2026, 4, 5, tzinfo=timezone.utc),
                price=token.current_price or 0.0,
                market_cap=token.market_cap,
                total_volume=token.total_volume,
                source_provider="coingecko",
                retrieved_at=token.retrieved_at,
                origin="coingecko.market_chart",
            ),
        ]

    def get_narrative_baskets(self, *, force_refresh: bool = False, token_index=None, **kwargs):
        del force_refresh, token_index
        self.narrative_calls.append(kwargs)
        return list(self._narratives)

    @property
    def narrative_calls(self) -> list[dict]:
        if not hasattr(self, "_narrative_calls"):
            self._narrative_calls: list[dict] = []
        return self._narrative_calls


class _FailingNarrativeMarketAdapter(_FakeMarketAdapter):
    def get_narrative_baskets(self, *, force_refresh: bool = False, token_index=None, **kwargs):
        del force_refresh, token_index, kwargs
        raise RuntimeError("HTTP Error 429: Too Many Requests")


class _FakeDexAdapter:
    provider = "geckoterminal"

    def get_network_map(self, *, force_refresh: bool = False):
        del force_refresh
        return {
            "bitcoin": "bitcoin",
            "solana": "solana",
            "ethereum": "eth",
        }

    def get_liquidity_summary(self, token: CryptoTokenRecord, *, force_refresh: bool = False):
        del force_refresh
        return CryptoDexLiquiditySummary(
            token_id=token.token_id,
            lookup_strategy="contract_lookup",
            matched_networks=[token.geckoterminal_network or token.asset_platform_id or "unknown"],
            total_reserve_usd=220_000_000.0 if token.token_id == "solana" else 42_000_000.0,
            total_volume_24h=52_000_000.0 if token.token_id == "solana" else 8_000_000.0,
            total_buys_24h=13_600 if token.token_id == "solana" else 2_400,
            total_sells_24h=9_200 if token.token_id == "solana" else 2_100,
            total_buyers_24h=6_300 if token.token_id == "solana" else 1_200,
            total_sellers_24h=5_200 if token.token_id == "solana" else 1_100,
            dominant_dex="raydium" if token.token_id == "solana" else "uniswap",
            pools=[
                CryptoDexPoolRecord(
                    pool_id=f"{token.token_id}-pool-a",
                    network=token.geckoterminal_network or token.asset_platform_id or "unknown",
                    dex="raydium" if token.token_id == "solana" else "uniswap",
                    pair_name=f"{token.symbol.upper()}/USDC",
                    address="pool-a",
                    quote_token_symbol="USDC",
                    base_token_price_usd=token.current_price,
                    fdv_usd=token.fully_diluted_valuation,
                    market_cap_usd=token.market_cap,
                    reserve_usd=140_000_000.0 if token.token_id == "solana" else 22_000_000.0,
                    volume_24h=31_000_000.0 if token.token_id == "solana" else 4_800_000.0,
                    price_change_pct_24h=token.price_change_pct_24h,
                    buys_24h=7_000 if token.token_id == "solana" else 1_300,
                    sells_24h=5_100 if token.token_id == "solana" else 1_000,
                    buyers_24h=3_700 if token.token_id == "solana" else 700,
                    sellers_24h=2_900 if token.token_id == "solana" else 520,
                    source_provider="geckoterminal",
                    retrieved_at=token.retrieved_at,
                    origin="geckoterminal.pools",
                ),
                CryptoDexPoolRecord(
                    pool_id=f"{token.token_id}-pool-b",
                    network=token.geckoterminal_network or token.asset_platform_id or "unknown",
                    dex="orca" if token.token_id == "solana" else "sushiswap",
                    pair_name=f"{token.symbol.upper()}/USDT",
                    address="pool-b",
                    quote_token_symbol="USDT",
                    base_token_price_usd=token.current_price,
                    fdv_usd=token.fully_diluted_valuation,
                    market_cap_usd=token.market_cap,
                    reserve_usd=80_000_000.0 if token.token_id == "solana" else 20_000_000.0,
                    volume_24h=21_000_000.0 if token.token_id == "solana" else 3_200_000.0,
                    price_change_pct_24h=token.price_change_pct_24h,
                    buys_24h=5_400 if token.token_id == "solana" else 1_100,
                    sells_24h=4_700 if token.token_id == "solana" else 1_100,
                    buyers_24h=2_600 if token.token_id == "solana" else 500,
                    sellers_24h=2_300 if token.token_id == "solana" else 580,
                    source_provider="geckoterminal",
                    retrieved_at=token.retrieved_at,
                    origin="geckoterminal.pools",
                ),
            ],
            warnings=[],
            source_provider="geckoterminal",
            retrieved_at=token.retrieved_at,
            origin="geckoterminal.liquidity_summary",
        )


def _token(
    *,
    token_id: str,
    symbol: str,
    name: str,
    chain: str,
    asset_platform_id: str,
    market_cap_rank: int,
    market_cap: float,
    total_volume: float,
    price_change_pct_24h: float,
    price_change_pct_7d: float,
    price_change_pct_30d: float,
    turnover_ratio_24h: float,
    categories: list[str],
    retrieved_at: datetime,
) -> CryptoTokenRecord:
    return CryptoTokenRecord(
        token_id=token_id,
        symbol=symbol,
        name=name,
        image_url=None,
        chain=chain,
        asset_platform_id=asset_platform_id,
        geckoterminal_network=None,
        contract_address=None,
        market_cap_rank=market_cap_rank,
        current_price=1.0,
        market_cap=market_cap,
        fully_diluted_valuation=market_cap * 1.15,
        total_volume=total_volume,
        circulating_supply=1.0,
        total_supply=1.0,
        max_supply=None,
        price_change_pct_24h=price_change_pct_24h,
        price_change_pct_7d=price_change_pct_7d,
        price_change_pct_30d=price_change_pct_30d,
        market_cap_change_pct_24h=price_change_pct_24h,
        high_24h=1.0,
        low_24h=1.0,
        homepage_url=None,
        description=None,
        categories=categories,
        turnover_ratio_24h=turnover_ratio_24h,
        fdv_premium_ratio=0.15,
        screen_score=None,
        screen_rationale=None,
        source_provider="coingecko",
        retrieved_at=retrieved_at,
        origin="coingecko.markets",
        transformation_note=None,
    )


# --- Clasificación por capas y narrativas (GUA-20261202-1, -2 y -3) ---------------------------------


_RETRIEVED_AT = datetime(2026, 12, 2, 16, 0, tzinfo=timezone.utc)


def _plain_token(token_id: str, symbol: str, *, rank: int, market_cap: float, categories: list[str] | None = None):
    return _token(
        token_id=token_id,
        symbol=symbol,
        name=token_id.replace("-", " ").title(),
        chain="Ethereum",
        asset_platform_id="ethereum",
        market_cap_rank=rank,
        market_cap=market_cap,
        total_volume=market_cap * 0.05,
        price_change_pct_24h=1.0,
        price_change_pct_7d=2.0,
        price_change_pct_30d=3.0,
        turnover_ratio_24h=0.05,
        categories=categories or [],
        retrieved_at=_RETRIEVED_AT,
    )


def _basket(basket_id: str, label: str, top_ids: list[str], members: list[str] | None) -> CryptoNarrativeBasketRecord:
    return CryptoNarrativeBasketRecord(
        basket_id=basket_id,
        label=label,
        description=None,
        market_cap=1.0,
        market_cap_change_pct_24h=0.0,
        volume_24h=1.0,
        top_tokens=[CryptoBasketConstituent(token_id=token_id) for token_id in top_ids],
        source_provider="coingecko",
        retrieved_at=_RETRIEVED_AT,
        origin="coingecko.coins.categories",
        member_token_ids=frozenset(members) if members is not None else None,
    )


class _ClassificationMarketAdapter(_FakeMarketAdapter):
    def __init__(self, narratives: list[CryptoNarrativeBasketRecord]) -> None:
        super().__init__()
        self._tokens = {
            row.token_id: row
            for row in [
                _plain_token("bitcoin", "btc", rank=1, market_cap=1_200_000_000_000, categories=["Layer 1 (L1)"]),
                _plain_token("tether", "usdt", rank=3, market_cap=173_000_000_000, categories=["Stablecoins"]),
                _plain_token("dogecoin", "doge", rank=9, market_cap=20_000_000_000),
                _plain_token("arbitrum", "arb", rank=60, market_cap=2_000_000_000),
                _plain_token("pepe", "pepe", rank=53, market_cap=1_400_000_000),
                _plain_token("cake", "cake", rank=90, market_cap=700_000_000, categories=["BNB Chain Ecosystem"]),
                _plain_token("fetch-ai", "fet", rank=70, market_cap=900_000_000, categories=["AI Agents"]),
                _plain_token("starknet", "strk", rank=120, market_cap=300_000_000, categories=["Layer 2 (L2)"]),
            ]
        }
        self._narratives = narratives


def _classification_service(narratives: list[CryptoNarrativeBasketRecord]) -> tuple[CryptoService, _ClassificationMarketAdapter]:
    adapter = _ClassificationMarketAdapter(narratives)
    return CryptoService(market_adapter=adapter, dex_adapter=_FakeDexAdapter()), adapter


def test_layer_bucket_comes_from_layer_data_not_from_size():
    service, _ = _classification_service(
        [
            _basket("layer-1", "Layer 1", ["bitcoin"], None),
            _basket("meme-token", "Meme", ["dogecoin"], ["dogecoin", "pepe"]),
        ]
    )

    result = service.get_workspace(CryptoScreenerRequest(limit=20))

    layers = {row.token_id: row.layer_bucket for row in result.tokens}
    assert layers["bitcoin"] == "Layer 1"
    assert layers["arbitrum"] == "Layer 2"  # lista curada de Gamma
    assert layers["starknet"] == "Layer 2"  # categoría del propio token
    # Rango 3 y 173.000 M USD no hacen de USDT una capa; tampoco el rango 53 a PEPE.
    assert layers["tether"] is None
    assert layers["pepe"] is None
    assert layers["dogecoin"] is None


def test_narrative_screen_uses_the_category_member_list():
    service, adapter = _classification_service(
        [
            _basket("layer-1", "Layer 1", ["bitcoin"], ["bitcoin"]),
            _basket("meme-token", "Meme", ["dogecoin"], ["dogecoin", "pepe"]),
        ]
    )

    result = service.get_workspace(CryptoScreenerRequest(narrative="Meme", limit=20))

    assert sorted(row.token_id for row in result.tokens) == ["dogecoin", "pepe"]
    assert all("Meme" in row.narrative_labels for row in result.tokens)
    assert not any("top three" in warning for warning in result.warnings)
    # La pantalla pide primero la lista de la narrativa filtrada.
    assert adapter.narrative_calls[-1]["priority_labels"] == ("Meme",)
    assert adapter.narrative_calls[-1]["member_fetch_budget"] is None


def test_narrative_screen_says_when_it_holds_only_the_top_three():
    service, _ = _classification_service(
        [
            _basket("layer-1", "Layer 1", ["bitcoin"], ["bitcoin"]),
            _basket("meme-token", "Meme", ["dogecoin"], None),
            _basket("gaming", "Gaming", [], None),
        ]
    )

    result = service.get_workspace(CryptoScreenerRequest(narrative="Meme", limit=20))

    assert [row.token_id for row in result.tokens] == ["dogecoin"]
    assert any(warning.startswith("The Meme screen lists only the top three names") for warning in result.warnings)
    assert any("Narrative labels for Gaming count only" in warning for warning in result.warnings)


def test_ai_narrative_matches_whole_words_only():
    service, _ = _classification_service([_basket("artificial-intelligence", "AI", [], None)])

    result = service.get_workspace(CryptoScreenerRequest(limit=20))

    labels = {row.token_id: row.narrative_labels for row in result.tokens}
    # "BNB Chain Ecosystem" contiene "ai" dentro de "chain", pero no es una categoría de IA.
    assert labels["cake"] == []
    assert labels["fetch-ai"] == ["AI"]


def test_detail_and_comparisons_do_not_spend_member_requests():
    service, adapter = _classification_service([_basket("layer-1", "Layer 1", ["bitcoin"], None)])

    service.get_token_detail("bitcoin")

    assert adapter.narrative_calls[-1]["member_fetch_budget"] == 0


# --- Adaptador de CoinGecko: categorías por id y listas de miembros ----------------------------------


_CATEGORY_ROWS = [
    {"id": "chain-abstraction", "name": "Chain Abstraction", "market_cap": 30.0, "top_3_coins_id": ["near"]},
    {"id": "layer-1", "name": "Layer 1 (L1)", "market_cap": 20.0, "top_3_coins_id": ["bitcoin"]},
    {"id": "layer-2", "name": "Layer 2 (L2)", "market_cap": 15.0, "top_3_coins_id": ["arbitrum"]},
    {"id": "layer-3-l3", "name": "Layer 3 (L3)", "market_cap": 1.0, "top_3_coins_id": ["orbs"]},
    {"id": "artificial-intelligence", "name": "Artificial Intelligence (AI)", "market_cap": 10.0, "top_3_coins_id": ["near"]},
    {"id": "meme-token", "name": "Meme", "market_cap": 12.0, "top_3_coins_id": ["dogecoin"]},
]


class _RecordingFetcher:
    def __init__(self, categories: list[dict], *, failing_categories: set[str] | None = None) -> None:
        self.categories = categories
        self.failing_categories = failing_categories or set()
        self.member_requests: list[str] = []

    def __call__(self, url: str, params=None, headers=None):
        del headers
        if url.endswith("/coins/categories"):
            return self.categories
        category = (params or {}).get("category")
        if url.endswith("/coins/markets") and category:
            self.member_requests.append(category)
            if category in self.failing_categories:
                raise RuntimeError("HTTP Error 429: Too Many Requests")
            return [{"id": f"{category}-member-{index}"} for index in range(3)] + [{"id": "pepe"}]
        raise AssertionError(f"unexpected request {url} {params}")


def _coingecko(tmp_path: Path, fetcher: _RecordingFetcher, *, api_key: str | None = None) -> CoinGeckoAdapter:
    adapter = CoinGeckoAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_json=fetcher)
    adapter.api_key = api_key  # sin clave salvo que la prueba la pida, aunque el entorno tenga una
    return adapter


def test_coingecko_matches_narratives_by_category_id_not_substring(tmp_path):
    fetcher = _RecordingFetcher(_CATEGORY_ROWS)
    baskets = _coingecko(tmp_path, fetcher).get_narrative_baskets(member_fetch_budget=0)

    by_label = {row.label: row.basket_id for row in baskets}
    # "Chain Abstraction" va antes por capitalización y contiene "ai", pero AI es su propia categoría.
    assert by_label["AI"] == "artificial-intelligence"
    assert by_label["Layer 3"] == "layer-3-l3"


def test_coingecko_keyword_fallback_uses_whole_words(tmp_path):
    rows = [row for row in _CATEGORY_ROWS if row["id"] != "artificial-intelligence"]
    rows.append({"id": "ai-agents", "name": "AI Agents", "market_cap": 5.0, "top_3_coins_id": []})
    baskets = _coingecko(tmp_path, _RecordingFetcher(rows)).get_narrative_baskets(member_fetch_budget=0)

    assert {row.label: row.basket_id for row in baskets}["AI"] == "ai-agents"


def test_coingecko_loads_member_lists_a_few_at_a_time_and_reuses_them(tmp_path):
    fetcher = _RecordingFetcher(_CATEGORY_ROWS)
    adapter = _coingecko(tmp_path, fetcher)

    first = adapter.get_narrative_baskets(priority_labels=("Meme",))
    # Sin clave: dos listas por carga, la narrativa filtrada primero y después las capas.
    assert fetcher.member_requests == ["meme-token", "layer-1"]
    loaded = {row.label for row in first if row.member_token_ids is not None}
    assert loaded == {"Meme", "Layer 1"}
    meme = next(row for row in first if row.label == "Meme")
    assert "pepe" in meme.member_token_ids
    assert meme.member_list_capped is False

    second = adapter.get_narrative_baskets()
    assert fetcher.member_requests == ["meme-token", "layer-1", "layer-2", "layer-3-l3"]
    assert {row.label for row in second if row.member_token_ids is not None} == {"Meme", "Layer 1", "Layer 2", "Layer 3"}

    adapter.get_narrative_baskets(member_fetch_budget=0)
    assert len(fetcher.member_requests) == 4  # con presupuesto 0 solo se leen listas guardadas


def test_coingecko_stops_member_requests_after_a_failure(tmp_path):
    fetcher = _RecordingFetcher(_CATEGORY_ROWS, failing_categories={"layer-1"})
    baskets = _coingecko(tmp_path, fetcher).get_narrative_baskets(member_fetch_budget=5)

    assert fetcher.member_requests == ["layer-1"]
    assert all(row.member_token_ids is None for row in baskets)


def test_coingecko_with_a_key_loads_every_member_list(tmp_path):
    fetcher = _RecordingFetcher(_CATEGORY_ROWS)
    baskets = _coingecko(tmp_path, fetcher, api_key="test-demo-key").get_narrative_baskets()

    # Cada narrativa más las listas de stablecoins y activos tokenizados (GUA-20261202-6).
    assert len(fetcher.member_requests) == len(baskets) + 2
    assert {"stablecoins", "tokenized-products"} <= set(fetcher.member_requests)
    assert all(row.member_token_ids is not None for row in baskets)
# --- Una base de mercado para toda la pestaña (GUA-20261202-5) --------------------------------------


def test_detail_takes_price_and_changes_from_the_screen_market_row():
    adapter = _FakeMarketAdapter()
    detail = adapter._tokens["solana"]
    # El detalle de CoinGecko trae su propio 7D (12,1 %); la fila de la pantalla dice 9,4 %.
    adapter.market_rows = {
        "solana": replace(detail, price_change_pct_7d=9.4, current_price=151.25, categories=[], origin="coingecko.coins.markets")
    }
    service = CryptoService(market_adapter=adapter, dex_adapter=_FakeDexAdapter())

    token = service.get_token_detail("solana")

    assert token is not None
    assert token.price_change_pct_7d == 9.4
    assert token.current_price == 151.25
    # Las categorías y la cadena siguen saliendo del detalle.
    assert token.categories == ["Layer 1", "Smart Contract Platform"]
    assert token.origin == "coingecko.coins.markets+coins.detail"
    assert token.transformation_note.startswith("Price, market cap, volume and the 24H/7D/30D changes come from")
    assert "7D +9.4%" in token.screen_rationale


def test_detail_without_a_market_row_says_which_basis_it_shows():
    service = CryptoService(market_adapter=_FakeMarketAdapter(), dex_adapter=_FakeDexAdapter())

    token = service.get_token_detail("uniswap")

    assert token is not None
    assert token.price_change_pct_7d == 4.0
    assert token.transformation_note.startswith("Price and the 24H/7D/30D changes come from CoinGecko's coin detail")


class _RateLimitedDetailAdapter(_FakeMarketAdapter):
    def get_token(self, token_id: str, *, force_refresh: bool = False):
        del token_id, force_refresh
        raise CryptoProviderUnavailableError("CoinGecko", RuntimeError("HTTP Error 429: Too Many Requests"))


def test_detail_falls_back_to_the_market_row_when_coingecko_rate_limits():
    adapter = _RateLimitedDetailAdapter()
    adapter.market_rows = {"solana": replace(adapter._tokens["solana"], categories=[], chain=None)}
    service = CryptoService(market_adapter=adapter, dex_adapter=_FakeDexAdapter())

    token = service.get_token_detail("solana")

    assert token is not None
    assert token.current_price == 1.0
    assert any(warning.startswith("CoinGecko is rate-limiting requests (HTTP 429) and this token's detail") for warning in token.warnings)


def test_detail_without_any_stored_copy_raises_the_provider_error():
    service = CryptoService(market_adapter=_RateLimitedDetailAdapter(), dex_adapter=_FakeDexAdapter())

    with pytest.raises(CryptoProviderUnavailableError) as raised:
        service.get_token_detail("solana")

    assert raised.value.rate_limited is True
    assert "HTTP 429" in str(raised.value)


def test_basket_members_outside_the_screen_load_in_one_market_request():
    adapter = _FakeMarketAdapter()
    adapter._narratives = [
        CryptoNarrativeBasketRecord(
            basket_id="layer-1",
            label="Layer 1",
            description=None,
            market_cap=1.0,
            market_cap_change_pct_24h=0.0,
            volume_24h=1.0,
            top_tokens=[
                CryptoBasketConstituent(token_id="solana"),
                CryptoBasketConstituent(token_id="near"),
                CryptoBasketConstituent(token_id="sui"),
            ],
            source_provider="coingecko",
            retrieved_at=_RETRIEVED_AT,
            origin="coingecko.coins.categories",
        )
    ]
    adapter.extra_rows = {"near": _plain_token("near", "near", rank=30, market_cap=5_000_000_000)}
    service = CryptoService(market_adapter=adapter, dex_adapter=_FakeDexAdapter())

    comparison = service.get_comparison("solana")

    assert comparison is not None and comparison.target_label == "Layer 1"
    assert adapter.market_row_requests == [["near", "sui"]]


# --- Textos sin inferencias cuando falta el dato (GUA-20261202-7) -------------------------------------


class _NoPoolDexAdapter(_FakeDexAdapter):
    def get_liquidity_summary(self, token: CryptoTokenRecord, *, force_refresh: bool = False):
        del force_refresh
        return CryptoDexLiquiditySummary(
            token_id=token.token_id,
            lookup_strategy="search_fallback",
            source_provider="geckoterminal",
            retrieved_at=token.retrieved_at,
            origin="geckoterminal.liquidity_summary",
        )


def test_flow_summary_without_pools_says_so_once_and_infers_nothing_else():
    service = CryptoService(market_adapter=_FakeMarketAdapter(), dex_adapter=_NoPoolDexAdapter())

    summary = service.get_flow_summary("bitcoin")

    assert summary is not None
    assert summary.flow_signal_label == "unavailable"
    assert summary.summary == (
        "No DEX flow reading for Bitcoin: it has no token contract for a DEX lookup, and the pool search found no BTC pair."
    )


def test_flow_summary_with_pools_but_no_trades_does_not_call_them_balanced():
    class _QuietPools(_FakeDexAdapter):
        def get_liquidity_summary(self, token: CryptoTokenRecord, *, force_refresh: bool = False):
            summary = super().get_liquidity_summary(token, force_refresh=force_refresh)
            pools = [replace(pool, buys_24h=0, sells_24h=0) for pool in summary.pools]
            return replace(summary, pools=pools, total_buys_24h=0, total_sells_24h=0)

    service = CryptoService(market_adapter=_FakeMarketAdapter(), dex_adapter=_QuietPools())

    summary = service.get_flow_summary("solana")

    assert summary is not None
    assert summary.summary == "No DEX flow reading for Solana: its 2 matched pools report no trades in the last 24 hours."


def test_comparison_text_says_missing_figures_are_unavailable():
    adapter = _FakeMarketAdapter()
    adapter._tokens["uniswap"] = replace(
        adapter._tokens["uniswap"],
        market_cap=None,
        price_change_pct_7d=None,
        turnover_ratio_24h=None,
    )
    service = CryptoService(market_adapter=adapter, dex_adapter=_FakeDexAdapter())

    comparison = service.get_comparison("bitcoin", target_token_id="uniswap")

    assert comparison is not None
    assert comparison.summary == (
        "relative size versus Uniswap is unavailable; 7D comparison is unavailable; turnover comparison is unavailable."
    )


# --- Adaptador: una llamada por dato y 429 visible (GUA-20261202-10) ---------------------------------


_DETAIL_PAYLOAD = {
    "id": "pepe",
    "symbol": "pepe",
    "name": "Pepe",
    "asset_platform_id": "ethereum",
    "platforms": {"ethereum": "0x6982508145454ce325ddbe47a25d4ec3d2311933"},
    "categories": ["Meme"],
    "market_data": {
        "current_price": {"usd": 3.44e-06},
        "market_cap": {"usd": 1_400_000_000},
        "total_volume": {"usd": 250_000_000},
        "price_change_percentage_7d": 3.87,
    },
}


class _SlowDetailFetcher:
    """Cuenta las llamadas y tarda lo bastante para que las peticiones coincidan."""

    def __init__(self) -> None:
        self.calls = 0
        self._lock = threading.Lock()
        self.release = threading.Event()

    def __call__(self, url: str, params=None, headers=None):
        del params, headers
        assert url.endswith("/coins/pepe")
        with self._lock:
            self.calls += 1
        self.release.wait(timeout=5)
        return _DETAIL_PAYLOAD


def test_simultaneous_detail_requests_share_one_coingecko_call(tmp_path):
    fetcher = _SlowDetailFetcher()
    adapter = CoinGeckoAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_json=fetcher)
    results: list = []

    threads = [threading.Thread(target=lambda: results.append(adapter.get_token("pepe"))) for _ in range(4)]
    for thread in threads:
        thread.start()
    fetcher.release.set()
    for thread in threads:
        thread.join(timeout=10)

    assert fetcher.calls == 1
    assert len(results) == 4 and all(row is not None and row.token_id == "pepe" for row in results)


def _raise_429(url: str, params=None, headers=None):
    del url, params, headers
    raise RuntimeError("HTTP Error 429: Too Many Requests")


def test_a_rate_limit_without_a_stored_copy_is_a_readable_provider_error(tmp_path):
    adapter = CoinGeckoAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_json=_raise_429)

    with pytest.raises(CryptoProviderUnavailableError) as raised:
        adapter.get_token("pepe")

    assert raised.value.rate_limited is True
    assert str(raised.value).startswith("CoinGecko is rate-limiting Gamma's requests (HTTP 429)")


def test_a_rate_limit_serves_the_stored_copy_and_says_so(tmp_path):
    cache = CacheService(base_dir=tmp_path / "cache")
    stored_at = datetime(2026, 12, 2, 16, 5, tzinfo=timezone.utc)
    cache.set_json(
        cache.make_key("crypto", "coingecko", "detail", "pepe"),
        {"retrieved_at": stored_at.isoformat(), "payload": _DETAIL_PAYLOAD},
    )
    history_key = cache.make_key("crypto", "coingecko", "history", "pepe", "30")
    cache.set_json(history_key, {"retrieved_at": stored_at.isoformat(), "payload": {"prices": [[1764633600000, 3.4e-06]]}})
    adapter = CoinGeckoAdapter(cache, fetch_json=_raise_429)

    token = adapter.get_token("pepe", force_refresh=True)
    points, warnings = adapter.get_price_history_result("pepe", days=30, force_refresh=True)

    expected = "CoinGecko is rate-limiting requests (HTTP 429); showing the copy stored at 2026-12-02 16:05 UTC."
    assert token is not None and token.warnings == [expected]
    assert len(points) == 1 and warnings == [expected]


def test_market_rows_are_reused_for_the_detail_and_loaded_together(tmp_path):
    requests: list[dict] = []

    def fetcher(url: str, params=None, headers=None):
        del headers
        requests.append(dict(params or {}))
        assert url.endswith("/coins/markets")
        ids = str((params or {}).get("ids") or "pepe").split(",")
        return [
            {"id": token_id, "symbol": token_id[:4], "name": token_id.title(), "current_price": 1.0,
             "price_change_percentage_7d_in_currency": 1.82}
            for token_id in ids
        ]

    adapter = CoinGeckoAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_json=fetcher)
    adapter.list_tokens(limit=60)
    row = adapter.cached_market_row("pepe")
    members = adapter.get_market_rows(["sui", "near"])

    assert row is not None and row.price_change_pct_7d == 1.82
    assert adapter.cached_market_row("unknown-token") is None
    assert [member.token_id for member in members] == ["near", "sui"]
    assert len(requests) == 2 and requests[1]["ids"] == "near,sui"


def test_an_old_market_row_is_not_reused(tmp_path):
    adapter = CoinGeckoAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_json=_raise_429)
    row = _plain_token("pepe", "pepe", rank=53, market_cap=1_400_000_000)
    adapter._remember_market_rows([row], datetime.now(timezone.utc) - timedelta(minutes=45))

    assert adapter.cached_market_row("pepe") is None


# --- Stablecoins y activos tokenizados fuera de los rankings de flujo (GUA-20261202-6) -------------


def test_stablecoins_and_tokenized_assets_get_no_screen_score():
    service, adapter = _classification_service([_basket("meme-token", "Meme", ["dogecoin"], ["dogecoin", "pepe"])])
    adapter._tokens["usd1-wlfi"] = _plain_token("usd1-wlfi", "usd1", rank=35, market_cap=3_000_000_000)
    adapter._tokens["new-dollar"] = _plain_token("new-dollar", "ndl", rank=150, market_cap=100_000_000)
    adapter._tokens["pax-gold"] = _plain_token("pax-gold", "paxg", rank=46, market_cap=1_500_000_000)
    adapter.asset_class_members = {"stablecoin": frozenset({"new-dollar"})}

    result = service.get_workspace(CryptoScreenerRequest(limit=20, sort_by="screen_score_desc"))

    by_id = {row.token_id: row for row in result.tokens}
    assert by_id["tether"].asset_class == "stablecoin"  # categoría "Stablecoins" del propio token
    assert by_id["new-dollar"].asset_class == "stablecoin"  # lista de miembros de CoinGecko
    assert by_id["usd1-wlfi"].asset_class == "stablecoin"  # lista de respaldo de Gamma
    assert by_id["pax-gold"].asset_class == "tokenized_asset"
    assert by_id["dogecoin"].asset_class is None
    for token_id in ("tether", "new-dollar", "usd1-wlfi", "pax-gold"):
        assert by_id[token_id].screen_score is None
        assert "not scored" in by_id[token_id].screen_rationale
    assert by_id["dogecoin"].screen_score is not None
    # Sin puntuación, quedan al final del orden por puntuación.
    order = [row.token_id for row in result.tokens]
    scored = [row.token_id for row in result.tokens if row.screen_score is not None]
    assert order[: len(scored)] == scored
    # Solo falta la lista de activos tokenizados, y la cabecera lo dice.
    assert any("Tokenized Assets member list loads" in warning for warning in result.warnings)


def test_a_stablecoin_issuer_is_not_a_stablecoin():
    service, adapter = _classification_service([])
    adapter._tokens["aave"] = _plain_token(
        "aave", "aave", rank=40, market_cap=4_000_000_000, categories=["Stablecoin Issuer", "Decentralized Finance (DeFi)"]
    )
    adapter._tokens["bridged-usdc-x"] = _plain_token(
        "bridged-usdc-x", "usdc.x", rank=200, market_cap=100_000_000, categories=["Bridged Stablecoin"]
    )
    adapter.asset_class_members = {"stablecoin": frozenset(), "tokenized_asset": frozenset()}

    result = service.get_workspace(CryptoScreenerRequest(limit=20))

    by_id = {row.token_id: row for row in result.tokens}
    assert by_id["aave"].asset_class is None
    assert by_id["aave"].screen_score is not None
    assert by_id["bridged-usdc-x"].asset_class == "stablecoin"
    # Con las dos listas cargadas no hay aviso de respaldo.
    assert not any("member list" in warning and "stablecoins" in warning for warning in result.warnings)


def test_coingecko_loads_asset_class_lists_after_the_layers(tmp_path):
    fetcher = _RecordingFetcher(_CATEGORY_ROWS)
    adapter = _coingecko(tmp_path, fetcher)

    adapter.get_narrative_baskets()
    assert adapter.get_asset_class_members() == {}
    adapter.get_narrative_baskets()
    # Sin clave, dos listas por carga: primero las capas y después las stablecoins.
    assert fetcher.member_requests == ["layer-1", "layer-2", "layer-3-l3", "stablecoins"]
    members = adapter.get_asset_class_members()
    assert set(members) == {"stablecoin"}
    assert "stablecoins-member-0" in members["stablecoin"]

    adapter.get_narrative_baskets(member_fetch_budget=0)
    assert len(fetcher.member_requests) == 4  # el detalle y las comparaciones no piden listas

    adapter.get_narrative_baskets()
    assert fetcher.member_requests[4:] == ["tokenized-products", "artificial-intelligence"]
    assert set(adapter.get_asset_class_members()) == {"stablecoin", "tokenized_asset"}


# --- Precio del token en cada pool (GUA-20261202-8) ------------------------------------------------

_PEPE = "0x6982508145454ce325ddbe47a25d4ec3d2311933"
_WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
_ARRKY = "0x00000000000000000000000000000000000a4c4b"


def _pool_item(name: str, base: str, quote: str, base_price: float, quote_price: float, reserve: float, change: float):
    return {
        "id": f"eth_{base[-6:]}{quote[-6:]}",
        "attributes": {
            "name": name,
            "address": f"{base[-6:]}{quote[-6:]}",
            "base_token_price_usd": str(base_price),
            "quote_token_price_usd": str(quote_price),
            "reserve_in_usd": str(reserve),
            "volume_usd": {"h24": "1000"},
            "price_change_percentage": {"h24": str(change)},
            "transactions": {"h24": {"buys": 10, "sells": 8, "buyers": 5, "sellers": 4}},
        },
        "relationships": {
            "base_token": {"data": {"id": f"eth_{base}", "type": "token"}},
            "quote_token": {"data": {"id": f"eth_{quote}", "type": "token"}},
            "dex": {"data": {"id": "uniswap_v2", "type": "dex"}},
        },
    }


class _PoolFetcher:
    def __init__(self, pools: list[dict]) -> None:
        self.pools = pools

    def __call__(self, url: str, params=None, headers=None):
        del params, headers
        if url.endswith("/networks"):
            return {"data": [{"id": "eth", "attributes": {"coingecko_asset_platform_id": "ethereum"}}], "links": {}}
        if url.endswith("/pools"):
            return {"data": self.pools}
        raise AssertionError(f"unexpected request {url}")


def _pepe(**changes) -> CryptoTokenRecord:
    token = _plain_token("pepe", "pepe", rank=53, market_cap=1_400_000_000)
    return replace(token, current_price=0.0000034, contract_address=_PEPE, **changes)


def test_pool_price_comes_from_the_side_of_the_pair_the_token_is_on(tmp_path):
    fetcher = _PoolFetcher(
        [
            _pool_item("PEPE / WETH 0.3%", _PEPE, _WETH, 0.00000338, 1611.54, 22_000_000, 1.5),
            # PEPE es el token cotizado: el precio base (4,68e-7) es el de ARRKY, no el de PEPE.
            _pool_item("ARRKY / PEPE", _ARRKY, _PEPE, 0.000000468, 0.00000341, 900_000, -12.0),
        ]
    )
    adapter = GeckoTerminalAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_json=fetcher)

    summary = adapter.get_liquidity_summary(_pepe())

    weth, arrky = summary.pools
    assert (weth.venue_side, weth.venue_price_basis) == ("base", "contract")
    assert weth.venue_price_usd == pytest.approx(0.00000338)
    assert weth.venue_price_deviation_pct == pytest.approx(-0.5882, abs=1e-3)
    assert weth.price_change_pct_24h == pytest.approx(1.5)
    assert (arrky.venue_side, arrky.venue_price_basis) == ("quote", "contract")
    assert arrky.venue_price_usd == pytest.approx(0.00000341)
    assert arrky.venue_price_deviation_pct == pytest.approx(0.2941, abs=1e-3)
    assert arrky.base_token_price_usd == pytest.approx(0.000000468)  # el dato de GeckoTerminal, sin tocar
    # La variación 24H de GeckoTerminal es la de ARRKY, así que para PEPE no se da.
    assert arrky.price_change_pct_24h is None
    assert "side of the pair" in summary.transformation_note


def test_pool_price_without_a_contract_uses_the_symbol_and_skips_ambiguous_pairs(tmp_path):
    fetcher = _PoolFetcher(
        [
            _pool_item("DOGE / SOL", "D0GEbase000001", "So1quote000001", 0.0571, 68.9, 125_000, 2.0),
            _pool_item("WIF / DOGE", "W1Fbase0000001", "D0GEquote00001", 1.21, 0.0563, 60_000, 4.0),
            _pool_item("DOGE / DOGE", "D0GEother00001", "D0GEpeg000001", 0.00157, 0.0563, 22_000, 9.0),
        ]
    )
    adapter = GeckoTerminalAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_json=fetcher)
    doge = replace(_plain_token("dogecoin", "doge", rank=9, market_cap=20_000_000_000), current_price=0.0566)

    summary = adapter.get_liquidity_summary(doge)

    assert summary.lookup_strategy == "search_fallback"
    by_name = {pool.pair_name: pool for pool in summary.pools}
    assert (by_name["DOGE / SOL"].venue_side, by_name["DOGE / SOL"].venue_price_basis) == ("base", "symbol")
    assert by_name["DOGE / SOL"].venue_price_usd == pytest.approx(0.0571)
    assert (by_name["WIF / DOGE"].venue_side, by_name["WIF / DOGE"].venue_price_basis) == ("quote", "symbol")
    assert by_name["WIF / DOGE"].venue_price_usd == pytest.approx(0.0563)
    # El símbolo está en los dos lados: no se sabe cuál es DOGE, así que no hay precio y no cuenta.
    assert "DOGE / DOGE" not in by_name
    (ambiguous,) = summary.excluded_pools
    assert ambiguous.pair_name == "DOGE / DOGE"
    assert (ambiguous.venue_side, ambiguous.venue_price_usd, ambiguous.venue_price_deviation_pct) == (None, None, None)
    assert ambiguous.price_change_pct_24h is None
    assert ambiguous.excluded_reason == "both sides read DOGE"
    # Sin exclusiones por precio, el aviso no explica la tolerancia de precio.
    (warning,) = [item for item in summary.warnings if "search-matched" in item]
    assert warning == "Gamma left 1 search-matched pool out of the DEX totals (1: both sides read DOGE)."


# --- Pools de la búsqueda que no son el token (GUA-20261203-1) ---------------------------------------


def _bitcoin() -> CryptoTokenRecord:
    token = _plain_token("bitcoin", "btc", rank=1, market_cap=1_100_000_000_000)
    return replace(token, current_price=54_578.0, contract_address=None)


def test_search_matched_pools_of_other_tokens_stay_out_of_the_totals(tmp_path):
    fetcher = _PoolFetcher(
        [
            # Otro token llamado BTC en Solana: 822 M USD de reserva y un precio un 48,8 % por encima.
            _pool_item("BTC / USDC", "So1btc00000001", "EPjusdc0000001", 81_194.61, 1.0, 822_515_318, -48.6),
            _pool_item("BTC / RUNE", "BTC.BTC0000001", "THOR.RUNE00001", 54_331.53, 0.54, 22_509_720, -7.4),
            # "cirBTC /" contiene "BTC /", pero ninguno de los dos lados es BTC.
            _pool_item("cirBTC / WBTC 0.01%", "0x72dfb2e44f59", "0x2260fac5e554", 55_109.41, 55_122.79, 16_076_079, 0.1),
            _pool_item("BTC / USDT", "TN3W4H6rK2ce4v", "TR7NHqjeKQxGTC", 53_241.14, 1.0, 1_955_245, -2.0),
        ]
    )
    adapter = GeckoTerminalAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_json=fetcher)

    summary = adapter.get_liquidity_summary(_bitcoin())

    assert summary.lookup_strategy == "search_fallback"
    assert [pool.pair_name for pool in summary.pools] == ["BTC / RUNE", "BTC / USDT"]
    assert summary.total_reserve_usd == pytest.approx(22_509_720 + 1_955_245)
    assert summary.total_buys_24h == 20
    assert summary.excluded_pool_count == 2
    reasons = {pool.pair_name: pool.excluded_reason for pool in summary.excluded_pools}
    assert reasons == {
        "BTC / USDC": "price more than 10% from the aggregate",
        "cirBTC / WBTC 0.01%": "neither side is BTC",
    }
    assert any(
        "left 2 search-matched pools out of the DEX totals" in warning and "another token named BTC" in warning
        for warning in summary.warnings
    )
    # El aviso no debe parecer un fallo de la búsqueda (el resumen de flujo busca "failed").
    assert not any("failed" in warning.lower() for warning in summary.warnings)


def test_contract_matched_pools_always_count(tmp_path):
    fetcher = _PoolFetcher(
        [
            _pool_item("PEPE / WETH 0.3%", _PEPE, _WETH, 0.00000338, 1611.54, 22_000_000, 1.5),
            # Un pool del propio contrato con una dislocación grande cuenta: es justo lo que hay que ver (-8).
            _pool_item("PEPE / WETH 1%", _PEPE, _WETH, 0.0000045, 1611.54, 30_000, 2.0),
        ]
    )
    adapter = GeckoTerminalAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_json=fetcher)

    summary = adapter.get_liquidity_summary(_pepe())

    assert summary.lookup_strategy == "contract_lookup"
    assert len(summary.pools) == 2
    assert summary.pools[1].venue_price_deviation_pct == pytest.approx(32.35, abs=0.01)
    assert (summary.excluded_pools, summary.excluded_pool_count) == ([], 0)


class _OnlyExcludedPoolsDexAdapter(_FakeDexAdapter):
    def get_liquidity_summary(self, token: CryptoTokenRecord, *, force_refresh: bool = False):
        del force_refresh
        return CryptoDexLiquiditySummary(
            token_id=token.token_id,
            lookup_strategy="search_fallback",
            excluded_pool_count=3,
            warnings=["Gamma left 3 search-matched pools out of the DEX totals (3: price more than 10% from the aggregate)."],
            source_provider="geckoterminal",
            origin="geckoterminal.liquidity_summary",
        )


def test_flow_summary_says_when_the_search_found_only_other_tokens():
    service = CryptoService(market_adapter=_FakeMarketAdapter(), dex_adapter=_OnlyExcludedPoolsDexAdapter())

    flow = service.get_flow_summary("bitcoin")

    assert flow.summary == (
        "No DEX flow reading for Bitcoin: the pool search found no pool that is verifiably BTC "
        "(3 left out of the totals; see the warning)."
    )
