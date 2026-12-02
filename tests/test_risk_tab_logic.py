from __future__ import annotations

import json
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from src.analytics.var import parametric_var
from src.application.portfolio_service import PortfolioPerformanceRequest, PortfolioService
from src.api.schemas.risk import RiskComputeResponseModel
from src.application.risk_service import RiskComputeRequest, RiskService
from src.models.instruments import InstrumentDefaults
from src.models.portfolio import PortfolioSnapshot, PositionItem
from src.models.research_lab import ResearchBookRiskLeg, ResearchObjectReturnPoint
from src.services.cache import CacheService


class _StubClient:
    mock = True


class _StubMarketData:
    def __init__(self, fx_history: pd.Series | None = None, fx_rate: float | None = None, cache=None) -> None:
        self._fx_history = fx_history
        self._fx_rate = fx_rate
        self.cache = cache

    def drain_errors(self):
        return []

    def fetch_fx_history(self, base, quote, lookback_days):
        return self._fx_history

    def fetch_fx_rate(self, base, quote):
        return self._fx_rate


class _StubMockService:
    def __init__(self, histories=None) -> None:
        self._histories = dict(histories or {})

    def load_history(self, symbol):
        return self._histories.get(symbol)


class _StubFXService:
    def __init__(self, rate: float | None = None) -> None:
        self._rate = rate

    def get_rate(self, base, quote):
        return self._rate


class _StubRiskFreeService:
    def __init__(self, daily_return: float = 0.0001) -> None:
        self.daily_return = daily_return

    def get_usd_daily_returns(self, start, end):
        index = pd.date_range(start, end, freq="B")
        return pd.Series(self.daily_return, index=index), []


class _StubHistoryStore:
    def append_snapshot(self, *args, **kwargs) -> None:
        return None

    def load_series(self, *args, **kwargs) -> pd.DataFrame:
        return pd.DataFrame()

    def clear(self) -> None:
        return None


class _PriceProvider:
    def __init__(self, price_map) -> None:
        self.price_map = dict(price_map)

    def load_prices(self, snapshot, lookback_days, progress_cb=None):
        symbols = list(self.price_map.keys())
        if progress_cb is not None:
            total = len(symbols)
            for index, symbol in enumerate(symbols, start=1):
                progress_cb(index, total, symbol)
        return dict(self.price_map), []


def _make_snapshot(positions, net_liq=100.0):
    for position in positions:
        if position.instrument_id is None:
            position.instrument_id = position.symbol
        if position.display_symbol is None:
            position.display_symbol = position.symbol
    return PortfolioSnapshot(
        timestamp=datetime(2026, 2, 22),
        base_currency="USD",
        account_summary={},
        positions=positions,
        net_liquidation=net_liq,
        total_market_value=net_liq,
        total_cash=0.0,
    )


def _make_risk_service(market_data=None, mock_service=None, benchmark_defaults=None, risk_free_service=None):
    return RiskService(
        client=_StubClient(),
        market_data=market_data or _StubMarketData(),
        mock_service=mock_service or _StubMockService(),
        risk_free_service=risk_free_service,
        benchmark_defaults=benchmark_defaults,
    )


def _make_portfolio_service(market_data=None, fx_service=None, data_provider=None, mock_service=None, benchmark_defaults=None):
    return PortfolioService(
        client=_StubClient(),
        market_data=market_data or _StubMarketData(),
        fx_service=fx_service or _StubFXService(),
        history_store=_StubHistoryStore(),
        data_provider=data_provider,
        mock_service=mock_service or _StubMockService(),
        benchmark_defaults=benchmark_defaults,
    )


def _compute_payload(prices, snapshot, **overrides):
    service = _make_risk_service()
    request = RiskComputeRequest(
        snapshot=snapshot,
        alpha=overrides.get("alpha", 0.95),
        lookback_days=overrides.get("lookback_days", 252),
        horizon_days=overrides.get("horizon_days", 1),
        mc_horizon_days=overrides.get("mc_horizon_days", 10),
        mc_simulation_model=overrides.get("mc_simulation_model", "Gaussian"),
        mc_num_simulations=overrides.get("mc_num_simulations", 2000),
        beta_window=overrides.get("beta_window", 63),
        benchmark_symbol=overrides.get("benchmark_symbol", "SPY"),
        base_currency=overrides.get("base_currency", "USD"),
        recommended_min_obs=overrides.get("recommended_min_obs", 60),
    )
    return service.compute(request, data_provider=_PriceProvider(prices))


def test_compute_aligns_covariance_to_weight_order():
    idx = pd.date_range("2026-01-02", periods=6, freq="B")
    prices = {
        "A": pd.Series([100, 101, 99, 100, 102, 103], index=idx),
        "B": pd.Series([50, 51, 52, 50, 49, 50], index=idx),
    }
    snapshot = _make_snapshot(
        [
            PositionItem("B", "STK", "USD", 1, None, None, None, None, base_market_value=80.0),
            PositionItem("A", "STK", "USD", 1, None, None, None, None, base_market_value=20.0),
        ],
        net_liq=100.0,
    )

    payload = _compute_payload(prices, snapshot)
    results = payload.results
    returns_df = payload.returns_df
    contrib = payload.contributions
    weights = payload.weights
    component_var = payload.component_var

    expected_weights = weights.reindex(["A", "B"])
    expected_cov = returns_df[["A", "B"]].cov().values
    expected_param_var_r = parametric_var(expected_weights.values, expected_cov, 0.95)

    assert results.covered_portfolio_value == 100.0
    assert results.parametric_var is not None
    assert expected_param_var_r is not None
    assert abs((results.parametric_var / results.covered_portfolio_value) - expected_param_var_r) < 1e-12
    assert abs(component_var.sum() - results.parametric_var) < 1e-10
    assert set(contrib.index) == {"A", "B"}


