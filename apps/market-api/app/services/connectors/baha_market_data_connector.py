from __future__ import annotations

import logging
import re
import threading
import time
from datetime import date, datetime, timezone
from typing import Any
from urllib.parse import quote

import requests

from app.core.config import BAHA_BASE_URL, BAHA_SUGGEST_COOKIE, BAHA_SUGGEST_CULTURE, BAHA_TIMEOUT_SECONDS
from app.schemas.contracts import ChartAssetType
from app.services.connectors.http_client import ConnectorHttpClient, RetryPolicy

logger = logging.getLogger(__name__)

BAHA_SUGGEST_TTL_SECONDS = 60
BAHA_TTS_TTL_SECONDS = 1800
BAHA_MAX_POINTS = 5000

_SESSION = requests.Session()
_HTTP = ConnectorHttpClient(
    provider="baha",
    session=_SESSION,
    logger=logger,
    default_timeout=max(3, int(BAHA_TIMEOUT_SECONDS)),
)
_TTS_RE = re.compile(r"(tts-\d+)", re.IGNORECASE)
_TYPE_ID_TO_ASSET: dict[str, ChartAssetType] = {
    "1": "equities",
    "99": "etfs",
    "0": "other",
    "8": "other",
    "16": "other",
    "102": "other",
}
_IGNORE_TYPE_IDS: set[str] = {"200"}

_SUGGEST_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_SUGGEST_CACHE_LOCK = threading.Lock()
_SUGGEST_INFLIGHT: dict[str, threading.Event] = {}
_SUGGEST_INFLIGHT_LOCK = threading.Lock()

_TTS_CACHE: dict[str, tuple[float, str]] = {}
_TTS_CACHE_LOCK = threading.Lock()
_TTS_INFLIGHT: dict[str, threading.Event] = {}
_TTS_INFLIGHT_LOCK = threading.Lock()

_WARNED_MISSING_COOKIE = False


def _safe_int(value: Any, default: int = 999) -> int:
    try:
        return int(str(value).strip())
    except Exception:
        return default


def _parse_number(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text.replace(",", ""))
    except Exception:
        return None


def _parse_ts(value: str) -> datetime | None:
    token = str(value or "").strip()
    if not token:
        return None
    try:
        return datetime.strptime(token, "%Y-%m-%d-%H-%M").replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _cache_get(cache: dict[str, tuple[float, Any]], lock: threading.Lock, key: str):
    now = time.time()
    with lock:
        current = cache.get(key)
        if not current:
            return None
        expires_at, value = current
        if now > expires_at:
            cache.pop(key, None)
            return None
        return value


def _cache_set(cache: dict[str, tuple[float, Any]], lock: threading.Lock, key: str, value: Any, ttl: int) -> None:
    with lock:
        cache[key] = (time.time() + max(1, int(ttl)), value)


def _inflight_acquire(
    inflight: dict[str, threading.Event],
    lock: threading.Lock,
    key: str,
) -> tuple[bool, threading.Event]:
    with lock:
        current = inflight.get(key)
        if current is not None:
            return True, current
        created = threading.Event()
        inflight[key] = created
        return False, created


def _inflight_release(inflight: dict[str, threading.Event], lock: threading.Lock, key: str) -> None:
    with lock:
        current = inflight.pop(key, None)
    if current is not None:
        current.set()


def extract_tts_from_url(url: str) -> str | None:
    text = str(url or "").strip()
    if not text:
        return None
    match = _TTS_RE.search(text)
    if not match:
        return None
    return f"tts-{match.group(1).split('-')[-1]}"


