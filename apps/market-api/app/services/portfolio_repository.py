from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from typing import Protocol

from app.schemas.contracts import PortfolioSaveRequest, PortfolioSummary


class PortfolioRepository(Protocol):
    def list_portfolios(self) -> list[PortfolioSummary]: ...

    def get_portfolio(self, name: str) -> dict | None: ...

    def save_portfolio(self, payload: PortfolioSaveRequest) -> None: ...

    def rename_portfolio(self, old_name: str, new_name: str) -> None: ...

    def delete_portfolio(self, name: str) -> bool: ...


class JsonFilePortfolioRepository:
    def __init__(self, store_path: Path, *, lock: threading.Lock | None = None) -> None:
        self.store_path = Path(store_path)
        self._lock = lock or threading.Lock()

    def list_portfolios(self) -> list[PortfolioSummary]:
        with self._lock:
            data = self._load_all()
        out: list[PortfolioSummary] = []
        for name, payload in data.items():
            assets = payload.get("assets") or []
            out.append(PortfolioSummary(name=name, asset_count=len(assets)))
        return sorted(out, key=lambda item: item.name.lower())

    def get_portfolio(self, name: str) -> dict | None:
        with self._lock:
            data = self._load_all()
            key = self._find_key(data, name)
            if not key:
                return None
            return data.get(key)

    def save_portfolio(self, payload: PortfolioSaveRequest) -> None:
        with self._lock:
            data = self._load_all()
            data[payload.name] = {
                "name": payload.name,
                "assets": payload.model_dump(mode="json").get("assets", []),
                "start_date": payload.start_date.isoformat(),
                "initial_value": float(payload.initial_value),
                "rebalance_monthly": bool(payload.rebalance_monthly),
                "updated_at": datetime.utcnow().isoformat(),
            }
            self._save_all(data)

    def rename_portfolio(self, old_name: str, new_name: str) -> None:
        with self._lock:
            data = self._load_all()
            old_key = self._find_key(data, old_name)
            if not old_key:
                raise KeyError("not_found")
            new_key = self._find_key(data, new_name)
            if new_key and new_key != old_key:
                raise ValueError("exists")
            payload = data.pop(old_key)
            payload["name"] = new_name
            payload["updated_at"] = datetime.utcnow().isoformat()
            data[new_name] = payload
            self._save_all(data)

    def delete_portfolio(self, name: str) -> bool:
        with self._lock:
            data = self._load_all()
            key = self._find_key(data, name)
            if not key:
                return False
            data.pop(key, None)
            self._save_all(data)
            return True

    def _find_key(self, data: dict[str, dict], name: str) -> str | None:
        if name in data:
            return name
        lowered = str(name or "").lower()
        for key in data.keys():
            if str(key).lower() == lowered:
                return key
        return None

    def _load_all(self) -> dict[str, dict]:
        if not self.store_path.exists():
            return {}
        try:
            with self.store_path.open("r", encoding="utf-8") as file:
                data = json.load(file)
            if isinstance(data, dict):
                return data
        except Exception:
            return {}
        return {}

    def _save_all(self, data: dict[str, dict]) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(
            prefix="portfolios-",
            suffix=".json.tmp",
            dir=str(self.store_path.parent),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(data, file, ensure_ascii=False, indent=2)
                file.flush()
                os.fsync(file.fileno())
            os.replace(tmp_path, self.store_path)
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
