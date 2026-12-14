"""Macro › Country Compare V2: matriz de economías con series oficiales en vivo.

Sustituye las cifras fijas de la primera pasada por lecturas del FMI (WEO), la OCDE, el BIS y
Eurostat. Reglas de integridad que este módulo aplica:

- Cada celda conserva su periodo, frecuencia, estado del proveedor y origen. Dos lecturas
  "últimas" pueden no ser del mismo mes; la celda lo dice.
- Una lectura que va más de seis meses por detrás de la más reciente de su columna se muestra,
  pero queda fuera de la mediana y del ranking.
- Las columnas del WEO usan el mismo año para todas las economías; los años desde el de la
  edición son proyecciones del FMI y se marcan como tales.
- Nada se rellena: una economía que la fuente no cubre aparece como "no cubierta" con su motivo.
- Mediana, rango y z-score describen solo la cesta elegida; no son un modelo estadístico.
"""

from __future__ import annotations

import logging
import statistics
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Callable, Iterable, Sequence

from src.models.macro import (
    MacroCountryCompareCell,
    MacroCountryCompareMatrix,
    MacroCountryCompareRow,
    MacroCountryCompareSummary,
    MacroCountryHistory,
    MacroCountryHistoryPoint,
    MacroCountryHistorySeries,
    MacroCountryIndicator,
    MacroCountryIndicatorStats,
    MacroCountryProfile,
    MacroCountryProviderStatus,
)
from src.services.country_macro_adapters import (
    OECD_CPI_YOY,
    OECD_GDP_YOY,
    OECD_UNEMPLOYMENT,
    BISPolicyRateAdapter,
    EurostatHicpAdapter,
    IMFWeoAdapter,
    OECDSdmxAdapter,
    OfficialDatasetResult,
    OfficialSeries,
    weo_vintage_year,
)
from src.utils.time import now_utc


logger = logging.getLogger(__name__)


# ── Universo de economías ───────────────────────────────────────────────────

COUNTRY_UNIVERSE: tuple[MacroCountryProfile, ...] = (
    MacroCountryProfile("US", "United States", "G7", "USD", "Federal Reserve", imf_code="USA", oecd_code="USA", bis_code="US"),
    MacroCountryProfile(
        "EA", "Euro area", "Euro area", "EUR", "European Central Bank", is_aggregate=True,
        imf_code="EURO", oecd_code="EA", bis_code="XM", eurostat_code="EA",
    ),
    MacroCountryProfile("DE", "Germany", "Euro area", "EUR", "European Central Bank", imf_code="DEU", oecd_code="DEU", eurostat_code="DE", euro_member=True),
    MacroCountryProfile("FR", "France", "Euro area", "EUR", "European Central Bank", imf_code="FRA", oecd_code="FRA", eurostat_code="FR", euro_member=True),
    MacroCountryProfile("IT", "Italy", "Euro area", "EUR", "European Central Bank", imf_code="ITA", oecd_code="ITA", eurostat_code="IT", euro_member=True),
    MacroCountryProfile("ES", "Spain", "Euro area", "EUR", "European Central Bank", imf_code="ESP", oecd_code="ESP", eurostat_code="ES", euro_member=True),
    MacroCountryProfile("GB", "United Kingdom", "G7", "GBP", "Bank of England", imf_code="GBR", oecd_code="GBR", bis_code="GB"),
    MacroCountryProfile("JP", "Japan", "G7", "JPY", "Bank of Japan", imf_code="JPN", oecd_code="JPN", bis_code="JP"),
    MacroCountryProfile("CA", "Canada", "G7", "CAD", "Bank of Canada", imf_code="CAN", oecd_code="CAN", bis_code="CA"),
    MacroCountryProfile("AU", "Australia", "Other advanced", "AUD", "Reserve Bank of Australia", imf_code="AUS", oecd_code="AUS", bis_code="AU"),
    MacroCountryProfile("CH", "Switzerland", "Other advanced", "CHF", "Swiss National Bank", imf_code="CHE", oecd_code="CHE", bis_code="CH"),
    MacroCountryProfile("KR", "Korea", "Other advanced", "KRW", "Bank of Korea", imf_code="KOR", oecd_code="KOR", bis_code="KR"),
    MacroCountryProfile("CN", "China", "Emerging", "CNY", "People's Bank of China", imf_code="CHN", oecd_code="CHN", bis_code="CN"),
    MacroCountryProfile("IN", "India", "Emerging", "INR", "Reserve Bank of India", imf_code="IND", oecd_code="IND", bis_code="IN"),
    MacroCountryProfile("BR", "Brazil", "Emerging", "BRL", "Banco Central do Brasil", imf_code="BRA", oecd_code="BRA", bis_code="BR"),
    MacroCountryProfile("MX", "Mexico", "Emerging", "MXN", "Banco de México", imf_code="MEX", oecd_code="MEX", bis_code="MX"),
    MacroCountryProfile("WORLD", "World (IMF)", "Aggregate", None, None, is_aggregate=True, imf_code="WEOWORLD"),
)
COUNTRY_BY_ID: dict[str, MacroCountryProfile] = {profile.country_id: profile for profile in COUNTRY_UNIVERSE}
DEFAULT_BASKET: tuple[str, ...] = tuple(profile.country_id for profile in COUNTRY_UNIVERSE if profile.country_id != "WORLD")
COUNTRY_PRESETS: dict[str, list[str]] = {
    "All": list(DEFAULT_BASKET),
    "G7": ["US", "DE", "FR", "IT", "GB", "JP", "CA"],
    "Majors": ["US", "EA", "GB", "JP", "CA", "AU", "CH"],
    "Euro area": ["EA", "DE", "FR", "IT", "ES"],
    "Emerging": ["CN", "IN", "BR", "MX", "KR"],
}
# Regiones del resto de Macro -> economía de la matriz.
REGION_TO_COUNTRY = {"US": "US", "EU": "EA", "Global": "WORLD"}
_ECB_BIS_CODE = "XM"


# ── Indicadores ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _IndicatorSpec:
    indicator_id: str
    label: str
    short_label: str
    block: str
    category: str
    unit: str
    decimals: int
    frequency_label: str
    source_provider: str
    dataset: str
    description: str
    imf_code: str | None = None
    derived: bool = False
    # Desfase (días) respecto a la lectura más reciente de la columna a partir del cual la
    # celda se marca "lagging". Pasados _STATS_EXCLUSION_DAYS, sale de la mediana y el ranking.
    lagging_days: int = 62


_STATS_EXCLUSION_DAYS = 183
_MIN_RANK_COUNT = 3
_MIN_ZSCORE_COUNT = 5

