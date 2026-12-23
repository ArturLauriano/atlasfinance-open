from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.v1.routes import chart as chart_routes
from app.main import app
from app.schemas.contracts import (
    ChartInstrumentRequest,
    ChartSearchItem,
    ChartSearchResponse,
    ChartSeriesItem,
    ChartSeriesPoint,
    ChartSeriesResponse,
)

client = TestClient(app)


def test_chart_search_endpoint(monkeypatch):
    payload = ChartSearchResponse(
        items=[
                ChartSearchItem(
                    asset_type="equities",
                    identifier="AAPL",
                    symbol="AAPL",
                    label="[EQUITIES] Apple Inc. | AAPL",
                    source="alpaca",
                    delay_minutes=15,
                    maturity_date=None,
                )
            ]
        )
    monkeypatch.setattr(chart_routes, "chart_search", lambda **kwargs: payload)
    response = client.get("/api/v1/chart/search", params={"q": "aapl", "kind": "stocks", "limit": "10"})
    assert response.status_code == 200
    body = response.json()
    assert body["items"][0]["identifier"] == "AAPL"
    assert "maturity_date" in body["items"][0]


def test_chart_series_endpoint(monkeypatch):
    payload = ChartSeriesResponse(
        series=[
            ChartSeriesItem(
                instrument=ChartInstrumentRequest(asset_type="equities", identifier="AAPL"),
                source="alpaca",
                feed_used="delayed_sip",
                delayed_minutes=15,
                status="ok",
                points=[ChartSeriesPoint(ts="2026-02-20T15:30:00Z", value=212.5)],
            )
        ]
    )
    monkeypatch.setattr(chart_routes, "chart_series", lambda request: payload)
    response = client.post(
        "/api/v1/chart/series",
        json={
            "instruments": [{"asset_type": "equities", "identifier": "AAPL"}],
            "metric": "price",
            "range": "1M",
            "interval": "15Min",
            "feed": "delayed_sip",
        },
    )
    assert response.status_code == 200
    assert response.json()["series"][0]["source"] == "alpaca"


def test_chart_series_endpoint_with_explicit_window(monkeypatch):
    payload = ChartSeriesResponse(
        series=[
            ChartSeriesItem(
                instrument=ChartInstrumentRequest(asset_type="equities", identifier="AAPL"),
                source="alpaca",
                feed_used="delayed_sip",
                delayed_minutes=15,
                status="ok",
                points=[ChartSeriesPoint(ts="2026-02-20T15:30:00Z", value=212.5)],
            )
        ]
    )
    monkeypatch.setattr(chart_routes, "chart_series", lambda request: payload)
    response = client.post(
        "/api/v1/chart/series",
        json={
            "instruments": [{"asset_type": "equities", "identifier": "AAPL"}],
            "metric": "price",
            "range": "3Y",
            "interval": "1D",
            "feed": "delayed_sip",
            "from_ts": "2025-01-01T00:00:00Z",
            "to_ts": "2026-01-01T00:00:00Z",
        },
    )
    assert response.status_code == 200
    assert response.json()["series"][0]["source"] == "alpaca"


def test_chart_series_endpoint_invalid_window():
    response = client.post(
        "/api/v1/chart/series",
        json={
            "instruments": [{"asset_type": "equities", "identifier": "AAPL"}],
            "metric": "price",
            "range": "3Y",
            "interval": "1D",
            "feed": "delayed_sip",
            "from_ts": "2026-01-01T00:00:00Z",
            "to_ts": "2025-01-01T00:00:00Z",
        },
    )
    assert response.status_code == 422


def test_chart_series_endpoint_yield_validation(monkeypatch):
    def _raise(_payload):
        raise ValueError("metric=yield e permitido apenas quando asset_type=fixed_income.")

    monkeypatch.setattr(chart_routes, "chart_series", _raise)
    response = client.post(
        "/api/v1/chart/series",
        json={
            "instruments": [{"asset_type": "equities", "identifier": "AAPL"}],
            "metric": "yield",
            "range": "1M",
            "interval": "1D",
            "feed": "delayed_sip",
        },
    )
    assert response.status_code == 422


def test_chart_search_endpoint_accepts_other_baha(monkeypatch):
    payload = ChartSearchResponse(
        items=[
            ChartSearchItem(
                asset_type="other",
                identifier="tts-60708777",
                symbol="DXY",
                label="[BAHA INDEX] Dollar Index Spot | DXY",
                source="baha",
                provider_type="Index",
            )
        ]
    )
    monkeypatch.setattr(chart_routes, "chart_search", lambda **kwargs: payload)
    response = client.get("/api/v1/chart/search", params={"q": "dxy", "kind": "all", "limit": "10"})
    assert response.status_code == 200
    body = response.json()
    assert body["items"][0]["asset_type"] == "other"
    assert body["items"][0]["source"] == "baha"
