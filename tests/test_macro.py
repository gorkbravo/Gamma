from __future__ import annotations

import logging
import os
import ssl
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.error import HTTPError, URLError

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.application.macro_service import MacroService, MacroSnapshotRequest
from src.application.runtime import build_runtime
from src.models.macro import MacroCountryCompareSummary, MacroEventRecord, MacroTradePartnerSummary, MacroLinkedPredictionMarket, MacroSeriesPoint
from src.models.prediction_markets import PredictionMarketRecord, PredictionMarketScreenerResult
from src.services.cache import CacheService
from src.services.fred import FredObservation
from src.services.macro_adapters import (
    MACRO_CALENDAR_USER_AGENT,
    CensusTradePartnerAdapter,
    CensusTradePartnerResult,
    DBnomicsMacroAdapter,
    FredMacroAdapter,
    TreasuryCurveAdapter,
    TreasuryCurveUnavailableError,
    USMacroEventsAdapter,
)
from src.services.provider_usage import ProviderUsageLedger, trace_provider
from offline_fixtures import (
    MACRO_CALENDAR_CAPTURED_AT,
    TREASURY_CURVE_CAPTURED_AT,
    macro_calendar_fixture,
    treasury_curve_fixture,
)


NOW = datetime(2026, 3, 20, 12, 0, 0)
FRED_RETRIEVED_AT = datetime(2026, 3, 20, 9, 0, 0)
EVENTS_RETRIEVED_AT = datetime(2026, 3, 20, 10, 0, 0)
# Contacto ficticio: bls.gov solo se consulta con nombre y email configurados.
TEST_CONTACT = "Test Analyst analyst@example.com"
TREASURY_RETRIEVED_AT = datetime(2026, 3, 20, 11, 0, 0)
FX_RETRIEVED_AT = datetime(2026, 3, 20, 8, 30, 0)
# TTL ya vencido: con la resolución de ~15 ms del reloj de Windows, un TTL de 0 aún puede
# devolver la copia recién escrita.
EXPIRED_TTL = timedelta(seconds=-1)


def test_fred_macro_adapter_normalizes_series_points_and_provenance(tmp_path):
    class FakeFredClient:
        def get_series_observations(self, series_id: str, **kwargs):
            assert series_id == "DGS10"
            return [
                FredObservation(timestamp=datetime(2026, 3, 18, 0, 0, 0), value=4.21),
                FredObservation(timestamp=datetime(2026, 3, 19, 0, 0, 0), value=4.18),
            ], FRED_RETRIEVED_AT

    adapter = FredMacroAdapter(cache=CacheService(base_dir=tmp_path / "cache"), client=FakeFredClient())

    points, retrieved_at = adapter.get_series(
        "DGS10",
        start=datetime(2026, 3, 1, 0, 0, 0),
        end=datetime(2026, 3, 20, 0, 0, 0),
        ttl=timedelta(hours=24),
    )

    assert retrieved_at == FRED_RETRIEVED_AT
    assert [point.value for point in points] == [4.21, 4.18]
    assert all(point.source_provider == "fred" for point in points)
    assert all(point.retrieved_at == FRED_RETRIEVED_AT for point in points)
    assert all(point.origin == "fred.series.observations:DGS10" for point in points)


def test_dbnomics_macro_adapter_normalizes_observations_and_uses_cache(tmp_path, monkeypatch):
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: FRED_RETRIEVED_AT)
    calls: list[str] = []
    payload = {
        "series": {
            "docs": [
                {
                    "@frequency": "monthly",
                    "dataset_name": "Labor Force Statistics",
                    "series_name": "Civilian Unemployment Rate",
                    "indexed_at": "2026-03-07T02:10:29.978Z",
                    "period": ["2025-12", "2026-01", "2026-02", "2026-03"],
                    "value": ["NA", 4.0, "4.1", None],
                }
            ]
        }
    }

    def fake_fetch_json(url: str):
        calls.append(url)
        return payload

    adapter = DBnomicsMacroAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_json=fake_fetch_json)

    first = adapter.get_series(
        "BLS",
        "ln",
        "LNS14000000",
        start=datetime(2026, 1, 1, 0, 0, 0),
        end=datetime(2026, 3, 31, 0, 0, 0),
        ttl=timedelta(hours=24),
    )
    second = adapter.get_series(
        "BLS",
        "ln",
        "LNS14000000",
        start=datetime(2026, 1, 1, 0, 0, 0),
        end=datetime(2026, 3, 31, 0, 0, 0),
        ttl=timedelta(hours=24),
    )

    assert len(calls) == 1
    assert calls[0].endswith("/series/BLS/ln/LNS14000000?observations=1&format=json")
    assert first.retrieved_at == FRED_RETRIEVED_AT
    assert second.retrieved_at == FRED_RETRIEVED_AT
    assert first.metadata.series_name == "Civilian Unemployment Rate"
    assert first.metadata.frequency == "monthly"
    assert [point.timestamp for point in first.points] == [
        datetime(2026, 1, 1, 0, 0, 0),
        datetime(2026, 2, 1, 0, 0, 0),
    ]
    assert [point.value for point in first.points] == [4.0, 4.1]
    assert all(point.source_provider == "dbnomics" for point in first.points)
    assert all(point.origin == "dbnomics.series.observations:BLS/ln/LNS14000000" for point in first.points)
    assert all(point.transformation_note for point in first.points)


def test_census_trade_partner_adapter_combines_export_and_import_rows(tmp_path, monkeypatch):
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: FRED_RETRIEVED_AT)
    calls: list[str] = []
    export_payload = [
        ["CTY_CODE", "CTY_NAME", "SUMMARY_LVL", "ALL_VAL_YR", "YEAR", "MONTH", "time"],
        ["-", "TOTAL FOR ALL COUNTRIES", "DET", "1000000000000", "2025", "12", "2025-12"],
        ["0003", "EUROPEAN UNION", "CGP", "250000000000", "2025", "12", "2025-12"],
        ["1220", "CANADA", "DET", "360000000000", "2025", "12", "2025-12"],
        ["2010", "MEXICO", "DET", "410000000000", "2025", "12", "2025-12"],
    ]
    import_payload = [
        ["CTY_CODE", "CTY_NAME", "SUMMARY_LVL", "GEN_VAL_YR", "YEAR", "MONTH", "time"],
        ["-", "TOTAL FOR ALL COUNTRIES", "DET", "1400000000000", "2025", "12", "2025-12"],
        ["1220", "CANADA", "DET", "430000000000", "2025", "12", "2025-12"],
        ["2010", "MEXICO", "DET", "520000000000", "2025", "12", "2025-12"],
        ["5700", "CHINA", "DET", "450000000000", "2025", "12", "2025-12"],
    ]

    def fake_fetch_json(url: str):
        calls.append(url)
        return export_payload if "/exports/" in url else import_payload

    adapter = CensusTradePartnerAdapter(
        cache=CacheService(base_dir=tmp_path / "cache"),
        api_key="test-key",
        fetch_json=fake_fetch_json,
    )

    rows, retrieved_at = adapter.get_us_trade_partners(year_month="2025-12")

    assert len(calls) == 2
    assert all("key=test-key" in call for call in calls)
    assert retrieved_at == FRED_RETRIEVED_AT
    assert [row.partner_code for row in rows] == ["MX", "CA", "CN"]
    assert rows[0].partner_name == "Mexico"
    assert rows[0].export_value == 410.0
    assert rows[0].import_value == 520.0
    assert rows[0].total_trade_value == 930.0
    assert rows[0].trade_balance == -110.0
    assert rows[0].source_provider == "census"
    assert rows[0].retrieved_at == FRED_RETRIEVED_AT
    assert rows[0].origin == "census.intltrade.naics:2025-12"
    assert rows[0].transformation_note is not None


def test_census_trade_partner_adapter_skips_unavailable_recent_months(tmp_path, monkeypatch):
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: FRED_RETRIEVED_AT)
    calls: list[str] = []
    export_payload = [
        ["CTY_CODE", "CTY_NAME", "SUMMARY_LVL", "ALL_VAL_YR", "YEAR", "MONTH", "time"],
        ["1220", "CANADA", "DET", "360000000000", "2026", "03", "2026-03"],
    ]
    import_payload = [
        ["CTY_CODE", "CTY_NAME", "SUMMARY_LVL", "GEN_VAL_YR", "YEAR", "MONTH", "time"],
        ["1220", "CANADA", "DET", "430000000000", "2026", "03", "2026-03"],
    ]

    def fake_fetch_json(url: str):
        calls.append(url)
        if "2026-04" in url:
            raise ValueError("empty Census response")
        return export_payload if "/exports/" in url else import_payload

    adapter = CensusTradePartnerAdapter(
        cache=CacheService(base_dir=tmp_path / "cache"),
        api_key="test-key",
        fetch_json=fake_fetch_json,
    )
    monkeypatch.setattr(adapter, "_candidate_months", lambda: ["2026-04", "2026-03"])

    rows, _ = adapter.get_us_trade_partners()

    assert [row.partner_code for row in rows] == ["CA"]
    assert any("2026-04" in call for call in calls)
    assert any("2026-03" in call for call in calls)


def test_macro_service_prefers_live_census_trade_partner_rows_for_us(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)

    class FakeCensusTradeAdapter:
        def get_us_trade_partners(self, **kwargs):
            assert kwargs["force_refresh"] is False
            return [
                CensusTradePartnerResult(
                    partner_code="MX",
                    partner_name="Mexico",
                    export_value=410.0,
                    import_value=520.0,
                    source_provider="census",
                    retrieved_at=FRED_RETRIEVED_AT,
                    origin="census.intltrade.naics:2025-12",
                    transformation_note="Official Census trade rows normalized from YTD values.",
                )
            ], FRED_RETRIEVED_AT

    service = _build_macro_service(census_trade_adapter=FakeCensusTradeAdapter())

    snapshot = service.get_snapshot(MacroSnapshotRequest(region="US", timeframe="3M", theme="all"))

    assert snapshot.trade_partners is not None
    assert snapshot.trade_partners.source_provider == "census"
    assert snapshot.trade_partners.retrieved_at == FRED_RETRIEVED_AT
    assert snapshot.trade_partners.partners[0].partner_code == "MX"
    assert snapshot.trade_partners.partners[0].share_of_total_display == "100.0%"
    assert "Census" in snapshot.trade_partners.caveats[0]


def test_macro_service_exposes_on_demand_dbnomics_history(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)

    class FakeDBnomicsAdapter:
        def get_series(self, provider_code: str, dataset_code: str, series_code: str, **kwargs):
            from src.services.macro_adapters import DBnomicsSeriesMetadata, DBnomicsSeriesResult

            assert (provider_code, dataset_code, series_code) == ("BLS", "ln", "LNS14000000")
            return DBnomicsSeriesResult(
                points=[
                    MacroSeriesPoint(
                        timestamp=datetime(2026, 2, 1, 0, 0, 0),
                        value=4.1,
                        source_provider="dbnomics",
                        retrieved_at=FRED_RETRIEVED_AT,
                        origin="dbnomics.series.observations:BLS/ln/LNS14000000",
                    )
                ],
                retrieved_at=FRED_RETRIEVED_AT,
                metadata=DBnomicsSeriesMetadata(
                    provider_code="BLS",
                    dataset_code="ln",
                    series_code="LNS14000000",
                    dataset_name="Labor Force Statistics",
                    series_name="Civilian Unemployment Rate",
                    frequency="monthly",
                ),
            )

    service = _build_macro_service(dbnomics_adapter=FakeDBnomicsAdapter())

    history = service.get_dbnomics_series_history(
        provider_code="BLS",
        dataset_code="ln",
        series_code="LNS14000000",
        region="US",
        theme="growth",
        timeframe="1Y",
    )

    assert history is not None
    assert history.series_id == "dbnomics:BLS/ln/LNS14000000"
    assert history.title == "Civilian Unemployment Rate"
    assert history.region == "US"
    assert history.theme == "growth"
    assert history.frequency == "monthly"
    assert history.source_provider == "dbnomics"
    assert history.origin == "dbnomics.series.observations:BLS/ln/LNS14000000"
    assert history.points[0].value == 4.1


