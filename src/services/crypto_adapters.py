from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, NamedTuple
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from src.models.crypto import (
    CryptoBasketConstituent,
    CryptoDexLiquiditySummary,
    CryptoDexPoolRecord,
    CryptoNarrativeBasketRecord,
    CryptoPricePoint,
    CryptoTokenRecord,
)
from src.services.cache import CacheService
from src.utils.time import ensure_utc, now_utc


JsonFetcher = Callable[[str, dict[str, Any] | None, dict[str, str] | None], Any]

_STALE_FALLBACK_AGE = timedelta(days=30)
_MARKET_CACHE_AGE = timedelta(minutes=20)
_DETAIL_CACHE_AGE = timedelta(minutes=20)
_HISTORY_CACHE_AGE = timedelta(hours=6)
_NARRATIVE_CACHE_AGE = timedelta(hours=4)
_NETWORK_CACHE_AGE = timedelta(days=30)
# La lista de miembros de una categoría cambia despacio, así que se guarda un día.
_CATEGORY_MEMBER_CACHE_AGE = timedelta(hours=24)
# CoinGecko devuelve como mucho 250 filas por página: una lista de 250 está recortada.
_CATEGORY_MEMBER_PAGE_SIZE = 250
# Sin clave, la API pública de CoinGecko responde 429 tras unas cinco llamadas seguidas
# (comprobado el 2026-12-02), así que cada carga pide como mucho dos listas de miembros nuevas.
_PUBLIC_MEMBER_FETCH_BUDGET = 2
# Clave de la lista de mercados de la pantalla: `list_tokens` siempre pide 250 filas en la práctica.
_SCREEN_MARKET_TARGET = 250

# Cada narrativa apunta a una categoría concreta de CoinGecko por su id. Las palabras clave solo
# sirven de respaldo si el id desaparece, y se comparan como palabras completas: con subcadenas,
# "ai" encajaba dentro de "chain" (GUA-20261202-3).
_PREFERRED_NARRATIVES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("Layer 1", "layer-1", ("layer 1", "l1")),
    ("Layer 2", "layer-2", ("layer 2", "l2")),
    ("Layer 3", "layer-3-l3", ("layer 3", "l3")),
    ("DeFi", "decentralized-finance-defi", ("decentralized finance", "defi")),
    ("AI", "artificial-intelligence", ("artificial intelligence", "ai")),
    ("DePIN", "depin", ("depin",)),
    ("Gaming", "gaming", ("gaming", "gamefi")),
    ("Meme", "meme-token", ("meme", "memecoin")),
)

# GUA-20261203-1: un pool que la búsqueda empareja solo por símbolo cuenta en los totales DEX si su precio
# está a menos de este porcentaje del agregado de CoinGecko. El 2026-12-03, los pares "BTC / USDC" de Solana
# que sumaban 2.290 M USD de reserva a BTC cotizaban entre un 19 % y un 49 % por encima de Bitcoin.
_SEARCH_PRICE_TOLERANCE_PCT = 10.0
# Cuántos pools descartados se devuelven para enseñarlos con su motivo.
_EXCLUDED_POOL_LIMIT = 6

# GUA-20261202-6: categorías de CoinGecko cuyos miembros no miden flujo de investigación cripto. La rotación
# de una stablecoin es liquidación y un activo tokenizado sigue un precio fuera de la cadena. La categoría
# "tokenized-products" es "Tokenized Assets" (fondos, crédito, oro, acciones); no incluye BTC ni ETH
# envueltos (comprobado el 2026-12-03).
_ASSET_CLASS_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("stablecoin", "stablecoins"),
    ("tokenized_asset", "tokenized-products"),
)


class CryptoProviderUnavailableError(RuntimeError):
    """El proveedor no respondió y Gamma no guarda copia del dato (GUA-20261202-10).

    La API lo convierte en un 503 con este texto, en lugar de un 500 sin cabeceras CORS.
    """

    def __init__(self, provider_label: str, cause: BaseException) -> None:
        self.provider_label = provider_label
        self.rate_limited = _is_rate_limit(cause)
        if self.rate_limited:
            message = (
                f"{provider_label} is rate-limiting Gamma's requests (HTTP 429) and no stored copy of this data "
                "exists yet. Try again in about a minute."
            )
            if provider_label == "CoinGecko":
                message += " A free CoinGecko Demo key in COINGECKO_API_KEY raises the limit."
        else:
            message = f"{provider_label} did not answer ({_describe_error(cause)}) and no stored copy of this data exists yet."
        super().__init__(message)


class _Fetched(NamedTuple):
    """Carga útil, hora en que se obtuvo y, si se sirvió una copia guardada tras un fallo, la nota que lo dice."""

    payload: Any
    retrieved_at: datetime
    fallback_note: str | None = None


class _KeyLocks:
    """Un candado por clave de caché: varias peticiones simultáneas del mismo dato hacen una sola llamada."""

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}

    def lock_for(self, key: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())


def _cached_entry(cache: CacheService, cache_key: str, *, max_age: timedelta) -> tuple[Any, datetime] | None:
    """Carga útil guardada y su hora de obtención, si la entrada existe y no supera `max_age`."""
    cached = cache.get_json_entry(cache_key, max_age=max_age)
    if isinstance(cached, dict) and isinstance(cached.get("value"), dict):
        value = cached["value"]
        if "payload" in value and "retrieved_at" in value:
            retrieved_at = _parse_datetime(value.get("retrieved_at")) or ensure_utc(now_utc())
            return value.get("payload"), retrieved_at
    return None


def _single_flight_fetch(
    *,
    cache: CacheService,
    locks: _KeyLocks,
    cache_key: str,
    fetch: Callable[[], Any],
    force_refresh: bool,
    max_age: timedelta,
    provider_label: str,
) -> _Fetched:
    """Lee la caché o llama al proveedor, con una sola llamada a la vez por clave (GUA-20261202-10).

    Al elegir un token, el frontend pide detalle, historia, liquidez, flujo y comparación a la vez, y
    cuatro de esas rutas leen el mismo detalle: la primera petición llama y las demás esperan y leen lo
    que dejó en la caché. Si el proveedor falla, se sirve la copia guardada con una nota visible; sin
    copia, se lanza `CryptoProviderUnavailableError`.
    """
    if not force_refresh:
        cached = _cached_entry(cache, cache_key, max_age=max_age)
        if cached is not None:
            return _Fetched(*cached)
    requested_at = ensure_utc(now_utc()) or datetime.now(timezone.utc)
    with locks.lock_for(cache_key):
        cached = _cached_entry(cache, cache_key, max_age=max_age)
        # Otra petición trajo el dato mientras esta esperaba; con force_refresh solo vale si es posterior.
        if cached is not None and (not force_refresh or cached[1] >= requested_at):
            return _Fetched(*cached)
        try:
            payload = fetch()
        except Exception as exc:
            stale = _cached_entry(cache, cache_key, max_age=_STALE_FALLBACK_AGE)
            if stale is not None:
                return _Fetched(stale[0], stale[1], _fallback_note(provider_label, exc, stale[1]))
            raise CryptoProviderUnavailableError(provider_label, exc) from exc
        retrieved_at = ensure_utc(now_utc()) or datetime.now(timezone.utc)
        cache.set_json(
            cache_key,
            {
                "retrieved_at": retrieved_at.isoformat(),
                "payload": payload,
            },
        )
        return _Fetched(payload, retrieved_at)


