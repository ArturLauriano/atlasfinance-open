from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.schemas.contracts import (
    BondCurvesResponse,
    BondYieldTableResponse,
    CommoditiesResponse,
    MarketMoverSetOption,
    MarketMoversResponse,
    QuotesResponse,
)
from app.services.quotes_service import (
    clear_quotes_cache,
    get_bond_curves,
    get_bond_yield_table,
    get_commodities_snapshot,
    get_indices_by_region,
    get_market_mover_sets,
    get_market_movers_bundle,
)

router = APIRouter(tags=["quotes"])


@router.get("/quotes/indices", response_model=QuotesResponse)
def get_quotes_indices(
    region: str = Query(pattern="^(global|americas|europeandafrica|asiapacific)$"),
) -> QuotesResponse:
    try:
        return get_indices_by_region(region)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/quotes/commodities", response_model=CommoditiesResponse)
def get_quotes_commodities() -> CommoditiesResponse:
    try:
        return get_commodities_snapshot()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/quotes/market-movers/sets", response_model=list[MarketMoverSetOption])
def get_quotes_market_mover_sets() -> list[MarketMoverSetOption]:
    try:
        return get_market_mover_sets()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/quotes/market-movers", response_model=MarketMoversResponse)
def get_quotes_market_movers(ranking_set: str = Query(default="SP500", min_length=1)) -> MarketMoversResponse:
    try:
        return get_market_movers_bundle(ranking_set)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/quotes/bonds/curves", response_model=BondCurvesResponse)
def get_quotes_bond_curves(
    regions: list[str] = Query(default=["US"]),
) -> BondCurvesResponse:
    try:
        return get_bond_curves(regions)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/quotes/bonds/table", response_model=BondYieldTableResponse)
def get_quotes_bond_table(region: str = Query(default="US", min_length=1)) -> BondYieldTableResponse:
    try:
        return get_bond_yield_table(region)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/quotes/indices/cache/clear")
def clear_quotes_indices_cache() -> dict[str, str]:
    clear_quotes_cache()
    return {"status": "cleared"}


@router.post("/quotes/cache/clear")
def clear_quotes_all_cache() -> dict[str, str]:
    clear_quotes_cache()
    return {"status": "cleared"}
