from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.services import launchpad_service

client = TestClient(app)


def _widget(widget_id: str = "w1") -> dict[str, object]:
    return {
        "id": widget_id,
        "type": "news_tv",
        "link_group": "off",
        "layout": {
            "x": 0,
            "y": 0,
            "w": 4,
            "h": 4,
            "min_w": 2,
            "min_h": 2,
        },
        "state_version": 1,
        "state": {"preset": "markets_live"},
    }


def test_launchpad_routes_crud_and_conflict(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(launchpad_service, "STORE_PATH", tmp_path / "launchpads.json")

    r = client.get("/api/v1/launchpads")
    assert r.status_code == 200
    assert r.json()["items"] == []

    r = client.post("/api/v1/launchpads", json={"name": "Desk A", "widgets": [_widget()]})
    assert r.status_code == 200
    created = r.json()
    launchpad_id = created["id"]
    assert created["name"] == "Desk A"
    assert created["widgets"][0]["type"] == "news_tv"

    r = client.get(f"/api/v1/launchpads/{launchpad_id}")
    assert r.status_code == 200
    fetched = r.json()

    r = client.put(
        f"/api/v1/launchpads/{launchpad_id}",
        json={
            "expected_revision": fetched["revision"],
            "name": "Desk A Prime",
            "description": "main",
            "is_default": True,
            "widgets": [_widget("w2")],
        },
    )
    assert r.status_code == 200
    updated = r.json()
    assert updated["name"] == "Desk A Prime"
    assert updated["widgets"][0]["id"] == "w2"

    r = client.put(
        f"/api/v1/launchpads/{launchpad_id}",
        json={
            "expected_revision": fetched["revision"],
            "name": "Stale",
            "description": None,
            "is_default": False,
            "widgets": [],
        },
    )
    assert r.status_code == 409
    conflict = r.json()
    assert conflict["code"] == "launchpad_revision_conflict"
    assert conflict["request_id"]

    r = client.post(f"/api/v1/launchpads/{launchpad_id}/duplicate", json={"name": "Desk B"})
    assert r.status_code == 200
    duplicated = r.json()
    assert duplicated["id"] != launchpad_id
    assert duplicated["name"] == "Desk B"

    r = client.post(f"/api/v1/launchpads/{duplicated['id']}/set-default")
    assert r.status_code == 200
    assert r.json()["is_default"] is True

    r = client.delete(f"/api/v1/launchpads/{launchpad_id}")
    assert r.status_code == 200
    assert r.json()["ok"] is True

    r = client.get("/api/v1/launchpads")
    assert r.status_code == 200
    listed = r.json()
    assert listed["default_launchpad_id"] == duplicated["id"]
    assert len(listed["items"]) == 1
