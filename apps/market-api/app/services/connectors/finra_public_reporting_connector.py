from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass
from typing import Any

import requests

from app.core.config import FINRA_PUBLIC_DATA_BASE_URL, FINRA_PUBLIC_REF_URL
from app.services.connectors.http_client import ConnectorHttpClient, RetryPolicy

logger = logging.getLogger(__name__)

FINRA_PUBLIC_BASE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

FINRA_PUBLIC_TIMEOUT_SECONDS = 25
_PUBLIC_SESSION = requests.Session()
_PUBLIC_HTTP = ConnectorHttpClient(
    provider="finra_public",
    session=_PUBLIC_SESSION,
    logger=logger,
    default_timeout=FINRA_PUBLIC_TIMEOUT_SECONDS,
    default_headers=FINRA_PUBLIC_BASE_HEADERS,
)
_PUBLIC_XSRF_TOKEN: str | None = None
_PUBLIC_XSRF_FETCHED_AT = 0.0
_PUBLIC_LOCK = threading.Lock()


@dataclass(slots=True)
class FinraDatasetResponse:
    status_code: int
    rows: list[dict[str, Any]]
    total: int
    offset: int
    limit: int
    headers: dict[str, list[str]]


def _normalize_headers(raw_headers: object) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    if not isinstance(raw_headers, dict):
        return out
    for key, value in raw_headers.items():
        key_norm = str(key).strip()
        if not key_norm:
            continue
        if isinstance(value, list):
            out[key_norm] = [str(item) for item in value]
            continue
        if value is None:
            out[key_norm] = []
            continue
        out[key_norm] = [str(value)]
    return out


def _header_first(headers: dict[str, list[str]], name: str) -> str:
    expected = str(name).strip().lower()
    for key, values in headers.items():
        if str(key).strip().lower() != expected:
            continue
        if values:
            return str(values[0]).strip()
        return ""
    return ""


def _header_int(headers: dict[str, list[str]], name: str, fallback: int) -> int:
    value = _header_first(headers, name)
    if not value:
        return fallback
    try:
        return int(float(value))
    except Exception:
        return fallback


def _parse_return_body(return_body: object, fallback_status_code: int) -> FinraDatasetResponse:
    if not isinstance(return_body, dict):
        return_body = {}

    status_code_raw = return_body.get("statusCode", fallback_status_code)
    try:
        status_code = int(status_code_raw)
    except Exception:
        status_code = fallback_status_code

    headers = _normalize_headers(return_body.get("headers"))
    raw_data = return_body.get("data")

    rows: list[dict[str, Any]] = []
    if isinstance(raw_data, list):
        rows = [item for item in raw_data if isinstance(item, dict)]
    elif isinstance(raw_data, str):
        data_text = raw_data.strip()
        if data_text:
            try:
                payload = json.loads(data_text)
                if isinstance(payload, list):
                    rows = [item for item in payload if isinstance(item, dict)]
            except Exception:
                rows = []

    total = _header_int(headers, "Record-Total", len(rows))
    limit = _header_int(headers, "Record-Limit", len(rows))
    offset = _header_int(headers, "Record-Offset", 0)

    return FinraDatasetResponse(
        status_code=status_code,
        rows=rows,
        total=total,
        offset=offset,
        limit=limit,
        headers=headers,
    )


def _refresh_xsrf_token(force: bool = False, timeout: int = FINRA_PUBLIC_TIMEOUT_SECONDS) -> str:
    global _PUBLIC_XSRF_TOKEN
    global _PUBLIC_XSRF_FETCHED_AT

    with _PUBLIC_LOCK:
        still_valid = _PUBLIC_XSRF_TOKEN and (time.time() - _PUBLIC_XSRF_FETCHED_AT) < 15 * 60
        if not force and still_valid:
            return str(_PUBLIC_XSRF_TOKEN)

        response = _PUBLIC_HTTP.get(
            FINRA_PUBLIC_REF_URL,
            operation="refresh_xsrf",
            headers=FINRA_PUBLIC_BASE_HEADERS,
            timeout=timeout,
            retry_policy=RetryPolicy(
                max_attempts=2,
                backoff_seconds=0.5,
                retry_status_codes=(429, 500, 502, 503, 504),
                retry_on_exceptions=True,
            ),
        )
        response.raise_for_status()
        token = _PUBLIC_SESSION.cookies.get("XSRF-TOKEN")
        if not token:
            raise RuntimeError("Nao foi possivel obter XSRF-TOKEN no FINRA Public Reporting.")
        _PUBLIC_XSRF_TOKEN = str(token)
        _PUBLIC_XSRF_FETCHED_AT = time.time()
        return str(_PUBLIC_XSRF_TOKEN)


def _build_request_headers(xsrf_token: str) -> dict[str, str]:
    return {
        **FINRA_PUBLIC_BASE_HEADERS,
        "Content-Type": "application/json",
        "X-XSRF-TOKEN": str(xsrf_token),
        "Origin": "https://www.finra.org",
        "Referer": "https://www.finra.org/",
    }


def query_public_reporting_dataset(
    dataset_name: str,
    payload: dict[str, Any],
    timeout: int = FINRA_PUBLIC_TIMEOUT_SECONDS,
) -> FinraDatasetResponse:
    dataset = str(dataset_name or "").strip()
    if not dataset:
        raise ValueError("dataset_name nao pode ser vazio.")

    fields = payload.get("fields")
    if (
        dataset == "CorporateAndAgencySecurities"
        and isinstance(fields, list)
        and "securityDescription" in fields
    ):
        # This public dataset rejects the securityDescription projection.
        payload = {**payload, "fields": [field for field in fields if field != "securityDescription"]}

    url = f"{FINRA_PUBLIC_DATA_BASE_URL.rstrip('/')}/{dataset}"

    token = _refresh_xsrf_token(timeout=timeout)
    headers = _build_request_headers(token)
    response = _PUBLIC_HTTP.post(
        url,
        operation=f"dataset:{dataset}",
        json=payload,
        headers=headers,
        timeout=timeout,
        retry_policy=RetryPolicy(
            max_attempts=2,
            backoff_seconds=0.5,
            retry_status_codes=(429, 500, 502, 503, 504),
            retry_on_exceptions=True,
        ),
    )

    if response.status_code in {401, 403}:
        token = _refresh_xsrf_token(force=True, timeout=timeout)
        headers = _build_request_headers(token)
        response = _PUBLIC_HTTP.post(
            url,
            operation=f"dataset:{dataset}:retry_auth",
            json=payload,
            headers=headers,
            timeout=timeout,
            retry_policy=RetryPolicy(
                max_attempts=2,
                backoff_seconds=0.5,
                retry_status_codes=(429, 500, 502, 503, 504),
                retry_on_exceptions=True,
            ),
        )

    response.raise_for_status()
    body = response.json()
    if str(body.get("status", "")).lower() != "success":
        raise RuntimeError(f"FINRA Public Reporting retornou erro para dataset={dataset!r}.")

    return _parse_return_body(body.get("returnBody"), fallback_status_code=response.status_code)