def _is_rate_limit(exc: BaseException) -> bool:
    if isinstance(exc, HTTPError):
        return exc.code == 429
    return "429" in str(exc) or "too many requests" in str(exc).lower()


def _describe_error(exc: BaseException) -> str:
    if isinstance(exc, HTTPError):
        return f"HTTP {exc.code}"
    text = str(exc).strip()
    return text[:160] if text else type(exc).__name__


def _fallback_note(provider_label: str, exc: BaseException, stored_at: datetime) -> str:
    """Nota para una copia guardada servida porque el proveedor falló."""
    stored = (ensure_utc(stored_at) or stored_at).strftime("%Y-%m-%d %H:%M UTC")
    if _is_rate_limit(exc):
        return f"{provider_label} is rate-limiting requests (HTTP 429); showing the copy stored at {stored}."
    return f"{provider_label} did not answer ({_describe_error(exc)}); showing the copy stored at {stored}."


def default_json_fetcher(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> Any:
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
            "User-Agent": "Gamma/0.1 crypto-research",
            **(headers or {}),
        },
    )
    with urlopen(request, timeout=45) as response:
        return json.loads(response.read().decode("utf-8"))


class CoinGeckoAdapter:
    provider = "coingecko"
    _base_url = "https://api.coingecko.com/api/v3"

    def __init__(
        self,
        cache: CacheService,
        fetch_json: JsonFetcher | None = None,
        api_key: str | None = None,
    ) -> None:
        self.cache = cache
        self.fetch_json = fetch_json or default_json_fetcher
        self.api_key = str(api_key or os.getenv("COINGECKO_API_KEY", "")).strip() or None
        self._locks = _KeyLocks()
        # Última fila de /coins/markets de cada token y cuándo se obtuvo (GUA-20261202-5): el detalle
        # toma de ella precio y variaciones para usar la misma base que la pantalla.
        self._market_rows: dict[str, tuple[CryptoTokenRecord, datetime]] = {}
        self._market_rows_guard = threading.Lock()

    def list_tokens(
        self,
        *,
        limit: int = 40,
        force_refresh: bool = False,
    ) -> list[CryptoTokenRecord]:
        target = min(max(limit * 4, 100), 250)
        return self._load_market_rows(
            cache_key=self.cache.make_key("crypto", self.provider, "markets", str(target)),
            params={
                "vs_currency": "usd",
                "order": "market_cap_desc",
                "per_page": target,
                "page": 1,
                "sparkline": "false",
                "price_change_percentage": "24h,7d,30d",
            },
            force_refresh=force_refresh,
            origin="coingecko.coins.markets",
            max_age=_MARKET_CACHE_AGE,
        )

    def search_tokens(
        self,
        query: str,
        *,
        limit: int = 40,
        force_refresh: bool = False,
    ) -> list[CryptoTokenRecord]:
        normalized_query = str(query or "").strip()
        if not normalized_query:
            return self.list_tokens(limit=limit, force_refresh=force_refresh)

        cache_key = self.cache.make_key("crypto", self.provider, "search", normalized_query.lower())
        payload = self._fetch_cached_json(
            cache_key,
            f"{self._base_url}/search",
            {"query": normalized_query},
            force_refresh=force_refresh,
            max_age=_MARKET_CACHE_AGE,
        ).payload
        coins = payload.get("coins", []) if isinstance(payload, dict) else []
        ranked_ids = [
            str(item.get("id") or "").strip()
            for item in coins
            if isinstance(item, dict) and str(item.get("id") or "").strip()
        ]
        ranked_ids = ranked_ids[: max(limit * 2, 20)]
        if not ranked_ids:
            return self._filter_query(self.list_tokens(limit=limit, force_refresh=force_refresh), normalized_query)[:limit]

        try:
            rows = self._load_market_rows(
                cache_key=self.cache.make_key(
                    "crypto",
                    self.provider,
                    "markets_by_ids",
                    str(len(ranked_ids)),
                    normalized_query.lower(),
                ),
                params={
                    "vs_currency": "usd",
                    "ids": ",".join(ranked_ids),
                    "order": "market_cap_desc",
                    "sparkline": "false",
                    "price_change_percentage": "24h,7d,30d",
                },
                force_refresh=force_refresh,
                origin="coingecko.coins.markets",
                max_age=_MARKET_CACHE_AGE,
            )
        except Exception:
            return self._filter_query(self.list_tokens(limit=limit, force_refresh=force_refresh), normalized_query)[:limit]

        order_lookup = {token_id: index for index, token_id in enumerate(ranked_ids)}
        rows.sort(key=lambda row: (order_lookup.get(row.token_id, len(order_lookup)), row.market_cap_rank or 9_999_999))
        return rows[:limit]

    def get_market_rows(self, token_ids: list[str], *, force_refresh: bool = False) -> list[CryptoTokenRecord]:
        """Filas de /coins/markets para varios tokens en una sola llamada (la misma base que la pantalla)."""
        ids = sorted({str(token_id or "").strip() for token_id in token_ids if str(token_id or "").strip()})
        if not ids:
            return []
        return self._load_market_rows(
            cache_key=self.cache.make_key("crypto", self.provider, "markets_by_ids", *ids),
            params={
                "vs_currency": "usd",
                "ids": ",".join(ids),
                "order": "market_cap_desc",
                "sparkline": "false",
                "price_change_percentage": "24h,7d,30d",
            },
            force_refresh=force_refresh,
            origin="coingecko.coins.markets",
            max_age=_MARKET_CACHE_AGE,
        )

    def cached_market_row(self, token_id: str) -> CryptoTokenRecord | None:
        """Fila de mercado de un token obtenida hace como mucho `_MARKET_CACHE_AGE`, sin llamar a CoinGecko.

        Primero la que dejó la última carga de la pantalla o de una búsqueda; tras un reinicio, la lista de
        la pantalla guardada en disco.
        """
        normalized_id = str(token_id or "").strip()
        if not normalized_id:
            return None
        now = ensure_utc(now_utc()) or datetime.now(timezone.utc)
        with self._market_rows_guard:
            entry = self._market_rows.get(normalized_id)
        if entry is not None and now - entry[1] <= _MARKET_CACHE_AGE:
            return entry[0]
        cached = _cached_entry(
            self.cache,
            self.cache.make_key("crypto", self.provider, "markets", str(_SCREEN_MARKET_TARGET)),
            max_age=_MARKET_CACHE_AGE,
        )
        if cached is None or not isinstance(cached[0], list):
            return None
        for item in cached[0]:
            if isinstance(item, dict) and str(item.get("id") or "").strip() == normalized_id:
                row = self._normalize_market(item, retrieved_at=cached[1], origin="coingecko.coins.markets")
                self._remember_market_rows([row], cached[1])
                return row
        return None

    def _remember_market_rows(self, rows: list[CryptoTokenRecord], fetched_at: datetime) -> None:
        with self._market_rows_guard:
            for row in rows:
                if not row.token_id:
                    continue
                previous = self._market_rows.get(row.token_id)
                if previous is None or previous[1] <= fetched_at:
                    self._market_rows[row.token_id] = (row, fetched_at)

    def get_token(self, token_id: str, *, force_refresh: bool = False) -> CryptoTokenRecord | None:
        normalized_id = str(token_id or "").strip()
        if not normalized_id:
            return None
        cache_key = self.cache.make_key("crypto", self.provider, "detail", normalized_id)
        fetched = self._fetch_cached_json(
            cache_key,
            f"{self._base_url}/coins/{normalized_id}",
            {
                "localization": "false",
                "tickers": "false",
                "market_data": "true",
                "community_data": "false",
                "developer_data": "false",
                "sparkline": "false",
            },
            force_refresh=force_refresh,
            max_age=_DETAIL_CACHE_AGE,
        )
        payload = fetched.payload
        if not isinstance(payload, dict) or not payload:
            return None
        record = self._normalize_detail(payload, retrieved_at=fetched.retrieved_at, origin="coingecko.coins.detail")
        if fetched.fallback_note:
            record = replace(record, warnings=[fetched.fallback_note])
        return record

    def get_price_history(
        self,
        token_id: str,
        *,
        days: int = 30,
        force_refresh: bool = False,
    ) -> list[CryptoPricePoint]:
        return self.get_price_history_result(token_id, days=days, force_refresh=force_refresh)[0]

    def get_price_history_result(
        self,
        token_id: str,
        *,
        days: int = 30,
        force_refresh: bool = False,
    ) -> tuple[list[CryptoPricePoint], list[str]]:
        """Historia diaria y avisos (una copia guardada servida porque CoinGecko falló)."""
        normalized_id = str(token_id or "").strip()
        if not normalized_id:
            return [], []
        requested_days = min(max(int(days), 1), 365)
        cache_key = self.cache.make_key("crypto", self.provider, "history", normalized_id, str(requested_days))
        fetched = self._fetch_cached_json(
            cache_key,
            f"{self._base_url}/coins/{normalized_id}/market_chart",
            {
                "vs_currency": "usd",
                "days": requested_days,
                "interval": "daily" if requested_days > 2 else None,
            },
            force_refresh=force_refresh,
            max_age=_HISTORY_CACHE_AGE,
        )
        payload, retrieved_at = fetched.payload, fetched.retrieved_at
        prices = payload.get("prices", []) if isinstance(payload, dict) else []
        market_caps = {
            int(item[0]): _to_float(item[1])
            for item in payload.get("market_caps", [])
            if isinstance(item, list) and len(item) >= 2
        } if isinstance(payload, dict) else {}
        volumes = {
            int(item[0]): _to_float(item[1])
            for item in payload.get("total_volumes", [])
            if isinstance(item, list) and len(item) >= 2
        } if isinstance(payload, dict) else {}
        points: list[CryptoPricePoint] = []
        for item in prices:
            if not isinstance(item, list) or len(item) < 2:
                continue
            millis = _to_float(item[0])
            price = _to_float(item[1])
            if millis is None or price is None:
                continue
            timestamp = datetime.fromtimestamp(millis / 1000.0, tz=timezone.utc)
            key = int(millis)
            points.append(
                CryptoPricePoint(
                    timestamp=timestamp,
                    price=price,
                    market_cap=market_caps.get(key),
                    total_volume=volumes.get(key),
                    source_provider=self.provider,
                    retrieved_at=retrieved_at,
                    origin="coingecko.coins.market_chart",
                )
            )
        points.sort(key=lambda point: point.timestamp)
        return points, ([fetched.fallback_note] if fetched.fallback_note else [])

    def get_narrative_baskets(
        self,
        *,
        force_refresh: bool = False,
        token_index: dict[str, CryptoTokenRecord] | None = None,
        priority_labels: tuple[str, ...] = (),
        member_fetch_budget: int | None = None,
    ) -> list[CryptoNarrativeBasketRecord]:
        """Cestas narrativas de CoinGecko con la lista de miembros de cada categoría cuando está disponible.

        `priority_labels` adelanta esas narrativas (la del filtro activo) en la carga de miembros, y
        `member_fetch_budget` limita cuántas listas nuevas se piden en esta llamada (None: el valor por defecto).
        """
        cache_key = self.cache.make_key("crypto", self.provider, "categories")
        payload, retrieved_at, _ = self._fetch_cached_json(
            cache_key,
            f"{self._base_url}/coins/categories",
            {"order": "market_cap_desc"},
            force_refresh=force_refresh,
            max_age=_NARRATIVE_CACHE_AGE,
        )
        categories = payload if isinstance(payload, list) else []
        selected: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for label, category_id, keywords in _PREFERRED_NARRATIVES:
            match = _match_category(categories, category_id, keywords)
            if not match:
                continue
            category_id = str(match.get("id") or "").strip()
            if not category_id or category_id in seen_ids:
                continue
            seen_ids.add(category_id)
            selected.append({"label": label, "payload": match})

        rows: list[CryptoNarrativeBasketRecord] = []
        for item in selected:
            category = item["payload"]
            top_ids = [
                str(token_id or "").strip()
                for token_id in category.get("top_3_coins_id", []) or []
                if str(token_id or "").strip()
            ]
            top_images = list(category.get("top_3_coins", []) or [])
            top_tokens: list[CryptoBasketConstituent] = []
            for index, top_id in enumerate(top_ids):
                token = (token_index or {}).get(top_id)
                top_tokens.append(
                    CryptoBasketConstituent(
                        token_id=top_id,
                        name=token.name if token is not None else _prettify_identifier(top_id),
                        symbol=token.symbol.upper() if token is not None else None,
                        image_url=(
                            token.image_url
                            if token is not None
                            else (str(top_images[index] or "") or None if index < len(top_images) else None)
                        ),
                    )
                )
            rows.append(
                CryptoNarrativeBasketRecord(
                    basket_id=str(category.get("id") or ""),
                    label=str(item["label"]),
                    description=_compact_description(category.get("content")),
                    market_cap=_to_float(category.get("market_cap")),
                    market_cap_change_pct_24h=_to_float(category.get("market_cap_change_24h")),
                    volume_24h=_to_float(category.get("volume_24h")),
                    top_tokens=top_tokens,
                    source_provider=self.provider,
                    retrieved_at=retrieved_at,
                    origin="coingecko.coins.categories",
                    transformation_note=(
                        "Gamma-selected narrative baskets map broad research labels onto CoinGecko category records by "
                        "category id; membership comes from the category's own member list (its top 250 by market cap) "
                        "once that list has loaded."
                    ),
                )
            )
        return self._attach_category_members(
            rows,
            priority_labels=priority_labels,
            budget=member_fetch_budget,
        )

    def _attach_category_members(
        self,
        rows: list[CryptoNarrativeBasketRecord],
        *,
        priority_labels: tuple[str, ...],
        budget: int | None,
    ) -> list[CryptoNarrativeBasketRecord]:
        """Añade a cada cesta los miembros de su categoría (GUA-20261202-2).

        `top_3_coins_id` solo trae tres nombres por categoría, así que la pertenencia sale de
        `/coins/markets?category=...`. Sin clave se piden pocas listas por carga y se para al primer
        fallo (casi siempre un 429): una cesta sin lista conserva solo sus tres nombres y el servicio
        lo avisa. Las listas no se vuelven a pedir al refrescar: cambian despacio y gastan cuota.
        """
        remaining = (
            budget
            if budget is not None
            else (len(rows) + len(_ASSET_CLASS_CATEGORIES) if self.api_key else _PUBLIC_MEMBER_FETCH_BUDGET)
        )
        # Primero la narrativa filtrada, después las capas (el mapa de capas depende de ellas).
        priority = [_normalize_text(label) for label in priority_labels if label]
        priority += [key for key in ("layer 1", "layer 2", "layer 3") if key not in priority]

        def load_order(item: tuple[int, CryptoNarrativeBasketRecord]) -> tuple[int, int]:
            index, row = item
            key = _normalize_text(row.label)
            return (priority.index(key) if key in priority else len(priority), index)

        ordered = sorted(enumerate(rows), key=load_order)
        leading = [(index, row) for index, row in ordered if _normalize_text(row.label) in priority]
        trailing = [(index, row) for index, row in ordered if _normalize_text(row.label) not in priority]
        # Tras la narrativa filtrada y las capas van las listas de stablecoins y activos tokenizados, que
        # sacan esos nombres de los rankings de flujo (GUA-20261202-6). Con presupuesto 0 no se tocan.
        jobs: list[tuple[int | None, str]] = [(index, row.basket_id) for index, row in leading]
        if remaining > 0:
            jobs += [(None, category_id) for _, category_id in _ASSET_CLASS_CATEGORIES]
        jobs += [(index, row.basket_id) for index, row in trailing]

        updated = list(rows)
        fetch_failed = False
        for index, category_id in jobs:
            if not category_id:
                continue
            allow_fetch = remaining > 0 and not fetch_failed
            member_ids, members_retrieved_at, status = self._category_member_ids(category_id, allow_fetch=allow_fetch)
            if status in {"fetched", "failed"}:
                remaining -= 1
            if status == "failed":
                fetch_failed = True
            if member_ids is None or index is None:
                continue
            row = rows[index]
            updated[index] = replace(
                row,
                member_token_ids=frozenset(member_ids),
                members_retrieved_at=members_retrieved_at,
                member_list_capped=len(member_ids) >= _CATEGORY_MEMBER_PAGE_SIZE,
            )
        return updated

    def get_asset_class_members(self) -> dict[str, frozenset[str]]:
        """Miembros guardados de las categorías de stablecoins y activos tokenizados (GUA-20261202-6).

        Solo lee listas ya guardadas: la pantalla las pide dentro de su presupuesto de listas de miembros.
        Una clase cuya lista no se ha cargado no aparece en el resultado.
        """
        members: dict[str, frozenset[str]] = {}
        for asset_class, category_id in _ASSET_CLASS_CATEGORIES:
            member_ids, _, _ = self._category_member_ids(category_id, allow_fetch=False)
            if member_ids is not None:
                members[asset_class] = frozenset(member_ids)
        return members

    def _category_member_ids(
        self,
        category_id: str,
        *,
        allow_fetch: bool,
    ) -> tuple[list[str] | None, datetime | None, str]:
        """Ids de los miembros de una categoría y su estado: cached, fetched, failed o skipped."""
        cache_key = self.cache.make_key("crypto", self.provider, "category_members", category_id)
        fresh = self._cached_payload(cache_key, max_age=_CATEGORY_MEMBER_CACHE_AGE)
        if fresh is not None and isinstance(fresh[0], list):
            return fresh[0], fresh[1], "cached"
        status = "skipped"
        if allow_fetch:
            try:
                payload = self.fetch_json(
                    f"{self._base_url}/coins/markets",
                    {
                        "vs_currency": "usd",
                        "category": category_id,
                        "order": "market_cap_desc",
                        "per_page": _CATEGORY_MEMBER_PAGE_SIZE,
                        "page": 1,
                        "sparkline": "false",
                    },
                    self._headers(),
                )
            except Exception:
                status = "failed"
            else:
                if isinstance(payload, list):
                    member_ids = [
                        str(item.get("id") or "").strip()
                        for item in payload
                        if isinstance(item, dict) and str(item.get("id") or "").strip()
                    ]
                    retrieved_at = ensure_utc(now_utc()) or datetime.now(timezone.utc)
                    # Solo se guardan los ids: la fila de mercado completa ya llega por otra ruta.
                    self.cache.set_json(cache_key, {"retrieved_at": retrieved_at.isoformat(), "payload": member_ids})
                    return member_ids, retrieved_at, "fetched"
                status = "failed"
        stale = self._cached_payload(cache_key, max_age=_STALE_FALLBACK_AGE)
        if stale is not None and isinstance(stale[0], list):
            return stale[0], stale[1], status
        return None, None, status

    def _load_market_rows(
        self,
        *,
        cache_key: str,
        params: dict[str, Any],
        force_refresh: bool,
        origin: str,
        max_age: timedelta,
    ) -> list[CryptoTokenRecord]:
        fetched = self._fetch_cached_json(
            cache_key,
            f"{self._base_url}/coins/markets",
            params,
            force_refresh=force_refresh,
            max_age=max_age,
        )
        rows = fetched.payload if isinstance(fetched.payload, list) else []
        records = [
            self._normalize_market(item, retrieved_at=fetched.retrieved_at, origin=origin)
            for item in rows
            if isinstance(item, dict)
        ]
        self._remember_market_rows(records, fetched.retrieved_at)
        if fetched.fallback_note:
            records = [replace(record, warnings=[fetched.fallback_note]) for record in records]
        return records

    def _fetch_cached_json(
        self,
        cache_key: str,
        url: str,
        params: dict[str, Any] | None = None,
        *,
        force_refresh: bool,
        max_age: timedelta,
    ) -> _Fetched:
        return _single_flight_fetch(
            cache=self.cache,
            locks=self._locks,
            cache_key=cache_key,
            fetch=lambda: self.fetch_json(url, params, self._headers()),
            force_refresh=force_refresh,
            max_age=max_age,
            provider_label="CoinGecko",
        )

    def _cached_payload(self, cache_key: str, *, max_age: timedelta) -> tuple[Any, datetime] | None:
        """Carga útil guardada y su hora de obtención, si la entrada existe y no supera `max_age`."""
        return _cached_entry(self.cache, cache_key, max_age=max_age)

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            return {}
        return {"x-cg-demo-api-key": self.api_key}

    @staticmethod
    def _filter_query(rows: list[CryptoTokenRecord], query: str) -> list[CryptoTokenRecord]:
        normalized_query = _normalize_text(query)
        tokens = set(normalized_query.split())
        if not tokens:
            return rows
        ranked: list[tuple[tuple[int, int, int, str], CryptoTokenRecord]] = []
        for row in rows:
            text = _normalize_text(" ".join(filter(None, [row.name, row.symbol, row.token_id])))
            if not text:
                continue
            coverage = sum(1 for token in tokens if token in text)
            if coverage == 0:
                continue
            ranked.append(
                (
                    (
                        -coverage,
                        row.market_cap_rank or 9_999_999,
                        0 if text.startswith(normalized_query) else 1,
                        row.name.lower(),
                    ),
                    row,
                )
            )
        ranked.sort(key=lambda item: item[0])
        return [row for _, row in ranked]

    def _normalize_market(
        self,
        raw: dict[str, Any],
        *,
        retrieved_at: datetime,
        origin: str,
    ) -> CryptoTokenRecord:
        market_cap = _to_float(raw.get("market_cap"))
        total_volume = _to_float(raw.get("total_volume"))
        fdv = _to_float(raw.get("fully_diluted_valuation"))
        return CryptoTokenRecord(
            token_id=str(raw.get("id") or "").strip(),
            symbol=str(raw.get("symbol") or "").strip(),
            name=str(raw.get("name") or "").strip(),
            image_url=_first_str(raw.get("image")),
            chain=None,
            asset_platform_id=None,
            geckoterminal_network=None,
            contract_address=None,
            market_cap_rank=_to_int(raw.get("market_cap_rank")),
            current_price=_to_float(raw.get("current_price")),
            market_cap=market_cap,
            fully_diluted_valuation=fdv,
            total_volume=total_volume,
            circulating_supply=_to_float(raw.get("circulating_supply")),
            total_supply=_to_float(raw.get("total_supply")),
            max_supply=_to_float(raw.get("max_supply")),
            price_change_pct_24h=_to_float(raw.get("price_change_percentage_24h_in_currency")),
            price_change_pct_7d=_to_float(raw.get("price_change_percentage_7d_in_currency")),
            price_change_pct_30d=_to_float(raw.get("price_change_percentage_30d_in_currency")),
            market_cap_change_pct_24h=_to_float(raw.get("market_cap_change_percentage_24h")),
            high_24h=_to_float(raw.get("high_24h")),
            low_24h=_to_float(raw.get("low_24h")),
            homepage_url=None,
            description=None,
            categories=[],
            turnover_ratio_24h=_safe_ratio(total_volume, market_cap),
            fdv_premium_ratio=_fdv_premium_ratio(fdv, market_cap),
            source_provider=self.provider,
            retrieved_at=_parse_datetime(raw.get("last_updated")) or retrieved_at,
            origin=origin,
            transformation_note="24H turnover ratio is Gamma-defined as total_volume divided by market_cap.",
        )

    def _normalize_detail(
        self,
        raw: dict[str, Any],
        *,
        retrieved_at: datetime,
        origin: str,
    ) -> CryptoTokenRecord:
        market_data = raw.get("market_data") if isinstance(raw.get("market_data"), dict) else {}
        price = market_data.get("current_price", {}) if isinstance(market_data, dict) else {}
        market_cap_payload = market_data.get("market_cap", {}) if isinstance(market_data, dict) else {}
        fdv_payload = market_data.get("fully_diluted_valuation", {}) if isinstance(market_data, dict) else {}
        total_volume_payload = market_data.get("total_volume", {}) if isinstance(market_data, dict) else {}
        asset_platform_id = _first_str(raw.get("asset_platform_id"))
        primary_platform_id, contract_address = _primary_contract_address(
            asset_platform_id,
            raw.get("platforms"),
        )
        categories = [
            str(item or "").strip()
            for item in raw.get("categories", []) or []
            if str(item or "").strip()
        ]
        market_cap = _to_float(market_cap_payload.get("usd"))
        total_volume = _to_float(total_volume_payload.get("usd"))
        fdv = _to_float(fdv_payload.get("usd"))
        description = None
        raw_description = raw.get("description")
        if isinstance(raw_description, dict):
            description = _compact_description(raw_description.get("en"))
        homepage = None
        links = raw.get("links")
        if isinstance(links, dict):
            homepage_rows = links.get("homepage", []) or []
            if isinstance(homepage_rows, list):
                homepage = _first_str(*homepage_rows)
        chain_label = _display_chain(primary_platform_id)
        if chain_label is None and categories:
            for category in categories:
                lowered = category.lower()
                if "ecosystem" in lowered or "layer" in lowered:
                    chain_label = category
                    break
        return CryptoTokenRecord(
            token_id=str(raw.get("id") or "").strip(),
            symbol=str(raw.get("symbol") or "").strip(),
            name=str(raw.get("name") or "").strip(),
            image_url=_first_str((raw.get("image") or {}).get("large"), (raw.get("image") or {}).get("small")),
            chain=chain_label,
            asset_platform_id=primary_platform_id,
            geckoterminal_network=None,
            contract_address=contract_address,
            market_cap_rank=_to_int(raw.get("market_cap_rank")),
            current_price=_to_float(price.get("usd")),
            market_cap=market_cap,
            fully_diluted_valuation=fdv,
            total_volume=total_volume,
            circulating_supply=_to_float(market_data.get("circulating_supply")),
            total_supply=_to_float(market_data.get("total_supply")),
            max_supply=_to_float(market_data.get("max_supply")),
            price_change_pct_24h=_to_float(market_data.get("price_change_percentage_24h")),
            price_change_pct_7d=_to_float(market_data.get("price_change_percentage_7d")),
            price_change_pct_30d=_to_float(market_data.get("price_change_percentage_30d")),
            market_cap_change_pct_24h=_to_float(market_data.get("market_cap_change_percentage_24h")),
            high_24h=_to_float(market_data.get("high_24h", {}).get("usd")),
            low_24h=_to_float(market_data.get("low_24h", {}).get("usd")),
            homepage_url=homepage,
            description=description,
            categories=categories,
            turnover_ratio_24h=_safe_ratio(total_volume, market_cap),
            fdv_premium_ratio=_fdv_premium_ratio(fdv, market_cap),
            source_provider=self.provider,
            retrieved_at=_parse_datetime(raw.get("last_updated")) or retrieved_at,
            origin=origin,
            transformation_note=(
                "Chain and contract metadata prefer CoinGecko asset_platform_id and platform mappings; 24H turnover ratio is Gamma-defined as total_volume divided by market_cap."
            ),
        )


