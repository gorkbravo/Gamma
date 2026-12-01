from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Protocol
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from src.models.prediction_markets import (
    CALIBRATION_METHOD_SETTLEMENT,
    CalibrationConvergence,
    CalibrationObservation,
    CalibrationSummary,
    PredictionBookLevel,
    PredictionHistoryFetch,
    PredictionHistoryWindow,
    PredictionMarketOutcome,
    PredictionMarketRecord,
    PredictionOrderBookDepth,
    PredictionProbabilityPoint,
    WalletActivityRecord,
    WalletSummary,
)
from src.services.cache import CacheService
from src.utils.time import ensure_utc, now_utc


JsonFetcher = Callable[[str, dict[str, Any] | None], Any]


class PredictionMarketAdapter(Protocol):
    provider: str

    def list_markets(
        self,
        *,
        status: str = "open",
        limit: int = 50,
        force_refresh: bool = False,
        query: str = "",
        category: str | None = None,
    ) -> list[PredictionMarketRecord]:
        ...

    def get_market(self, provider_market_id: str, *, force_refresh: bool = False) -> PredictionMarketRecord | None:
        ...

    def get_history(self, market: PredictionMarketRecord) -> list[PredictionProbabilityPoint]:
        ...

    def get_wallet_summary(self, market: PredictionMarketRecord) -> WalletSummary:
        ...

    def list_event_markets(self, market: PredictionMarketRecord, *, limit: int = 12) -> list[PredictionMarketRecord]:
        ...

    def build_calibration_summary(self, *, sample_size: int = 30) -> CalibrationSummary:
        ...


def default_json_fetcher(url: str, params: dict[str, Any] | None = None) -> Any:
    cleaned = {
        key: value
        for key, value in (params or {}).items()
        if value is not None and value != "" and value != []
    }
    target_url = url
    if cleaned:
        target_url = f"{url}?{urlencode(cleaned, doseq=True)}"
    request = Request(
        target_url,
        headers={
            "Accept": "application/json",
            "User-Agent": "Gamma/0.1 prediction-market-research",
        },
    )
    with urlopen(request, timeout=45) as response:
        return json.loads(response.read().decode("utf-8"))


# Bar widths in minutes. Bounded sets keep cache keys enumerable and stop a
# caller from asking a provider for an unsupported resolution.
POLYMARKET_FIDELITY_CHOICES = (1, 5, 15, 60, 360, 1440)
POLYMARKET_DEFAULT_FIDELITY = 60
# The CLOB rejects an explicit startTs/endTs span beyond roughly two weeks
# (verified 2026-07-26: 14 days is accepted, 21 days returns HTTP 400), and it
# only accepts these named lookback intervals. Anything longer must be requested
# as a named interval and clipped by the caller.
POLYMARKET_MAX_WINDOW_DAYS = 14
# Settled outcome prices are not always exact integers; see
# `_resolve_polymarket_outcome`.
POLYMARKET_SETTLEMENT_EPSILON = 1e-3
# Polymarket muestra el punto medio del libro mientras el diferencial no supere 0,10.
POLYMARKET_DISPLAY_SPREAD_MAX = 0.10
# Antigüedad máxima de la caché por tipo de dato (2026-11-27). Antes todo duraba 24 h, el TTL
# por defecto del CacheService, y el screener podía mostrar probabilidades de ayer. Lo vivo
# (cotizaciones, libros, operaciones, eventos) envejece en segundos; lo liquidado no cambia.
LIVE_QUOTE_TTL = timedelta(seconds=60)
LIVE_HISTORY_TTL = timedelta(minutes=5)
REFERENCE_TTL = timedelta(minutes=15)
SETTLED_LIST_TTL = timedelta(hours=1)
SETTLED_TTL: timedelta | None = None
# The gamma `/markets` endpoint caps a page at 100 rows whatever limit is asked
# for, so a deeper pull has to page (verified 2026-07-27).
POLYMARKET_PAGE_SIZE = 100
# GUA-20261021-15: eventos de una serie leídos para enlazar hermanos. La vía de
# respaldo (detalle de serie) hace una petición por evento, así que va más acotada.
POLYMARKET_SERIES_EVENT_LIMIT = 24
POLYMARKET_SERIES_FALLBACK_EVENTS = 6
KALSHI_SERIES_EVENT_LIMIT = 24
POLYMARKET_MAX_INTERVAL_FIDELITY = 1440
POLYMARKET_INTERVAL_COVERAGE_DAYS: tuple[tuple[str, float], ...] = (
    ("1h", 1 / 24),
    ("6h", 0.25),
    ("1d", 1.0),
    ("1w", 7.0),
    ("1m", 31.0),
)
KALSHI_PERIOD_INTERVAL_CHOICES = (1, 60, 1440)
KALSHI_ORDERBOOK_DEPTH = 32
# Order-book depth is read-only market data. Gamma reads resting size so a
# spread reading can be interpreted; it never routes an order.
ORDER_BOOK_LEVEL_LIMIT = 32
# Probability points either side of the touch counted as "near" depth.
ORDER_BOOK_DEPTH_BAND = 0.05
# Reference clip used to express a spread as a cost rather than a width.
ORDER_BOOK_REFERENCE_CLIP = 1000.0
# Kalshi rejects candlestick requests that would exceed this many periods.
KALSHI_MAX_CANDLESTICKS = 5000
DEFAULT_RESOLUTION_BY_RANGE: dict[str, int] = {
    "1d": 5,
    "1w": 60,
    "1m": 60,
    "3m": 360,
    "6m": 360,
    "1y": 1440,
    "max": 360,
}


def _default_resolution_minutes(range_key: str) -> int:
    return DEFAULT_RESOLUTION_BY_RANGE.get(range_key, POLYMARKET_DEFAULT_FIDELITY)


def _clamp_choice(value: int, choices: tuple[int, ...]) -> int:
    """Snap a requested bar width up to the nearest supported value."""
    for choice in choices:
        if value <= choice:
            return choice
    return choices[-1]


POLYMARKET_CATEGORY_SEARCH_QUERIES: dict[str, tuple[str, ...]] = {
    "Politics": ("politics", "election", "senate"),
    "Finance": ("stocks", "earnings", "treasury", "finance"),
    "Geopolitics": ("iran", "ukraine", "china", "tariff"),
    "Crypto": ("bitcoin", "ethereum", "crypto"),
    "Economy": ("inflation", "fed", "cpi", "economy"),
}


def _data_api_rows(payload: Any) -> list[dict[str, Any]]:
    """Rows from a Polymarket Data API payload: a bare list (v1) or {"data": [...]} (v2)."""
    rows = payload.get("data") if isinstance(payload, dict) else payload
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


class BasePredictionMarketAdapter:
    provider = "unknown"

    def __init__(self, cache: CacheService, fetch_json: JsonFetcher | None = None) -> None:
        self.cache = cache
        self.fetch_json = fetch_json or default_json_fetcher

    def _fetch_cached_json(
        self,
        cache_key: str,
        url: str,
        params: dict[str, Any] | None = None,
        *,
        force_refresh: bool = False,
        max_age: timedelta | None = LIVE_QUOTE_TTL,
    ) -> tuple[Any, datetime]:
        if not force_refresh:
            # max_age=None usa el TTL del CacheService (24 h), solo para datos ya liquidados.
            cached = self.cache.get_json(cache_key, max_age=max_age)
            if isinstance(cached, dict) and "payload" in cached and "retrieved_at" in cached:
                cached_at = _parse_datetime(cached.get("retrieved_at")) or ensure_utc(now_utc())
                return cached["payload"], cached_at
        payload = self.fetch_json(url, params)
        retrieved_at = ensure_utc(now_utc())
        self.cache.set_json(
            cache_key,
            {
                "retrieved_at": retrieved_at.isoformat(),
                "payload": payload,
            },
        )
        return payload, retrieved_at

    def _build_calibration_summary(
        self,
        records: list[PredictionMarketRecord],
        *,
        sample_size: int,
        origin: str,
        transformation_note: str,
    ) -> CalibrationSummary:
        """Deprecated settlement-price path, retained as a labeled fallback.

        The probability available on a resolved record is the venue's final
        print, which has already converged toward 0 or 1 because the outcome
        became known. Bucketing on it measures convergence, not foresight, so
        this method deliberately returns **no calibration curve**. It reports a
        convergence diagnostic instead, and the summary is marked
        `is_validated=False` wherever it is used.

        The lead-time calibration that replaces it lives in
        `PredictionMarketService`, which needs windowed history and therefore
        cannot be computed from a screener payload alone.
        """
        resolved = [
            record
            for record in records
            if record.current_probability is not None and record.resolution_outcome is not None
        ][:sample_size]
        retrieved_at = max(
            (record.retrieved_at for record in resolved if record.retrieved_at is not None),
            default=now_utc(),
        )
        base_warnings = [
            "This summary uses the venue's final pre-settlement print, which had already converged toward the "
            "known outcome. It is a convergence diagnostic, not a calibration measurement, and no curve is drawn "
            "from it.",
        ]
        if not resolved:
            return CalibrationSummary(
                venue=self.provider,
                sample_size=0,
                method=CALIBRATION_METHOD_SETTLEMENT,
                is_validated=False,
                warnings=["No resolved markets with settlement prints were available.", *base_warnings],
                source_provider=self.provider,
                retrieved_at=retrieved_at,
                origin=origin,
                transformation_note=transformation_note,
            )

        settled_times = [
            settled for record in resolved if (settled := record.close_time or record.end_time) is not None
        ]
        observations = [
            CalibrationObservation(
                market_id=record.market_id,
                title=record.title,
                probability=float(record.current_probability or 0.0),
                outcome=bool(record.resolution_outcome),
                settled_at=record.close_time or record.end_time,
                settlement_probability=float(record.current_probability or 0.0),
                source_provider=self.provider,
                retrieved_at=record.retrieved_at,
                origin=origin,
                transformation_note=transformation_note,
            )
            for record in resolved[:8]
        ]
        return CalibrationSummary(
            venue=self.provider,
            sample_size=len(resolved),
            method=CALIBRATION_METHOD_SETTLEMENT,
            is_validated=False,
            resolved_markets_considered=len(resolved),
            sample_period_start=min(settled_times) if settled_times else None,
            sample_period_end=max(settled_times) if settled_times else None,
            convergence=build_settlement_convergence(resolved),
            observations=observations,
            warnings=base_warnings,
            source_provider=self.provider,
            retrieved_at=retrieved_at,
            origin=origin,
            transformation_note=transformation_note,
        )


