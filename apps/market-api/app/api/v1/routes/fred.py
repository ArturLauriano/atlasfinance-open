from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.schemas.contracts import FredSearchResponse, FredSeriesRequest, FredSeriesResponse
from app.services.fred_service import fred_search, fred_series

router = APIRouter(tags=["fred"])


@router.get("/fred/search", response_model=FredSearchResponse)
def fred_search_endpoint(
    q: str = Query(min_length=2),
    limit: int = Query(default=12, ge=1, le=12),
) -> FredSearchResponse:
    try:
        return fred_search(query=q, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/fred/series", response_model=FredSeriesResponse)
def fred_series_endpoint(payload: FredSeriesRequest) -> FredSeriesResponse:
    try:
        return fred_series(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