def test_macro_dbnomics_series_history_api_returns_normalized_payload(tmp_path, monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)
    runtime = build_runtime(
        mock_mode=True,
        cache_dir=tmp_path / "cache",
        history_dir=tmp_path / "data",
        sample_data_dir="sample_data",
    )

    class FakeDBnomicsAdapter:
        def get_series(self, provider_code: str, dataset_code: str, series_code: str, **kwargs):
            from src.services.macro_adapters import DBnomicsSeriesMetadata, DBnomicsSeriesResult

            return DBnomicsSeriesResult(
                points=[
                    MacroSeriesPoint(
                        timestamp=datetime(2026, 2, 1, 0, 0, 0),
                        value=4.1,
                        source_provider="dbnomics",
                        retrieved_at=FRED_RETRIEVED_AT,
                        origin=f"dbnomics.series.observations:{provider_code}/{dataset_code}/{series_code}",
                    )
                ],
                retrieved_at=FRED_RETRIEVED_AT,
                metadata=DBnomicsSeriesMetadata(
                    provider_code=provider_code,
                    dataset_code=dataset_code,
                    series_code=series_code,
                    dataset_name="Labor Force Statistics",
                    series_name="Civilian Unemployment Rate",
                    frequency="monthly",
                ),
            )

    runtime.macro_service.dbnomics_adapter = FakeDBnomicsAdapter()
    client = TestClient(create_app(runtime))
    try:
        response = client.get(
            "/macro/dbnomics/series/history",
            params={
                "provider_code": "BLS",
                "dataset_code": "ln",
                "series_code": "LNS14000000",
                "region": "US",
                "theme": "growth",
                "timeframe": "1Y",
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["series_id"] == "dbnomics:BLS/ln/LNS14000000"
        assert payload["title"] == "Civilian Unemployment Rate"
        assert payload["source_provider"] == "dbnomics"
        assert payload["points"][0]["value"] == 4.1
        assert payload["points"][0]["origin"] == "dbnomics.series.observations:BLS/ln/LNS14000000"
    finally:
        runtime.shutdown()


def test_treasury_curve_adapter_parses_curve_xml_and_preserves_cached_retrieval_time(tmp_path, monkeypatch):
    calls: list[str] = []
    xml_payload = """
    <feed xmlns:m="http://schemas.microsoft.com/ado/2007/08/dataservices/metadata" xmlns:d="http://schemas.microsoft.com/ado/2007/08/dataservices">
      <entry>
        <content>
          <m:properties>
            <d:NEW_DATE>2026-03-12T00:00:00</d:NEW_DATE>
            <d:BC_3MONTH>4.80</d:BC_3MONTH>
            <d:BC_2YEAR>4.20</d:BC_2YEAR>
            <d:BC_5YEAR>4.10</d:BC_5YEAR>
            <d:BC_10YEAR>4.00</d:BC_10YEAR>
            <d:BC_30YEAR>4.25</d:BC_30YEAR>
          </m:properties>
        </content>
      </entry>
    </feed>
    """.strip()

    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: TREASURY_RETRIEVED_AT)

    def fake_fetch_text(url: str) -> str:
        calls.append(url)
        return xml_payload

    adapter = TreasuryCurveAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_text=fake_fetch_text)

    first_rows, first_retrieved_at = adapter.get_curve_history(
        "daily_treasury_yield_curve",
        years=[2026],
        ttl=timedelta(hours=6),
    )
    second_rows, second_retrieved_at = adapter.get_curve_history(
        "daily_treasury_yield_curve",
        years=[2026],
        ttl=timedelta(hours=6),
    )

    assert calls == [
        "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rate-archives/par-yield-curve-rates-2026.xml"
    ]
    assert first_retrieved_at == TREASURY_RETRIEVED_AT
    assert second_retrieved_at == TREASURY_RETRIEVED_AT
    assert first_rows == second_rows
    assert first_rows[datetime(2026, 3, 12, 0, 0, 0)]["10Y"] == 4.00


def test_treasury_curve_adapter_parses_saved_official_annual_archives(tmp_path, monkeypatch):
    # La consulta pages/xml?data=... respondía 404 el 2026-12-01; los archivos anuales no.
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: TREASURY_CURVE_CAPTURED_AT)
    requested: list[str] = []

    def fetch(url: str) -> str:
        requested.append(url)
        return treasury_curve_fixture(url)

    adapter = TreasuryCurveAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_text=fetch)

    nominal = adapter.load_curve_history("daily_treasury_yield_curve", years=[2026], ttl=timedelta(hours=6))
    real = adapter.load_curve_history("daily_treasury_real_yield_curve", years=[2026], ttl=timedelta(hours=6))

    assert requested == [
        TreasuryCurveAdapter.archive_url("daily_treasury_yield_curve", 2026),
        TreasuryCurveAdapter.archive_url("daily_treasury_real_yield_curve", 2026),
    ]
    assert nominal.warnings == [] and nominal.status == "ready"
    assert nominal.retrieved_at == TREASURY_CURVE_CAPTURED_AT
    assert len(nominal.rows) == 16
    assert nominal.rows[datetime(2026, 11, 30)] == {"3M": 4.32, "2Y": 4.74, "5Y": 4.76, "10Y": 4.93, "30Y": 5.31}
    assert nominal.rows[datetime(2026, 1, 2)]["10Y"] == 4.19
    assert real.warnings == []
    assert real.rows[datetime(2026, 11, 30)] == {"5Y": 2.590845, "7Y": 2.676179, "10Y": 2.781898, "20Y": 3.032561, "30Y": 3.175459}


def test_treasury_curve_adapter_serves_stale_copy_with_named_warning_and_backs_off(tmp_path, monkeypatch):
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: TREASURY_CURVE_CAPTURED_AT)
    requested: list[str] = []
    mode = {"value": "ok"}

    def fetch(url: str) -> str:
        requested.append(url)
        if mode["value"] == "404":
            raise HTTPError(url, 404, "Not Found", hdrs=None, fp=None)
        if mode["value"] == "html":
            return "<html><body>Page moved</body></html>"
        return treasury_curve_fixture(url)

    adapter = TreasuryCurveAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_text=fetch)
    fresh = adapter.load_curve_history("daily_treasury_yield_curve", years=[2026], ttl=timedelta(hours=6))
    assert fresh.warnings == []

    # La copia guardada caduca y el Tesoro vuelve a responder 404.
    mode["value"] = "404"
    stale = adapter.load_curve_history("daily_treasury_yield_curve", years=[2026], ttl=EXPIRED_TTL)

    assert stale.rows == fresh.rows, "the cached copy is still served"
    assert stale.retrieved_at == TREASURY_CURVE_CAPTURED_AT
    assert stale.status == "incomplete"
    assert stale.warnings == [
        "Treasury curve: Daily Treasury Par Yield Curve Rates 2026 refresh failed (HTTP 404 from home.treasury.gov); "
        "showing the copy retrieved 2026-12-01 20:00 UTC."
    ]
    # El contrato antiguo (Fundamentals) recibe la copia sin lanzar.
    rows, retrieved_at = adapter.get_curve_history("daily_treasury_yield_curve", years=[2026], ttl=EXPIRED_TTL)
    assert rows == fresh.rows and retrieved_at == TREASURY_CURVE_CAPTURED_AT

    # Dentro del intervalo de espera no se vuelve a pedir un archivo que acaba de fallar.
    requested.clear()
    again = adapter.load_curve_history("daily_treasury_yield_curve", years=[2026], ttl=EXPIRED_TTL)
    assert requested == []
    assert again.warnings == stale.warnings

    # force_refresh salta la espera; una página que no es la curva no sustituye la copia buena.
    mode["value"] = "html"
    forced = adapter.load_curve_history("daily_treasury_yield_curve", years=[2026], ttl=EXPIRED_TTL, force_refresh=True)
    assert len(requested) == 1
    assert forced.rows == fresh.rows
    assert forced.warnings == [
        "Treasury curve: Daily Treasury Par Yield Curve Rates 2026 refresh failed (no curve rows in the file from "
        "home.treasury.gov; the official layout may have changed); showing the copy retrieved 2026-12-01 20:00 UTC."
    ]


def test_treasury_curve_adapter_without_any_copy_returns_no_rows_and_names_the_outage(tmp_path, monkeypatch):
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: TREASURY_CURVE_CAPTURED_AT)

    def fetch(url: str) -> str:
        raise HTTPError(url, 404, "Not Found", hdrs=None, fp=None)

    ledger = ProviderUsageLedger()
    adapter = trace_provider(
        TreasuryCurveAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_text=fetch),
        ledger,
        endpoint_prefix="macro",
        provider_id="treasury",
    )

    result = adapter.load_curve_history("daily_treasury_yield_curve", years=[2025, 2026], ttl=timedelta(hours=6))

    assert result.rows == {}
    assert result.retrieved_at is None
    assert result.warnings == [
        "Treasury curve: Daily Treasury Par Yield Curve Rates 2025 unavailable (HTTP 404 from home.treasury.gov).",
        "Treasury curve: Daily Treasury Par Yield Curve Rates 2026 unavailable (HTTP 404 from home.treasury.gov).",
    ]
    call = ledger.snapshot().recent_calls[0]
    assert call.provider_id == "treasury"
    assert call.status == "unavailable"
    assert call.message == result.warnings[0]
    # Quien solo conoce el contrato antiguo recibe el motivo con nombre, no un HTTPError suelto.
    with pytest.raises(TreasuryCurveUnavailableError, match="Par Yield Curve Rates 2026 unavailable"):
        adapter.get_curve_history("daily_treasury_yield_curve", years=[2026], ttl=timedelta(hours=6))


def test_us_macro_events_adapter_parses_official_sources_and_marks_global_transform(tmp_path, monkeypatch):
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: EVENTS_RETRIEVED_AT)

    fomc_html = """
    <h4><a id="fomc2026">2026 FOMC Meetings</a></h4>
    <div class="fomc-meeting__month"><strong>May</strong></div>
    <div class="fomc-meeting__date">6-7</div>
    """.strip()
    cpi_html = """
    <table>
      <tr><td>April 2026</td><td>May 12, 2026</td><td>8:30 AM</td></tr>
    </table>
    """.strip()
    employment_html = """
    <table>
      <tr><td>April 2026</td><td>May 1, 2026</td><td>8:30 AM</td></tr>
    </table>
    """.strip()

    def fake_fetch_text(url: str) -> str:
        if url.endswith("fomccalendars.htm"):
            return fomc_html
        if url.endswith("cpi.htm"):
            return cpi_html
        if url.endswith("empsit.htm"):
            return employment_html
        raise AssertionError(f"Unexpected URL: {url}")

    adapter = USMacroEventsAdapter(
        CacheService(base_dir=tmp_path / "cache"), fetch_text=fake_fetch_text, contact_user_agent=lambda: TEST_CONTACT
    )

    us_rows = adapter.list_events(region="US", as_of=datetime(2026, 4, 15, 0, 0, 0))
    global_rows = adapter.list_events(region="Global", as_of=datetime(2026, 4, 15, 0, 0, 0))

    assert [row.event_id for row in us_rows] == [
        "bls:employment_situation:2026-05-01",
        "fomc:2026-05-06",
        "bls:cpi_release:2026-05-12",
    ]
    assert us_rows[0].scheduled_at == datetime(2026, 5, 1, 12, 30, 0)
    assert us_rows[2].scheduled_at == datetime(2026, 5, 12, 12, 30, 0)
    assert all(row.retrieved_at == EVENTS_RETRIEVED_AT for row in us_rows)
    assert all(row.region == "Global" for row in global_rows)
    assert all(row.transformation_note for row in global_rows)


def test_us_macro_events_adapter_expands_official_event_coverage_across_us_and_eu(tmp_path, monkeypatch):
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: EVENTS_RETRIEVED_AT)

    fomc_html = """
    <h4><a id="fomc2026">2026 FOMC Meetings</a></h4>
    <div class="fomc-meeting__month"><strong>May</strong></div>
    <div class="fomc-meeting__date">6-7</div>
    """.strip()
    cpi_html = """
    <table>
      <tr><td>April 2026</td><td>May 12, 2026</td><td>8:30 AM</td></tr>
    </table>
    """.strip()
    ppi_html = """
    <table>
      <tr><td>April 2026</td><td>May 14, 2026</td><td>8:30 AM</td></tr>
    </table>
    """.strip()
    employment_html = """
    <table>
      <tr><td>April 2026</td><td>May 1, 2026</td><td>8:30 AM</td></tr>
    </table>
    """.strip()
    jolts_html = """
    <table>
      <tr><td>March 2026</td><td>May 5, 2026</td><td>10:00 AM</td></tr>
    </table>
    """.strip()
    bea_html = """
    <table id="release-schedule-table">
      <thead><tr><th scope="col">Year 2026</th><th></th><th>Release</th></tr></thead>
      <tbody>
        <tr class="scheduled-releases-type-press">
          <td class="scheduled-date no-wrap"><div class="release-date">April 30</div>
          <small class="text-muted">8:30 AM</small></td>
          <td></td>
          <td class="release-title views-field">Gross Domestic Product, 1st Quarter 2026 (Advance Estimate)</td>
        </tr>
      </tbody>
    </table>
    """.strip()
    ecb_html = """
    <dl>
      <dt>16 April 2026</dt>
      <dd>Governing Council of the ECB: monetary policy meeting in Frankfurt (Day 2), followed by press conference</dd>
    </dl>
    """.strip()

    def fake_fetch_text(url: str) -> str:
        if url.endswith("fomccalendars.htm"):
            return fomc_html
        if url.endswith("cpi.htm"):
            return cpi_html
        if url.endswith("ppi.htm"):
            return ppi_html
        if url.endswith("empsit.htm"):
            return employment_html
        if url.endswith("jolts.htm"):
            return jolts_html
        if url.endswith("/news/schedule"):
            return bea_html
        if url.endswith("/index.en.html"):
            return ecb_html
        raise AssertionError(f"Unexpected URL: {url}")

    adapter = USMacroEventsAdapter(
        CacheService(base_dir=tmp_path / "cache"), fetch_text=fake_fetch_text, contact_user_agent=lambda: TEST_CONTACT
    )

    us_rows = adapter.list_events(region="US", as_of=datetime(2026, 4, 15, 0, 0, 0))
    eu_rows = adapter.list_events(region="EU", as_of=datetime(2026, 4, 1, 0, 0, 0))

    assert [row.event_id for row in us_rows] == [
        "bea:gross-domestic-product-1st-quarter-2026-advance-estimate:2026-04-30",
        "bls:employment_situation:2026-05-01",
        "bls:jolts:2026-05-05",
        "fomc:2026-05-06",
        "bls:cpi_release:2026-05-12",
        "bls:ppi_release:2026-05-14",
    ]
    assert us_rows[0].category == "growth"
    assert us_rows[0].importance == "high"
    assert us_rows[0].source_provider == "bea"
    assert us_rows[0].transformation_note is not None
    assert us_rows[2].scheduled_at == datetime(2026, 5, 5, 14, 0, 0)

    assert [row.event_id for row in eu_rows] == [
        "ecb:governing-council-of-the-ecb-monetary-policy-meeting-in-frankfurt-day-2-followed-by-press-conference:2026-04-16"
    ]
    assert eu_rows[0].category == "policy"
    assert eu_rows[0].importance == "high"
    assert eu_rows[0].source_provider == "ecb"


