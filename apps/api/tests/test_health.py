from fastapi.testclient import TestClient

from apps.api.app.main import app

client = TestClient(app)


def test_live_health_has_stable_shape_and_trace_id() -> None:
    response = client.get("/health/live", headers={"x-trace-id": "trace-test-001"})

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "api",
        "version": "0.1.0",
        "mode": "memory",
        "dependencies": {"persistence": "not_required"},
        "trace_id": "trace-test-001",
    }
    assert response.headers["x-trace-id"] == "trace-test-001"


def test_ready_health_explicitly_reports_memory_mode() -> None:
    response = client.get("/health/ready")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["mode"] == "memory"
    assert payload["dependencies"] == {"persistence": "memory"}
    assert payload["trace_id"]