class GeckoTerminalAdapter:
    provider = "geckoterminal"
    _base_url = "https://api.geckoterminal.com/api/v2"

    def __init__(self, cache: CacheService, fetch_json: JsonFetcher | None = None) -> None:
        self.cache = cache
        self.fetch_json = fetch_json or default_json_fetcher
        self._locks = _KeyLocks()

    def get_liquidity_summary(
        self,
        token: CryptoTokenRecord,
        *,
        force_refresh: bool = False,
    ) -> CryptoDexLiquiditySummary:
        warnings: list[str] = []
        pools: list[CryptoDexPoolRecord] = []
        lookup_strategy = "unavailable"

        network_map = self.get_network_map(force_refresh=force_refresh)
        retrieved_at = ensure_utc(now_utc()) or datetime.now(timezone.utc)

        if token.asset_platform_id and token.contract_address:
            network_id = network_map.get(token.asset_platform_id)
            if network_id:
                lookup_strategy = "contract_lookup"
                cache_key = self.cache.make_key(
                    "crypto",
                    self.provider,
                    "token_pools",
                    network_id,
                    token.contract_address.lower(),
                )
                try:
                    payload, retrieved_at, fallback_note = self._fetch_cached_json(
                        cache_key,
                        f"{self._base_url}/networks/{network_id}/tokens/{token.contract_address.lower()}/pools",
                        force_refresh=force_refresh,
                        max_age=_MARKET_CACHE_AGE,
                    )
                    if fallback_note:
                        warnings.append(fallback_note)
                    pools = self._normalize_pools(payload, retrieved_at=retrieved_at, origin="geckoterminal.token_pools")
                except Exception as exc:
                    warnings.append(f"Exact DEX pool lookup failed: {exc}")
            else:
                warnings.append(
                    f"GeckoTerminal does not currently map CoinGecko platform `{token.asset_platform_id}` in Gamma's network index."
                )

        if not pools:
            lookup_strategy = "search_fallback"
            try:
                query = " ".join(filter(None, [token.name, token.symbol.upper()])).strip()
                cache_key = self.cache.make_key("crypto", self.provider, "pool_search", _normalize_text(query))
                payload, retrieved_at, fallback_note = self._fetch_cached_json(
                    cache_key,
                    f"{self._base_url}/search/pools",
                    {"query": query, "page": 1},
                    force_refresh=force_refresh,
                    max_age=_MARKET_CACHE_AGE,
                )
                if fallback_note:
                    warnings.append(fallback_note)
                candidate_pools = self._normalize_pools(payload, retrieved_at=retrieved_at, origin="geckoterminal.search.pools")
                pools = [pool for pool in candidate_pools if _pool_matches_token(pool, token)]
            except Exception as exc:
                warnings.append(f"DEX search fallback failed: {exc}")

        pools.sort(key=lambda pool: (-(pool.reserve_usd or 0.0), -(pool.volume_24h or 0.0), pool.dex.lower()))
        # Cada pool lleva el precio del token elegido, del lado del par en el que está (GUA-20261202-8). Los de
        # la búsqueda por contrato siempre son el token; los de la búsqueda por nombre solo cuentan si lo son
        # de forma comprobable, y los demás se devuelven aparte con el motivo (GUA-20261203-1).
        counted: list[CryptoDexPoolRecord] = []
        excluded: list[CryptoDexPoolRecord] = []
        for pool in (_price_pool_for_token(pool, token) for pool in pools):
            reason = None if lookup_strategy == "contract_lookup" else _search_exclusion_reason(pool, token)
            if reason is None:
                counted.append(pool)
            else:
                excluded.append(replace(pool, excluded_reason=reason))
        if excluded:
            warnings.append(_exclusion_warning(excluded, token))
        selected_pools = counted[:8]
        dominant_pool = selected_pools[0] if selected_pools else None
        return CryptoDexLiquiditySummary(
            token_id=token.token_id,
            lookup_strategy=lookup_strategy,
            matched_networks=sorted({pool.network for pool in selected_pools}),
            total_reserve_usd=_sum_float(pool.reserve_usd for pool in selected_pools),
            total_volume_24h=_sum_float(pool.volume_24h for pool in selected_pools),
            total_buys_24h=sum(pool.buys_24h for pool in selected_pools),
            total_sells_24h=sum(pool.sells_24h for pool in selected_pools),
            total_buyers_24h=sum(pool.buyers_24h for pool in selected_pools),
            total_sellers_24h=sum(pool.sellers_24h for pool in selected_pools),
            dominant_dex=dominant_pool.dex if dominant_pool is not None else None,
            pools=selected_pools,
            excluded_pools=excluded[:_EXCLUDED_POOL_LIMIT],
            excluded_pool_count=len(excluded),
            warnings=warnings,
            source_provider=self.provider,
            retrieved_at=max((pool.retrieved_at for pool in selected_pools if pool.retrieved_at is not None), default=retrieved_at),
            origin="geckoterminal.liquidity_summary",
            transformation_note=(
                "Gamma aggregates the top matched pools by reserve_usd and volume_usd. Search-fallback pool matching is heuristic when no exact contract lookup is available, "
                "so a search-matched pool counts only when one side of the pair is exactly the token's symbol and its price is within "
                f"{_SEARCH_PRICE_TOLERANCE_PCT:.0f}% of CoinGecko's aggregate; the others are listed apart with the reason. "
                "Each pool's price is the selected token's side of the pair, identified by contract address or, without one, by symbol; "
                "its deviation is measured against CoinGecko's aggregate price from the screen's markets snapshot, so it includes up to "
                "20 minutes of timing difference."
            ),
        )

    def get_network_map(self, *, force_refresh: bool = False) -> dict[str, str]:
        cache_key = self.cache.make_key("crypto", self.provider, "networks")
        payload = self._fetch_cached_json(
            cache_key,
            f"{self._base_url}/networks",
            {"page": 1},
            force_refresh=force_refresh,
            max_age=_NETWORK_CACHE_AGE,
        ).payload
        rows = payload.get("data", []) if isinstance(payload, dict) else []
        mapping: dict[str, str] = {}
        links = payload.get("links") if isinstance(payload, dict) else None
        next_url = links.get("next") if isinstance(links, dict) else None
        while next_url:
            page_key = self.cache.make_key("crypto", self.provider, "networks", _normalize_text(next_url))
            page_payload = self._fetch_cached_json(
                page_key,
                next_url,
                None,
                force_refresh=force_refresh,
                max_age=_NETWORK_CACHE_AGE,
            ).payload
            page_rows = page_payload.get("data", []) if isinstance(page_payload, dict) else []
            rows.extend(page_rows if isinstance(page_rows, list) else [])
            page_links = page_payload.get("links") if isinstance(page_payload, dict) else None
            next_url = page_links.get("next") if isinstance(page_links, dict) else None

        for item in rows:
            if not isinstance(item, dict):
                continue
            attributes = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}
            platform_id = str(attributes.get("coingecko_asset_platform_id") or "").strip()
            network_id = str(item.get("id") or "").strip()
            if platform_id and network_id and platform_id not in mapping:
                mapping[platform_id] = network_id
        return mapping

    def _fetch_cached_json(
        self,
        cache_key: str,
        url: str,
        params: dict[str, Any] | None = None,
        *,
        force_refresh: bool,
        max_age: timedelta,
    ) -> _Fetched:
        return _single_flight_fetch(
            cache=self.cache,
            locks=self._locks,
            cache_key=cache_key,
            fetch=lambda: self.fetch_json(url, params, None),
            force_refresh=force_refresh,
            max_age=max_age,
            provider_label="GeckoTerminal",
        )

    @staticmethod
    def _normalize_pools(
        payload: Any,
        *,
        retrieved_at: datetime,
        origin: str,
    ) -> list[CryptoDexPoolRecord]:
        rows = payload.get("data", []) if isinstance(payload, dict) else []
        pools: list[CryptoDexPoolRecord] = []
        for item in rows:
            if not isinstance(item, dict):
                continue
            attributes = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}
            relationships = item.get("relationships") if isinstance(item.get("relationships"), dict) else {}
            dex_payload = relationships.get("dex") if isinstance(relationships.get("dex"), dict) else {}
            dex_data = dex_payload.get("data") if isinstance(dex_payload.get("data"), dict) else {}
            network = str(item.get("id") or "").split("_", 1)[0]
            pair_name = str(attributes.get("name") or "").strip()
            transactions = attributes.get("transactions") if isinstance(attributes.get("transactions"), dict) else {}
            h24_transactions = transactions.get("h24") if isinstance(transactions.get("h24"), dict) else {}
            price_changes = attributes.get("price_change_percentage") if isinstance(attributes.get("price_change_percentage"), dict) else {}
            volumes = attributes.get("volume_usd") if isinstance(attributes.get("volume_usd"), dict) else {}
            pools.append(
                CryptoDexPoolRecord(
                    pool_id=str(item.get("id") or "").strip(),
                    network=network,
                    dex=str(dex_data.get("id") or "").strip() or "unknown_dex",
                    pair_name=pair_name,
                    address=str(attributes.get("address") or "").strip(),
                    quote_token_symbol=_quote_symbol_from_pair(pair_name),
                    base_token_price_usd=_to_float(attributes.get("base_token_price_usd")),
                    base_address=_relationship_address(relationships, "base_token"),
                    quote_address=_relationship_address(relationships, "quote_token"),
                    quote_price_usd=_to_float(attributes.get("quote_token_price_usd")),
                    fdv_usd=_to_float(attributes.get("fdv_usd")),
                    market_cap_usd=_to_float(attributes.get("market_cap_usd")),
                    reserve_usd=_to_float(attributes.get("reserve_in_usd")),
                    volume_24h=_to_float(volumes.get("h24")),
                    price_change_pct_24h=_to_float(price_changes.get("h24")),
                    buys_24h=_to_int(h24_transactions.get("buys")) or 0,
                    sells_24h=_to_int(h24_transactions.get("sells")) or 0,
                    buyers_24h=_to_int(h24_transactions.get("buyers")) or 0,
                    sellers_24h=_to_int(h24_transactions.get("sellers")) or 0,
                    pool_created_at=_parse_datetime(attributes.get("pool_created_at")),
                    source_provider="geckoterminal",
                    retrieved_at=retrieved_at,
                    origin=origin,
                    transformation_note="Gamma uses GeckoTerminal pool reserve, volume, and 24H transaction counts as a read-only liquidity and flow proxy.",
                )
            )
        return pools