INDICATOR_SPECS: tuple[_IndicatorSpec, ...] = (
    _IndicatorSpec(
        "policy_rate", "Policy rate", "Policy rate", "latest", "policy", "pct", 2, "Latest decision",
        "bis", "BIS WS_CBPOL",
        "Central bank policy rate as compiled by the BIS: the latest daily print, month-end history.",
        lagging_days=45,
    ),
    _IndicatorSpec(
        "cpi_yoy", "Headline inflation, latest", "CPI y/y", "latest", "inflation", "pct", 1, "Monthly",
        "oecd", "OECD Prices / Eurostat HICP",
        "Headline consumer prices, change over the same period a year earlier. HICP for the euro area and its members, national CPI elsewhere.",
    ),
    _IndicatorSpec(
        "real_policy_rate", "Real policy rate (ex post)", "Real rate", "latest", "policy", "pct", 2, "Derived",
        "gamma", "Gamma (BIS − CPI)",
        "Policy rate minus the latest headline inflation print. Ex post: it subtracts past inflation, not expected inflation.",
        derived=True,
    ),
    _IndicatorSpec(
        "unemployment", "Unemployment rate, latest", "Unemp.", "latest", "labor", "pct", 1, "Monthly",
        "oecd", "OECD Labour statistics",
        "Harmonised unemployment rate, ages 15 and over, seasonally adjusted.",
    ),
    _IndicatorSpec(
        "gdp_yoy", "Real GDP growth, latest quarter", "GDP y/y", "latest", "growth", "pct", 1, "Quarterly",
        "oecd", "OECD Quarterly National Accounts",
        "Real GDP, seasonally adjusted, growth over the same quarter a year earlier.",
        lagging_days=100,
    ),
    _IndicatorSpec(
        "weo_gdp", "Real GDP growth", "GDP", "weo", "growth", "pct", 1, "Annual",
        "imf", "IMF WEO", "Annual percent change in real GDP.", imf_code="NGDP_RPCH",
    ),
    _IndicatorSpec(
        "weo_cpi", "Inflation, average consumer prices", "CPI avg", "weo", "inflation", "pct", 1, "Annual",
        "imf", "IMF WEO", "Annual percent change in the average consumer price index.", imf_code="PCPIPCH",
    ),
    _IndicatorSpec(
        "weo_unemployment", "Unemployment rate", "Unemp.", "weo", "labor", "pct", 1, "Annual",
        "imf", "IMF WEO", "Unemployed persons as a percent of the labour force (national definitions).", imf_code="LUR",
    ),
    _IndicatorSpec(
        "weo_current_account", "Current account balance", "Curr. acct", "weo", "external", "pct_gdp", 1, "Annual",
        "imf", "IMF WEO", "Current account balance, percent of GDP.", imf_code="BCA_NGDPD",
    ),
    _IndicatorSpec(
        "weo_fiscal_balance", "General government net lending/borrowing", "Fiscal bal.", "weo", "fiscal", "pct_gdp", 1, "Annual",
        "imf", "IMF WEO", "Revenue minus total expenditure of general government, percent of GDP.", imf_code="GGXCNL_NGDP",
    ),
    _IndicatorSpec(
        "weo_gov_debt", "General government gross debt", "Gross debt", "weo", "fiscal", "pct_gdp", 1, "Annual",
        "imf", "IMF WEO", "General government gross debt, percent of GDP.", imf_code="GGXWDG_NGDP",
    ),
)
SPEC_BY_ID: dict[str, _IndicatorSpec] = {spec.indicator_id: spec for spec in INDICATOR_SPECS}

_STATIC_CAVEATS = (
    "Latest prints are each economy's most recent release, so months and quarters can differ across a column. "
    "A print more than six months behind the newest in its column is shown but left out of the median and ranks.",
    "Euro area members share the ECB policy rate (the BIS euro area series). The BIS reports the US rate as the midpoint of the Federal Reserve target range.",
    "Inflation is HICP (Eurostat) for the euro area and its members and national CPI (OECD) elsewhere; the indices differ in coverage, such as owner-occupied housing.",
    "The real policy rate subtracts a backward-looking inflation print from a current rate. It is not an ex-ante real rate.",
    "Medians, ranks and z-scores describe the selected basket only and change when economies are added or removed. "
    "They are research prompts, not a statistical model.",
)


@dataclass(frozen=True)
class CountryCompareRequest:
    country_ids: tuple[str, ...] = ()
    base_country_id: str = "US"
    weo_year: int | None = None
    force_refresh: bool = False


@dataclass
class _Datasets:
    results: dict[str, OfficialDatasetResult] = field(default_factory=dict)

    def get(self, key: str) -> OfficialDatasetResult | None:
        return self.results.get(key)