def test_us_macro_events_adapter_keeps_same_day_future_bls_release(tmp_path, monkeypatch):
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: EVENTS_RETRIEVED_AT)

    fomc_html = """
    <h4><a id="fomc2026">2026 FOMC Meetings</a></h4>
    <div class="fomc-meeting__month"><strong>May</strong></div>
    <div class="fomc-meeting__date">6-7</div>
    """.strip()
    cpi_html = """
    <table>
      <tr><td>April 2026</td><td>May 12, 2026</td><td>8:30 AM</td></tr>
    </table>
    """.strip()
    employment_html = """
    <table>
      <tr><td>April 2026</td><td>May 1, 2026</td><td>8:30 AM</td></tr>
    </table>
    """.strip()

    def fake_fetch_text(url: str) -> str:
        if url.endswith("fomccalendars.htm"):
            return fomc_html
        if url.endswith("cpi.htm"):
            return cpi_html
        if url.endswith("empsit.htm"):
            return employment_html
        raise AssertionError(f"Unexpected URL: {url}")

    adapter = USMacroEventsAdapter(
        CacheService(base_dir=tmp_path / "cache"), fetch_text=fake_fetch_text, contact_user_agent=lambda: TEST_CONTACT
    )

    rows = adapter.list_events(region="US", as_of=datetime(2026, 5, 1, 11, 0, 0))

    assert [row.event_id for row in rows] == [
        "bls:employment_situation:2026-05-01",
        "fomc:2026-05-06",
        "bls:cpi_release:2026-05-12",
    ]
    assert rows[0].scheduled_at == datetime(2026, 5, 1, 12, 30, 0)


def test_us_macro_events_adapter_skips_blocked_sources_and_keeps_remaining_events(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: EVENTS_RETRIEVED_AT)

    fomc_html = """
    <h4><a id="fomc2026">2026 FOMC Meetings</a></h4>
    <div class="fomc-meeting__month"><strong>May</strong></div>
    <div class="fomc-meeting__date">6-7</div>
    """.strip()

    def fake_fetch_text(url: str) -> str:
        if url.endswith("fomccalendars.htm"):
            return fomc_html
        raise HTTPError(url, 403, "Forbidden", hdrs=None, fp=None)

    adapter = USMacroEventsAdapter(
        CacheService(base_dir=tmp_path / "cache"), fetch_text=fake_fetch_text, contact_user_agent=lambda: TEST_CONTACT
    )

    with caplog.at_level(logging.WARNING, logger="src.services.macro_adapters"):
        result = adapter.load_events(region="US", as_of=datetime(2026, 4, 15, 0, 0, 0))

    assert [row.event_id for row in result.events] == ["fomc:2026-05-06"]
    assert result.events[0].title == "FOMC Meeting (May 6-7)"
    # El fallo no ensucia el log de la aplicación: vuelve como aviso con la fuente nombrada.
    assert "Macro calendar source" not in caplog.text
    assert result.status == "incomplete"
    bls_hint = "bls.gov refused the automated request, check the contact name and email in Setup"
    assert result.warnings == [
        f"Macro calendar: BLS CPI release schedule unavailable (HTTP 403 from www.bls.gov; {bls_hint}).",
        f"Macro calendar: BLS PPI release schedule unavailable (HTTP 403 from www.bls.gov; {bls_hint}).",
        f"Macro calendar: BLS Employment Situation release schedule unavailable (HTTP 403 from www.bls.gov; {bls_hint}).",
        f"Macro calendar: BLS JOLTS release schedule unavailable (HTTP 403 from www.bls.gov; {bls_hint}).",
        "Macro calendar: BEA release schedule unavailable (HTTP 403 from www.bea.gov).",
    ]


def test_us_macro_events_adapter_parses_saved_official_calendars(tmp_path, monkeypatch):
    """Páginas reales del 2026-10-22: con los parsers anteriores la Fed perdía las reuniones
    sombreadas, BEA devolvía una sola fila "Quick Links" y el BCE ninguna."""

    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: MACRO_CALENDAR_CAPTURED_AT)
    adapter = USMacroEventsAdapter(
        CacheService(base_dir=tmp_path / "cache"), fetch_text=macro_calendar_fixture, contact_user_agent=lambda: TEST_CONTACT
    )

    us = adapter.load_events(region="US", as_of=MACRO_CALENDAR_CAPTURED_AT, limit=200)
    eu = adapter.load_events(region="EU", as_of=MACRO_CALENDAR_CAPTURED_AT, limit=200)

    assert (us.status, us.warnings) == ("ready", [])
    assert (eu.status, eu.warnings) == ("ready", [])
    by_id = {row.event_id: row for row in us.events}

    fomc = [row for row in us.events if row.source_provider == "federalreserve"]
    # Cada reunión se fecha el día de la decisión (el último), no el primero.
    assert [row.scheduled_at.date().isoformat() for row in fomc] == [
        "2026-10-28", "2026-12-09",
        "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-09", "2027-07-28", "2027-09-15", "2027-10-27", "2027-12-08",
    ]
    assert by_id["fomc:2026-12-08"].title == "FOMC Meeting (December 8-9, SEP)"
    assert by_id["fomc:2026-10-27"].title == "FOMC Meeting (October 27-28)"
    # Comunicado a las 14:00 de Nueva York: 18:00 UTC con horario de verano (EDT), 19:00 en invierno (EST).
    assert by_id["fomc:2026-10-27"].scheduled_at == datetime(2026, 10, 28, 18, 0)
    assert by_id["fomc:2026-12-08"].scheduled_at == datetime(2026, 12, 9, 19, 0)

    assert by_id["bls:cpi_release:2026-11-10"].scheduled_at == datetime(2026, 11, 10, 13, 30)
    assert by_id["bls:cpi_release:2026-11-10"].relative_label == "October 2026"
    assert by_id["bls:employment_situation:2026-11-06"].importance == "high"
    assert by_id["bls:jolts:2026-12-01"].scheduled_at == datetime(2026, 12, 1, 15, 0)
    assert sum(1 for row in us.events if row.event_id.startswith("bls:ppi_release:")) == 14

    bea = [row for row in us.events if row.source_provider == "bea"]
    # Solo News Releases: la fila "data" (Experimental R&D) queda fuera.
    assert len(bea) == 13
    assert not any("Experimental Research" in row.title for row in bea)
    gdp = by_id["bea:gdp-advance-estimate-3rd-quarter-2026:2026-10-29"]
    assert gdp.scheduled_at == datetime(2026, 10, 29, 12, 30)
    assert gdp.importance == "high"
    # El año del título es el periodo de referencia; el de la publicación sale de la cabecera.
    recreation = next(row for row in bea if row.title.startswith("Outdoor Recreation"))
    assert recreation.scheduled_at == datetime(2026, 11, 18, 15, 0)

    ecb_titles = [(row.scheduled_at.date().isoformat(), row.title) for row in eu.events]
    assert ecb_titles[:4] == [
        ("2026-10-28", "Governing Council of the ECB: monetary policy meeting in Frankfurt (Day 1)"),
        ("2026-10-29", "Governing Council of the ECB: monetary policy meeting in Frankfurt (Day 2), followed by press conference"),
        ("2026-12-16", "Governing Council of the ECB: monetary policy meeting in Frankfurt (Day 1)"),
        ("2026-12-17", "Governing Council of the ECB: monetary policy meeting in Frankfurt (Day 2), followed by press conference"),
    ]
    assert not any("non-monetary" in title for _, title in ecb_titles)
    assert not any(title.startswith("Press conference following") for _, title in ecb_titles)
    # El día de la rueda de prensa es el de la decisión: 14:15 en Fráncfort (CET = UTC+1 en
    # octubre tras el cambio de hora). El día 1 sigue fechado sin hora.
    decision_day = next(row for row in eu.events if row.title.endswith("followed by press conference"))
    assert decision_day.scheduled_at == datetime(2026, 10, 29, 13, 15)
    assert eu.events[0].scheduled_at == datetime(2026, 10, 28, 0, 0)


def test_fomc_meeting_stays_upcoming_until_its_decision(tmp_path):
    """Verificación en vivo 2026-10-27: el FOMC del 27-28 de octubre desaparecía de "próximos"
    el día 27 porque se fechaba a las 00:00 del primer día, con la decisión aún pendiente."""
    html = """
    <h4><a id="fomc2026">2026 FOMC Meetings</a></h4>
    <div class="fomc-meeting__month"><strong>October</strong></div>
    <div class="fomc-meeting__date">27-28</div>
    """
    adapter = USMacroEventsAdapter(CacheService(base_dir=tmp_path / "cache"))

    rows = adapter._parse_fomc_page(html, MACRO_CALENDAR_CAPTURED_AT)

    assert [(row.event_id, row.scheduled_at) for row in rows] == [("fomc:2026-10-27", datetime(2026, 10, 28, 18, 0))]
    first_day_afternoon = datetime(2026, 10, 27, 13, 0)
    assert rows[0].scheduled_at > first_day_afternoon


def test_fomc_parser_keeps_each_year_when_panels_are_split_across_lines(tmp_path):
    """Página en vivo del 2026-12-01: saltos de línea entre los <div> del panel y los años
    pasados entre 2026 y 2027. El parser anterior leía todo como 2026 e inventaba reuniones
    del 10, 15 y 18 de diciembre de 2026 (las de 2025, 2021 y 2024) y perdía 2027."""

    def section(anchor: str, year: int, meetings: list[tuple[str, str]]) -> str:
        rows = "".join(
            f"""
        <div class="row fomc-meeting" ">
            <div class="fomc-meeting__month col-xs-5 col-sm-3 col-md-2"><strong>{month}</strong></div>
            <div class="fomc-meeting__date col-xs-4 col-sm-9 col-md-10 col-lg-1">{dates}</div>
        </div>"""
            for month, dates in meetings
        )
        return f"""
<div class="panel panel-default">
    <div class="panel-heading"><h4><a id="{anchor}">{year} FOMC Meetings</a></h4></div>
    {rows}
</div>"""

    html = (
        '<p>Future Year: <a href="#45694">2027</a></p>'
        + section("42828", 2026, [("October", "27-28"), ("December", "8-9*")])
        + section("42827", 2025, [("December", "9-10*")])
        + section("27443", 2021, [("December", "14-15*")])
        + section("45694", 2027, [("January", "26-27"), ("March", "16-17*")])
    )
    adapter = USMacroEventsAdapter(CacheService(base_dir=tmp_path / "cache"))

    rows = adapter._parse_fomc_page(html, MACRO_CALENDAR_CAPTURED_AT)

    assert [row.event_id for row in rows] == [
        "fomc:2026-10-27",
        "fomc:2026-12-08",
        "fomc:2025-12-09",
        "fomc:2021-12-14",
        "fomc:2027-01-26",
        "fomc:2027-03-16",
    ]
    assert rows[1].title == "FOMC Meeting (December 8-9, SEP)"


def test_fomc_parser_handles_two_month_meetings_and_skips_notation_votes(tmp_path):
    html = """
    <div class="panel panel-default"><div class="panel-heading"><h4><a id="1">2024 FOMC Meetings</a></h4></div>
    <div class="fomc-meeting__month col-md-2"><strong>Apr/May</strong></div>
    <div class="fomc-meeting__date col-lg-1">30-1</div>
    <div class="fomc-meeting--shaded fomc-meeting__month col-md-2"><strong>August</strong></div>
    <div class="fomc-meeting__date col-lg-1">22 (notation vote)</div>
    """
    adapter = USMacroEventsAdapter(CacheService(base_dir=tmp_path / "cache"))

    rows = adapter._parse_fomc_page(html, MACRO_CALENDAR_CAPTURED_AT)

    assert [(row.event_id, row.title) for row in rows] == [("fomc:2024-04-30", "FOMC Meeting (Apr/May 30-1)")]
    # La decisión cae el 1 de mayo, el último día de la reunión a caballo entre meses.
    assert rows[0].scheduled_at == datetime(2024, 5, 1, 18, 0)


def test_us_macro_events_adapter_skips_bls_without_contact_and_names_it(tmp_path, monkeypatch):
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: MACRO_CALENDAR_CAPTURED_AT)
    requested: list[str] = []

    def recording_fetch(url: str) -> str:
        requested.append(url)
        return macro_calendar_fixture(url)

    adapter = USMacroEventsAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_text=recording_fetch)

    result = adapter.load_events(region="US", as_of=MACRO_CALENDAR_CAPTURED_AT, limit=200)

    assert not any("bls.gov" in url for url in requested)
    assert {row.source_provider for row in result.events} == {"federalreserve", "bea"}
    assert result.status == "incomplete"
    assert result.warnings == [
        "Macro calendar: BLS release dates (CPI, PPI, Employment Situation, JOLTS) were not requested because no "
        "contact name and email is configured; bls.gov blocks automated requests that carry no contact details. "
        "Add your name and email in Setup (Settings > Run Setup) to load them."
    ]


class _FakeCalendarResponse:
    def __init__(self, body: str) -> None:
        self._body = body.encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_FakeCalendarResponse":
        return self

    def __exit__(self, *exc) -> None:
        return None


