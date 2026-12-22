from fastapi.testclient import TestClient

from app.main import app, get_health_checks

client = TestClient(app)


def test_health_ok_when_all_dependencies_up():
    app.dependency_overrides[get_health_checks] = lambda: {"database": True, "redis": True}
    try:
        res = client.get("/health")
    finally:
        app.dependency_overrides.clear()
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "checks": {"database": "ok", "redis": "ok"}}


def test_health_503_when_a_dependency_is_down():
    app.dependency_overrides[get_health_checks] = lambda: {"database": False, "redis": True}
    try:
        res = client.get("/health")
    finally:
        app.dependency_overrides.clear()
    assert res.status_code == 503
    body = res.json()
    assert body["status"] == "degraded"
    assert body["checks"]["database"] == "unreachable"
