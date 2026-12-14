from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from src.api.schemas.macro import (
    MacroCountryCompareMatrixModel,
    MacroCountryCompareRequestModel,
    MacroCountryHistoryModel,
    MacroDivergenceListResponseModel,
    MacroEventsResponseModel,
    MacroSeriesHistoryResponseModel,
    MacroSnapshotRequestModel,
    MacroSnapshotResponseModel,
    MacroTradeNetworkModel,
)


router = APIRouter(tags=["macro"])


@router.post("/macro/snapshot", response_model=MacroSnapshotResponseModel)
def macro_snapshot(payload: MacroSnapshotRequestModel, request: Request) -> MacroSnapshotResponseModel:
    runtime = request.app.state.runtime
    result = runtime.macro_service.get_snapshot(payload.to_domain())
    return MacroSnapshotResponseModel.from_domain(result)


@router.get("/macro/series/{series_id}/history", response_model=MacroSeriesHistoryResponseModel)
def macro_series_history(
    series_id: str,
    request: Request,
    region: str = Query(default="US"),
    timeframe: str = Query(default="1Y"),
    force_refresh: bool = Query(default=False),
) -> MacroSeriesHistoryResponseModel:
    runtime = request.app.state.runtime
    history = runtime.macro_service.get_series_history(
        series_id,
        region=region,
        timeframe=timeframe,
        force_refresh=force_refresh,
    )
    if history is None:
        raise HTTPException(status_code=404, detail=f"Macro series not found: {series_id}")
    return MacroSeriesHistoryResponseModel.from_domain(history)


@router.get("/macro/dbnomics/series/history", response_model=MacroSeriesHistoryResponseModel)
def macro_dbnomics_series_history(
    request: Request,
    provider_code: str = Query(..., min_length=1),
    dataset_code: str = Query(..., min_length=1),
    series_code: str = Query(..., min_length=1),
    region: str = Query(default="Global"),
    theme: str = Query(default="macro"),
    timeframe: str = Query(default="1Y"),
    force_refresh: bool = Query(default=False),
) -> MacroSeriesHistoryResponseModel:
    runtime = request.app.state.runtime
    history = runtime.macro_service.get_dbnomics_series_history(
        provider_code=provider_code,
        dataset_code=dataset_code,
        series_code=series_code,
        region=region,
        theme=theme,
        timeframe=timeframe,
        force_refresh=force_refresh,
    )
    if history is None:
        raise HTTPException(status_code=404, detail="DB.nomics macro adapter is not available.")
    return MacroSeriesHistoryResponseModel.from_domain(history)


@router.post("/macro/divergences", response_model=MacroDivergenceListResponseModel)
def macro_divergences(payload: MacroSnapshotRequestModel, request: Request) -> MacroDivergenceListResponseModel:
    runtime = request.app.state.runtime
    rows = runtime.macro_service.get_divergences(payload.to_domain())
    return MacroDivergenceListResponseModel.from_domain(
        region=payload.region,
        timeframe=payload.timeframe,
        theme=payload.theme,
        comparison_region=payload.comparison_region,
        rows=rows,
    )


@router.get("/macro/events", response_model=MacroEventsResponseModel)
def macro_events(
    request: Request,
    region: str = Query(default="US"),
    force_refresh: bool = Query(default=False),
) -> MacroEventsResponseModel:
    runtime = request.app.state.runtime
    result = runtime.macro_service.get_events_result(region=region, force_refresh=force_refresh)
    return MacroEventsResponseModel.from_domain(region=region, rows=result.events, warnings=result.warnings)


@router.get("/macro/trade-partners", response_model=MacroTradeNetworkModel)
def macro_trade_partners(
    request: Request,
    reporter: str = Query(default="US", min_length=1, max_length=8, pattern=r"^[A-Za-z]+$"),
    partners: int = Query(default=20, ge=1, le=40),
    force_refresh: bool = Query(default=False),
) -> MacroTradeNetworkModel:
    """Red de comercio de bienes de una economía (FMI IMTS) con espejo y contexto macro."""

    runtime = request.app.state.runtime
    network = runtime.macro_service.get_trade_network(
        reporter.upper(),
        partner_limit=partners,
        force_refresh=force_refresh,
    )
    if network is None:
        raise HTTPException(status_code=503, detail="Official trade series are not configured in this backend.")
    return MacroTradeNetworkModel.from_domain(network)


@router.post("/macro/country-compare", response_model=MacroCountryCompareMatrixModel)
def macro_country_compare(payload: MacroCountryCompareRequestModel, request: Request) -> MacroCountryCompareMatrixModel:
    runtime = request.app.state.runtime
    matrix = runtime.macro_service.get_country_compare_matrix(payload.to_domain())
    if matrix is None:
        raise HTTPException(status_code=503, detail="Official country series are not configured in this backend.")
    return MacroCountryCompareMatrixModel.from_domain(matrix)


@router.get("/macro/country-compare/history", response_model=MacroCountryHistoryModel)
def macro_country_compare_history(
    request: Request,
    indicator_id: str = Query(..., min_length=1, max_length=40),
    countries: str = Query(default="", max_length=200),
    years: int = Query(default=6, ge=1, le=30),
    force_refresh: bool = Query(default=False),
) -> MacroCountryHistoryModel:
    runtime = request.app.state.runtime
    if runtime.macro_service.country_compare_service is None:
        raise HTTPException(status_code=503, detail="Official country series are not configured in this backend.")
    country_ids = [item.strip().upper() for item in countries.split(",") if item.strip()]
    history = runtime.macro_service.get_country_compare_history(
        indicator_id,
        country_ids,
        force_refresh=force_refresh,
        years=years,
    )
    if history is None:
        raise HTTPException(status_code=404, detail=f"Unknown country-compare indicator: {indicator_id}")
    return MacroCountryHistoryModel.from_domain(history)
