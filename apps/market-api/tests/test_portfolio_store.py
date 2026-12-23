from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from app.schemas.contracts import PortfolioSaveRequest
from app.services import portfolio_store


def _sample_payload(name: str) -> PortfolioSaveRequest:
    return PortfolioSaveRequest(
        name=name,
        assets=[{"identifier": "AAPL", "weight": 1.0}],
        start_date=date(2024, 1, 1),
        initial_value=10000,
        rebalance_monthly=True,
    )


def test_delete_portfolio_is_case_insensitive(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(portfolio_store, "STORE_PATH", tmp_path / "portfolios.json")

    portfolio_store.save_portfolio(_sample_payload("Carteira XP"))
    removed = portfolio_store.delete_portfolio("carteira xp")

    assert removed is True
    assert portfolio_store.get_portfolio("Carteira XP") is None


def test_save_portfolio_writes_valid_json_atomically(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(portfolio_store, "STORE_PATH", tmp_path / "portfolios.json")

    portfolio_store.save_portfolio(_sample_payload("Teste"))

    raw = (tmp_path / "portfolios.json").read_text(encoding="utf-8")
    parsed = json.loads(raw)
    assert "Teste" in parsed
    assert parsed["Teste"]["name"] == "Teste"