def test_compute_research_book_uses_validated_strategy_lab_return_stream_directly():
    idx = pd.date_range("2026-01-02", periods=6, freq="B")
    strategy_returns = pd.Series([0.01, -0.02, 0.015, -0.005, 0.012, 0.004], index=idx)
    unrelated_prices = {
        "STRATEGY_BOOK": pd.Series([100, 120, 80, 130, 90, 140], index=idx),
    }
    snapshot = _make_snapshot(
        [
            PositionItem(
                "STRATEGY_BOOK",
                "BOOK",
                "USD",
                1,
                None,
                100000,
                100000,
                None,
                weight=1.0,
                base_market_value=100000.0,
                instrument_id="strategy_research_book:jets-xle",
                provider="gamma_strategy_lab",
                provider_id="strategy_research_book:jets-xle",
            ),
        ],
        net_liq=100000.0,
    )
    service = _make_risk_service()
    request = RiskComputeRequest(
        snapshot=snapshot,
        alpha=0.95,
        lookback_days=252,
        horizon_days=1,
        mc_horizon_days=10,
        mc_simulation_model="Gaussian",
        mc_num_simulations=1000,
        beta_window=3,
        benchmark_symbol="SPY",
        base_currency="USD",
        include_monte_carlo=False,
        recommended_min_obs=3,
        source_scope="research_book",
        source_label="Strategy Lab book: JETS / XLE",
        source_object_id="strategy_research_book:jets-xle",
        source_origin="research_service.strategy_lab.portfolio_compose",
        research_book_returns=strategy_returns,
    )

    payload = service.compute(request, data_provider=_PriceProvider(unrelated_prices))

    pd.testing.assert_series_equal(payload.portfolio_returns, strategy_returns, check_names=False)
    assert payload.source_scope == "research_book"
    assert payload.source_label == "Strategy Lab book: JETS / XLE"
    assert payload.results.aligned_obs_count == len(strategy_returns)
    assert payload.results.risk_coverage_ratio == 1.0
    assert payload.returns_df.columns.tolist() == ["strategy_research_book:jets-xle"]
    assert any("Strategy Lab research book" in warning for warning in payload.results.warnings)
    assert any("predates per-leg risk history" in warning for warning in payload.results.warnings)


def test_compute_research_book_preserves_signed_per_leg_risk_contributions():
    idx = pd.date_range("2026-01-02", periods=6, freq="B")
    xom = pd.Series([0.010, -0.006, 0.012, -0.004, 0.009, 0.003], index=idx)
    amd = pd.Series([-0.008, 0.015, -0.010, 0.018, -0.006, 0.011], index=idx)
    aggregate = (xom * 0.6) + (amd * -0.4)
    snapshot = _make_snapshot(
        [
            PositionItem(
                "STRATEGY_BOOK",
                "BOOK",
                "USD",
                1,
                None,
                100000,
                100000,
                None,
                weight=1.0,
                base_market_value=100000.0,
                instrument_id="strategy_research_book:xom-amd",
            ),
        ],
        net_liq=100000.0,
    )
    legs = [
        ResearchBookRiskLeg(
            leg_id="1:leg:xom",
            label="XOM",
            symbol="XOM",
            instrument_id="leg:xom",
            weight=0.6,
            return_points=[
                ResearchObjectReturnPoint(timestamp=timestamp.isoformat(), value=float(value))
                for timestamp, value in xom.items()
            ],
        ),
        ResearchBookRiskLeg(
            leg_id="2:leg:amd",
            label="AMD",
            symbol="AMD",
            instrument_id="leg:amd",
            weight=-0.4,
            return_points=[
                ResearchObjectReturnPoint(timestamp=timestamp.isoformat(), value=float(value))
                for timestamp, value in amd.items()
            ],
        ),
    ]
    service = _make_risk_service()
    request = RiskComputeRequest(
        snapshot=snapshot,
        alpha=0.95,
        lookback_days=252,
        horizon_days=1,
        mc_horizon_days=10,
        mc_simulation_model="Gaussian",
        mc_num_simulations=1000,
        beta_window=3,
        benchmark_symbol="SPY",
        base_currency="USD",
        include_monte_carlo=False,
        recommended_min_obs=3,
        source_scope="research_book",
        research_book_returns=aggregate,
        research_book_legs=legs,
    )

    payload = service.compute(request)

    pd.testing.assert_series_equal(payload.portfolio_returns, aggregate, check_names=False)
    assert payload.returns_df.columns.tolist() == ["strategy_research_book:xom-amd"]
    assert payload.contribution_returns_df is not None
    assert payload.contribution_returns_df.columns.tolist() == ["1:leg:xom", "2:leg:amd"]
    assert payload.weights.tolist() == pytest.approx([0.6, -0.4])
    assert set(payload.contributions.index) == {"1:leg:xom", "2:leg:amd"}
    assert payload.contribution_metadata["1:leg:xom"]["symbol"] == "XOM"
    assert payload.contribution_metadata["2:leg:amd"]["symbol"] == "AMD"
    assert not any("compatibility row" in warning for warning in payload.results.warnings)


def test_compute_research_book_thin_leg_history_falls_back_to_aggregate_row():
    idx = pd.date_range("2026-01-02", periods=4, freq="B")
    aggregate = pd.Series([0.01, -0.01, 0.005, 0.002], index=idx)
    snapshot = _make_snapshot(
        [PositionItem("STRATEGY_BOOK", "BOOK", "USD", 1, None, 100000, 100000, None, base_market_value=100000.0)],
        net_liq=100000.0,
    )
    thin_leg = ResearchBookRiskLeg(
        leg_id="1:thin",
        label="Thin",
        symbol="THIN",
        instrument_id="leg:thin",
        weight=1.0,
        return_points=[ResearchObjectReturnPoint(timestamp=idx[0].isoformat(), value=0.01)],
    )
    request = RiskComputeRequest(
        snapshot=snapshot,
        alpha=0.95,
        lookback_days=252,
        horizon_days=1,
        mc_horizon_days=10,
        mc_simulation_model="Gaussian",
        mc_num_simulations=1000,
        beta_window=3,
        benchmark_symbol="SPY",
        base_currency="USD",
        include_monte_carlo=False,
        source_scope="research_book",
        research_book_returns=aggregate,
        research_book_legs=[thin_leg],
    )

    payload = _make_risk_service().compute(request)

    assert payload.returns_df.columns.tolist() == ["STRATEGY_BOOK"]
    assert payload.contribution_returns_df.columns.tolist() == ["STRATEGY_BOOK"]
    assert any("fewer than two usable" in warning for warning in payload.results.warnings)
    assert any("aggregate compatibility row" in warning for warning in payload.results.warnings)


def test_portfolio_service_compute_performance_normalizes_mixed_currency_histories():
    idx = pd.date_range("2026-01-02", periods=6, freq="B")
    prices = {
        "USD_ASSET": pd.Series([100.0, 101.0, 102.0, 103.0, 104.0, 105.0], index=idx),
        "EUR_ASSET": pd.Series([100.0, 100.0, 100.0, 100.0, 100.0, 100.0], index=idx),
    }
    fx_history = pd.Series([1.0, 1.1, 1.2, 1.3, 1.4, 1.5], index=idx)
    benchmark_history = pd.Series([300.0, 301.0, 302.0, 303.0, 304.0, 305.0], index=idx)
    snapshot = _make_snapshot(
        [
            PositionItem("USD_ASSET", "STK", "USD", 1, None, None, None, None, base_market_value=50.0),
            PositionItem("EUR_ASSET", "STK", "EUR", 1, None, None, None, None, base_market_value=50.0),
        ],
        net_liq=100.0,
    )
    service = _make_portfolio_service(
        market_data=_StubMarketData(fx_history=fx_history),
        fx_service=_StubFXService(rate=1.5),
        data_provider=_PriceProvider(prices),
        mock_service=_StubMockService({"SPY": benchmark_history}),
    )

    result = service.compute_performance(
        PortfolioPerformanceRequest(
            snapshot=snapshot,
            benchmark_symbol="SPY",
            lookback_days=252,
        )
    )

    eur_returns = (prices["EUR_ASSET"] * fx_history).pct_change().dropna()
    usd_returns = prices["USD_ASSET"].pct_change().dropna()
    expected = (usd_returns * 0.5) + (eur_returns * 0.5)

    pd.testing.assert_index_equal(result.portfolio_returns.index, expected.index)
    pd.testing.assert_series_equal(result.portfolio_returns, expected, check_names=False)
    assert not any("spot rate" in warning.lower() for warning in result.warnings)


