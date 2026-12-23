from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any

import requests

from app.core.config import (
    ALPACA_API_KEY_ID,
    ALPACA_API_SECRET_KEY,
    ALPACA_DATA_BASE_URL,
    ALPACA_TRADING_BASE_URL,
)
from app.services.connectors.http_client import ConnectorHttpClient, RetryPolicy

logger = logging.getLogger(__name__)

ALPACA_TIMEOUT_SECONDS = 20
ALPACA_MAX_RETRIES = 3
ASSETS_CACHE_TTL_SECONDS = 3600

_SESSION = requests.Session()
_HTTP = ConnectorHttpClient(
    provider="alpaca",
    session=_SESSION,
    logger=logger,
    default_timeout=ALPACA_TIMEOUT_SECONDS,
    default_headers={"Accept": "application/json"},
)
_ASSETS_CACHE: list[dict[str, Any]] = []
_ASSETS_CACHE_EXPIRES_AT = 0.0
_ASSETS_LOCK = threading.Lock()


def alpaca_credentials_configured() -> bool:
    return bool(ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY)


def _headers() -> dict[str, str]:
    if not alpaca_credentials_configured():
        raise RuntimeError("Credenciais da Alpaca nao configuradas.")
    return {
        "APCA-API-KEY-ID": ALPACA_API_KEY_ID,
        "APCA-API-SECRET-KEY": ALPACA_API_SECRET_KEY,
        "Accept": "application/json",
    }


def _request_json(
    *,
    url: str,
    params: dict[str, Any] | None = None,
    timeout: int = ALPACA_TIMEOUT_SECONDS,
) -> Any:
    # Resolve auth header once to fail-fast when credentials are missing.
    headers = _headers()
    try:
        return _HTTP.request_json(
            "GET",
            url,
            operation="request_json",
            params=params,
            headers=headers,
            timeout=timeout,
            retry_policy=RetryPolicy(
                max_attempts=ALPACA_MAX_RETRIES,
                backoff_seconds=0.5,
                retry_status_codes=(429, 500, 502, 503, 504),
                retry_on_exceptions=True,
            ),
        )
    except Exception as exc:
        last_exc: Exception | None = exc
        raise RuntimeError(f"Falha na consulta Alpaca: {last_exc}") from None


def _is_probable_etf(asset: dict[str, Any]) -> bool:
    attributes = [str(item).strip().lower() for item in (asset.get("attributes") or []) if str(item).strip()]
    if "etf" in attributes:
        return True

    name = str(asset.get("name", "")).strip().lower()
    if not name:
        return False
    keywords = (
        " etf",
        "exchange traded fund",
        "index fund",
        "ishares",
        "spdr",
        "vanguard",
        "invesco",
        "trust",
    )
    return any(keyword in name for keyword in keywords)


def list_us_equity_assets(force_refresh: bool = False) -> list[dict[str, Any]]:
    global _ASSETS_CACHE
    global _ASSETS_CACHE_EXPIRES_AT

    now = time.time()
    with _ASSETS_LOCK:
        if not force_refresh and _ASSETS_CACHE and now < _ASSETS_CACHE_EXPIRES_AT:
            return list(_ASSETS_CACHE)

        url = f"{ALPACA_TRADING_BASE_URL.rstrip('/')}/v2/assets"
        payload = _request_json(
            url=url,
            params={
                "status": "active",
                "asset_class": "us_equity",
            },
        )
        if isinstance(payload, list):
            rows = [item for item in payload if isinstance(item, dict)]
        else:
            rows = []

        normalized: list[dict[str, Any]] = []
        for row in rows:
            symbol = str(row.get("symbol", "")).strip().upper()
            if not symbol:
                continue
            normalized.append(
                {
                    "symbol": symbol,
                    "name": str(row.get("name", "")).strip() or symbol,
                    "exchange": str(row.get("exchange", "")).strip() or None,
                    "tradable": bool(row.get("tradable", False)),
                    "asset_type": "etfs" if _is_probable_etf(row) else "equities",
                }
            )

        _ASSETS_CACHE = normalized
        _ASSETS_CACHE_EXPIRES_AT = now + ASSETS_CACHE_TTL_SECONDS
        logger.info("alpaca_assets_cache_refresh", extra={"count": len(normalized)})
        return list(_ASSETS_CACHE)


def search_us_equity_assets(query: str, *, kind: str = "all", limit: int = 12) -> list[dict[str, Any]]:
    q = str(query or "").strip().lower()
    if not q:
        return []

    limit_safe = max(1, min(50, int(limit)))
    allow_equities = kind in {"all", "stocks"}
    allow_etfs = kind in {"all", "etfs"}

    rows = list_us_equity_assets(force_refresh=False)
    scored: list[tuple[int, dict[str, Any]]] = []
    for row in rows:
        asset_type = str(row.get("asset_type", "")).strip().lower()
        if asset_type == "equities" and not allow_equities:
            continue
        if asset_type == "etfs" and not allow_etfs:
            continue

        symbol = str(row.get("symbol", "")).strip().upper()
        name = str(row.get("name", "")).strip()
        if not symbol:
            continue

        symbol_l = symbol.lower()
        name_l = name.lower()
        if q not in symbol_l and q not in name_l:
            continue
        score = 3
        if symbol_l.startswith(q):
            score = 0
        elif name_l.startswith(q):
            score = 1
        elif q in symbol_l:
            score = 2
        scored.append((score, row))

    scored.sort(key=lambda item: (item[0], str(item[1].get("symbol", "")).lower()))
    return [item[1] for item in scored[:limit_safe]]


def fetch_stock_bars(
    *,
    symbols: list[str],
    timeframe: str,
    start: datetime,
    end: datetime,
    feed: str,
    limit: int = 10000,
) -> dict[str, list[dict[str, Any]]]:
    if not symbols:
        return {}
    symbols_norm = [str(item).strip().upper() for item in symbols if str(item).strip()]
    if not symbols_norm:
        return {}

    url = f"{ALPACA_DATA_BASE_URL.rstrip('/')}/v2/stocks/bars"
    start_utc = start.astimezone(timezone.utc)
    end_utc = end.astimezone(timezone.utc)
    params: dict[str, Any] = {
        "symbols": ",".join(symbols_norm),
        "timeframe": timeframe,
        "start": start_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end": end_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "feed": feed,
        "adjustment": "raw",
        "limit": int(limit),
    }

    out: dict[str, list[dict[str, Any]]] = {symbol: [] for symbol in symbols_norm}
    page_token: str | None = None
    while True:
        current_params = dict(params)
        if page_token:
            current_params["page_token"] = page_token
        payload = _request_json(url=url, params=current_params)
        bars_payload = payload.get("bars")
        if isinstance(bars_payload, dict):
            for symbol, rows in bars_payload.items():
                symbol_norm = str(symbol).strip().upper()
                if symbol_norm not in out:
                    out[symbol_norm] = []
                if isinstance(rows, list):
                    for row in rows:
                        if isinstance(row, dict):
                            out[symbol_norm].append(row)
        raw_page_token = payload.get("next_page_token")
        page_token = raw_page_token.strip() if isinstance(raw_page_token, str) else None
        if page_token == "":
            page_token = None
        if not page_token:
            break

    for symbol in list(out.keys()):
        out[symbol].sort(key=lambda row: str(row.get("t", "")))
    return out
