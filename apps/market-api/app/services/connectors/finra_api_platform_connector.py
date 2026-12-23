from __future__ import annotations

import base64
import csv
import io
import json
import logging
import threading
import time
from dataclasses import dataclass
from typing import Any

import requests

from app.core.config import (
    FINRA_API_BASE_URL,
    FINRA_API_CLIENT_ID,
    FINRA_API_CLIENT_SECRET,
    FINRA_OAUTH_TOKEN_URL,
)
from app.services.connectors.finra_public_reporting_connector import FinraDatasetResponse
from app.services.connectors.http_client import ConnectorHttpClient, RetryPolicy

logger = logging.getLogger(__name__)

FINRA_OAUTH_TIMEOUT_SECONDS = 25

_TOKEN_VALUE: str | None = None
_TOKEN_EXPIRES_AT = 0.0
_TOKEN_LOCK = threading.Lock()
_OAUTH_SESSION = requests.Session()
_OAUTH_HTTP = ConnectorHttpClient(
    provider="finra_api",
    session=_OAUTH_SESSION,
    logger=logger,
    default_timeout=FINRA_OAUTH_TIMEOUT_SECONDS,
    default_headers={"Accept": "application/json"},
)


def _header_int(headers: Any, name: str, fallback: int) -> int:
    value = str(headers.get(name, "")).strip()
    if not value:
        return fallback
    try:
        return int(float(value))
    except Exception:
        return fallback


def _extract_rows_from_response(response: requests.Response) -> list[dict[str, Any]]:
    content_type = str(response.headers.get("Content-Type", "")).lower()
    text = response.text
    if "text/csv" in content_type:
        try:
            reader = csv.DictReader(io.StringIO(text))
            return [dict(row) for row in reader]
        except Exception:
            return []

    try:
        payload = response.json()
    except Exception:
        return []

    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]

    if isinstance(payload, dict):
        data = payload.get("data")
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        if isinstance(data, str):
            try:
                decoded = json.loads(data)
                if isinstance(decoded, list):
                    return [item for item in decoded if isinstance(item, dict)]
            except Exception:
                return []
    return []


def _request_access_token(force_refresh: bool = False, timeout: int = FINRA_OAUTH_TIMEOUT_SECONDS) -> str:
    global _TOKEN_VALUE
    global _TOKEN_EXPIRES_AT

    with _TOKEN_LOCK:
        if not force_refresh and _TOKEN_VALUE and time.time() < (_TOKEN_EXPIRES_AT - 20):
            return str(_TOKEN_VALUE)

        if not FINRA_API_CLIENT_ID or not FINRA_API_CLIENT_SECRET:
            raise RuntimeError("Credenciais FINRA OAuth nao configuradas.")

        basic_token = base64.b64encode(f"{FINRA_API_CLIENT_ID}:{FINRA_API_CLIENT_SECRET}".encode("utf-8")).decode("utf-8")
        response = _OAUTH_HTTP.post(
            FINRA_OAUTH_TOKEN_URL,
            operation="oauth_token",
            headers={
                "Authorization": f"Basic {basic_token}",
                "Accept": "application/json",
            },
            timeout=timeout,
            retry_policy=RetryPolicy(
                max_attempts=2,
                backoff_seconds=0.5,
                retry_status_codes=(429, 500, 502, 503, 504),
                retry_on_exceptions=True,
            ),
        )
        response.raise_for_status()
        payload = response.json()
        token = str(payload.get("access_token", "")).strip()
        expires_in = int(payload.get("expires_in", 0) or 0)
        if not token:
            raise RuntimeError("Resposta OAuth FINRA sem access_token.")

        _TOKEN_VALUE = token
        _TOKEN_EXPIRES_AT = time.time() + max(expires_in, 60)
        return token


def query_api_platform_dataset(
    dataset_name: str,
    payload: dict[str, Any],
    timeout: int = FINRA_OAUTH_TIMEOUT_SECONDS,
) -> FinraDatasetResponse:
    dataset = str(dataset_name or "").strip()
    if not dataset:
        raise ValueError("dataset_name nao pode ser vazio.")

    token = _request_access_token(timeout=timeout)
    url = f"{FINRA_API_BASE_URL.rstrip('/')}/{dataset}"

    response = _OAUTH_HTTP.post(
        url,
        operation=f"dataset:{dataset}",
        json=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        timeout=timeout,
        retry_policy=RetryPolicy(
            max_attempts=2,
            backoff_seconds=0.5,
            retry_status_codes=(429, 500, 502, 503, 504),
            retry_on_exceptions=True,
        ),
    )

    if response.status_code in {401, 403}:
        token = _request_access_token(force_refresh=True, timeout=timeout)
        response = _OAUTH_HTTP.post(
            url,
            operation=f"dataset:{dataset}:retry_auth",
            json=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            timeout=timeout,
            retry_policy=RetryPolicy(
                max_attempts=2,
                backoff_seconds=0.5,
                retry_status_codes=(429, 500, 502, 503, 504),
                retry_on_exceptions=True,
            ),
        )

    response.raise_for_status()
    rows = _extract_rows_from_response(response)
    total = _header_int(response.headers, "Record-Total", len(rows))
    limit = _header_int(response.headers, "Record-Limit", len(rows))
    offset = _header_int(response.headers, "Record-Offset", 0)
    return FinraDatasetResponse(
        status_code=response.status_code,
        rows=rows,
        total=total,
        offset=offset,
        limit=limit,
        headers={},
    )