class CountryCompareService:
    def __init__(
        self,
        *,
        imf_adapter: IMFWeoAdapter | None = None,
        oecd_adapter: OECDSdmxAdapter | None = None,
        bis_adapter: BISPolicyRateAdapter | None = None,
        eurostat_adapter: EurostatHicpAdapter | None = None,
        clock: Callable[[], datetime] = now_utc,
        max_workers: int = 6,
    ) -> None:
        self.imf_adapter = imf_adapter
        self.oecd_adapter = oecd_adapter
        self.bis_adapter = bis_adapter
        self.eurostat_adapter = eurostat_adapter
        self._clock = clock
        self._max_workers = max(1, max_workers)

    # ── API pública ──

    def get_matrix(self, request: CountryCompareRequest) -> MacroCountryCompareMatrix:
        basket = self._normalize_basket(request.country_ids)
        base_id = request.base_country_id if request.base_country_id in COUNTRY_BY_ID else basket[0]
        if base_id not in basket:
            basket = [base_id, *basket]
        datasets = self._load_datasets(
            dataset_keys=_dataset_keys_for(INDICATOR_SPECS),
            force_refresh=request.force_refresh,
        )
        weo_vintage = self._weo_vintage(datasets)
        vintage_year = weo_vintage_year(weo_vintage) or (self._clock().year)
        weo_year_options = [vintage_year - 2, vintage_year - 1, vintage_year, vintage_year + 1]
        weo_year = request.weo_year if request.weo_year in weo_year_options else vintage_year - 1

        all_cells = self._build_all_cells(datasets, weo_year=weo_year, vintage_year=vintage_year)
        cells: list[MacroCountryCompareCell] = []
        stats: list[MacroCountryIndicatorStats] = []
        for spec in INDICATOR_SPECS:
            column = [all_cells[(country_id, spec.indicator_id)] for country_id in basket if (country_id, spec.indicator_id) in all_cells]
            column_cells, column_stats = _rank_column(spec, column, base_id=base_id)
            cells.extend(column_cells)
            stats.append(column_stats)

        indicators = [
            self._indicator_model(spec, datasets=datasets, weo_year=weo_year, vintage_year=vintage_year, weo_vintage=weo_vintage)
            for spec in INDICATOR_SPECS
        ]
        providers = self._provider_statuses(datasets)
        warnings = _unique([warning for status in providers for warning in status.warnings])
        retrieved = [status.retrieved_at for status in providers if status.retrieved_at is not None]
        caveats = list(_STATIC_CAVEATS)
        caveats.insert(
            1,
            f"IMF WEO columns use {weo_year} for every economy, from the {weo_vintage or 'latest available WEO'}. "
            f"Years from {vintage_year} are IMF projections; {vintage_year - 1} may include staff estimates.",
        )
        return MacroCountryCompareMatrix(
            base_country_id=base_id,
            country_ids=basket,
            countries=[COUNTRY_BY_ID[country_id] for country_id in basket],
            available_countries=list(COUNTRY_UNIVERSE),
            presets={name: list(ids) for name, ids in COUNTRY_PRESETS.items()},
            indicators=indicators,
            cells=cells,
            stats=stats,
            providers=providers,
            weo_year=weo_year,
            weo_year_options=weo_year_options,
            weo_vintage=weo_vintage,
            warnings=warnings,
            caveats=caveats,
            methodology=[f"{spec.label}: {spec.description}" for spec in INDICATOR_SPECS],
            source_provider="official",
            retrieved_at=min(retrieved) if retrieved else None,
            origin="macro_country_compare.matrix",
            transformation_note=(
                "Official series from the IMF WEO, OECD, BIS and Eurostat, normalized to one row per economy. "
                "Values are as published; Gamma derives only the real policy rate, basket medians, ranks and gaps."
            ),
        )

    def get_history(
        self,
        indicator_id: str,
        country_ids: Sequence[str],
        *,
        force_refresh: bool = False,
        years: int = 6,
    ) -> MacroCountryHistory | None:
        spec = SPEC_BY_ID.get(indicator_id)
        if spec is None:
            return None
        basket = self._normalize_basket(country_ids)[:8]
        datasets = self._load_datasets(dataset_keys=_dataset_keys_for([spec]), force_refresh=force_refresh)
        start = datetime(self._clock().year - max(1, min(years, 30)), 1, 1)
        weo_vintage = self._weo_vintage(datasets)
        vintage_year = weo_vintage_year(weo_vintage)
        series_rows: list[MacroCountryHistorySeries] = []
        for country_id in basket:
            profile = COUNTRY_BY_ID[country_id]
            points, frequency, provider, origin, note = self._history_points(
                spec, profile, datasets, start=start, vintage_year=vintage_year
            )
            series_rows.append(
                MacroCountryHistorySeries(
                    country_id=country_id,
                    label=profile.label,
                    frequency=frequency,
                    points=points,
                    source_provider=provider,
                    origin=origin,
                    note=note,
                )
            )
        providers = self._provider_statuses(datasets)
        retrieved = [status.retrieved_at for status in providers if status.retrieved_at is not None]
        return MacroCountryHistory(
            indicator_id=spec.indicator_id,
            label=spec.label,
            unit=spec.unit,
            series=series_rows,
            vintage=weo_vintage if spec.block == "weo" else None,
            warnings=_unique([warning for status in providers for warning in status.warnings]),
            source_provider=spec.source_provider,
            retrieved_at=min(retrieved) if retrieved else None,
            origin=f"macro_country_compare.history.{spec.indicator_id}",
            transformation_note=(
                "Observations as published, without filling gaps. WEO points from the edition year onward are IMF projections."
                if spec.block == "weo"
                else (
                    "Monthly policy rate (month end) minus the inflation print of the same month; months without both are skipped."
                    if spec.derived
                    else "Observations as published, without filling gaps or converting frequency."
                )
            ),
        )

    def build_pair_summary(
        self,
        *,
        base_region: str,
        comparison_region: str,
        force_refresh: bool = False,
    ) -> MacroCountryCompareSummary:
        """Resumen base-contra-comparación para el snapshot de Macro (US, EU -> zona euro, Global -> mundo)."""

        base_id = REGION_TO_COUNTRY.get(base_region, "US")
        comparison_id = REGION_TO_COUNTRY.get(comparison_region, "EA" if base_id != "EA" else "US")
        uses_world = "WORLD" in (base_id, comparison_id)
        row_specs = (
            [("real_gdp_growth", "weo_gdp"), ("inflation", "weo_cpi"), ("unemployment", "weo_unemployment"),
             ("current_account", "weo_current_account"), ("gov_debt", "weo_gov_debt")]
            if uses_world
            else [("policy_rate", "policy_rate"), ("inflation", "cpi_yoy"), ("real_gdp_growth", "gdp_yoy"),
                  ("unemployment", "unemployment"), ("current_account", "weo_current_account"), ("gov_debt", "weo_gov_debt")]
        )
        specs = [SPEC_BY_ID[indicator_id] for _metric, indicator_id in row_specs]
        datasets = self._load_datasets(dataset_keys=_dataset_keys_for(specs), force_refresh=force_refresh)
        weo_vintage = self._weo_vintage(datasets)
        vintage_year = weo_vintage_year(weo_vintage) or self._clock().year
        weo_year = vintage_year - 1
        all_cells = self._build_all_cells(datasets, weo_year=weo_year, vintage_year=vintage_year, specs=specs)
        base_label = COUNTRY_BY_ID[base_id].label
        comparison_label = COUNTRY_BY_ID[comparison_id].label
        rows: list[MacroCountryCompareRow] = []
        for metric_id, indicator_id in row_specs:
            spec = SPEC_BY_ID[indicator_id]
            base_cell = all_cells.get((base_id, indicator_id))
            comparison_cell = all_cells.get((comparison_id, indicator_id))
            base_value = base_cell.value if base_cell else None
            comparison_value = comparison_cell.value if comparison_cell else None
            gap = base_value - comparison_value if base_value is not None and comparison_value is not None else None
            label = spec.label if spec.block == "latest" else f"{spec.label} ({weo_year}, WEO)"
            rows.append(
                MacroCountryCompareRow(
                    metric_id=metric_id,
                    label=label,
                    base_region=base_region,
                    comparison_region=comparison_region,
                    base_value=base_value,
                    comparison_value=comparison_value,
                    gap_value=gap,
                    unit=spec.unit,
                    base_value_display=base_cell.display if base_cell and base_value is not None else None,
                    comparison_value_display=comparison_cell.display if comparison_cell and comparison_value is not None else None,
                    gap_display=_format_gap(gap) if gap is not None else None,
                    interpretation=_pair_interpretation(spec, base_label, comparison_label, base_cell, comparison_cell, gap),
                    source_provider=spec.source_provider,
                    retrieved_at=_min_datetime(
                        [cell.retrieved_at for cell in (base_cell, comparison_cell) if cell is not None]
                    ),
                    origin=f"macro_country_compare.pair.{base_id.lower()}_vs_{comparison_id.lower()}.{indicator_id}",
                    transformation_note=spec.description,
                    base_period=base_cell.period if base_cell else None,
                    comparison_period=comparison_cell.period if comparison_cell else None,
                )
            )
        providers = self._provider_statuses(datasets)
        retrieved = [status.retrieved_at for status in providers if status.retrieved_at is not None]
        covered = sum(1 for row in rows if row.gap_value is not None)
        caveats = [
            "Each row compares official prints; the two sides can refer to different months or quarters (see each period).",
            "Gaps are research prompts, not a statistical model. Country Compare shows the full basket, ranks and history.",
        ]
        if uses_world:
            caveats.insert(0, "World is an IMF aggregate, so every row uses the IMF WEO for one year.")
        caveats.extend(_unique([warning for status in providers for warning in status.warnings])[:4])
        return MacroCountryCompareSummary(
            base_region=base_region,
            comparison_region=comparison_region,
            headline=f"{base_label} versus {comparison_label}",
            summary=(
                f"{covered} of {len(rows)} official comparisons are available for {base_label} and {comparison_label}"
                + (f" (IMF WEO {weo_year} for the annual rows)." if any(spec.block == 'weo' for spec in specs) else ".")
            ),
            rows=rows,
            caveats=caveats,
            research_focus="Start with gaps that disagree with market pricing, then drill back into Cross-Asset, Rates & Policy, or Events / Regimes.",
            source_provider="official",
            retrieved_at=min(retrieved) if retrieved else None,
            origin=f"macro_country_compare.pair.{base_id.lower()}_vs_{comparison_id.lower()}",
            transformation_note="Base-versus-comparison rows taken from the Country Compare matrix (IMF WEO, OECD, BIS, Eurostat).",
        )

    # ── Carga de fuentes ──

    def _load_datasets(self, *, dataset_keys: Iterable[str], force_refresh: bool) -> _Datasets:
        keys = sorted(set(dataset_keys))
        tasks: dict[str, Callable[[], OfficialDatasetResult]] = {}
        oecd_areas = sorted({profile.oecd_code for profile in COUNTRY_UNIVERSE if profile.oecd_code})
        bis_areas = sorted({profile.bis_code for profile in COUNTRY_UNIVERSE if profile.bis_code})
        eurostat_areas = sorted({profile.eurostat_code for profile in COUNTRY_UNIVERSE if profile.eurostat_code})
        for key in keys:
            if key == "bis" and self.bis_adapter is not None:
                tasks[key] = lambda: self.bis_adapter.get_policy_rates(bis_areas, force_refresh=force_refresh)
            elif key == "eurostat:hicp" and self.eurostat_adapter is not None:
                tasks[key] = lambda: self.eurostat_adapter.get_hicp_yoy(eurostat_areas, force_refresh=force_refresh)
            elif key.startswith("oecd:") and self.oecd_adapter is not None:
                query = {"cpi_yoy": OECD_CPI_YOY, "unemployment": OECD_UNEMPLOYMENT, "gdp_yoy": OECD_GDP_YOY}[key.split(":", 1)[1]]
                tasks[key] = (lambda query=query: self.oecd_adapter.get_dataset(query, oecd_areas, force_refresh=force_refresh))
            elif key.startswith("imf:") and self.imf_adapter is not None:
                code = key.split(":", 1)[1]
                tasks[key] = (lambda code=code: self.imf_adapter.get_indicator(code, force_refresh=force_refresh))
        results: dict[str, OfficialDatasetResult] = {}
        if not tasks:
            return _Datasets(results)
        # La primera petición al FMI carga también los metadatos (edición del WEO): se hace
        # antes de abrir el resto en paralelo para no pedirlos seis veces con la caché fría.
        imf_keys = [key for key in tasks if key.startswith("imf:")]
        if imf_keys:
            results[imf_keys[0]] = _safe_call(tasks.pop(imf_keys[0]), imf_keys[0])
        with ThreadPoolExecutor(max_workers=min(self._max_workers, max(1, len(tasks)))) as pool:
            futures = {key: pool.submit(_safe_call, task, key) for key, task in tasks.items()}
            for key, future in futures.items():
                results[key] = future.result()
        return _Datasets(results)

    def _weo_vintage(self, datasets: _Datasets) -> str | None:
        for key in sorted(datasets.results):
            if key.startswith("imf:"):
                vintage = datasets.results[key].vintage
                if vintage:
                    return vintage
        return None

    # ── Celdas ──

    def _build_all_cells(
        self,
        datasets: _Datasets,
        *,
        weo_year: int,
        vintage_year: int,
        specs: Sequence[_IndicatorSpec] = INDICATOR_SPECS,
    ) -> dict[tuple[str, str], MacroCountryCompareCell]:
        cells: dict[tuple[str, str], MacroCountryCompareCell] = {}
        spec_ids = {spec.indicator_id for spec in specs}
        needed = set(spec_ids)
        if "real_policy_rate" in needed:
            needed |= {"policy_rate", "cpi_yoy"}
        for spec in INDICATOR_SPECS:
            if spec.indicator_id not in needed or spec.derived:
                continue
            column: dict[str, MacroCountryCompareCell] = {}
            for profile in COUNTRY_UNIVERSE:
                if spec.block == "weo":
                    column[profile.country_id] = self._weo_cell(spec, profile, datasets, weo_year=weo_year, vintage_year=vintage_year)
                else:
                    column[profile.country_id] = self._latest_cell(spec, profile, datasets)
            if spec.block == "latest":
                column = _mark_lagging(spec, column)
            for country_id, cell in column.items():
                cells[(country_id, spec.indicator_id)] = cell
        if "real_policy_rate" in needed:
            spec = SPEC_BY_ID["real_policy_rate"]
            for profile in COUNTRY_UNIVERSE:
                cells[(profile.country_id, spec.indicator_id)] = _real_rate_cell(
                    spec,
                    profile,
                    cells.get((profile.country_id, "policy_rate")),
                    cells.get((profile.country_id, "cpi_yoy")),
                )
        return {key: cell for key, cell in cells.items() if key[1] in spec_ids}

    def _latest_cell(self, spec: _IndicatorSpec, profile: MacroCountryProfile, datasets: _Datasets) -> MacroCountryCompareCell:
        flags: list[str] = []
        note: str | None = None
        if spec.indicator_id == "policy_rate":
            dataset = datasets.get("bis")
            code = profile.bis_code or (_ECB_BIS_CODE if profile.euro_member else None)
            if profile.euro_member:
                flags.append("ecb_rate")
                note = "Euro area member: the ECB deposit facility rate applies."
            if code is None:
                return _missing_cell(spec, profile, "not_covered", "The BIS policy-rate dataset does not cover this economy.")
            series = dataset.get(code) if dataset else None
        elif spec.indicator_id == "cpi_yoy":
            series = None
            dataset = None
            if profile.eurostat_code:
                dataset = datasets.get("eurostat:hicp")
                series = dataset.get(profile.eurostat_code) if dataset else None
                if series is not None:
                    flags.append("hicp")
            if series is None and profile.oecd_code:
                dataset = datasets.get("oecd:cpi_yoy")
                series = dataset.get(profile.oecd_code) if dataset else None
                if series is not None and profile.eurostat_code:
                    flags.append("national_cpi")
            if series is None and not profile.oecd_code and not profile.eurostat_code:
                return _missing_cell(spec, profile, "not_covered", "No monthly inflation source is mapped for this economy.")
        else:
            key = f"oecd:{spec.indicator_id}"
            dataset = datasets.get(key)
            if not profile.oecd_code:
                return _missing_cell(spec, profile, "not_covered", f"The OECD does not publish this series for {profile.label}.")
            series = dataset.get(profile.oecd_code) if dataset else None
        if series is None or series.latest is None:
            if dataset is None or dataset.freshness == "unavailable":
                reason = (dataset.warnings[0] if dataset and dataset.warnings else "The source could not be reached.")
                return _missing_cell(spec, profile, "unavailable", reason)
            alternative = " The IMF WEO column has an annual figure." if spec.indicator_id in {"unemployment", "cpi_yoy", "gdp_yoy"} else ""
            return _missing_cell(
                spec,
                profile,
                "not_covered",
                f"{_provider_name(series.provider if series else spec.source_provider)} does not publish this series for {profile.label}.{alternative}",
            )
        observation = series.latest
        frequency = observation.frequency or series.frequency
        status, status_note = _status_from_provider(observation.status)
        if frequency == "Q" and spec.frequency_label == "Monthly":
            flags.append("quarterly")
        return MacroCountryCompareCell(
            country_id=profile.country_id,
            indicator_id=spec.indicator_id,
            value=observation.value,
            display=_format_value(observation.value, spec),
            period=observation.period,
            period_end=observation.period_end,
            frequency=frequency,
            status=status,
            status_note=_join_notes(note, status_note),
            flags=flags,
            source_provider=series.provider,
            retrieved_at=dataset.retrieved_at if dataset else None,
            origin=series.series_key,
            transformation_note=series.methodology,
        )

    def _weo_cell(
        self,
        spec: _IndicatorSpec,
        profile: MacroCountryProfile,
        datasets: _Datasets,
        *,
        weo_year: int,
        vintage_year: int,
    ) -> MacroCountryCompareCell:
        dataset = datasets.get(f"imf:{spec.imf_code}")
        if not profile.imf_code:
            return _missing_cell(spec, profile, "not_covered", "Not covered by the IMF WEO.")
        if dataset is None or dataset.freshness == "unavailable":
            reason = dataset.warnings[0] if dataset and dataset.warnings else "The IMF WEO could not be reached."
            return _missing_cell(spec, profile, "unavailable", reason)
        series = dataset.get(profile.imf_code)
        observation = series.value_for_period(str(weo_year)) if series else None
        if series is None or observation is None:
            return _missing_cell(spec, profile, "not_covered", f"The IMF WEO has no {weo_year} value for {profile.label}.")
        status = "projection" if observation.status == "F" else ("estimate" if observation.status == "E" else "ok")
        status_note = (
            f"IMF projection ({dataset.vintage or 'WEO'})."
            if status == "projection"
            else ("Latest WEO historical year; may be a staff estimate." if status == "estimate" else None)
        )
        return MacroCountryCompareCell(
            country_id=profile.country_id,
            indicator_id=spec.indicator_id,
            value=observation.value,
            display=_format_value(observation.value, spec),
            period=observation.period,
            period_end=observation.period_end,
            frequency="A",
            status=status,
            status_note=status_note,
            flags=["aggregate"] if profile.is_aggregate else [],
            source_provider="imf",
            retrieved_at=dataset.retrieved_at,
            origin=series.series_key,
            transformation_note=dataset.vintage,
        )

    def _indicator_model(
        self,
        spec: _IndicatorSpec,
        *,
        datasets: _Datasets,
        weo_year: int,
        vintage_year: int,
        weo_vintage: str | None,
    ) -> MacroCountryIndicator:
        if spec.block == "weo":
            dataset = datasets.get(f"imf:{spec.imf_code}")
            return MacroCountryIndicator(
                indicator_id=spec.indicator_id,
                label=spec.label,
                short_label=spec.short_label,
                block=spec.block,
                category=spec.category,
                unit=spec.unit,
                decimals=spec.decimals,
                frequency_label=spec.frequency_label,
                source_provider=spec.source_provider,
                dataset=f"{spec.dataset} {spec.imf_code}",
                description=spec.description,
                methodology=f"{dataset.label if dataset else spec.label}; {weo_vintage or 'WEO edition unknown'}.",
                vintage=weo_vintage,
                reference_period=str(weo_year),
                is_projection=weo_year >= vintage_year,
            )
        methodology = {
            "policy_rate": "BIS central bank policy rates (WS_CBPOL): latest daily observation; month-end history.",
            "cpi_yoy": f"{OECD_CPI_YOY.methodology} Euro area and members: Eurostat HICP (prc_hicp_minr, ECOICOP ver. 2).",
            "real_policy_rate": "Policy rate (BIS) minus the latest headline inflation print (OECD CPI or Eurostat HICP).",
            "unemployment": OECD_UNEMPLOYMENT.methodology,
            "gdp_yoy": OECD_GDP_YOY.methodology,
        }.get(spec.indicator_id, spec.description)
        return MacroCountryIndicator(
            indicator_id=spec.indicator_id,
            label=spec.label,
            short_label=spec.short_label,
            block=spec.block,
            category=spec.category,
            unit=spec.unit,
            decimals=spec.decimals,
            frequency_label=spec.frequency_label,
            source_provider=spec.source_provider,
            dataset=spec.dataset,
            description=spec.description,
            methodology=methodology,
            derived=spec.derived,
        )

    def _provider_statuses(self, datasets: _Datasets) -> list[MacroCountryProviderStatus]:
        statuses: list[MacroCountryProviderStatus] = []
        imf_results = [result for key, result in sorted(datasets.results.items()) if key.startswith("imf:")]
        for key, result in sorted(datasets.results.items()):
            if key.startswith("imf:"):
                continue
            statuses.append(
                MacroCountryProviderStatus(
                    provider=result.provider,
                    label=result.label,
                    dataset=result.dataset,
                    freshness=result.freshness,
                    retrieved_at=result.retrieved_at,
                    vintage=result.vintage,
                    url=result.url,
                    warnings=list(result.warnings),
                )
            )
        if imf_results:
            order = ("unavailable", "stale", "cached", "live")
            usable = [result.freshness for result in imf_results if result.freshness != "unavailable"]
            freshness = min(usable, key=order.index) if usable else "unavailable"
            if usable and len(usable) < len(imf_results):
                freshness = "stale" if freshness != "stale" else freshness
            retrieved = [result.retrieved_at for result in imf_results if result.retrieved_at is not None]
            statuses.insert(
                0,
                MacroCountryProviderStatus(
                    provider="imf",
                    label="IMF World Economic Outlook",
                    dataset=", ".join(result.dataset for result in imf_results),
                    freshness=freshness,
                    retrieved_at=min(retrieved) if retrieved else None,
                    vintage=next((result.vintage for result in imf_results if result.vintage), None),
                    url=IMFWeoAdapter.BASE_URL,
                    warnings=_unique([warning for result in imf_results for warning in result.warnings]),
                ),
            )
        return statuses

    # ── Historia ──

    def _history_points(
        self,
        spec: _IndicatorSpec,
        profile: MacroCountryProfile,
        datasets: _Datasets,
        *,
        start: datetime,
        vintage_year: int | None,
    ) -> tuple[list[MacroCountryHistoryPoint], str | None, str, str, str | None]:
        if spec.block == "weo":
            dataset = datasets.get(f"imf:{spec.imf_code}")
            series = dataset.get(profile.imf_code) if dataset and profile.imf_code else None
            if series is None:
                return [], "A", "imf", "", "Not covered by the IMF WEO."
            horizon = (vintage_year or self._clock().year) + 2
            points = [
                MacroCountryHistoryPoint(
                    period=observation.period,
                    timestamp=observation.period_end,
                    value=observation.value,
                    is_projection=observation.status == "F",
                    status=observation.status,
                )
                for observation in series.observations
                if observation.period_end >= datetime(start.year - 4, 1, 1) and int(observation.period) <= horizon
            ]
            return points, "A", "imf", series.series_key, None
        if spec.derived:
            policy_series = self._policy_series(profile, datasets)
            cpi_series = self._cpi_series(profile, datasets)
            if policy_series is None or cpi_series is None:
                return [], "M", "gamma", "", "Needs both a policy rate and an inflation series."
            policy_by_month = {
                observation.period_end: observation
                for observation in policy_series.observations
                if (observation.frequency or policy_series.frequency) == "M"
            }
            points = []
            for observation in cpi_series.observations:
                policy = policy_by_month.get(observation.period_end)
                if policy is None or observation.period_end < start:
                    continue
                points.append(
                    MacroCountryHistoryPoint(
                        period=observation.period,
                        timestamp=observation.period_end,
                        value=round(policy.value - observation.value, 4),
                    )
                )
            return points, cpi_series.frequency, "gamma", f"{policy_series.series_key} − {cpi_series.series_key}", None
        if spec.indicator_id == "policy_rate":
            series = self._policy_series(profile, datasets)
        elif spec.indicator_id == "cpi_yoy":
            series = self._cpi_series(profile, datasets)
        else:
            dataset = datasets.get(f"oecd:{spec.indicator_id}")
            series = dataset.get(profile.oecd_code) if dataset and profile.oecd_code else None
        if series is None:
            return [], None, spec.source_provider, "", "Not covered by the source."
        points = [
            MacroCountryHistoryPoint(
                period=observation.period,
                timestamp=observation.period_end,
                value=observation.value,
                status=observation.status,
            )
            for observation in series.observations
            if observation.period_end >= start
        ]
        return points, series.frequency, series.provider, series.series_key, series.methodology

    def _policy_series(self, profile: MacroCountryProfile, datasets: _Datasets) -> OfficialSeries | None:
        dataset = datasets.get("bis")
        code = profile.bis_code or (_ECB_BIS_CODE if profile.euro_member else None)
        return dataset.get(code) if dataset and code else None

    def _cpi_series(self, profile: MacroCountryProfile, datasets: _Datasets) -> OfficialSeries | None:
        if profile.eurostat_code:
            dataset = datasets.get("eurostat:hicp")
            series = dataset.get(profile.eurostat_code) if dataset else None
            if series is not None:
                return series
        dataset = datasets.get("oecd:cpi_yoy")
        return dataset.get(profile.oecd_code) if dataset and profile.oecd_code else None

    @staticmethod
    def _normalize_basket(country_ids: Sequence[str]) -> list[str]:
        basket: list[str] = []
        for raw in country_ids or ():
            country_id = str(raw or "").strip().upper()
            if country_id in COUNTRY_BY_ID and country_id not in basket:
                basket.append(country_id)
        return basket or list(DEFAULT_BASKET)