def test_us_macro_events_default_fetch_sends_contact_only_to_bls_and_extra_roots_only_to_ecb(tmp_path, monkeypatch):
    """Un User-Agent de navegador desde urllib es lo que bls.gov rechazaba con 403; el BCE
    encadena a una raíz Sectigo que el almacén de Windows puede no tener."""

    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: MACRO_CALENDAR_CAPTURED_AT)
    calls: list[tuple[str, str, bool]] = []

    def fake_urlopen(request, *args, **kwargs):
        with_context = isinstance(kwargs.get("context"), ssl.SSLContext)
        calls.append((request.full_url, request.get_header("User-agent"), with_context))
        assert request.get_header("Accept", "").startswith("text/html")
        # Como en Windows sin la raíz Sectigo E46: el opener por defecto no verifica el BCE.
        if "ecb.europa.eu" in request.full_url and not with_context:
            raise URLError(ssl.SSLCertVerificationError(1, "certificate verify failed: unable to get local issuer certificate"))
        return _FakeCalendarResponse(macro_calendar_fixture(request.full_url))

    monkeypatch.setattr("src.services.macro_adapters.urlopen", fake_urlopen)
    adapter = USMacroEventsAdapter(CacheService(base_dir=tmp_path / "cache"), contact_user_agent=lambda: TEST_CONTACT)

    us = adapter.load_events(region="US", as_of=MACRO_CALENDAR_CAPTURED_AT)
    eu = adapter.load_events(region="EU", as_of=MACRO_CALENDAR_CAPTURED_AT)

    assert us.warnings == [] and eu.warnings == []
    agents = {url: agent for url, agent, _ in calls}
    assert agents[USMacroEventsAdapter.CPI_URL] == f"{MACRO_CALENDAR_USER_AGENT} ({TEST_CONTACT})"
    assert agents[USMacroEventsAdapter.JOLTS_URL] == f"{MACRO_CALENDAR_USER_AGENT} ({TEST_CONTACT})"
    for url in (USMacroEventsAdapter.FOMC_URL, USMacroEventsAdapter.BEA_SCHEDULE_URL, USMacroEventsAdapter.ECB_CALENDAR_URL):
        assert agents[url] == MACRO_CALENDAR_USER_AGENT
    assert not any("Mozilla" in agent for agent in agents.values())
    # Primer intento por el opener global (el registrador de uso en la app); solo el BCE, y solo tras
    # el fallo de certificado, se reintenta con las raíces de certifi.
    assert [url for url, _, extra_roots in calls if extra_roots] == [USMacroEventsAdapter.ECB_CALENDAR_URL]
    assert [extra_roots for url, _, extra_roots in calls if url == USMacroEventsAdapter.ECB_CALENDAR_URL] == [False, True]


def test_us_macro_events_adapter_serves_stale_copy_backs_off_and_names_failed_sources(tmp_path, monkeypatch):
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: MACRO_CALENDAR_CAPTURED_AT)
    requested: list[str] = []
    failing = {"on": False}

    def fetch(url: str) -> str:
        requested.append(url)
        if failing["on"] and "bls.gov" in url:
            raise HTTPError(url, 403, "Forbidden", hdrs=None, fp=None)
        if failing["on"] and "ecb.europa.eu" in url:
            raise URLError(ssl.SSLCertVerificationError(1, "certificate verify failed: unable to get local issuer certificate"))
        if failing["on"] and "bea.gov" in url:
            return "<html><body>Schedule moved</body></html>"
        return macro_calendar_fixture(url)

    adapter = USMacroEventsAdapter(
        CacheService(base_dir=tmp_path / "cache"), fetch_text=fetch, contact_user_agent=lambda: TEST_CONTACT
    )
    assert adapter.load_events(region="US", as_of=MACRO_CALENDAR_CAPTURED_AT).warnings == []

    # La copia guardada caduca y las fuentes empiezan a fallar.
    monkeypatch.setattr("src.services.macro_adapters._MACRO_CALENDAR_TTL", timedelta(0))
    failing["on"] = True
    us = adapter.load_events(region="US", as_of=MACRO_CALENDAR_CAPTURED_AT, limit=200)
    eu = adapter.load_events(region="EU", as_of=MACRO_CALENDAR_CAPTURED_AT)

    assert any(row.event_id == "bls:cpi_release:2026-11-10" for row in us.events), "the stale BLS copy is still served"
    assert us.warnings[0].startswith("Macro calendar: BLS CPI release schedule refresh failed (HTTP 403 from www.bls.gov")
    assert us.warnings[0].endswith("showing the copy retrieved 2026-10-22 13:00 UTC.")
    assert sum("refresh failed" in warning for warning in us.warnings) == 4
    assert us.warnings[-1] == (
        "Macro calendar: BEA release schedule returned no recognizable events; the official page layout may have changed."
    )
    assert eu.events == []
    assert eu.warnings == [
        "Macro calendar: ECB Governing Council calendar unavailable (TLS certificate for www.ecb.europa.eu could not be verified)."
    ]

    # Dentro del intervalo de espera no se vuelve a pedir una fuente que acaba de fallar.
    requested.clear()
    again = adapter.load_events(region="US", as_of=MACRO_CALENDAR_CAPTURED_AT, limit=200)
    assert not any("bls.gov" in url for url in requested)
    assert sum("refresh failed" in warning for warning in again.warnings) == 4

    requested.clear()
    adapter.load_events(region="US", as_of=MACRO_CALENDAR_CAPTURED_AT, force_refresh=True)
    assert sum("bls.gov" in url for url in requested) == 4


@pytest.mark.live_network
@pytest.mark.skipif(os.getenv("GAMMA_RUN_LIVE_MACRO_CALENDARS") != "true", reason="Explicit opt-in required")
def test_live_official_macro_calendars_load_from_every_source(tmp_path):
    """Opt-in: pide las siete páginas oficiales con la identidad del entorno (bls.gov la exige)."""

    name = os.getenv("GAMMA_SEC_USER_NAME", "").strip()
    email = os.getenv("GAMMA_SEC_USER_EMAIL", "").strip()
    if not (name and email):
        pytest.skip("bls.gov needs GAMMA_SEC_USER_NAME and GAMMA_SEC_USER_EMAIL")
    adapter = USMacroEventsAdapter(CacheService(base_dir=tmp_path / "cache"), contact_user_agent=lambda: f"{name} {email}")
    as_of = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=1)

    us = adapter.load_events(region="US", as_of=as_of, force_refresh=True, limit=500)
    eu = adapter.load_events(region="EU", as_of=as_of, force_refresh=True, limit=500)

    assert us.warnings == [] and eu.warnings == []
    assert {row.source_provider for row in us.events} == {"federalreserve", "bls", "bea"}
    assert {row.relative_label for row in us.events if row.source_provider == "bls"}
    assert {row.source_provider for row in eu.events} == {"ecb"}


@pytest.mark.live_network
@pytest.mark.skipif(os.getenv("GAMMA_RUN_LIVE_TREASURY_CURVE") != "true", reason="Explicit opt-in required")
def test_live_treasury_annual_archives_still_serve_both_par_curves(tmp_path):
    """Opt-in: detecta el próximo cambio de URL del Tesoro (la consulta antigua cayó el 2026-12-01)."""

    adapter = TreasuryCurveAdapter(CacheService(base_dir=tmp_path / "cache"))
    today = datetime.now(timezone.utc).replace(tzinfo=None)
    # A primeros de enero el archivo del año nuevo puede no existir todavía.
    year = today.year if today.timetuple().tm_yday > 7 else today.year - 1

    for curve_kind, tenor in (("daily_treasury_yield_curve", "10Y"), ("daily_treasury_real_yield_curve", "10Y")):
        result = adapter.load_curve_history(curve_kind, years=[year], ttl=timedelta(hours=6), force_refresh=True)
        assert result.warnings == []
        latest = max(result.rows)
        assert today - latest < timedelta(days=10), f"{curve_kind} archive looks stale: latest row {latest:%Y-%m-%d}"
        assert result.rows[latest].get(tenor) is not None


def test_traced_macro_calendar_reports_named_missing_sources_as_incomplete(tmp_path, monkeypatch):
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: MACRO_CALENDAR_CAPTURED_AT)
    ledger = ProviderUsageLedger()
    adapter = trace_provider(
        USMacroEventsAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_text=macro_calendar_fixture),
        ledger,
        endpoint_prefix="macro",
        provider_id="us_macro_events",
    )

    adapter.load_events(region="US", as_of=MACRO_CALENDAR_CAPTURED_AT)

    call = ledger.snapshot().recent_calls[0]
    assert call.provider_id == "us_macro_events"
    assert call.status == "incomplete"
    assert call.message is not None and call.message.startswith("Macro calendar: BLS release dates")


def test_macro_service_snapshot_and_divergences_preserve_provenance(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)

    service = _build_macro_service()

    snapshot = service.get_snapshot(MacroSnapshotRequest(region="US", timeframe="3M", theme="all"))
    cpi_history = service.get_series_history("us-cpi-yoy", timeframe="1Y")
    slope_history = service.get_series_history("us-2s10s-slope", timeframe="1Y")
    divergences = service.get_divergences(MacroSnapshotRequest(region="US", timeframe="3M", theme="all"))

    assert snapshot.source_provider == "fred"
    assert snapshot.transformation_note is not None
    assert snapshot.retrieved_at == TREASURY_RETRIEVED_AT
    assert {card.title for card in snapshot.snapshot_cards} >= {
        "Growth Context",
        "Inflation Context",
        "Policy Context",
        "Curve Shape",
        "Real Yields / Breakevens",
    }
    dollar_card = next(card for card in snapshot.snapshot_cards if card.card_id == "dollar")
    assert [metric.series_id for metric in dollar_card.metrics if metric.series_id and metric.series_id.startswith("fx-")] == [
        "fx-eurusd",
        "fx-gbpusd",
        "fx-eurgbp",
        "fx-eurchf",
        "fx-usdjpy",
        "fx-usdchf",
        "fx-usdcnh",
        "fx-usdcad",
        "fx-audusd",
        "fx-nzdusd",
    ]
    assert snapshot.rates_policy is not None
    assert len(snapshot.rates_policy.curve_nodes) == 5
    assert snapshot.rates_policy.transformation_note is not None
    assert snapshot.rates_policy.linked_markets
    assert snapshot.rates_policy.linked_markets[0].macro_alignment_summary is not None
    assert snapshot.rates_policy.path_headline is not None
    assert snapshot.rates_policy.path_metrics
    assert snapshot.rates_policy.path_research_focus is not None
    assert snapshot.rates_policy.expectation_metrics
    assert snapshot.rates_policy.expectation_summary is not None
    assert snapshot.rates_policy.expectation_caveat is not None
    assert snapshot.rates_policy.meeting_path is not None
    assert snapshot.rates_policy.meeting_path.metrics
    assert snapshot.rates_policy.meeting_path.meetings
    assert snapshot.rates_policy.meeting_path.meetings[0].transformation_note is not None
    assert snapshot.focus_items
    assert snapshot.focus_items[0].why_now
    assert snapshot.focus_items[0].mode_target
    assert any(card.why_now for card in snapshot.snapshot_cards)
    assert all(card.drilldown_label for card in snapshot.snapshot_cards)
    assert cpi_history is not None
    assert cpi_history.transformation_note is not None
    assert cpi_history.points
    assert all(point.transformation_note == cpi_history.transformation_note for point in cpi_history.points)
    assert slope_history is not None
    assert slope_history.transformation_note is not None
    assert slope_history.points
    assert all(point.transformation_note == slope_history.transformation_note for point in slope_history.points)
    assert divergences
    assert divergences[0].theme == "inflation"
    assert divergences[0].score >= divergences[-1].score
    assert divergences[0].primary_driver is not None
    assert divergences[0].counter_signal is not None
    assert divergences[0].coherence is not None
    assert divergences[0].coherence.lead_signal is not None
    assert divergences[0].research_focus is not None
    assert snapshot.event_studies
    assert snapshot.event_studies[0].timing == "upcoming"
    assert snapshot.event_studies[0].primary_reaction is not None
    assert snapshot.event_studies[0].counter_reaction is not None
    assert any(study.coherence is not None for study in snapshot.event_studies)
    first_coherent_study = next(study for study in snapshot.event_studies if study.coherence is not None)
    assert first_coherent_study.window_start_label is not None
    assert first_coherent_study.window_end_label is not None
    assert first_coherent_study.primary_reaction.observed_label is not None
    assert first_coherent_study.primary_reaction.lag_label is not None
    assert all(row.transformation_note is not None for row in divergences)


def test_macro_service_applies_active_timeframe_to_snapshot_cross_asset_and_divergence_metrics(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)

    service = _build_macro_service()

    snapshot_1m = service.get_snapshot(MacroSnapshotRequest(region="US", timeframe="1M", theme="all"))
    snapshot_1y = service.get_snapshot(MacroSnapshotRequest(region="US", timeframe="1Y", theme="all"))

    dollar_card_1m = next(card for card in snapshot_1m.snapshot_cards if card.card_id == "dollar")
    dollar_card_1y = next(card for card in snapshot_1y.snapshot_cards if card.card_id == "dollar")
    assert dollar_card_1m.metrics[0].delta_value != dollar_card_1y.metrics[0].delta_value

    rates_metric_1m = next(metric for metric in snapshot_1m.rates_policy.policy_metrics if metric.series_id == "us-2y-yield")
    rates_metric_1y = next(metric for metric in snapshot_1y.rates_policy.policy_metrics if metric.series_id == "us-2y-yield")
    assert rates_metric_1m.delta_value != rates_metric_1y.delta_value

    inflation_1m = next(row for row in snapshot_1m.cross_asset if row.theme == "inflation")
    inflation_1y = next(row for row in snapshot_1y.cross_asset if row.theme == "inflation")
    dollar_1m = next(metric for metric in inflation_1m.metrics if metric.series_id == "us-dollar-broad")
    dollar_1y = next(metric for metric in inflation_1y.metrics if metric.series_id == "us-dollar-broad")
    assert dollar_1m.delta_value != dollar_1y.delta_value
    assert inflation_1m.primary_driver is not None
    assert inflation_1m.counter_signal is not None
    assert inflation_1m.divergence_score is not None
    assert inflation_1m.research_focus is not None

    divergence_1m = service.get_divergences(MacroSnapshotRequest(region="US", timeframe="1M", theme="inflation"))
    divergence_1y = service.get_divergences(MacroSnapshotRequest(region="US", timeframe="1Y", theme="inflation"))
    assert divergence_1m[0].metrics[0].delta_value != divergence_1y[0].metrics[0].delta_value


