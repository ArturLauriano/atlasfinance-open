from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
from typing import Any

import requests

from app.core.config import FRED_API_KEY
from app.schemas.contracts import (
    FredSearchItem,
    FredSearchResponse,
    FredSeriesItem,
    FredSeriesPoint,
    FredSeriesRequest,
    FredSeriesResponse,
)
from app.services.connectors.http_client import ConnectorHttpClient, RetryPolicy

logger = logging.getLogger(__name__)

FRED_API_BASE_URL = "https://api.stlouisfed.org/fred"
FRED_TIMEOUT_SECONDS = 20

_SESSION = requests.Session()
_HTTP = ConnectorHttpClient(
    provider="fred",
    session=_SESSION,
    logger=logger,
    default_timeout=FRED_TIMEOUT_SECONDS,
    default_headers={"Accept": "application/json"},
)
def _require_api_key() -> str:
    api_key = str(FRED_API_KEY or "").strip()
    if not api_key:
        raise RuntimeError("FRED_API_KEY nao configurada no backend.")
    return api_key


def _request_json(url: str, *, operation: str, params: dict[str, Any] | None = None) -> Any:
    try:
        return _HTTP.request_json(
            "GET",
            url,
            operation=operation,
            params=params,
            retry_policy=RetryPolicy(
                max_attempts=2,
                backoff_seconds=0.4,
                retry_status_codes=(429, 500, 502, 503, 504),
                retry_on_exceptions=True,
            ),
        )
    except Exception as exc:
        raise RuntimeError(f"Falha na consulta FRED ({operation}): {exc}") from None


def _parse_date(value: object) -> date | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except Exception:
        return None


def _parse_datetime(value: object) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except Exception:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _parse_float(value: object) -> float | None:
    text = str(value or "").strip()
    if not text or text == ".":
        return None
    try:
        return float(text)
    except Exception:
        return None


def _series_error_item(series_id: str, message: str, metadata: dict[str, Any] | None = None) -> FredSeriesItem:
    meta = metadata or {}
    return FredSeriesItem(
        series_id=series_id,
        title=str(meta.get("title") or series_id),
        units=str(meta.get("units", "")).strip() or None,
        frequency=str(meta.get("frequency", "")).strip() or None,
        seasonal_adjustment=str(meta.get("seasonal_adjustment", "")).strip() or None,
        observation_start=_parse_date(meta.get("observation_start")),
        observation_end=_parse_date(meta.get("observation_end")),
        last_updated=_parse_datetime(meta.get("last_updated")),
        notes=str(meta.get("notes", "")).strip() or None,
        status="error",
        message=message,
        points=[],
    )


def _normalize_search_label(title: str, series_id: str, frequency: str | None, units: str | None) -> str:
    parts = [title.strip() or series_id.strip().upper(), series_id.strip().upper()]
    if frequency:
        parts.append(frequency.strip())
    if units:
        parts.append(units.strip())
    return " | ".join(part for part in parts if part)


def _normalize_search_row(payload: dict[str, Any]) -> FredSearchItem | None:
    series_id = str(payload.get("series_id") or payload.get("id") or "").strip().upper()
    title = str(payload.get("title") or payload.get("label") or payload.get("value") or "").strip()
    if not series_id or not title:
        return None
    frequency = str(payload.get("frequency") or "").strip() or None
    units = str(payload.get("units") or "").strip() or None
    seasonal_adjustment = str(payload.get("season") or payload.get("seasonal_adjustment") or "").strip() or None
    return FredSearchItem(
        series_id=series_id,
        title=title,
        label=_normalize_search_label(title, series_id, frequency, units),
        frequency=frequency,
        units=units,
        seasonal_adjustment=seasonal_adjustment,
        observation_start=_parse_date(payload.get("start") or payload.get("observation_start")),
        observation_end=_parse_date(payload.get("end") or payload.get("observation_end")),
    )


def _fetch_official_search(query: str, limit: int) -> list[FredSearchItem]:
    payload = _request_json(
        f"{FRED_API_BASE_URL}/series/search",
        operation="series_search",
        params={
            "api_key": _require_api_key(),
            "file_type": "json",
            "search_text": query,
            "limit": max(1, min(1000, int(limit))),
            "order_by": "popularity",
            "sort_order": "desc",
        },
    )
    rows = payload.get("seriess") if isinstance(payload, dict) else []
    out: list[FredSearchItem] = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        item = _normalize_search_row(row)
        if item:
            out.append(item)
    return out


