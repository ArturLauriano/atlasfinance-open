from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import app
from app.web.static_spa import configure_spa_static

client = TestClient(app)


def test_health():
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.headers.get("X-Request-ID")


def test_request_id_is_reused_when_sent():
    r = client.get("/api/v1/health", headers={"X-Request-ID": "test-request-123"})
    assert r.status_code == 200
    assert r.headers.get("X-Request-ID") == "test-request-123"


def test_modules():
    r = client.get("/api/v1/modules")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    ids = {item["id"] for item in data}
    assert {"simulador", "comparador", "market", "fixed-income", "grafico", "fred", "news", "painel", "help"}.issubset(ids)
    assert "calendario" not in ids


def test_command_execute():
    r = client.post("/api/v1/commands/execute", json={"text": "help"})
    assert r.status_code == 200
    payload = r.json()
    assert payload["ok"] is True
    assert payload["parse"]["module_id"] == "help"


def test_calendar_command_is_no_longer_available():
    r = client.post("/api/v1/commands/execute", json={"text": "calendario"})
    assert r.status_code == 200
    payload = r.json()
    assert payload["ok"] is False
    assert payload["parse"]["module_id"] is None


def test_command_suggest():
    r = client.get("/api/v1/commands/suggest", params={"q": "sim", "limit": 5})
    assert r.status_code == 200
    payload = r.json()
    assert isinstance(payload["items"], list)
    assert payload["items"]
    assert any(item["module_id"] == "simulador" for item in payload["items"])


def test_news_lead_endpoint_rejects_non_wsj():
    r = client.get("/api/v1/news/lead", params={"url": "https://example.com/post"})
    assert r.status_code == 200
    payload = r.json()
    assert payload["url"] == "https://example.com/post"
    assert payload["lead_paragraph"] is None


def test_help_faq_returns_structured_payload():
    r = client.get("/api/v1/help/faq")
    assert r.status_code == 200
    payload = r.json()
    assert payload["title"]
    assert isinstance(payload["functions"], list)
    assert payload["functions"]
    assert all(item["name"] != "calendario" for item in payload["functions"])


def test_http_error_payload_includes_code_and_request_id():
    r = client.get("/api/v1/portfolios/nao-existe")
    assert r.status_code == 404
    payload = r.json()
    assert payload["code"] == "http_404"
    assert payload["request_id"]
    assert "detail" in payload


def test_validation_error_payload_includes_request_id():
    r = client.post("/api/v1/commands/execute", json={})
    assert r.status_code == 422
    payload = r.json()
    assert payload["code"] == "validation_error"
    assert payload["request_id"]
    assert isinstance(payload["detail"], list)


def test_frontend_build_does_not_change_api_schema(tmp_path):
    frontend_dist = tmp_path / "dist"
    without_frontend = FastAPI()
    configure_spa_static(without_frontend, frontend_dist=frontend_dist, api_prefix="/api/v1")

    frontend_dist.mkdir()
    (frontend_dist / "index.html").write_text("<html>AtlasFinance</html>", encoding="utf-8")
    with_frontend = FastAPI()
    configure_spa_static(with_frontend, frontend_dist=frontend_dist, api_prefix="/api/v1")

    assert without_frontend.openapi() == with_frontend.openapi()
    with TestClient(with_frontend) as browser:
        response = browser.get("/frontend-route")
        assert response.status_code == 200
        assert response.text == "<html>AtlasFinance</html>"