class PolymarketAdapter(BasePredictionMarketAdapter):
    provider = "polymarket"
    _gamma_base = "https://gamma-api.polymarket.com"
    _data_base = "https://data-api.polymarket.com"
    _clob_base = "https://clob.polymarket.com"

    def list_markets(
        self,
        *,
        status: str = "open",
        limit: int = 50,
        force_refresh: bool = False,
        query: str = "",
        category: str | None = None,
    ) -> list[PredictionMarketRecord]:
        if str(query or "").strip():
            return self._list_search_markets(
                query=str(query).strip(),
                status=status,
                limit=limit,
                force_refresh=force_refresh,
            )
        if str(category or "").strip():
            return self._list_category_markets(
                category=str(category).strip(),
                status=status,
                limit=limit,
                force_refresh=force_refresh,
            )
        if status == "closed":
            return self._list_closed_markets(limit=limit, force_refresh=force_refresh)
        params: dict[str, Any] = {"limit": max(limit, 1)}
        if status == "open":
            params.update({"active": "true", "closed": "false"})
        cache_key = self.cache.make_key("prediction_markets", self.provider, "screener", status, str(limit))
        payload, retrieved_at = self._fetch_cached_json(
            cache_key,
            f"{self._gamma_base}/markets",
            params,
            force_refresh=force_refresh,
        )
        markets = payload if isinstance(payload, list) else []
        return [self._normalize_market(item, retrieved_at=retrieved_at, origin="polymarket.gamma.markets") for item in markets]

    def _list_closed_markets(self, *, limit: int, force_refresh: bool) -> list[PredictionMarketRecord]:
        """Most recently settled contracts, paged.

        Two provider behaviors force this shape (verified 2026-07-27): the
        default order is oldest-first, which returns 2020-era contracts that
        predate the CLOB and have no probability history at all, and the page
        size caps at 100 regardless of the requested limit.
        """
        target = max(limit, 1)
        records: list[PredictionMarketRecord] = []
        seen: set[str] = set()
        for offset in range(0, target, POLYMARKET_PAGE_SIZE):
            params: dict[str, Any] = {
                "closed": "true",
                "limit": POLYMARKET_PAGE_SIZE,
                "order": "closedTime",
                "ascending": "false",
            }
            if offset:
                params["offset"] = offset
            cache_key = self.cache.make_key(
                "prediction_markets", self.provider, "screener", "closed", "recent", str(offset)
            )
            payload, retrieved_at = self._fetch_cached_json(
                cache_key,
                f"{self._gamma_base}/markets",
                params,
                force_refresh=force_refresh,
                max_age=SETTLED_LIST_TTL,
            )
            page = payload if isinstance(payload, list) else []
            if not page:
                break
            for item in page:
                if not isinstance(item, dict):
                    continue
                market_id = str(item.get("id") or "").strip()
                if not market_id or market_id in seen:
                    continue
                seen.add(market_id)
                records.append(
                    self._normalize_market(item, retrieved_at=retrieved_at, origin="polymarket.gamma.markets")
                )
            if len(page) < POLYMARKET_PAGE_SIZE:
                break
        return records[:target]

    def _list_search_markets(
        self,
        *,
        query: str,
        status: str,
        limit: int,
        force_refresh: bool,
    ) -> list[PredictionMarketRecord]:
        params: dict[str, Any] = {
            "q": query,
            "limit_per_type": self._search_event_limit(limit),
        }
        event_status = self._search_event_status(status)
        if event_status:
            params["events_status"] = event_status
        cache_key = self.cache.make_key(
            "prediction_markets",
            self.provider,
            "search",
            status,
            query.lower(),
            str(params["limit_per_type"]),
        )
        payload, retrieved_at = self._fetch_cached_json(
            cache_key,
            f"{self._gamma_base}/public-search",
            params,
            force_refresh=force_refresh,
        )
        events = payload.get("events", []) if isinstance(payload, dict) else []
        return self._normalize_search_events(
            events,
            retrieved_at=retrieved_at,
            origin="polymarket.gamma.public_search",
        )

    def _list_category_markets(
        self,
        *,
        category: str,
        status: str,
        limit: int,
        force_refresh: bool,
    ) -> list[PredictionMarketRecord]:
        seed_queries = POLYMARKET_CATEGORY_SEARCH_QUERIES.get(category, (category,))
        target_count = min(max(limit, 20), 80)
        rows: list[PredictionMarketRecord] = []
        seen: set[str] = set()
        for seed_query in seed_queries:
            for row in self._list_search_markets(
                query=seed_query,
                status=status,
                limit=target_count,
                force_refresh=force_refresh,
            ):
                if row.market_id in seen:
                    continue
                seen.add(row.market_id)
                rows.append(row)
            if len(rows) >= target_count:
                break
        return rows

    @staticmethod
    def _search_event_limit(limit: int) -> int:
        requested = max(limit, 1)
        return min(max(requested // 4, 8), 25)

    @staticmethod
    def _search_event_status(status: str) -> str | None:
        if status == "open":
            return "open"
        if status == "closed":
            return "closed"
        return None

    def _normalize_search_events(
        self,
        events: list[dict[str, Any]],
        *,
        retrieved_at: datetime,
        origin: str,
    ) -> list[PredictionMarketRecord]:
        rows: list[PredictionMarketRecord] = []
        seen: set[str] = set()
        for event in events:
            if not isinstance(event, dict):
                continue
            event_stub = self._search_event_stub(event)
            event_tags = event.get("tags", [])
            raw_markets = event.get("markets", [])
            if not isinstance(raw_markets, list):
                continue
            for raw_market in raw_markets:
                if not isinstance(raw_market, dict):
                    continue
                item = dict(raw_market)
                item["events"] = [event_stub]
                if event_tags and not item.get("tags"):
                    item["tags"] = event_tags
                market_id = str(item.get("id") or "").strip()
                if not market_id or market_id in seen:
                    continue
                seen.add(market_id)
                rows.append(self._normalize_market(item, retrieved_at=retrieved_at, origin=origin))
        return rows

    @staticmethod
    def _search_event_stub(event: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": event.get("id"),
            "title": event.get("title"),
            "description": event.get("description"),
            "category": event.get("category"),
            "openInterest": event.get("openInterest"),
            "series": event.get("series") if isinstance(event.get("series"), list) else [],
        }

    def get_market(self, provider_market_id: str, *, force_refresh: bool = False) -> PredictionMarketRecord | None:
        # force_refresh salta la caché de 60 s: el Refresh del screener y el del contrato
        # deben mostrar la misma lectura del venue (GUA-20261105-5).
        cache_key = self.cache.make_key("prediction_markets", self.provider, "detail", provider_market_id)
        payload, retrieved_at = self._fetch_cached_json(
            cache_key,
            f"{self._gamma_base}/markets/{provider_market_id}",
            force_refresh=force_refresh,
        )
        if not isinstance(payload, dict) or not payload:
            return None
        enriched = payload
        if not payload.get("events") or not payload.get("tags"):
            condition_id = str(payload.get("conditionId") or "").strip()
            if condition_id:
                extra_key = self.cache.make_key("prediction_markets", self.provider, "detail_extra", condition_id)
                extra_payload, extra_retrieved_at = self._fetch_cached_json(
                    extra_key,
                    f"{self._gamma_base}/markets",
                    {"condition_ids": condition_id},
                    force_refresh=force_refresh,
                )
                if isinstance(extra_payload, list) and extra_payload:
                    enriched = extra_payload[0]
                    retrieved_at = max(retrieved_at, extra_retrieved_at)
        return self._normalize_market(enriched, retrieved_at=retrieved_at, origin="polymarket.gamma.market_detail")

    def get_history(self, market: PredictionMarketRecord) -> list[PredictionProbabilityPoint]:
        token_id = market.outcomes[0].token_id if market.outcomes else None
        if not token_id:
            return []
        return self._fetch_history_points(token_id, interval="max", fidelity=POLYMARKET_DEFAULT_FIDELITY)

    def get_history_window(
        self,
        market: PredictionMarketRecord,
        window: PredictionHistoryWindow,
    ) -> PredictionHistoryFetch:
        token_id = window.outcome_token_id or (market.outcomes[0].token_id if market.outcomes else None)
        if not token_id:
            return PredictionHistoryFetch(
                warnings=["Polymarket history requires an outcome token id; none was available for this market."],
            )
        fidelity = _clamp_choice(
            window.resolution_minutes or _default_resolution_minutes(window.range_key),
            POLYMARKET_FIDELITY_CHOICES,
        )
        # The CLOB endpoint treats `interval` and `startTs`/`endTs` as mutually
        # exclusive, so a bounded window must be expressed as timestamps.
        if window.range_key == "max" or window.start is None or window.end is None:
            warnings: list[str] = []
            # The CLOB truncates `interval=max` to a bounded number of bars, so a
            # fine fidelity reaches back far less far than a coarse one (verified
            # 2026-07-26 on one contract: 6h bars returned 30 days, 1d bars 127).
            # "Max" should mean maximum reach, so widen an automatic choice.
            if window.resolution_is_auto and fidelity < POLYMARKET_MAX_INTERVAL_FIDELITY:
                warnings.append(
                    f"Polymarket caps the number of bars returned for a full-history request, so "
                    f"{fidelity}-minute bars would cover less time than "
                    f"{POLYMARKET_MAX_INTERVAL_FIDELITY}-minute bars; the coarser bars were used to reach "
                    "further back. Pick a shorter range for finer detail.",
                )
                fidelity = POLYMARKET_MAX_INTERVAL_FIDELITY
            points = self._fetch_history_points(token_id, interval="max", fidelity=fidelity)
            return PredictionHistoryFetch(
                points=points,
                effective_resolution_minutes=fidelity,
                windowing="provider_window",
                warnings=warnings,
            )

        span_days = (window.end - window.start).total_seconds() / 86400
        if span_days > POLYMARKET_MAX_WINDOW_DAYS:
            # Ask for the shortest named interval that still covers the window and
            # let the caller clip; an explicit span this long is rejected outright.
            interval = next(
                (name for name, covers in POLYMARKET_INTERVAL_COVERAGE_DAYS if covers >= span_days),
                "max",
            )
            points = self._fetch_history_points(token_id, interval=interval, fidelity=fidelity)
            return PredictionHistoryFetch(
                points=points,
                effective_resolution_minutes=fidelity,
                windowing="provider_full",
                warnings=[
                    f"Polymarket only accepts explicit windows up to {POLYMARKET_MAX_WINDOW_DAYS} days; "
                    f"the '{interval}' lookback was requested and clipped locally.",
                ],
            )

        start_ts = int(window.start.timestamp())
        end_ts = int(window.end.timestamp())
        points = self._fetch_history_points(token_id, start_ts=start_ts, end_ts=end_ts, fidelity=fidelity)
        if points:
            return PredictionHistoryFetch(
                points=points,
                effective_resolution_minutes=fidelity,
                windowing="provider_window",
            )
        # A bounded request can come back empty when the window predates the
        # token's first quote. Fall back to the full series once so the caller
        # can clip it rather than showing an unexplained empty chart.
        fallback = self._fetch_history_points(token_id, interval="max", fidelity=fidelity)
        if not fallback:
            return PredictionHistoryFetch(
                effective_resolution_minutes=fidelity,
                windowing="provider_window",
            )
        return PredictionHistoryFetch(
            points=fallback,
            effective_resolution_minutes=fidelity,
            windowing="provider_full",
            warnings=[
                "Polymarket returned no points for the requested window; the full available series was clipped locally.",
            ],
        )

    def _fetch_history_points(
        self,
        token_id: str,
        *,
        interval: str | None = None,
        start_ts: int | None = None,
        end_ts: int | None = None,
        fidelity: int = POLYMARKET_DEFAULT_FIDELITY,
    ) -> list[PredictionProbabilityPoint]:
        scope = interval if interval else f"{start_ts}-{end_ts}"
        cache_key = self.cache.make_key(
            "prediction_markets",
            self.provider,
            "history",
            token_id,
            f"{scope}-f{fidelity}",
        )
        params: dict[str, Any] = {"market": token_id, "fidelity": fidelity}
        if interval:
            params["interval"] = interval
        else:
            params["startTs"] = start_ts
            params["endTs"] = end_ts
        payload, retrieved_at = self._fetch_cached_json(
            cache_key,
            f"{self._clob_base}/prices-history",
            params,
            max_age=LIVE_HISTORY_TTL,
        )
        history = payload.get("history", []) if isinstance(payload, dict) else []
        return [
            PredictionProbabilityPoint(
                timestamp=datetime.fromtimestamp(int(point["t"]), tz=timezone.utc),
                probability=float(point["p"]),
                source_provider=self.provider,
                retrieved_at=retrieved_at,
                origin="polymarket.clob.prices_history",
            )
            for point in history
            if "t" in point and "p" in point
        ]

    def get_order_book(
        self,
        market: PredictionMarketRecord,
        *,
        outcome_token_id: str | None = None,
        force_refresh: bool = False,
    ) -> PredictionOrderBookDepth:
        """Read-only CLOB depth for one outcome token.

        This is market data, not an order path: Gamma reads resting size so a
        spread reading can be interpreted, and never submits anything.
        """
        outcome = _outcome_for_token(market, outcome_token_id)
        token_id = outcome_token_id or (outcome.token_id if outcome else None)
        if not token_id:
            return PredictionOrderBookDepth(
                market_id=market.market_id,
                venue=self.provider,
                warnings=["Polymarket depth requires an outcome token id; none was available for this market."],
                source_provider=self.provider,
                origin="polymarket.clob.book",
            )
        cache_key = self.cache.make_key("prediction_markets", self.provider, "book", token_id)
        payload, retrieved_at = self._fetch_cached_json(
            cache_key,
            f"{self._clob_base}/book",
            {"token_id": token_id},
            force_refresh=force_refresh,
        )
        raw_bids = payload.get("bids", []) if isinstance(payload, dict) else []
        raw_asks = payload.get("asks", []) if isinstance(payload, dict) else []
        bids = _book_levels(
            ((_to_float(row.get("price")), _to_float(row.get("size"))) for row in raw_bids if isinstance(row, dict)),
            descending=True,
        )
        asks = _book_levels(
            ((_to_float(row.get("price")), _to_float(row.get("size"))) for row in raw_asks if isinstance(row, dict)),
            descending=False,
        )
        return build_order_book_depth(
            market_id=market.market_id,
            venue=self.provider,
            bids=bids,
            asks=asks,
            outcome_id=outcome.outcome_id if outcome else None,
            outcome_label=outcome.label if outcome else market.probability_label,
            token_id=token_id,
            retrieved_at=retrieved_at,
            origin="polymarket.clob.book",
            transformation_note=(
                "Polymarket CLOB resting size for the selected outcome token. Sizes are contract units; notional "
                "is size multiplied by price. Read-only market data."
            ),
        )

    def get_wallet_summary(self, market: PredictionMarketRecord) -> WalletSummary:
        # Polymarket retired Data API v1 (it answers 410 "Data API v1 has been
        # retired"); v2 filters by condition id with `condition` and wraps rows
        # in {"data": [...]} with snake_case fields. A failed request now leaves
        # that half of the summary empty with a warning instead of raising,
        # because the raise reached Copilot's context builder and killed the run
        # (GUA-20261105-1, live audit 2026-11-05).
        condition_id = market.provider_condition_id or market.provider_market_id
        trades_key = self.cache.make_key("prediction_markets", self.provider, "trades-v2", market.provider_market_id)
        holders_key = self.cache.make_key("prediction_markets", self.provider, "holders-v2", market.provider_market_id)
        warnings: list[str] = []
        request_time = ensure_utc(now_utc())
        try:
            trades_payload, trades_retrieved_at = self._fetch_cached_json(
                trades_key,
                f"{self._data_base}/v2/trades",
                {"condition": condition_id, "limit": 200},
            )
        except Exception as exc:  # provider outage or API change: degrade, do not raise
            trades_payload, trades_retrieved_at = None, request_time
            warnings.append(f"Polymarket trades request failed ({exc}); wallet flow is unavailable for this market.")
        try:
            holders_payload, holders_retrieved_at = self._fetch_cached_json(
                holders_key,
                f"{self._data_base}/v2/holders",
                {"condition": condition_id, "limit": 25},
            )
        except Exception as exc:
            holders_payload, holders_retrieved_at = None, request_time
            warnings.append(f"Polymarket holders request failed ({exc}); holder concentration is unavailable for this market.")
        trades = _data_api_rows(trades_payload)
        participants: dict[str, dict[str, Any]] = {}
        total_notional = 0.0
        for trade in trades:
            wallet = str(trade.get("proxy_wallet") or trade.get("proxyWallet") or "").strip()
            if not wallet:
                continue
            trade_side = str(trade.get("side") or "").lower() or "mixed"
            item = participants.setdefault(
                wallet,
                {
                    "display_name": _display_name(trade.get("name"), trade.get("pseudonym"), wallet),
                    "trade_count": 0,
                    "total_size": 0.0,
                    "notional": 0.0,
                    "price_x_size": 0.0,
                    "first_seen": None,
                    "last_seen": None,
                    "side": trade_side,
                    "outcome_label": trade.get("outcome"),
                },
            )
            if item["side"] != trade_side:
                item["side"] = "mixed"
            size = _to_float(trade.get("size")) or 0.0
            price = _to_float(trade.get("price"))
            timestamp = _parse_timestamp(trade.get("timestamp"))
            item["trade_count"] += 1
            item["total_size"] += size
            if price is not None:
                item["notional"] += size * price
                item["price_x_size"] += size * price
            item["first_seen"] = _min_dt(item["first_seen"], timestamp)
            item["last_seen"] = _max_dt(item["last_seen"], timestamp)
            total_notional += size * (price or 0.0)

        holder_balances: dict[str, float] = {}
        holder_groups = _data_api_rows(holders_payload)
        for group in holder_groups:
            for holder in group.get("holders", []):
                wallet = str(holder.get("proxy_wallet") or holder.get("proxyWallet") or "").strip()
                if not wallet:
                    continue
                holder_balances[wallet] = holder_balances.get(wallet, 0.0) + (_to_float(holder.get("amount")) or 0.0)

        total_balance = sum(holder_balances.values())
        concentration_hhi = None
        top_share = None
        if total_balance > 0:
            shares = [balance / total_balance for balance in holder_balances.values() if balance > 0]
            if shares:
                concentration_hhi = sum(share * share for share in shares)
                top_share = max(shares)

        current_probability = market.current_probability
        rows = sorted(
            participants.items(),
            key=lambda item: float(item[1].get("notional") or 0.0),
            reverse=True,
        )
        participant_rows = [
            WalletActivityRecord(
                participant_id=wallet,
                display_name=item["display_name"],
                venue=self.provider,
                side=str(item["side"]),
                outcome_label=item.get("outcome_label"),
                trade_count=int(item["trade_count"]),
                total_size=float(item["total_size"]),
                average_price=avg_price,
                first_seen=item["first_seen"],
                last_seen=item["last_seen"],
                current_edge=_signed_trade_edge(
                    _market_probability_for_outcome(market, item.get("outcome_label"), current_probability),
                    avg_price,
                    str(item["side"]),
                ),
                source_provider=self.provider,
                retrieved_at=max(trades_retrieved_at, holders_retrieved_at),
                origin="polymarket.data.wallet_summary",
            )
            for wallet, item in rows[:10]
            for avg_price in [
                float(item["price_x_size"]) / float(item["total_size"])
                if float(item["total_size"]) > 0
                else None
            ]
        ]
        if not participant_rows and trades_payload is not None:
            warnings.append("Public wallet flow data returned no recent trades for this market.")
        if not holder_balances and holders_payload is not None:
            warnings.append("Holder concentration data was unavailable for this market.")
        return WalletSummary(
            market_id=market.market_id,
            venue=self.provider,
            concentration_hhi=concentration_hhi,
            top_participant_share=top_share,
            total_trades=sum(item.trade_count for item in participant_rows),
            total_notional=total_notional,
            participants=participant_rows,
            warnings=warnings,
            source_provider=self.provider,
            retrieved_at=max(trades_retrieved_at, holders_retrieved_at),
            origin="polymarket.data.wallet_summary",
        )

    def list_event_markets(self, market: PredictionMarketRecord, *, limit: int = 12) -> list[PredictionMarketRecord]:
        event_id = market.provider_event_id
        if not event_id:
            return []
        cache_key = self.cache.make_key("prediction_markets", self.provider, "event", event_id)
        payload, retrieved_at = self._fetch_cached_json(cache_key, f"{self._gamma_base}/events/{event_id}")
        raw_markets = payload.get("markets", []) if isinstance(payload, dict) else []
        # The event endpoint's nested markets carry no `events` block, so without
        # this stub every sibling would lose the event id and title that make it
        # recognizable as part of one book.
        event_stub = self._search_event_stub(payload) if isinstance(payload, dict) else {}
        records = []
        for item in raw_markets:
            if not isinstance(item, dict):
                continue
            enriched = dict(item)
            if not enriched.get("events") and event_stub.get("id"):
                enriched["events"] = [event_stub]
            records.append(
                self._normalize_market(enriched, retrieved_at=retrieved_at, origin="polymarket.gamma.event_markets")
            )
        return [record for record in records if record.market_id != market.market_id][:limit]

    def list_series_markets(self, market: PredictionMarketRecord, *, limit: int = 120) -> list[PredictionMarketRecord]:
        """Contratos de otros eventos de la misma serie del venue (GUA-20261021-15).

        Un mismo tema con varias fechas ("by Oct 31 / Nov 30 / Dec 31") vive en
        eventos distintos unidos solo por la serie, así que el endpoint de evento
        no los ve. Capacidad opcional: el servicio la sondea con getattr.
        """
        series_id = market.provider_series_id
        if not series_id:
            return []
        status_key = "open" if market.status == "open" else "all"
        params: dict[str, Any] = {"series_id": series_id, "limit": POLYMARKET_SERIES_EVENT_LIMIT}
        if status_key == "open":
            params.update({"active": "true", "closed": "false"})
        cache_key = self.cache.make_key("prediction_markets", self.provider, "series_events", series_id, status_key)
        payload, retrieved_at = self._fetch_cached_json(cache_key, f"{self._gamma_base}/events", params)
        events = payload if isinstance(payload, list) else []
        records = self._series_event_records(events, series_id=series_id, retrieved_at=retrieved_at)
        if not records:
            # El filtro `series_id` de /events no está verificado en vivo; si no
            # devuelve eventos de la serie se recurre al detalle de la serie.
            records = self._series_detail_records(series_id, open_only=status_key == "open")
        return [record for record in records if record.market_id != market.market_id][:limit]

    def _series_event_records(
        self,
        events: list[Any],
        *,
        series_id: str,
        retrieved_at: datetime,
    ) -> list[PredictionMarketRecord]:
        records: list[PredictionMarketRecord] = []
        for event in events:
            if not isinstance(event, dict):
                continue
            # Guardia: si el venue ignora el filtro, un evento de otra serie no
            # debe presentarse como hermano.
            event_series = event.get("series") if isinstance(event.get("series"), list) else []
            if series_id not in {str(row.get("id") or "").strip() for row in event_series if isinstance(row, dict)}:
                continue
            stub = self._search_event_stub(event)
            for item in event.get("markets") or []:
                if not isinstance(item, dict):
                    continue
                enriched = dict(item)
                enriched["events"] = [stub]
                records.append(
                    self._normalize_market(enriched, retrieved_at=retrieved_at, origin="polymarket.gamma.series_events")
                )
        return records

    def _series_detail_records(self, series_id: str, *, open_only: bool) -> list[PredictionMarketRecord]:
        cache_key = self.cache.make_key("prediction_markets", self.provider, "series", series_id)
        payload, _ = self._fetch_cached_json(cache_key, f"{self._gamma_base}/series/{series_id}", max_age=REFERENCE_TTL)
        if not isinstance(payload, dict):
            return []
        series_stub = {"id": payload.get("id") or series_id, "title": payload.get("title")}
        stubs = [event for event in payload.get("events") or [] if isinstance(event, dict) and event.get("id")]
        if open_only:
            stubs = [event for event in stubs if str(event.get("closed")).strip().lower() != "true"]
        # Acotado: un evento por petición, los más próximos a resolver primero.
        stubs.sort(key=lambda event: str(event.get("endDate") or "9999"))
        records: list[PredictionMarketRecord] = []
        for stub in stubs[:POLYMARKET_SERIES_FALLBACK_EVENTS]:
            event_id = str(stub.get("id")).strip()
            event_key = self.cache.make_key("prediction_markets", self.provider, "event", event_id)
            event_payload, event_retrieved_at = self._fetch_cached_json(event_key, f"{self._gamma_base}/events/{event_id}")
            if not isinstance(event_payload, dict):
                continue
            event = dict(event_payload)
            if not isinstance(event.get("series"), list) or not event.get("series"):
                event["series"] = [series_stub]
            records.extend(self._series_event_records([event], series_id=series_id, retrieved_at=event_retrieved_at))
        return records

    def build_calibration_summary(self, *, sample_size: int = 30) -> CalibrationSummary:
        records = self.list_markets(status="closed", limit=max(sample_size * 2, 40))
        return self._build_calibration_summary(
            records,
            sample_size=sample_size,
            origin="polymarket.gamma.settlement_convergence",
            transformation_note=(
                "Non-predictive: lastTradePrice on a resolved Polymarket market is the final print before "
                "settlement, recorded after the outcome was effectively known. It is reported only as a "
                "convergence diagnostic and is never bucketed as a calibration input."
            ),
        )

    def _normalize_market(self, raw: dict[str, Any], *, retrieved_at: datetime, origin: str) -> PredictionMarketRecord:
        outcomes = _load_json_list(raw.get("outcomes"))
        outcome_prices = _load_json_list(raw.get("outcomePrices"))
        token_ids = _load_json_list(raw.get("clobTokenIds"))
        resolution_outcome = _resolve_polymarket_outcome(
            outcome_prices,
            closed=str(raw.get("closed")).strip().lower() == "true",
        )
        current_probability = _polymarket_probability_proxy(
            raw.get("lastTradePrice"),
            outcome_prices,
            resolution_outcome=resolution_outcome,
            best_bid=raw.get("bestBid"),
            best_ask=raw.get("bestAsk"),
        )
        resolved_probability = _to_float(outcome_prices[0]) if outcome_prices else None
        nested_event = (raw.get("events") or [None])[0] or {}
        nested_series = ((nested_event.get("series") or [None])[0] or {}) if isinstance(nested_event, dict) else {}
        tags = [
            str(tag.get("label") or "").strip()
            for tag in raw.get("tags", [])
            if str(tag.get("label") or "").strip()
        ]
        category = str(raw.get("category") or nested_event.get("category") or "").strip() or None
        outcome_rows = []
        for index, label in enumerate(outcomes):
            price = _to_float(outcome_prices[index]) if index < len(outcome_prices) else None
            resolved = price in {0.0, 1.0} if price is not None else None
            winner = price == 1.0 if resolved else None
            outcome_rows.append(
                PredictionMarketOutcome(
                    outcome_id=f"{raw.get('id')}:{index}",
                    label=str(label),
                    probability=price,
                    token_id=str(token_ids[index]) if index < len(token_ids) else None,
                    resolved=resolved,
                    winner=winner,
                    source_provider=self.provider,
                    retrieved_at=retrieved_at,
                    origin=origin,
                    transformation_note=None if index == 0 else "Additional venue outcome retained for multi-outcome context.",
                )
            )
        provider_event_id = str(nested_event.get("id") or "").strip() or None
        provider_series_id = str(nested_series.get("id") or "").strip() or None
        return PredictionMarketRecord(
            market_id=f"{self.provider}:{raw.get('id')}",
            venue=self.provider,
            title=str(raw.get("question") or nested_event.get("title") or "").strip(),
            subtitle=str(raw.get("groupItemTitle") or "").strip() or None,
            description=str(raw.get("description") or nested_event.get("description") or "").strip() or None,
            status=_normalize_polymarket_status(raw.get("active"), raw.get("closed"), resolution_outcome),
            category=category,
            event_id=f"{self.provider}:event:{provider_event_id}" if provider_event_id else None,
            event_title=str(nested_event.get("title") or "").strip() or None,
            series_id=f"{self.provider}:series:{provider_series_id}" if provider_series_id else None,
            series_title=str(nested_series.get("title") or "").strip() or None,
            provider_market_id=str(raw.get("id")),
            provider_condition_id=str(raw.get("conditionId") or "").strip() or None,
            provider_event_id=provider_event_id,
            provider_series_id=provider_series_id,
            slug=str(raw.get("slug") or "").strip() or None,
            end_time=_parse_datetime(raw.get("endDate")),
            open_time=_parse_datetime(raw.get("startDate")),
            close_time=_parse_datetime(raw.get("closedTime")),
            current_probability=current_probability,
            probability_label=outcome_rows[0].label if outcome_rows else None,
            volume=_to_float(raw.get("volumeNum") or raw.get("volume")),
            volume_24h=_to_float(raw.get("volume24hr")),
            liquidity=_to_float(raw.get("liquidityNum") or raw.get("liquidity")),
            open_interest=_to_float(nested_event.get("openInterest")),
            best_bid=_to_float(raw.get("bestBid")),
            best_ask=_to_float(raw.get("bestAsk")),
            spread=_to_float(raw.get("spread")),
            recent_price_change=_first_float(raw.get("oneDayPriceChange"), raw.get("oneWeekPriceChange")),
            resolved_probability=resolved_probability,
            resolution_outcome=resolution_outcome,
            image_url=str(raw.get("image") or raw.get("icon") or "").strip() or None,
            resolution_source=str(raw.get("resolutionSource") or nested_event.get("resolutionSource") or "").strip() or None,
            outcomes=outcome_rows,
            tags=tags,
            source_provider=self.provider,
            retrieved_at=retrieved_at,
            origin=origin,
            transformation_note=(
                "Current probability tracks the first listed outcome with Polymarket's displayed-price rule: the "
                "order-book midpoint, or lastTradePrice when the spread is wider than 0.10; resolved "
                "settlement-style outcomePrices are excluded as a predictive proxy."
            ),
        )


class KalshiAdapter(BasePredictionMarketAdapter):
    provider = "kalshi"
    _trade_base = "https://api.elections.kalshi.com/trade-api/v2"

    def list_markets(
        self,
        *,
        status: str = "open",
        limit: int = 50,
        force_refresh: bool = False,
        query: str = "",
        category: str | None = None,
    ) -> list[PredictionMarketRecord]:
        raw_markets: list[tuple[dict[str, Any], str]] = []
        event_metadata: dict[str, dict[str, Any]] = {}
        retrieved_at = ensure_utc(now_utc())
        statuses = self._status_queries(status)
        events_limit = min(max(limit, 50), 200)
        for state in statuses:
            cache_key = self.cache.make_key("prediction_markets", self.provider, "events_screener", state or "all", str(events_limit))
            payload, response_time = self._fetch_cached_json(
                cache_key,
                f"{self._trade_base}/events",
                {"limit": events_limit, "status": state, "with_nested_markets": "true"} if state else {"limit": events_limit, "with_nested_markets": "true"},
                force_refresh=force_refresh,
            )
            retrieved_at = max(retrieved_at, response_time)
            for event in (payload.get("events", []) if isinstance(payload, dict) else []):
                event_ticker = str(event.get("event_ticker") or "").strip()
                event_meta = {
                    "event": {
                        "title": event.get("title"),
                        "category": event.get("category"),
                        "series_ticker": event.get("series_ticker"),
                    }
                }
                if event_ticker:
                    event_metadata[event_ticker] = event_meta
                for market in event.get("markets", []):
                    raw_markets.append((market, "kalshi.events_markets"))
        if status in {"closed", "all"}:
            historical_markets, historical_retrieved_at = self._list_historical_markets(
                limit=events_limit,
                force_refresh=force_refresh,
            )
            retrieved_at = max(retrieved_at, historical_retrieved_at)
            for market in historical_markets:
                raw_markets.append((market, "kalshi.historical_markets"))
        seen: set[str] = set()
        records: list[PredictionMarketRecord] = []
        for item, origin in raw_markets:
            ticker = str(item.get("ticker") or "").strip()
            if not ticker or ticker in seen:
                continue
            item_event_ticker = str(item.get("event_ticker") or "").strip()
            event_payload = event_metadata.get(item_event_ticker)
            if event_payload is None and item_event_ticker:
                fetched_event_payload = self._get_event_payload(item_event_ticker, force_refresh=force_refresh)
                if fetched_event_payload is not None:
                    event_payload, event_retrieved_at = fetched_event_payload
                    event_metadata[item_event_ticker] = event_payload
                    retrieved_at = max(retrieved_at, event_retrieved_at)
            record = self._normalize_market(item, retrieved_at=retrieved_at, origin=origin, event_payload=event_payload)
            if not _matches_market_status(status, record.status):
                continue
            seen.add(ticker)
            records.append(record)
        return records

    def get_market(self, provider_market_id: str, *, force_refresh: bool = False) -> PredictionMarketRecord | None:
        market_response = self._fetch_market_payload(provider_market_id, force_refresh=force_refresh)
        if market_response is None:
            return None
        market_payload, retrieved_at = market_response
        if not isinstance(market_payload, dict):
            return None
        event_payload = self._get_event_payload(
            str(market_payload.get("event_ticker") or "").strip(),
            force_refresh=force_refresh,
        )
        return self._normalize_market(
            market_payload,
            retrieved_at=max(retrieved_at, event_payload[1] if event_payload else retrieved_at),
            origin="kalshi.market_detail",
            event_payload=event_payload[0] if event_payload else None,
        )

    def get_history(self, market: PredictionMarketRecord) -> list[PredictionProbabilityPoint]:
        return self.get_history_window(market, PredictionHistoryWindow()).points

    def get_history_window(
        self,
        market: PredictionMarketRecord,
        window: PredictionHistoryWindow,
    ) -> PredictionHistoryFetch:
        if not market.provider_market_id:
            return PredictionHistoryFetch()
        market_start, market_end = self._history_window(market)
        start_time = market_start
        end_time = market_end
        if window.start is not None:
            start_time = max(start_time, int(window.start.timestamp()))
        if window.end is not None:
            end_time = min(end_time, int(window.end.timestamp()))
        if end_time <= start_time:
            return PredictionHistoryFetch(
                warnings=[
                    "The requested window falls outside the Kalshi market's trading life; no candlesticks were requested.",
                ],
            )

        warnings: list[str] = []
        # With no explicit request, stay span-aware: a two-day market still gets
        # minute bars, a multi-year market does not ask for millions of them.
        requested = window.resolution_minutes or self._history_period_interval(start_time, end_time)
        period_interval = _clamp_choice(requested, KALSHI_PERIOD_INTERVAL_CHOICES)
        # Kalshi caps a candlestick request; widen the bar before dropping data.
        while (
            period_interval < KALSHI_PERIOD_INTERVAL_CHOICES[-1]
            and (end_time - start_time) / (period_interval * 60) > KALSHI_MAX_CANDLESTICKS
        ):
            period_interval = _clamp_choice(period_interval + 1, KALSHI_PERIOD_INTERVAL_CHOICES)
        max_span = KALSHI_MAX_CANDLESTICKS * period_interval * 60
        if end_time - start_time > max_span:
            start_time = end_time - max_span
            warnings.append(
                "Kalshi limits a candlestick request to "
                f"{KALSHI_MAX_CANDLESTICKS} periods; the window was trimmed to the most recent "
                f"{max_span // 86400} days at this resolution.",
            )
        if window.resolution_minutes is not None and period_interval != window.resolution_minutes:
            warnings.append(
                f"Kalshi supports {', '.join(str(choice) for choice in KALSHI_PERIOD_INTERVAL_CHOICES)}-minute "
                f"candlesticks; the {window.resolution_minutes}-minute request was served at "
                f"{period_interval} minutes.",
            )

        points = self._fetch_candlestick_points(market, start_time, end_time, period_interval)
        return PredictionHistoryFetch(
            points=points,
            effective_resolution_minutes=period_interval,
            windowing="provider_window",
            warnings=warnings,
        )

    def _fetch_candlestick_points(
        self,
        market: PredictionMarketRecord,
        start_time: int,
        end_time: int,
        period_interval: int,
    ) -> list[PredictionProbabilityPoint]:
        historical = self._uses_historical_market_data(market)
        cache_scope = "historical" if historical else "live"
        cache_key = self.cache.make_key(
            "prediction_markets",
            self.provider,
            "history",
            cache_scope,
            market.provider_market_id,
            str(period_interval),
            str(start_time),
            str(end_time),
        )
        path = (
            f"{self._trade_base}/historical/markets/{market.provider_market_id}/candlesticks"
            if historical
            else f"{self._trade_base}/series/{market.provider_series_id}/markets/{market.provider_market_id}/candlesticks"
        )
        payload, retrieved_at = self._fetch_cached_json(
            cache_key,
            path,
            {
                "period_interval": period_interval,
                "start_ts": start_time,
                "end_ts": end_time,
            },
            max_age=SETTLED_TTL if historical else LIVE_HISTORY_TTL,
        )
        candles = payload.get("candlesticks", []) if isinstance(payload, dict) else []
        origin = "kalshi.historical_candlesticks" if historical else "kalshi.candlesticks"
        return self._normalize_candlesticks(candles, retrieved_at=retrieved_at, origin=origin)

    def get_order_book(
        self,
        market: PredictionMarketRecord,
        *,
        outcome_token_id: str | None = None,
        force_refresh: bool = False,
    ) -> PredictionOrderBookDepth:
        """Read-only Kalshi depth, normalized onto the YES probability axis.

        Kalshi publishes two bid books. A resting bid to buy NO at p is an offer
        to sell YES at 1-p, so the YES ask side is derived from the NO book
        rather than left missing.
        """
        del outcome_token_id
        if not market.provider_market_id:
            return PredictionOrderBookDepth(
                market_id=market.market_id,
                venue=self.provider,
                warnings=["Kalshi depth requires a market ticker."],
                source_provider=self.provider,
                origin="kalshi.orderbook",
            )
        cache_key = self.cache.make_key("prediction_markets", self.provider, "orderbook", market.provider_market_id)
        payload, retrieved_at = self._fetch_cached_json(
            cache_key,
            f"{self._trade_base}/markets/{market.provider_market_id}/orderbook",
            {"depth": KALSHI_ORDERBOOK_DEPTH},
            force_refresh=force_refresh,
        )
        book = payload.get("orderbook", {}) if isinstance(payload, dict) else {}
        yes_rows = book.get("yes") if isinstance(book, dict) else None
        no_rows = book.get("no") if isinstance(book, dict) else None
        bids = _book_levels(_kalshi_levels(yes_rows), descending=True)
        asks = _book_levels(
            ((1.0 - price, size) for price, size in _kalshi_levels(no_rows) if price is not None and size is not None),
            descending=False,
        )
        warnings: list[str] = []
        if not bids and not asks:
            warnings.append("Kalshi returned no resting depth for this market.")
        return build_order_book_depth(
            market_id=market.market_id,
            venue=self.provider,
            bids=bids,
            asks=asks,
            outcome_id=market.outcomes[0].outcome_id if market.outcomes else None,
            outcome_label="Yes",
            token_id=None,
            retrieved_at=retrieved_at,
            origin="kalshi.orderbook",
            warnings=warnings,
            transformation_note=(
                "Kalshi publishes separate Yes and No bid books. The Yes ask side shown here is the No bid book "
                "converted as one minus its price; sizes are contracts and notional is size multiplied by price. "
                "Read-only market data."
            ),
        )

    def get_wallet_summary(self, market: PredictionMarketRecord) -> WalletSummary:
        cache_key = self.cache.make_key("prediction_markets", self.provider, "trades", market.provider_market_id)
        payload, retrieved_at = self._fetch_cached_json(
            cache_key,
            f"{self._trade_base}/markets/trades",
            {"ticker": market.provider_market_id, "limit": 100},
        )
        trades = payload.get("trades", []) if isinstance(payload, dict) else []
        side_rows: dict[str, dict[str, Any]] = {
            "yes": {"trade_count": 0, "total_size": 0.0, "price_x_size": 0.0},
            "no": {"trade_count": 0, "total_size": 0.0, "price_x_size": 0.0},
        }
        total_size = 0.0
        for trade in trades:
            taker_side = str(trade.get("taker_side") or "").lower()
            if taker_side not in side_rows:
                continue
            count = _to_float(trade.get("count_fp")) or 0.0
            price = _to_float(trade.get("yes_price_dollars") if taker_side == "yes" else trade.get("no_price_dollars"))
            side_rows[taker_side]["trade_count"] += 1
            side_rows[taker_side]["total_size"] += count
            if price is not None:
                side_rows[taker_side]["price_x_size"] += count * price
            total_size += count
        total_notional = sum(item["price_x_size"] for item in side_rows.values())
        participant_rows = []
        for side, item in side_rows.items():
            if item["total_size"] <= 0:
                continue
            avg_price = item["price_x_size"] / item["total_size"]
            current_edge = None
            if market.current_probability is not None:
                current_edge = market.current_probability - avg_price if side == "yes" else (1 - market.current_probability) - avg_price
            participant_rows.append(
                WalletActivityRecord(
                    participant_id=f"{self.provider}:flow:{side}",
                    display_name="Yes Takers" if side == "yes" else "No Takers",
                    venue=self.provider,
                    side=side,
                    outcome_label="Yes" if side == "yes" else "No",
                    trade_count=int(item["trade_count"]),
                    total_size=float(item["total_size"]),
                    average_price=float(avg_price),
                    first_seen=None,
                    last_seen=None,
                    current_edge=current_edge,
                    source_provider=self.provider,
                    retrieved_at=retrieved_at,
                    origin="kalshi.market_trades",
                    transformation_note="Kalshi public market-data trades do not expose wallet identifiers; this row aggregates taker-side flow instead.",
                )
            )
        shares = [item["total_size"] / total_size for item in side_rows.values() if total_size > 0 and item["total_size"] > 0]
        return WalletSummary(
            market_id=market.market_id,
            venue=self.provider,
            concentration_hhi=sum(share * share for share in shares) if shares else None,
            top_participant_share=max(shares) if shares else None,
            total_trades=sum(item.trade_count for item in participant_rows),
            total_notional=total_notional,
            participants=participant_rows,
            warnings=["Kalshi public market-data endpoints do not expose wallet addresses; showing aggregate recent taker flow instead."],
            source_provider=self.provider,
            retrieved_at=retrieved_at,
            origin="kalshi.market_trades",
            transformation_note="Wallet identities are unavailable on Kalshi public market-data endpoints; this summary is flow-based rather than wallet-based.",
        )

    def list_event_markets(self, market: PredictionMarketRecord, *, limit: int = 12) -> list[PredictionMarketRecord]:
        event_ticker = market.provider_event_id
        if not event_ticker:
            return []
        event_payload = self._get_event_payload(event_ticker)
        if event_payload is None:
            return []
        payload, retrieved_at = event_payload
        raw_markets = payload.get("markets", []) if isinstance(payload, dict) else []
        records = [
            self._normalize_market(
                item,
                retrieved_at=retrieved_at,
                origin="kalshi.event_markets",
                event_payload=payload,
            )
            for item in raw_markets
        ]
        return [record for record in records if record.market_id != market.market_id][:limit]

    def list_series_markets(self, market: PredictionMarketRecord, *, limit: int = 120) -> list[PredictionMarketRecord]:
        """Contratos de otros eventos de la misma serie de Kalshi (GUA-20261021-15)."""
        series_ticker = market.provider_series_id
        if not series_ticker:
            return []
        status_key = "open" if market.status == "open" else "all"
        params: dict[str, Any] = {
            "series_ticker": series_ticker,
            "with_nested_markets": "true",
            "limit": KALSHI_SERIES_EVENT_LIMIT,
        }
        if status_key == "open":
            params["status"] = "open"
        cache_key = self.cache.make_key("prediction_markets", self.provider, "series_events", series_ticker, status_key)
        payload, retrieved_at = self._fetch_cached_json(cache_key, f"{self._trade_base}/events", params)
        records: list[PredictionMarketRecord] = []
        for event in (payload.get("events", []) if isinstance(payload, dict) else []):
            if not isinstance(event, dict):
                continue
            # Guardia: un evento de otra serie no es hermano aunque llegue en la respuesta.
            if str(event.get("series_ticker") or "").strip() != series_ticker:
                continue
            event_payload = {
                "event": {
                    "title": event.get("title"),
                    "category": event.get("category"),
                    "series_ticker": event.get("series_ticker"),
                }
            }
            for item in event.get("markets") or []:
                if not isinstance(item, dict):
                    continue
                records.append(
                    self._normalize_market(
                        item,
                        retrieved_at=retrieved_at,
                        origin="kalshi.series_events",
                        event_payload=event_payload,
                    )
                )
        return [record for record in records if record.market_id != market.market_id][:limit]

    def build_calibration_summary(self, *, sample_size: int = 30) -> CalibrationSummary:
        records = self.list_markets(status="closed", limit=max(sample_size * 2, 40))
        return self._build_calibration_summary(
            records,
            sample_size=sample_size,
            origin="kalshi.settlement_convergence",
            transformation_note=(
                "Non-predictive: last_price_dollars on a settled Kalshi market is the final print before "
                "settlement, recorded after the outcome was effectively known. It is reported only as a "
                "convergence diagnostic and is never bucketed as a calibration input."
            ),
        )

    def _status_queries(self, status: str) -> list[str | None]:
        if status == "open":
            return ["open"]
        if status == "closed":
            return ["closed", "settled"]
        return [None]

    def _get_event_payload(self, event_ticker: str, *, force_refresh: bool = False) -> tuple[dict[str, Any], datetime] | None:
        if not event_ticker:
            return None
        cache_key = self.cache.make_key("prediction_markets", self.provider, "event", event_ticker)
        payload, retrieved_at = self._fetch_cached_json(
            cache_key,
            f"{self._trade_base}/events/{event_ticker}",
            force_refresh=force_refresh,
        )
        if not isinstance(payload, dict):
            return None
        return payload, retrieved_at

    def _list_historical_markets(
        self,
        *,
        limit: int,
        force_refresh: bool,
    ) -> tuple[list[dict[str, Any]], datetime]:
        target = min(max(limit, 1), 1000)
        markets: list[dict[str, Any]] = []
        retrieved_at = ensure_utc(now_utc())
        cursor = ""
        while len(markets) < target:
            page_limit = min(target - len(markets), 1000)
            params: dict[str, Any] = {"limit": page_limit}
            if cursor:
                params["cursor"] = cursor
            cache_key = self.cache.make_key(
                "prediction_markets",
                self.provider,
                "historical_markets",
                str(page_limit),
                cursor or "start",
            )
            payload, response_time = self._fetch_cached_json(
                cache_key,
                f"{self._trade_base}/historical/markets",
                params,
                force_refresh=force_refresh,
                max_age=SETTLED_LIST_TTL,
            )
            retrieved_at = max(retrieved_at, response_time)
            page_rows = payload.get("markets", []) if isinstance(payload, dict) else []
            if not isinstance(page_rows, list) or not page_rows:
                break
            markets.extend(item for item in page_rows if isinstance(item, dict))
            cursor = str(payload.get("cursor") or "").strip() if isinstance(payload, dict) else ""
            if not cursor:
                break
        return markets[:target], retrieved_at

    def _fetch_market_payload(
        self,
        provider_market_id: str,
        *,
        force_refresh: bool = False,
    ) -> tuple[dict[str, Any], datetime] | None:
        attempts = (
            ("live", f"{self._trade_base}/markets/{provider_market_id}"),
            ("historical", f"{self._trade_base}/historical/markets/{provider_market_id}"),
        )
        last_error: Exception | None = None
        for scope, url in attempts:
            cache_key = self.cache.make_key("prediction_markets", self.provider, "detail", scope, provider_market_id)
            try:
                payload, retrieved_at = self._fetch_cached_json(
                    cache_key,
                    url,
                    force_refresh=force_refresh,
                    max_age=SETTLED_TTL if scope == "historical" else LIVE_QUOTE_TTL,
                )
            except Exception as exc:
                last_error = exc
                continue
            market_payload = payload.get("market") if isinstance(payload, dict) else None
            if isinstance(market_payload, dict):
                return market_payload, retrieved_at
        if last_error is not None:
            raise last_error
        return None

    def _get_historical_cutoff(self) -> datetime | None:
        cache_key = self.cache.make_key("prediction_markets", self.provider, "historical_cutoff")
        payload, _ = self._fetch_cached_json(
            cache_key,
            f"{self._trade_base}/historical/cutoff",
            max_age=SETTLED_LIST_TTL,
        )
        if not isinstance(payload, dict):
            return None
        return _parse_datetime(payload.get("market_settled_ts"))

    def _uses_historical_market_data(self, market: PredictionMarketRecord) -> bool:
        if market.status not in {"closed", "resolved"}:
            return False
        settled_at = ensure_utc(market.close_time or market.end_time)
        if settled_at is None:
            return False
        cutoff = ensure_utc(self._get_historical_cutoff())
        if cutoff is None:
            return False
        return settled_at < cutoff

    @staticmethod
    def _history_window(market: PredictionMarketRecord) -> tuple[int, int]:
        current_time = ensure_utc(now_utc())
        market_end = ensure_utc(market.close_time or market.end_time)
        end_dt = min(market_end, current_time) if market_end is not None else current_time
        start_dt = ensure_utc(market.open_time) or end_dt - timedelta(days=30)
        start_ts = int(start_dt.timestamp())
        end_ts = int(end_dt.timestamp())
        return start_ts, end_ts

    @staticmethod
    def _history_period_interval(start_ts: int, end_ts: int) -> int:
        span_seconds = max(end_ts - start_ts, 0)
        if span_seconds <= 3 * 24 * 60 * 60:
            return 1
        if span_seconds <= 180 * 24 * 60 * 60:
            return 60
        return 1440

    def _normalize_candlesticks(
        self,
        candles: list[dict[str, Any]],
        *,
        retrieved_at: datetime,
        origin: str,
    ) -> list[PredictionProbabilityPoint]:
        points: list[PredictionProbabilityPoint] = []
        for candle in candles:
            if "end_period_ts" not in candle:
                continue
            price = candle.get("price") or {}
            yes_bid = candle.get("yes_bid") or {}
            yes_ask = candle.get("yes_ask") or {}
            probability = _first_float(price.get("close_dollars"), price.get("close"))
            bid = _first_float(yes_bid.get("close_dollars"), yes_bid.get("close"))
            ask = _first_float(yes_ask.get("close_dollars"), yes_ask.get("close"))
            if probability is None:
                probability = _midpoint(bid, ask)
            if probability is None:
                continue
            points.append(
                PredictionProbabilityPoint(
                    timestamp=datetime.fromtimestamp(int(candle["end_period_ts"]), tz=timezone.utc),
                    probability=probability,
                    volume=_first_float(candle.get("volume_fp"), candle.get("volume")),
                    open_interest=_first_float(candle.get("open_interest_fp"), candle.get("open_interest")),
                    bid=bid,
                    ask=ask,
                    spread=_spread(bid, ask),
                    source_provider=self.provider,
                    retrieved_at=retrieved_at,
                    origin=origin,
                    transformation_note="Kalshi yes-side dollar prices are treated as implied probabilities for binary contracts.",
                )
            )
        points.sort(key=lambda point: point.timestamp)
        return points

    def _normalize_market(
        self,
        raw: dict[str, Any],
        *,
        retrieved_at: datetime,
        origin: str,
        event_payload: dict[str, Any] | None = None,
    ) -> PredictionMarketRecord:
        event = (event_payload or {}).get("event", {}) if event_payload else {}
        series_ticker = str(event.get("series_ticker") or "").strip() or None
        resolution_outcome = _resolve_kalshi_outcome(raw.get("result"))
        # Kalshi no publica regla de probabilidad mostrada (help.kalshi.com y docs.kalshi.com, revisados
        # el 2026-11-27); Gamma le aplica la de Polymarket para que una operación suelta en un mercado fino
        # no sea el titular: punto medio del libro Yes salvo diferencial > 0,10, entonces el último precio.
        current_probability = _polymarket_probability_proxy(
            raw.get("last_price_dollars"),
            [],
            resolution_outcome=resolution_outcome,
            best_bid=raw.get("yes_bid_dollars"),
            best_ask=raw.get("yes_ask_dollars"),
        )
        if current_probability is None and resolution_outcome is None:
            current_probability = _first_float(
                _midpoint(raw.get("yes_bid_dollars"), raw.get("yes_ask_dollars")),
                raw.get("yes_bid_dollars"),
                raw.get("yes_ask_dollars"),
            )
        resolved_probability = 1.0 if resolution_outcome is True else 0.0 if resolution_outcome is False else None
        return PredictionMarketRecord(
            market_id=f"{self.provider}:{raw.get('ticker')}",
            venue=self.provider,
            title=str(raw.get("title") or event.get("title") or "").strip(),
            subtitle=_first_str(raw.get("yes_sub_title"), raw.get("subtitle"), event.get("sub_title")),
            description=_first_str(raw.get("rules_primary"), raw.get("rules_secondary")),
            status=_normalize_kalshi_status(raw.get("status"), resolution_outcome),
            category=str(event.get("category") or "").strip() or None,
            event_id=f"{self.provider}:event:{raw.get('event_ticker')}" if raw.get("event_ticker") else None,
            event_title=str(event.get("title") or "").strip() or None,
            series_id=f"{self.provider}:series:{series_ticker}" if series_ticker else None,
            series_title=series_ticker,
            provider_market_id=str(raw.get("ticker")),
            provider_condition_id=None,
            provider_event_id=str(raw.get("event_ticker") or "").strip() or None,
            provider_series_id=series_ticker,
            slug=str(raw.get("ticker") or "").strip() or None,
            end_time=_parse_datetime(raw.get("expiration_time")),
            open_time=_parse_datetime(raw.get("open_time")),
            close_time=_parse_datetime(raw.get("close_time") or raw.get("settlement_ts")),
            current_probability=current_probability,
            probability_label="Yes",
            volume=_to_float(raw.get("volume_fp")),
            volume_24h=_to_float(raw.get("volume_24h_fp")),
            liquidity=_to_float(raw.get("liquidity_dollars")),
            open_interest=_to_float(raw.get("open_interest_fp")),
            best_bid=_to_float(raw.get("yes_bid_dollars")),
            best_ask=_to_float(raw.get("yes_ask_dollars")),
            spread=_spread(_to_float(raw.get("yes_bid_dollars")), _to_float(raw.get("yes_ask_dollars"))),
            recent_price_change=(
                current_probability - (_to_float(raw.get("previous_price_dollars")) or current_probability)
                if current_probability is not None
                else None
            ),
            resolved_probability=resolved_probability,
            resolution_outcome=resolution_outcome,
            image_url=None,
            resolution_source=_first_str(raw.get("rules_primary"), raw.get("rules_secondary")),
            outcomes=[
                PredictionMarketOutcome(
                    outcome_id=f"{raw.get('ticker')}:yes",
                    label="Yes",
                    probability=current_probability,
                    resolved=resolution_outcome is not None,
                    winner=resolution_outcome is True,
                    source_provider=self.provider,
                    retrieved_at=retrieved_at,
                    origin=origin,
                ),
                PredictionMarketOutcome(
                    outcome_id=f"{raw.get('ticker')}:no",
                    label="No",
                    probability=(1 - current_probability) if current_probability is not None else None,
                    resolved=resolution_outcome is not None,
                    winner=resolution_outcome is False,
                    source_provider=self.provider,
                    retrieved_at=retrieved_at,
                    origin=origin,
                    transformation_note="Derived as one minus the normalized Yes probability.",
                ),
            ],
            tags=[str(event.get("category") or "").strip()] if str(event.get("category") or "").strip() else [],
            source_provider=self.provider,
            retrieved_at=retrieved_at,
            origin=origin,
            transformation_note=(
                "Current probability is the Yes order-book midpoint, or last_price_dollars when the spread is wider "
                "than 0.10 (Gamma applies Polymarket's published display rule; Kalshi publishes none)."
            ),
        )


def _outcome_for_token(market: PredictionMarketRecord, token_id: str | None):
    if token_id:
        for outcome in market.outcomes:
            if outcome.token_id == token_id:
                return outcome
    return market.outcomes[0] if market.outcomes else None


def _kalshi_levels(rows: Any) -> list[tuple[float | None, float | None]]:
    """Normalize `[[price, size], ...]` where price may be cents or dollars."""
    levels: list[tuple[float | None, float | None]] = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, (list, tuple)) or len(row) < 2:
            continue
        price = _to_float(row[0])
        size = _to_float(row[1])
        if price is None or size is None:
            continue
        levels.append((price / 100.0 if price > 1.0 else price, size))
    return levels


def _book_levels(
    rows,
    *,
    descending: bool,
    limit: int = ORDER_BOOK_LEVEL_LIMIT,
) -> list[PredictionBookLevel]:
    cleaned = [
        (price, size)
        for price, size in rows
        if price is not None and size is not None and size > 0 and 0.0 <= price <= 1.0
    ]
    cleaned.sort(key=lambda level: level[0], reverse=descending)
    levels: list[PredictionBookLevel] = []
    cumulative_size = 0.0
    cumulative_notional = 0.0
    for price, size in cleaned[:limit]:
        notional = price * size
        cumulative_size += size
        cumulative_notional += notional
        levels.append(
            PredictionBookLevel(
                price=price,
                size=size,
                notional=notional,
                cumulative_size=cumulative_size,
                cumulative_notional=cumulative_notional,
            )
        )
    return levels


def build_order_book_depth(
    *,
    market_id: str,
    venue: str,
    bids: list[PredictionBookLevel],
    asks: list[PredictionBookLevel],
    outcome_id: str | None,
    outcome_label: str | None,
    token_id: str | None,
    retrieved_at: datetime,
    origin: str,
    transformation_note: str,
    warnings: list[str] | None = None,
    depth_band: float = ORDER_BOOK_DEPTH_BAND,
    reference_clip: float = ORDER_BOOK_REFERENCE_CLIP,
) -> PredictionOrderBookDepth:
    """Turn two ladders into the numbers a spread reading needs to be meaningful."""
    best_bid = bids[0].price if bids else None
    best_ask = asks[0].price if asks else None
    mid = (best_bid + best_ask) / 2.0 if best_bid is not None and best_ask is not None else None
    spread = (best_ask - best_bid) if best_bid is not None and best_ask is not None else None

    bid_band = (
        sum(level.notional for level in bids if best_bid is not None and level.price >= best_bid - depth_band)
        if bids
        else None
    )
    ask_band = (
        sum(level.notional for level in asks if best_ask is not None and level.price <= best_ask + depth_band)
        if asks
        else None
    )
    imbalance = None
    if bid_band is not None and ask_band is not None and (bid_band + ask_band) > 0:
        imbalance = (bid_band - ask_band) / (bid_band + ask_band)

    return PredictionOrderBookDepth(
        market_id=market_id,
        venue=venue,
        outcome_id=outcome_id,
        outcome_label=outcome_label,
        token_id=token_id,
        best_bid=best_bid,
        best_ask=best_ask,
        mid=mid,
        spread=spread,
        bids=bids,
        asks=asks,
        depth_band=depth_band,
        bid_notional_within_band=bid_band,
        ask_notional_within_band=ask_band,
        total_bid_notional=sum(level.notional for level in bids) if bids else None,
        total_ask_notional=sum(level.notional for level in asks) if asks else None,
        depth_imbalance=imbalance,
        reference_clip_notional=reference_clip,
        bid_slippage_reference=_sweep_slippage(bids, reference_clip, best_bid, sell_side=True),
        ask_slippage_reference=_sweep_slippage(asks, reference_clip, best_ask, sell_side=False),
        warnings=list(warnings or []),
        source_provider=venue,
        retrieved_at=retrieved_at,
        origin=origin,
        transformation_note=transformation_note,
    )


def _sweep_slippage(
    levels: list[PredictionBookLevel],
    clip_notional: float,
    touch: float | None,
    *,
    sell_side: bool,
) -> float | None:
    """Probability points between the touch and the average fill for a clip.

    `None` when the book cannot absorb the clip at all, which is itself the
    answer: a spread that looks tradable on a two-level book is not.
    """
    if not levels or touch is None or clip_notional <= 0:
        return None
    remaining = clip_notional
    filled_notional = 0.0
    filled_size = 0.0
    for level in levels:
        if remaining <= 0:
            break
        take_notional = min(level.notional, remaining)
        if level.price <= 0:
            continue
        take_size = take_notional / level.price
        filled_notional += take_notional
        filled_size += take_size
        remaining -= take_notional
    if remaining > 0 or filled_size <= 0:
        return None
    average_price = filled_notional / filled_size
    return (touch - average_price) if sell_side else (average_price - touch)


def build_settlement_convergence(records: list[PredictionMarketRecord]) -> CalibrationConvergence | None:
    """Measure how close the final print already was to the realized outcome.

    A high share of settlement prints sitting within a few points of 0 or 1 is
    the evidence that bucketing on that price would report near-perfect
    calibration by construction.
    """
    rows = [
        (record.current_probability, 1.0 if record.resolution_outcome else 0.0)
        for record in records
        if record.current_probability is not None and record.resolution_outcome is not None
    ]
    if not rows:
        return None
    distances = [abs(probability - outcome) for probability, outcome in rows]
    return CalibrationConvergence(
        sample_size=len(rows),
        average_settlement_probability=sum(probability for probability, _ in rows) / len(rows),
        average_distance_to_outcome=sum(distances) / len(distances),
        share_within_five_points=sum(1 for distance in distances if distance <= 0.05) / len(distances),
        note=(
            "Distance between the venue's final print and the realized outcome. A small distance means the price "
            "had already converged, which is why settlement prints are excluded from the calibration input."
        ),
    )


def _parse_datetime(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text or text.startswith("0001-01-01"):
        return None
    text = text.replace("Z", "+00:00")
    try:
        return ensure_utc(datetime.fromisoformat(text))
    except ValueError:
        return None


def _parse_timestamp(value: Any) -> datetime | None:
    numeric = _to_float(value)
    if numeric is None:
        return None
    try:
        return datetime.fromtimestamp(int(numeric), tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _load_json_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    text = str(value or "").strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def _display_name(name: Any, pseudonym: Any, wallet: str) -> str:
    for candidate in (name, pseudonym):
        text = str(candidate or "").strip()
        if text:
            return text
    return f"{wallet[:6]}...{wallet[-4:]}"


def _first_float(*values: Any) -> float | None:
    for value in values:
        parsed = _to_float(value)
        if parsed is not None:
            return parsed
    return None


def _first_str(*values: Any) -> str | None:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return None


def _midpoint(left: Any, right: Any) -> float | None:
    left_value = _to_float(left)
    right_value = _to_float(right)
    if left_value is None or right_value is None:
        return None
    return (left_value + right_value) / 2.0


def _spread(bid: float | None, ask: float | None) -> float | None:
    if bid is None or ask is None:
        return None
    return ask - bid


def _resolve_polymarket_outcome(outcome_prices: list[Any], *, closed: bool = False) -> bool | None:
    """Realized outcome from settled outcome prices.

    Recent settlements report exact `["1","0"]`, but older ones report the
    near-integer floats the AMM left behind (verified 2026-07-27:
    `0.9999989...` for the winning side). The tolerant reading is applied only
    to markets the venue already marks closed, so a live 0.999 quote is never
    mistaken for a settlement.
    """
    if not outcome_prices:
        return None
    first = _to_float(outcome_prices[0])
    second = _to_float(outcome_prices[1]) if len(outcome_prices) > 1 else None
    if first == 1.0:
        return True
    if first == 0.0 and second == 1.0:
        return False
    if not closed or first is None:
        return None
    if first >= 1.0 - POLYMARKET_SETTLEMENT_EPSILON and (second is None or second <= POLYMARKET_SETTLEMENT_EPSILON):
        return True
    if first <= POLYMARKET_SETTLEMENT_EPSILON and second is not None and second >= 1.0 - POLYMARKET_SETTLEMENT_EPSILON:
        return False
    return None


def _polymarket_probability_proxy(
    last_trade_price: Any,
    outcome_prices: list[Any],
    *,
    resolution_outcome: bool | None,
    best_bid: Any = None,
    best_ask: Any = None,
) -> float | None:
    # Regla de precio mostrado de Polymarket (help.polymarket.com, "How are prices calculated?",
    # revisada el 2026-11-24): el punto medio del libro, salvo que el diferencial supere 0,10; entonces
    # el último precio negociado. Visto en vivo: una operación suelta a 0,341 con el libro 0,09/0,139.
    bid, ask = _to_float(best_bid), _to_float(best_ask)
    if resolution_outcome is None and bid is not None and ask is not None and 0.0 <= bid <= ask <= 1.0:
        if ask - bid <= POLYMARKET_DISPLAY_SPREAD_MAX + 1e-9:
            return round((bid + ask) / 2.0, 6)
    probability = _to_float(last_trade_price)
    if probability is not None:
        return probability
    if resolution_outcome is not None:
        return None
    return _to_float(outcome_prices[0]) if outcome_prices else None


def _resolve_kalshi_outcome(result: Any) -> bool | None:
    normalized = str(result or "").strip().lower()
    if normalized == "yes":
        return True
    if normalized == "no":
        return False
    return None


def _normalize_polymarket_status(active: Any, closed: Any, resolution_outcome: bool | None) -> str:
    if resolution_outcome is not None:
        return "resolved"
    if str(closed).lower() == "true":
        return "closed"
    if str(active).lower() == "true":
        return "open"
    return "inactive"


def _normalize_kalshi_status(raw_status: Any, resolution_outcome: bool | None) -> str:
    status = str(raw_status or "").strip().lower()
    if resolution_outcome is not None:
        return "resolved"
    if status in {"active", "open"}:
        return "open"
    if status:
        return "closed"
    return "inactive"


def _matches_market_status(requested_status: str, market_status: str) -> bool:
    normalized_request = str(requested_status or "open").strip().lower()
    normalized_status = str(market_status or "").strip().lower()
    if normalized_request == "all":
        return True
    if normalized_request == "closed":
        return normalized_status in {"closed", "resolved"}
    if normalized_request == "open":
        return normalized_status == "open"
    return normalized_status == normalized_request


def _market_probability_for_outcome(
    market: PredictionMarketRecord,
    outcome_label: Any,
    fallback_probability: float | None = None,
) -> float | None:
    label = str(outcome_label or "").strip().lower()
    if label:
        for outcome in market.outcomes:
            if str(outcome.label or "").strip().lower() == label:
                return outcome.probability
    return fallback_probability


def _signed_trade_edge(current_probability: float | None, average_price: float | None, trade_side: str) -> float | None:
    if current_probability is None or average_price is None:
        return None
    if str(trade_side or "").strip().lower() == "sell":
        return average_price - current_probability
    return current_probability - average_price


def _min_dt(left: datetime | None, right: datetime | None) -> datetime | None:
    if left is None:
        return right
    if right is None:
        return left
    return left if left <= right else right


def _max_dt(left: datetime | None, right: datetime | None) -> datetime | None:
    if left is None:
        return right
    if right is None:
        return left
    return left if left >= right else right
