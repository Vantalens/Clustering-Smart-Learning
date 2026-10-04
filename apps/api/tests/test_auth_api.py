from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from apps.api.app.auth.router import get_auth_service
from apps.api.app.auth.service import AuthService
from apps.api.app.main import app
from apps.api.app.persistence.schema import metadata


def _client() -> TestClient:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    metadata.create_all(engine)
    service = AuthService(engine, "http://127.0.0.1:3000")
    app.dependency_overrides[get_auth_service] = lambda: service
    app.state.secure_cookies = False
    return TestClient(app)


def test_cookie_auth_refresh_csrf_and_logout_flow() -> None:
    client = _client()
    try:
        origin = {"Origin": "http://127.0.0.1:3000"}
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": "a@example.edu", "password": "LearningPass123"},
            headers=origin,
        )
        assert registered.status_code == 200, registered.text
        assert registered.json()["user"]["email"] == "a@example.edu"
        assert "httponly" in registered.headers["set-cookie"].lower()
        assert client.get("/api/v1/auth/me").status_code == 200
        csrf = client.cookies.get("csl_csrf")
        assert csrf

        rejected = client.post(
            "/api/v1/auth/refresh",
            headers={"Origin": "http://evil.example", "X-CSRF-Token": csrf},
        )
        assert rejected.status_code == 403
        assert rejected.json()["code"] == "ORIGIN_FORBIDDEN"
        refreshed = client.post(
            "/api/v1/auth/refresh",
            headers={**origin, "X-CSRF-Token": csrf},
        )
        assert refreshed.status_code == 200, refreshed.text
        rotated_csrf = client.cookies.get("csl_csrf")
        assert rotated_csrf != csrf
        assert client.get("/api/v1/auth/me").status_code == 200

        no_csrf = client.post("/api/v1/auth/logout", headers=origin)
        assert no_csrf.status_code == 403
        assert no_csrf.json()["code"] == "CSRF_INVALID"
        logged_out = client.post(
            "/api/v1/auth/logout",
            headers={**origin, "X-CSRF-Token": rotated_csrf},
        )
        assert logged_out.status_code == 200
        assert logged_out.json() == {"loggedOut": True}
        assert client.get("/api/v1/auth/me").status_code == 401
        assert client.post("/api/v1/auth/logout", headers=origin).status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_origin_and_flat_validation_errors() -> None:
    client = _client()
    try:
        no_origin = client.post(
            "/api/v1/auth/register",
            json={"email": "a@example.edu", "password": "LearningPass123"},
        )
        assert no_origin.status_code == 403
        assert set(no_origin.json()) == {"code", "message", "trace_id", "details"}
        malformed = client.post(
            "/api/v1/auth/register",
            json={"email": "a@example.edu", "password": "LearningPass123", "role": "admin"},
            headers={"Origin": "http://127.0.0.1:3000"},
        )
        assert malformed.status_code == 422
        assert malformed.json()["code"] == "VALIDATION_ERROR"
    finally:
        app.dependency_overrides.clear()
