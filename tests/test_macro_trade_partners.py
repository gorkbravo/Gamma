"""Trade Partners V2: adaptador IMTS del FMI, red comercial, espejo, contexto y API.

Las respuestas del FMI son fixtures SDMX-XML servidos por un fetcher inyectado; el contexto
macro reutiliza los fixtures de Country Compare. La suite no toca la red.
"""

from __future__ import annotations

import json
from datetime import datetime
from urllib.error import URLError

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.application.macro_country_compare import CountryCompareService
from src.application.macro_trade_partners import TradePartnerService, format_usd_bn
from src.application.runtime import build_runtime
from src.services.cache import CacheService
from src.services.country_codes import country_name, is_country_code, iso2_for
from src.services.country_macro_adapters import (
    BISPolicyRateAdapter,
    EurostatHicpAdapter,
    IMFTradeAdapter,
    IMFWeoAdapter,
    OECDSdmxAdapter,
    imts_series_key,
    parse_imts_xml,
)
from test_macro_country_compare import IMF_VALUES, VINTAGE, RoutingFetcher


NOW = datetime(2026, 12, 14, 12, 0, 0)
WINDOW = [f"2025-{month:02d}" for month in range(9, 13)] + [f"2026-{month:02d}" for month in range(1, 9)]
PRIOR = [f"2024-{month:02d}" for month in range(9, 13)] + [f"2025-{month:02d}" for month in range(1, 9)]
BN = 1_000_000_000.0


def _clock() -> datetime:
    return NOW


def _monthly(window_value: float, prior_value: float | None = None, *, skip: tuple[str, ...] = ()) -> dict[str, float]:
    """Valor mensual constante (en miles de millones) en la ventana y en los 12 meses previos."""

    values = {month: window_value * BN for month in WINDOW if month not in skip}
    if prior_value is not None:
        values.update({month: prior_value * BN for month in PRIOR})
    return values


def _xml(series: dict[tuple[str, str, str], dict[str, float]]) -> str:
    """SDMX-XML structure-specific como el que devuelve api.imf.org con detail=dataonly."""

    parts = [
        "<?xml version='1.0' encoding='UTF-8'?>",
        '<message:StructureSpecificData xmlns:message="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/message">',
        '<message:DataSet>',
    ]
    for (reporter, indicator, counterpart), values in series.items():
        parts.append(f'<Series COUNTRY="{reporter}" INDICATOR="{indicator}" COUNTERPART_COUNTRY="{counterpart}" FREQUENCY="M">')
        for period, value in sorted(values.items()):
            year, month = period.split("-")
            parts.append(f'<Obs TIME_PERIOD="{year}-M{month}" OBS_VALUE="{value:.0f}"/>')
        parts.append("</Series>")
    parts.append("</message:DataSet></message:StructureSpecificData>")
    return "".join(parts)


def _usa_series(*, world_factor: float = 1.0) -> dict[tuple[str, str, str], dict[str, float]]:
    partners = {
        # socio: (exportaciones ventana, previas), (importaciones ventana, previas)
        "MEX": ((30.0, 25.0), (50.0, 40.0)),
        "CAN": ((28.0, 28.0), (32.0, 32.0)),
        "CHN": ((9.0, 12.0), (23.0, 36.0)),
        "VNM": ((1.0, 1.0), (20.0, 15.0)),
    }
    series: dict[tuple[str, str, str], dict[str, float]] = {}
    for code, ((x_now, x_prev), (m_now, m_prev)) in partners.items():
        series[("USA", "XG_FOB_USD", code)] = _monthly(x_now, x_prev)
        series[("USA", "MG_CIF_USD", code)] = _monthly(m_now, m_prev)
    # Alemania: faltan dos meses de la ventana y no hay año previo (dato parcial).
    series[("USA", "XG_FOB_USD", "DEU")] = _monthly(7.0, skip=("2026-07", "2026-08"))
    series[("USA", "MG_CIF_USD", "DEU")] = _monthly(13.0, skip=("2026-07", "2026-08"))
    # Agregados y "no especificado": no son socios.
    series[("USA", "XG_FOB_USD", "G998")] = _monthly(40.0, 35.0)
    series[("USA", "XG_FOB_USD", "TX884")] = _monthly(0.5, 0.5)
    exports_world = {month: 0.0 for month in WINDOW + PRIOR}
    imports_world = {month: 0.0 for month in WINDOW + PRIOR}
    for (reporter, indicator, code), values in list(series.items()):
        if code in {"G998", "TX884"}:
            continue
        target = exports_world if indicator == "XG_FOB_USD" else imports_world
        for month, value in values.items():
            target[month] += value
    series[("USA", "XG_FOB_USD", "G001")] = {month: value * world_factor for month, value in exports_world.items()}
    series[("USA", "MG_CIF_USD", "G001")] = {month: value * world_factor for month, value in imports_world.items()}
    return series