def _match_category(
    categories: list[dict[str, Any]],
    category_id: str,
    keywords: tuple[str, ...],
) -> dict[str, Any] | None:
    """Categoría de una narrativa: primero por id exacto y, si falta, por palabras clave completas."""
    rows = [category for category in categories if isinstance(category, dict)]
    for category in rows:
        if str(category.get("id") or "").strip() == category_id:
            return category
    for category in rows:
        haystack = _normalize_text(" ".join([str(category.get("id") or ""), str(category.get("name") or "")]))
        if any(_contains_phrase(haystack, _normalize_text(keyword)) for keyword in keywords):
            return category
    return None


def _contains_phrase(text: str, phrase: str) -> bool:
    """True si `phrase` aparece como palabras completas en `text` (ambos ya normalizados)."""
    return bool(phrase) and f" {phrase} " in f" {text} "


def _primary_contract_address(
    preferred_platform_id: str | None,
    platforms_payload: Any,
) -> tuple[str | None, str | None]:
    if not isinstance(platforms_payload, dict):
        return preferred_platform_id, None
    preferred = str(preferred_platform_id or "").strip()
    if preferred:
        preferred_contract = _first_str(platforms_payload.get(preferred))
        if preferred_contract:
            return preferred, preferred_contract
    for platform_id, contract_value in platforms_payload.items():
        contract = _first_str(contract_value)
        if contract:
            return str(platform_id or "").strip() or None, contract
    return preferred_platform_id, None


