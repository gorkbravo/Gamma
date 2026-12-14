"""Macro › Trade Partners V2: red de comercio de bienes de una economía con datos oficiales.

Fuente principal: FMI, International Trade in Goods (IMTS, antes DOTS), mensual, en dólares.
Sobre ella este módulo calcula, para la economía declarante y cada socio:

- exportaciones, importaciones, total y saldo de los últimos 12 meses publicados, con la
  variación frente a los 12 meses anteriores;
- la cuota de cada socio en el comercio de bienes de la declarante, la concentración (índice
  Herfindahl-Hirschman) y la cuota de los cinco primeros;
- el comercio con cada socio en % del PIB nominal de la declarante (FMI WEO, NGDPD);
- el espejo: lo que el socio declara sobre la misma relación. Las dos versiones difieren por
  valoración (las importaciones son CIF y las exportaciones FOB), por fechas de registro y por
  reexportaciones; Gamma muestra la diferencia, no la interpreta;
- el contexto macro del socio (tipo oficial, IPC, PIB, paro, cuenta corriente) tomado de
  Country Compare cuando el socio está en su universo.

Para la UE se muestra solo el comercio extra-UE: el FMI incluye en el agregado los flujos entre
Estados miembros, que no son comercio exterior de la Unión. Nada se rellena: un socio sin datos
en la ventana no aparece, y un dato parcial lo dice.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from src.application.macro_country_compare import (
    COUNTRY_UNIVERSE,
    CountryCompareRequest,
    CountryCompareService,
)
from src.models.macro import (
    MacroCountryProviderStatus,
    MacroTradeContextItem,
    MacroTradeMirror,
    MacroTradeMonth,
    MacroTradeNetwork,
    MacroTradePartnerLink,
    MacroTradePartnerRow,
    MacroTradePartnerSummary,
    MacroTradeReporter,
    MacroTradeTotals,
)
from src.services.country_codes import EU27_ISO3, country_name, is_country_code, iso2_for
from src.services.country_macro_adapters import (
    IMFTradeAdapter,
    IMFWeoAdapter,
    IMTS_EU,
    IMTS_EXPORTS,
    IMTS_IMPORTS,
    IMTS_WORLD,
    OfficialDatasetResult,
    OfficialSeries,
    imts_series_key,
    weo_observation_status,
    weo_vintage_year,
)
from src.utils.time import now_utc


logger = logging.getLogger(__name__)

_BILLION = 1_000_000_000.0
_WINDOW_MONTHS = 12
_HISTORY_MONTHS = 24
_DEFAULT_PARTNER_LIMIT = 20
_SUMMARY_PARTNER_LIMIT = 8
# Desvío tolerado entre el total mundial publicado y la suma de socios antes de avisar.
_PUBLISHED_TOTAL_TOLERANCE = 0.05


@dataclass(frozen=True)
class _ReporterSpec:
    reporter_id: str
    label: str
    imts_code: str
    flag_code: str
    weo_code: str
    is_aggregate: bool = False
    country_compare_id: str | None = None
    # Socios que no cuentan como comercio exterior (miembros de la UE para la UE).
    internal_partners: frozenset[str] = frozenset()
    # Código IMTS del agregado que suma esos flujos internos, para restarlo del total mundial.
    internal_aggregate: str | None = None


TRADE_REPORTERS: tuple[_ReporterSpec, ...] = (
    _ReporterSpec("US", "United States", "USA", "US", "USA", country_compare_id="US"),
    _ReporterSpec(
        "EU", "European Union", IMTS_EU, "EU", "EU", is_aggregate=True,
        internal_partners=EU27_ISO3, internal_aggregate=IMTS_EU,
    ),
    _ReporterSpec("CN", "China", "CHN", "CN", "CHN", country_compare_id="CN"),
    _ReporterSpec("JP", "Japan", "JPN", "JP", "JPN", country_compare_id="JP"),
    _ReporterSpec("DE", "Germany", "DEU", "DE", "DEU", country_compare_id="DE"),
    _ReporterSpec("GB", "United Kingdom", "GBR", "GB", "GBR", country_compare_id="GB"),
    _ReporterSpec("FR", "France", "FRA", "FR", "FRA", country_compare_id="FR"),
    _ReporterSpec("IT", "Italy", "ITA", "IT", "ITA", country_compare_id="IT"),
    _ReporterSpec("ES", "Spain", "ESP", "ES", "ESP", country_compare_id="ES"),
    _ReporterSpec("CA", "Canada", "CAN", "CA", "CAN", country_compare_id="CA"),
    _ReporterSpec("MX", "Mexico", "MEX", "MX", "MEX", country_compare_id="MX"),
    _ReporterSpec("KR", "South Korea", "KOR", "KR", "KOR", country_compare_id="KR"),
    _ReporterSpec("IN", "India", "IND", "IN", "IND", country_compare_id="IN"),
    _ReporterSpec("BR", "Brazil", "BRA", "BR", "BRA", country_compare_id="BR"),
    _ReporterSpec("AU", "Australia", "AUS", "AU", "AUS", country_compare_id="AU"),
    _ReporterSpec("CH", "Switzerland", "CHE", "CH", "CHE", country_compare_id="CH"),
    _ReporterSpec("WORLD", "World", IMTS_WORLD, "WORLD", "WEOWORLD", is_aggregate=True),
)
REPORTER_BY_ID: dict[str, _ReporterSpec] = {spec.reporter_id: spec for spec in TRADE_REPORTERS}
# Regiones del resto de Macro -> economía declarante.
REGION_TO_REPORTER = {"US": "US", "EU": "EU", "Global": "WORLD"}

# Socio (ISO3) -> economía de Country Compare, para el contexto macro.
_COUNTRY_COMPARE_BY_ISO3: dict[str, str] = {
    profile.imf_code: profile.country_id
    for profile in COUNTRY_UNIVERSE
    if profile.imf_code and not profile.is_aggregate
}

# Indicadores de Country Compare que se muestran como contexto del socio, en este orden.
_CONTEXT_INDICATORS: tuple[tuple[str, str], ...] = (
    ("gdp_yoy", "GDP y/y"),
    ("cpi_yoy", "CPI y/y"),
    ("policy_rate", "Policy rate"),
    ("unemployment", "Unemployment"),
    ("weo_current_account", "Current account"),
)


@dataclass(frozen=True)
class _Flow:
    """Suma de 12 meses de un flujo, con los meses que la cubren."""

    value: float | None
    months: int


class TradePartnerService:
    def __init__(
        self,
        *,
        trade_adapter: IMFTradeAdapter | None = None,
        weo_adapter: IMFWeoAdapter | None = None,
        country_compare_service: CountryCompareService | None = None,
        clock: Callable[[], datetime] = now_utc,
        max_workers: int = 3,
    ) -> None:
        self.trade_adapter = trade_adapter
        self.weo_adapter = weo_adapter
        self.country_compare_service = country_compare_service
        self._clock = clock
        self._max_workers = max(1, max_workers)

    # ── API pública ──

    def get_network(
        self,
        reporter_id: str = "US",
        *,
        partner_limit: int = _DEFAULT_PARTNER_LIMIT,
        include_mirror: bool = True,
        include_context: bool = True,
        force_refresh: bool = False,
    ) -> MacroTradeNetwork:
        spec = REPORTER_BY_ID.get(str(reporter_id or "").upper()) or REPORTER_BY_ID["US"]
        partner_limit = max(1, min(int(partner_limit), 40))
        flows, mirror, gdp = self._load_sources(
            spec, include_mirror=include_mirror, force_refresh=force_refresh
        )
        warnings: list[str] = []
        for result in (flows, mirror, gdp):
            if result is not None:
                warnings.extend(result.warnings)

        months = _window_months(flows, spec)
        if flows is None or not flows.series or months is None:
            return self._empty_network(spec, flows=flows, mirror=mirror, gdp=gdp, warnings=warnings)
        window, prior = months

        partners_by_code = _partner_codes(flows, spec)
        rows: list[dict] = []
        for code in partners_by_code:
            exports = _sum_series(flows.get(imts_series_key(spec.imts_code, IMTS_EXPORTS, code)), window)
            imports = _sum_series(flows.get(imts_series_key(spec.imts_code, IMTS_IMPORTS, code)), window)
            if not exports.months and not imports.months:
                continue
            total = (exports.value or 0.0) + (imports.value or 0.0)
            if total <= 0:
                continue
            rows.append({"code": code, "exports": exports, "imports": imports, "total": total})

        # Totales: suma de los socios país. El total "mundo" que publica el FMI no siempre
        # cuadra con sus socios (en 2026 el de China casi duplicaba la suma); se contrasta y,
        # si se desvía, se avisa en lugar de usarlo.
        monthly = _monthly_partner_totals(flows, spec, partners_by_code)
        exports_total = _sum_months(monthly, window, 0)
        imports_total = _sum_months(monthly, window, 1)
        exports_prior = _sum_months(monthly, prior, 0)
        imports_prior = _sum_months(monthly, prior, 1)
        total_trade = (exports_total or 0.0) + (imports_total or 0.0)
        warnings.extend(_published_total_check(flows, spec, monthly, window))

        rows.sort(key=lambda row: row["total"], reverse=True)
        shares = [row["total"] / total_trade for row in rows] if total_trade > 0 else []
        hhi = sum(share * share for share in shares) * 10_000 if shares else None
        top5_share = sum(shares[:5]) if shares else None

        gdp_value, gdp_year, gdp_status = _gdp_for(gdp, spec, window[-1])
        top_rows = rows[:partner_limit]
        context_by_code = (
            self._partner_context([row["code"] for row in top_rows], force_refresh=force_refresh)
            if include_context
            else {}
        )
        if include_context and self.country_compare_service is None:
            warnings.append("Partner macro context is not configured; Country Compare sources are unavailable.")

        partners: list[MacroTradePartnerLink] = []
        retrieved_at = flows.retrieved_at
        for rank, row in enumerate(top_rows, start=1):
            code = row["code"]
            exports: _Flow = row["exports"]
            imports: _Flow = row["imports"]
            exports_prev = _sum_series(flows.get(imts_series_key(spec.imts_code, IMTS_EXPORTS, code)), prior)
            imports_prev = _sum_series(flows.get(imts_series_key(spec.imts_code, IMTS_IMPORTS, code)), prior)
            total = row["total"]
            total_prev = (
                (exports_prev.value or 0.0) + (imports_prev.value or 0.0)
                if _full(exports_prev) and _full(imports_prev)
                else None
            )
            months_covered = min(exports.months, imports.months) if exports.months and imports.months else max(exports.months, imports.months)
            partners.append(
                MacroTradePartnerLink(
                    partner_code=code,
                    flag_code=iso2_for(code),
                    partner_name=country_name(code),
                    rank=rank,
                    exports=_to_bn(exports.value),
                    imports=_to_bn(imports.value),
                    total=_to_bn(total),
                    balance=_to_bn((exports.value or 0.0) - (imports.value or 0.0)),
                    share_of_total=(total / total_trade) if total_trade > 0 else None,
                    exports_yoy=_yoy(exports, exports_prev),
                    imports_yoy=_yoy(imports, imports_prev),
                    total_yoy=(total / total_prev - 1.0) if total_prev and _full(exports) and _full(imports) else None,
                    share_of_gdp=(_to_bn(total) / gdp_value) if gdp_value else None,
                    months_covered=months_covered,
                    history=_history(flows, spec.imts_code, code, window[-1]),
                    mirror=_mirror(mirror, spec, code, exports, imports, window) if include_mirror else None,
                    context=context_by_code.get(code, []),
                    country_compare_id=_COUNTRY_COMPARE_BY_ISO3.get(code),
                    source_provider="imf",
                    retrieved_at=retrieved_at,
                    origin=f"imf.imts:{spec.imts_code}.{IMTS_EXPORTS}+{IMTS_IMPORTS}.{code}.M",
                    transformation_note=(
                        "Sum of the last 12 published months of exports (FOB) and imports (CIF) as reported by "
                        f"{spec.label}; values in USD billions."
                    ),
                )
            )

        listed_exports = sum((row["exports"].value or 0.0) for row in top_rows)
        listed_imports = sum((row["imports"].value or 0.0) for row in top_rows)
        totals = MacroTradeTotals(
            exports=_to_bn(exports_total),
            imports=_to_bn(imports_total),
            total=_to_bn(total_trade) if total_trade > 0 else None,
            balance=_to_bn((exports_total or 0.0) - (imports_total or 0.0)) if total_trade > 0 else None,
            exports_yoy=_ratio_change(exports_total, exports_prior),
            imports_yoy=_ratio_change(imports_total, imports_prior),
            total_yoy=_ratio_change(
                total_trade if total_trade > 0 else None,
                ((exports_prior or 0.0) + (imports_prior or 0.0)) if exports_prior and imports_prior else None,
            ),
            gdp_usd_bn=gdp_value,
            gdp_year=gdp_year,
            gdp_status=gdp_status,
            trade_to_gdp=(_to_bn(total_trade) / gdp_value) if gdp_value and total_trade > 0 else None,
            partner_count=len(rows),
            top5_share=top5_share,
            hhi=hhi,
            rest_exports=_to_bn(max(0.0, (exports_total or 0.0) - listed_exports)) if exports_total else None,
            rest_imports=_to_bn(max(0.0, (imports_total or 0.0) - listed_imports)) if imports_total else None,
            history=_monthly_history(monthly, window[-1]),
        )
        return MacroTradeNetwork(
            reporter=_reporter_model(spec),
            reporters=[_reporter_model(item) for item in TRADE_REPORTERS],
            window_start=window[0],
            window_end=window[-1],
            window_label=f"12 months to {_month_label(window[-1])}",
            totals=totals,
            partners=partners,
            providers=_provider_statuses(flows, mirror, gdp),
            warnings=_unique(warnings),
            caveats=_caveats(spec, include_mirror=include_mirror),
            methodology=_methodology(spec),
            source_provider="imf",
            retrieved_at=retrieved_at,
            origin=f"macro_trade_partners.{spec.reporter_id.lower()}",
            transformation_note=(
                "Gamma sums the last 12 published months of IMF IMTS monthly goods trade and ranks partners by "
                "exports plus imports. Shares, concentration and % of GDP are Gamma calculations."
            ),
        )

    def build_summary(self, region: str, *, force_refresh: bool = False) -> MacroTradePartnerSummary | None:
        """Resumen ligero para el snapshot de Macro: solo los flujos de la declarante."""

        reporter_id = REGION_TO_REPORTER.get(region, "US")
        network = self.get_network(
            reporter_id,
            partner_limit=_SUMMARY_PARTNER_LIMIT,
            include_mirror=False,
            include_context=False,
            force_refresh=force_refresh,
        )
        if not network.partners:
            return None
        rows = [
            MacroTradePartnerRow(
                partner_code=partner.partner_code,
                partner_name=partner.partner_name,
                rank=partner.rank,
                export_value=partner.exports,
                import_value=partner.imports,
                total_trade_value=partner.total,
                trade_balance=partner.balance,
                share_of_total=partner.share_of_total,
                export_value_display=format_usd_bn(partner.exports),
                import_value_display=format_usd_bn(partner.imports),
                total_trade_value_display=format_usd_bn(partner.total),
                trade_balance_display=format_usd_bn(partner.balance),
                share_of_total_display=_format_share(partner.share_of_total),
                interpretation=None,
                source_provider=partner.source_provider,
                retrieved_at=partner.retrieved_at,
                origin=partner.origin,
                transformation_note=partner.transformation_note,
            )
            for partner in network.partners
        ]
        reporter = network.reporter
        return MacroTradePartnerSummary(
            region=region,
            headline=f"{reporter.label} goods trade partners",
            summary=(
                f"{reporter.label} goods trade by partner from IMF IMTS, {network.window_label}; partners ranked by "
                "exports plus imports."
            ),
            partners=rows,
            caveats=list(network.caveats),
            research_focus=(
                "Compare partner concentration against FX, commodity, inflation and policy shocks before treating a "
                "macro move as purely domestic."
            ),
            source_provider="imf",
            retrieved_at=network.retrieved_at,
            origin=network.origin,
            transformation_note=network.transformation_note,
        )

    # ── Carga ──

    def _load_sources(
        self,
        spec: _ReporterSpec,
        *,
        include_mirror: bool,
        force_refresh: bool,
    ) -> tuple[OfficialDatasetResult | None, OfficialDatasetResult | None, OfficialDatasetResult | None]:
        if self.trade_adapter is None:
            return None, None, None
        trade = self.trade_adapter
        jobs: dict[str, Callable[[], OfficialDatasetResult]] = {
            "flows": lambda: trade.get_reporter_flows(spec.imts_code, force_refresh=force_refresh),
        }
        if include_mirror:
            jobs["mirror"] = lambda: trade.get_counterpart_flows(spec.imts_code, force_refresh=force_refresh)
        if self.weo_adapter is not None:
            weo = self.weo_adapter
            jobs["gdp"] = lambda: weo.get_indicator("NGDPD", force_refresh=force_refresh)
        results: dict[str, OfficialDatasetResult | None] = {}
        with ThreadPoolExecutor(max_workers=self._max_workers) as pool:
            futures = {name: pool.submit(job) for name, job in jobs.items()}
            for name, future in futures.items():
                try:
                    results[name] = future.result()
                except Exception as exc:  # pragma: no cover - los adaptadores ya degradan solos
                    logger.warning("Trade partner source %s failed: %s", name, exc)
                    results[name] = None
        return results.get("flows"), results.get("mirror"), results.get("gdp")

    def _partner_context(self, partner_codes: list[str], *, force_refresh: bool) -> dict[str, list[MacroTradeContextItem]]:
        service = self.country_compare_service
        ids = [_COUNTRY_COMPARE_BY_ISO3[code] for code in partner_codes if code in _COUNTRY_COMPARE_BY_ISO3]
        if service is None or not ids:
            return {}
        try:
            matrix = service.get_matrix(
                CountryCompareRequest(country_ids=ids, base_country_id=ids[0], force_refresh=force_refresh)
            )
        except Exception as exc:  # pragma: no cover - el servicio ya degrada por fuente
            logger.warning("Partner macro context failed: %s", exc)
            return {}
        cells = {(cell.country_id, cell.indicator_id): cell for cell in matrix.cells}
        labels = dict(_CONTEXT_INDICATORS)
        context: dict[str, list[MacroTradeContextItem]] = {}
        for code in partner_codes:
            country_id = _COUNTRY_COMPARE_BY_ISO3.get(code)
            if country_id is None:
                continue
            items: list[MacroTradeContextItem] = []
            for indicator_id, label in _CONTEXT_INDICATORS:
                cell = cells.get((country_id, indicator_id))
                if cell is None:
                    continue
                items.append(
                    MacroTradeContextItem(
                        indicator_id=indicator_id,
                        label=labels[indicator_id],
                        value=cell.value,
                        display=cell.display if cell.value is not None else "N/A",
                        period=cell.period,
                        status=cell.status,
                        note=cell.status_note,
                        source_provider=cell.source_provider,
                    )
                )
            context[code] = items
        return context

    def _empty_network(
        self,
        spec: _ReporterSpec,
        *,
        flows: OfficialDatasetResult | None,
        mirror: OfficialDatasetResult | None,
        gdp: OfficialDatasetResult | None,
        warnings: list[str],
    ) -> MacroTradeNetwork:
        if self.trade_adapter is None:
            warnings = [*warnings, "The IMF IMTS adapter is not configured; no trade values are shown."]
        elif not warnings:
            warnings = [*warnings, f"IMF IMTS returned no monthly goods trade for {spec.label}."]
        return MacroTradeNetwork(
            reporter=_reporter_model(spec),
            reporters=[_reporter_model(item) for item in TRADE_REPORTERS],
            window_start=None,
            window_end=None,
            window_label="No published window",
            totals=MacroTradeTotals(),
            partners=[],
            providers=_provider_statuses(flows, mirror, gdp),
            warnings=_unique(warnings),
            caveats=_caveats(spec, include_mirror=mirror is not None),
            methodology=_methodology(spec),
            source_provider="imf",
            retrieved_at=flows.retrieved_at if flows is not None else None,
            origin=f"macro_trade_partners.{spec.reporter_id.lower()}",
            transformation_note="No trade values are shown because the official source returned none.",
        )


# ── Cálculos ────────────────────────────────────────────────────────────────


def _window_months(flows: OfficialDatasetResult | None, spec: _ReporterSpec) -> tuple[list[str], list[str]] | None:
    """Últimos 12 meses publicados y los 12 anteriores.

    El final de la ventana es el último mes del total mundial de la declarante (lo que el FMI
    considera publicado); si falta, el último mes de cualquier serie.
    """

    if flows is None or not flows.series:
        return None
    candidates = [
        flows.get(imts_series_key(spec.imts_code, IMTS_EXPORTS, IMTS_WORLD)),
        flows.get(imts_series_key(spec.imts_code, IMTS_IMPORTS, IMTS_WORLD)),
    ]
    ends = [series.latest.period for series in candidates if series is not None and series.latest is not None]
    if len(ends) == 2:
        end = min(ends)
    else:
        latest = [series.latest.period for series in flows.series.values() if series.latest is not None]
        if not latest:
            return None
        end = max(latest)
    if not _is_month(end):
        return None
    window = [_shift_month(end, -offset) for offset in range(_WINDOW_MONTHS - 1, -1, -1)]
    prior = [_shift_month(month, -_WINDOW_MONTHS) for month in window]
    return window, prior


def _partner_codes(flows: OfficialDatasetResult, spec: _ReporterSpec) -> list[str]:
    codes: set[str] = set()
    prefix = f"{spec.imts_code}|"
    for key in flows.series:
        if not key.startswith(prefix):
            continue
        counterpart = key.rsplit("|", 1)[-1]
        if not is_country_code(counterpart) or counterpart == spec.imts_code:
            continue
        if counterpart in spec.internal_partners:
            continue
        codes.add(counterpart)
    return sorted(codes)


def _sum_series(series: OfficialSeries | None, months: list[str]) -> _Flow:
    if series is None:
        return _Flow(None, 0)
    wanted = set(months)
    values = [obs.value for obs in series.observations if obs.period in wanted]
    if not values:
        return _Flow(None, 0)
    return _Flow(sum(values), len(values))


def _monthly_partner_totals(
    flows: OfficialDatasetResult,
    spec: _ReporterSpec,
    partner_codes: list[str],
) -> dict[str, tuple[float, float]]:
    """Exportaciones e importaciones de la declarante por mes, sumando sus socios país."""

    totals: dict[str, list[float]] = {}
    for code in partner_codes:
        for position, indicator in enumerate((IMTS_EXPORTS, IMTS_IMPORTS)):
            series = flows.get(imts_series_key(spec.imts_code, indicator, code))
            if series is None:
                continue
            for obs in series.observations:
                totals.setdefault(obs.period, [0.0, 0.0])[position] += obs.value
    return {period: (values[0], values[1]) for period, values in totals.items()}


def _sum_months(monthly: dict[str, tuple[float, float]], months: list[str], position: int) -> float | None:
    """Suma de un flujo en la ventana; None si falta algún mes (no se compara un año incompleto)."""

    if not all(month in monthly for month in months):
        return None
    return sum(monthly[month][position] for month in months)


def _monthly_history(monthly: dict[str, tuple[float, float]], end: str) -> list[MacroTradeMonth]:
    months = [_shift_month(end, -offset) for offset in range(_HISTORY_MONTHS - 1, -1, -1)]
    return [
        MacroTradeMonth(period=month, exports=_to_bn(monthly[month][0]), imports=_to_bn(monthly[month][1]))
        for month in months
        if month in monthly
    ]


def _published_total_check(
    flows: OfficialDatasetResult,
    spec: _ReporterSpec,
    monthly: dict[str, tuple[float, float]],
    window: list[str],
) -> list[str]:
    """Contrasta el total "mundo" publicado con la suma de socios; avisa si se aleja más de un 5 %."""

    worst: tuple[float, str] | None = None
    flagged: list[str] = []
    for position, indicator in enumerate((IMTS_EXPORTS, IMTS_IMPORTS)):
        world = flows.get(imts_series_key(spec.imts_code, indicator, IMTS_WORLD))
        if world is None:
            continue
        internal = (
            flows.get(imts_series_key(spec.imts_code, indicator, spec.internal_aggregate))
            if spec.internal_aggregate
            else None
        )
        internal_by_month = {obs.period: obs.value for obs in internal.observations} if internal else {}
        for obs in world.observations:
            if obs.period not in window or obs.period not in monthly:
                continue
            published = obs.value - internal_by_month.get(obs.period, 0.0)
            partner_sum = monthly[obs.period][position]
            if partner_sum <= 0:
                continue
            gap = published / partner_sum - 1.0
            if abs(gap) > _PUBLISHED_TOTAL_TOLERANCE:
                flagged.append(obs.period)
                if worst is None or abs(gap) > abs(worst[0]):
                    worst = (gap, obs.period)
    if worst is None:
        return []
    months = sorted(set(flagged))
    span = months[0] if len(months) == 1 else f"{months[0]} to {months[-1]}"
    return [
        f"IMF IMTS: the published world total for {spec.label} differs from the sum of its partners by up to "
        f"{worst[0] * 100:+.0f}% ({span}); Gamma uses the partner sum."
    ]


def _mirror(
    mirror: OfficialDatasetResult | None,
    spec: _ReporterSpec,
    partner: str,
    exports: _Flow,
    imports: _Flow,
    window: list[str],
) -> MacroTradeMirror | None:
    """Lo que declara el socio: sus exportaciones a la declarante y sus importaciones desde ella."""

    if mirror is None or not mirror.series:
        return None
    partner_exports = _sum_series(mirror.get(imts_series_key(partner, IMTS_EXPORTS, spec.imts_code)), window)
    partner_imports = _sum_series(mirror.get(imts_series_key(partner, IMTS_IMPORTS, spec.imts_code)), window)
    if not partner_exports.months and not partner_imports.months:
        return None
    # Brecha de cada flujo: versión del socio frente a la de la declarante.
    imports_gap = (
        partner_exports.value / imports.value - 1.0
        if _full(partner_exports) and _full(imports) and imports.value
        else None
    )
    exports_gap = (
        partner_imports.value / exports.value - 1.0
        if _full(partner_imports) and _full(exports) and exports.value
        else None
    )
    partial = not (_full(partner_exports) and _full(partner_imports))
    return MacroTradeMirror(
        partner_reported_exports=_to_bn(partner_exports.value),
        partner_reported_imports=_to_bn(partner_imports.value),
        imports_gap=imports_gap,
        exports_gap=exports_gap,
        note=(
            f"{country_name(partner)} reports fewer than 12 months in this window." if partial else None
        ),
    )


def _history(flows: OfficialDatasetResult, reporter: str, counterpart: str, end: str) -> list[MacroTradeMonth]:
    exports = flows.get(imts_series_key(reporter, IMTS_EXPORTS, counterpart))
    imports = flows.get(imts_series_key(reporter, IMTS_IMPORTS, counterpart))
    exports_by_month = {obs.period: obs.value for obs in exports.observations} if exports else {}
    imports_by_month = {obs.period: obs.value for obs in imports.observations} if imports else {}
    months = [_shift_month(end, -offset) for offset in range(_HISTORY_MONTHS - 1, -1, -1)]
    history: list[MacroTradeMonth] = []
    for month in months:
        exp = exports_by_month.get(month)
        imp = imports_by_month.get(month)
        if exp is None and imp is None:
            continue
        history.append(MacroTradeMonth(period=month, exports=_to_bn(exp), imports=_to_bn(imp)))
    return history


def _gdp_for(
    gdp: OfficialDatasetResult | None,
    spec: _ReporterSpec,
    window_end: str,
) -> tuple[float | None, int | None, str | None]:
    """PIB nominal (miles de millones de USD) del año en que acaba la ventana, o del anterior."""

    if gdp is None:
        return None, None, None
    series = gdp.get(spec.weo_code)
    if series is None:
        return None, None, None
    vintage_year = weo_vintage_year(gdp.vintage)
    end_year = int(window_end[:4])
    for year in (end_year, end_year - 1):
        observation = series.value_for_period(str(year))
        if observation is not None and observation.value:
            status = weo_observation_status(year, vintage_year)
            return observation.value, year, {"F": "projection", "E": "estimate"}.get(status, "ok")
    return None, None, None


def _yoy(current: _Flow, previous: _Flow) -> float | None:
    if not (_full(current) and _full(previous)) or not previous.value:
        return None
    return (current.value or 0.0) / previous.value - 1.0


def _ratio_change(current: float | None, previous: float | None) -> float | None:
    if current is None or not previous:
        return None
    return current / previous - 1.0


def _full(flow: _Flow) -> bool:
    return flow.value is not None and flow.months >= _WINDOW_MONTHS


def _to_bn(value: float | None) -> float | None:
    return None if value is None else value / _BILLION


# ── Modelos de salida ───────────────────────────────────────────────────────


def _reporter_model(spec: _ReporterSpec) -> MacroTradeReporter:
    return MacroTradeReporter(
        reporter_id=spec.reporter_id,
        label=spec.label,
        imts_code=spec.imts_code,
        flag_code=spec.flag_code,
        is_aggregate=spec.is_aggregate,
        country_compare_id=spec.country_compare_id,
    )


def _provider_statuses(*results: OfficialDatasetResult | None) -> list[MacroCountryProviderStatus]:
    labels = {
        0: "IMF IMTS, as reported",
        1: "IMF IMTS, partner reports (mirror)",
        2: "IMF WEO nominal GDP",
    }
    statuses: list[MacroCountryProviderStatus] = []
    for index, result in enumerate(results):
        if result is None:
            continue
        statuses.append(
            MacroCountryProviderStatus(
                provider=result.provider,
                label=labels.get(index, result.label),
                dataset=result.dataset,
                freshness=result.freshness,
                retrieved_at=result.retrieved_at,
                vintage=result.vintage,
                url=result.url,
                warnings=list(result.warnings),
            )
        )
    return statuses


def _caveats(spec: _ReporterSpec, *, include_mirror: bool) -> list[str]:
    caveats = [
        "Goods only: services trade is not in IMF IMTS.",
        "IMF IMTS series mix data reported by national authorities with IMF staff estimates for countries that do not report.",
        "Imports are valued CIF and exports FOB, so a country's imports from a partner normally exceed the partner's reported exports by a few percent.",
    ]
    if spec.internal_partners:
        caveats.append(
            "European Union: trade between member states is left out; partners and totals are extra-EU trade."
        )
    if spec.reporter_id == "WORLD":
        caveats.append(
            "World: exports to a partner are all reporters' exports to it, so the ranking shows the largest traders, and the balance is the mirror image of each partner's own balance."
        )
    if include_mirror:
        caveats.append(
            "Mirror figures are the partner's own report of the same flows. Gaps reflect valuation, timing, re-exports and reporting differences; Gamma shows them without adjusting either side."
        )
    return caveats


def _methodology(spec: _ReporterSpec) -> list[str]:
    return [
        f"Values: sum of the last 12 published months of {spec.label}'s goods exports (FOB) and imports (CIF) with each partner, in USD billions.",
        "Change: the same sum against the 12 months before; shown only when both windows have all 12 months.",
        "Totals: the sum of all country partners"
        + (" outside the EU" if spec.internal_partners else "")
        + "; IMF 'not specified' areas are left out (usually under 2%). The IMF's published world total is checked against it.",
        "Share: partner trade over that total. Concentration is the Herfindahl-Hirschman index of the shares (0–10,000).",
        "% of GDP: partner trade over the reporter's nominal GDP in US dollars from the IMF WEO, for the year the window ends.",
        "Partner context comes from Country Compare (BIS, OECD, Eurostat, IMF WEO) for economies in its universe.",
    ]


# ── Formato y utilidades ────────────────────────────────────────────────────


def format_usd_bn(value: float | None) -> str | None:
    """"$380.3bn", "−$163.5bn", "$1.21tn"; None sin dato."""

    if value is None:
        return None
    sign = "−" if value < 0 else ""
    magnitude = abs(value)
    if magnitude >= 1000:
        return f"{sign}${magnitude / 1000:.2f}tn"
    if magnitude >= 10:
        return f"{sign}${magnitude:.1f}bn"
    return f"{sign}${magnitude:.2f}bn"


def _format_share(value: float | None) -> str | None:
    return None if value is None else f"{value * 100:.1f}%"


def _month_label(period: str) -> str:
    names = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    if not _is_month(period):
        return period
    return f"{names[int(period[5:7]) - 1]} {period[:4]}"


def _is_month(period: str | None) -> bool:
    return bool(period) and len(period) == 7 and period[4] == "-" and period[:4].isdigit() and period[5:].isdigit()


def _shift_month(period: str, months: int) -> str:
    index = int(period[:4]) * 12 + int(period[5:7]) - 1 + months
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result
