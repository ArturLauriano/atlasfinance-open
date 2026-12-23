from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.schemas.contracts import ChartInstrumentRequest, ChartSearchItem, ChartSeriesItem, ChartSeriesPoint, ChartSeriesRequest
from app.services import chart_service


class _FakeProvider:
    def __init__(self, item: ChartSeriesItem, *, raise_exc: bool = False):
        self.item = item
        self.raise_exc = raise_exc
        self.calls = 0

    def search(self, *, query: str, kind: str, limit: int):  # pragma: no cover
        del query, kind, limit
        return []

    def get_series(self, *, instrument: ChartInstrumentRequest, request: ChartSeriesRequest, interval: str):
        del instrument, request, interval
        self.calls += 1
        if self.raise_exc:
            raise RuntimeError("forced")
        return self.item.model_copy(deep=True)


def _series_item(asset_type: str, identifier: str, source: str, *, with_points: bool, status: str = "ok"):
    points = [ChartSeriesPoint(ts=datetime(2026, 2, 20, tzinfo=timezone.utc), value=100.0)] if with_points else []
    return ChartSeriesItem(
        instrument=ChartInstrumentRequest(asset_type=asset_type, identifier=identifier),
        source=source,  # type: ignore[arg-type]
        status=status,  # type: ignore[arg-type]
        points=points,
    )


def _equity_request(identifier: str = "AAPL", source_hint: str | None = None):
    instrument = ChartInstrumentRequest(asset_type="equities", identifier=identifier, source_hint=source_hint)  # type: ignore[arg-type]
    return instrument, ChartSeriesRequest(
        instruments=[instrument],
        metric="price",
        range="1M",
        interval="1D",
        feed="delayed_sip",
    )


def test_equity_fallback_uses_alpaca_first_when_success():
    alpaca = _FakeProvider(_series_item("equities", "AAPL", "alpaca", with_points=True))
    ft = _FakeProvider(_series_item("equities", "AAPL", "ft", with_points=True))
    baha = _FakeProvider(_series_item("equities", "AAPL", "baha", with_points=True))
    provider = chart_service.EquityEtfFallbackProvider(alpaca=alpaca, ft=ft, baha=baha)

    instrument, request = _equity_request("AAPL")
    out = provider.get_series(instrument=instrument, request=request, interval="1D")
    assert out.source == "alpaca"
    assert alpaca.calls == 1
    assert ft.calls == 0
    assert baha.calls == 0


def test_equity_fallback_uses_ft_when_alpaca_has_no_points():
    alpaca = _FakeProvider(_series_item("equities", "AAPL", "alpaca", with_points=False, status="error"))
    ft = _FakeProvider(_series_item("equities", "AAPL", "ft", with_points=True))
    baha = _FakeProvider(_series_item("equities", "AAPL", "baha", with_points=True))
    provider = chart_service.EquityEtfFallbackProvider(alpaca=alpaca, ft=ft, baha=baha)

    instrument, request = _equity_request("AAPL")
    out = provider.get_series(instrument=instrument, request=request, interval="1D")
    assert out.source == "ft"
    assert out.status == "fallback"
    assert alpaca.calls == 1
    assert ft.calls == 1
    assert baha.calls == 0


def test_equity_fallback_uses_baha_when_alpaca_and_ft_fail():
    alpaca = _FakeProvider(_series_item("equities", "AAPL", "alpaca", with_points=False, status="error"))
    ft = _FakeProvider(_series_item("equities", "AAPL", "ft", with_points=False, status="error"))
    baha = _FakeProvider(_series_item("equities", "AAPL", "baha", with_points=True))
    provider = chart_service.EquityEtfFallbackProvider(alpaca=alpaca, ft=ft, baha=baha)

    instrument, request = _equity_request("AAPL")
    out = provider.get_series(instrument=instrument, request=request, interval="1D")
    assert out.source == "baha"
    assert out.status == "fallback"
    assert alpaca.calls == 1
    assert ft.calls == 1
    assert baha.calls == 1