def _usa_mirror() -> dict[tuple[str, str, str], dict[str, float]]:
    return {
        # México declara 52 al mes exportados a EE. UU. (EE. UU. registra 50 importados).
        ("MEX", "XG_FOB_USD", "USA"): _monthly(52.0),
        ("MEX", "MG_CIF_USD", "USA"): _monthly(29.0),
        # China declara mucho más de lo que EE. UU. registra como importado.
        ("CHN", "XG_FOB_USD", "USA"): _monthly(36.0),
        ("CHN", "MG_CIF_USD", "USA"): _monthly(10.0),
    }


def _eu_series() -> dict[tuple[str, str, str], dict[str, float]]:
    series = {
        ("G998", "XG_FOB_USD", "USA"): _monthly(48.0, 46.0),
        ("G998", "MG_CIF_USD", "USA"): _monthly(36.0, 35.0),
        ("G998", "XG_FOB_USD", "CHN"): _monthly(19.0, 20.0),
        ("G998", "MG_CIF_USD", "CHN"): _monthly(59.0, 55.0),
        # Comercio intra-UE: Alemania es miembro y no cuenta como socio exterior.
        ("G998", "XG_FOB_USD", "DEU"): _monthly(80.0, 78.0),
        ("G998", "MG_CIF_USD", "DEU"): _monthly(75.0, 74.0),
        ("G998", "XG_FOB_USD", "G998"): _monthly(380.0, 370.0),
        ("G998", "MG_CIF_USD", "G998"): _monthly(375.0, 365.0),
    }
    series[("G998", "XG_FOB_USD", "G001")] = {m: (48.0 + 19.0 + 380.0) * BN for m in WINDOW}
    series[("G998", "MG_CIF_USD", "G001")] = {m: (36.0 + 59.0 + 375.0) * BN for m in WINDOW}
    return series


class TradeFetcher(RoutingFetcher):
    """Fixtures de Country Compare + IMTS y el PIB nominal (NGDPD) del WEO."""

    def __init__(self, *, imts: dict[str, str] | None = None, fail: set[str] | None = None) -> None:
        super().__init__(fail=fail)
        self.imts = imts or {
            "USA.": _xml(_usa_series()),
            ".USA.": _xml(_usa_mirror()),
            "G998.": _xml(_eu_series()),
            ".G998.": _xml({("USA", "MG_CIF_USD", "G998"): _monthly(50.0), ("USA", "XG_FOB_USD", "G998"): _monthly(37.0)}),
        }

    def __call__(self, url: str) -> str:
        if "api.imf.org" in url:
            self.calls.append(url)
            for marker in self.fail:
                if marker in url:
                    raise URLError(f"offline fixture: {marker}")
            key = url.split("IMTS,1.0.0/", 1)[1].split("?", 1)[0]
            reporter, _indicators, counterpart, _freq = key.split(".")
            lookup = f".{counterpart}." if not reporter else f"{reporter}."
            return self.imts.get(lookup, _xml({}))
        if url.endswith("/NGDPD"):
            self.calls.append(url)
            return json.dumps({"values": {"NGDPD": {"USA": {"2025": 31000.0, "2026": 32000.0}, "EU": {"2026": 22000.0}}}})
        if "datamapper/api/v1/indicators" in url:
            self.calls.append(url)
            indicators = {code: {"label": f"Label {code}", "source": VINTAGE} for code in [*IMF_VALUES, "NGDPD"]}
            return json.dumps({"indicators": indicators})
        return super().__call__(url)