def test_macro_snapshot_skips_failed_fred_series_with_safe_actionable_warning(monkeypatch, caplog):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)
    service = MacroService(
        fred_adapter=_PartiallyFailingFredMacroAdapter(
            _build_series_map(),
            failing_provider_series_ids={"CPIAUCSL"},
            api_key=None,
            error_message="api_key=do-not-leak",
        ),
        treasury_adapter=_FakeTreasuryCurveAdapter(),
        events_adapter=_FakeEventsAdapter(),
        fx_adapter=_FakeFXMacroAdapter(_build_fx_series_map()),
        prediction_market_service=_FakePredictionMarketService(),
    )

    with caplog.at_level(logging.WARNING, logger="src.application.macro_service"):
        snapshot = service.get_snapshot(MacroSnapshotRequest(region="US", timeframe="3M", theme="all"))

    inflation = next(row for row in snapshot.cross_asset if row.theme == "inflation")
    assert all(metric.series_id != "us-cpi-yoy" for metric in inflation.metrics)
    assert any(metric.series_id == "us-core-cpi-yoy" for metric in inflation.metrics)
    warning = next(message for message in snapshot.warnings if "Headline CPI YoY" in message)
    assert "FRED (CPIAUCSL)" in warning
    assert "kept the remaining Macro snapshot" in warning
    assert "Configure FRED_API_KEY" in warning
    assert "do-not-leak" not in warning
    assert "do-not-leak" not in caplog.text
    assert "error_type=RuntimeError" in caplog.text


def test_macro_snapshot_skips_failed_comparison_series_without_losing_comparison_lens(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)
    service = MacroService(
        fred_adapter=_PartiallyFailingFredMacroAdapter(
            _build_series_map(),
            failing_provider_series_ids={"CP0000EZ19M086NEST"},
            api_key="configured-key",
        ),
        treasury_adapter=_FakeTreasuryCurveAdapter(),
        events_adapter=_FakeEventsAdapter(),
        fx_adapter=_FakeFXMacroAdapter(_build_fx_series_map()),
        prediction_market_service=_FakePredictionMarketService(),
    )

    snapshot = service.get_snapshot(
        MacroSnapshotRequest(region="US", timeframe="3M", theme="all", comparison_region="EU")
    )

    assert snapshot.comparison_region == "EU"
    assert any("Comparison lens active" in warning for warning in snapshot.warnings)
    warning = next(message for message in snapshot.warnings if "Euro Area HICP YoY" in message)
    assert "FRED (CP0000EZ19M086NEST)" in warning
    assert "Configure FRED_API_KEY" not in warning
    assert any(row.comparison_summary for row in snapshot.cross_asset)


def test_macro_snapshot_skips_failed_ibkr_fx_series_and_keeps_fred_context(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)
    service = MacroService(
        fred_adapter=_FakeFredMacroAdapter(_build_series_map()),
        treasury_adapter=_FakeTreasuryCurveAdapter(),
        events_adapter=_FakeEventsAdapter(),
        fx_adapter=_PartiallyFailingFXMacroAdapter(
            _build_fx_series_map(),
            failing_pairs={("EUR", "USD")},
        ),
        prediction_market_service=_FakePredictionMarketService(),
    )

    snapshot = service.get_snapshot(MacroSnapshotRequest(region="US", timeframe="3M", theme="all"))

    assert snapshot.snapshot_cards
    assert snapshot.rates_policy.policy_metrics
    warning = next(message for message in snapshot.warnings if "EUR/USD" in message)
    assert "IBKR (EUR/USD)" in warning
    assert "kept the remaining Macro snapshot" in warning
    assert "FRED_API_KEY" not in warning


def test_macro_service_snapshot_survives_partial_event_source_failures(tmp_path, monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: EVENTS_RETRIEVED_AT)

    fomc_html = """
    <h4><a id="fomc2026">2026 FOMC Meetings</a></h4>
    <div class="fomc-meeting__month"><strong>May</strong></div>
    <div class="fomc-meeting__date">6-7</div>
    """.strip()

    def fake_fetch_text(url: str) -> str:
        if url.endswith("fomccalendars.htm"):
            return fomc_html
        raise HTTPError(url, 403, "Forbidden", hdrs=None, fp=None)

    service = MacroService(
        fred_adapter=_FakeFredMacroAdapter(_build_series_map()),
        treasury_adapter=_FakeTreasuryCurveAdapter(),
        events_adapter=USMacroEventsAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_text=fake_fetch_text),
        fx_adapter=_FakeFXMacroAdapter(_build_fx_series_map()),
    )

    snapshot = service.get_snapshot(MacroSnapshotRequest(region="US", timeframe="3M", theme="all"))

    assert snapshot.region == "US"
    assert snapshot.upcoming_events
    assert [event.event_id for event in snapshot.upcoming_events] == ["fomc:2026-05-06"]
    # Cada fuente que falta queda nombrada en los avisos del snapshot.
    assert any(warning.startswith("Macro calendar: BLS release dates") for warning in snapshot.warnings)
    assert "Macro calendar: BEA release schedule unavailable (HTTP 403 from www.bea.gov)." in snapshot.warnings


def _treasury_outage_fetch(url: str) -> str:
    # Lo que devolvía home.treasury.gov el 2026-12-01 para la consulta antigua.
    raise HTTPError(url, 404, "Not Found", hdrs=None, fp=None)


def test_macro_snapshot_renders_rest_of_us_rates_policy_when_treasury_curve_is_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: NOW)
    service = _build_macro_service()
    service.treasury_adapter = TreasuryCurveAdapter(CacheService(base_dir=tmp_path / "cache"), fetch_text=_treasury_outage_fetch)

    snapshot = service.get_snapshot(MacroSnapshotRequest(region="US", timeframe="3M", theme="all"))

    rates = snapshot.rates_policy
    assert rates is not None
    assert rates.curve_nodes == []
    assert "Treasury curve: Daily Treasury Par Yield Curve Rates 2026 unavailable (HTTP 404 from home.treasury.gov)." in snapshot.warnings
    # FRED, la proxy de la senda, la escalera de reuniones y los eventos siguen ahí.
    assert rates.policy_metrics and rates.real_yield_metrics and rates.path_metrics
    assert rates.meeting_path is not None and rates.meeting_path.meetings
    assert rates.events and snapshot.upcoming_events
    # Sin curva, la procedencia del resumen ya no es el Tesoro.
    assert rates.source_provider == "fred"


def test_macro_snapshot_uses_stale_treasury_curve_copy_and_surfaces_its_warning(tmp_path, monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)
    monkeypatch.setattr("src.services.macro_adapters.now_utc", lambda: TREASURY_RETRIEVED_AT)
    cache = CacheService(base_dir=tmp_path / "cache")
    # Copia guardada antes de la caída: las entradas del archivo oficial hasta 2026-03-02.
    head, *entries = treasury_curve_fixture(TreasuryCurveAdapter.archive_url("daily_treasury_yield_curve", 2026)).split("<entry>")
    kept = [entry for entry in entries if any(f"2026-0{month}-02T" in entry for month in (1, 2, 3))]
    cache.set_json(
        cache.make_key("macro", "treasury", "daily_treasury_yield_curve", "2026"),
        {"retrieved_at": TREASURY_RETRIEVED_AT.isoformat(), "payload": head + "".join(f"<entry>{entry}" for entry in kept) + "</feed>\n"},
    )
    service = _build_macro_service()
    service.treasury_adapter = TreasuryCurveAdapter(cache, fetch_text=_treasury_outage_fetch)

    # force_refresh: la copia recién escrita aún está dentro de su TTL y no se pediría el archivo.
    snapshot = service.get_snapshot(MacroSnapshotRequest(region="US", timeframe="1M", theme="all", force_refresh=True))

    nodes = {node.tenor: node for node in snapshot.rates_policy.curve_nodes}
    assert (nodes["10Y"].current_value, nodes["10Y"].prior_value) == (4.05, 4.19)
    assert nodes["10Y"].change_bps == pytest.approx(-14.0)
    assert nodes["10Y"].retrieved_at == TREASURY_RETRIEVED_AT
    assert (
        "Treasury curve: Daily Treasury Par Yield Curve Rates 2026 refresh failed (HTTP 404 from home.treasury.gov); "
        "showing the copy retrieved 2026-03-20 11:00 UTC."
    ) in snapshot.warnings
    assert snapshot.rates_policy.source_provider == "treasury"


@pytest.mark.parametrize("region", ["US", "Global"])
def test_macro_snapshot_api_answers_200_with_named_warning_while_treasury_curve_is_down(tmp_path, monkeypatch, region):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)
    runtime = build_runtime(
        mock_mode=True,
        cache_dir=tmp_path / "cache",
        history_dir=tmp_path / "data",
        sample_data_dir="sample_data",
    )
    runtime.macro_service = _build_macro_service()
    runtime.macro_service.treasury_adapter = TreasuryCurveAdapter(
        CacheService(base_dir=tmp_path / "treasury_cache"), fetch_text=_treasury_outage_fetch
    )
    client = TestClient(create_app(runtime))
    try:
        response = client.post("/macro/snapshot", json={"region": region, "timeframe": "3M", "theme": "all"})

        # Antes de 2026-12-01 este 404 era un 500 sin cabeceras CORS ("Rates context loading" para siempre).
        assert response.status_code == 200
        payload = response.json()
        assert payload["rates_policy"]["curve_nodes"] == []
        assert payload["rates_policy"]["headline"]
        assert any(warning.startswith("Treasury curve: Daily Treasury Par Yield Curve Rates 2026 unavailable") for warning in payload["warnings"])
    finally:
        client.close()
        runtime.shutdown()


def test_macro_service_builds_recent_event_window_studies(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)

    @dataclass
    class _RecentEventsAdapter:
        def list_events(
            self,
            *,
            region: str,
            as_of: datetime,
            force_refresh: bool = False,
            limit: int = 8,
        ) -> list[MacroEventRecord]:
            del force_refresh
            rows = [
                MacroEventRecord(
                    event_id="bls:cpi_release:2026-03-12",
                    title="CPI Release",
                    category="inflation",
                    region=region,
                    scheduled_at=datetime(2026, 3, 12, 0, 0, 0),
                    relative_label="February 2026",
                    importance="medium",
                    source_provider="bls",
                    retrieved_at=EVENTS_RETRIEVED_AT,
                    origin="macro.events.bls_schedule",
                ),
            ]
            return [row for row in rows if row.scheduled_at >= as_of][:limit]

    service = MacroService(
        fred_adapter=_FakeFredMacroAdapter(_build_series_map()),
        treasury_adapter=_FakeTreasuryCurveAdapter(),
        events_adapter=_RecentEventsAdapter(),
        fx_adapter=_FakeFXMacroAdapter(_build_fx_series_map()),
        prediction_market_service=_FakePredictionMarketService(),
    )

    snapshot = service.get_snapshot(MacroSnapshotRequest(region="US", timeframe="3M", theme="all"))

    assert snapshot.event_studies
    recent_study = snapshot.event_studies[0]
    assert recent_study.timing == "recent"
    assert recent_study.event.event_id == "bls:cpi_release:2026-03-12"
    assert recent_study.primary_reaction is not None
    assert recent_study.primary_reaction.metric.delta_display is not None


def test_macro_service_builds_meeting_ladder_proxy(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)

    service = _build_macro_service()
    snapshot = service.get_snapshot(MacroSnapshotRequest(region="US", timeframe="3M", theme="policy"))

    assert snapshot.rates_policy is not None
    assert snapshot.rates_policy.meeting_path is not None
    ladder = snapshot.rates_policy.meeting_path

    # Fed Funds 4.50% y Treasury 2Y 4.35%: -15 pb repartidos en las 16 reuniones del plazo de
    # 2 años (3 publicadas en el fixture, 13 supuestas a ocho por año). El peso temporal es
    # 7.6305, así que cada reunión aporta -1.97 pb (cálculo independiente en la revisión).
    assert ladder.window_label == "Next 3 of 16 meetings to 2Y"
    assert [meeting.meeting_id for meeting in ladder.meetings] == [
        "fomc:2026-04-29",
        "fomc:2026-06-17",
        "fomc:2026-07-29",
    ]
    assert [meeting.incremental_change_display for meeting in ladder.meetings] == ["-2 bps", "-2 bps", "-2 bps"]
    assert [meeting.cumulative_change_display for meeting in ladder.meetings] == ["-2 bps", "-4 bps", "-6 bps"]
    assert ladder.meetings[-1].implied_policy_rate_display == "4.44%"
    assert [(metric.label, metric.display_value) for metric in ladder.metrics] == [
        ("Meetings to 2Y", "16"),
        ("Move / meeting", "-2 bps"),
        ("Per 10 bps basis", "±1 bps"),
        ("Rate at 2Y", "4.19%"),
    ]
    # -15 pb está dentro de la banda de mantenimiento del Path Proxy.
    assert ladder.headline == "Hold ladder: the -15 bps gap is inside the ±25 bps hold band."
    assert "13 assumed at 8 a year" in ladder.summary


