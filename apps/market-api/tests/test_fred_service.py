from __future__ import annotations

from app.schemas.contracts import FredSeriesRequest
from app.services import fred_service


def test_fred_search_uses_official_api(monkeypatch):
    monkeypatch.setattr(
        fred_service,
        "_fetch_official_search",
        lambda query, limit: [
            fred_service.FredSearchItem(
                series_id="GDP",
                title="Gross Domestic Product",
                label="Gross Domestic Product | GDP | Quarterly | Billions of Dollars",
                frequency="Quarterly",
                units="Billions of Dollars",
            )
        ],
    )
    out = fred_service.fred_search(query="gdp", limit=5)
    assert out.items
    assert out.items[0].series_id == "GDP"


def test_fred_search_is_not_cached(monkeypatch):
    calls = []
    def fetch(query, limit):
        calls.append((query, limit))
        return []
    monkeypatch.setattr(fred_service, "_fetch_official_search", fetch)
    fred_service.fred_search(query="demo", limit=5)
    fred_service.fred_search(query="demo", limit=5)
    assert len(calls) == 2


def test_fred_series_returns_error_when_key_missing(monkeypatch):
    monkeypatch.setattr(fred_service, "FRED_API_KEY", "")
    payload = FredSeriesRequest(series_ids=["UNRATE"], units="lin", frequency="native", aggregation_method="avg")
    out = fred_service.fred_series(payload)
    assert out.series[0].status == "error"
    assert "FRED_API_KEY" in (out.series[0].message or "")


def test_fred_series_request_validates_max_series():
    try:
        FredSeriesRequest(series_ids=["A", "B", "C", "D", "E"], units="lin", frequency="native", aggregation_method="avg")
    except Exception as exc:
        assert "at most 4 items" in str(exc).lower()
    else:  # pragma: no cover
        raise AssertionError("validation should fail")


def test_fred_series_converts_dot_to_null(monkeypatch):
    monkeypatch.setattr(fred_service, "FRED_API_KEY", "test-key")
    monkeypatch.setattr(
        fred_service,
        "_fetch_series_metadata",
        lambda series_id: {
            "id": series_id,
            "title": "Unemployment Rate",
            "units": "Percent",
            "frequency": "Monthly",
            "seasonal_adjustment": "Seasonally Adjusted",
            "observation_start": "1948-01-01",
            "observation_end": "2026-02-01",
        },
    )
    monkeypatch.setattr(
        fred_service,
        "_fetch_series_observations",
        lambda series_id, request: [
            fred_service.FredSeriesPoint(ts="2026-01-01", value=None),
            fred_service.FredSeriesPoint(ts="2026-02-01", value=4.1),
        ],
    )
    payload = FredSeriesRequest(series_ids=["UNRATE"], units="lin", frequency="native", aggregation_method="avg")
    out = fred_service.fred_series(payload)
    assert out.series[0].points[0].value is None
    assert out.series[0].status == "ok"


def test_fred_series_returns_partial_failures(monkeypatch):
    monkeypatch.setattr(fred_service, "FRED_API_KEY", "test-key")

    def fake_load(series_id: str, request: FredSeriesRequest):
        del request
        if series_id == "FAIL":
            return fred_service._series_error_item(series_id, "forced")
        return fred_service.FredSeriesItem(
            series_id=series_id,
            title="Gross Domestic Product",
            units="Billions of Dollars",
            frequency="Quarterly",
            seasonal_adjustment="Seasonally Adjusted Annual Rate",
            observation_start="1947-01-01",
            observation_end="2026-01-01",
            status="ok",
            points=[fred_service.FredSeriesPoint(ts="2026-01-01", value=10.0)],
        )

    monkeypatch.setattr(fred_service, "_load_series_item", fake_load)
    payload = FredSeriesRequest(series_ids=["GDP", "FAIL"], units="lin", frequency="native", aggregation_method="avg")
    out = fred_service.fred_series(payload)
    assert out.series[0].status == "ok"
    assert out.series[1].status == "error"


def test_fred_series_content_is_not_cached(monkeypatch):
    monkeypatch.setattr(fred_service, "FRED_API_KEY", "test-key")
    metadata_calls, observation_calls = [], []
    def meta(series_id):
        metadata_calls.append(series_id)
        return {"title": "Demo series"}
    def obs(series_id, request):
        observation_calls.append(series_id)
        return [fred_service.FredSeriesPoint(ts="2025-01-01", value=1.23)]
    monkeypatch.setattr(fred_service, "_fetch_series_metadata", meta)
    monkeypatch.setattr(fred_service, "_fetch_series_observations", obs)
    payload = FredSeriesRequest(series_ids=["DEMO"], units="lin", frequency="native", aggregation_method="avg")
    assert fred_service.fred_series(payload).series[0].status == "ok"
    assert fred_service.fred_series(payload).series[0].status == "ok"
    assert metadata_calls == ["DEMO", "DEMO"]
    assert observation_calls == ["DEMO", "DEMO"]