def _display_chain(platform_id: str | None) -> str | None:
    text = str(platform_id or "").strip()
    if not text:
        return None
    normalized = text.replace("-", " ").replace("_", " ")
    return " ".join(part.upper() if len(part) <= 3 else part.capitalize() for part in normalized.split())


def _pool_matches_token(pool: CryptoDexPoolRecord, token: CryptoTokenRecord) -> bool:
    symbol = token.symbol.upper()
    pair_name = pool.pair_name.upper()
    if f"{symbol} /" in pair_name or f"/ {symbol}" in pair_name or pair_name.startswith(f"{symbol} "):
        return True
    return symbol in {part.strip().upper() for part in pair_name.split("/")}


def _relationship_address(relationships: dict[str, Any], key: str) -> str | None:
    """Dirección de un lado del par: GeckoTerminal escribe su id como "<red>_<dirección>"."""
    payload = relationships.get(key) if isinstance(relationships.get(key), dict) else {}
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    identifier = str(data.get("id") or "").strip()
    # Algunas redes llevan "_" en su id (polygon_pos); las direcciones no, así que se corta por el último.
    address = identifier.rpartition("_")[2] if "_" in identifier else ""
    return address or None


def _pair_symbols(pair_name: str) -> tuple[str | None, str | None]:
    """Símbolos base y cotizado del nombre del par, sin la comisión: "PEPE / WETH 0.3%" da PEPE y WETH."""
    parts = [re.sub(r"\s+\d.*$", "", part.strip()).strip().upper() for part in pair_name.split("/")]
    if len(parts) < 2:
        return None, None
    return parts[0] or None, parts[1] or None


