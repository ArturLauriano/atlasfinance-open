from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.contracts import PortfolioRenameRequest, PortfolioSaveRequest, PortfolioSummary
from app.services.portfolio_store import (
    delete_portfolio,
    get_portfolio,
    list_portfolios,
    rename_portfolio,
    save_portfolio,
)

router = APIRouter(tags=["portfolios"])


@router.get("/portfolios", response_model=list[PortfolioSummary])
def portfolios_list() -> list[PortfolioSummary]:
    return list_portfolios()


@router.get("/portfolios/{name}", response_model=PortfolioSaveRequest)
def portfolios_get(name: str) -> PortfolioSaveRequest:
    payload = get_portfolio(name)
    if not payload:
        raise HTTPException(status_code=404, detail="Carteira não encontrada.")
    return PortfolioSaveRequest(
        name=payload.get("name", name),
        assets=payload.get("assets", []),
        start_date=payload.get("start_date"),
        initial_value=payload.get("initial_value", 10000.0),
        rebalance_monthly=payload.get("rebalance_monthly", True),
    )


@router.post("/portfolios")
def portfolios_save(payload: PortfolioSaveRequest) -> dict[str, bool]:
    try:
        save_portfolio(payload)
        return {"ok": True}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/portfolios/{name}")
def portfolios_rename(name: str, payload: PortfolioRenameRequest) -> dict[str, bool]:
    try:
        rename_portfolio(name, payload.new_name)
        return {"ok": True}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Carteira não encontrada.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="Nome de carteira já existe.") from exc


@router.delete("/portfolios/{name}")
def portfolios_delete(name: str) -> dict[str, bool]:
    removed = delete_portfolio(name)
    if not removed:
        raise HTTPException(status_code=404, detail="Carteira não encontrada.")
    return {"ok": True}