def test_equity_fallback_prefers_baha_when_source_hint_is_baha():
    alpaca = _FakeProvider(_series_item("equities", "AAPL", "alpaca", with_points=True))
    ft = _FakeProvider(_series_item("equities", "AAPL", "ft", with_points=True))
    baha = _FakeProvider(_series_item("equities", "AAPL", "baha", with_points=True))
    provider = chart_service.EquityEtfFallbackProvider(alpaca=alpaca, ft=ft, baha=baha)

    instrument, request = _equity_request("AAPL", source_hint="baha")
    out = provider.get_series(instrument=instrument, request=request, interval="1D")
    assert out.source == "baha"
    assert baha.calls == 1
    assert alpaca.calls == 0
    assert ft.calls == 0


def test_chart_series_routes_funds_to_fund_provider(monkeypatch):
    chart_service._SERIES_CACHE.clear()
    fund_provider = _FakeProvider(_series_item("funds", "FUND1", "ft", with_points=True))
    other_provider = _FakeProvider(_series_item("other", "tts-1", "baha", with_points=True))
    monkeypatch.setattr(chart_service._REGISTRY, "funds", fund_provider)
    monkeypatch.setattr(chart_service._REGISTRY, "other", other_provider)

    payload = ChartSeriesRequest(
        instruments=[ChartInstrumentRequest(asset_type="funds", identifier="FUND1")],
        metric="price",
        range="1M",
        interval="1D",
        feed="delayed_sip",
    )
    out = chart_service.chart_series(payload)
    assert out.series[0].source == "ft"
    assert fund_provider.calls == 1
    assert other_provider.calls == 0


def test_chart_series_routes_fixed_income_to_finra(monkeypatch):
    chart_service._SERIES_CACHE.clear()
    finra_provider = _FakeProvider(_series_item("fixed_income", "CUSIP1", "finra", with_points=True))
    monkeypatch.setattr(chart_service._REGISTRY, "fixed_income", finra_provider)

    payload = ChartSeriesRequest(
        instruments=[ChartInstrumentRequest(asset_type="fixed_income", identifier="CUSIP1", bond_type="CA")],
        metric="price",
        range="1M",
        interval="1D",
        feed="delayed_sip",
    )
    out = chart_service.chart_series(payload)
    assert out.series[0].source == "finra"
    assert finra_provider.calls == 1


def test_chart_series_routes_other_to_baha(monkeypatch):
    chart_service._SERIES_CACHE.clear()
    baha_provider = _FakeProvider(_series_item("other", "tts-100", "baha", with_points=True))
    monkeypatch.setattr(chart_service._REGISTRY, "other", baha_provider)

    payload = ChartSeriesRequest(
        instruments=[ChartInstrumentRequest(asset_type="other", identifier="tts-100", source_hint="baha")],  # type: ignore[arg-type]
        metric="price",
        range="1M",
        interval="1D",
        feed="delayed_sip",
    )
    out = chart_service.chart_series(payload)
    assert out.series[0].source == "baha"
    assert baha_provider.calls == 1


def test_finra_search_skips_missing_maturity(monkeypatch):
    monkeypatch.setattr(
        chart_service,
        "search_fixed_income_bonds",
        lambda **kwargs: [
            type("Bond", (), {"cusip": "111111AA1", "issue_symbol_identifier": "BOND1", "issuer_name": "Issuer1", "bond_type": "CA", "maturity_date": None})(),
            type("Bond", (), {"cusip": "111111AA2", "issue_symbol_identifier": "BOND2", "issuer_name": "Issuer2", "bond_type": "CA", "maturity_date": "2030-01-01"})(),
        ],
    )
    provider = chart_service.FinraBondProvider()
    out = provider.search(query="bond", kind="fixed-income", limit=10)
    assert len(out) == 1
    assert out[0].identifier == "111111AA2"