def _policy_event(event_id: str, scheduled_at: datetime, title: str = "FOMC Meeting", *, region: str = "US") -> MacroEventRecord:
    return MacroEventRecord(
        event_id=event_id,
        title=title,
        category="policy",
        region=region,
        scheduled_at=scheduled_at,
        relative_label=None,
        importance="high",
        source_provider="federalreserve" if region == "US" else "ecb",
        retrieved_at=EVENTS_RETRIEVED_AT,
        origin="test.policy_calendar",
    )


@dataclass
class _CrowdedCalendarEventsAdapter:
    """Calendario como el real: los datos de IPC, empleo y PIB llenan los 12 primeros eventos."""

    def list_events(
        self,
        *,
        region: str,
        as_of: datetime,
        force_refresh: bool = False,
        limit: int = 12,
    ) -> list[MacroEventRecord]:
        del region, force_refresh
        fomc_dates = [
            datetime(2026, 4, 29, 18), datetime(2026, 6, 17, 18), datetime(2026, 7, 29, 18),
            datetime(2026, 9, 16, 18), datetime(2026, 10, 28, 18), datetime(2026, 12, 9, 19),
            datetime(2027, 1, 27, 19), datetime(2027, 3, 17, 18), datetime(2027, 4, 28, 18),
            datetime(2027, 6, 9, 18), datetime(2027, 7, 28, 18), datetime(2027, 9, 22, 18),
            datetime(2027, 10, 27, 18), datetime(2027, 12, 8, 19),
        ]
        rows = [_policy_event(f"fomc:{when.date().isoformat()}", when) for when in fomc_dates]
        for offset in range(10):
            when = datetime(2026, 3, 24, 12) + timedelta(days=7 * offset)
            rows.append(
                MacroEventRecord(
                    event_id=f"bls:release:{when.date().isoformat()}",
                    title="Data release",
                    category="inflation",
                    region="US",
                    scheduled_at=when,
                    relative_label=None,
                    importance="medium",
                    source_provider="bls",
                    retrieved_at=EVENTS_RETRIEVED_AT,
                    origin="test.data_calendar",
                )
            )
        ordered = sorted((row for row in rows if row.scheduled_at >= as_of), key=lambda row: row.scheduled_at)
        return ordered[:limit]


def test_meeting_ladder_spreads_the_gap_over_the_front_tenor_not_the_visible_meetings(monkeypatch):
    """GUA-20261105-6: con +73 pb de diferencia y solo dos reuniones entre los 12 eventos
    visibles, la escalera antigua ponía +73 pb en la segunda reunión. Ahora se reparte en las
    16 reuniones del plazo de 2 años (14 publicadas, 2 supuestas)."""

    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)
    series_map = _build_series_map()
    series_map["DFF"] = _daily_points([400, 140, 60, 30, 0], [5.10, 4.75, 4.20, 3.90, 3.63], provider_series_id="DFF")
    series_map["DGS2"] = _daily_points([400, 140, 60, 30, 0], [5.20, 4.90, 4.60, 4.40, 4.36], provider_series_id="DGS2")
    service = MacroService(
        fred_adapter=_FakeFredMacroAdapter(series_map),
        treasury_adapter=_FakeTreasuryCurveAdapter(),
        events_adapter=_CrowdedCalendarEventsAdapter(),
        fx_adapter=_FakeFXMacroAdapter(_build_fx_series_map()),
        prediction_market_service=_FakePredictionMarketService(),
    )

    snapshot = service.get_snapshot(MacroSnapshotRequest(region="US", timeframe="3M", theme="policy"))

    assert snapshot.rates_policy is not None
    # Los 12 eventos que recibe la instantánea solo contienen dos reuniones del FOMC.
    snapshot_events = service.get_events(region="US", force_refresh=False)
    assert len(snapshot_events) == 12
    assert len([event for event in snapshot_events if event.category == "policy"]) == 2
    ladder = snapshot.rates_policy.meeting_path
    assert ladder is not None
    assert ladder.window_label == "Next 4 of 16 meetings to 2Y"
    assert [meeting.cumulative_change_display for meeting in ladder.meetings] == ["+10 bps", "+19 bps", "+29 bps", "+38 bps"]
    assert [meeting.implied_policy_rate_display for meeting in ladder.meetings] == ["3.73%", "3.82%", "3.92%", "4.01%"]
    assert ladder.meetings[1].cumulative_change_bps == pytest.approx(19.13, abs=0.01)
    assert [(metric.label, metric.display_value) for metric in ladder.metrics] == [
        ("Meetings to 2Y", "16"),
        ("Move / meeting", "+10 bps"),
        ("Per 10 bps basis", "±1 bps"),
        ("Rate at 2Y", "5.16%"),
    ]
    assert ladder.metrics[2].value == pytest.approx(10.0 / 7.6326, abs=0.001)
    assert ladder.headline == "Tightening ladder: +10 bps a meeting across 16 meetings to the 2Y tenor."
    assert "14 on the published calendar, 2 assumed at 8 a year" in ladder.summary
    assert "not a futures- or OIS-implied meeting curve" in (ladder.transformation_note or "")


def test_policy_decisions_collapse_two_day_ecb_meetings():
    as_of = datetime(2026, 10, 1, 0, 0, 0)
    decisions = MacroService._policy_decisions(
        [
            _policy_event("ecb:day-1:2026-10-28", datetime(2026, 10, 28), "Monetary policy meeting (Day 1)", region="EU"),
            _policy_event("ecb:day-2:2026-10-29", datetime(2026, 10, 29, 12, 15), "Monetary policy meeting (Day 2)", region="EU"),
            _policy_event("ecb:day-1:2026-12-16", datetime(2026, 12, 16), "Monetary policy meeting (Day 1)", region="EU"),
            _policy_event("ecb:day-2:2026-12-17", datetime(2026, 12, 17, 13, 15), "Monetary policy meeting (Day 2)", region="EU"),
            _policy_event("ecb:past:2026-09-10", datetime(2026, 9, 10), "Monetary policy meeting", region="EU"),
        ],
        as_of=as_of,
    )

    assert [decision.event_id for decision in decisions] == ["ecb:day-2:2026-10-29", "ecb:day-2:2026-12-17"]


def test_policy_decisions_do_not_chain_nearby_dates_into_one_meeting():
    as_of = datetime(2026, 12, 1, 0, 0, 0)
    decisions = MacroService._policy_decisions(
        [
            _policy_event("a", datetime(2026, 12, 9, 19)),
            _policy_event("b", datetime(2026, 12, 10, 19)),
            _policy_event("c", datetime(2026, 12, 12, 19)),
            _policy_event("d", datetime(2026, 12, 13, 19)),
        ],
        as_of=as_of,
    )

    # "b" es el segundo día de la reunión de "a"; "c" queda a tres días de "a" y abre otra.
    assert [decision.event_id for decision in decisions] == ["b", "d"]


def test_meeting_ladder_is_withheld_without_a_meeting_inside_the_tenor(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)
    service = _build_macro_service()
    histories = service._load_histories(["eu-policy-rate", "eu-3m-rate"], timeframe="3M", force_refresh=False)

    ladder = service._build_policy_meeting_path(
        histories=histories,
        calendar=[_policy_event("ecb:2026-07-20", NOW + timedelta(days=120), region="EU")],
        as_of=NOW,
        timeframe="3M",
        policy_id="eu-policy-rate",
        front_id="eu-3m-rate",
        policy_label="ECB policy proxy",
        front_label="3M rate proxy",
        alignment_label=None,
    )

    assert ladder is not None
    assert ladder.meetings == []
    assert ladder.metrics == []
    assert ladder.headline.startswith("Meeting ladder withheld: no policy meeting falls inside the 3M tenor")


def test_meeting_ladder_is_withheld_when_meetings_sit_at_the_end_of_the_tenor(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)
    service = _build_macro_service()
    histories = service._load_histories(["eu-policy-rate", "eu-3m-rate"], timeframe="3M", force_refresh=False)

    # Una sola reunión en el día 85 de un plazo de 91: pesa 0.07 en la media y el movimiento
    # por reunión saldría unas 15 veces mayor que la diferencia observada.
    ladder = service._build_policy_meeting_path(
        histories=histories,
        calendar=[
            _policy_event("ecb:near-end", NOW + timedelta(days=85), region="EU"),
            _policy_event("ecb:after", NOW + timedelta(days=130), region="EU"),
        ],
        as_of=NOW,
        timeframe="3M",
        policy_id="eu-policy-rate",
        front_id="eu-3m-rate",
        policy_label="ECB policy proxy",
        front_label="3M rate proxy",
        alignment_label=None,
    )

    assert ladder is not None
    assert ladder.meetings == []
    assert "fall too close to its end" in ladder.headline


def test_macro_service_snapshot_normalizes_aware_prediction_market_timestamps(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)

    service = _build_macro_service()
    histories = service._load_histories(service._snapshot_series_ids("US", "policy"), timeframe="3M", force_refresh=False)
    events = service.get_events(region="US", force_refresh=False)
    linked_markets = [
        MacroLinkedPredictionMarket(
            market_id="kalshi:fed-cut",
            venue="kalshi",
            title="Will the Fed cut rates by September?",
            status="open",
            category="Economy",
            end_time=datetime(2026, 9, 30, 0, 0, 0),
            current_probability=0.58,
            probability_label="58%",
            recent_price_change=-0.02,
            change_display="-2.0 pts",
            research_score=88.0,
            macro_stance="policy-easier",
            macro_alignment="aligned",
            macro_alignment_summary="Fixture market aligned with the policy path proxy.",
            source_provider="kalshi",
            retrieved_at=datetime(2026, 3, 20, 12, 30, 0, tzinfo=timezone.utc),
            origin="test.prediction_market",
            transformation_note="Aware-timestamp fixture.",
        )
    ]

    rates_policy = service._build_rates_policy(
        region="US",
        histories=histories,
        comparison_histories={},
        comparison_region=None,
        events=events,
        linked_markets=linked_markets,
        timeframe="3M",
        force_refresh=False,
    )

    assert rates_policy.retrieved_at == datetime(2026, 3, 20, 12, 30, 0)
    assert rates_policy.expectation_metrics
    assert rates_policy.expectation_metrics[0].retrieved_at == datetime(2026, 3, 20, 12, 30, 0)


def test_macro_service_uses_frequency_aware_yoy_lag_for_quarterly_series(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)

    service = _build_macro_service()
    history = service.get_series_history("us-real-gdp-yoy", timeframe="1Y")
    raw_gdp_points = _build_series_map()["GDPC1"]

    assert history is not None
    expected_latest_yoy = ((raw_gdp_points[-1].value / raw_gdp_points[-5].value) - 1.0) * 100.0
    assert history.points
    assert history.points[-1].value == expected_latest_yoy


def test_macro_service_supports_snapshot_fx_chart_series(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)

    service = _build_macro_service()
    history = service.get_series_history("fx-eurusd", region="US", timeframe="6M")

    assert history is not None
    assert history.series_id == "fx-eurusd"
    assert history.title == "EUR/USD"
    assert history.source_provider == "ibkr"
    assert history.origin == "ibkr.fx_history:EURUSD"
    assert history.transformation_note is not None
    assert history.points
    assert history.points[-1].value == 1.08


def test_macro_service_supports_inverse_snapshot_fx_chart_series(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)

    service = _build_macro_service()
    history = service.get_series_history("fx-usdeur", region="US", timeframe="6M")

    assert history is not None
    assert history.series_id == "fx-usdeur"
    assert history.title == "USD/EUR"
    assert history.source_provider == "ibkr"
    assert history.points
    assert history.points[-1].value == 0.93


def test_eu_eurusd_series_is_inverted_to_match_its_eur_usd_title(monkeypatch):
    """GUA-20261021-5: CCUSMA02EZM618N cotiza EUR por USD; sin invertir mostraba 0.852 como "EUR/USD"."""

    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)

    service = _build_macro_service()
    history = service.get_series_history("eu-eurusd", region="EU", timeframe="1Y")

    assert history is not None
    assert history.title.startswith("EUR/USD")
    assert abs(history.points[-1].value - 1 / 0.85) < 1e-12
    assert history.points[0].value > 1.0
    assert "inverts" in (history.transformation_note or "")
    assert all(point.transformation_note == history.transformation_note for point in history.points)


def test_macro_service_supports_eu_region_and_us_comparison(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)

    service = _build_macro_service()
    snapshot = service.get_snapshot(MacroSnapshotRequest(region="EU", timeframe="1Y", theme="policy", comparison_region="US"))

    assert snapshot.region == "EU"
    assert snapshot.comparison_region == "US"
    assert snapshot.available_regions == ["US", "EU", "Global"]
    assert any("Comparison lens active" in warning for warning in snapshot.warnings)
    assert snapshot.rates_policy is not None
    assert snapshot.rates_policy.comparison_region == "US"
    assert snapshot.rates_policy.policy_metrics
    assert snapshot.rates_policy.policy_metrics[0].comparison_region == "US"
    assert snapshot.rates_policy.policy_metrics[0].comparison_display_value is not None
    assert snapshot.cross_asset
    assert any(row.comparison_region == "US" for row in snapshot.cross_asset)
    assert snapshot.cross_asset[0].linked_markets is not None


def test_macro_service_snapshot_trade_partners_show_no_placeholder_values_without_sources(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)

    service = _build_macro_service()

    us_snapshot = service.get_snapshot(MacroSnapshotRequest(region="US", timeframe="3M", theme="all"))
    eu_snapshot = service.get_snapshot(MacroSnapshotRequest(region="EU", timeframe="3M", theme="all"))

    # Antes había filas fijas (EU 420/610…) presentadas como datos; sin fuentes no hay valores.
    for snapshot, region in ((us_snapshot, "US"), (eu_snapshot, "EU")):
        assert snapshot.trade_partners is not None
        assert snapshot.trade_partners.region == region
        assert snapshot.trade_partners.partners == []
        assert "no trade values are shown" in snapshot.trade_partners.caveats[0]


