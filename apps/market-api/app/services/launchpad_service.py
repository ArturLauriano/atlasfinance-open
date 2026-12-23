from __future__ import annotations

import threading

from app.core.config import REPO_ROOT
from app.schemas.contracts import (
    LaunchpadCreateRequest,
    LaunchpadDuplicateRequest,
    LaunchpadListResponse,
    LaunchpadSnapshot,
    LaunchpadUpdateRequest,
)
from app.services.launchpad_repository import (
    JsonFileLaunchpadRepository,
    LaunchpadNotFoundError,
    LaunchpadRepository,
    LaunchpadRevisionConflictError,
)

STORE_PATH = REPO_ROOT / ".cache" / "launchpads.json"
_STORE_LOCK = threading.Lock()


def _repository() -> LaunchpadRepository:
    # Construct repository from current STORE_PATH so tests can monkeypatch the path.
    return JsonFileLaunchpadRepository(STORE_PATH, lock=_STORE_LOCK)


def list_launchpads() -> LaunchpadListResponse:
    return _repository().list_launchpads()


def get_launchpad(launchpad_id: str) -> LaunchpadSnapshot:
    return _repository().get_launchpad(launchpad_id)


def create_launchpad(payload: LaunchpadCreateRequest) -> LaunchpadSnapshot:
    return _repository().create_launchpad(payload)


def update_launchpad(launchpad_id: str, payload: LaunchpadUpdateRequest) -> LaunchpadSnapshot:
    return _repository().update_launchpad(launchpad_id, payload)


def duplicate_launchpad(launchpad_id: str, payload: LaunchpadDuplicateRequest) -> LaunchpadSnapshot:
    return _repository().duplicate_launchpad(launchpad_id, new_name=payload.name)


def delete_launchpad(launchpad_id: str) -> bool:
    return _repository().delete_launchpad(launchpad_id)


def set_default_launchpad(launchpad_id: str) -> LaunchpadSnapshot:
    return _repository().set_default_launchpad(launchpad_id)


__all__ = [
    "LaunchpadNotFoundError",
    "LaunchpadRevisionConflictError",
    "create_launchpad",
    "delete_launchpad",
    "duplicate_launchpad",
    "get_launchpad",
    "list_launchpads",
    "set_default_launchpad",
    "update_launchpad",
]
