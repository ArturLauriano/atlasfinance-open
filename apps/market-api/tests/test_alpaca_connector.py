from __future__ import annotations

from typing import Any

import pytest

from app.services.connectors import alpaca_market_data_connector as connector


def test_fetch_stock_bars_parses_multi_symbol_and_pagination(monkeypatch):
    calls = {"idx": 0}
    payloads: list[dict[str, Any]] = [
        {
            "bars": {
                "AAPL": [{"t": "2026-02-20T14:00:00Z", "c": 210.1}],
                "SPY": [{"t": "2026-02-20T14:00:00Z", "c": 510.2}],
            },
            "next_page_token": "p1",
        },
        {
            "bars": {
                "AAPL": [{"t": "2026-02-20T14:05:00Z", "c": 210.4}],
                "SPY": [{"t": "2026-02-20T14:05:00Z", "c": 510.5}],
            },
            "next_page_token": None,
        },
    ]

    def _fake_request_json(*, url: str, params: dict[str, Any] | None = None, timeout: int = 20):
        del url, params, timeout
        idx = calls["idx"]
        calls["idx"] += 1
        return payloads[idx]

    monkeypatch.setattr(connector, "_request_json", _fake_request_json)

    out = connector.fetch_stock_bars(
        symbols=["AAPL", "SPY"],
        timeframe="5Min",
        start=connector.datetime.fromisoformat("2026-02-20T13:00:00+00:00"),
        end=connector.datetime.fromisoformat("2026-02-20T15:00:00+00:00"),
        feed="delayed_sip",
    )
    assert len(out["AAPL"]) == 2
    assert out["SPY"][0]["c"] == 510.2


def test_list_us_equity_assets_cache_hit(monkeypatch):
    calls = {"count": 0}

    def _fake_request_json(*, url: str, params: dict[str, Any] | None = None, timeout: int = 20):
        del url, params, timeout
        calls["count"] += 1
        return [
            {
                "symbol": "AAPL",
                "name": "Apple Inc.",
                "exchange": "NASDAQ",
                "tradable": True,
                "attributes": [],
            }
        ]

    monkeypatch.setattr(connector, "_request_json", _fake_request_json)
    connector._ASSETS_CACHE = []
    connector._ASSETS_CACHE_EXPIRES_AT = 0.0

    first = connector.list_us_equity_assets(force_refresh=False)
    second = connector.list_us_equity_assets(force_refresh=False)
    assert first and second
    assert calls["count"] == 1


def test_request_json_retries_on_429(monkeypatch):
    class _Resp:
        def __init__(self, status_code: int, payload: dict[str, Any]):
            self.status_code = status_code
            self._payload = payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"http_{self.status_code}")

        def json(self):
            return self._payload

    calls = {"count": 0}

    def _fake_get(url: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None, timeout: int = 20):
        del url, params, headers, timeout
        calls["count"] += 1
        if calls["count"] == 1:
            return _Resp(429, {})
        return _Resp(200, {"ok": True})

    monkeypatch.setattr(connector, "_headers", lambda: {"x": "y"})
    monkeypatch.setattr(connector._SESSION, "get", _fake_get)

    payload = connector._request_json(url="https://example.com", params={})
    assert payload["ok"] is True
    assert calls["count"] == 2


def test_request_json_raises_after_forbidden(monkeypatch):
    class _Resp:
        def __init__(self, status_code: int):
            self.status_code = status_code

        def raise_for_status(self):
            raise RuntimeError("forbidden")

        def json(self):
            return {}

    def _fake_get(url: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None, timeout: int = 20):
        del url, params, headers, timeout
        return _Resp(403)

    monkeypatch.setattr(connector, "_headers", lambda: {"x": "y"})
    monkeypatch.setattr(connector._SESSION, "get", _fake_get)

    with pytest.raises(RuntimeError):
        connector._request_json(url="https://example.com", params={})