def test_compute_excludes_missing_base_value_without_crashing_and_reports_coverage():
    idx = pd.date_range("2026-01-02", periods=6, freq="B")
    prices = {
        "A": pd.Series([100, 101, 100, 102, 101, 103], index=idx),
        "B": pd.Series([50, 52, 51, 53, 54, 55], index=idx),
    }
    snapshot = _make_snapshot(
        [
            PositionItem("A", "STK", "USD", 1, None, None, None, None, base_market_value=80.0),
            PositionItem("B", "STK", "USD", 1, None, None, None, None, base_market_value=None),
        ],
        net_liq=100.0,
    )

    results = _compute_payload(prices, snapshot).results

    assert results.excluded_assets.get("B") == "Missing base market value"
    assert results.covered_risk_basis_value == 80.0
    assert results.risk_basis_value == 100.0
    assert results.risk_coverage_ratio is not None
    assert abs(results.risk_coverage_ratio - 0.8) < 1e-12
    assert results.historical_var is not None
    assert results.historical_var_total_estimate is not None
    assert abs(results.historical_var_total_estimate - (results.historical_var / 0.8)) < 1e-9
    assert results.monte_carlo_var is not None
    assert results.monte_carlo_var_total_estimate is not None
    assert abs(results.monte_carlo_var_total_estimate - (results.monte_carlo_var / 0.8)) < 1e-9


def test_compute_uses_base_currency_normalized_returns_for_mixed_currency_book():
    idx = pd.date_range("2026-01-02", periods=6, freq="B")
    prices = {
        "USD_ASSET": pd.Series([100.0, 100.0, 100.0, 100.0, 100.0, 100.0], index=idx),
        "EUR_ASSET": pd.Series([100.0, 100.0, 100.0, 100.0, 100.0, 100.0], index=idx),
    }
    fx_history = pd.Series([1.0, 1.1, 1.2, 1.3, 1.4, 1.5], index=idx)
    benchmark_history = pd.Series([300.0, 301.0, 302.0, 303.0, 304.0, 305.0], index=idx)
    snapshot = _make_snapshot(
        [
            PositionItem("USD_ASSET", "STK", "USD", 1, None, None, None, None, base_market_value=50.0),
            PositionItem("EUR_ASSET", "STK", "EUR", 1, None, None, None, None, base_market_value=50.0),
        ],
        net_liq=100.0,
    )
    service = _make_risk_service(
        market_data=_StubMarketData(fx_history=fx_history),
        mock_service=_StubMockService({"SPY": benchmark_history}),
    )
    request = RiskComputeRequest(
        snapshot=snapshot,
        alpha=0.95,
        lookback_days=252,
        horizon_days=1,
        mc_horizon_days=10,
        mc_simulation_model="Gaussian",
        mc_num_simulations=1000,
        beta_window=3,
        benchmark_symbol="SPY",
        base_currency="USD",
        recommended_min_obs=3,
    )

    payload = service.compute(request, data_provider=_PriceProvider(prices))

    expected_eur_returns = (prices["EUR_ASSET"] * fx_history).pct_change().dropna()
    pd.testing.assert_series_equal(payload.returns_df["EUR_ASSET"], expected_eur_returns, check_names=False)
    assert payload.results.daily_vol is not None
    assert payload.results.daily_vol > 0
    assert payload.portfolio_returns.abs().sum() > 0


def test_portfolio_service_warns_when_position_history_uses_spot_fx_fallback():
    idx = pd.date_range("2026-01-02", periods=4, freq="B")
    prices = {
        "EUR_ASSET": pd.Series([100.0, 101.0, 102.0, 103.0], index=idx),
    }
    benchmark_history = pd.Series([300.0, 301.0, 302.0, 303.0], index=idx)
    snapshot = _make_snapshot(
        [
            PositionItem("EUR_ASSET", "STK", "EUR", 1, None, None, None, None, base_market_value=100.0),
        ],
        net_liq=100.0,
    )
    service = _make_portfolio_service(
        market_data=_StubMarketData(fx_history=None, fx_rate=1.2),
        fx_service=_StubFXService(rate=1.2),
        data_provider=_PriceProvider(prices),
        mock_service=_StubMockService({"SPY": benchmark_history}),
    )

    result = service.compute_performance(
        PortfolioPerformanceRequest(
            snapshot=snapshot,
            benchmark_symbol="SPY",
            lookback_days=252,
        )
    )

    assert any("spot rate" in warning.lower() for warning in result.warnings)


def test_compute_caps_coverage_ratio_on_margined_live_like_book():
    idx = pd.date_range("2026-01-02", periods=6, freq="B")
    prices = {
        "A": pd.Series([100, 101, 100, 102, 103, 104], index=idx),
    }
    snapshot = _make_snapshot(
        [
            PositionItem("A", "STK", "USD", 1, None, None, None, None, base_market_value=120.0),
            PositionItem("CASH_USD", "CASH", "USD", -20, None, 1.0, -20.0, 0.0, base_market_value=-20.0),
        ],
        net_liq=100.0,
    )

    results = _compute_payload(prices, snapshot).results

    assert results.covered_portfolio_value == 100.0
    assert results.covered_risk_basis_value == 120.0
    assert results.risk_basis_value == 120.0
    assert results.risk_coverage_ratio == 1.0
    assert results.historical_var_total_estimate == results.historical_var


def test_compute_treats_fully_covered_cash_heavy_book_as_fully_covered():
    idx = pd.date_range("2026-01-02", periods=6, freq="B")
    prices = {
        "A": pd.Series([100, 101, 100, 102, 103, 104], index=idx),
    }
    snapshot = _make_snapshot(
        [
            PositionItem("CASH_USD", "CASH", "USD", 80, None, 1.0, 80.0, 0.0, base_market_value=80.0),
            PositionItem("A", "STK", "USD", 1, None, None, None, None, base_market_value=20.0),
        ],
        net_liq=100.0,
    )

    results = _compute_payload(prices, snapshot).results

    assert results.covered_portfolio_value == 100.0
    assert results.covered_risk_basis_value == 20.0
    assert results.risk_basis_value == 20.0
    assert results.risk_coverage_ratio == 1.0
    assert results.historical_var_total_estimate == results.historical_var


