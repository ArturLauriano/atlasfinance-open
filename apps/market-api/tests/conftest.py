from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


import pytest

@pytest.fixture(autouse=True)
def enable_mock_data_routes(monkeypatch):
    # Existing service/route tests use small, in-process mock responses.
    from app.core.settings import settings
    monkeypatch.setattr(settings, "ATLAS_ENABLED_DATA_MODULES", "assets,chart,fred,quotes,fixed-income,news,simulator,comparator")
    import requests
    def deny_external_requests(*args, **kwargs):
        raise AssertionError("No live provider HTTP requests are permitted during tests")
    monkeypatch.setattr(requests.sessions.Session, "request", deny_external_requests)