def _price_pool_for_token(pool: CryptoDexPoolRecord, token: CryptoTokenRecord) -> CryptoDexPoolRecord:
    """Precio del token elegido en este pool, del lado del par en el que está (GUA-20261202-8).

    `base_token_price_usd` es el precio del token base: en "ARRKY / PEPE" es el de ARRKY, un 86 % por
    debajo de PEPE. El lado sale del contrato cuando el token lo tiene; si no, del símbolo, y un par con
    el símbolo en los dos lados queda sin precio. La desviación se mide frente al precio agregado de
    CoinGecko. La variación 24H de GeckoTerminal es la del token base, así que solo se conserva cuando el
    token elegido es el base.
    """
    side: str | None = None
    basis: str | None = None
    contract = (token.contract_address or "").strip().lower()
    if contract:
        if (pool.base_address or "").lower() == contract:
            side, basis = "base", "contract"
        elif (pool.quote_address or "").lower() == contract:
            side, basis = "quote", "contract"
    if side is None:
        base_symbol, quote_symbol = _pair_symbols(pool.pair_name)
        symbol = token.symbol.strip().upper()
        if symbol and (base_symbol == symbol) != (quote_symbol == symbol):
            side, basis = ("base" if base_symbol == symbol else "quote"), "symbol"
    price = pool.base_token_price_usd if side == "base" else pool.quote_price_usd if side == "quote" else None
    deviation = None
    if price is not None and token.current_price:
        deviation = round((price / token.current_price - 1.0) * 100.0, 4)
    return replace(
        pool,
        venue_side=side,
        venue_price_usd=price,
        venue_price_basis=basis if price is not None else None,
        venue_price_deviation_pct=deviation,
        price_change_pct_24h=pool.price_change_pct_24h if side == "base" else None,
    )


