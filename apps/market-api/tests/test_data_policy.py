from fastapi.testclient import TestClient
from app.core.settings import settings
from app.main import app


def test_public_source_defaults_disable_live_data_routes(monkeypatch):
    monkeypatch.setattr(settings, "ATLAS_ENABLED_DATA_MODULES", "")
    client = TestClient(app)
    routes = [
        "/api/v1/assets/search?q=demo",
        "/api/v1/chart/search?q=demo",
        "/api/v1/fred/search?q=demo",
        "/api/v1/quotes/indices?region=global",
        "/api/v1/fixed-income/bonds?bond_type=CA",
        "/api/v1/news/headlines",
    ]
    for path in routes:
        result = client.get(path)
        assert result.status_code == 403, path
    for path in ["/api/v1/simulator/run", "/api/v1/comparator/run"]:
        assert client.post(path, json={}).status_code in (403, 422)
    assert client.get("/api/v1/health").status_code == 200


def test_data_modules_are_independent(monkeypatch):
    monkeypatch.setattr(settings, "ATLAS_ENABLED_DATA_MODULES", "chart")
    from app.core.data_policy import require_authorized_data
    from fastapi import HTTPException
    require_authorized_data("chart")()
    try:
        require_authorized_data("news")()
    except HTTPException as exc:
        assert exc.status_code == 403
    else:
        raise AssertionError("news should remain disabled")