# ── Funciones auxiliares ────────────────────────────────────────────────────


def _dataset_keys_for(specs: Iterable[_IndicatorSpec]) -> set[str]:
    keys: set[str] = set()
    for spec in specs:
        if spec.block == "weo" and spec.imf_code:
            keys.add(f"imf:{spec.imf_code}")
        elif spec.indicator_id == "policy_rate":
            keys.add("bis")
        elif spec.indicator_id == "cpi_yoy":
            keys |= {"oecd:cpi_yoy", "eurostat:hicp"}
        elif spec.indicator_id == "real_policy_rate":
            keys |= {"bis", "oecd:cpi_yoy", "eurostat:hicp"}
        elif spec.indicator_id in {"unemployment", "gdp_yoy"}:
            keys.add(f"oecd:{spec.indicator_id}")
    return keys


def _safe_call(task: Callable[[], OfficialDatasetResult], key: str) -> OfficialDatasetResult:
    try:
        return task()
    except Exception as exc:  # pragma: no cover - un adaptador nunca debería lanzar, pero se aísla
        logger.warning("Country compare dataset %s failed: %s", key, exc)
        provider = key.split(":", 1)[0]
        return OfficialDatasetResult(
            provider=provider,
            dataset=key,
            label=key,
            freshness="unavailable",
            warnings=(f"{_provider_name(provider)} {key.split(':', 1)[-1]}: the adapter failed ({type(exc).__name__}).",),
        )


