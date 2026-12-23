from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.v1.routes import fixed_income as fixed_income_routes
from app.main import app
from app.schemas.contracts import (
    FixedIncomeBondDetailResponse,
    FixedIncomeBondHistoryPoint,
    FixedIncomeBondHistoryResponse,
    FixedIncomeBondRow,
    FixedIncomeBondSearchItem,
    FixedIncomeBondsResponse,
    FixedIncomeIssuerSuggestResponse,
    FixedIncomeIssuerSuggestion,
)

client = TestClient(app)


def _sample_bond_row() -> FixedIncomeBondRow:
    return FixedIncomeBondRow(
        bond_type="CA",
        cusip="023135CQ7",
        issue_symbol_identifier="AMZN5508429",
        issuer_name="AMAZON COM INC",
        coupon_rate=4.65,
        maturity_date="2029-12-01",
        last_sale_price=102.63,
        last_sale_yield=3.86,
        last_trade_date="2026-02-19",
    )


def test_fixed_income_bonds_endpoint(monkeypatch):
    payload = FixedIncomeBondsResponse(
        bond_type="CA",
        page=1,
        page_size=50,
        total=1,
        has_next=False,
        source="public",
        rows=[_sample_bond_row()],
    )
    monkeypatch.setattr(fixed_income_routes, "get_fixed_income_bonds", lambda **kwargs: payload)
    response = client.get(
        "/api/v1/fixed-income/bonds",
        params={"bond_type": "CA", "issuer_name": "AMAZON", "issuer_exact": "true"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["rows"][0]["issuer_name"] == "AMAZON COM INC"


def test_fixed_income_bonds_endpoint_parses_multi_issuer_and_flags(monkeypatch):
    captured: dict[str, object] = {}
    payload = FixedIncomeBondsResponse(
        bond_type="CA",
        page=1,
        page_size=50,
        total=0,
        has_next=False,
        source="public",
        rows=[],
    )

    def _fake_get_bonds(**kwargs):
        captured.update(kwargs)
        return payload

    monkeypatch.setattr(fixed_income_routes, "get_fixed_income_bonds", _fake_get_bonds)

    response = client.get(
        "/api/v1/fixed-income/bonds",
        params=[
            ("bond_type", "CA"),
            ("issuer_names", "AMAZON COM INC"),
            ("issuer_names", "APPLE INC"),
            ("not_matured_only", "true"),
            ("exclude_empty_price", "true"),
            ("exclude_empty_yield", "true"),
        ],
    )
    assert response.status_code == 200
    assert captured["issuer_names"] == ["AMAZON COM INC", "APPLE INC"]
    assert captured["not_matured_only"] is True
    assert captured["exclude_empty_price"] is True
    assert captured["exclude_empty_yield"] is True


def test_fixed_income_issuer_suggest_endpoint(monkeypatch):
    payload = FixedIncomeIssuerSuggestResponse(
        source="public",
        items=[
            FixedIncomeIssuerSuggestion(
                issuer_name="AMAZON COM INC",
                bond_type="CA",
                match_type="prefix",
                sample_count=12,
            )
        ],
    )
    monkeypatch.setattr(fixed_income_routes, "suggest_issuers", lambda **kwargs: payload)

    response = client.get("/api/v1/fixed-income/issuers/suggest", params={"q": "amaz"})
    assert response.status_code == 200
    assert response.json()["items"][0]["issuer_name"] == "AMAZON COM INC"


def test_fixed_income_issuer_suggest_validates_query():
    response = client.get("/api/v1/fixed-income/issuers/suggest", params={"q": "a"})
    assert response.status_code == 422


def test_fixed_income_bond_search_endpoint(monkeypatch):
    payload = [
        FixedIncomeBondSearchItem(
            cusip="023135CQ7",
            issue_symbol_identifier="AMZN5508429",
            issuer_name="AMAZON COM INC",
            bond_type="CA",
        )
    ]
    monkeypatch.setattr(fixed_income_routes, "search_fixed_income_bonds", lambda **kwargs: payload)
    response = client.get("/api/v1/fixed-income/bonds/search", params={"q": "amaz"})
    assert response.status_code == 200
    assert response.json()[0]["issue_symbol_identifier"] == "AMZN5508429"


def test_fixed_income_bond_detail_not_found(monkeypatch):
    def _raise_not_found(**kwargs):
        raise KeyError("bond_not_found")

    monkeypatch.setattr(fixed_income_routes, "get_fixed_income_bond_detail", _raise_not_found)
    response = client.get("/api/v1/fixed-income/bonds/CA/UNKNOWN")
    assert response.status_code == 404


def test_fixed_income_bond_detail_endpoint(monkeypatch):
    payload = FixedIncomeBondDetailResponse(
        bond_type="CA",
        identifier="023135CQ7",
        source="public",
        bond=_sample_bond_row(),
    )
    monkeypatch.setattr(fixed_income_routes, "get_fixed_income_bond_detail", lambda **kwargs: payload)
    response = client.get("/api/v1/fixed-income/bonds/CA/023135CQ7")
    assert response.status_code == 200
    assert response.json()["identifier"] == "023135CQ7"


def test_fixed_income_bond_history_endpoint(monkeypatch):
    payload = FixedIncomeBondHistoryResponse(
        bond_type="CA",
        identifier="023135CQ7",
        source="public",
        rows=[
            FixedIncomeBondHistoryPoint(
                trade_date="2026-02-18",
                last_sale_price=102.64,
                last_sale_yield=3.86,
            )
        ],
    )
    monkeypatch.setattr(fixed_income_routes, "get_fixed_income_bond_history", lambda **kwargs: payload)
    response = client.get("/api/v1/fixed-income/bonds/CA/023135CQ7/history")
    assert response.status_code == 200
    assert response.json()["rows"][0]["trade_date"] == "2026-02-18"
