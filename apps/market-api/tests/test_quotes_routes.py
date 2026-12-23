from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.v1.routes import quotes as quotes_routes
from app.main import app
from app.schemas.contracts import (
    BondCurveSeries,
    BondCurvesResponse,
    BondYieldTableResponse,
    BondYieldTableRow,
    CommoditiesResponse,
    CommodityRow,
    CommoditySection,
    MarketMoverRow,
    MarketMoverSetOption,
    MarketMoverTable,
    MarketMoversResponse,
)

client = TestClient(app)


def test_quotes_commodities_endpoint(monkeypatch):
    payload = CommoditiesResponse(
        as_of="As of now",
        sections=[
            CommoditySection(
                id="energy",
                title="Energy",
                rows=[
                    CommodityRow(
                        commodity="Brent Crude Oil",
                        last="71.84 USD",
                        change="+0.18",
                        change_pct="+0.25%",
                        direction="pos",
                    )
                ],
            )
        ],
    )
    monkeypatch.setattr(quotes_routes, "get_commodities_snapshot", lambda: payload)
    response = client.get("/api/v1/quotes/commodities")
    assert response.status_code == 200
    body = response.json()
    assert body["sections"][0]["title"] == "Energy"


def test_quotes_market_movers_endpoints(monkeypatch):
    monkeypatch.setattr(
        quotes_routes,
        "get_market_mover_sets",
        lambda: [MarketMoverSetOption(value="SP500", label="United States")],
    )
    movers_payload = MarketMoversResponse(
        ranking_set="SP500",
        ranking_set_label="United States",
        tables=[
            MarketMoverTable(
                ranking_type="percentgainers",
                title="Gainers",
                rows=[
                    MarketMoverRow(
                        name="Omnicom Group Inc",
                        symbol="OMC:NYQ",
                        last="80.94 USD",
                        change="+10.78",
                        change_pct="+15.36%",
                        direction="pos",
                    )
                ],
            ),
            MarketMoverTable(ranking_type="percentlosers", title="Losers", rows=[]),
            MarketMoverTable(ranking_type="highestvolume", title="Movers", rows=[]),
        ],
    )
    monkeypatch.setattr(quotes_routes, "get_market_movers_bundle", lambda ranking_set: movers_payload)

    sets_response = client.get("/api/v1/quotes/market-movers/sets")
    assert sets_response.status_code == 200
    assert sets_response.json()[0]["value"] == "SP500"

    movers_response = client.get("/api/v1/quotes/market-movers", params={"ranking_set": "SP500"})
    assert movers_response.status_code == 200
    data = movers_response.json()
    assert data["ranking_set"] == "SP500"
    assert len(data["tables"]) == 3


def test_quotes_bonds_endpoints(monkeypatch):
    curves_payload = BondCurvesResponse(
        regions=[
            BondCurveSeries(
                region_code="US",
                region_label="United States",
                categories=["1M", "3M", "10Y"],
                latest=[3.67, 3.68, 4.07],
                one_week=[3.70, 3.69, 4.14],
                one_month=[3.66, 3.64, 4.27],
            ),
            BondCurveSeries(
                region_code="UK",
                region_label="United Kingdom",
                categories=["1M", "3M", "10Y"],
                latest=[3.78, 3.69, 4.37],
                one_week=[3.84, 3.77, 4.50],
                one_month=[3.86, 3.88, 4.46],
            ),
        ]
    )
    table_payload = BondYieldTableResponse(
        region_code="US",
        region_label="United States",
        rows=[
            BondYieldTableRow(
                maturity="1 Month",
                current="3.68%",
                today_change="0.00",
                one_week_ago="3.85%",
                one_month_ago="3.86%",
            )
        ],
    )
    monkeypatch.setattr(quotes_routes, "get_bond_curves", lambda regions: curves_payload)
    monkeypatch.setattr(quotes_routes, "get_bond_yield_table", lambda region: table_payload)

    curves_response = client.get(
        "/api/v1/quotes/bonds/curves",
        params=[("regions", "US"), ("regions", "UK")],
    )
    assert curves_response.status_code == 200
    curves_json = curves_response.json()
    assert len(curves_json["regions"]) == 2

    table_response = client.get("/api/v1/quotes/bonds/table", params={"region": "US"})
    assert table_response.status_code == 200
    assert table_response.json()["rows"][0]["maturity"] == "1 Month"


def test_quotes_cache_clear_endpoints(monkeypatch):
    called: list[str] = []
    monkeypatch.setattr(quotes_routes, "clear_quotes_cache", lambda: called.append("ok"))

    r1 = client.post("/api/v1/quotes/indices/cache/clear")
    r2 = client.post("/api/v1/quotes/cache/clear")
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert len(called) == 2