def parse_baha_items(payload: Any, *, limit: int = 20) -> list[dict[str, Any]]:
    if not isinstance(payload, list):
        return []
    limit_safe = max(1, min(200, int(limit)))
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    current_type = ""

    for item in payload:
        if not isinstance(item, dict):
            continue
        if "typeName" in item:
            current_type = str(item.get("typeName", "")).strip()
            continue

        type_id = str(item.get("typeId", "")).strip()
        if type_id in _IGNORE_TYPE_IDS:
            continue

        asset_type = _TYPE_ID_TO_ASSET.get(type_id, "other")
        url = str(item.get("url", "")).strip()
        identifier = extract_tts_from_url(url)
        if not identifier:
            continue

        raw_label = item.get("label")
        if isinstance(raw_label, dict):
            name = str(raw_label.get("name", "")).strip() or str(item.get("value", "")).strip() or identifier
            ticker = str(raw_label.get("ticker", "")).strip().upper() or identifier.upper()
        else:
            name = str(item.get("value", "")).strip() or identifier
            ticker = identifier.upper()

        key = f"{asset_type}|{identifier}"
        if key in seen:
            continue
        seen.add(key)

        provider_type = current_type or str(item.get("typeName", "")).strip() or "Unknown"
        out.append(
            {
                "asset_type": asset_type,
                "identifier": identifier,
                "symbol": ticker,
                "name": name,
                "provider_type": provider_type,
                "type_id": type_id,
                "type_position": _safe_int(item.get("typePosition")),
                "search_position": _safe_int(item.get("searchPosition")),
                "url": url,
            }
        )
        if len(out) >= limit_safe:
            break
    return out


def _warn_missing_cookie_once() -> None:
    global _WARNED_MISSING_COOKIE
    if _WARNED_MISSING_COOKIE:
        return
    logger.warning("baha_suggest_cookie_missing: BAHA_SUGGEST_COOKIE nao configurado, busca Baha desativada.")
    _WARNED_MISSING_COOKIE = True