def _mark_lagging(spec: _IndicatorSpec, column: dict[str, MacroCountryCompareCell]) -> dict[str, MacroCountryCompareCell]:
    """Marca las lecturas que van por detrás de la más reciente de la columna (todo el universo)."""

    dated = [cell.period_end for cell in column.values() if cell.value is not None and cell.period_end is not None]
    if not dated:
        return column
    newest = max(dated)
    marked: dict[str, MacroCountryCompareCell] = {}
    for country_id, cell in column.items():
        if cell.value is None or cell.period_end is None:
            marked[country_id] = cell
            continue
        lag_days = (newest - cell.period_end).days
        if lag_days > _STATS_EXCLUSION_DAYS:
            marked[country_id] = replace(
                cell,
                status="lagging",
                flags=[*cell.flags, "excluded"],
                status_note=_join_notes(
                    cell.status_note,
                    f"Latest print is {cell.period}, {lag_days // 30} months behind the newest in this column; left out of the median and ranks.",
                ),
            )
        elif lag_days > spec.lagging_days:
            marked[country_id] = replace(
                cell,
                status="lagging" if cell.status == "ok" else cell.status,
                flags=[*cell.flags, "lagging"],
                status_note=_join_notes(cell.status_note, f"Latest print is {cell.period}; newer prints exist for other economies."),
            )
        else:
            marked[country_id] = cell
    return marked


