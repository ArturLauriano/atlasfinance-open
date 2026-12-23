from __future__ import annotations

import json
import os
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from app.schemas.contracts import (
    LaunchpadCreateRequest,
    LaunchpadListResponse,
    LaunchpadSnapshot,
    LaunchpadSummary,
    LaunchpadUpdateRequest,
)


class LaunchpadNotFoundError(KeyError):
    pass


class LaunchpadRevisionConflictError(ValueError):
    pass


class LaunchpadRepository(Protocol):
    def list_launchpads(self) -> LaunchpadListResponse: ...

    def get_launchpad(self, launchpad_id: str) -> LaunchpadSnapshot: ...

    def create_launchpad(self, payload: LaunchpadCreateRequest) -> LaunchpadSnapshot: ...

    def update_launchpad(self, launchpad_id: str, payload: LaunchpadUpdateRequest) -> LaunchpadSnapshot: ...

    def duplicate_launchpad(self, launchpad_id: str, new_name: str | None = None) -> LaunchpadSnapshot: ...

    def delete_launchpad(self, launchpad_id: str) -> bool: ...

    def set_default_launchpad(self, launchpad_id: str) -> LaunchpadSnapshot: ...


class JsonFileLaunchpadRepository:
    _SCHEMA_VERSION = 1

    def __init__(self, store_path: Path, *, lock: threading.Lock | None = None) -> None:
        self.store_path = Path(store_path)
        self._lock = lock or threading.Lock()

    def list_launchpads(self) -> LaunchpadListResponse:
        with self._lock:
            state = self._load_state()
            items = [
                self._to_summary(record)
                for record in state.get("launchpads", {}).values()
                if isinstance(record, dict)
            ]
            items.sort(key=lambda item: (0 if item.is_default else 1, item.name.lower(), item.updated_at), reverse=False)
            default_id = self._default_launchpad_id(state)
            return LaunchpadListResponse(items=items, default_launchpad_id=default_id)

    def get_launchpad(self, launchpad_id: str) -> LaunchpadSnapshot:
        with self._lock:
            state = self._load_state()
            record = self._get_record_or_raise(state, launchpad_id)
            return self._to_snapshot(record)

    def create_launchpad(self, payload: LaunchpadCreateRequest) -> LaunchpadSnapshot:
        with self._lock:
            state = self._load_state()
            launchpads = self._launchpads_map(state)
            now = datetime.now(timezone.utc)
            launchpad_id = str(uuid.uuid4())
            record = {
                "id": launchpad_id,
                "name": payload.name.strip(),
                "description": payload.description,
                "is_default": False,
                "schema_version": self._SCHEMA_VERSION,
                "revision": 1,
                "widgets": [widget.model_dump(mode="json") for widget in payload.widgets],
                "created_at": now.isoformat(),
                "updated_at": now.isoformat(),
            }
            launchpads[launchpad_id] = record
            if payload.set_default or len(launchpads) == 1:
                self._apply_default(launchpads, launchpad_id)
            self._save_state(state)
            return self._to_snapshot(record)

    def update_launchpad(self, launchpad_id: str, payload: LaunchpadUpdateRequest) -> LaunchpadSnapshot:
        with self._lock:
            state = self._load_state()
            launchpads = self._launchpads_map(state)
            record = self._get_record_or_raise(state, launchpad_id)

            current_revision = int(record.get("revision", 1) or 1)
            if int(payload.expected_revision) != current_revision:
                raise LaunchpadRevisionConflictError(
                    f"expected_revision={payload.expected_revision} differs from current_revision={current_revision}"
                )

            record["name"] = payload.name.strip()
            record["description"] = payload.description
            record["widgets"] = [widget.model_dump(mode="json") for widget in payload.widgets]
            record["revision"] = current_revision + 1
            record["updated_at"] = datetime.now(timezone.utc).isoformat()

            if payload.is_default:
                self._apply_default(launchpads, launchpad_id)
            else:
                default_id = self._default_launchpad_id(state)
                if default_id == launchpad_id and len(launchpads) > 1:
                    # preserve one default if caller tries to unset the only default
                    record["is_default"] = True
                elif len(launchpads) == 1:
                    record["is_default"] = True
                else:
                    record["is_default"] = False

            self._save_state(state)
            return self._to_snapshot(record)

    def duplicate_launchpad(self, launchpad_id: str, new_name: str | None = None) -> LaunchpadSnapshot:
        with self._lock:
            state = self._load_state()
            launchpads = self._launchpads_map(state)
            source = self._get_record_or_raise(state, launchpad_id)
            now = datetime.now(timezone.utc)
            duplicate_id = str(uuid.uuid4())
            base_name = str(new_name or "").strip() or f'{str(source.get("name", "Launchpad")).strip()} (copia)'
            record = {
                "id": duplicate_id,
                "name": base_name,
                "description": source.get("description"),
                "is_default": False,
                "schema_version": self._SCHEMA_VERSION,
                "revision": 1,
                "widgets": self._clone_widgets(list(source.get("widgets") or [])),
                "created_at": now.isoformat(),
                "updated_at": now.isoformat(),
            }
            launchpads[duplicate_id] = record
            self._save_state(state)
            return self._to_snapshot(record)

    def delete_launchpad(self, launchpad_id: str) -> bool:
        with self._lock:
            state = self._load_state()
            launchpads = self._launchpads_map(state)
            if launchpad_id not in launchpads:
                return False
            removed = launchpads.pop(launchpad_id)
            if removed.get("is_default") and launchpads:
                next_default_id = next(iter(sorted(launchpads.keys())))
                self._apply_default(launchpads, next_default_id)
            self._save_state(state)
            return True

    def set_default_launchpad(self, launchpad_id: str) -> LaunchpadSnapshot:
        with self._lock:
            state = self._load_state()
            launchpads = self._launchpads_map(state)
            if launchpad_id not in launchpads:
                raise LaunchpadNotFoundError(launchpad_id)
            self._apply_default(launchpads, launchpad_id)
            self._save_state(state)
            return self._to_snapshot(launchpads[launchpad_id])

    def _clone_widgets(self, widgets: list[Any]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for widget in widgets:
            if not isinstance(widget, dict):
                continue
            item = json.loads(json.dumps(widget))
            item["id"] = str(uuid.uuid4())
            out.append(item)
        return out

    def _launchpads_map(self, state: dict[str, Any]) -> dict[str, dict[str, Any]]:
        raw = state.get("launchpads")
        if not isinstance(raw, dict):
            raw = {}
            state["launchpads"] = raw
        return raw

    def _default_launchpad_id(self, state: dict[str, Any]) -> str | None:
        raw = state.get("launchpads")
        if not isinstance(raw, dict):
            return None
        for launchpad_id, record in raw.items():
            if isinstance(record, dict) and bool(record.get("is_default")):
                return str(launchpad_id)
        return None

    def _apply_default(self, launchpads: dict[str, dict[str, Any]], selected_id: str) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        for launchpad_id, record in launchpads.items():
            if not isinstance(record, dict):
                continue
            should_be_default = str(launchpad_id) == str(selected_id)
            if bool(record.get("is_default")) == should_be_default:
                continue
            record["is_default"] = should_be_default
            record["updated_at"] = now_iso
            record["revision"] = int(record.get("revision", 1) or 1) + 1

    def _get_record_or_raise(self, state: dict[str, Any], launchpad_id: str) -> dict[str, Any]:
        launchpads = self._launchpads_map(state)
        record = launchpads.get(str(launchpad_id))
        if not isinstance(record, dict):
            raise LaunchpadNotFoundError(launchpad_id)
        return record

    def _to_summary(self, record: dict[str, Any]) -> LaunchpadSummary:
        widgets = record.get("widgets") if isinstance(record.get("widgets"), list) else []
        return LaunchpadSummary(
            id=str(record.get("id", "")),
            name=str(record.get("name", "")).strip() or "Launchpad",
            description=(str(record.get("description")).strip() if record.get("description") is not None else None),
            is_default=bool(record.get("is_default", False)),
            revision=int(record.get("revision", 1) or 1),
            widget_count=len(widgets),
            updated_at=record.get("updated_at") or datetime.now(timezone.utc).isoformat(),
        )

    def _to_snapshot(self, record: dict[str, Any]) -> LaunchpadSnapshot:
        return LaunchpadSnapshot(
            id=str(record.get("id", "")),
            name=str(record.get("name", "")).strip() or "Launchpad",
            description=(str(record.get("description")).strip() if record.get("description") is not None else None),
            is_default=bool(record.get("is_default", False)),
            schema_version=int(record.get("schema_version", self._SCHEMA_VERSION) or self._SCHEMA_VERSION),
            revision=int(record.get("revision", 1) or 1),
            widgets=record.get("widgets") or [],
            created_at=record.get("created_at") or datetime.now(timezone.utc).isoformat(),
            updated_at=record.get("updated_at") or datetime.now(timezone.utc).isoformat(),
        )

    def _load_state(self) -> dict[str, Any]:
        if not self.store_path.exists():
            return {"schema_version": self._SCHEMA_VERSION, "launchpads": {}}
        try:
            with self.store_path.open("r", encoding="utf-8") as file:
                data = json.load(file)
            if isinstance(data, dict):
                data.setdefault("schema_version", self._SCHEMA_VERSION)
                data.setdefault("launchpads", {})
                return data
        except Exception:
            return {"schema_version": self._SCHEMA_VERSION, "launchpads": {}}
        return {"schema_version": self._SCHEMA_VERSION, "launchpads": {}}

    def _save_state(self, state: dict[str, Any]) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(
            prefix="launchpads-",
            suffix=".json.tmp",
            dir=str(self.store_path.parent),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(state, file, ensure_ascii=False, indent=2)
                file.flush()
                os.fsync(file.fileno())
            os.replace(tmp_path, self.store_path)
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
