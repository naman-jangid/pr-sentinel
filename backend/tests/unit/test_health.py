from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings


def test_liveness() -> None:
    with TestClient(create_app(make_settings())) as client:
        response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "X-Request-ID" in response.headers


def test_readiness_reports_unavailable_database(fake_scanners: None) -> None:
    with TestClient(create_app(make_settings())) as client:
        response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["checks"]["database"]["status"] == "error"
    assert body["checks"]["migrations"]["head"]  # head revision is known from the scripts
    assert set(body["checks"]["scanners"]) == {"semgrep", "gitleaks", "osv_scanner", "guarddog"}
    assert "nothing" not in response.text  # DB password never leaks into responses


def test_unknown_route_returns_problem_json() -> None:
    with TestClient(create_app(make_settings())) as client:
        response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "not_found"