def _real_rate_cell(
    spec: _IndicatorSpec,
    profile: MacroCountryProfile,
    policy: MacroCountryCompareCell | None,
    cpi: MacroCountryCompareCell | None,
) -> MacroCountryCompareCell:
    if policy is None or cpi is None or policy.value is None or cpi.value is None:
        missing = "policy rate" if policy is None or policy.value is None else "inflation print"
        status = "unavailable" if any(cell is not None and cell.status == "unavailable" for cell in (policy, cpi)) else "not_covered"
        return _missing_cell(spec, profile, status, f"Needs a {missing}, which is not available for {profile.label}.")
    # Un tipo real que resta una inflación de hace años al tipo de hoy no describe nada: si
    # cualquiera de los dos datos tiene más de seis meses de retraso, no se deriva.
    stale = [(label, cell) for label, cell in (("policy rate", policy), ("inflation print", cpi)) if "excluded" in cell.flags]
    if stale:
        label, cell = stale[0]
        return _missing_cell(
            spec,
            profile,
            "lagging",
            f"Not derived: the latest {label} is from {cell.period}, more than six months behind the newest in its column.",
            display="Not derived",
        )
    value = policy.value - cpi.value
    flags = ["derived"]
    lagging = "lagging" in cpi.flags or "lagging" in policy.flags
    if lagging:
        flags.append("lagging")
    if "quarterly" in cpi.flags:
        flags.append("quarterly")
    return MacroCountryCompareCell(
        country_id=profile.country_id,
        indicator_id=spec.indicator_id,
        value=value,
        display=_format_value(value, spec),
        period=cpi.period,
        period_end=cpi.period_end,
        frequency=cpi.frequency,
        status="lagging" if lagging else "ok",
        status_note=f"Policy rate {policy.display} ({policy.period}) minus inflation {cpi.display} ({cpi.period}).",
        flags=flags,
        source_provider="gamma",
        retrieved_at=_min_datetime([cell.retrieved_at for cell in (policy, cpi)]),
        origin=f"{policy.origin} − {cpi.origin}",
        transformation_note="Ex post real policy rate: policy rate minus the latest headline inflation print.",
    )