def test_macro_service_snapshot_delegates_trade_partners_to_the_imts_service(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)
    calls: list[tuple[str, bool]] = []
    summary = MacroTradePartnerSummary(
        region="EU",
        headline="European Union goods trade partners",
        summary="IMF IMTS rows",
        partners=[],
        source_provider="imf",
        origin="macro_trade_partners.eu",
    )

    class FakeTradeService:
        def build_summary(self, region, *, force_refresh=False):
            calls.append((region, force_refresh))
            return summary

    service = _build_macro_service()
    service.trade_partner_service = FakeTradeService()

    snapshot = service.get_snapshot(MacroSnapshotRequest(region="EU", timeframe="3M", theme="all", force_refresh=True))

    assert calls == [("EU", True)]
    assert snapshot.trade_partners is summary


def test_macro_service_snapshot_country_compare_shows_no_placeholder_values_without_sources(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)

    service = _build_macro_service()

    snapshot = service.get_snapshot(MacroSnapshotRequest(region="EU", timeframe="1Y", theme="growth", comparison_region="US"))

    # Antes había cifras fijas presentadas como datos; sin fuentes oficiales no hay valores.
    assert snapshot.country_compare is not None
    assert snapshot.country_compare.base_region == "EU"
    assert snapshot.country_compare.comparison_region == "US"
    assert snapshot.country_compare.rows == []
    assert any("no comparison values" in caveat for caveat in snapshot.country_compare.caveats)
    assert snapshot.country_compare.transformation_note is not None


def test_macro_service_snapshot_delegates_country_compare_to_the_official_service(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)
    calls: list[dict] = []

    class _FakeCountryCompareService:
        def build_pair_summary(self, **kwargs):
            calls.append(kwargs)
            return MacroCountryCompareSummary(
                base_region=kwargs["base_region"],
                comparison_region=kwargs["comparison_region"],
                headline="Euro area versus United States",
                summary="fake",
                rows=[],
                source_provider="official",
                origin="fake",
            )

    service = _build_macro_service()
    service.country_compare_service = _FakeCountryCompareService()

    snapshot = service.get_snapshot(
        MacroSnapshotRequest(region="EU", timeframe="1Y", theme="growth", comparison_region="US", force_refresh=True)
    )

    assert calls == [{"base_region": "EU", "comparison_region": "US", "force_refresh": True}]
    assert snapshot.country_compare.headline == "Euro area versus United States"


def test_macro_api_routes_expose_snapshot_history_divergences_and_events(tmp_path, monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)

    runtime = build_runtime(
        mock_mode=True,
        cache_dir=tmp_path / "cache",
        history_dir=tmp_path / "data",
        sample_data_dir="sample_data",
    )
    runtime.macro_service = _build_macro_service()
    client = TestClient(create_app(runtime))
    try:
        snapshot_response = client.post(
            "/macro/snapshot",
            json={"region": "Global", "timeframe": "6M", "theme": "inflation", "comparison_region": "US"},
        )
        history_response = client.get("/macro/series/us-cpi-yoy/history", params={"region": "US", "timeframe": "1Y"})
        fx_history_response = client.get("/macro/series/fx-eurusd/history", params={"region": "US", "timeframe": "6M"})
        divergence_response = client.post("/macro/divergences", json={"region": "US", "timeframe": "3M", "theme": "all"})
        events_response = client.get("/macro/events", params={"region": "Global"})
        missing_response = client.get("/macro/series/unknown-series/history")

        assert snapshot_response.status_code == 200
        snapshot_payload = snapshot_response.json()
        assert snapshot_payload["region"] == "Global"
        assert snapshot_payload["comparison_region"] is None
        assert any("light comparative lens" in warning for warning in snapshot_payload["warnings"])
        assert any("ignored" in warning for warning in snapshot_payload["warnings"])
        assert snapshot_payload["rates_policy"]["curve_nodes"][0]["transformation_note"] is not None
        assert snapshot_payload["snapshot_cards"][0]["source_provider"]
        assert snapshot_payload["snapshot_cards"][0]["linked_markets"]
        assert snapshot_payload["rates_policy"]["path_headline"] is not None
        assert snapshot_payload["rates_policy"]["path_metrics"]
        assert snapshot_payload["rates_policy"]["expectation_metrics"]
        assert snapshot_payload["rates_policy"]["expectation_summary"] is not None
        assert snapshot_payload["rates_policy"]["expectation_caveat"] is not None
        assert snapshot_payload["rates_policy"]["meeting_path"] is not None
        assert snapshot_payload["rates_policy"]["meeting_path"]["meetings"]
        assert snapshot_payload["focus_items"]
        inflation_cross_asset = next(row for row in snapshot_payload["cross_asset"] if row["theme"] == "inflation")
        assert inflation_cross_asset["primary_driver"] is not None
        assert inflation_cross_asset["counter_signal"] is not None
        assert inflation_cross_asset["coherence"] is not None
        assert snapshot_payload["rates_policy"]["linked_markets"]
        assert snapshot_payload["rates_policy"]["linked_markets"][0]["macro_stance"] is not None
        assert snapshot_payload["top_divergences"][0]["primary_driver"] is not None
        assert snapshot_payload["top_divergences"][0]["coherence"] is not None
        assert snapshot_payload["top_divergences"][0]["research_focus"] is not None
        assert snapshot_payload["event_studies"]
        assert snapshot_payload["event_studies"][0]["primary_reaction"] is not None
        assert snapshot_payload["event_studies"][0]["window_start_label"] is not None
        assert snapshot_payload["event_studies"][0]["coherence"] is not None

        assert history_response.status_code == 200
        history_payload = history_response.json()
        assert history_payload["series_id"] == "us-cpi-yoy"
        assert history_payload["transformation_note"] is not None
        assert history_payload["points"][0]["transformation_note"] is not None

        assert fx_history_response.status_code == 200
        fx_history_payload = fx_history_response.json()
        assert fx_history_payload["series_id"] == "fx-eurusd"
        assert fx_history_payload["source_provider"] == "ibkr"
        assert fx_history_payload["points"]

        assert divergence_response.status_code == 200
        divergence_payload = divergence_response.json()
        assert divergence_payload["divergences"][0]["theme"] == "inflation"
        assert divergence_payload["divergences"][0]["transformation_note"] is not None
        assert divergence_payload["divergences"][0]["counter_signal"] is not None

        assert events_response.status_code == 200
        events_payload = events_response.json()
        assert events_payload["region"] == "Global"
        assert events_payload["events"][0]["region"] == "Global"
        assert events_payload["events"][0]["transformation_note"] is not None

        assert missing_response.status_code == 404
    finally:
        runtime.shutdown()


@dataclass
class _FakeFredMacroAdapter:
    series_map: dict[str, list[MacroSeriesPoint]]

    def get_series(
        self,
        provider_series_id: str,
        *,
        start: datetime,
        end: datetime,
        ttl: timedelta,
        force_refresh: bool = False,
    ) -> tuple[list[MacroSeriesPoint], datetime]:
        rows = [
            point
            for point in self.series_map[provider_series_id]
            if start <= point.timestamp <= end
        ]
        return rows, FRED_RETRIEVED_AT


class _PartiallyFailingFredMacroAdapter:
    def __init__(
        self,
        series_map: dict[str, list[MacroSeriesPoint]],
        *,
        failing_provider_series_ids: set[str],
        api_key: str | None,
        error_message: str = "provider unavailable",
    ) -> None:
        self._delegate = _FakeFredMacroAdapter(series_map)
        self.failing_provider_series_ids = set(failing_provider_series_ids)
        self.error_message = error_message
        self.client = SimpleNamespace(api_key=api_key)

    def get_series(
        self,
        provider_series_id: str,
        *,
        start: datetime,
        end: datetime,
        ttl: timedelta,
        force_refresh: bool = False,
    ) -> tuple[list[MacroSeriesPoint], datetime]:
        if provider_series_id in self.failing_provider_series_ids:
            raise RuntimeError(self.error_message)
        return self._delegate.get_series(
            provider_series_id,
            start=start,
            end=end,
            ttl=ttl,
            force_refresh=force_refresh,
        )


@dataclass
class _FakeTreasuryCurveAdapter:
    def get_curve_history(
        self,
        curve_kind: str,
        *,
        years: list[int],
        ttl: timedelta,
        force_refresh: bool = False,
    ) -> tuple[dict[datetime, dict[str, float]], datetime]:
        return {
            NOW - timedelta(days=8): {"3M": 4.95, "2Y": 4.48, "5Y": 4.22, "10Y": 4.15, "30Y": 4.35},
            NOW - timedelta(days=1): {"3M": 4.72, "2Y": 4.12, "5Y": 3.98, "10Y": 3.92, "30Y": 4.11},
        }, TREASURY_RETRIEVED_AT


@dataclass
class _FakeEventsAdapter:
    def list_events(
        self,
        *,
        region: str,
        as_of: datetime,
        force_refresh: bool = False,
        limit: int = 8,
    ) -> list[MacroEventRecord]:
        rows = [
            MacroEventRecord(
                event_id="bls:employment_situation:2026-04-03",
                title="Employment Situation",
                category="growth",
                region="US",
                scheduled_at=datetime(2026, 4, 3, 0, 0, 0),
                relative_label="March 2026",
                importance="medium",
                source_provider="bls",
                retrieved_at=EVENTS_RETRIEVED_AT,
                origin="macro.events.bls_schedule",
            ),
            MacroEventRecord(
                event_id="fomc:2026-04-29",
                title="FOMC Meeting (April 29-30)",
                category="policy",
                region="US",
                scheduled_at=datetime(2026, 4, 29, 0, 0, 0),
                relative_label=None,
                importance="high",
                source_provider="federalreserve",
                retrieved_at=EVENTS_RETRIEVED_AT,
                origin="macro.events.fomc_calendar",
            ),
            MacroEventRecord(
                event_id="fomc:2026-06-17",
                title="FOMC Meeting (June 17-18)",
                category="policy",
                region="US",
                scheduled_at=datetime(2026, 6, 17, 0, 0, 0),
                relative_label=None,
                importance="high",
                source_provider="federalreserve",
                retrieved_at=EVENTS_RETRIEVED_AT,
                origin="macro.events.fomc_calendar",
            ),
            MacroEventRecord(
                event_id="fomc:2026-07-29",
                title="FOMC Meeting (July 29-30)",
                category="policy",
                region="US",
                scheduled_at=datetime(2026, 7, 29, 0, 0, 0),
                relative_label=None,
                importance="high",
                source_provider="federalreserve",
                retrieved_at=EVENTS_RETRIEVED_AT,
                origin="macro.events.fomc_calendar",
            ),
            MacroEventRecord(
                event_id="bls:cpi_release:2026-05-12",
                title="CPI Release",
                category="inflation",
                region="US",
                scheduled_at=datetime(2026, 5, 12, 0, 0, 0),
                relative_label="April 2026",
                importance="medium",
                source_provider="bls",
                retrieved_at=EVENTS_RETRIEVED_AT,
                origin="macro.events.bls_schedule",
            ),
        ]
        filtered = [row for row in rows if row.scheduled_at >= as_of]
        if region == "Global":
            return [
                MacroEventRecord(
                    **{
                        **row.__dict__,
                        "region": "Global",
                        "transformation_note": "Global mode reuses the US macro calendar in V1 because US releases remain the highest-signal cross-asset catalysts.",
                    }
                )
                for row in filtered[:limit]
            ]
        return filtered[:limit]


@dataclass
class _FakeFXMacroAdapter:
    series_map: dict[tuple[str, str], list[MacroSeriesPoint]]

    def get_series(
        self,
        base_currency: str,
        quote_currency: str,
        *,
        start: datetime,
        end: datetime,
        force_refresh: bool = False,
    ) -> tuple[list[MacroSeriesPoint], datetime]:
        del force_refresh
        rows = [
            point
            for point in self.series_map[(base_currency, quote_currency)]
            if start <= point.timestamp <= end
        ]
        return rows, FX_RETRIEVED_AT


class _PartiallyFailingFXMacroAdapter:
    def __init__(
        self,
        series_map: dict[tuple[str, str], list[MacroSeriesPoint]],
        *,
        failing_pairs: set[tuple[str, str]],
    ) -> None:
        self._delegate = _FakeFXMacroAdapter(series_map)
        self.failing_pairs = set(failing_pairs)

    def get_series(
        self,
        base_currency: str,
        quote_currency: str,
        *,
        start: datetime,
        end: datetime,
        force_refresh: bool = False,
    ) -> tuple[list[MacroSeriesPoint], datetime]:
        if (base_currency, quote_currency) in self.failing_pairs:
            raise RuntimeError("IBKR FX unavailable")
        return self._delegate.get_series(
            base_currency,
            quote_currency,
            start=start,
            end=end,
            force_refresh=force_refresh,
        )


@dataclass
class _FakePredictionMarketService:
    def screener(self, request) -> PredictionMarketScreenerResult:
        query = str(request.query).lower()
        if "inflation" in query or "cpi" in query:
            market = _prediction_market_record(
                market_id="polymarket:inflation-above",
                title="Will CPI print above 3% in June?",
                probability=0.62,
                recent_change=0.04,
            )
        elif "fed" in query or "ecb" in query or "rates" in query:
            market = _prediction_market_record(
                market_id="kalshi:fed-cut",
                title="Will the Fed cut rates by September?",
                probability=0.58,
                recent_change=-0.02,
            )
        elif "recession" in query:
            market = _prediction_market_record(
                market_id="polymarket:recession",
                title="Will the US enter recession in 2026?",
                probability=0.37,
                recent_change=0.03,
            )
        else:
            market = _prediction_market_record(
                market_id="polymarket:soft-landing",
                title="Will the US avoid recession in 2026?",
                probability=0.64,
                recent_change=0.01,
            )
        return PredictionMarketScreenerResult(markets=[market], venues=[], warnings=[])


