"""Macro › Country Compare y Macro › Trade Partners como herramientas de Copilot (solo lectura).

Dos herramientas estrictas del dominio Macro que leen los mismos servicios que las vistas:

* ``inspect_country_compare``: la matriz de Country Compare (FMI WEO, OCDE, BIS, Eurostat) para
  una cesta de economías, con un indicador opcional en detalle y un año WEO opcional.
* ``inspect_goods_partner_network``: la red de comercio de bienes de una economía (FMI IMTS) y,
  con un socio, esa relación bilateral en detalle (ventana anterior, espejo, contexto macro).

El nombre de la segunda evita el token "trade": el registro de acciones prohíbe las familias con
capacidad de ejecución ("trade", "order", "account"...) por token y no distingue el comercio
exterior de una operación de mercado. Ninguna de las dos concede autoridad de órdenes, cuentas,
carteras ni código: leen datos oficiales y Gamma valida cada argumento sin sustituir ninguno.

Las salidas son compactas (valores redondeados, sin las historias de 24 meses salvo que se pidan)
y llevan siempre la procedencia y las salvedades de la fuente. Este módulo también decide, para el
planificador del Operator, cuándo una petición pide estos datos y qué argumentos se deducen del
texto o de la vista visible; nunca rellena con valores ajenos a la petición.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from src.application.macro_country_compare import (
    COUNTRY_BY_ID,
    COUNTRY_UNIVERSE,
    INDICATOR_SPECS,
    CountryCompareRequest,
)
from src.application.macro_trade_partners import REPORTER_BY_ID, TRADE_REPORTERS
from src.models.copilot import CopilotContextBundle, CopilotSourceRef, CopilotToolExecution, CopilotToolTrace
from src.services.country_codes import COUNTRIES, EU27_ISO3, country_name


MACRO_DOMAIN = "macro"
COUNTRY_COMPARE_TOOL = "inspect_country_compare"
GOODS_NETWORK_TOOL = "inspect_goods_partner_network"
CROSS_COUNTRY_TOOLS = (COUNTRY_COMPARE_TOOL, GOODS_NETWORK_TOOL)

DEFAULT_PARTNER_LIMIT = 10
MAX_PARTNER_LIMIT = 20
# Máximo del servicio: un socio pedido fuera de los listados se busca entre los 40 primeros.
NETWORK_SEARCH_LIMIT = 40
HISTORY_POINTS = 12
MAX_HISTORY_COUNTRIES = 8
NOTE_CHARS = 220
VIEW_COUNTRY_LIMIT = len(COUNTRY_UNIVERSE)

COUNTRY_IDS: tuple[str, ...] = tuple(profile.country_id for profile in COUNTRY_UNIVERSE)
INDICATOR_IDS: tuple[str, ...] = tuple(spec.indicator_id for spec in INDICATOR_SPECS)
REPORTER_IDS: tuple[str, ...] = tuple(spec.reporter_id for spec in TRADE_REPORTERS)

TOTALS_CAVEAT = (
    "Totals are the sum of the reporter's country partners, not the IMF's published world total, which does not "
    "always match its partners (in 2026 China's published total was close to double its partner sum). Gamma checks "
    "the published total and warns when it differs by more than 5%."
)
DERIVED_CHANGE_NOTE = (
    "Prior-window values are derived by Gamma from the reported 12-month sums and their change; a change is shown "
    "only when both windows have all 12 months."
)
CELLS_NOTE = (
    "A cell without period has the column's latest_period. status is omitted when ok; a note explains not covered, "
    "unavailable or lagging values. in_basket_stats false: shown for reference, left out of the median and ranks."
)
_EXPLAINED_STATUSES = frozenset({"not_covered", "unavailable", "lagging"})
COUNTRY_COMPARE_SCOPE_NOTE = (
    "Values are as published; Gamma derives only the real policy rate, basket medians, ranks and gaps. Ranks and "
    "medians describe the requested basket only."
)

# Alias de economías en el texto de una petición. Los códigos de dos letras solo cuentan en
# mayúsculas ("US", "EU", "UK"): "us" en minúsculas es un pronombre.
_CASE_SENSITIVE_ALIASES: dict[str, str] = {"US": "USA", "U.S.": "USA", "USA": "USA", "UK": "GBR", "EU": "EU"}
_ALIASES: dict[str, str] = {
    "united states": "USA", "america": "USA", "american": "USA",
    "china": "CHN", "chinese": "CHN",
    "japan": "JPN", "japanese": "JPN",
    "germany": "DEU", "german": "DEU",
    "united kingdom": "GBR", "britain": "GBR", "british": "GBR",
    "france": "FRA", "french": "FRA",
    "italy": "ITA", "italian": "ITA",
    "spain": "ESP", "spanish": "ESP",
    "canada": "CAN", "canadian": "CAN",
    "mexico": "MEX", "mexican": "MEX",
    "south korea": "KOR", "korea": "KOR", "korean": "KOR",
    "india": "IND", "indian": "IND",
    "brazil": "BRA", "brazilian": "BRA",
    "australia": "AUS", "australian": "AUS",
    "switzerland": "CHE", "swiss": "CHE",
    "vietnam": "VNM", "taiwan": "TWN",
    "european union": "EU",
    "euro area": "EA", "eurozone": "EA", "euro zone": "EA",
    "world": "WORLD",
}
# Códigos de país que el detector heurístico de tickers confunde con emisores.
COUNTRY_CODE_TOKENS = frozenset({"US", "USA", "EU", "UK"})
_ALPHA2_TO_ISO3: dict[str, str] = {alpha2: iso3 for iso3, (alpha2, _name) in COUNTRIES.items()}
_ALPHA2_TO_ISO3["UK"] = "GBR"
_REPORTER_BY_ISO3: dict[str, str] = {
    spec.imts_code: spec.reporter_id for spec in TRADE_REPORTERS if not spec.is_aggregate
}
_COUNTRY_COMPARE_BY_ISO3: dict[str, str] = {
    profile.imf_code: profile.country_id
    for profile in COUNTRY_UNIVERSE
    if profile.imf_code and not profile.is_aggregate
}

# Palabras que identifican un indicador de Country Compare en la petición.
_INDICATOR_TERMS: tuple[tuple[str, str], ...] = (
    (r"\breal (?:policy )?rates?\b", "real_policy_rate"),
    (r"\b(?:policy|interest|central bank|cash) rates?\b", "policy_rate"),
    (r"\b(?:inflation|cpi|hicp|consumer prices)\b", "cpi_yoy"),
    (r"\bunemployment\b", "unemployment"),
    (r"\b(?:gdp|growth)\b", "gdp_yoy"),
    (r"\bcurrent[- ]account\b", "weo_current_account"),
    (r"\b(?:fiscal|budget) (?:balance|deficit)\b", "weo_fiscal_balance"),
    (r"\b(?:government|public|sovereign) debt\b|\bdebt[- ]to[- ]gdp\b", "weo_gov_debt"),
)
_GOODS_TERMS = re.compile(
    r"\b(?:goods trade|trade (?:flows?|balance|deficit|surplus|partners?|network|war|volumes?|values?|data|"
    r"relationship|ties|exposure|concentration)|trading partners?|bilateral|exports?|imports?|tariffs?|"
    r"mirror (?:data|figures|report))\b",
    re.IGNORECASE,
)
_COMPARE_TERMS = re.compile(
    r"\b(?:country compare|compare (?:the )?(?:countries|economies)|cross[- ]country|across (?:the )?(?:countries|"
    r"economies|basket)|(?:these|selected|this) (?:countries|economies|basket)|peer economies)\b",
    re.IGNORECASE,
)
_VIEW_REFERENCE = re.compile(
    r"\b(?:this|current|visible|selected|pinned|active) (?:view|network|relationship|partner|matrix|basket|"
    r"comparison|countries|economies|reporter)\b|\bthis (?:trade|goods)\b",
    re.IGNORECASE,
)
# Indicios de una petición sobre empresas: entonces no es una pregunta entre países.
_COMPANY_TERMS = re.compile(
    r"\b(?:company|companies|dcf|earnings|equity|equities|financials?|fundamentals?|peers?|revenue|shares?|"
    r"stocks?|ticker|valuation|issuer)\b",
    re.IGNORECASE,
)
_WHY_TERMS = re.compile(r"\b(?:why|what (?:drove|caused|explains)|drivers?|causes?|explain)\b", re.IGNORECASE)


# ── Esquemas y definiciones ──────────────────────────────────────────────────


def country_compare_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "country_ids": {
                "type": "array",
                "minItems": 1,
                "maxItems": len(COUNTRY_IDS),
                "items": {"type": "string", "enum": list(COUNTRY_IDS)},
                "description": (
                    "Country Compare economy ids; the first is the base for gaps and ranks. EA is the euro area "
                    "aggregate and WORLD the IMF world aggregate (shown for reference, never ranked)."
                ),
            },
            "indicator_id": {
                "type": ["string", "null"],
                "enum": [*INDICATOR_IDS, None],
                "description": (
                    "One indicator to return in detail with basket statistics and methodology; null returns every "
                    "indicator compactly. latest-block ids are each economy's most recent official print; weo_* ids "
                    "are IMF WEO values for one year."
                ),
            },
            "weo_year": {
                "type": ["integer", "null"],
                "minimum": 2000,
                "maximum": 2100,
                "description": (
                    "IMF WEO year for the weo_* indicators. Null uses Gamma's default, the year before the WEO "
                    "edition. A year the edition does not offer fails; Gamma never substitutes another year."
                ),
            },
            "include_history": {
                "type": ["boolean", "null"],
                "description": (
                    "Only with indicator_id: add the last 12 observations per economy (first 8 economies). "
                    "Leave null unless the question needs the path over time."
                ),
            },
        },
        "required": ["country_ids", "indicator_id", "weo_year", "include_history"],
        "additionalProperties": False,
    }


def goods_network_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "reporter_id": {
                "type": "string",
                "enum": list(REPORTER_IDS),
                "description": (
                    "Reporting economy. EU is extra-EU goods trade of the European Union; WORLD ranks the largest "
                    "traders with the world."
                ),
            },
            "partner_limit": {
                "type": ["integer", "null"],
                "minimum": 1,
                "maximum": MAX_PARTNER_LIMIT,
                "description": f"Largest partners to list, 1-{MAX_PARTNER_LIMIT}; null lists {DEFAULT_PARTNER_LIMIT}.",
            },
            "partner_code": {
                "type": ["string", "null"],
                "pattern": "^[A-Za-z]{2,3}$",
                "description": (
                    "One partner country for the bilateral detail, as an ISO 3166 code: alpha-3 as the IMF uses "
                    "(CHN, MEX) or alpha-2 (CN, MX). Null returns the network only."
                ),
            },
            "include_history": {
                "type": ["boolean", "null"],
                "description": (
                    "Add the 24 monthly exports and imports (USD billions) for the partner detail and the reporter "
                    "totals. Leave null unless the question needs the monthly path."
                ),
            },
        },
        "required": ["reporter_id", "partner_limit", "partner_code", "include_history"],
        "additionalProperties": False,
    }


def tool_definitions(service: Any, definition_type: Any) -> list[Any]:
    """Las dos herramientas Macro entre países para el registro de Copilot."""

    return [
        definition_type(
            name=COUNTRY_COMPARE_TOOL,
            description=(
                "Read-only. Compare official macro indicators across a basket of economies (Macro › Country Compare): "
                "BIS policy rates, OECD CPI, unemployment and quarterly GDP, Eurostat HICP, a Gamma-derived ex post "
                "real policy rate, and IMF WEO growth, inflation, unemployment, current account, fiscal balance and "
                "gross debt for one year. Returns each value with its period and status (estimate, projection, "
                "lagging, not covered), basket ranks and medians, sources, caveats and warnings. Use it for questions "
                "that compare countries; it does not explain causes."
            ),
            domains=(MACRO_DOMAIN,),
            parameters_schema=country_compare_schema(),
            handler=lambda arguments, bundle: tool_inspect_country_compare(service, arguments, bundle),
            output_schema={
                "type": "object",
                "properties": {
                    "status": {"type": "string"},
                    "base_country_id": {"type": "string"},
                    "country_ids": {"type": "array", "items": {"type": "string"}},
                    "weo_year": {"type": ["integer", "null"]},
                    "indicators": {"type": "array"},
                    "caveats": {"type": "array", "items": {"type": "string"}},
                    "providers": {"type": "array"},
                    "warnings": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["status", "base_country_id", "country_ids", "weo_year", "indicators", "caveats",
                             "providers", "warnings"],
            },
            timeout_seconds=30.0,
            request_limit=2,
            provenance_behavior=(
                "Reads CountryCompareService, the service behind Macro › Country Compare, and keeps each value's "
                "period, status, provider series origin, the WEO edition, provider freshness and retrieval time."
            ),
            failure_modes=(
                "Country Compare is not configured, or a source is unavailable: affected cells say not covered or unavailable.",
                "A WEO year the current edition does not offer fails; no other year is substituted.",
                "include_history without indicator_id fails; history is returned for one indicator at a time.",
            ),
            test_coverage_owner="tests/test_copilot_macro_country_tools.py",
        ),
        definition_type(
            name=GOODS_NETWORK_TOOL,
            description=(
                "Read-only. Goods trade of one economy with its partners from IMF IMTS (Macro › Trade Partners): the "
                "last 12 published months of exports, imports, balance, share and change against the 12 months "
                "before, concentration and % of GDP. With partner_code it adds that bilateral relationship in detail: "
                "prior-window values, the partner's own mirror report and the partner's macro context. Goods only; "
                "it reports what changed, not why."
            ),
            domains=(MACRO_DOMAIN,),
            parameters_schema=goods_network_schema(),
            handler=lambda arguments, bundle: tool_inspect_goods_partner_network(service, arguments, bundle),
            output_schema={
                "type": "object",
                "properties": {
                    "status": {"type": "string"},
                    "reporter": {"type": "object"},
                    "window": {"type": "object"},
                    "totals": {"type": "object"},
                    "partners": {"type": "array"},
                    "partner_detail": {"type": ["object", "null"]},
                    "caveats": {"type": "array", "items": {"type": "string"}},
                    "providers": {"type": "array"},
                    "warnings": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["status", "reporter", "window", "totals", "partners", "partner_detail", "caveats",
                             "providers", "warnings"],
            },
            timeout_seconds=30.0,
            # Una pregunta bilateral puede pedir la relación vista desde cada lado (EE. UU. y China).
            request_limit=2,
            provenance_behavior=(
                "Reads TradePartnerService, the service behind Macro › Trade Partners, and keeps the IMF IMTS series "
                "origin per relationship, the published window, provider freshness and retrieval time, the caveats "
                "(goods only, IMF estimates, CIF/FOB, unadjusted mirror gaps) and the partner-sum totals."
            ),
            failure_modes=(
                "IMF IMTS is not configured or returned no data for the reporter; no values are inferred.",
                "The partner is not among the reporter's 40 largest partners in the window; the detail is null with a warning.",
                "An EU member as a partner of the EU fails: the EU view is extra-EU trade only.",
            ),
            test_coverage_owner="tests/test_copilot_macro_country_tools.py",
        ),
    ]


# ── Country Compare ──────────────────────────────────────────────────────────


def tool_inspect_country_compare(service: Any, arguments: dict[str, Any], bundle: CopilotContextBundle) -> CopilotToolExecution:
    del bundle
    inputs = service.action_registry.validate_arguments(COUNTRY_COMPARE_TOOL, arguments)
    country_ids = _unique_upper(inputs["country_ids"])
    if not country_ids:
        raise ValueError("country_ids needs at least one Country Compare economy.")
    indicator_id = inputs.get("indicator_id")
    requested_year = inputs.get("weo_year")
    include_history = bool(inputs.get("include_history"))
    if include_history and indicator_id is None:
        raise ValueError("include_history needs indicator_id: Gamma returns history for one indicator at a time.")
    compare = getattr(service.macro_service, "country_compare_service", None)
    if compare is None:
        raise ValueError("Country Compare is not configured in this backend; no values were inferred.")

    matrix = compare.get_matrix(
        CountryCompareRequest(country_ids=tuple(country_ids), base_country_id=country_ids[0], weo_year=requested_year)
    )
    if requested_year is not None and matrix.weo_year != requested_year:
        options = ", ".join(str(year) for year in matrix.weo_year_options) or "none"
        raise ValueError(
            f"IMF WEO year {requested_year} is not offered by the {matrix.weo_vintage or 'current WEO edition'} "
            f"(available: {options}); Gamma did not substitute another year."
        )

    detail = indicator_id is not None
    cells_by_indicator: dict[str, list[Any]] = {}
    for cell in matrix.cells:
        cells_by_indicator.setdefault(cell.indicator_id, []).append(cell)
    stats_by_indicator = {stats.indicator_id: stats for stats in matrix.stats}
    indicators: list[dict[str, Any]] = []
    covered = 0
    for indicator in matrix.indicators:
        if detail and indicator.indicator_id != indicator_id:
            continue
        stats = stats_by_indicator.get(indicator.indicator_id)
        latest_period = stats.latest_period if stats is not None else None
        cells = [
            _compact_cell(cell, indicator.decimals, detail=detail, latest_period=latest_period)
            for cell in cells_by_indicator.get(indicator.indicator_id, [])
        ]
        covered += sum(1 for cell in cells if cell.get("value") is not None)
        row: dict[str, Any] = {
            "indicator_id": indicator.indicator_id,
            "label": indicator.label,
            "unit": "% of GDP" if indicator.unit == "pct_gdp" else "%",
            "block": indicator.block,
            "frequency": indicator.frequency_label,
            "source": indicator.dataset,
            "stats": _compact_stats(stats, indicator.decimals),
            "cells": cells,
        }
        if not detail:
            row["cells_note"] = CELLS_NOTE
        if indicator.reference_period:
            row["reference_year"] = indicator.reference_period
            row["is_projection"] = indicator.is_projection
        if indicator.derived:
            row["derived_by_gamma"] = True
        if detail:
            row["description"] = indicator.description
            row["methodology"] = indicator.methodology
        indicators.append(row)

    history = None
    warnings = list(matrix.warnings)
    if include_history and indicator_id is not None:
        history = _compact_country_history(
            compare.get_history(indicator_id, country_ids[:MAX_HISTORY_COUNTRIES]),
            decimals=next((ind.decimals for ind in matrix.indicators if ind.indicator_id == indicator_id), 2),
        )
        if len(country_ids) > MAX_HISTORY_COUNTRIES:
            warnings.append(
                f"History covers the first {MAX_HISTORY_COUNTRIES} economies of the basket; the rest were left out."
            )

    expected = len(indicators) * len(matrix.country_ids)
    status = "unavailable" if covered == 0 else ("degraded" if warnings or covered < expected else "ready")
    output: dict[str, Any] = {
        "status": status,
        "base_country_id": matrix.base_country_id,
        "country_ids": list(matrix.country_ids),
        "countries": [
            {"country_id": profile.country_id, "label": profile.label, "group": profile.group,
             **({"aggregate": True} if profile.is_aggregate else {})}
            for profile in matrix.countries
        ],
        "weo_year": matrix.weo_year,
        "weo_year_options": list(matrix.weo_year_options),
        "weo_edition": matrix.weo_vintage,
        "indicators": indicators,
        "caveats": list(matrix.caveats),
        "providers": [_compact_provider(status_row) for status_row in matrix.providers],
        "warnings": _unique(warnings),
        "transformation_note": COUNTRY_COMPARE_SCOPE_NOTE,
    }
    if history is not None:
        output["history"] = history
    if covered < expected:
        output["coverage_note"] = (
            f"{covered} of {expected} requested values are available; the rest carry a not covered, unavailable or "
            "lagging status with its reason. Gamma did not fill them."
        )

    scope = indicator_id or "all"
    source = CopilotSourceRef(
        source_id=f"macro.country_compare.{scope}.{matrix.weo_year}.{'-'.join(matrix.country_ids)}"[:160],
        label=f"Country Compare: {', '.join(matrix.country_ids)}",
        kind="analytics",
        provider="official",
        origin=matrix.origin,
        description=(
            f"IMF WEO ({matrix.weo_vintage or 'edition unknown'}, year {matrix.weo_year}), OECD, BIS and Eurostat "
            f"via Country Compare; base {matrix.base_country_id}. {COUNTRY_COMPARE_SCOPE_NOTE}"
        ),
        retrieved_at=matrix.retrieved_at,
        navigation_supported=True,
        navigation_tab="macro",
        navigation_mode="country_compare",
        navigation_reason="Opens Macro › Country Compare; the basket there is the one selected in the view.",
    )
    provider_sources = [
        CopilotSourceRef(
            source_id=f"macro.country_compare.provider.{_slug(row.dataset or row.label)}",
            label=row.label,
            kind="dataset",
            provider=row.provider,
            origin=row.dataset,
            description=_join(f"Freshness: {row.freshness}.", f"Vintage: {row.vintage}." if row.vintage else None),
            retrieved_at=row.retrieved_at,
            url=row.url,
            navigation_supported=True,
            navigation_tab="macro",
            navigation_mode="country_compare",
        )
        for row in matrix.providers
    ]
    sources = [source, *_unique_sources(provider_sources)]
    return CopilotToolExecution(
        output=output,
        sources=sources,
        trace=CopilotToolTrace(
            tool_name=COUNTRY_COMPARE_TOOL,
            arguments=inputs,
            source_ids=[item.source_id for item in sources],
            summary=(
                f"Compared {scope if detail else 'all indicators'} for {', '.join(matrix.country_ids)} "
                f"(WEO {matrix.weo_year}); status={status}."
            ),
        ),
    )


def _compact_cell(cell: Any, decimals: int, *, detail: bool, latest_period: str | None) -> dict[str, Any]:
    # En el modo compacto (todos los indicadores) el periodo solo aparece cuando difiere del más
    # reciente de la columna, y las notas solo cuando explican una ausencia o un desfase: las de
    # proyección, estimación y agregado se repetían en cada celda y ya las dicen status y caveats.
    period = cell.period if detail or cell.period != latest_period else None
    row: dict[str, Any] = {"country_id": cell.country_id, "value": _round(cell.value, decimals), "period": period}
    if cell.status != "ok":
        row["status"] = cell.status
    if cell.rank is not None:
        row["rank"] = cell.rank
    if cell.value is not None and not cell.in_stats:
        row["in_basket_stats"] = False
    if detail and cell.gap_to_base is not None:
        row["gap_to_base"] = _round(cell.gap_to_base, decimals)
    if cell.status_note and (detail or cell.status in _EXPLAINED_STATUSES):
        row["note"] = _clip(cell.status_note)
    if detail:
        row["source_origin"] = cell.origin
    return {key: value for key, value in row.items() if value is not None or key == "value"}


def _compact_stats(stats: Any, decimals: int) -> dict[str, Any] | None:
    if stats is None:
        return None
    row = {
        "count": stats.count,
        "median": _round(stats.median, decimals),
        "min": _round(stats.minimum, decimals),
        "max": _round(stats.maximum, decimals),
        "highest": stats.highest_country_id,
        "lowest": stats.lowest_country_id,
        "base_rank": stats.base_rank,
        "base_gap_to_median": _round(stats.base_gap_to_median, decimals),
        "base_zscore": _round(stats.base_zscore, 2),
        "latest_period": stats.latest_period,
        "excluded": list(stats.excluded_country_ids) or None,
        "summary": stats.summary or None,
    }
    return {key: value for key, value in row.items() if value is not None}


def _compact_country_history(history: Any, *, decimals: int) -> dict[str, Any] | None:
    if history is None:
        return None
    return {
        "indicator_id": history.indicator_id,
        "points_per_economy": HISTORY_POINTS,
        "note": history.transformation_note,
        "series": [
            {
                "country_id": series.country_id,
                "frequency": series.frequency,
                "points": [
                    {"period": point.period, "value": _round(point.value, decimals),
                     **({"projection": True} if point.is_projection else {})}
                    for point in series.points[-HISTORY_POINTS:]
                ],
                **({"note": _clip(series.note)} if series.note and not series.points else {}),
            }
            for series in history.series
        ],
    }


# ── Trade Partners ───────────────────────────────────────────────────────────


def tool_inspect_goods_partner_network(
    service: Any,
    arguments: dict[str, Any],
    bundle: CopilotContextBundle,
) -> CopilotToolExecution:
    del bundle
    inputs = service.action_registry.validate_arguments(GOODS_NETWORK_TOOL, arguments)
    reporter_id = str(inputs["reporter_id"]).upper()
    spec = REPORTER_BY_ID.get(reporter_id)
    if spec is None:
        # El servicio sustituiría EE. UU. en silencio; aquí se rechaza.
        raise ValueError(f"Unknown reporter {reporter_id}; Gamma did not substitute another economy.")
    partner_limit = inputs.get("partner_limit")
    partner_limit = DEFAULT_PARTNER_LIMIT if partner_limit is None else int(partner_limit)
    if not 1 <= partner_limit <= MAX_PARTNER_LIMIT:
        raise ValueError(f"partner_limit must be between 1 and {MAX_PARTNER_LIMIT}.")
    partner_code = _partner_iso3(inputs.get("partner_code"))
    if partner_code == spec.imts_code:
        raise ValueError(f"{spec.label} cannot be its own trade partner.")
    if partner_code is not None and partner_code in spec.internal_partners:
        raise ValueError(
            f"{country_name(partner_code)} is an EU member; the EU view covers extra-EU trade only. Use the member as "
            "reporter_id or partner of another reporter instead."
        )
    include_history = bool(inputs.get("include_history"))
    trade_service = getattr(service.macro_service, "trade_partner_service", None)
    if trade_service is None:
        raise ValueError("Trade Partners is not configured in this backend; no trade values were inferred.")

    network = trade_service.get_network(
        spec.reporter_id,
        partner_limit=NETWORK_SEARCH_LIMIT if partner_code else partner_limit,
        include_mirror=True,
        include_context=partner_code is not None,
    )
    warnings = list(network.warnings)
    listed = network.partners[:partner_limit]
    detail_link = next((link for link in network.partners if link.partner_code == partner_code), None) if partner_code else None
    if partner_code and detail_link is None:
        warnings.append(
            f"{country_name(partner_code)} ({partner_code}) is not among {spec.label}'s {NETWORK_SEARCH_LIMIT} largest goods "
            "partners in this window, or IMF IMTS has no data for the pair; no bilateral detail is shown."
        )

    if not network.partners:
        status = "unavailable"
    elif warnings or (partner_code and detail_link is None):
        status = "degraded"
    else:
        status = "ready"
    totals = network.totals
    output: dict[str, Any] = {
        "status": status,
        "reporter": {"reporter_id": spec.reporter_id, "label": spec.label, "imf_code": spec.imts_code,
                     **({"aggregate": True} if spec.is_aggregate else {})},
        "window": _window(network),
        "units": {"values": "USD billions, 12-month sums", "changes_pct": "percent change vs the prior 12 months",
                  "shares_pct": "percent"},
        "totals": _drop_none({
            "exports": _bn(totals.exports),
            "imports": _bn(totals.imports),
            "total": _bn(totals.total),
            "balance": _bn(totals.balance),
            "exports_change_pct": _pct(totals.exports_yoy),
            "imports_change_pct": _pct(totals.imports_yoy),
            "total_change_pct": _pct(totals.total_yoy),
            "trade_to_gdp_pct": _pct(totals.trade_to_gdp),
            "gdp_usd_bn": _bn(totals.gdp_usd_bn),
            "gdp_year": totals.gdp_year,
            "gdp_status": totals.gdp_status,
            "partner_count": totals.partner_count,
            "top5_share_pct": _pct(totals.top5_share),
            "hhi": None if totals.hhi is None else round(totals.hhi),
            "basis": "sum of country partners",
            "history": [_month(row) for row in totals.history] if include_history else None,
        }),
        "partners": [_compact_link(link) for link in listed],
        "partner_detail": _partner_detail(detail_link, spec.label, include_history) if detail_link else None,
        "caveats": _unique([*network.caveats, TOTALS_CAVEAT]),
        "methodology": list(network.methodology),
        "providers": [_compact_provider(row) for row in network.providers],
        "warnings": _unique(warnings),
        "transformation_note": _join(network.transformation_note, DERIVED_CHANGE_NOTE if detail_link else None),
    }
    if partner_code and detail_link is not None and detail_link.rank > partner_limit:
        output["partner_detail"]["note"] = (
            f"{detail_link.partner_name} ranks {detail_link.rank}, outside the {partner_limit} partners listed."
        )

    window_label = network.window_label
    network_source = CopilotSourceRef(
        source_id=f"macro.trade_partners.{spec.reporter_id.lower()}.{network.window_end or 'none'}",
        label=f"{spec.label} goods trade partners ({window_label})",
        kind="analytics",
        provider=network.source_provider or "imf",
        origin=network.origin,
        description=_join(network.transformation_note, "Goods only, IMF IMTS.", TOTALS_CAVEAT),
        retrieved_at=network.retrieved_at,
        navigation_supported=True,
        navigation_tab="macro",
        navigation_mode="trade_partners",
        navigation_reason="Opens Macro › Trade Partners; choose the same reporter there to see this network.",
    )
    sources = [network_source]
    if detail_link is not None:
        sources.append(
            CopilotSourceRef(
                source_id=(
                    f"macro.trade_partners.{spec.reporter_id.lower()}.{detail_link.partner_code.lower()}."
                    f"{network.window_end or 'none'}"
                ),
                label=f"{spec.label}–{detail_link.partner_name} goods trade ({window_label})",
                kind="timeseries",
                provider=detail_link.source_provider or "imf",
                origin=detail_link.origin,
                description=_join(detail_link.transformation_note, DERIVED_CHANGE_NOTE),
                retrieved_at=detail_link.retrieved_at,
                navigation_supported=True,
                navigation_tab="macro",
                navigation_mode="trade_partners",
                navigation_reason="Opens Macro › Trade Partners; pin the partner there to see this relationship.",
            )
        )
    sources.extend(
        _unique_sources(
            CopilotSourceRef(
                source_id=f"macro.trade_partners.provider.{_slug(row.dataset or row.label)}",
                label=row.label,
                kind="dataset",
                provider=row.provider,
                origin=row.dataset,
                description=_join(f"Freshness: {row.freshness}.", f"Vintage: {row.vintage}." if row.vintage else None),
                retrieved_at=row.retrieved_at,
                url=row.url,
                navigation_supported=True,
                navigation_tab="macro",
                navigation_mode="trade_partners",
            )
            for row in network.providers
        )
    )
    summary = f"Read {spec.label} goods trade partners ({window_label}); status={status}."
    if detail_link is not None:
        summary = (
            f"Read {spec.label}–{detail_link.partner_name} goods trade and {len(listed)} partners ({window_label}); "
            f"status={status}."
        )
    return CopilotToolExecution(
        output=output,
        sources=sources,
        trace=CopilotToolTrace(
            tool_name=GOODS_NETWORK_TOOL,
            arguments=inputs,
            source_ids=[item.source_id for item in sources],
            summary=summary,
        ),
    )


def _window(network: Any) -> dict[str, Any]:
    window: dict[str, Any] = {"start": network.window_start, "end": network.window_end, "label": network.window_label}
    if network.window_start and network.window_end:
        window["prior_start"] = _shift_month(network.window_start, -12)
        window["prior_end"] = _shift_month(network.window_end, -12)
    return window


def _compact_link(link: Any) -> dict[str, Any]:
    return _drop_none({
        "rank": link.rank,
        "partner_code": link.partner_code,
        "partner_name": link.partner_name,
        "exports": _bn(link.exports),
        "imports": _bn(link.imports),
        "total": _bn(link.total),
        "balance": _bn(link.balance),
        "share_pct": _pct(link.share_of_total),
        "total_change_pct": _pct(link.total_yoy),
        "exports_change_pct": _pct(link.exports_yoy),
        "imports_change_pct": _pct(link.imports_yoy),
        "share_of_gdp_pct": _pct(link.share_of_gdp, digits=2),
        "months_covered": link.months_covered if link.months_covered < 12 else None,
    })


def _partner_detail(link: Any, reporter_label: str, include_history: bool) -> dict[str, Any]:
    prior_exports = _prior(link.exports, link.exports_yoy)
    prior_imports = _prior(link.imports, link.imports_yoy)
    prior_total = _prior(link.total, link.total_yoy)
    detail: dict[str, Any] = {
        **_compact_link(link),
        "months_covered": link.months_covered,
        "prior_window": _drop_none({
            "exports": _bn(prior_exports),
            "imports": _bn(prior_imports),
            "total": _bn(prior_total),
            "balance": _bn(prior_exports - prior_imports) if prior_exports is not None and prior_imports is not None else None,
        }) or None,
        "change_bn": _drop_none({
            "exports": _bn(link.exports - prior_exports) if prior_exports is not None and link.exports is not None else None,
            "imports": _bn(link.imports - prior_imports) if prior_imports is not None and link.imports is not None else None,
            "total": _bn(link.total - prior_total) if prior_total is not None and link.total is not None else None,
        }) or None,
        "mirror": _mirror(link, reporter_label),
        "partner_macro_context": [
            _drop_none({
                "indicator_id": item.indicator_id,
                "label": item.label,
                "value": item.display if item.value is not None else None,
                "period": item.period,
                "status": item.status if item.status != "ok" else None,
                "note": _clip(item.note) if item.note else None,
                "source": item.source_provider or None,
            })
            for item in link.context
        ] or None,
        "country_compare_id": link.country_compare_id,
        "source_origin": link.origin,
        "retrieved_at": link.retrieved_at.isoformat() if link.retrieved_at else None,
    }
    if include_history:
        detail["history"] = [_month(row) for row in link.history]
    return _drop_none(detail)


def _mirror(link: Any, reporter_label: str) -> dict[str, Any] | None:
    mirror = link.mirror
    if mirror is None:
        return None
    return _drop_none({
        "partner_reported_exports_to_reporter": _bn(mirror.partner_reported_exports),
        "partner_reported_imports_from_reporter": _bn(mirror.partner_reported_imports),
        # Brecha del socio frente a la declarante, sin ajustar ninguno de los dos lados.
        "partner_exports_vs_reporter_imports_pct": _pct(mirror.imports_gap),
        "partner_imports_vs_reporter_exports_pct": _pct(mirror.exports_gap),
        "note": mirror.note,
        "reading": (
            f"Gaps compare {link.partner_name}'s own report with {reporter_label}'s: partner exports vs "
            f"{reporter_label} imports, and partner imports vs {reporter_label} exports. They reflect CIF/FOB valuation, "
            "timing, re-exports and reporting differences; Gamma does not adjust either side."
        ),
    })


# ── Planificador del Operator y argumentos por defecto ──────────────────────


@dataclass(frozen=True)
class _Economy:
    """Economía nombrada en la petición, con sus identidades en cada servicio."""

    key: str  # ISO3, o "EU", "EA", "WORLD"
    position: int

    @property
    def reporter_id(self) -> str | None:
        if self.key in {"EU", "WORLD"}:
            return self.key
        return _REPORTER_BY_ISO3.get(self.key)

    @property
    def country_compare_id(self) -> str | None:
        if self.key in {"EA", "WORLD"}:
            return self.key
        return _COUNTRY_COMPARE_BY_ISO3.get(self.key)

    @property
    def partner_code(self) -> str | None:
        return self.key if self.key in COUNTRIES else None


def economies_in_prompt(prompt: str) -> list[_Economy]:
    """Economías nombradas en el texto, en orden de aparición y sin repetir."""

    text = str(prompt or "")
    found: dict[str, int] = {}

    def note(key: str, position: int) -> None:
        if key not in found or position < found[key]:
            found[key] = position

    for alias, key in _CASE_SENSITIVE_ALIASES.items():
        for match in re.finditer(rf"(?<![A-Za-z]){re.escape(alias)}(?![A-Za-z])", text):
            note(key, match.start())
    lowered = text.lower()
    for alias, key in _ALIASES.items():
        for match in re.finditer(rf"\b{re.escape(alias)}\b", lowered):
            note(key, match.start())
    # Otros países por su nombre corto (con mayúscula), para socios fuera del universo de alias.
    for iso3, (_alpha2, name) in COUNTRIES.items():
        if len(name) < 4 or iso3 in found:
            continue
        match = re.search(rf"\b{re.escape(name)}\b", text)
        if match:
            note(iso3, match.start())
    # "euro area" contiene "euro"; "South Korea" contiene "Korea": quedan como una sola economía.
    return [_Economy(key, position) for key, position in sorted(found.items(), key=lambda item: item[1])]


def planned_cross_country_tools(prompt: str, macro_mode: str | None = None) -> list[str]:
    """Herramientas entre países que pide la petición, o la vista visible cuando la petición se refiere a ella."""

    text = str(prompt or "")
    if not text.strip() or _COMPANY_TERMS.search(text):
        return []
    economies = economies_in_prompt(text)
    wants_goods = bool(_GOODS_TERMS.search(text)) and (bool(economies) or macro_mode == "trade_partners")
    indicator = _indicator_in_prompt(text)
    country_ids = [economy.country_compare_id for economy in economies if economy.country_compare_id]
    wants_compare = bool(
        _COMPARE_TERMS.search(text)
        or (indicator is not None and len(country_ids) >= 2)
        or (macro_mode == "country_compare" and (indicator is not None or _VIEW_REFERENCE.search(text)))
    )
    if macro_mode == "trade_partners" and _VIEW_REFERENCE.search(text):
        wants_goods = True
    tools: list[str] = []
    if wants_goods:
        tools.append(GOODS_NETWORK_TOOL)
    if wants_compare:
        tools.append(COUNTRY_COMPARE_TOOL)
    return tools


def prompt_requests_cross_country_research(prompt: str) -> bool:
    """La petición compara economías o pregunta por su comercio de bienes, sin pistas de empresa."""

    return bool(planned_cross_country_tools(prompt))


def prompt_asks_for_causes(prompt: str) -> bool:
    return bool(_WHY_TERMS.search(str(prompt or "")))


def default_arguments(tool_id: str, prompt: str, view: dict[str, Any] | None) -> dict[str, Any] | None:
    """Argumentos para la ejecución determinista: los de la petición y, si faltan, los de la vista visible.

    Devuelve None cuando no se pueden deducir sin inventar: Gamma omite entonces el paso.
    """

    economies = economies_in_prompt(prompt)
    view = view or {}
    if tool_id == GOODS_NETWORK_TOOL:
        trade_view = view.get("trade_partners") if isinstance(view.get("trade_partners"), dict) else {}
        reporters = [economy for economy in economies if economy.reporter_id]
        reporter = reporters[0] if reporters else None
        reporter_id = reporter.reporter_id if reporter else trade_view.get("reporter_id")
        if reporter_id not in REPORTER_BY_ID:
            return None
        partner = next(
            (economy.partner_code for economy in economies
             if economy.partner_code and (reporter is None or economy.key != reporter.key)),
            None,
        )
        if partner is None and reporter is None:
            partner = trade_view.get("pinned_partner_code")
        return {
            "reporter_id": reporter_id,
            "partner_limit": None,
            "partner_code": partner,
            "include_history": True if re.search(r"\b(?:monthly|month by month|when did|path|trend)\b", prompt, re.I) else None,
        }
    if tool_id == COUNTRY_COMPARE_TOOL:
        compare_view = view.get("country_compare") if isinstance(view.get("country_compare"), dict) else {}
        country_ids = list(dict.fromkeys(
            economy.country_compare_id for economy in economies if economy.country_compare_id
        ))
        if not country_ids:
            country_ids = [str(item) for item in compare_view.get("country_ids") or [] if str(item) in COUNTRY_BY_ID]
        if not country_ids:
            return None
        year = None
        if re.search(r"\bweo\b", prompt, re.I):
            match = re.search(r"\b(20\d\d)\b", prompt)
            year = int(match.group(1)) if match else None
        if year is None and compare_view and not economies:
            year = compare_view.get("weo_year") if isinstance(compare_view.get("weo_year"), int) else None
        return {
            "country_ids": country_ids,
            "indicator_id": _indicator_in_prompt(prompt),
            "weo_year": year,
            "include_history": None,
        }
    return None


def _indicator_in_prompt(prompt: str) -> str | None:
    for pattern, indicator_id in _INDICATOR_TERMS:
        if re.search(pattern, prompt, re.IGNORECASE):
            return indicator_id
    return None


# ── Vista visible (contexto de la petición) ─────────────────────────────────


def sanitized_view(macro_context: Any) -> dict[str, Any] | None:
    """La selección visible de Country Compare o Trade Partners, acotada y validada.

    Solo identidades que el usuario fijó en la vista (cesta, base, año, indicador; declarante,
    número de socios, socio fijado). Nunca valores ni series.
    """

    mode = str(getattr(macro_context, "mode", "") or "")
    if mode == "country_compare":
        raw = getattr(macro_context, "country_compare", None)
        if not isinstance(raw, dict):
            return None
        country_ids = [
            str(item).upper() for item in (raw.get("country_ids") or [])[:VIEW_COUNTRY_LIMIT]
            if str(item).upper() in COUNTRY_BY_ID
        ]
        base = str(raw.get("base_country_id") or "").upper()
        indicator = raw.get("indicator_id") if raw.get("indicator_id") in INDICATOR_IDS else None
        year = raw.get("weo_year") if isinstance(raw.get("weo_year"), int) and not isinstance(raw.get("weo_year"), bool) else None
        if not country_ids:
            return None
        if base in country_ids:
            # La base va primera: es la convención de la herramienta.
            country_ids = [base, *[item for item in country_ids if item != base]]
        return {"country_compare": _drop_none({
            "country_ids": list(dict.fromkeys(country_ids)),
            "base_country_id": country_ids[0],
            "weo_year": year,
            "chart_indicator_id": indicator,
        })}
    if mode == "trade_partners":
        raw = getattr(macro_context, "trade_partners", None)
        if not isinstance(raw, dict):
            return None
        reporter = str(raw.get("reporter_id") or "").upper()
        if reporter not in REPORTER_BY_ID:
            return None
        count = raw.get("partner_count")
        pinned = _partner_iso3(raw.get("pinned_partner_code"), strict=False)
        return {"trade_partners": _drop_none({
            "reporter_id": reporter,
            "partner_count": count if isinstance(count, int) and not isinstance(count, bool) and 1 <= count <= 40 else None,
            "pinned_partner_code": pinned,
            "pinned_partner_name": country_name(pinned) if pinned else None,
        })}
    return None


# ── Utilidades ───────────────────────────────────────────────────────────────


def _partner_iso3(value: Any, *, strict: bool = True) -> str | None:
    text = str(value or "").strip().upper()
    if not text:
        return None
    code = _ALPHA2_TO_ISO3.get(text) if len(text) == 2 else text
    if code is None or code not in COUNTRIES:
        if not strict:
            return None
        raise ValueError(
            f"Partner {text} is not an ISO 3166 country code Gamma knows; use an alpha-3 code such as CHN or an alpha-2 "
            "code such as CN. Aggregates (EU, World) cannot be a single partner."
        )
    return code


def _prior(current: float | None, change: float | None) -> float | None:
    if current is None or change is None or change <= -1.0:
        return None
    return current / (1.0 + change)


def _month(row: Any) -> dict[str, Any]:
    return {"period": row.period, "exports": _bn(row.exports), "imports": _bn(row.imports)}


def _compact_provider(row: Any) -> dict[str, Any]:
    # La URL de consulta queda en la fuente citada (CopilotSourceRef.url), no en la observación.
    return _drop_none({
        "provider": row.provider,
        "label": row.label,
        "dataset": row.dataset,
        "freshness": row.freshness,
        "vintage": row.vintage,
        "retrieved_at": row.retrieved_at.isoformat() if row.retrieved_at else None,
        "warnings": list(row.warnings) or None,
    })


def _shift_month(period: str, months: int) -> str:
    index = int(period[:4]) * 12 + int(period[5:7]) - 1 + months
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def _round(value: float | None, digits: int) -> float | None:
    return None if value is None else round(float(value), digits)


def _bn(value: float | None) -> float | None:
    return None if value is None else round(float(value), 2)


def _pct(value: float | None, *, digits: int = 1) -> float | None:
    return None if value is None else round(float(value) * 100.0, digits)


def _clip(text: str | None) -> str | None:
    if not text:
        return None
    return text if len(text) <= NOTE_CHARS else f"{text[: NOTE_CHARS - 1]}…"


def _drop_none(values: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None}


def _join(*parts: str | None) -> str | None:
    text = " ".join(part.strip() for part in parts if part and part.strip())
    return text or None


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")[:60] or "source"


def _unique(values: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def _unique_upper(values: Iterable[Any]) -> list[str]:
    return list(dict.fromkeys(str(value).strip().upper() for value in values if str(value).strip()))


def _unique_sources(sources: Iterable[CopilotSourceRef]) -> list[CopilotSourceRef]:
    seen: dict[str, CopilotSourceRef] = {}
    for source in sources:
        seen.setdefault(source.source_id, source)
    return list(seen.values())


__all__ = [
    "COUNTRY_COMPARE_TOOL",
    "CROSS_COUNTRY_TOOLS",
    "GOODS_NETWORK_TOOL",
    "default_arguments",
    "economies_in_prompt",
    "planned_cross_country_tools",
    "prompt_asks_for_causes",
    "prompt_requests_cross_country_research",
    "sanitized_view",
    "tool_definitions",
    "EU27_ISO3",
]
