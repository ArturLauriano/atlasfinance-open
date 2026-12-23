from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.contracts import (
    LaunchpadCreateRequest,
    LaunchpadDuplicateRequest,
    LaunchpadListResponse,
    LaunchpadOperationResponse,
    LaunchpadSnapshot,
    LaunchpadUpdateRequest,
)
from app.services.launchpad_service import (
    LaunchpadNotFoundError,
    LaunchpadRevisionConflictError,
    create_launchpad,
    delete_launchpad,
    duplicate_launchpad,
    get_launchpad,
    list_launchpads,
    set_default_launchpad,
    update_launchpad,
)

router = APIRouter(tags=["launchpads"])


@router.get("/launchpads", response_model=LaunchpadListResponse)
def launchpads_list() -> LaunchpadListResponse:
    return list_launchpads()


@router.post("/launchpads", response_model=LaunchpadSnapshot)
def launchpads_create(payload: LaunchpadCreateRequest) -> LaunchpadSnapshot:
    try:
        return create_launchpad(payload)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/launchpads/{launchpad_id}", response_model=LaunchpadSnapshot)
def launchpads_get(launchpad_id: str) -> LaunchpadSnapshot:
    try:
        return get_launchpad(launchpad_id)
    except LaunchpadNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Launchpad nao encontrado.") from exc


@router.put("/launchpads/{launchpad_id}", response_model=LaunchpadSnapshot)
def launchpads_update(launchpad_id: str, payload: LaunchpadUpdateRequest) -> LaunchpadSnapshot:
    try:
        return update_launchpad(launchpad_id, payload)
    except LaunchpadNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Launchpad nao encontrado.") from exc
    except LaunchpadRevisionConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "launchpad_revision_conflict",
                "message": "Launchpad was modified by another write. Reload and try again.",
                "detail": str(exc),
                "hint": "Recarregue o launchpad para obter a revisao mais recente antes de salvar.",
            },
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/launchpads/{launchpad_id}/duplicate", response_model=LaunchpadSnapshot)
def launchpads_duplicate(launchpad_id: str, payload: LaunchpadDuplicateRequest | None = None) -> LaunchpadSnapshot:
    try:
        return duplicate_launchpad(launchpad_id, payload or LaunchpadDuplicateRequest())
    except LaunchpadNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Launchpad nao encontrado.") from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/launchpads/{launchpad_id}", response_model=LaunchpadOperationResponse)
def launchpads_delete(launchpad_id: str) -> LaunchpadOperationResponse:
    removed = delete_launchpad(launchpad_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Launchpad nao encontrado.")
    return LaunchpadOperationResponse(ok=True)


@router.post("/launchpads/{launchpad_id}/set-default", response_model=LaunchpadSnapshot)
def launchpads_set_default(launchpad_id: str) -> LaunchpadSnapshot:
    try:
        return set_default_launchpad(launchpad_id)
    except LaunchpadNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Launchpad nao encontrado.") from exc
