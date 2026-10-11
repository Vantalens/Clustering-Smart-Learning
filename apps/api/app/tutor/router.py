from __future__ import annotations

import json
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse

from ..auth.router import get_principal, require_write
from ..auth.service import AuthError, AuthPrincipal
from ..experiments.service import ExperimentServiceError
from .service import (
    ConfirmActionRequest,
    CreateConversationRequest,
    CreateTurnApiRequest,
    DismissActionRequest,
    TutorService,
)

router = APIRouter(prefix="/api/v1", tags=["tutor"])


def get_tutor_service(request: Request) -> TutorService:
    service = getattr(request.app.state, "tutor_service", None)
    if service is None:
        raise AuthError("PERSISTENCE_REQUIRED", "Tutor 仅在持久化模式下可用。", 503)
    return service


@router.post("/conversations")
def create_conversation(
    payload: CreateConversationRequest,
    principal: AuthPrincipal = Depends(require_write),
    service: TutorService = Depends(get_tutor_service),
):
    return service.create_conversation(principal.user_id, payload)


@router.get("/conversations/{conversation_id}/messages")
def conversation_messages(
    conversation_id: UUID,
    cursor: UUID | None = None,
    limit: int = 30,
    principal: AuthPrincipal = Depends(get_principal),
    service: TutorService = Depends(get_tutor_service),
):
    return service.messages(principal.user_id, conversation_id, cursor, limit)


@router.post("/tutor/turns")
def create_turn(
    payload: CreateTurnApiRequest,
    principal: AuthPrincipal = Depends(require_write),
    service: TutorService = Depends(get_tutor_service),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    return service.create_turn(principal.user_id, payload, idempotency_key or "")


@router.get("/tutor/turns/{turn_id}/stream")
def stream_turn(
    turn_id: UUID,
    principal: AuthPrincipal = Depends(require_write),
    service: TutorService = Depends(get_tutor_service),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
):
    try:
        after = int(last_event_id) if last_event_id is not None else 0
    except ValueError as error:
        raise ExperimentServiceError("LAST_EVENT_ID_INVALID", "续传序号无效。", 422) from error
    events = service.stream_events(principal.user_id, turn_id, after)

    def encode():
        for event in events:
            payload = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
            yield f"id: {event['sequence']}\nevent: {event['type']}\ndata: {payload}\n\n"

    return StreamingResponse(
        encode(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post("/tutor/turns/{turn_id}/stop")
def stop_turn(
    turn_id: UUID,
    principal: AuthPrincipal = Depends(require_write),
    service: TutorService = Depends(get_tutor_service),
):
    return service.stop(principal.user_id, turn_id)


@router.post("/tutor/turns/{turn_id}/regenerate")
def regenerate_turn(
    turn_id: UUID,
    principal: AuthPrincipal = Depends(require_write),
    service: TutorService = Depends(get_tutor_service),
):
    return service.regenerate(principal.user_id, turn_id)


@router.post("/teaching-actions/{action_id}/confirm")
def confirm_action(
    action_id: UUID,
    payload: ConfirmActionRequest,
    principal: AuthPrincipal = Depends(require_write),
    service: TutorService = Depends(get_tutor_service),
):
    return service.confirm_action(principal.user_id, action_id, payload)


@router.post("/teaching-actions/{action_id}/dismiss")
def dismiss_action(
    action_id: UUID,
    payload: DismissActionRequest,
    principal: AuthPrincipal = Depends(require_write),
    service: TutorService = Depends(get_tutor_service),
):
    return service.dismiss_action(principal.user_id, action_id, payload)