def _rank_column(
    spec: _IndicatorSpec,
    column: list[MacroCountryCompareCell],
    *,
    base_id: str,
) -> tuple[list[MacroCountryCompareCell], MacroCountryIndicatorStats]:
    basket_ids = [cell.country_id for cell in column]
    exclusions = _stats_exclusions(spec, column, basket_ids)
    eligible = [cell for cell in column if cell.value is not None and cell.country_id not in exclusions]
    values = sorted(cell.value for cell in eligible if cell.value is not None)
    count = len(values)
    base_cell = next((cell for cell in column if cell.country_id == base_id), None)
    base_value = base_cell.value if base_cell is not None else None
    median = statistics.median(values) if values else None
    ranked = sorted(eligible, key=lambda cell: cell.value if cell.value is not None else 0.0, reverse=True)
    rank_by_country = {cell.country_id: index + 1 for index, cell in enumerate(ranked)}
    ascending = list(reversed(ranked))
    percentile_by_country = (
        {cell.country_id: index / (count - 1) for index, cell in enumerate(ascending)} if count >= _MIN_RANK_COUNT else {}
    )
    base_in_stats = base_cell is not None and base_cell.value is not None and base_id not in exclusions
    zscore = None
    if base_in_stats and count >= _MIN_ZSCORE_COUNT and base_value is not None:
        spread = statistics.pstdev(values)
        if spread > 0:
            zscore = (base_value - statistics.fmean(values)) / spread
    out: list[MacroCountryCompareCell] = []
    for cell in column:
        in_stats = cell.value is not None and cell.country_id not in exclusions
        gap = cell.value - base_value if cell.value is not None and base_value is not None and cell.country_id != base_id else None
        flag, reason = exclusions.get(cell.country_id, (None, None))
        out.append(
            replace(
                cell,
                in_stats=in_stats,
                flags=cell.flags if flag is None or flag in cell.flags else [*cell.flags, flag],
                status_note=cell.status_note if not reason or (cell.status_note and reason in cell.status_note)
                else _join_notes(cell.status_note, reason),
                rank=rank_by_country.get(cell.country_id) if in_stats and count >= _MIN_RANK_COUNT else None,
                percentile=percentile_by_country.get(cell.country_id) if in_stats else None,
                gap_to_base=gap,
                gap_display=_format_gap(gap) if gap is not None else None,
            )
        )
    newest = max((cell.period_end for cell in column if cell.value is not None and cell.period_end is not None), default=None)
    newest_period = next((cell.period for cell in column if cell.period_end == newest and cell.value is not None), None)
    base_rank = rank_by_country.get(base_id) if base_in_stats and count >= _MIN_RANK_COUNT else None
    base_gap = base_value - median if base_in_stats and base_value is not None and median is not None else None
    stats = MacroCountryIndicatorStats(
        indicator_id=spec.indicator_id,
        count=count,
        median=median,
        minimum=values[0] if values else None,
        maximum=values[-1] if values else None,
        highest_country_id=ranked[0].country_id if ranked else None,
        lowest_country_id=ranked[-1].country_id if ranked else None,
        base_value=base_value,
        base_rank=base_rank,
        base_gap_to_median=base_gap,
        base_zscore=zscore,
        latest_period=newest_period,
        excluded_country_ids=[cell.country_id for cell in column if cell.value is not None and cell.country_id in exclusions],
        summary=_stats_summary(spec, base_id, base_cell, base_in_stats, base_rank, base_gap, median, count),
    )
    return out, stats