def test_chart_search_promotes_baha_future_name_matches(monkeypatch):
    monkeypatch.setattr(
        chart_service,
        "_run_parallel_search_jobs",
        lambda jobs: {
            "alpaca": [
                ChartSearchItem(
                    asset_type="equities",
                    identifier="WTI",
                    symbol="WTI",
                    label="[EQUITIES] W&T Offshore, Inc. | WTI",
                    source="alpaca",
                    delay_minutes=15,
                ),
                ChartSearchItem(
                    asset_type="equities",
                    identifier="WTID",
                    symbol="WTID",
                    label="[EQUITIES] MicroSectors Energy -3x Inverse Leveraged ETNs | WTID",
                    source="alpaca",
                    delay_minutes=15,
                ),
                ChartSearchItem(
                    asset_type="equities",
                    identifier="WTIU",
                    symbol="WTIU",
                    label="[EQUITIES] MicroSectors Energy 3x Leveraged ETNs | WTIU",
                    source="alpaca",
                    delay_minutes=15,
                ),
                ChartSearchItem(
                    asset_type="equities",
                    identifier="WTIB",
                    symbol="WTIB",
                    label="[EQUITIES] USCF Oil Plus Bitcoin Strategy Fund | WTIB",
                    source="alpaca",
                    delay_minutes=15,
                ),
            ],
            "ft_equity": [
                ChartSearchItem(
                    asset_type="equities",
                    identifier="WTI:NYQ",
                    symbol="WTI:NYQ",
                    label="[EQ] W&T Offshore Inc | WTI:NYQ",
                    source="ft",
                )
            ],
            "baha_eq": [],
            "funds": [],
            "fixed_income": [],
            "baha_other": [
                ChartSearchItem(
                    asset_type="other",
                    identifier="tts-133890835",
                    symbol="CL",
                    label="[BAHA FUTURE CONTRACT] WTI (F CL 5/26) | CL",
                    source="baha",
                    provider_type="Future Contract",
                )
            ],
        },
    )

    out = chart_service.chart_search(query="WTI", kind="all", limit=5)

    assert out.items[0].identifier == "WTI"
    assert out.items[1].identifier == "tts-133890835"


def test_chart_series_builds_month_end_and_partial_current_period_returns(monkeypatch):
    chart_service._SERIES_CACHE.clear()
    provider = _FakeProvider(
        ChartSeriesItem(
            instrument=ChartInstrumentRequest(asset_type="equities", identifier="IVV"),
            source="alpaca",
            points=[
                ChartSeriesPoint(ts=datetime(2025, 12, 31, tzinfo=timezone.utc), value=100.0, close=100.0),
                ChartSeriesPoint(ts=datetime(2026, 1, 31, tzinfo=timezone.utc), value=110.0, close=110.0),
                ChartSeriesPoint(ts=datetime(2026, 2, 28, tzinfo=timezone.utc), value=99.0, close=99.0),
                ChartSeriesPoint(ts=datetime(2026, 3, 15, tzinfo=timezone.utc), value=103.0, close=103.0),
            ],
        )
    )
    monkeypatch.setattr(chart_service._REGISTRY, "equities", provider)

    payload = ChartSeriesRequest(
        instruments=[ChartInstrumentRequest(asset_type="equities", identifier="IVV")],
        metric="price",
        range="1Y",
        interval="1D",
        feed="delayed_sip",
    )

    out = chart_service.chart_series(payload)
    row = out.series[0]

    monthly = {(item.year, item.month): item.value for item in row.monthly_returns}
    annual = {item.year: item.value for item in row.annual_returns}

    assert monthly[(2025, "Dec")] is None
    assert monthly[(2026, "Jan")] == pytest.approx(0.10)
    assert monthly[(2026, "Feb")] == pytest.approx(-0.10)
    assert monthly[(2026, "Mar")] == pytest.approx((103.0 / 99.0) - 1)
    assert annual[2025] is None
    assert annual[2026] == pytest.approx(0.03)