def _search_exclusion_reason(pool: CryptoDexPoolRecord, token: CryptoTokenRecord) -> str | None:
    """Por qué un pool de la búsqueda por nombre no cuenta en los totales; None si cuenta (GUA-20261203-1).

    La búsqueda empareja por símbolo, y "BTC" también lo usan otros tokens: un pool solo cuenta si su lado
    se identificó por contrato, o por un símbolo exacto con un precio a menos de la tolerancia del agregado.
    """
    if pool.venue_price_basis == "contract":
        return None
    symbol = token.symbol.strip().upper()
    if pool.venue_side is None:
        base_symbol, quote_symbol = _pair_symbols(pool.pair_name)
        if base_symbol == symbol and quote_symbol == symbol:
            return f"both sides read {symbol}"
        return f"neither side is {symbol}"
    if pool.venue_price_deviation_pct is None:
        return "no price to check against the aggregate"
    if abs(pool.venue_price_deviation_pct) > _SEARCH_PRICE_TOLERANCE_PCT:
        return f"price more than {_SEARCH_PRICE_TOLERANCE_PCT:.0f}% from the aggregate"
    return None


def _exclusion_warning(excluded: list[CryptoDexPoolRecord], token: CryptoTokenRecord) -> str:
    """Aviso con cuántos pools de la búsqueda quedan fuera de los totales y por qué (GUA-20261203-1)."""
    counts: dict[str, int] = {}
    for pool in excluded:
        counts[pool.excluded_reason or ""] = counts.get(pool.excluded_reason or "", 0) + 1
    breakdown = "; ".join(f"{count}: {reason}" for reason, count in counts.items())
    total = len(excluded)
    warning = f"Gamma left {total} search-matched pool{'s' if total != 1 else ''} out of the DEX totals ({breakdown})."
    # La explicación del precio solo hace falta si algún pool quedó fuera por su precio.
    if any(pool.excluded_reason and pool.excluded_reason.startswith("price more than") for pool in excluded):
        warning += (
            f" The pool search matches by symbol, so a pool priced more than {_SEARCH_PRICE_TOLERANCE_PCT:.0f}% from "
            f"CoinGecko's aggregate most likely trades another token named {token.symbol.strip().upper()}."
        )
    return warning


