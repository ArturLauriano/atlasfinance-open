from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.schemas.contracts import AssetClassResponse, AssetSuggestion
from app.services.asset_search_service import fetch_asset_class, search_asset_suggestions

router = APIRouter(tags=["assets"])


@router.get("/assets/search", response_model=list[AssetSuggestion])
def assets_search(
    q: str = Query(min_length=1),
    kind: str = Query(default="all"),
    limit: int = Query(default=12, ge=1, le=30),
) -> list[AssetSuggestion]:
    try:
        return search_asset_suggestions(query=q, kind=kind, limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/assets/classify", response_model=AssetClassResponse)
def assets_classify(identifier: str = Query(min_length=1)) -> AssetClassResponse:
    try:
        return AssetClassResponse(identifier=identifier, category=fetch_asset_class(identifier))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
