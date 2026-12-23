from __future__ import annotations

from typing import Any

import pytest

from app.services.connectors.http_client import ConnectorHttpClient, RetryPolicy


class _Resp:
    def __init__(self, status_code: int, payload: dict[str, Any] | None = None):
        self.status_code = status_code
        self._payload = payload or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"http_{self.status_code}")

    def json(self):
        return self._payload


def test_connector_http_client_retries_on_status_code():
    calls = {"count": 0}

    class _Session:
        def get(self, url: str, **kwargs):
            del url, kwargs
            calls["count"] += 1
            if calls["count"] == 1:
                return _Resp(429, {})
            return _Resp(200, {"ok": True})

    client = ConnectorHttpClient(provider="test", session=_Session())  # type: ignore[arg-type]
    payload = client.request_json(
        "GET",
        "https://example.com/data",
        operation="unit_test",
        retry_policy=RetryPolicy(max_attempts=2, backoff_seconds=0),
    )

    assert payload == {"ok": True}
    assert calls["count"] == 2


def test_connector_http_client_retries_on_exception():
    calls = {"count": 0}

    class _Session:
        def post(self, url: str, **kwargs):
            del url, kwargs
            calls["count"] += 1
            if calls["count"] == 1:
                raise RuntimeError("boom")
            return _Resp(200, {"ok": True})

    client = ConnectorHttpClient(provider="test", session=_Session())  # type: ignore[arg-type]
    response = client.post(
        "https://example.com/data",
        operation="unit_test",
        retry_policy=RetryPolicy(max_attempts=2, backoff_seconds=0, retry_on_exceptions=True),
    )

    assert response.status_code == 200
    assert calls["count"] == 2


def test_connector_http_client_raises_after_exhausting_attempts():
    class _Session:
        def get(self, url: str, **kwargs):
            del url, kwargs
            return _Resp(500, {})

    client = ConnectorHttpClient(provider="test", session=_Session())  # type: ignore[arg-type]
    response = client.get(
        "https://example.com/data",
        operation="unit_test",
        retry_policy=RetryPolicy(max_attempts=1, backoff_seconds=0),
    )

    assert response.status_code == 500
    with pytest.raises(RuntimeError):
        response.raise_for_status()
