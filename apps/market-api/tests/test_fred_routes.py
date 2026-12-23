from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.v1.routes import fred as fred_routes
from app.main import app
from app.schemas.contracts import FredSearchItem, FredSearchResponse, FredSeriesItem, FredSeriesPoint, FredSeriesResponse

client = TestClient(app)


def test_fred_search_endpoint(monkeypatch):
    payload = FredSearchResponse(
        items=[
            FredSearchItem(
                series_id="UNRATE",
                title="Unemployment Rate",
                label="Unemployment Rate | UNRATE | Monthly | Percent",
                frequency="Monthly",
                units="Percent",
                seasonal_adjustment="Seasonally Adjusted",
                observation_start="1948-01-01",
                observation_end="2026-02-01",
            )
        ]
    )
    monkeypatch.setattr(fred_routes, "fred_search", lambda **kwargs: payload)
    response = client.get("/api/v1/fred/search", params={"q": "unemployment", "limit": "8"})
    assert response.status_code == 200
    assert response.json()["items"][0]["series_id"] == "UNRATE"


def test_fred_series_endpoint(monkeypatch):
    payload = FredSeriesResponse(
        series=[
            FredSeriesItem(
                series_id="UNRATE",
                title="Unemployment Rate",
                units="Percent",
                frequency="Monthly",
                seasonal_adjustment="Seasonally Adjusted",
                observation_start="1948-01-01",
                observation_end="2026-02-01",
                last_updated="2026-03-01T07:36:00+00:00",
                notes="desc",
                status="ok",
                points=[FredSeriesPoint(ts="2026-02-01", value=4.1)],
            )
        ]
    )
    monkeypatch.setattr(fred_routes, "fred_series", lambda request: payload)
    response = client.post(
        "/api/v1/fred/series",
        json={
            "series_ids": ["UNRATE"],
            "units": "lin",
            "frequency": "native",
            "aggregation_method": "avg",
        },
    )
    assert response.status_code == 200
    assert response.json()["series"][0]["series_id"] == "UNRATE"


def test_fred_series_endpoint_invalid_window():
    response = client.post(
        "/api/v1/fred/series",
        json={
            "series_ids": ["UNRATE"],
            "observation_start": "2026-03-01",
            "observation_end": "2026-02-01",
            "units": "lin",
            "frequency": "native",
            "aggregation_method": "avg",
        },
    )
    assert response.status_code == 422
