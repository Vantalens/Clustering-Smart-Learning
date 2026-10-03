from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select, update
from sqlalchemy.pool import StaticPool

from apps.api.app.auth.service import AuthError, AuthService
from apps.api.app.persistence.schema import (
    auth_sessions,
    metadata,
    refresh_credentials,
    users,
)


@pytest.fixture
def auth_service() -> AuthService:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    metadata.create_all(engine)
    return AuthService(engine, "http://127.0.0.1:3000")


def test_register_login_store_only_token_hashes_and_enforce_csrf(
    auth_service: AuthService,
) -> None:
    registered = auth_service.register(" Student@Example.edu ", "LearningPass123")
    assert registered.email == "student@example.edu"
    principal = auth_service.principal(registered.access_token)
    assert principal.user_id == registered.user_id
    auth_service.validate_origin("http://127.0.0.1:3000")
    auth_service.validate_csrf(principal, registered.csrf_token, registered.csrf_token)
    with pytest.raises(AuthError) as error:
        auth_service.validate_csrf(principal, registered.csrf_token, "wrong")
    assert error.value.code == "CSRF_INVALID"
    with pytest.raises(AuthError) as error:
        auth_service.validate_origin("http://evil.example")
    assert error.value.code == "ORIGIN_FORBIDDEN"

    with auth_service.engine.connect() as connection:
        user_row = connection.execute(select(users)).one()
        session_row = connection.execute(select(auth_sessions)).one()
        refresh_row = connection.execute(select(refresh_credentials)).one()
    assert "LearningPass123" not in user_row.password_hash
    assert registered.access_token.encode() != session_row.access_hash
    assert registered.refresh_token.encode() != refresh_row.token_hash
    assert len(session_row.access_hash) == len(refresh_row.token_hash) == 32
    logged_in = auth_service.login("student@example.edu", "LearningPass123")
    assert logged_in.user_id == registered.user_id


def test_refresh_rotates_credentials_and_replay_revokes_session(
    auth_service: AuthService,
) -> None:
    original = auth_service.register("a@example.edu", "LearningPass123")
    refreshed = auth_service.refresh(
        original.refresh_token, original.csrf_token, original.csrf_token
    )
    assert refreshed.access_token != original.access_token
    assert refreshed.refresh_token != original.refresh_token
    assert refreshed.csrf_token != original.csrf_token
    with pytest.raises(AuthError, match="会话"):
        auth_service.principal(original.access_token)
    auth_service.principal(refreshed.access_token)
    with pytest.raises(AuthError) as error:
        auth_service.refresh(original.refresh_token, original.csrf_token, original.csrf_token)
    assert error.value.code == "REFRESH_REPLAYED"
    with pytest.raises(AuthError, match="会话"):
        auth_service.principal(refreshed.access_token)


def test_duplicate_weak_password_and_expired_access_are_rejected(
    auth_service: AuthService,
) -> None:
    with pytest.raises(AuthError) as error:
        auth_service.register("b@example.edu", "short")
    assert error.value.code == "PASSWORD_WEAK"
    registered = auth_service.register("b@example.edu", "LearningPass123")
    with pytest.raises(AuthError) as error:
        auth_service.register("B@EXAMPLE.EDU", "LearningPass123")
    assert error.value.code == "EMAIL_ALREADY_REGISTERED"
    with pytest.raises(AuthError) as error:
        auth_service.login("b@example.edu", "WrongPassword123")
    assert error.value.code == "AUTH_INVALID_CREDENTIALS"
    with auth_service.engine.begin() as connection:
        connection.execute(
            update(auth_sessions)
            .where(auth_sessions.c.access_hash.is_not(None))
            .values(access_expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
        )
    with pytest.raises(AuthError) as error:
        auth_service.principal(registered.access_token)
    assert error.value.code == "SESSION_EXPIRED"


def test_logout_revokes_access(auth_service: AuthService) -> None:
    credentials = auth_service.register("logout@example.edu", "LearningPass123")
    principal = auth_service.principal(credentials.access_token)
    auth_service.logout(principal)
    auth_service.logout(principal)
    with pytest.raises(AuthError) as error:
        auth_service.principal(credentials.access_token)
    assert error.value.code == "SESSION_EXPIRED"