def test_convert_benchmark_to_base_does_not_backfill_fx_history():
    px_idx = pd.date_range("2026-01-02", periods=4, freq="B")
    fx_idx = px_idx[2:]
    px = pd.Series([100.0, 101.0, 102.0, 103.0], index=px_idx)
    fx = pd.Series([0.9, 0.91], index=fx_idx)

    service = _make_risk_service(_StubMarketData(fx_history=fx, fx_rate=None))
    converted, warnings = service._convert_benchmark_to_base(px, "USD", "EUR", 252)

    assert warnings == []
    assert converted is not None
    assert list(converted.index) == list(fx_idx)


def test_convert_benchmark_to_base_spot_fallback_warns():
    px_idx = pd.date_range("2026-01-02", periods=3, freq="B")
    px = pd.Series([100.0, 101.0, 102.0], index=px_idx)

    service = _make_risk_service(_StubMarketData(fx_history=None, fx_rate=0.9))
    converted, warnings = service._convert_benchmark_to_base(px, "USD", "EUR", 252)

    assert converted is not None
    assert len(warnings) == 1
    assert "spot" in warnings[0].lower()


def test_portfolio_benchmark_conversion_uses_resolved_non_usd_currency():
    idx = pd.date_range("2026-01-02", periods=5, freq="B")
    snapshot = _make_snapshot([], net_liq=100.0)
    benchmark_history = pd.Series([200.0, 202.0, 204.0, 203.0, 205.0], index=idx)
    fx_history = pd.Series([1.0, 1.1, 1.2, 1.3, 1.4], index=idx)
    service = _make_portfolio_service(
        market_data=_StubMarketData(fx_history=fx_history),
        fx_service=_StubFXService(rate=None),
        mock_service=_StubMockService({"VGK": benchmark_history}),
        benchmark_defaults=InstrumentDefaults(
            provider="benchmark",
            sec_type="STK",
            exchange="SMART",
            currency="EUR",
        ),
    )

    cumulative, source, warnings = service.build_benchmark(snapshot, "VGK", 252, idx[1:])

    expected = (benchmark_history * fx_history).pct_change().dropna()
    expected = (1.0 + expected).cumprod()
    expected = expected / float(expected.iloc[0])
    expected = expected.reindex(idx[1:]).ffill().fillna(1.0)

    assert source == "history_VGK"
    assert warnings == []
    pd.testing.assert_series_equal(cumulative, expected, check_names=False)


def test_risk_benchmark_conversion_uses_resolved_non_usd_currency():
    idx = pd.date_range("2026-01-02", periods=5, freq="B")
    benchmark_history = pd.Series([200.0, 202.0, 204.0, 203.0, 205.0], index=idx)
    fx_history = pd.Series([1.0, 1.1, 1.2, 1.3, 1.4], index=idx)
    service = _make_risk_service(
        market_data=_StubMarketData(fx_history=fx_history),
        mock_service=_StubMockService({"VGK": benchmark_history}),
        benchmark_defaults=InstrumentDefaults(
            provider="benchmark",
            sec_type="STK",
            exchange="SMART",
            currency="EUR",
        ),
    )

    returns, warnings = service._load_benchmark_returns(252, "USD", "VGK")

    expected = (benchmark_history * fx_history).pct_change().dropna()

    assert warnings == []
    assert returns is not None
    pd.testing.assert_series_equal(returns, expected, check_names=False)


def test_portfolio_service_convert_series_to_base_does_not_backfill_fx_history():
    px_idx = pd.date_range("2026-01-02", periods=4, freq="B")
    fx_idx = px_idx[2:]
    px = pd.Series([100.0, 101.0, 102.0, 103.0], index=px_idx)
    fx = pd.Series([0.9, 0.91], index=fx_idx)

    warnings: list[str] = []
    service = _make_portfolio_service(
        market_data=_StubMarketData(fx_history=fx, fx_rate=None),
        fx_service=_StubFXService(rate=None),
    )
    converted = service.convert_series_to_base(px, "USD", "EUR", 252, warnings)

    assert warnings == []
    assert converted is not None
    assert list(converted.index) == list(fx_idx)


def test_compute_populates_monte_carlo_for_valid_long_only_portfolio():
    idx = pd.date_range("2026-01-02", periods=8, freq="B")
    prices = {
        "A": pd.Series([100, 101, 102, 101, 103, 104, 105, 107], index=idx),
        "B": pd.Series([50, 50.5, 51, 50.8, 51.5, 52.2, 52.8, 53.1], index=idx),
    }
    snapshot = _make_snapshot(
        [
            PositionItem("A", "STK", "USD", 1, None, None, None, None, base_market_value=60.0),
            PositionItem("B", "STK", "USD", 1, None, None, None, None, base_market_value=40.0),
        ],
        net_liq=100.0,
    )

    results = _compute_payload(
        prices,
        snapshot,
        horizon_days=10,
        mc_horizon_days=21,
        mc_simulation_model="Bootstrap",
        mc_num_simulations=1000,
    ).results

    assert results.monte_carlo_model == "Bootstrap"
    assert results.monte_carlo_horizon_days == 21
    assert results.monte_carlo_num_simulations == 1000
    assert results.monte_carlo_var is not None
    assert results.monte_carlo_cvar is not None
    assert results.monte_carlo_terminal_returns is not None
    assert results.monte_carlo_fan_percentiles is not None
    assert results.monte_carlo_sample_paths is not None
    assert results.monte_carlo_fan_percentiles.shape[0] == 22
    assert results.monte_carlo_sample_paths.shape[0] == 22


def test_compute_skips_monte_carlo_for_negative_weight_portfolio():
    idx = pd.date_range("2026-01-02", periods=6, freq="B")
    prices = {
        "A": pd.Series([100, 99, 101, 102, 100, 103], index=idx),
        "B": pd.Series([50, 51, 50.5, 50.8, 51.2, 51.5], index=idx),
    }
    snapshot = _make_snapshot(
        [
            PositionItem("A", "STK", "USD", 1, None, None, None, None, base_market_value=120.0),
            PositionItem("B", "STK", "USD", -1, None, None, None, None, base_market_value=-20.0),
        ],
        net_liq=100.0,
    )

    results = _compute_payload(
        prices,
        snapshot,
        horizon_days=10,
        mc_horizon_days=10,
        mc_simulation_model="Gaussian",
        mc_num_simulations=2000,
    ).results

    assert results.monte_carlo_var is None
    assert results.monte_carlo_cvar is None
    assert results.monte_carlo_fan_percentiles is None
    assert any("Monte Carlo VaR unavailable" in warning for warning in results.warnings)


