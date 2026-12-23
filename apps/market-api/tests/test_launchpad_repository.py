from __future__ import annotations

from pathlib import Path

import pytest

from app.schemas.contracts import (
    LaunchpadCreateRequest,
    LaunchpadUpdateRequest,
    LaunchpadWidgetInstance,
    LaunchpadWidgetLayout,
)
from app.services.launchpad_repository import JsonFileLaunchpadRepository, LaunchpadRevisionConflictError


def _sample_widget(widget_id: str = "w1") -> LaunchpadWidgetInstance:
    return LaunchpadWidgetInstance(
        id=widget_id,
        type="news_tv",
        layout=LaunchpadWidgetLayout(x=0, y=0, w=4, h=4, min_w=2, min_h=2),
        state={"preset": "markets_live"},
    )


def test_launchpad_repository_crud_and_default(tmp_path: Path):
    repo = JsonFileLaunchpadRepository(tmp_path / "launchpads.json")

    created = repo.create_launchpad(LaunchpadCreateRequest(name="Default", widgets=[_sample_widget()], set_default=True))
    assert created.id
    assert created.is_default is True
    assert created.revision >= 1

    listing = repo.list_launchpads()
    assert listing.default_launchpad_id == created.id
    assert len(listing.items) == 1
    assert listing.items[0].widget_count == 1

    fetched = repo.get_launchpad(created.id)
    assert fetched.name == "Default"
    assert fetched.widgets[0].state["preset"] == "markets_live"

    updated = repo.update_launchpad(
        created.id,
        LaunchpadUpdateRequest(
            expected_revision=fetched.revision,
            name="Desk 1",
            description="main workspace",
            is_default=True,
            widgets=[_sample_widget("w2")],
        ),
    )
    assert updated.name == "Desk 1"
    assert updated.revision == fetched.revision + 1
    assert updated.widgets[0].id == "w2"

    duplicate = repo.duplicate_launchpad(updated.id)
    assert duplicate.id != updated.id
    assert duplicate.name.startswith("Desk 1")
    assert duplicate.widgets[0].id != updated.widgets[0].id

    set_default = repo.set_default_launchpad(duplicate.id)
    assert set_default.is_default is True
    assert repo.get_launchpad(updated.id).is_default is False

    assert repo.delete_launchpad(updated.id) is True
    assert repo.delete_launchpad(updated.id) is False
    remaining = repo.list_launchpads()
    assert len(remaining.items) == 1
    assert remaining.default_launchpad_id == duplicate.id


def test_launchpad_repository_revision_conflict(tmp_path: Path):
    repo = JsonFileLaunchpadRepository(tmp_path / "launchpads.json")
    created = repo.create_launchpad(LaunchpadCreateRequest(name="Desk", widgets=[]))
    snapshot = repo.get_launchpad(created.id)

    repo.update_launchpad(
        created.id,
        LaunchpadUpdateRequest(
            expected_revision=snapshot.revision,
            name="Desk Updated",
            description=None,
            is_default=snapshot.is_default,
            widgets=[],
        ),
    )

    with pytest.raises(LaunchpadRevisionConflictError):
        repo.update_launchpad(
            created.id,
            LaunchpadUpdateRequest(
                expected_revision=snapshot.revision,
                name="Stale Write",
                description=None,
                is_default=False,
                widgets=[],
            ),
        )