def _service(tmp_path, fetcher: TradeFetcher | None = None, *, with_context: bool = True) -> tuple[TradePartnerService, TradeFetcher]:
    fetcher = fetcher or TradeFetcher()
    cache = CacheService(tmp_path / "cache")
    weo = IMFWeoAdapter(cache, fetcher, clock=_clock)
    country_compare = (
        CountryCompareService(
            imf_adapter=weo,
            oecd_adapter=OECDSdmxAdapter(cache, fetcher, clock=_clock),
            bis_adapter=BISPolicyRateAdapter(cache, fetcher, clock=_clock),
            eurostat_adapter=EurostatHicpAdapter(cache, fetcher, clock=_clock),
            clock=_clock,
            max_workers=1,
        )
        if with_context
        else None
    )
    service = TradePartnerService(
        trade_adapter=IMFTradeAdapter(cache, fetcher, clock=_clock),
        weo_adapter=weo,
        country_compare_service=country_compare,
        clock=_clock,
        max_workers=1,
    )
    return service, fetcher


def _partner(network, code: str):
    return next(partner for partner in network.partners if partner.partner_code == code)


# ── Códigos y adaptador ─────────────────────────────────────────────────────


def test_country_codes_separate_countries_from_imf_aggregates():
    assert iso2_for("CHN") == "CN"
    assert country_name("KOR") == "South Korea"
    assert country_name("TWN") == "Taiwan"
    assert is_country_code("MEX") is True
    for aggregate in ("G001", "G998", "U150", "TX884", "EUR", "AFR"):
        assert is_country_code(aggregate) is False


def test_imts_parser_normalizes_monthly_periods_and_keys():
    series = parse_imts_xml(_xml({("USA", "MG_CIF_USD", "CHN"): {"2026-07": 27.5e9, "2026-08": 27.1e9}}))

    row = series[imts_series_key("USA", "MG_CIF_USD", "CHN")]
    assert [obs.period for obs in row.observations] == ["2026-07", "2026-08"]
    assert row.latest.value == pytest.approx(27.1e9)
    assert row.area_code == "CHN"
    assert row.series_key == "imf.imts:USA.MG_CIF_USD.CHN.M"


def test_imts_parser_refuses_documents_with_a_dtd():
    text = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>'

    with pytest.raises(ValueError, match="DTD"):
        parse_imts_xml(text)


def test_imts_adapter_asks_for_dataonly_monthly_data_since_forty_months_back(tmp_path):
    service, fetcher = _service(tmp_path)

    result = service.trade_adapter.get_reporter_flows("usa")

    assert result.freshness == "live"
    url = next(call for call in fetcher.calls if "api.imf.org" in call)
    assert "/USA.XG_FOB_USD+MG_CIF_USD..M?" in url
    assert "startPeriod=2023-08" in url
    assert "detail=dataonly" in url


# ── Red comercial ───────────────────────────────────────────────────────────