def test_compute_allows_offsetting_cash_balances_in_live_like_snapshot():
    idx = pd.date_range("2026-01-02", periods=7, freq="B")
    prices = {
        "A": pd.Series([100, 101, 102, 103, 102, 104, 105], index=idx),
    }
    snapshot = _make_snapshot(
        [
            PositionItem("CASH_USD", "CASH", "USD", 10, None, 1.0, 10.0, 0.0, base_market_value=10.0, weight=0.1),
            PositionItem("CASH_EUR", "CASH", "EUR", -10, None, 1.0, -10.0, 0.0, base_market_value=-10.0, weight=-0.1),
            PositionItem("A", "STK", "USD", 1, None, None, None, None, base_market_value=100.0, weight=1.0),
        ],
        net_liq=100.0,
    )

    results = _compute_payload(
        prices,
        snapshot,
        mc_horizon_days=10,
        mc_num_simulations=1000,
    ).results

    assert results.monte_carlo_var is not None
    assert results.monte_carlo_fan_percentiles is not None
    assert not any("risky gross exposure exceeds" in warning for warning in results.warnings)


def test_compute_builds_efficient_frontier_from_covered_risky_history():
    idx = pd.date_range("2026-01-02", periods=12, freq="B")
    prices = {
        "A": pd.Series([100, 101, 102, 103, 104, 103, 105, 106, 107, 108, 109, 111], index=idx),
        "B": pd.Series([50, 50.2, 50.8, 50.5, 51.0, 51.8, 52.0, 52.5, 53.0, 52.8, 53.5, 54.0], index=idx),
        "C": pd.Series([30, 30.5, 30.2, 30.8, 31.2, 31.0, 31.8, 32.1, 31.9, 32.4, 32.8, 33.0], index=idx),
    }
    snapshot = _make_snapshot(
        [
            PositionItem("A", "STK", "USD", 1, None, None, None, None, base_market_value=50.0),
            PositionItem("B", "STK", "USD", 1, None, None, None, None, base_market_value=30.0),
            PositionItem("C", "STK", "USD", 1, None, None, None, None, base_market_value=20.0),
        ],
        net_liq=100.0,
    )

    payload = _compute_payload(prices, snapshot, recommended_min_obs=3)
    labels = {point.label for point in payload.frontier_points}

    assert {"Current", "Min Vol", "Max Sharpe", "Risk Parity"}.issubset(labels)
    assert any(point.kind == "frontier" for point in payload.frontier_points)
    assert {point.label for point in payload.frontier_points if point.kind == "asset"} == {"A", "B", "C"}
    current = next(point for point in payload.frontier_points if point.label == "Current")
    assert abs(sum(weight.weight for weight in current.weights) - 1.0) < 1e-9
    assert current.annual_vol > 0
    assert not any("Efficient frontier unavailable" in warning for warning in payload.results.warnings)


def test_compute_adds_reference_universe_frontier_and_cml_when_available():
    idx = pd.date_range("2026-01-02", periods=14, freq="B")
    prices = {
        "A": pd.Series([100, 101, 102, 103, 104, 103, 105, 106, 107, 108, 109, 111, 110, 112], index=idx),
        "B": pd.Series([50, 50.2, 50.8, 50.5, 51.0, 51.8, 52.0, 52.5, 53.0, 52.8, 53.5, 54.0, 54.4, 54.9], index=idx),
    }
    universe = {
        "SPY": pd.Series([420, 421, 423, 422, 426, 428, 427, 431, 433, 435, 434, 438, 440, 443], index=idx),
        "QQQ": pd.Series([360, 363, 366, 364, 369, 373, 371, 376, 379, 382, 381, 386, 389, 392], index=idx),
        "TLT": pd.Series([92, 92.4, 92.1, 92.8, 93.2, 93.0, 93.6, 94.0, 93.8, 94.3, 94.7, 94.5, 95.1, 95.3], index=idx),
    }
    snapshot = _make_snapshot(
        [
            PositionItem("A", "STK", "USD", 1, None, None, None, None, base_market_value=60.0),
            PositionItem("B", "STK", "USD", 1, None, None, None, None, base_market_value=40.0),
        ],
        net_liq=100.0,
    )
    service = _make_risk_service(
        mock_service=_StubMockService(universe),
        risk_free_service=_StubRiskFreeService(),
    )
    request = RiskComputeRequest(
        snapshot=snapshot,
        alpha=0.95,
        lookback_days=252,
        horizon_days=1,
        mc_horizon_days=10,
        mc_simulation_model="Gaussian",
        mc_num_simulations=1000,
        beta_window=3,
        benchmark_symbol="SPY",
        base_currency="USD",
        include_monte_carlo=False,
        recommended_min_obs=3,
    )

    payload = service.compute(request, data_provider=_PriceProvider(prices))

    kinds = {point.kind for point in payload.frontier_points}
    assert "universe_frontier" in kinds
    assert "universe_asset" in kinds
    assert "universe_candidate" in kinds
    assert sum(1 for point in payload.frontier_points if point.kind == "cml") == 2
    assert sum(1 for point in payload.frontier_points if point.kind == "portfolio_cml") == 2
    assert any(point.label == "Risk-free" and point.kind == "risk_free" for point in payload.frontier_points)


def test_frontier_inputs_share_common_return_window_with_references():
    portfolio_idx = pd.date_range("2026-01-02", periods=12, freq="B")
    reference_idx = pd.date_range("2026-01-08", periods=8, freq="B")
    prices = {
        "A": pd.Series([100, 140, 141, 142, 143, 144, 145, 146, 147, 148, 149, 150], index=portfolio_idx),
        "B": pd.Series([50, 51, 52, 54, 55, 57, 58, 60, 61, 63, 64, 66], index=portfolio_idx),
    }
    universe = {
        "SPY": pd.Series([420, 421, 423, 426, 428, 431, 433, 435], index=reference_idx),
        "QQQ": pd.Series([360, 363, 366, 369, 373, 376, 379, 382], index=reference_idx),
    }
    snapshot = _make_snapshot(
        [
            PositionItem("A", "STK", "USD", 1, None, None, None, None, base_market_value=60.0),
            PositionItem("B", "STK", "USD", 1, None, None, None, None, base_market_value=40.0),
        ],
        net_liq=100.0,
    )
    service = _make_risk_service(
        mock_service=_StubMockService(universe),
        risk_free_service=_StubRiskFreeService(),
    )
    request = RiskComputeRequest(
        snapshot=snapshot,
        alpha=0.95,
        lookback_days=252,
        horizon_days=1,
        mc_horizon_days=10,
        mc_simulation_model="Gaussian",
        mc_num_simulations=1000,
        beta_window=3,
        benchmark_symbol="SPY",
        base_currency="USD",
        include_monte_carlo=False,
        recommended_min_obs=3,
    )

    payload = service.compute(request, data_provider=_PriceProvider(prices))

    assert any("common return window" in warning for warning in payload.results.warnings)
    asset_a = next(point for point in payload.frontier_points if point.kind == "asset" and point.label == "A")
    expected_a_return = prices["A"].pct_change().dropna().loc[reference_idx[1] : reference_idx[-1]].mean() * 252.0
    assert abs(asset_a.annual_return - expected_a_return) < 1e-12


