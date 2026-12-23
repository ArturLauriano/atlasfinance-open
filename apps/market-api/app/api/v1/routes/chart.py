from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status

from app.core.config import CHART_MODULE_ENABLED
from app.schemas.contracts import ChartSearchResponse, ChartSeriesRequest, ChartSeriesResponse
from app.services.chart_service import chart_search, chart_series

router = APIRouter(tags=["chart"])


def _ensure_enabled() -> None:
    if CHART_MODULE_ENABLED:
        return
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Modulo grafico desativado.")


@router.get("/chart/search", response_model=ChartSearchResponse)
def chart_search_endpoint(
    q: str = Query(min_length=1),
    kind: str = Query(default="all"),
    limit: int = Query(default=12, ge=1, le=20),
) -> ChartSearchResponse:
    _ensure_enabled()
    try:
        return chart_search(query=q, kind=kind, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/chart/series", response_model=ChartSeriesResponse)
def chart_series_endpoint(payload: ChartSeriesRequest) -> ChartSeriesResponse:
    _ensure_enabled()
    try:
        return chart_series(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
