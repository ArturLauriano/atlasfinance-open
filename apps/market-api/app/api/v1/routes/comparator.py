from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.contracts import ComparatorAssetMetrics, ComparatorFtRequest, ComparatorFtResponse, ComparatorRequest
from app.services.analytics_service import run_comparator, run_comparator_ft

router = APIRouter(tags=["comparator"])


@router.post("/comparator/run", response_model=list[ComparatorAssetMetrics])
def comparator_run(payload: ComparatorRequest) -> list[ComparatorAssetMetrics]:
    try:
        return run_comparator(payload)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/comparator/run-ft", response_model=ComparatorFtResponse)
def comparator_run_ft(payload: ComparatorFtRequest) -> ComparatorFtResponse:
    try:
        return run_comparator_ft(payload)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