def test_network_sums_the_last_twelve_months_and_ranks_partners(tmp_path):
    service, _ = _service(tmp_path)

    network = service.get_network("US")

    assert network.window_start == "2025-09"
    assert network.window_end == "2026-08"
    assert network.window_label == "12 months to Aug 2026"
    assert [partner.partner_code for partner in network.partners] == ["MEX", "CAN", "CHN", "VNM", "DEU"]
    mexico = _partner(network, "MEX")
    assert mexico.flag_code == "MX"
    assert mexico.partner_name == "Mexico"
    assert mexico.exports == pytest.approx(360.0)
    assert mexico.imports == pytest.approx(600.0)
    assert mexico.total == pytest.approx(960.0)
    assert mexico.balance == pytest.approx(-240.0)
    assert mexico.exports_yoy == pytest.approx(0.2)
    assert mexico.imports_yoy == pytest.approx(0.25)
    assert mexico.months_covered == 12
    # Total: suma de socios país (los agregados y "no especificado" no cuentan).
    assert network.totals.total == pytest.approx(960 + 720 + 384 + 252 + 200)
    assert mexico.share_of_total == pytest.approx(960 / 2516)
    assert network.totals.partner_count == 5
    assert network.warnings == []


def test_partial_partner_windows_are_kept_but_never_compared_year_on_year(tmp_path):
    service, _ = _service(tmp_path)

    germany = _partner(service.get_network("US"), "DEU")

    assert germany.months_covered == 10
    assert germany.total == pytest.approx(200.0)
    assert germany.exports_yoy is None
    assert germany.total_yoy is None


def test_totals_report_concentration_gdp_exposure_and_history(tmp_path):
    service, _ = _service(tmp_path)

    totals = service.get_network("US").totals

    shares = [960 / 2516, 720 / 2516, 384 / 2516, 252 / 2516, 200 / 2516]
    assert totals.hhi == pytest.approx(sum(share * share for share in shares) * 10_000)
    assert totals.top5_share == pytest.approx(1.0)
    assert totals.gdp_usd_bn == pytest.approx(32000.0)
    assert totals.gdp_year == 2026
    assert totals.gdp_status == "projection"
    assert totals.trade_to_gdp == pytest.approx(2516 / 32000)
    assert len(totals.history) == 24
    assert totals.history[-1].period == "2026-08"
    assert _partner(service.get_network("US"), "MEX").share_of_gdp == pytest.approx(960 / 32000)


def test_mirror_compares_the_partner_report_without_adjusting_either_side(tmp_path):
    service, _ = _service(tmp_path)

    network = service.get_network("US")
    mexico = _partner(network, "MEX").mirror

    assert mexico is not None
    assert mexico.partner_reported_exports == pytest.approx(624.0)
    assert mexico.imports_gap == pytest.approx(624 / 600 - 1)
    assert mexico.exports_gap == pytest.approx(348 / 360 - 1)
    china = _partner(network, "CHN").mirror
    assert china.imports_gap == pytest.approx(432 / 276 - 1)
    # Vietnam no declara su comercio con EE. UU. en el fixture.
    assert _partner(network, "VNM").mirror is None
    assert any("Mirror figures" in caveat for caveat in network.caveats)


def test_partner_context_comes_from_country_compare_for_covered_economies(tmp_path):
    service, _ = _service(tmp_path)

    network = service.get_network("US")
    china = _partner(network, "CHN")

    assert china.country_compare_id == "CN"
    assert [item.label for item in china.context][:2] == ["GDP y/y", "CPI y/y"]
    assert any(item.indicator_id == "weo_current_account" for item in china.context)
    assert _partner(network, "VNM").context == []


def test_eu_view_leaves_out_trade_between_member_states(tmp_path):
    service, _ = _service(tmp_path)

    network = service.get_network("EU")

    assert network.reporter.flag_code == "EU"
    assert [partner.partner_code for partner in network.partners] == ["USA", "CHN"]
    assert network.totals.total == pytest.approx((48 + 36 + 19 + 59) * 12)
    assert network.totals.gdp_usd_bn == pytest.approx(22000.0)
    assert any("trade between member states is left out" in caveat for caveat in network.caveats)
    # El total publicado menos el intra-UE cuadra con la suma de socios: sin aviso.
    assert network.warnings == []
    usa = _partner(network, "USA").mirror
    assert usa.partner_reported_imports == pytest.approx(600.0)
    assert usa.exports_gap == pytest.approx(600 / 576 - 1)