def test_cached_equity_history_discovery_dedupes_deepest_and_includes_expired_context(tmp_path):
    cache = CacheService(base_dir=tmp_path / "cache", ttl_hours=24)
    idx_short = pd.date_range("2026-01-02", periods=80, freq="B")
    idx_deep = pd.date_range("2025-01-02", periods=180, freq="B")
    short = pd.Series(range(100, 180), index=idx_short, dtype=float)
    deep = pd.Series(range(200, 380), index=idx_deep, dtype=float)
    stale = pd.Series(range(50, 230), index=idx_deep, dtype=float)
    flat = pd.Series([10.0] * len(idx_deep), index=idx_deep)

    cache.set("aaa_stk_usd_smart_lookback_63", short)
    cache.set("aaa_stk_usd_smart_lookback_252", deep)
    cache.set("123456_stk_usd_lookback_252", deep)
    cache.set("eurx_stk_eur_smart_lookback_252", deep)
    cache.set("flat_stk_usd_smart_lookback_252", flat)
    cache.set("old_stk_usd_smart_lookback_252", stale)
    cache._meta_path("old_stk_usd_smart_lookback_252").write_text(json.dumps({"timestamp": "2020-01-01T00:00:00"}))

    service = _make_risk_service(market_data=_StubMarketData(cache=cache))
    histories, warnings = service._discover_cached_equity_histories(lookback_days=252, base_currency="USD")

    assert set(histories) == {"AAA", "OLD"}
    assert histories["AAA"].rows == len(deep)
    assert histories["AAA"].lookback_days == 252
    assert histories["OLD"].source_provider == "market_data_cache_expired"
    assert any("numeric ids" in warning and "non-USD" in warning for warning in warnings)
    assert any("expired file-backed history" in warning for warning in warnings)


def test_cached_equity_discovery_folds_ohlcv_twins_into_their_instrument(tmp_path):
    # GUA-20261202-13 (live 2026-12-02): los gemelos OHLCV de la caché entraban como OHLCV_GLD y
    # OHLCV_<conId>, y cada clúster de la red de dependencias era una serie con su duplicado.
    cache = CacheService(base_dir=tmp_path / "cache", ttl_hours=24)
    idx = pd.date_range("2025-01-02", periods=180, freq="B")
    gld = pd.Series([100 + i * 0.3 + (i % 5) * 0.4 for i in range(len(idx))], index=idx)
    held = pd.Series([200 + i * 0.5 - (i % 3) * 0.7 for i in range(len(idx))], index=idx)

    cache.set("gld_stk_usd_smart_lookback_252", gld)
    cache.set("ohlcv_gld_stk_usd_smart_lookback_252", gld)
    cache.set("ohlcv_tlt_stk_usd_smart_lookback_252", held * 0.5)
    cache.set("ohlcv_208813719_stk_usd_lookback_252", held)

    service = _make_risk_service(market_data=_StubMarketData(cache=cache))
    histories, warnings = service._discover_cached_equity_histories(lookback_days=252, base_currency="USD")

    assert set(histories) == {"GLD", "TLT"}
    assert not any(symbol.startswith("OHLCV") for symbol in histories)
    # El gemelo de una posición (clave por conId) se descarta como el fichero de cierre por conId.
    assert any("1 numeric ids" in warning for warning in warnings)


def test_compute_adds_cached_equity_reference_cloud_without_changing_portfolio_candidates(tmp_path):
    cache = CacheService(base_dir=tmp_path / "cache", ttl_hours=24)
    idx = pd.date_range("2026-01-02", periods=90, freq="B")
    prices = {
        "A": pd.Series([100 + i * 0.8 + (i % 5) * 0.2 for i in range(len(idx))], index=idx),
        "B": pd.Series([80 + i * 0.4 - (i % 4) * 0.15 for i in range(len(idx))], index=idx),
    }
    cache.set("cachea_stk_usd_smart_lookback_252", pd.Series([40 + i * 0.35 + (i % 3) * 0.1 for i in range(len(idx))], index=idx))
    cache.set("cacheb_stk_usd_smart_lookback_252", pd.Series([70 + i * 0.15 - (i % 6) * 0.08 for i in range(len(idx))], index=idx))
    cache.set("cachec_stk_usd_smart_lookback_252", pd.Series([25 + i * 0.5 + (i % 7) * 0.12 for i in range(len(idx))], index=idx))
    snapshot = _make_snapshot(
        [
            PositionItem("A", "STK", "USD", 1, None, None, None, None, base_market_value=60.0),
            PositionItem("B", "STK", "USD", 1, None, None, None, None, base_market_value=40.0),
        ],
        net_liq=100.0,
    )
    service = _make_risk_service(market_data=_StubMarketData(cache=cache))
    request = RiskComputeRequest(
        snapshot=snapshot,
        alpha=0.95,
        lookback_days=252,
        horizon_days=1,
        mc_horizon_days=10,
        mc_simulation_model="Gaussian",
        mc_num_simulations=1000,
        beta_window=3,
        benchmark_symbol="SPY",
        base_currency="USD",
        include_monte_carlo=False,
        recommended_min_obs=3,
    )

    payload = service.compute(request, data_provider=_PriceProvider(prices))

    kinds = {point.kind for point in payload.frontier_points}
    assert "cached_equity_asset" in kinds
    assert "cached_equity_frontier" in kinds
    assert "cached_equity_candidate" in kinds
    cached_assets = [point for point in payload.frontier_points if point.kind == "cached_equity_asset"]
    assert {point.label for point in cached_assets} == {"CACHEA", "CACHEB", "CACHEC"}
    assert all(point.history_rows == len(idx) for point in cached_assets)
    min_vol = next(point for point in payload.frontier_points if point.label == "Min Vol")
    assert {weight.symbol for weight in min_vol.weights}.issubset({"A", "B"})


def test_compute_exposes_position_correlation_matrix():
    idx = pd.date_range("2026-01-02", periods=8, freq="B")
    prices = {
        "A": pd.Series([100, 101, 102, 101, 103, 104, 105, 106], index=idx),
        "B": pd.Series([50, 50.5, 50.9, 50.7, 51.1, 51.8, 52.0, 52.5], index=idx),
        "CASH_USD": pd.Series([1, 1, 1, 1, 1, 1, 1, 1], index=idx),
    }
    snapshot = _make_snapshot(
        [
            PositionItem("A", "STK", "USD", 1, None, None, None, None, base_market_value=50.0),
            PositionItem("B", "STK", "USD", 1, None, None, None, None, base_market_value=40.0),
            PositionItem("CASH_USD", "CASH", "USD", 10, None, 1.0, 10.0, 0.0, base_market_value=10.0),
        ],
        net_liq=100.0,
    )

    payload = _compute_payload(prices, snapshot, recommended_min_obs=3)

    assert list(payload.correlation_matrix.columns) == ["A", "B"]
    assert payload.correlation_matrix.loc["A", "B"] is not None
    assert "CASH_USD" not in payload.correlation_matrix.columns


