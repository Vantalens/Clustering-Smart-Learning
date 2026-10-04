from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request

from ..auth.router import get_principal, require_write
from ..auth.service import AuthError, AuthPrincipal
from .service import (
    CompleteSessionRequest,
    CreateSessionRequest,
    EventBatchRequest,
    SessionService,
)

router = APIRouter(prefix="/api/v1/sessions", tags=["sessions"])


def get_session_service(request: Request) -> SessionService:
    service = getattr(request.app.state, "session_service", None)
    if service is None:
        raise AuthError("PERSISTENCE_REQUIRED", "学习会话仅在持久化模式下可用。", 503)
    return service


@router.post("")
def create_session(
    payload: CreateSessionRequest,
    principal: AuthPrincipal = Depends(require_write),
    service: SessionService = Depends(get_session_service),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    return service.create(principal.user_id, payload, idempotency_key or "")


@router.get("")
def list_sessions(
    limit: int = 20,
    principal: AuthPrincipal = Depends(get_principal),
    service: SessionService = Depends(get_session_service),
):
    return service.list_recent(principal.user_id, limit)


@router.get("/{session_id}")
def get_session(
    session_id: UUID,
    principal: AuthPrincipal = Depends(get_principal),
    service: SessionService = Depends(get_session_service),
):
    return service.get(principal.user_id, session_id)


@router.post("/{session_id}/complete")
def complete_session(
    session_id: UUID,
    payload: CompleteSessionRequest,
    principal: AuthPrincipal = Depends(require_write),
    service: SessionService = Depends(get_session_service),
):
    return service.complete(principal.user_id, session_id, payload)


@router.post("/{session_id}/events/batch")
def batch_events(
    session_id: UUID,
    payload: EventBatchRequest,
    principal: AuthPrincipal = Depends(require_write),
    service: SessionService = Depends(get_session_service),
):
    return service.events(principal.user_id, session_id, payload)


@router.get("/{session_id}/replay")
def replay_session(
    session_id: UUID,
    cursor: str | None = None,
    limit: int = 50,
    principal: AuthPrincipal = Depends(get_principal),
    service: SessionService = Depends(get_session_service),
):
    return service.replay(principal.user_id, session_id, cursor, limit)
