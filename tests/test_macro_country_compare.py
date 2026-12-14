"""Country Compare V2: adaptadores oficiales (FMI, OCDE, BIS, Eurostat), matriz y API.

Todas las respuestas son fixtures servidos por un fetcher inyectado: la suite no toca la red.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from urllib.error import HTTPError, URLError

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.application.macro_country_compare import (
    COUNTRY_BY_ID,
    CountryCompareRequest,
    CountryCompareService,
)
from src.application.runtime import build_runtime
from src.services.cache import CacheService
from src.services.country_macro_adapters import (
    OECD_CPI_YOY,
    BISPolicyRateAdapter,
    EurostatHicpAdapter,
    IMFWeoAdapter,
    OECDSdmxAdapter,
    OfficialSourceNoData,
    parse_eurostat_jsonstat,
    parse_oecd_csv,
    parse_period_end,
    weo_observation_status,
)


NOW = datetime(2026, 12, 14, 12, 0, 0)
VINTAGE = "World Economic Outlook (October 2026)"


# ── Fixtures de respuesta ────────────────────────────────────────────────────

IMF_VALUES = {
    "NGDP_RPCH": {"USA": (2.8, 2.3, 2.1), "EURO": (0.9, 1.2, 1.1), "DEU": (-0.2, 0.2, 0.9), "FRA": (1.1, 0.9, 1.0),
                  "GBR": (1.1, 1.2, 1.3), "JPN": (0.1, 1.2, 0.6), "CHN": (5.0, 5.0, 4.4), "WEOWORLD": (3.3, 3.5, 3.2)},
    "PCPIPCH": {"USA": (3.0, 2.7, 2.5), "EURO": (2.4, 2.1, 2.0), "DEU": (2.5, 2.3, 2.0), "FRA": (2.3, 0.9, 1.5),
                "GBR": (2.5, 3.4, 2.6), "JPN": (2.7, 3.2, 2.0), "CHN": (0.2, 0.0, 0.8), "WEOWORLD": (5.8, 4.1, 3.6)},
    "LUR": {"USA": (4.0, 4.3, 4.4), "EURO": (6.4, 6.3, 6.3), "DEU": (3.4, 3.8, 3.7), "FRA": (7.4, 7.7, 7.6),
            "GBR": (4.3, 4.9, 5.0), "JPN": (2.5, 2.5, 2.5), "CHN": (5.1, 5.1, 5.1)},
    "BCA_NGDPD": {"USA": (-3.9, -3.8, -3.6), "EURO": (2.0, 1.7, 1.8), "DEU": (5.7, 4.5, 4.7), "FRA": (0.4, -0.4, -0.2),
                  "GBR": (-2.7, -3.0, -2.9), "JPN": (4.8, 4.9, 4.5), "CHN": (2.2, 3.7, 3.0), "WEOWORLD": (0.4, 0.5, 0.5)},
    "GGXCNL_NGDP": {"USA": (-7.3, -7.1, -7.0), "EURO": (-3.1, -3.0, -2.9), "DEU": (-2.8, -2.9, -3.1), "FRA": (-5.8, -5.1, -4.9),
                    "GBR": (-5.7, -5.3, -4.6), "JPN": (-2.5, -0.7, -1.5), "CHN": (-7.3, -7.9, -8.1)},
    "GGXWDG_NGDP": {"USA": (121.0, 124.4, 126.0), "EURO": (88.0, 87.3, 88.0), "DEU": (62.5, 62.7, 64.0), "FRA": (113.0, 115.5, 117.0),
                    "GBR": (101.0, 102.1, 103.0), "JPN": (236.0, 204.8, 200.0), "CHN": (88.0, 98.6, 105.0), "WEOWORLD": (93.0, 94.0, 95.0)},
}


def _imf_values_payload(code: str) -> str:
    rows = {
        area: {"2024": values[0], "2025": values[1], "2026": values[2]}
        for area, values in IMF_VALUES[code].items()
    }
    return json.dumps({"values": {code: rows}, "api": {"version": "1"}})


def _imf_indicators_payload() -> str:
    return json.dumps(
        {
            "indicators": {
                code: {"label": f"Label {code}", "unit": "Percent", "source": VINTAGE, "dataset": "WEO"}
                for code in IMF_VALUES
            }
        }
    )


def _csv(header: list[str], rows: list[list[object]]) -> str:
    return "\n".join([",".join(header), *[",".join("" if value is None else str(value) for value in row) for row in rows]]) + "\n"


OECD_HEADER = ["DATAFLOW", "REF_AREA", "FREQ", "TIME_PERIOD", "OBS_VALUE", "OBS_STATUS"]

OECD_CPI_CSV = _csv(
    OECD_HEADER,
    [
        ["DF_PRICES_ALL", "USA", "M", "2026-09", 3.4, "A"],
        ["DF_PRICES_ALL", "USA", "M", "2026-10", 3.6, "A"],
        ["DF_PRICES_ALL", "USA", "M", "2026-11", 3.7, "A"],
        ["DF_PRICES_ALL", "GBR", "M", "2026-10", 3.7, "A"],
        # Japón solo tiene una lectura vieja: debe mostrarse y quedar fuera de mediana y ranking.
        ["DF_PRICES_ALL", "JPN", "M", "2021-06", -0.5, "A"],
        ["DF_PRICES_ALL", "CHN", "M", "2026-11", 0.6, "A"],
        # Alemania también tiene IPC nacional, pero manda el IPCA de Eurostat.
        ["DF_PRICES_ALL", "DEU", "M", "2026-11", 2.6, "A"],
    ],
)
OECD_UNE_CSV = _csv(
    OECD_HEADER,
    [
        ["DF_IALFS_UNE_M", "USA", "M", "2026-11", 4.0, "A"],
        ["DF_IALFS_UNE_M", "EA", "M", "2026-10", 6.6, "A"],
        ["DF_IALFS_UNE_M", "DEU", "M", "2026-10", 4.1, "A"],
        ["DF_IALFS_UNE_M", "FRA", "M", "2026-10", 8.3, "A"],
        ["DF_IALFS_UNE_M", "GBR", "M", "2026-08", 4.6, "A"],
        ["DF_IALFS_UNE_M", "JPN", "M", "2026-10", 2.4, "A"],
    ],
)
OECD_GDP_CSV = _csv(
    OECD_HEADER,
    [
        ["DF_QNA", "USA", "Q", "2026-Q2", 2.1, "A"],
        ["DF_QNA", "USA", "Q", "2026-Q3", 2.3, "A"],
        ["DF_QNA", "EA", "Q", "2026-Q3", 1.3, "A"],
        ["DF_QNA", "DEU", "Q", "2026-Q3", 1.1, "P"],
        ["DF_QNA", "FRA", "Q", "2026-Q3", -0.2, "A"],
        ["DF_QNA", "GBR", "Q", "2026-Q3", 1.9, "A"],
        ["DF_QNA", "JPN", "Q", "2026-Q3", 1.1, "A"],
        ["DF_QNA", "CHN", "Q", "2026-Q3", 4.5, "A"],
    ],
)
BIS_HEADER = ["FREQ", "REF_AREA", "COMPILATION", "SOURCE_REF", "TITLE", "TIME_PERIOD", "OBS_VALUE", "OBS_STATUS"]
BIS_MONTHLY_CSV = _csv(
    BIS_HEADER,
    [
        ["M", "US", "mid-point of the Federal Reserve target rate", "Federal Reserve", "US", "2026-10", 3.875, "A"],
        ["M", "US", "mid-point of the Federal Reserve target rate", "Federal Reserve", "US", "2026-11", 3.875, "A"],
        ["M", "XM", "deposit facility rate", "ECB", "XM", "2026-10", 2.5, "A"],
        ["M", "XM", "deposit facility rate", "ECB", "XM", "2026-11", 2.5, "A"],
        ["M", "GB", "official bank rate", "Bank of England", "GB", "2026-11", 4.0, "A"],
        ["M", "JP", "uncollateralized overnight call rate", "Bank of Japan", "JP", "2026-11", 1.0, "A"],
        ["M", "CN", "Loan Prime Rate (1 year)", "People's Bank of China", "CN", "2026-11", 3.0, "A"],
        ["M", "CN", "Loan Prime Rate (1 year)", "People's Bank of China", "CN", "2026-12", "NaN", "A"],
    ],
)
BIS_DAILY_CSV = _csv(
    BIS_HEADER,
    [
        ["D", "US", "mid-point", "Federal Reserve", "US", "2026-12-10", 4.125, "A"],
        ["D", "XM", "deposit facility rate", "ECB", "XM", "2026-12-10", 2.5, "A"],
        ["D", "JP", "call rate", "Bank of Japan", "JP", "2026-12-10", 1.25, "A"],
        ["D", "GB", "bank rate", "Bank of England", "GB", "2026-12-09", 4.0, "A"],
        ["D", "CN", "LPR", "People's Bank of China", "CN", "2026-12-10", 3.0, "A"],
    ],
)


def _eurostat_payload() -> str:
    geos = ["DE", "EA", "FR"]
    times = ["2026-09", "2026-10", "2026-11"]
    values = {
        "DE": [2.4, 2.5, 2.7],
        "EA": [3.4, 3.6, 3.7],
        "FR": [3.0, 3.1, 3.2],
    }
    # Orden de filas: freq, unit, coicop18, geo, time (time varía más rápido).
    flat: dict[str, float] = {}
    for geo_index, geo in enumerate(geos):
        for time_index, _time in enumerate(times):
            flat[str(geo_index * len(times) + time_index)] = values[geo][time_index]
    return json.dumps(
        {
            "version": "2.0",
            "class": "dataset",
            "updated": "2026-12-01T11:00:00+0100",
            "id": ["freq", "unit", "coicop18", "geo", "time"],
            "size": [1, 1, 1, len(geos), len(times)],
            "dimension": {
                "freq": {"category": {"index": {"M": 0}}},
                "unit": {"category": {"index": {"RCH_A": 0}}},
                "coicop18": {"category": {"index": {"TOTAL": 0}}},
                "geo": {"category": {"index": {geo: index for index, geo in enumerate(geos)}}},
                "time": {"category": {"index": {time: index for index, time in enumerate(times)}}},
            },
            "value": flat,
            "status": {"5": "e"},
        }
    )


class RoutingFetcher:
    """Sirve cada URL oficial desde su fixture y registra las llamadas."""

    def __init__(self, *, fail: set[str] | None = None) -> None:
        self.calls: list[str] = []
        self.fail = fail or set()

    def __call__(self, url: str) -> str:
        self.calls.append(url)
        for marker in self.fail:
            if marker in url:
                raise URLError(f"offline fixture: {marker}")
        if "datamapper/api/v1/indicators" in url:
            return _imf_indicators_payload()
        if "datamapper/api/v1/" in url:
            return _imf_values_payload(url.rsplit("/", 1)[-1])
        if "DF_PRICES_ALL" in url:
            return OECD_CPI_CSV
        if "DF_IALFS_UNE_M" in url:
            return OECD_UNE_CSV
        if "DF_QNA_EXPENDITURE_GROWTH_OECD" in url:
            return OECD_GDP_CSV
        if "WS_CBPOL/1.0/M." in url:
            return BIS_MONTHLY_CSV
        if "WS_CBPOL/1.0/D." in url:
            return BIS_DAILY_CSV
        if "prc_hicp_minr" in url:
            return _eurostat_payload()
        raise AssertionError(f"unexpected URL in test: {url}")


def _clock() -> datetime:
    return NOW


def _service(tmp_path, fetcher: RoutingFetcher | None = None) -> tuple[CountryCompareService, RoutingFetcher]:
    fetcher = fetcher or RoutingFetcher()
    cache = CacheService(tmp_path / "cache")
    service = CountryCompareService(
        imf_adapter=IMFWeoAdapter(cache, fetcher, clock=_clock),
        oecd_adapter=OECDSdmxAdapter(cache, fetcher, clock=_clock),
        bis_adapter=BISPolicyRateAdapter(cache, fetcher, clock=_clock),
        eurostat_adapter=EurostatHicpAdapter(cache, fetcher, clock=_clock),
        clock=_clock,
        max_workers=1,
    )
    return service, fetcher


def _cell(matrix, country_id: str, indicator_id: str):
    return next(cell for cell in matrix.cells if cell.country_id == country_id and cell.indicator_id == indicator_id)


def _stats(matrix, indicator_id: str):
    return next(row for row in matrix.stats if row.indicator_id == indicator_id)


# ── Adaptadores ─────────────────────────────────────────────────────────────


def test_period_parsing_covers_sdmx_labels():
    assert parse_period_end("2026-11") == datetime(2026, 11, 30)
    assert parse_period_end("2026-02") == datetime(2026, 2, 28)
    assert parse_period_end("2026-Q3") == datetime(2026, 9, 30)
    assert parse_period_end("2025") == datetime(2025, 12, 31)
    assert parse_period_end("2026-12-10") == datetime(2026, 12, 10)
    assert parse_period_end("not-a-period") is None


def test_weo_status_marks_projections_from_the_edition_year():
    assert weo_observation_status(2026, 2026) == "F"
    assert weo_observation_status(2027, 2026) == "F"
    assert weo_observation_status(2025, 2026) == "E"
    assert weo_observation_status(2024, 2026) == "A"
    assert weo_observation_status(2024, None) == "A"


def test_imf_adapter_reads_vintage_and_flags_projection_years(tmp_path):
    fetcher = RoutingFetcher()
    adapter = IMFWeoAdapter(CacheService(tmp_path / "cache"), fetcher, clock=_clock)

    result = adapter.get_indicator("NGDP_RPCH")

    assert result.freshness == "live"
    assert result.vintage == VINTAGE
    usa = result.get("USA")
    assert usa is not None
    assert [(obs.period, obs.value, obs.status) for obs in usa.observations] == [
        ("2024", 2.8, "A"),
        ("2025", 2.3, "E"),
        ("2026", 2.1, "F"),
    ]
    # Segunda lectura dentro del TTL: sale de la caché, sin volver a la red.
    calls = len(fetcher.calls)
    cached = adapter.get_indicator("NGDP_RPCH")
    assert cached.freshness == "cached"
    assert len(fetcher.calls) == calls


def test_oecd_parser_prefers_the_most_recent_frequency_per_area():
    text = _csv(
        OECD_HEADER,
        [
            ["X", "AUS", "Q", "2026-Q2", 3.9, "A"],
            ["X", "AUS", "Q", "2026-Q3", 3.8, "A"],
            ["X", "AUS", "M", "2026-09", 4.0, "A"],
            ["X", "AUS", "M", "2026-10", 4.9, "A"],
            ["X", "NZL", "Q", "2026-Q3", 3.7, "A"],
            ["X", "NZL", "M", "2025-12", 3.1, "A"],
            ["X", "USA", "M", "2026-11", "", "A"],
        ],
    )

    series = parse_oecd_csv(text, query=OECD_CPI_YOY)

    assert series["AUS"].frequency == "M"
    assert series["AUS"].latest.period == "2026-10"
    assert series["NZL"].frequency == "Q"
    # Un valor vacío no es un cero: el área sin observaciones no aparece.
    assert "USA" not in series


def test_oecd_no_records_is_an_empty_answer_not_a_failure(tmp_path):
    def no_records(url: str) -> str:
        raise OfficialSourceNoData("HTTP 404")

    adapter = OECDSdmxAdapter(CacheService(tmp_path / "cache"), no_records, clock=_clock)
    result = adapter.get_dataset(OECD_CPI_YOY, ["USA"])

    assert result.series == {}
    assert result.freshness == "live"
    assert any("no observations" in warning for warning in result.warnings)


def test_bis_adapter_appends_the_latest_daily_decision_and_skips_nan(tmp_path):
    adapter = BISPolicyRateAdapter(CacheService(tmp_path / "cache"), RoutingFetcher(), clock=_clock)

    result = adapter.get_policy_rates(["US", "XM", "CN"])

    us = result.get("US")
    assert us is not None
    assert [obs.period for obs in us.observations] == ["2026-10", "2026-11", "2026-12-10"]
    assert us.latest.value == 4.125
    assert us.latest.frequency == "D"
    assert "Federal Reserve" in (us.methodology or "")
    cn = result.get("CN")
    # El "NaN" de diciembre no es una observación.
    assert [obs.period for obs in cn.observations if obs.frequency is None] == ["2026-11"]


def test_eurostat_jsonstat_parser_maps_flat_indices_to_geo_and_time():
    series, updated = parse_eurostat_jsonstat(_eurostat_payload(), dataset="prc_hicp_minr")

    assert updated == "2026-12-01T11:00:00+0100"
    assert [(obs.period, obs.value) for obs in series["EA"].observations] == [
        ("2026-09", 3.4),
        ("2026-10", 3.6),
        ("2026-11", 3.7),
    ]
    assert series["EA"].observations[-1].status == "e"
    assert series["FR"].latest.value == 3.2


def test_failed_refresh_serves_the_stored_copy_with_its_age(tmp_path):
    cache = CacheService(tmp_path / "cache")
    clock_value = {"now": NOW}
    adapter = BISPolicyRateAdapter(cache, RoutingFetcher(), clock=lambda: clock_value["now"])
    assert adapter.get_policy_rates(["US"]).freshness == "live"

    failing = RoutingFetcher(fail={"WS_CBPOL"})
    adapter.fetch_text = failing
    clock_value["now"] = NOW + timedelta(days=2)
    stale = adapter.get_policy_rates(["US"], force_refresh=True)

    assert stale.freshness == "stale"
    assert stale.get("US").latest.value == 4.125
    assert any("2 days ago" in warning or "48 h ago" in warning for warning in stale.warnings)


def test_failure_backoff_does_not_hammer_the_provider(tmp_path):
    failing = RoutingFetcher(fail={"WS_CBPOL"})
    adapter = BISPolicyRateAdapter(CacheService(tmp_path / "cache"), failing, clock=_clock)

    first = adapter.get_policy_rates(["US"])
    calls_after_first = len(failing.calls)
    second = adapter.get_policy_rates(["US"])

    assert first.freshness == "unavailable"
    assert second.freshness == "unavailable"
    assert len(failing.calls) == calls_after_first
    assert any("waits before asking again" in warning for warning in second.warnings)


def test_rate_limit_is_named_in_the_warning(tmp_path):
    def limited(url: str) -> str:
        raise HTTPError(url, 429, "Too Many Requests", {}, None)

    adapter = OECDSdmxAdapter(CacheService(tmp_path / "cache"), limited, clock=_clock)
    result = adapter.get_dataset(OECD_CPI_YOY, ["USA"])

    assert result.freshness == "unavailable"
    assert any("rate limit" in warning for warning in result.warnings)


# ── Matriz ──────────────────────────────────────────────────────────────────


BASKET = ("US", "EA", "DE", "FR", "GB", "JP", "CN")


def test_matrix_reads_official_values_with_periods_and_sources(tmp_path):
    service, _fetcher = _service(tmp_path)

    matrix = service.get_matrix(CountryCompareRequest(country_ids=BASKET, base_country_id="US"))

    assert matrix.country_ids == list(BASKET)
    assert matrix.weo_vintage == VINTAGE
    assert matrix.weo_year == 2025
    assert matrix.weo_year_options == [2024, 2025, 2026, 2027]
    policy = _cell(matrix, "US", "policy_rate")
    assert policy.value == 4.125
    assert policy.display == "4.125%"
    assert policy.period == "2026-12-10"
    assert policy.frequency == "D"
    assert policy.source_provider == "bis"
    cpi = _cell(matrix, "US", "cpi_yoy")
    assert (cpi.value, cpi.period, cpi.source_provider) == (3.7, "2026-11", "oecd")
    # Zona euro y miembros: IPCA de Eurostat, no el IPC nacional de la OCDE.
    de_cpi = _cell(matrix, "DE", "cpi_yoy")
    assert (de_cpi.value, de_cpi.source_provider) == (2.7, "eurostat")
    assert "hicp" in de_cpi.flags
    debt = _cell(matrix, "JP", "weo_gov_debt")
    assert (debt.value, debt.period, debt.status) == (204.8, "2025", "estimate")
    assert {provider.provider for provider in matrix.providers} == {"imf", "oecd", "bis", "eurostat"}
    assert all(provider.freshness == "live" for provider in matrix.providers)


def test_old_prints_are_shown_but_left_out_of_median_and_ranks(tmp_path):
    service, _fetcher = _service(tmp_path)

    matrix = service.get_matrix(CountryCompareRequest(country_ids=BASKET, base_country_id="US"))

    japan = _cell(matrix, "JP", "cpi_yoy")
    assert japan.value == -0.5
    assert japan.status == "lagging"
    assert "excluded" in japan.flags
    assert japan.in_stats is False
    assert japan.rank is None
    assert "2021-06" in (japan.status_note or "")
    cpi_stats = _stats(matrix, "cpi_yoy")
    assert "JP" in cpi_stats.excluded_country_ids
    # Con una inflación de 2021, el tipo real de Japón no se deriva: se explica por qué.
    japan_real = _cell(matrix, "JP", "real_policy_rate")
    assert japan_real.value is None
    assert japan_real.display == "Not derived"
    assert japan_real.status == "lagging"
    assert "2021-06" in (japan_real.status_note or "")
    assert "JP" not in [cell.country_id for cell in matrix.cells if cell.indicator_id == "real_policy_rate" and cell.in_stats]
    # Reino Unido va dos meses por detrás en paro: marcado, pero dentro de la estadística.
    uk_unemployment = _cell(matrix, "GB", "unemployment")
    assert "lagging" in uk_unemployment.flags
    assert uk_unemployment.in_stats is True


def test_euro_aggregate_and_shared_ecb_rate_are_not_double_counted(tmp_path):
    service, _fetcher = _service(tmp_path)

    matrix = service.get_matrix(CountryCompareRequest(country_ids=BASKET, base_country_id="US"))

    # Con miembros en la cesta, la zona euro se muestra pero no entra en el ranking.
    ea_unemployment = _cell(matrix, "EA", "unemployment")
    assert ea_unemployment.value == 6.6
    assert ea_unemployment.in_stats is False
    assert "aggregate" in ea_unemployment.flags
    # El tipo del BCE cuenta una vez, a través de la zona euro.
    assert _cell(matrix, "EA", "policy_rate").in_stats is True
    for member in ("DE", "FR"):
        cell = _cell(matrix, member, "policy_rate")
        assert cell.value == 2.5
        assert "ecb_rate" in cell.flags
        assert "shared_rate" in cell.flags
        assert cell.in_stats is False
    policy_stats = _stats(matrix, "policy_rate")
    # US 4.125, EA 2.5, GB 4.0, JP 1.25, CN 3.0
    assert policy_stats.count == 5
    assert policy_stats.median == 3.0
    assert policy_stats.base_rank == 1
    assert policy_stats.highest_country_id == "US"
    assert policy_stats.base_gap_to_median == pytest.approx(1.125)
    assert "1st highest of 5" in policy_stats.summary


def test_without_members_the_euro_area_counts_like_any_economy(tmp_path):
    service, _fetcher = _service(tmp_path)

    matrix = service.get_matrix(CountryCompareRequest(country_ids=("US", "EA", "GB", "JP"), base_country_id="EA"))

    ea = _cell(matrix, "EA", "unemployment")
    assert ea.in_stats is True
    assert _cell(matrix, "US", "unemployment").gap_to_base == pytest.approx(4.0 - 6.6)
    assert _stats(matrix, "weo_gdp").base_rank is not None


def test_real_policy_rate_is_derived_and_says_so(tmp_path):
    service, _fetcher = _service(tmp_path)

    matrix = service.get_matrix(CountryCompareRequest(country_ids=BASKET, base_country_id="US"))

    real = _cell(matrix, "US", "real_policy_rate")
    assert real.value == pytest.approx(4.125 - 3.7)
    assert real.source_provider == "gamma"
    assert "derived" in real.flags
    assert "2026-12-10" in (real.status_note or "") and "2026-11" in (real.status_note or "")
    indicator = next(row for row in matrix.indicators if row.indicator_id == "real_policy_rate")
    assert indicator.derived is True


def test_uncovered_economies_are_named_not_filled(tmp_path):
    service, _fetcher = _service(tmp_path)

    matrix = service.get_matrix(CountryCompareRequest(country_ids=BASKET, base_country_id="US"))

    china = _cell(matrix, "CN", "unemployment")
    assert china.value is None
    assert china.status == "not_covered"
    assert "IMF WEO column" in (china.status_note or "")
    assert china.display == "Not covered"


def test_weo_projection_year_marks_every_cell_as_projection(tmp_path):
    service, _fetcher = _service(tmp_path)

    matrix = service.get_matrix(CountryCompareRequest(country_ids=BASKET, base_country_id="US", weo_year=2026))

    assert matrix.weo_year == 2026
    gdp = next(row for row in matrix.indicators if row.indicator_id == "weo_gdp")
    assert gdp.is_projection is True
    assert gdp.reference_period == "2026"
    cell = _cell(matrix, "US", "weo_gdp")
    assert (cell.value, cell.status) == (2.1, "projection")
    # Un año fuera de las opciones vuelve al último histórico.
    fallback = service.get_matrix(CountryCompareRequest(country_ids=BASKET, weo_year=1999))
    assert fallback.weo_year == 2025


def test_basket_normalization_drops_unknown_ids_and_keeps_the_base(tmp_path):
    service, _fetcher = _service(tmp_path)

    matrix = service.get_matrix(CountryCompareRequest(country_ids=("gb", "XX", "GB", "jp"), base_country_id="US"))

    assert matrix.country_ids == ["US", "GB", "JP"]
    assert matrix.base_country_id == "US"
    assert len(matrix.cells) == 3 * len(matrix.indicators)


def test_world_aggregate_never_enters_the_ranking(tmp_path):
    service, _fetcher = _service(tmp_path)

    matrix = service.get_matrix(CountryCompareRequest(country_ids=("US", "GB", "JP", "CN", "WORLD")))

    world = _cell(matrix, "WORLD", "weo_gdp")
    assert world.value == 3.5
    assert world.in_stats is False
    assert _cell(matrix, "WORLD", "policy_rate").status == "not_covered"


def test_every_source_down_gives_unavailable_cells_and_named_warnings(tmp_path):
    failing = RoutingFetcher(fail={"datamapper", "sdmx.oecd.org", "stats.bis.org", "ec.europa.eu"})
    service, _fetcher = _service(tmp_path, failing)

    matrix = service.get_matrix(CountryCompareRequest(country_ids=BASKET))

    assert all(cell.value is None for cell in matrix.cells)
    assert {cell.status for cell in matrix.cells} <= {"unavailable", "not_covered"}
    assert all(provider.freshness == "unavailable" for provider in matrix.providers)
    assert any("IMF WEO" in warning for warning in matrix.warnings)
    assert any("BIS" in warning for warning in matrix.warnings)
    assert all(stat.count == 0 and stat.median is None for stat in matrix.stats)


def test_history_aligns_real_rate_by_month_and_flags_weo_projections(tmp_path):
    service, _fetcher = _service(tmp_path)

    real = service.get_history("real_policy_rate", ["US", "EA"])
    assert real is not None
    us = next(row for row in real.series if row.country_id == "US")
    # Meses con tipo de fin de mes y con IPC: octubre y noviembre (septiembre no tiene tipo).
    assert [(point.period, round(point.value, 3)) for point in us.points] == [("2026-10", 0.275), ("2026-11", 0.175)]

    debt = service.get_history("weo_gov_debt", ["US"])
    us_debt = debt.series[0]
    assert [(point.period, point.is_projection) for point in us_debt.points] == [
        ("2024", False),
        ("2025", False),
        ("2026", True),
    ]
    assert debt.vintage == VINTAGE
    assert service.get_history("not_an_indicator", ["US"]) is None


def test_pair_summary_replaces_fixture_numbers_with_official_rows(tmp_path):
    service, _fetcher = _service(tmp_path)

    summary = service.build_pair_summary(base_region="US", comparison_region="EU")

    assert summary.headline == "United States versus Euro area"
    metrics = {row.metric_id: row for row in summary.rows}
    assert set(metrics) == {"policy_rate", "inflation", "real_gdp_growth", "unemployment", "current_account", "gov_debt"}
    unemployment = metrics["unemployment"]
    assert (unemployment.base_value, unemployment.comparison_value) == (4.0, 6.6)
    assert (unemployment.base_period, unemployment.comparison_period) == ("2026-11", "2026-10")
    assert "2026-11 vs 2026-10" in unemployment.interpretation
    assert metrics["policy_rate"].gap_value == pytest.approx(1.625)
    assert all(row.source_provider in {"bis", "oecd", "imf"} for row in summary.rows)

    world = service.build_pair_summary(base_region="Global", comparison_region="US")
    assert all("WEO" in row.label for row in world.rows)
    assert any("IMF aggregate" in caveat for caveat in world.caveats)


# ── API ─────────────────────────────────────────────────────────────────────


def _client(tmp_path, service: CountryCompareService) -> TestClient:
    runtime = build_runtime(
        mock_mode=True,
        cache_dir=tmp_path / "runtime-cache",
        history_dir=tmp_path / "data",
        sample_data_dir="sample_data",
    )
    runtime.macro_service.country_compare_service = service
    return TestClient(create_app(runtime))


def test_country_compare_routes_serve_matrix_and_history(tmp_path):
    service, _fetcher = _service(tmp_path)
    client = _client(tmp_path, service)

    response = client.post(
        "/macro/country-compare",
        json={"countries": ["US", "EA", "GB"], "base_country": "us", "weo_year": 2026},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["base_country_id"] == "US"
    assert payload["country_ids"] == ["US", "EA", "GB"]
    assert payload["weo_year"] == 2026
    assert {row["indicator_id"] for row in payload["indicators"]} >= {"policy_rate", "weo_gov_debt"}
    us_policy = next(
        cell for cell in payload["cells"] if cell["country_id"] == "US" and cell["indicator_id"] == "policy_rate"
    )
    assert us_policy["value"] == 4.125
    assert payload["presets"]["Euro area"] == ["EA", "DE", "FR", "IT", "ES"]

    history = client.get("/macro/country-compare/history", params={"indicator_id": "policy_rate", "countries": "US,EA"})
    assert history.status_code == 200, history.text
    assert [row["country_id"] for row in history.json()["series"]] == ["US", "EA"]

    missing = client.get("/macro/country-compare/history", params={"indicator_id": "nope", "countries": "US"})
    assert missing.status_code == 404


def test_country_compare_route_rejects_oversized_baskets(tmp_path):
    service, _fetcher = _service(tmp_path)
    client = _client(tmp_path, service)

    response = client.post("/macro/country-compare", json={"countries": ["US"] * 40})

    assert response.status_code == 422


def test_runtime_country_compare_degrades_offline_without_placeholder_values(tmp_path):
    runtime = build_runtime(
        mock_mode=True,
        cache_dir=tmp_path / "runtime-cache",
        history_dir=tmp_path / "data",
        sample_data_dir="sample_data",
    )
    client = TestClient(create_app(runtime))

    response = client.post("/macro/country-compare", json={"countries": ["US", "EA"]})

    assert response.status_code == 200, response.text
    payload = response.json()
    assert all(cell["value"] is None for cell in payload["cells"])
    assert payload["warnings"]
    assert set(COUNTRY_BY_ID) >= set(payload["country_ids"])