def test_compute_explains_frontier_unavailable_for_single_covered_asset():
    idx = pd.date_range("2026-01-02", periods=6, freq="B")
    prices = {
        "A": pd.Series([100, 101, 102, 103, 104, 105], index=idx),
    }
    snapshot = _make_snapshot(
        [PositionItem("A", "STK", "USD", 1, None, None, None, None, base_market_value=100.0)],
        net_liq=100.0,
    )

    payload = _compute_payload(prices, snapshot, recommended_min_obs=3)

    assert payload.frontier_points == []
    warning = next(warning for warning in payload.results.warnings if "Efficient frontier unavailable" in warning)
    assert "eligible 1" in warning
    assert "snapshot risky 1" in warning


def test_trim_to_requested_lookback_reports_raw_rows_and_keeps_the_newest_window():
    """GUA-20260903-4: a 252-observation request must not analyse 281 rows."""
    import pandas as pd

    from src.application.risk_service import RiskService

    index = pd.date_range("2025-01-01", periods=281, freq="B")
    frame = pd.DataFrame({"AAA": range(281)}, index=index)

    trimmed, raw_count = RiskService._trim_to_requested_lookback(frame, 252)

    assert raw_count == 281
    assert len(trimmed) == 252
    assert trimmed.index[-1] == index[-1]


def test_analysis_window_fields_reconcile_requested_and_effective_windows():
    import pandas as pd

    from src.application.risk_service import RiskService

    index = pd.date_range("2025-01-01", periods=252, freq="B")
    port_ret = pd.Series(0.001, index=index)

    fields = RiskService._analysis_window_fields(port_ret, raw_observation_count=281, lookback_days=252)

    assert fields["requested_lookback_days"] == 252
    assert fields["raw_observation_count"] == 281
    assert fields["dropped_observation_count"] == 29
    assert fields["effective_start_date"] == index[0].date().isoformat()
    assert fields["effective_end_date"] == index[-1].date().isoformat()
    assert fields["effective_span_calendar_days"] == (index[-1] - index[0]).days


def test_analysis_window_fields_handle_an_empty_run():
    import pandas as pd

    from src.application.risk_service import RiskService

    fields = RiskService._analysis_window_fields(pd.Series(dtype=float), raw_observation_count=0, lookback_days=126)

    assert fields["requested_lookback_days"] == 126
    assert fields["effective_start_date"] is None
    assert fields["dropped_observation_count"] == 0



def _research_book_request(legs, aggregate):
    snapshot = _make_snapshot(
        [
            PositionItem(
                "STRATEGY_BOOK", "BOOK", "USD", 1, None, 100000, 100000, None,
                weight=1.0, base_market_value=100000.0, instrument_id="strategy_research_book:test",
            ),
        ],
        net_liq=100000.0,
    )
    return RiskComputeRequest(
        snapshot=snapshot,
        alpha=0.95,
        lookback_days=252,
        horizon_days=1,
        mc_horizon_days=10,
        mc_simulation_model="Gaussian",
        mc_num_simulations=1000,
        beta_window=20,
        benchmark_symbol="SPY",
        base_currency="USD",
        include_monte_carlo=False,
        recommended_min_obs=3,
        source_scope="research_book",
        research_book_returns=aggregate,
        research_book_legs=legs,
    )


def _book_legs(returns_by_symbol, weights):
    return [
        ResearchBookRiskLeg(
            leg_id=f"{index}:leg:{symbol.lower()}",
            label=symbol,
            symbol=symbol,
            instrument_id=f"leg:{symbol.lower()}",
            weight=weights[symbol],
            return_points=[
                ResearchObjectReturnPoint(timestamp=timestamp.isoformat(), value=float(value))
                for timestamp, value in returns_by_symbol[symbol].items()
            ],
        )
        for index, symbol in enumerate(returns_by_symbol, start=1)
    ]


def _random_leg_returns(symbols, periods=80, seed=11):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2025-06-02", periods=periods, freq="B")
    common = rng.normal(0.0, 0.01, periods)
    return {
        symbol: pd.Series(common * (0.5 + index * 0.3) + rng.normal(0.0, 0.012, periods), index=idx)
        for index, symbol in enumerate(symbols)
    }


def test_research_book_historical_es_contributions_add_up_to_book_cvar():
    returns = _random_leg_returns(["XOM", "AMD"])
    weights = {"XOM": 0.6, "AMD": -0.4}
    aggregate = returns["XOM"] * 0.6 + returns["AMD"] * -0.4

    payload = _make_risk_service().compute(_research_book_request(_book_legs(returns, weights), aggregate))

    assert payload.component_es is not None
    assert set(payload.component_es.index) == {"1:leg:xom", "2:leg:amd"}
    assert payload.component_es.sum() == pytest.approx(payload.results.historical_cvar, rel=1e-12)
    assert payload.component_es_tail_days == 4
    assert not any("do not add up" in warning for warning in payload.results.warnings)

    response = RiskComputeResponseModel.from_service_payload(payload)
    rows = {row.symbol: row for row in response.contributions}
    assert rows["XOM"].component_es == pytest.approx(payload.component_es["1:leg:xom"])
    assert response.component_es_tail_days == 4


def test_research_book_correlation_and_network_describe_the_legs():
    returns = _random_leg_returns(["XOM", "AMD", "TLT"])
    weights = {"XOM": 0.5, "AMD": 0.3, "TLT": 0.2}
    aggregate = sum(returns[symbol] * weight for symbol, weight in weights.items())

    payload = _make_risk_service().compute(_research_book_request(_book_legs(returns, weights), aggregate))

    assert list(payload.correlation_matrix.columns) == ["1:leg:xom", "2:leg:amd", "3:leg:tlt"]
    assert sorted(node.label for node in payload.dependency_network.nodes) == ["AMD", "TLT", "XOM"]
    assert all(node.is_portfolio for node in payload.dependency_network.nodes)
    assert payload.frontier_points, "a long-only book with leg history should draw its frontier"
    assert not any("short legs" in warning for warning in payload.results.warnings)

    response = RiskComputeResponseModel.from_service_payload(payload)
    assert [asset.symbol for asset in response.correlation_matrix.assets] == ["XOM", "AMD", "TLT"]
    # Las celdas se refieren a la clave de cada activo (leg_id), no a su instrument_id.
    keys = [asset.key for asset in response.correlation_matrix.assets]
    assert keys == ["1:leg:xom", "2:leg:amd", "3:leg:tlt"]
    assert {cell.row for cell in response.correlation_matrix.cells} == set(keys)