def _build_macro_service(dbnomics_adapter=None, census_trade_adapter=None) -> MacroService:
    return MacroService(
        fred_adapter=_FakeFredMacroAdapter(_build_series_map()),
        treasury_adapter=_FakeTreasuryCurveAdapter(),
        events_adapter=_FakeEventsAdapter(),
        fx_adapter=_FakeFXMacroAdapter(_build_fx_series_map()),
        dbnomics_adapter=dbnomics_adapter,
        census_trade_adapter=census_trade_adapter,
        prediction_market_service=_FakePredictionMarketService(),
    )


def _build_series_map() -> dict[str, list[MacroSeriesPoint]]:
    return {
        "DFF": _daily_points([400, 140, 60, 30, 0], [5.10, 4.75, 4.82, 4.70, 4.50], provider_series_id="DFF"),
        "DGS2": _daily_points([400, 140, 60, 30, 0], [5.20, 4.90, 4.95, 4.70, 4.35], provider_series_id="DGS2"),
        "DGS10": _daily_points([400, 140, 60, 30, 0], [4.95, 4.60, 4.58, 4.45, 4.20], provider_series_id="DGS10"),
        "DGS30": _daily_points([400, 140, 60, 30, 0], [4.98, 4.70, 4.68, 4.55, 4.35], provider_series_id="DGS30"),
        "DFII10": _daily_points([400, 140, 60, 30, 0], [2.35, 2.20, 2.18, 2.05, 1.85], provider_series_id="DFII10"),
        "T5YIE": _daily_points([400, 140, 60, 30, 0], [2.55, 2.10, 2.18, 2.24, 2.45], provider_series_id="T5YIE"),
        "T10YIE": _daily_points([400, 140, 60, 30, 0], [2.60, 2.20, 2.28, 2.32, 2.50], provider_series_id="T10YIE"),
        "UNRATE": _daily_points([150, 60, 0], [4.20, 4.15, 4.10], provider_series_id="UNRATE"),
        "DTWEXBGS": _daily_points([400, 140, 60, 30, 0], [114.0, 118.0, 119.5, 121.0, 124.0], provider_series_id="DTWEXBGS"),
        "BAMLH0A0HYM2": _daily_points([400, 140, 60, 30, 0], [3.20, 3.70, 3.75, 3.90, 4.40], provider_series_id="BAMLH0A0HYM2"),
        "CPIAUCSL": _periodic_points(18, step_days=30, start_value=100.0, increment=1.0, provider_series_id="CPIAUCSL"),
        "CPILFESL": _periodic_points(18, step_days=30, start_value=101.0, increment=0.8, provider_series_id="CPILFESL"),
        "GDPC1": _periodic_points(18, step_days=90, start_value=19_000.0, increment=120.0, provider_series_id="GDPC1"),
        "PAYEMS": _periodic_points(18, step_days=30, start_value=150.0, increment=0.7, provider_series_id="PAYEMS"),
        "IRSTCI01EZM156N": _daily_points([420, 180, 90, 30, 0], [4.50, 4.00, 3.75, 3.25, 2.75], provider_series_id="IRSTCI01EZM156N"),
        "IR3TIB01EZM156N": _daily_points([420, 180, 90, 30, 0], [4.10, 3.70, 3.55, 3.10, 2.65], provider_series_id="IR3TIB01EZM156N"),
        "IRLTLT01EZM156N": _daily_points([420, 180, 90, 30, 0], [3.25, 3.00, 2.92, 2.74, 2.48], provider_series_id="IRLTLT01EZM156N"),
        "LRHUTTTTEZM156S": _daily_points([420, 180, 90, 30, 0], [6.80, 6.65, 6.55, 6.45, 6.30], provider_series_id="LRHUTTTTEZM156S"),
        "CCUSMA02EZM618N": _daily_points([420, 180, 90, 30, 0], [0.94, 0.91, 0.90, 0.87, 0.85], provider_series_id="CCUSMA02EZM618N"),
        "CP0000EZ19M086NEST": _periodic_points(18, step_days=30, start_value=112.0, increment=0.55, provider_series_id="CP0000EZ19M086NEST"),
        "EA19PRINTO01GYSAM": _daily_points([420, 180, 90, 30, 0], [-1.8, -0.9, -0.4, 0.6, 1.4], provider_series_id="EA19PRINTO01GYSAM"),
    }


def _build_fx_series_map() -> dict[tuple[str, str], list[MacroSeriesPoint]]:
    return {
        ("EUR", "USD"): _fx_points([220, 120, 60, 20, 0], [1.05, 1.07, 1.09, 1.06, 1.08], pair_code="EURUSD"),
        ("GBP", "USD"): _fx_points([220, 120, 60, 20, 0], [1.24, 1.26, 1.28, 1.27, 1.29], pair_code="GBPUSD"),
        ("EUR", "GBP"): _fx_points([220, 120, 60, 20, 0], [0.85, 0.85, 0.85, 0.83, 0.84], pair_code="EURGBP"),
        ("EUR", "CHF"): _fx_points([220, 120, 60, 20, 0], [0.96, 0.97, 0.98, 0.97, 0.98], pair_code="EURCHF"),
        ("USD", "JPY"): _fx_points([220, 120, 60, 20, 0], [147.0, 149.0, 151.5, 149.8, 150.6], pair_code="USDJPY"),
        ("USD", "CHF"): _fx_points([220, 120, 60, 20, 0], [0.88, 0.89, 0.90, 0.89, 0.91], pair_code="USDCHF"),
        ("USD", "CNH"): _fx_points([220, 120, 60, 20, 0], [7.16, 7.18, 7.22, 7.19, 7.21], pair_code="USDCNH"),
        ("USD", "CAD"): _fx_points([220, 120, 60, 20, 0], [1.34, 1.35, 1.36, 1.37, 1.36], pair_code="USDCAD"),
        ("AUD", "USD"): _fx_points([220, 120, 60, 20, 0], [0.64, 0.66, 0.67, 0.65, 0.66], pair_code="AUDUSD"),
        ("NZD", "USD"): _fx_points([220, 120, 60, 20, 0], [0.58, 0.60, 0.61, 0.60, 0.62], pair_code="NZDUSD"),
        ("USD", "EUR"): _fx_points([220, 120, 60, 20, 0], [0.95, 0.93, 0.92, 0.94, 0.93], pair_code="USDEUR"),
        ("USD", "GBP"): _fx_points([220, 120, 60, 20, 0], [0.81, 0.79, 0.78, 0.79, 0.78], pair_code="USDGBP"),
        ("JPY", "USD"): _fx_points([220, 120, 60, 20, 0], [0.0068, 0.0067, 0.0066, 0.0067, 0.0066], pair_code="JPYUSD"),
        ("CHF", "USD"): _fx_points([220, 120, 60, 20, 0], [1.14, 1.12, 1.11, 1.12, 1.10], pair_code="CHFUSD"),
        ("CAD", "USD"): _fx_points([220, 120, 60, 20, 0], [0.75, 0.74, 0.74, 0.73, 0.74], pair_code="CADUSD"),
        ("USD", "AUD"): _fx_points([220, 120, 60, 20, 0], [1.56, 1.52, 1.49, 1.54, 1.52], pair_code="USDAUD"),
    }


def _prediction_market_record(*, market_id: str, title: str, probability: float, recent_change: float) -> PredictionMarketRecord:
    venue, provider_market_id = market_id.split(":", 1)
    return PredictionMarketRecord(
        market_id=market_id,
        venue=venue,
        title=title,
        subtitle=None,
        description=None,
        status="open",
        category="Economy",
        event_id=None,
        event_title=None,
        series_id=None,
        series_title=None,
        provider_market_id=provider_market_id,
        provider_condition_id=None,
        provider_event_id=None,
        provider_series_id=None,
        slug=None,
        end_time=datetime(2026, 6, 30, 0, 0, 0),
        open_time=datetime(2026, 3, 1, 0, 0, 0),
        close_time=None,
        current_probability=probability,
        probability_label=f"{probability * 100:.0f}%",
        volume=25_000.0,
        volume_24h=7_500.0,
        liquidity=50_000.0,
        open_interest=12_000.0,
        best_bid=probability - 0.01,
        best_ask=probability + 0.01,
        spread=0.02,
        recent_price_change=recent_change,
        resolved_probability=None,
        resolution_outcome=None,
        image_url=None,
        resolution_source=None,
        outcomes=[],
        tags=["Economy", "Macro"],
        freshness=None,
        research_score=88.0,
        research_rationale="Test fixture",
        source_provider=venue,
        retrieved_at=FRED_RETRIEVED_AT,
        origin="test.prediction_market",
        transformation_note="Fixture market for macro linkage tests.",
    )


def _daily_points(ages: list[int], values: list[float], *, provider_series_id: str) -> list[MacroSeriesPoint]:
    return [
        MacroSeriesPoint(
            timestamp=NOW - timedelta(days=age),
            value=value,
            source_provider="fred",
            retrieved_at=FRED_RETRIEVED_AT,
            origin=f"fred.series.observations:{provider_series_id}",
        )
        for age, value in sorted(zip(ages, values), reverse=True)
    ]


def _periodic_points(
    periods: int,
    *,
    step_days: int,
    start_value: float,
    increment: float,
    provider_series_id: str,
) -> list[MacroSeriesPoint]:
    rows: list[MacroSeriesPoint] = []
    for index in range(periods):
        remaining = periods - index - 1
        rows.append(
            MacroSeriesPoint(
                timestamp=NOW - timedelta(days=remaining * step_days),
                value=start_value + (index * increment),
                source_provider="fred",
                retrieved_at=FRED_RETRIEVED_AT,
                origin=f"fred.series.observations:{provider_series_id}",
            )
        )
    return rows


def _fx_points(ages: list[int], values: list[float], *, pair_code: str) -> list[MacroSeriesPoint]:
    return [
        MacroSeriesPoint(
            timestamp=NOW - timedelta(days=age),
            value=value,
            source_provider="ibkr",
            retrieved_at=FX_RETRIEVED_AT,
            origin=f"ibkr.fx_history:{pair_code}",
        )
        for age, value in sorted(zip(ages, values), reverse=True)
    ]


def test_linked_policy_contracts_skip_resolved_and_expired_markets(monkeypatch):
    # Live audit 2026-11-05 (GUA-20261105-2): resolved December 2025 FOMC cut
    # markets drove Macro's "Easier" read against a 78% December 2026 hike.
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)
    resolved = replace(
        _prediction_market_record(market_id="polymarket:705689", title="Will the December 2025 FOMC decision result in a 25bp cut?", probability=1.0, recent_change=0.27),
        status="resolved",
        end_time=datetime(2025, 12, 12, 0, 0, 0),
    )
    expired = replace(
        _prediction_market_record(market_id="polymarket:expired-open", title="Will the Fed cut rates in January?", probability=0.2, recent_change=0.0),
        end_time=NOW - timedelta(days=1),
    )
    live = _prediction_market_record(market_id="polymarket:december-hike", title="Will the Fed increase interest rates by 25 bps after the December meeting?", probability=0.78, recent_change=0.03)

    class _MixedPredictionMarketService:
        def screener(self, request) -> PredictionMarketScreenerResult:
            return PredictionMarketScreenerResult(markets=[resolved, expired, live], venues=[], warnings=[])

    service = MacroService(
        fred_adapter=_FakeFredMacroAdapter(_build_series_map()),
        treasury_adapter=_FakeTreasuryCurveAdapter(),
        events_adapter=_FakeEventsAdapter(),
        fx_adapter=_FakeFXMacroAdapter(_build_fx_series_map()),
        prediction_market_service=_MixedPredictionMarketService(),
    )

    snapshot = service.get_snapshot(MacroSnapshotRequest(region="US", timeframe="3M", theme="all"))

    assert snapshot.rates_policy is not None
    assert [row.market_id for row in snapshot.rates_policy.linked_markets] == ["polymarket:december-hike"]
    # "increase interest rates by 25 bps" is a tighter outcome, not a neutral one.
    assert snapshot.rates_policy.linked_markets[0].macro_stance == "policy-tighter"


# --- FX de IBKR vacío (2026-11-27): la serie se omite con aviso, no en silencio ---


class _EmptyFXMacroAdapter:
    """Como IBKRMacroFXAdapter sin TWS: devuelve una lista vacía y no lanza."""

    def get_series(self, display_base_currency, display_quote_currency, *, start, end, force_refresh=False):
        return [], NOW


def test_empty_ibkr_fx_series_is_skipped_with_a_warning(monkeypatch):
    monkeypatch.setattr("src.application.macro_service.now_utc", lambda: NOW)
    service = MacroService(
        fred_adapter=_FakeFredMacroAdapter(_build_series_map()),
        treasury_adapter=_FakeTreasuryCurveAdapter(),
        events_adapter=_FakeEventsAdapter(),
        fx_adapter=_EmptyFXMacroAdapter(),
        prediction_market_service=_FakePredictionMarketService(),
    )

    history, warnings = service.get_series_history_result("fx-eurusd", timeframe="6M")

    assert history is None
    assert len(warnings) == 1
    assert "EUR/USD could not be loaded from IBKR" in warnings[0]