def test_a_published_world_total_that_disagrees_with_its_partners_is_flagged(tmp_path):
    fetcher = TradeFetcher(imts={"USA.": _xml(_usa_series(world_factor=1.8)), ".USA.": _xml(_usa_mirror())})
    service, _ = _service(tmp_path, fetcher)

    network = service.get_network("US")

    assert network.totals.total == pytest.approx(2516.0)
    assert any("differs from the sum of its partners by up to +80%" in warning for warning in network.warnings)


def test_unavailable_imts_shows_no_values_and_names_the_source(tmp_path):
    service, _ = _service(tmp_path, TradeFetcher(fail={"api.imf.org"}))

    network = service.get_network("US")

    assert network.partners == []
    assert network.totals.total is None
    assert any("IMF IMTS" in warning for warning in network.warnings)
    assert service.build_summary("US") is None


def test_snapshot_summary_uses_reporter_flows_only(tmp_path):
    service, fetcher = _service(tmp_path, with_context=False)

    summary = service.build_summary("EU")

    assert summary is not None
    assert summary.region == "EU"
    assert summary.source_provider == "imf"
    assert [row.partner_code for row in summary.partners] == ["USA", "CHN"]
    assert summary.partners[0].total_trade_value_display == "$1.01tn"
    assert summary.partners[1].total_trade_value_display == "$936.0bn"
    assert not any(".G998." in call for call in fetcher.calls if "api.imf.org" in call)


def test_usd_formatting_uses_true_minus_and_trillions():
    assert format_usd_bn(380.25) == "$380.2bn"
    assert format_usd_bn(-163.5) == "−$163.5bn"
    assert format_usd_bn(1210.0) == "$1.21tn"
    assert format_usd_bn(4.5) == "$4.50bn"
    assert format_usd_bn(None) is None


# ── API ─────────────────────────────────────────────────────────────────────


def _client(tmp_path, service: TradePartnerService) -> TestClient:
    runtime = build_runtime(
        mock_mode=True,
        cache_dir=tmp_path / "runtime-cache",
        history_dir=tmp_path / "data",
        sample_data_dir="sample_data",
    )
    runtime.macro_service.trade_partner_service = service
    return TestClient(create_app(runtime))


def test_trade_partners_route_serves_the_network(tmp_path):
    service, _ = _service(tmp_path)
    client = _client(tmp_path, service)

    response = client.get("/macro/trade-partners", params={"reporter": "us", "partners": 3})

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["reporter"]["reporter_id"] == "US"
    assert [row["partner_code"] for row in payload["partners"]] == ["MEX", "CAN", "CHN"]
    assert payload["partners"][0]["history"][-1]["period"] == "2026-08"
    assert {row["reporter_id"] for row in payload["reporters"]} >= {"US", "EU", "CN", "WORLD"}
    assert payload["totals"]["partner_count"] == 5


def test_trade_partners_route_validates_the_reporter(tmp_path):
    service, _ = _service(tmp_path)
    client = _client(tmp_path, service)

    assert client.get("/macro/trade-partners", params={"reporter": "US;DROP"}).status_code == 422
    assert client.get("/macro/trade-partners", params={"partners": 99}).status_code == 422


def test_runtime_trade_partners_degrade_offline_without_placeholder_values(tmp_path):
    runtime = build_runtime(
        mock_mode=True,
        cache_dir=tmp_path / "runtime-cache",
        history_dir=tmp_path / "data",
        sample_data_dir="sample_data",
    )
    client = TestClient(create_app(runtime))

    response = client.get("/macro/trade-partners", params={"reporter": "EU"})

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["partners"] == []
    assert payload["warnings"]