def test_research_book_with_short_legs_skips_the_long_only_frontier():
    returns = _random_leg_returns(["XOM", "AMD", "TLT"])
    weights = {"XOM": 0.6, "AMD": -0.3, "TLT": 0.1}
    aggregate = sum(returns[symbol] * weight for symbol, weight in weights.items())

    payload = _make_risk_service().compute(_research_book_request(_book_legs(returns, weights), aggregate))

    assert payload.frontier_points == []
    assert any(
        warning.startswith("Efficient frontier unavailable") and "short legs" in warning
        for warning in payload.results.warnings
    )
    # Correlaciones y red siguen disponibles con cortos.
    assert payload.correlation_matrix.shape == (3, 3)
    assert len(payload.dependency_network.nodes) == 3


def test_research_book_es_reports_when_leg_history_is_shorter_than_the_book():
    returns = _random_leg_returns(["XOM", "AMD"])
    weights = {"XOM": 0.5, "AMD": 0.5}
    aggregate = returns["XOM"] * 0.5 + returns["AMD"] * 0.5
    # Una posición sin los 20 primeros días: el desglose cubre menos días que el CVaR del libro.
    returns["AMD"] = returns["AMD"].iloc[20:]

    payload = _make_risk_service().compute(_research_book_request(_book_legs(returns, weights), aggregate))

    assert payload.component_es is not None and not payload.component_es.empty
    assert any("do not add up exactly" in warning for warning in payload.results.warnings)


def test_compute_portfolio_historical_es_contributions_add_up_to_historical_cvar():
    idx = pd.date_range("2026-01-02", periods=30, freq="B")
    rng = np.random.default_rng(3)
    prices = {
        "A": pd.Series(100 * np.cumprod(1 + rng.normal(0, 0.02, 30)), index=idx),
        "B": pd.Series(50 * np.cumprod(1 + rng.normal(0, 0.01, 30)), index=idx),
    }
    snapshot = _make_snapshot(
        [
            PositionItem("A", "STK", "USD", 1, None, None, None, None, base_market_value=60.0),
            PositionItem("B", "STK", "USD", 1, None, None, None, None, base_market_value=40.0),
        ],
        net_liq=100.0,
    )

    payload = _compute_payload(prices, snapshot, recommended_min_obs=3)

    assert payload.component_es is not None
    assert set(payload.component_es.index) == {"A", "B"}
    assert payload.component_es.sum() == pytest.approx(payload.results.historical_cvar, rel=1e-12)


# --- Benchmark sin TWS (2026-11-27): beta, correlación y alfa usan la cadena de proveedores ---


class _LiveClient:
    mock = False


class _RecordingMarketData(_StubMarketData):
    """IBKR simulado: registra cada petición de histórico y devuelve la serie configurada."""

    def __init__(self, history: pd.Series | None = None) -> None:
        super().__init__()
        self._history = history
        self.history_requests = 0

    def fetch_history(self, contract, lookback_days):
        self.history_requests += 1
        return self._history


class _ChainProvider:
    def __init__(self, series: pd.Series | None) -> None:
        self._series = series

    def load_history(self, instrument, lookback_days):
        from types import SimpleNamespace

        return SimpleNamespace(series=self._series)


class _PortfolioLikeDataProvider:
    """Como PortfolioDataProvider: expone la lista de proveedores (p. ej. ibkr, yfinance)."""

    def __init__(self, *series: pd.Series | None) -> None:
        self.history_providers = [_ChainProvider(item) for item in series]


class _ResearchLikeDataProvider:
    """Como ResearchDataProvider: resuelve el instrumento con su propia cadena por política."""

    def __init__(self, series: pd.Series | None, *, fail: bool = False) -> None:
        self._series = series
        self._fail = fail

    def load_instrument_history_result(self, instrument, lookback_days, *, defaults=None):
        from types import SimpleNamespace

        if self._fail:
            raise RuntimeError("provider down")
        return SimpleNamespace(series=self._series)


def _live_risk_service(market_data):
    return RiskService(
        client=_LiveClient(),
        market_data=market_data,
        mock_service=_StubMockService(),
        risk_free_service=None,
        benchmark_defaults=InstrumentDefaults(provider="benchmark", sec_type="STK", exchange="SMART", currency="USD"),
    )


def _benchmark_prices(periods: int = 80) -> pd.Series:
    idx = pd.date_range("2026-01-02", periods=periods, freq="B")
    rng = np.random.default_rng(7)
    return pd.Series(100.0 * np.cumprod(1.0 + rng.normal(0.0004, 0.01, periods)), index=idx)


def test_benchmark_uses_provider_chain_without_tws():
    prices = _benchmark_prices()
    ibkr = _RecordingMarketData(history=None)  # TWS desconectado: IBKR no devuelve nada
    service = _live_risk_service(ibkr)

    returns, warnings = service._load_benchmark_returns(
        60, "USD", "SPY", data_provider=_PortfolioLikeDataProvider(None, prices)
    )

    assert warnings == []
    pd.testing.assert_series_equal(returns, prices.pct_change().dropna(), check_names=False)
    assert ibkr.history_requests == 0


def test_benchmark_uses_research_provider_policy_chain():
    prices = _benchmark_prices()
    ibkr = _RecordingMarketData(history=None)
    service = _live_risk_service(ibkr)

    returns, _ = service._load_benchmark_returns(60, "USD", "SPY", data_provider=_ResearchLikeDataProvider(prices))

    assert returns is not None and len(returns) == len(prices) - 1
    assert ibkr.history_requests == 0


def test_benchmark_falls_back_to_ibkr_when_the_provider_chain_fails():
    prices = _benchmark_prices()
    ibkr = _RecordingMarketData(history=prices)
    service = _live_risk_service(ibkr)

    returns, warnings = service._load_benchmark_returns(
        60, "USD", "SPY", data_provider=_ResearchLikeDataProvider(None, fail=True)
    )

    assert warnings == []
    assert returns is not None and not returns.empty
    assert ibkr.history_requests == 1


def test_benchmark_without_any_history_reports_unavailable():
    service = _live_risk_service(_RecordingMarketData(history=None))

    returns, warnings = service._load_benchmark_returns(60, "USD", "SPY", data_provider=_PortfolioLikeDataProvider(None))

    assert returns is None
    assert warnings == ["Benchmark history unavailable for SPY"]


def test_beta_and_correlation_available_without_tws_through_the_data_provider():
    prices = _benchmark_prices(120)
    bench_ret = prices.pct_change().dropna()
    port_ret = (1.2 * bench_ret).rename("portfolio")
    service = _live_risk_service(_RecordingMarketData(history=None))

    result = service._beta_corr_alpha(
        port_ret=port_ret,
        lookback_days=100,
        beta_window=60,
        base_currency="USD",
        benchmark_symbol="SPY",
        data_provider=_PortfolioLikeDataProvider(prices),
    )

    assert result.beta == pytest.approx(1.2, rel=1e-6)
    assert result.correlation == pytest.approx(1.0, rel=1e-6)