def _stats_exclusions(
    spec: _IndicatorSpec,
    column: list[MacroCountryCompareCell],
    basket_ids: list[str],
) -> dict[str, tuple[str, str]]:
    """Celdas que se muestran pero no entran en mediana ni ranking, con su motivo.

    - Lecturas con más de seis meses de retraso (ya marcadas "excluded").
    - El mundo del FMI, que contiene a todas las demás.
    - La zona euro cuando alguno de sus miembros está en la cesta: contaría dos veces a sus miembros.
    - En el tipo oficial, el del BCE cuenta una sola vez: lo representa la zona euro si está en
      la cesta y, si no, el primer miembro.
    """

    exclusions: dict[str, tuple[str, str]] = {}
    members_in_basket = [country_id for country_id in basket_ids if COUNTRY_BY_ID[country_id].euro_member]
    for cell in column:
        if cell.value is None:
            continue
        if "excluded" in cell.flags:
            # La nota de la celda ya explica el motivo (retraso de más de seis meses).
            exclusions[cell.country_id] = ("excluded", "")
        elif cell.country_id == "WORLD":
            exclusions[cell.country_id] = ("aggregate", "IMF world aggregate: shown for reference, not ranked.")
        elif cell.country_id == "EA" and members_in_basket and spec.indicator_id != "policy_rate":
            exclusions[cell.country_id] = (
                "aggregate",
                "Euro area aggregate: shown for reference because member states are in the basket.",
            )
    if spec.indicator_id == "policy_rate":
        euro_cells = [
            cell.country_id for cell in column
            if cell.value is not None and (cell.country_id == "EA" or COUNTRY_BY_ID[cell.country_id].euro_member)
            and cell.country_id not in exclusions
        ]
        representative = "EA" if "EA" in euro_cells else (euro_cells[0] if euro_cells else None)
        for country_id in euro_cells:
            if country_id != representative:
                exclusions[country_id] = (
                    "shared_rate",
                    "The ECB rate counts once in the median and ranks.",
                )
    return exclusions


def _stats_summary(
    spec: _IndicatorSpec,
    base_id: str,
    base_cell: MacroCountryCompareCell | None,
    base_in_stats: bool,
    base_rank: int | None,
    base_gap: float | None,
    median: float | None,
    count: int,
) -> str:
    base_label = COUNTRY_BY_ID[base_id].label if base_id in COUNTRY_BY_ID else base_id
    if base_cell is None or base_cell.value is None:
        return f"{base_label} has no {spec.short_label} reading to compare."
    if count < _MIN_RANK_COUNT:
        return f"{base_label} {base_cell.display}; fewer than {_MIN_RANK_COUNT} comparable readings in this basket."
    if not base_in_stats:
        return f"{base_label} {base_cell.display} ({base_cell.period}) is shown but left out of the basket statistics."
    if base_gap is None or median is None:
        return f"{base_label} {base_cell.display}."
    if abs(base_gap) < 0.05:
        position = f"in line with the basket median ({_format_value(median, spec)})"
    else:
        position = f"{_format_gap(base_gap)} {'above' if base_gap > 0 else 'below'} the basket median ({_format_value(median, spec)})"
    rank_text = f"; {_ordinal(base_rank)} highest of {count}" if base_rank is not None else ""
    return f"{base_label} {base_cell.display} is {position}{rank_text}."


def _pair_interpretation(
    spec: _IndicatorSpec,
    base_label: str,
    comparison_label: str,
    base_cell: MacroCountryCompareCell | None,
    comparison_cell: MacroCountryCompareCell | None,
    gap: float | None,
) -> str:
    if gap is None:
        missing = [
            label for label, cell in ((base_label, base_cell), (comparison_label, comparison_cell))
            if cell is None or cell.value is None
        ]
        reason = next(
            (cell.status_note for cell in (base_cell, comparison_cell) if cell is not None and cell.value is None and cell.status_note),
            None,
        )
        return f"No official {_subject(spec).lower()} reading for {' and '.join(missing)}." + (f" {reason}" if reason else "")
    periods = ""
    if base_cell and comparison_cell and base_cell.period != comparison_cell.period:
        periods = f" ({base_cell.period} vs {comparison_cell.period})"
    if abs(gap) < 0.05:
        return f"{_subject(spec)} is broadly similar in {base_label} and {comparison_label}{periods}."
    direction = "above" if gap > 0 else "below"
    return f"{base_label} sits {_format_gap(abs(gap)).lstrip('+')} {direction} {comparison_label}{periods}."


def _subject(spec: _IndicatorSpec) -> str:
    """Nombre del indicador para una frase ("Headline inflation, latest" -> "Headline inflation")."""

    return spec.label.split(",")[0].split(" (")[0]


def _missing_cell(
    spec: _IndicatorSpec,
    profile: MacroCountryProfile,
    status: str,
    note: str,
    *,
    display: str | None = None,
) -> MacroCountryCompareCell:
    return MacroCountryCompareCell(
        country_id=profile.country_id,
        indicator_id=spec.indicator_id,
        value=None,
        display=display or ("Unavailable" if status == "unavailable" else "Not covered"),
        status=status,
        status_note=note,
        source_provider=spec.source_provider,
        origin=f"macro_country_compare.{spec.indicator_id}.{profile.country_id.lower()}",
    )


def _status_from_provider(status: str | None) -> tuple[str, str | None]:
    code = (status or "").strip().upper()
    if code == "E":
        return "estimate", "The provider marks this observation as estimated."
    if code == "P":
        return "provisional", "The provider marks this observation as provisional."
    if code == "F":
        return "projection", "The provider marks this observation as a forecast."
    return "ok", None


def _format_value(value: float | None, spec: _IndicatorSpec) -> str:
    if value is None:
        return "N/A"
    suffix = "%" if spec.unit == "pct" else "% GDP"
    decimals = spec.decimals
    # El punto medio del rango de la Fed (4.125) necesita la tercera cifra: redondearlo a
    # 4.12 mostraría un tipo que no existe. Solo el tipo oficial: el real es una resta y
    # tres cifras le darían una precisión que no tiene.
    if spec.indicator_id == "policy_rate" and abs(round(value, 3) - round(value, decimals)) > 1e-9:
        decimals = 3
    return f"{value:.{decimals}f}{suffix}"


def _format_gap(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{value:+.2f} pp"


def _ordinal(value: int) -> str:
    if 10 <= value % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th")
    return f"{value}{suffix}"


def _provider_name(provider: str) -> str:
    return {"imf": "The IMF WEO", "oecd": "The OECD", "bis": "The BIS", "eurostat": "Eurostat", "gamma": "Gamma"}.get(provider, provider)


def _join_notes(*notes: str | None) -> str | None:
    parts = [note for note in notes if note]
    return " ".join(parts) if parts else None


def _min_datetime(values: Iterable[datetime | None]) -> datetime | None:
    present = [value for value in values if value is not None]
    return min(present) if present else None


def _unique(values: Iterable[str]) -> list[str]:
    seen: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.append(value)
    return seen


__all__ = [
    "COUNTRY_BY_ID",
    "COUNTRY_PRESETS",
    "COUNTRY_UNIVERSE",
    "CountryCompareRequest",
    "CountryCompareService",
    "DEFAULT_BASKET",
    "INDICATOR_SPECS",
    "REGION_TO_COUNTRY",
]