def _quote_symbol_from_pair(pair_name: str) -> str | None:
    parts = [part.strip() for part in pair_name.split("/")]
    if len(parts) < 2:
        return None
    quote = parts[1]
    quote = re.sub(r"\s+\d.*$", "", quote).strip()
    return quote or None


def _compact_description(value: Any, limit: int = 360) -> str | None:
    text = re.sub(r"\s+", " ", str(value or "").replace("\r", " ").replace("\n", " ")).strip()
    if not text:
        return None
    return text[: limit - 3].rstrip() + "..." if len(text) > limit else text


def _normalize_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def _prettify_identifier(value: str) -> str:
    words = [part for part in re.split(r"[-_]+", str(value or "").strip()) if part]
    if not words:
        return str(value or "")
    return " ".join(word.upper() if len(word) <= 3 else word.capitalize() for word in words)


def _sum_float(values: Any) -> float | None:
    total = 0.0
    seen = False
    for value in values:
        parsed = _to_float(value)
        if parsed is None:
            continue
        total += parsed
        seen = True
    return total if seen else None


def _safe_ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or denominator <= 0:
        return None
    return numerator / denominator


def _fdv_premium_ratio(fdv: float | None, market_cap: float | None) -> float | None:
    if fdv is None or market_cap is None or market_cap <= 0:
        return None
    return (fdv - market_cap) / market_cap


def _parse_datetime(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    text = text.replace("Z", "+00:00")
    try:
        return ensure_utc(datetime.fromisoformat(text))
    except ValueError:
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


def _to_int(value: Any) -> int | None:
    numeric = _to_float(value)
    if numeric is None:
        return None
    try:
        return int(numeric)
    except (TypeError, ValueError):
        return None


def _first_str(*values: Any) -> str | None:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return None
