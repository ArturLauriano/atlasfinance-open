from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.schemas.contracts import ChartInstrumentRequest, ChartSeriesRequest, FixedIncomeBondSearchItem
from app.services import chart_service


def test_range_delta_supports_3y():
    assert chart_service._range_delta("3Y") == timedelta(days=365 * 3)


def test_cache_key_changes_with_explicit_window():
    request_a = ChartSeriesRequest(
        instruments=[ChartInstrumentRequest(asset_type="equities", identifier="AAPL")],
        metric="price",
        range="3Y",
        interval="1D",
        feed="delayed_sip",
        from_ts=datetime(2024, 1, 1, tzinfo=timezone.utc),
        to_ts=datetime(2025, 1, 1, tzinfo=timezone.utc),
    )
    request_b = ChartSeriesRequest(
        instruments=[ChartInstrumentRequest(asset_type="equities", identifier="AAPL")],
        metric="price",
        range="3Y",
        interval="1D",
        feed="delayed_sip",
        from_ts=datetime(2023, 1, 1, tzinfo=timezone.utc),
        to_ts=datetime(2024, 1, 1, tzinfo=timezone.utc),
    )
    instrument = ChartInstrumentRequest(asset_type="equities", identifier="AAPL")
    key_a = chart_service._cache_key(request_a, instrument, "1D")
    key_b = chart_service._cache_key(request_b, instrument, "1D")
    assert key_a != key_b


def test_cache_key_changes_with_source_hint():
    request = ChartSeriesRequest(
        instruments=[ChartInstrumentRequest(asset_type="equities", identifier="AAPL")],
        metric="price",
        range="3Y",
        interval="1D",
        feed="delayed_sip",
        from_ts=datetime(2024, 1, 1, tzinfo=timezone.utc),
        to_ts=datetime(2025, 1, 1, tzinfo=timezone.utc),
    )
    key_a = chart_service._cache_key(
        request,
        ChartInstrumentRequest(asset_type="equities", identifier="AAPL", source_hint="alpaca"),
        "1D",
    )
    key_b = chart_service._cache_key(
        request,
        ChartInstrumentRequest(asset_type="equities", identifier="AAPL", source_hint="baha"),
        "1D",
    )
    assert key_a != key_b


def test_resolve_time_window_respects_explicit_range_and_caps_interval(monkeypatch):
    fixed_now = datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(chart_service, "_utc_now", lambda: fixed_now)
    request = ChartSeriesRequest(
        instruments=[ChartInstrumentRequest(asset_type="equities", identifier="AAPL")],
        metric="price",
        range="3Y",
        interval="15Min",
        feed="delayed_sip",
        from_ts=datetime(2024, 1, 1, tzinfo=timezone.utc),
        to_ts=datetime(2026, 2, 21, 11, 0, 0, tzinfo=timezone.utc),
    )
    start, end = chart_service._resolve_time_window(request, interval="15Min", delay_minutes=0)
    assert end == datetime(2026, 2, 21, 11, 0, 0, tzinfo=timezone.utc)
    assert end - start == timedelta(days=45)


def test_series_cache_ttl_recent_vs_historical(monkeypatch):
    fixed_now = datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(chart_service, "_utc_now", lambda: fixed_now)
    instrument = ChartInstrumentRequest(asset_type="equities", identifier="AAPL")
    recent_request = ChartSeriesRequest(
        instruments=[instrument],
        metric="price",
        range="1Y",
        interval="1D",
        feed="delayed_sip",
        from_ts=datetime(2026, 2, 20, 0, 0, 0, tzinfo=timezone.utc),
        to_ts=datetime(2026, 2, 21, 11, 0, 0, tzinfo=timezone.utc),
    )
    historical_request = ChartSeriesRequest(
        instruments=[instrument],
        metric="price",
        range="1Y",
        interval="1D",
        feed="delayed_sip",
        from_ts=datetime(2025, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
        to_ts=datetime(2025, 6, 1, 0, 0, 0, tzinfo=timezone.utc),
    )
    assert (
        chart_service._series_cache_ttl_seconds(recent_request, interval="1D", instrument=instrument)
        == chart_service.SERIES_CACHE_TTL_RECENT_SECONDS
    )
    assert (
        chart_service._series_cache_ttl_seconds(historical_request, interval="1D", instrument=instrument)
        == chart_service.SERIES_CACHE_TTL_HISTORICAL_SECONDS
    )


def test_series_inflight_acquire_release():
    waiting_a, event_a = chart_service._series_inflight_acquire("k")
    waiting_b, event_b = chart_service._series_inflight_acquire("k")
    assert waiting_a is False
    assert waiting_b is True
    assert event_a is event_b
    chart_service._series_inflight_release("k")
    waiting_c, _event_c = chart_service._series_inflight_acquire("k")
    assert waiting_c is False
    chart_service._series_inflight_release("k")


def test_finra_search_includes_maturity_in_label(monkeypatch):
    monkeypatch.setattr(
        chart_service,
        "search_fixed_income_bonds",
        lambda **kwargs: [
            FixedIncomeBondSearchItem(
                cusip="023135CQ7",
                issue_symbol_identifier="AMZN5508429",
                issuer_name="AMAZON COM INC",
                bond_type="CA",
                maturity_date="2029-12-01",
            )
        ],
    )
    provider = chart_service.FinraBondProvider()
    out = provider.search(query="amzn", kind="fixed-income", limit=10)
    assert out
    assert out[0].maturity_date == "2029-12-01"
    assert "maturity 2029-12-01" in out[0].label