def search_baha_suggestions(
    query: str,
    *,
    culture: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    q = str(query or "").strip()
    if not q:
        return []
    if not BAHA_SUGGEST_COOKIE:
        _warn_missing_cookie_once()
        return []

    limit_safe = max(1, min(200, int(limit)))
    culture_safe = str(culture or BAHA_SUGGEST_CULTURE or "en-Inter").strip() or "en-Inter"
    cache_key = f"{q.lower()}|{culture_safe}|{limit_safe}"

    while True:
        cached = _cache_get(_SUGGEST_CACHE, _SUGGEST_CACHE_LOCK, cache_key)
        if cached is not None:
            return [dict(item) for item in cached]

        wait_for_owner, event = _inflight_acquire(_SUGGEST_INFLIGHT, _SUGGEST_INFLIGHT_LOCK, cache_key)
        if wait_for_owner:
            event.wait(timeout=10)
            continue

        try:
            url = f"{BAHA_BASE_URL}/suggest/{quote(q)}"
            headers = {
                "Accept": "application/json, text/javascript, */*; q=0.01",
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "X-Requested-With": "XMLHttpRequest",
                "Origin": BAHA_BASE_URL,
                "Referer": f"{BAHA_BASE_URL}/",
                "User-Agent": "Mozilla/5.0",
                "Cookie": BAHA_SUGGEST_COOKIE,
            }
            response = _HTTP.post(
                url,
                operation="suggest",
                headers=headers,
                data={"CurrentCulture": culture_safe},
                timeout=max(3, int(BAHA_TIMEOUT_SECONDS)),
                allow_redirects=False,
                retry_policy=RetryPolicy(
                    max_attempts=2,
                    backoff_seconds=0.4,
                    retry_status_codes=(429, 500, 502, 503, 504),
                    retry_on_exceptions=True,
                ),
            )
            if response.status_code in {301, 302, 303, 307, 308}:
                logger.warning("baha_suggest_auth_redirect status=%s", response.status_code)
                rows: list[dict[str, Any]] = []
            elif response.status_code != 200:
                logger.warning("baha_suggest_http_error status=%s", response.status_code)
                rows = []
            else:
                payload = response.json()
                rows = parse_baha_items(payload, limit=limit_safe)

            _cache_set(_SUGGEST_CACHE, _SUGGEST_CACHE_LOCK, cache_key, rows, BAHA_SUGGEST_TTL_SECONDS)
            return [dict(item) for item in rows]
        except Exception as exc:
            logger.warning("baha_suggest_error: %s", exc)
            _cache_set(_SUGGEST_CACHE, _SUGGEST_CACHE_LOCK, cache_key, [], BAHA_SUGGEST_TTL_SECONDS)
            return []
        finally:
            _inflight_release(_SUGGEST_INFLIGHT, _SUGGEST_INFLIGHT_LOCK, cache_key)


def resolve_baha_tts(
    identifier: str,
    *,
    desired_asset_type: ChartAssetType | None = None,
) -> str | None:
    raw = str(identifier or "").strip()
    if not raw:
        return None
    direct = extract_tts_from_url(raw)
    if direct:
        return direct
    if raw.lower().startswith("tts-") and raw[4:].isdigit():
        return f"tts-{raw[4:]}"

    desired = str(desired_asset_type or "").strip().lower()
    cache_key = f"{raw.upper()}|{desired}"
    while True:
        cached = _cache_get(_TTS_CACHE, _TTS_CACHE_LOCK, cache_key)
        if cached is not None:
            return str(cached or "").strip() or None

        wait_for_owner, event = _inflight_acquire(_TTS_INFLIGHT, _TTS_INFLIGHT_LOCK, cache_key)
        if wait_for_owner:
            event.wait(timeout=10)
            continue

        try:
            rows = search_baha_suggestions(raw, limit=30)
            if desired in {"equities", "etfs", "other"}:
                rows = [row for row in rows if str(row.get("asset_type", "")).strip().lower() == desired]

            needle = raw.upper()

            def _score(row: dict[str, Any]) -> tuple[int, int, int, int]:
                symbol = str(row.get("symbol", "")).strip().upper()
                name = str(row.get("name", "")).strip().upper()
                if symbol == needle:
                    match_score = 0
                elif symbol.startswith(needle):
                    match_score = 1
                elif needle in symbol:
                    match_score = 2
                elif name.startswith(needle):
                    match_score = 3
                elif needle in name:
                    match_score = 4
                else:
                    match_score = 5
                return (
                    match_score,
                    _safe_int(row.get("type_position")),
                    _safe_int(row.get("search_position")),
                    0 if str(row.get("asset_type", "")).strip().lower() == desired else 1,
                )

            rows.sort(key=_score)
            resolved = str(rows[0].get("identifier", "")).strip() if rows else ""
            _cache_set(_TTS_CACHE, _TTS_CACHE_LOCK, cache_key, resolved, BAHA_TTS_TTL_SECONDS)
            return resolved or None
        finally:
            _inflight_release(_TTS_INFLIGHT, _TTS_INFLIGHT_LOCK, cache_key)


def fetch_baha_history(
    tts: str,
    *,
    from_date: date,
    to_date: date,
    interval: str = "DAILY",
) -> list[dict[str, Any]]:
    identifier = extract_tts_from_url(tts) or (str(tts or "").strip().lower() if str(tts or "").strip() else None)
    if not identifier:
        return []

    granularity = str(interval or "DAILY").strip().upper()
    if granularity not in {"DAILY", "WEEKLY", "MONTHLY"}:
        granularity = "DAILY"
    # Baha aceita o identificador no header em maiusculo, mas o request HISTORY
    # precisa do token "tts-<id>" em minusculo para retornar barras.
    history_identifier = identifier.lower()
    request_text = (
        f"HISTORY {history_identifier} {granularity} {BAHA_MAX_POINTS} "
        f"{from_date.strftime('%Y%m%d')} {to_date.strftime('%Y%m%d')}"
    )
    response = _HTTP.get(
        f"{BAHA_BASE_URL}/ChartDataHistory.aspx",
        operation="history",
        params={"request": request_text, "dataLoader": "ttws"},
        headers={
            "Accept": "*/*",
            "User-Agent": "Mozilla/5.0",
        },
        timeout=max(3, int(BAHA_TIMEOUT_SECONDS)),
        retry_policy=RetryPolicy(
            max_attempts=2,
            backoff_seconds=0.4,
            retry_status_codes=(429, 500, 502, 503, 504),
            retry_on_exceptions=True,
        ),
    )
    response.raise_for_status()

    lines = [line.strip() for line in str(response.text or "").splitlines() if line.strip()]
    if not lines:
        return []
    first = lines[0].upper()
    if "BEGINDATA ERROR" in first or not first.startswith("BEGINDATA"):
        return []

    out: list[dict[str, Any]] = []
    for line in lines[1:]:
        if line.startswith("---packet end---"):
            break
        parts = line.split(";")
        if len(parts) < 5:
            continue
        ts = _parse_ts(parts[0])
        if ts is None:
            continue
        close_value = _parse_number(parts[4])
        out.append(
            {
                "t": ts,
                "o": _parse_number(parts[1]),
                "h": _parse_number(parts[2]),
                "l": _parse_number(parts[3]),
                "c": close_value,
            }
        )

    out.sort(key=lambda row: row["t"])
    return out
