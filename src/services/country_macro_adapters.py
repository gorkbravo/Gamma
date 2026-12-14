"""Adaptadores de estadísticas oficiales por país para Macro › Country Compare y Trade Partners.

Fuentes públicas, sin clave:

- FMI, World Economic Outlook, a través de la API DataMapper: anual, con proyecciones.
- OCDE, API SDMX: IPC interanual, paro armonizado y PIB trimestral.
- BIS, dataflow WS_CBPOL: tipos oficiales de los bancos centrales (mensual y diario).
- Eurostat: IPCA de la zona euro (ECOICOP v2), porque la OCDE no publica el agregado.
- FMI, IMTS (antes DOTS): comercio de bienes mensual por socio, para Macro › Trade Partners.

Cada adaptador guarda la respuesta cruda con su hora de descarga. Si la fuente falla, sirve
la última copia con un aviso que nombra la fuente y la antigüedad, hasta un límite por fuente;
pasado ese límite la serie queda vacía con su aviso. Nunca rellena huecos ni inventa valores:
una celda sin dato se muestra como ausente con su motivo.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Iterable, Sequence
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

from src.services.cache import CacheService
from src.utils.time import now_utc
from src.utils.tls import extended_trust_ssl_context, is_certificate_verification_error


logger = logging.getLogger(__name__)

TextFetcher = Callable[[str], str]

OFFICIAL_STATS_USER_AGENT = "Gamma/0.1 read-only official statistics adapter"
_FETCH_TIMEOUT_SECONDS = 30
# Tras un fallo no se vuelve a pedir el mismo recurso durante este intervalo (salvo
# force_refresh): la OCDE limita las descargas por hora y repetir peticiones rechazadas solo
# alarga el bloqueo.
_FAILURE_BACKOFF = timedelta(minutes=15)


class OfficialSourceNoData(RuntimeError):
    """La fuente respondió, pero la consulta no tiene observaciones (p. ej. 404 NoRecordsFound)."""


def default_official_text_fetcher(url: str) -> str:
    """GET con identificación honesta; reintenta con las raíces de certifi si falla el certificado."""

    request = Request(url, headers={"User-Agent": OFFICIAL_STATS_USER_AGENT, "Accept": "*/*"})
    try:
        # Primero por el opener global: en la app es el registrador de uso de proveedores.
        with urlopen(request, timeout=_FETCH_TIMEOUT_SECONDS) as response:
            return response.read().decode("utf-8", "replace")
    except HTTPError as exc:
        if exc.code == 404:
            raise OfficialSourceNoData(f"HTTP 404 for {url}") from exc
        raise
    except Exception as exc:
        if not is_certificate_verification_error(exc):
            raise
    with urlopen(request, timeout=_FETCH_TIMEOUT_SECONDS, context=extended_trust_ssl_context()) as response:
        return response.read().decode("utf-8", "replace")


# ── Modelo común ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class OfficialObservation:
    """Una observación tal como la publica la fuente.

    `period` conserva la etiqueta del proveedor ("2026-11", "2026-Q3", "2025", "2026-12-10");
    `period_end` es el último día del periodo, para ordenar y medir antigüedad.
    `status` es el código de estado del proveedor (A normal, E estimado, P provisional,
    F proyección del FMI). `frequency` solo se rellena cuando difiere de la de la serie (la
    última lectura diaria del BIS sobre un historial mensual).
    """

    period: str
    period_end: datetime
    value: float
    status: str | None = None
    frequency: str | None = None


@dataclass(frozen=True)
class OfficialSeries:
    provider: str
    dataset: str
    series_key: str
    area_code: str
    frequency: str
    unit: str
    observations: tuple[OfficialObservation, ...]
    methodology: str | None = None
    source_label: str | None = None

    @property
    def latest(self) -> OfficialObservation | None:
        return self.observations[-1] if self.observations else None

    def value_for_period(self, period: str) -> OfficialObservation | None:
        for observation in reversed(self.observations):
            if observation.period == period:
                return observation
        return None


@dataclass(frozen=True)
class OfficialDatasetResult:
    """Resultado de una consulta a una fuente oficial, con su estado de frescura.

    `freshness`: live (descargado ahora), cached (copia dentro del TTL), stale (copia caducada
    servida tras un fallo) o unavailable (sin datos utilizables).
    """

    provider: str
    dataset: str
    label: str
    series: dict[str, OfficialSeries] = field(default_factory=dict)
    retrieved_at: datetime | None = None
    freshness: str = "unavailable"
    vintage: str | None = None
    warnings: tuple[str, ...] = ()
    url: str | None = None

    def get(self, area_code: str | None) -> OfficialSeries | None:
        if not area_code:
            return None
        return self.series.get(area_code)

    # El registro de uso de proveedores lee estos dos atributos para clasificar la llamada.
    @property
    def source_provider(self) -> str:
        return self.provider

    @property
    def freshness_label(self) -> str:
        return self.freshness


@dataclass(frozen=True)
class _RawLoad:
    text: str | None
    retrieved_at: datetime | None
    freshness: str
    warnings: tuple[str, ...] = ()


class _CachedOfficialSource:
    """Carga cruda con caché, retroceso tras fallo y copia caducada con aviso."""

    provider = "official"
    display_name = "Official source"

    def __init__(
        self,
        cache: CacheService,
        fetch_text: TextFetcher | None = None,
        *,
        clock: Callable[[], datetime] = now_utc,
    ) -> None:
        self.cache = cache
        self.fetch_text = fetch_text or default_official_text_fetcher
        self._clock = clock
        self._failures: dict[str, datetime] = {}
        self._lock = threading.Lock()

    def _load_raw(
        self,
        cache_key: str,
        url: str,
        *,
        label: str,
        ttl: timedelta,
        stale_limit: timedelta,
        force_refresh: bool,
    ) -> _RawLoad:
        if not force_refresh:
            cached = _cached_payload(self.cache.get_json(cache_key, max_age=ttl))
            if cached is not None:
                return _RawLoad(text=cached[0], retrieved_at=cached[1], freshness="cached")
        now = self._clock()
        with self._lock:
            last_failure = self._failures.get(cache_key)
        if not force_refresh and last_failure is not None and now - last_failure < _FAILURE_BACKOFF:
            return self._fallback(
                cache_key,
                label=label,
                reason="the last request failed moments ago; Gamma waits before asking again",
                stale_limit=stale_limit,
            )
        try:
            text = self.fetch_text(url)
        except OfficialSourceNoData:
            # Respuesta válida sin observaciones: no es un fallo de la fuente.
            self.cache.set_json(cache_key, {"retrieved_at": now.isoformat(), "payload": ""})
            return _RawLoad(text="", retrieved_at=now, freshness="live")
        except Exception as exc:  # pragma: no cover - el tipo concreto depende de la red
            with self._lock:
                self._failures[cache_key] = now
            logger.info("%s request failed: %s", label, exc)
            return self._fallback(cache_key, label=label, reason=_describe_fetch_error(exc), stale_limit=stale_limit)
        with self._lock:
            self._failures.pop(cache_key, None)
        self.cache.set_json(cache_key, {"retrieved_at": now.isoformat(), "payload": text})
        return _RawLoad(text=text, retrieved_at=now, freshness="live")

    def _fallback(self, cache_key: str, *, label: str, reason: str, stale_limit: timedelta) -> _RawLoad:
        stale = _cached_payload(self.cache.get_json(cache_key, max_age=stale_limit))
        if stale is not None:
            age = self._clock() - stale[1]
            return _RawLoad(
                text=stale[0],
                retrieved_at=stale[1],
                freshness="stale",
                warnings=(f"{label}: {reason}; showing the copy retrieved {_format_age(age)} ago.",),
            )
        return _RawLoad(
            text=None,
            retrieved_at=None,
            freshness="unavailable",
            warnings=(f"{label}: {reason}; no stored copy from the last {_format_age(stale_limit)}.",),
        )


# ── FMI: World Economic Outlook (DataMapper) ─────────────────────────────────


class IMFWeoAdapter(_CachedOfficialSource):
    provider = "imf"
    display_name = "IMF World Economic Outlook"
    BASE_URL = "https://www.imf.org/external/datamapper/api/v1"
    # El WEO se publica en abril y octubre: un día de TTL basta y una copia de hasta siete
    # meses sigue siendo la edición vigente o la anterior, cosa que el aviso dice.
    TTL = timedelta(hours=24)
    STALE_LIMIT = timedelta(days=210)

    def get_indicator(self, indicator: str, *, force_refresh: bool = False) -> OfficialDatasetResult:
        indicator = re.sub(r"[^A-Z0-9_]", "", indicator.upper())
        metadata, metadata_warnings = self._indicator_metadata(indicator, force_refresh=force_refresh)
        label = f"IMF WEO {indicator}"
        url = f"{self.BASE_URL}/{indicator}"
        raw = self._load_raw(
            self.cache.make_key("macro", "imf_weo", indicator),
            url,
            label=label,
            ttl=self.TTL,
            stale_limit=self.STALE_LIMIT,
            force_refresh=force_refresh,
        )
        vintage = _optional_text(metadata.get("source"))
        warnings = list(raw.warnings) + metadata_warnings
        series = self._parse_values(raw.text, indicator=indicator, metadata=metadata, vintage=vintage)
        if raw.text is not None and not series:
            warnings.append(f"{label}: the response carried no country values.")
        return OfficialDatasetResult(
            provider=self.provider,
            dataset=f"WEO/{indicator}",
            label=_optional_text(metadata.get("label")) or indicator,
            series=series,
            retrieved_at=raw.retrieved_at,
            freshness=raw.freshness if series else ("unavailable" if raw.text is None else raw.freshness),
            vintage=vintage,
            warnings=tuple(warnings),
            url=url,
        )

    def _indicator_metadata(self, indicator: str, *, force_refresh: bool) -> tuple[dict[str, Any], list[str]]:
        raw = self._load_raw(
            self.cache.make_key("macro", "imf_weo", "indicators"),
            f"{self.BASE_URL}/indicators",
            label="IMF WEO indicator metadata",
            ttl=self.TTL,
            stale_limit=self.STALE_LIMIT,
            force_refresh=force_refresh,
        )
        if not raw.text:
            return {}, list(raw.warnings)
        try:
            payload = json.loads(raw.text)
        except ValueError:
            return {}, ["IMF WEO indicator metadata: the response was not valid JSON."]
        indicators = payload.get("indicators") if isinstance(payload, dict) else None
        entry = indicators.get(indicator) if isinstance(indicators, dict) else None
        return (entry if isinstance(entry, dict) else {}), list(raw.warnings)

    def _parse_values(
        self,
        text: str | None,
        *,
        indicator: str,
        metadata: dict[str, Any],
        vintage: str | None,
    ) -> dict[str, OfficialSeries]:
        if not text:
            return {}
        try:
            payload = json.loads(text)
        except ValueError:
            return {}
        values = payload.get("values") if isinstance(payload, dict) else None
        by_area = values.get(indicator) if isinstance(values, dict) else None
        if not isinstance(by_area, dict):
            return {}
        vintage_year = weo_vintage_year(vintage)
        unit = _optional_text(metadata.get("unit")) or "Percent"
        series: dict[str, OfficialSeries] = {}
        for area_code, year_values in by_area.items():
            if not isinstance(year_values, dict):
                continue
            observations: list[OfficialObservation] = []
            for year_text, raw_value in year_values.items():
                value = _parse_float(raw_value)
                if value is None or not str(year_text).isdigit():
                    continue
                year = int(year_text)
                observations.append(
                    OfficialObservation(
                        period=str(year),
                        period_end=datetime(year, 12, 31),
                        value=value,
                        status=weo_observation_status(year, vintage_year),
                    )
                )
            if not observations:
                continue
            observations.sort(key=lambda item: item.period_end)
            series[str(area_code)] = OfficialSeries(
                provider=self.provider,
                dataset=f"WEO/{indicator}",
                series_key=f"imf.datamapper:{indicator}/{area_code}",
                area_code=str(area_code),
                frequency="A",
                unit=unit,
                observations=tuple(observations),
                methodology=vintage,
                source_label=vintage,
            )
        return series


def weo_vintage_year(vintage: str | None) -> int | None:
    """Año de la edición del WEO ("World Economic Outlook (October 2026)" -> 2026)."""

    if not vintage:
        return None
    match = re.search(r"(19|20)\d{2}", vintage)
    return int(match.group(0)) if match else None


def weo_observation_status(year: int, vintage_year: int | None) -> str:
    """F = proyección del FMI; E = último año histórico (puede ser estimación del personal)."""

    if vintage_year is None:
        return "A"
    if year >= vintage_year:
        return "F"
    if year == vintage_year - 1:
        return "E"
    return "A"


# ── FMI: comercio de bienes por socio (IMTS, antes DOTS) ─────────────────────

IMTS_EXPORTS = "XG_FOB_USD"  # exportaciones de bienes, FOB, dólares
IMTS_IMPORTS = "MG_CIF_USD"  # importaciones de bienes, CIF, dólares
IMTS_WORLD = "G001"
IMTS_EU = "G998"


def imts_series_key(reporter: str, indicator: str, counterpart: str) -> str:
    return f"{reporter}|{indicator}|{counterpart}"


class IMFTradeAdapter(_CachedOfficialSource):
    """IMF International Trade in Goods (IMTS): exportaciones e importaciones mensuales por socio.

    Dos consultas por economía declarante, ambas sin clave y en SDMX-XML:

    - lo que declara la economía sobre cada socio (`{R}.XG+MG..M`);
    - lo que declaran todas las demás sobre su comercio con ella (`.XG+MG.{R}.M`), el espejo,
      que permite contrastar ambas versiones de una misma relación bilateral.

    Las series del FMI son de tipo mixto: combinan lo declarado por las autoridades con
    estimaciones del personal del FMI cuando un país no informa. No hay estado por observación.
    """

    provider = "imf"
    display_name = "IMF International Trade in Goods (IMTS)"
    BASE_URL = "https://api.imf.org/external/sdmx/2.1/data/IMF.STA,IMTS,1.0.0"
    # IMTS se actualiza una vez al mes: un día de TTL basta; una copia de hasta 45 días sigue
    # siendo, como mucho, la publicación anterior, cosa que el aviso dice.
    TTL = timedelta(hours=24)
    STALE_LIMIT = timedelta(days=45)
    # 12 meses de ventana + los 12 anteriores (variación interanual) + historia del gráfico.
    MONTHS_BACK = 40

    def get_reporter_flows(self, reporter: str, *, force_refresh: bool = False) -> OfficialDatasetResult:
        reporter = _imts_code(reporter)
        return self._load(
            key=f"{reporter}.{IMTS_EXPORTS}+{IMTS_IMPORTS}..M",
            cache_parts=("reporter", reporter),
            label=f"IMF IMTS ({reporter} as reporter)",
            dataset=f"IMTS/{reporter}",
            force_refresh=force_refresh,
        )

    def get_counterpart_flows(self, counterpart: str, *, force_refresh: bool = False) -> OfficialDatasetResult:
        counterpart = _imts_code(counterpart)
        return self._load(
            key=f".{IMTS_EXPORTS}+{IMTS_IMPORTS}.{counterpart}.M",
            cache_parts=("counterpart", counterpart),
            label=f"IMF IMTS (partners reporting on {counterpart})",
            dataset=f"IMTS/*→{counterpart}",
            force_refresh=force_refresh,
        )

    def _load(
        self,
        *,
        key: str,
        cache_parts: tuple[str, str],
        label: str,
        dataset: str,
        force_refresh: bool,
    ) -> OfficialDatasetResult:
        start = _months_before(self._clock(), self.MONTHS_BACK)
        url = f"{self.BASE_URL}/{key}?startPeriod={start}&detail=dataonly"
        # La clave de caché no incluye el mes de inicio: así una copia del mes anterior sigue
        # sirviendo de respaldo cuando la fuente falla.
        raw = self._load_raw(
            self.cache.make_key("macro", "imf_imts", *cache_parts),
            url,
            label=label,
            ttl=self.TTL,
            stale_limit=self.STALE_LIMIT,
            force_refresh=force_refresh,
        )
        warnings = list(raw.warnings)
        series: dict[str, OfficialSeries] = {}
        if raw.text:
            try:
                series = parse_imts_xml(raw.text)
            except ValueError as exc:
                warnings.append(f"{label}: {exc}")
        if raw.text is not None and not series and not warnings:
            warnings.append(f"{label}: the response carried no trade series.")
        return OfficialDatasetResult(
            provider=self.provider,
            dataset=dataset,
            label="IMF International Trade in Goods (by partner country)",
            series=series,
            retrieved_at=raw.retrieved_at,
            freshness=raw.freshness if series else ("unavailable" if raw.text is None else raw.freshness),
            warnings=tuple(warnings),
            url=url,
        )


def parse_imts_xml(text: str) -> dict[str, OfficialSeries]:
    """SDMX-XML structure-specific del FMI → series por (declarante, indicador, socio).

    El periodo mensual del FMI ("2026-M08") se normaliza a "2026-08". Valores en dólares.
    """

    # Respuesta de una fuente oficial por HTTPS, pero se rechaza cualquier DTD: ElementTree
    # expandiría entidades internas y no hay motivo legítimo para que el FMI las envíe.
    if "<!DOCTYPE" in text[:2048] or "<!ENTITY" in text[:4096]:
        raise ValueError("the response declared a DTD, which Gamma does not parse")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError("the response was not valid SDMX-XML") from exc
    series: dict[str, OfficialSeries] = {}
    for node in root.iter():
        if not node.tag.endswith("Series"):
            continue
        reporter = node.get("COUNTRY")
        indicator = node.get("INDICATOR")
        counterpart = node.get("COUNTERPART_COUNTRY")
        frequency = node.get("FREQUENCY") or "M"
        if not reporter or not indicator or not counterpart:
            continue
        observations: list[OfficialObservation] = []
        for obs in node:
            if not obs.tag.endswith("Obs"):
                continue
            period = _imts_period(obs.get("TIME_PERIOD"))
            value = _parse_float(obs.get("OBS_VALUE"))
            period_end = parse_period_end(period) if period else None
            if period is None or value is None or period_end is None:
                continue
            observations.append(OfficialObservation(period=period, period_end=period_end, value=value))
        if not observations:
            continue
        observations.sort(key=lambda item: item.period_end)
        key = imts_series_key(reporter, indicator, counterpart)
        series[key] = OfficialSeries(
            provider="imf",
            dataset="IMTS",
            series_key=f"imf.imts:{reporter}.{indicator}.{counterpart}.{frequency}",
            area_code=counterpart,
            frequency=frequency,
            unit="USD",
            observations=tuple(observations),
            methodology=(
                "IMF International Trade in Goods (formerly Direction of Trade Statistics): exports FOB and "
                "imports CIF in US dollars, as reported by country authorities with IMF staff estimates where a "
                "country does not report."
            ),
            source_label="IMF IMTS",
        )
    return series


def _imts_code(code: str) -> str:
    cleaned = re.sub(r"[^A-Z0-9]", "", str(code or "").upper())
    if not cleaned:
        raise ValueError("an IMTS economy code is required")
    return cleaned


def _imts_period(value: str | None) -> str | None:
    if not value:
        return None
    match = re.fullmatch(r"(\d{4})-M(\d{2})", value.strip())
    if match:
        return f"{match.group(1)}-{match.group(2)}"
    return value.strip()


def _months_before(moment: datetime, months: int) -> str:
    index = moment.year * 12 + (moment.month - 1) - months
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


# ── OCDE: API SDMX ───────────────────────────────────────────────────────────


@dataclass(frozen=True)
class OECDQuery:
    """Consulta SDMX: `key_template` lleva `{areas}` donde va la dimensión REF_AREA."""

    query_id: str
    label: str
    flow: str
    key_template: str
    unit: str
    methodology: str
    start_years_back: int = 6


OECD_CPI_YOY = OECDQuery(
    query_id="cpi_yoy",
    label="OECD consumer prices (CPI, y/y)",
    flow="OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,1.0",
    # Frecuencia comodín: Australia y Nueva Zelanda publican el IPC trimestral.
    key_template="{areas}..N.CPI.PA._T.N.GY",
    unit="Percent change, year on year",
    methodology="National CPI, all items, growth over the same period of the previous year (OECD Prices).",
)
OECD_UNEMPLOYMENT = OECDQuery(
    query_id="unemployment",
    label="OECD monthly unemployment rate",
    flow="OECD.SDD.TPS,DSD_LFS@DF_IALFS_UNE_M,1.0",
    key_template="{areas}.UNE_LF_M.PT_LF_SUB._Z.Y._T.Y_GE15._Z.M",
    unit="Percent of labour force",
    methodology="Harmonised unemployment rate, ages 15+, seasonally adjusted (OECD Infra-annual labour statistics).",
)
OECD_GDP_YOY = OECDQuery(
    query_id="gdp_yoy",
    label="OECD quarterly real GDP growth (y/y)",
    flow="OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA_EXPENDITURE_GROWTH_OECD,",
    key_template="Q.Y.{areas}.S1.S1.B1GQ._Z._Z._Z.PC.L.GY.T0102",
    unit="Percent change, year on year",
    methodology="Real GDP (chain-linked volume), calendar and seasonally adjusted, growth over the same quarter of the previous year (OECD Quarterly National Accounts).",
)
OECD_QUERIES: dict[str, OECDQuery] = {query.query_id: query for query in (OECD_CPI_YOY, OECD_UNEMPLOYMENT, OECD_GDP_YOY)}
_FREQUENCY_PREFERENCE = {"M": 0, "Q": 1, "A": 2}


class OECDSdmxAdapter(_CachedOfficialSource):
    provider = "oecd"
    display_name = "OECD Data Explorer (SDMX)"
    BASE_URL = "https://sdmx.oecd.org/public/rest/data"
    TTL = timedelta(hours=12)
    STALE_LIMIT = timedelta(days=21)

    def get_dataset(
        self,
        query: OECDQuery,
        areas: Sequence[str],
        *,
        force_refresh: bool = False,
    ) -> OfficialDatasetResult:
        clean_areas = sorted({re.sub(r"[^A-Z0-9]", "", area.upper()) for area in areas if area})
        if not clean_areas:
            return OfficialDatasetResult(provider=self.provider, dataset=query.flow, label=query.label, freshness="unavailable")
        start_year = self._clock().year - query.start_years_back
        key = query.key_template.format(areas="+".join(clean_areas))
        url = f"{self.BASE_URL}/{query.flow}/{key}?startPeriod={start_year}-01&dimensionAtObservation=AllDimensions&format=csvfile"
        raw = self._load_raw(
            self.cache.make_key("macro", "oecd", query.query_id, "-".join(clean_areas), str(start_year)),
            url,
            label=query.label,
            ttl=self.TTL,
            stale_limit=self.STALE_LIMIT,
            force_refresh=force_refresh,
        )
        series = parse_oecd_csv(raw.text or "", query=query, provider=self.provider)
        warnings = list(raw.warnings)
        if raw.text == "":
            warnings.append(f"{query.label}: the OECD returned no observations for this query.")
        return OfficialDatasetResult(
            provider=self.provider,
            dataset=query.flow.split(",")[1] if "," in query.flow else query.flow,
            label=query.label,
            series=series,
            retrieved_at=raw.retrieved_at,
            freshness=raw.freshness if raw.text is not None else "unavailable",
            warnings=tuple(warnings),
            url=url,
        )


def parse_oecd_csv(text: str, *, query: OECDQuery, provider: str = "oecd") -> dict[str, OfficialSeries]:
    """Agrupa el CSV SDMX por área; si un área publica varias frecuencias, se queda con la más
    reciente y, a igualdad, con la de mayor frecuencia (mensual antes que trimestral)."""

    if not text.strip():
        return {}
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    grouped: dict[tuple[str, str], list[OfficialObservation]] = {}
    for row in reader:
        area = (row.get("REF_AREA") or "").strip()
        frequency = (row.get("FREQ") or "").strip() or _frequency_from_period(row.get("TIME_PERIOD"))
        period = (row.get("TIME_PERIOD") or "").strip()
        value = _parse_float(row.get("OBS_VALUE"))
        period_end = parse_period_end(period)
        if not area or value is None or period_end is None:
            continue
        grouped.setdefault((area, frequency), []).append(
            OfficialObservation(
                period=period,
                period_end=period_end,
                value=value,
                status=(row.get("OBS_STATUS") or "").strip() or None,
            )
        )
    best: dict[str, tuple[str, list[OfficialObservation]]] = {}
    for (area, frequency), observations in grouped.items():
        observations.sort(key=lambda item: item.period_end)
        current = best.get(area)
        if current is None or _prefer_series(frequency, observations, current[0], current[1]):
            best[area] = (frequency, observations)
    flow_id = query.flow.split(",")[1] if "," in query.flow else query.flow
    return {
        area: OfficialSeries(
            provider=provider,
            dataset=flow_id,
            # Clave SDMX tal como se pidió, más la frecuencia elegida cuando la consulta la deja abierta.
            series_key=f"oecd.sdmx:{flow_id}/{query.key_template.format(areas=area)} (FREQ={frequency})",
            area_code=area,
            frequency=frequency,
            unit=query.unit,
            observations=tuple(observations),
            methodology=query.methodology,
            source_label=query.label,
        )
        for area, (frequency, observations) in best.items()
    }


def _prefer_series(
    frequency: str,
    observations: list[OfficialObservation],
    current_frequency: str,
    current_observations: list[OfficialObservation],
) -> bool:
    latest = observations[-1].period_end
    current_latest = current_observations[-1].period_end
    if latest != current_latest:
        return latest > current_latest
    return _FREQUENCY_PREFERENCE.get(frequency, 9) < _FREQUENCY_PREFERENCE.get(current_frequency, 9)


# ── BIS: tipos oficiales de los bancos centrales ─────────────────────────────


class BISPolicyRateAdapter(_CachedOfficialSource):
    provider = "bis"
    display_name = "BIS central bank policy rates"
    BASE_URL = "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0"
    TTL = timedelta(hours=12)
    STALE_LIMIT = timedelta(days=21)
    HISTORY_YEARS = 6
    DAILY_LOOKBACK = timedelta(days=120)

    def get_policy_rates(self, areas: Sequence[str], *, force_refresh: bool = False) -> OfficialDatasetResult:
        clean_areas = sorted({re.sub(r"[^A-Z0-9]", "", area.upper()) for area in areas if area})
        if not clean_areas:
            return OfficialDatasetResult(provider=self.provider, dataset="WS_CBPOL", label=self.display_name)
        joined = "+".join(clean_areas)
        now = self._clock()
        start_year = now.year - self.HISTORY_YEARS
        monthly_url = f"{self.BASE_URL}/M.{joined}?startPeriod={start_year}-01&format=csvfile"
        daily_start = (now - self.DAILY_LOOKBACK).date().isoformat()
        daily_url = f"{self.BASE_URL}/D.{joined}?startPeriod={daily_start}&format=csvfile"
        monthly = self._load_raw(
            self.cache.make_key("macro", "bis_cbpol", "M", "-".join(clean_areas), str(start_year)),
            monthly_url,
            label="BIS policy rates (monthly)",
            ttl=self.TTL,
            stale_limit=self.STALE_LIMIT,
            force_refresh=force_refresh,
        )
        daily = self._load_raw(
            # La clave del diario no lleva fecha: una copia de ayer sigue sirviendo como reserva.
            self.cache.make_key("macro", "bis_cbpol", "D", "-".join(clean_areas)),
            daily_url,
            label="BIS policy rates (daily)",
            ttl=self.TTL,
            stale_limit=self.STALE_LIMIT,
            force_refresh=force_refresh,
        )
        monthly_rows = parse_bis_csv(monthly.text or "")
        daily_rows = parse_bis_csv(daily.text or "")
        series: dict[str, OfficialSeries] = {}
        for area in clean_areas:
            month_obs, month_meta = monthly_rows.get(area, ([], {}))
            day_obs, day_meta = daily_rows.get(area, ([], {}))
            observations = list(month_obs)
            # La última decisión llega antes al diario que al cierre de mes: se añade como
            # lectura más reciente, marcada como diaria, sin reescribir el historial mensual.
            if day_obs and (not observations or day_obs[-1].period_end > observations[-1].period_end):
                latest_day = day_obs[-1]
                observations.append(
                    OfficialObservation(
                        period=latest_day.period,
                        period_end=latest_day.period_end,
                        value=latest_day.value,
                        status=latest_day.status,
                        frequency="D",
                    )
                )
            if not observations:
                continue
            meta = month_meta or day_meta
            series[area] = OfficialSeries(
                provider=self.provider,
                dataset="WS_CBPOL",
                series_key=f"bis.ws_cbpol:M.{area}",
                area_code=area,
                frequency="M",
                unit="Percent per annum",
                observations=tuple(observations),
                methodology=_optional_text(meta.get("COMPILATION")),
                source_label=_optional_text(meta.get("SOURCE_REF")),
            )
        freshness = _combined_freshness(monthly.freshness, daily.freshness) if series else "unavailable"
        retrieved = [value for value in (monthly.retrieved_at, daily.retrieved_at) if value is not None]
        return OfficialDatasetResult(
            provider=self.provider,
            dataset="WS_CBPOL",
            label=self.display_name,
            series=series,
            retrieved_at=min(retrieved) if retrieved else None,
            freshness=freshness,
            warnings=tuple(monthly.warnings) + tuple(daily.warnings),
            url=monthly_url,
        )


def parse_bis_csv(text: str) -> dict[str, tuple[list[OfficialObservation], dict[str, str]]]:
    if not text.strip():
        return {}
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    rows: dict[str, tuple[list[OfficialObservation], dict[str, str]]] = {}
    for row in reader:
        area = (row.get("REF_AREA") or "").strip()
        period = (row.get("TIME_PERIOD") or "").strip()
        value = _parse_float(row.get("OBS_VALUE"))
        period_end = parse_period_end(period)
        if not area or value is None or period_end is None:
            continue
        observations, meta = rows.setdefault(area, ([], {}))
        if not meta:
            meta.update({key: str(row.get(key) or "") for key in ("COMPILATION", "SOURCE_REF", "TITLE")})
        observations.append(
            OfficialObservation(
                period=period,
                period_end=period_end,
                value=value,
                status=(row.get("OBS_STATUS") or "").strip() or None,
            )
        )
    for observations, _meta in rows.values():
        observations.sort(key=lambda item: item.period_end)
    return rows


# ── Eurostat: IPCA de la zona euro ──────────────────────────────────────────


class EurostatHicpAdapter(_CachedOfficialSource):
    provider = "eurostat"
    display_name = "Eurostat HICP"
    BASE_URL = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"
    DATASET = "prc_hicp_minr"
    TTL = timedelta(hours=12)
    STALE_LIMIT = timedelta(days=21)
    HISTORY_YEARS = 6

    def get_hicp_yoy(self, areas: Sequence[str], *, force_refresh: bool = False) -> OfficialDatasetResult:
        clean_areas = sorted({re.sub(r"[^A-Z0-9]", "", area.upper()) for area in areas if area})
        label = "Eurostat HICP (annual rate of change)"
        if not clean_areas:
            return OfficialDatasetResult(provider=self.provider, dataset=self.DATASET, label=label)
        start_year = self._clock().year - self.HISTORY_YEARS
        geo = "&".join(f"geo={area}" for area in clean_areas)
        url = (
            f"{self.BASE_URL}/{self.DATASET}?{geo}&unit=RCH_A&coicop18=TOTAL&freq=M"
            f"&sinceTimePeriod={start_year}-01&lang=EN"
        )
        raw = self._load_raw(
            self.cache.make_key("macro", "eurostat", self.DATASET, "-".join(clean_areas), str(start_year)),
            url,
            label=label,
            ttl=self.TTL,
            stale_limit=self.STALE_LIMIT,
            force_refresh=force_refresh,
        )
        series, updated = parse_eurostat_jsonstat(raw.text or "", dataset=self.DATASET, provider=self.provider)
        warnings = list(raw.warnings)
        if raw.text is not None and not series:
            warnings.append(f"{label}: the response carried no observations.")
        return OfficialDatasetResult(
            provider=self.provider,
            dataset=self.DATASET,
            label=label,
            series=series,
            retrieved_at=raw.retrieved_at,
            freshness=raw.freshness if series else ("unavailable" if raw.text is None else raw.freshness),
            vintage=f"Eurostat {self.DATASET} updated {updated}" if updated else None,
            warnings=tuple(warnings),
            url=url,
        )


def parse_eurostat_jsonstat(text: str, *, dataset: str, provider: str = "eurostat") -> tuple[dict[str, OfficialSeries], str | None]:
    """JSON-stat 2.0 de Eurostat: el valor de cada celda está en un índice plano en orden de filas."""

    if not text.strip():
        return {}, None
    try:
        payload = json.loads(text)
    except ValueError:
        return {}, None
    if not isinstance(payload, dict):
        return {}, None
    dimension_ids = payload.get("id") or []
    sizes = payload.get("size") or []
    dimensions = payload.get("dimension") or {}
    values = payload.get("value") or {}
    statuses = payload.get("status") or {}
    if not dimension_ids or len(dimension_ids) != len(sizes) or "geo" not in dimension_ids or "time" not in dimension_ids:
        return {}, _optional_text(payload.get("updated"))
    category_positions: list[dict[int, str]] = []
    for dim_id in dimension_ids:
        index = ((dimensions.get(dim_id) or {}).get("category") or {}).get("index") or {}
        if isinstance(index, list):
            positions = {position: code for position, code in enumerate(index)}
        else:
            positions = {int(position): code for code, position in index.items()}
        category_positions.append(positions)
    strides = [1] * len(sizes)
    for position in range(len(sizes) - 2, -1, -1):
        strides[position] = strides[position + 1] * int(sizes[position + 1])
    geo_axis = dimension_ids.index("geo")
    time_axis = dimension_ids.index("time")
    grouped: dict[str, list[OfficialObservation]] = {}
    items = values.items() if isinstance(values, dict) else enumerate(values)
    for flat_key, raw_value in items:
        value = _parse_float(raw_value)
        if value is None:
            continue
        flat = int(flat_key)
        coordinates = [(flat // strides[axis]) % int(sizes[axis]) for axis in range(len(sizes))]
        geo = category_positions[geo_axis].get(coordinates[geo_axis])
        period = category_positions[time_axis].get(coordinates[time_axis])
        period_end = parse_period_end(period)
        if not geo or period_end is None:
            continue
        status = statuses.get(str(flat_key)) if isinstance(statuses, dict) else None
        grouped.setdefault(geo, []).append(
            OfficialObservation(period=str(period), period_end=period_end, value=value, status=_optional_text(status))
        )
    series: dict[str, OfficialSeries] = {}
    for geo, observations in grouped.items():
        observations.sort(key=lambda item: item.period_end)
        series[geo] = OfficialSeries(
            provider=provider,
            dataset=dataset,
            series_key=f"eurostat:{dataset}/M.RCH_A.TOTAL.{geo}",
            area_code=geo,
            frequency="M",
            unit="Annual rate of change",
            observations=tuple(observations),
            methodology="Harmonised index of consumer prices (HICP), all items (ECOICOP ver. 2), annual rate of change (Eurostat).",
            source_label="Eurostat HICP",
        )
    return series, _optional_text(payload.get("updated"))


# ── Utilidades ──────────────────────────────────────────────────────────────


_MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")
_QUARTER_RE = re.compile(r"^(\d{4})-?Q([1-4])$")
_DAY_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_YEAR_RE = re.compile(r"^(\d{4})$")


def parse_period_end(period: Any) -> datetime | None:
    """Último día del periodo SDMX ("2026-11" -> 30 nov; "2026-Q3" -> 30 sep; "2025" -> 31 dic)."""

    text = str(period or "").strip()
    if not text:
        return None
    match = _DAY_RE.match(text)
    if match:
        try:
            return datetime(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            return None
    match = _MONTH_RE.match(text)
    if match:
        return _month_end(int(match.group(1)), int(match.group(2)))
    match = _QUARTER_RE.match(text)
    if match:
        return _month_end(int(match.group(1)), int(match.group(2)) * 3)
    match = _YEAR_RE.match(text)
    if match:
        return datetime(int(match.group(1)), 12, 31)
    return None


def _month_end(year: int, month: int) -> datetime | None:
    if not 1 <= month <= 12:
        return None
    if month == 12:
        return datetime(year, 12, 31)
    return datetime(year, month + 1, 1) - timedelta(days=1)


def _frequency_from_period(period: Any) -> str:
    text = str(period or "")
    if _DAY_RE.match(text):
        return "D"
    if _MONTH_RE.match(text):
        return "M"
    if _QUARTER_RE.match(text):
        return "Q"
    return "A"


def _parse_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if parsed != parsed or parsed in (float("inf"), float("-inf")):
        return None
    return parsed


def _optional_text(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def _cached_payload(cached: Any) -> tuple[str, datetime] | None:
    if not isinstance(cached, dict) or "payload" not in cached:
        return None
    payload = cached.get("payload")
    if not isinstance(payload, str):
        return None
    try:
        retrieved_at = datetime.fromisoformat(str(cached.get("retrieved_at")))
    except ValueError:
        return None
    if retrieved_at.tzinfo is not None:
        retrieved_at = retrieved_at.replace(tzinfo=None)
    return payload, retrieved_at


def _combined_freshness(*states: str) -> str:
    order = ("unavailable", "stale", "cached", "live")
    present = [state for state in states if state in order]
    if not present:
        return "unavailable"
    # La peor de las piezas que sí tienen datos manda; "unavailable" solo si no hay otra.
    usable = [state for state in present if state != "unavailable"]
    if not usable:
        return "unavailable"
    return min(usable, key=order.index)


def _describe_fetch_error(exc: Exception) -> str:
    if isinstance(exc, HTTPError):
        if exc.code == 429:
            return "the provider's rate limit was reached (HTTP 429)"
        if exc.code == 403:
            return "the provider refused the request (HTTP 403, often a rate limit)"
        return f"the provider answered HTTP {exc.code}"
    if isinstance(exc, URLError):
        return f"the provider could not be reached ({exc.reason})"
    if isinstance(exc, TimeoutError):
        return "the request timed out"
    return f"the request failed ({type(exc).__name__})"


def _format_age(age: timedelta) -> str:
    seconds = max(int(age.total_seconds()), 0)
    if seconds < 3600:
        return f"{max(seconds // 60, 1)} min"
    if seconds < 172800:
        return f"{seconds // 3600} h"
    return f"{seconds // 86400} days"


def iter_observations_since(series: OfficialSeries | None, start: datetime) -> Iterable[OfficialObservation]:
    if series is None:
        return ()
    return (observation for observation in series.observations if observation.period_end >= start)
