from __future__ import annotations

import threading
from pathlib import Path

from app.core.config import REPO_ROOT
from app.schemas.contracts import PortfolioSaveRequest, PortfolioSummary
from app.services.portfolio_repository import JsonFilePortfolioRepository, PortfolioRepository

STORE_PATH = REPO_ROOT / ".cache" / "portfolios.json"
_STORE_LOCK = threading.Lock()


def _repository() -> PortfolioRepository:
    # Build the repository from the current STORE_PATH so tests can monkeypatch the path
    # without also patching an internal singleton.
    return JsonFilePortfolioRepository(STORE_PATH, lock=_STORE_LOCK)


def _load_all() -> dict[str, dict]:
    repo = _repository()
    if isinstance(repo, JsonFilePortfolioRepository):
        return repo._load_all()
    return {}


def _save_all(data: dict[str, dict]) -> None:
    repo = _repository()
    if isinstance(repo, JsonFilePortfolioRepository):
        repo._save_all(data)


def list_portfolios() -> list[PortfolioSummary]:
    return _repository().list_portfolios()


def get_portfolio(name: str) -> dict | None:
    return _repository().get_portfolio(name)


def save_portfolio(payload: PortfolioSaveRequest) -> None:
    _repository().save_portfolio(payload)


def rename_portfolio(old_name: str, new_name: str) -> None:
    _repository().rename_portfolio(old_name, new_name)


def delete_portfolio(name: str) -> bool:
    return _repository().delete_portfolio(name)