def _fetch_series_metadata(series_id: str) -> dict[str, Any]:
    key = series_id.strip().upper()
    payload = _request_json(
        f"{FRED_API_BASE_URL}/series",
        operation="series_metadata",
        params={"api_key": _require_api_key(), "file_type": "json", "series_id": key},
    )
    rows = payload.get("seriess") if isinstance(payload, dict) else []
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        raise RuntimeError(f"Serie FRED nao encontrada: {key}")
    return dict(rows[0])


def _fetch_series_observations(series_id: str, request: FredSeriesRequest) -> list[FredSeriesPoint]:
    params: dict[str, Any] = {
        "api_key": _require_api_key(),
        "file_type": "json",
        "series_id": series_id,
        "sort_order": "asc",
        "units": request.units,
    }
    if request.observation_start:
        params["observation_start"] = request.observation_start.isoformat()
    if request.observation_end:
        params["observation_end"] = request.observation_end.isoformat()
    if request.frequency != "native":
        params["frequency"] = request.frequency
        params["aggregation_method"] = request.aggregation_method

    payload = _request_json(f"{FRED_API_BASE_URL}/series/observations", operation="series_observations", params=params)
    rows = payload.get("observations") if isinstance(payload, dict) else []
    points: list[FredSeriesPoint] = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        ts = _parse_date(row.get("date"))
        if ts is None:
            continue
        points.append(FredSeriesPoint(ts=ts.isoformat(), value=_parse_float(row.get("value"))))
    return points


def fred_search(*, query: str, limit: int = 12) -> FredSearchResponse:
    q = str(query or "").strip()
    if len(q) < 2:
        raise ValueError("q deve ter ao menos 2 caracteres.")
    limit_safe = max(1, min(12, int(limit)))
    rows = _fetch_official_search(q, limit_safe)

    deduped: dict[str, FredSearchItem] = {}
    for row in rows:
        deduped.setdefault(row.series_id, row)
    response = FredSearchResponse(items=list(deduped.values())[:limit_safe])
    return response


def _load_series_item(series_id: str, request: FredSeriesRequest) -> FredSeriesItem:
    try:
        metadata = _fetch_series_metadata(series_id)
    except Exception as exc:
        item = _series_error_item(series_id, str(exc))
        return item

    try:
        points = _fetch_series_observations(series_id, request)
    except Exception as exc:
        item = _series_error_item(series_id, str(exc), metadata=metadata)
        return item

    item = FredSeriesItem(
        series_id=series_id,
        title=str(metadata.get("title") or series_id),
        units=str(metadata.get("units", "")).strip() or None,
        frequency=str(metadata.get("frequency", "")).strip() or None,
        seasonal_adjustment=str(metadata.get("seasonal_adjustment", "")).strip() or None,
        observation_start=_parse_date(metadata.get("observation_start")),
        observation_end=_parse_date(metadata.get("observation_end")),
        last_updated=_parse_datetime(metadata.get("last_updated")),
        notes=str(metadata.get("notes", "")).strip() or None,
        status="ok",
        message=None,
        points=points,
    )
    return item


def fred_series(request: FredSeriesRequest) -> FredSeriesResponse:
    if len(request.series_ids) > 4:
        raise ValueError("series_ids suporta no maximo 4 series.")

    if not str(FRED_API_KEY or "").strip():
        return FredSeriesResponse(
            series=[_series_error_item(series_id, "FRED_API_KEY nao configurada no backend.") for series_id in request.series_ids]
        )

    out_by_id: dict[str, FredSeriesItem] = {}
    with ThreadPoolExecutor(max_workers=min(len(request.series_ids), 4)) as executor:
        future_map = {executor.submit(_load_series_item, series_id, request): series_id for series_id in request.series_ids}
        for future in as_completed(future_map):
            series_id = future_map[future]
            try:
                out_by_id[series_id] = future.result()
            except Exception as exc:
                out_by_id[series_id] = _series_error_item(series_id, str(exc))
    return FredSeriesResponse(series=[out_by_id[series_id] for series_id in request.series_ids])
