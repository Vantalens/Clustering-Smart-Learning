from __future__ import annotations

import json
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse

from ..auth.router import get_principal, require_write
from ..auth.service import AuthPrincipal
from ..experiments.service import ExperimentServiceError
from .service import (
    InterventionResponseRequest,
    InterventionResponseResult,
    ObserverService,
    ProactiveSettingRequest,
    ProactiveSettingResponse,
)

router = APIRouter(prefix="/api/v1", tags=["observer"])


def get_observer_service(request: Request) -> ObserverService:
    service = getattr(request.app.state, "observer_service", None)
    if service is None:
        raise ExperimentServiceError("PERSISTENCE_REQUIRED", "主动提示仅在持久化模式可用。", 503)
    return service


@router.get("/proactive-settings", response_model=ProactiveSettingResponse)
def proactive_setting(
    principal: AuthPrincipal = Depends(get_principal),
    service: ObserverService = Depends(get_observer_service),
):
    return service.setting(principal.user_id)


@router.put("/proactive-settings", response_model=ProactiveSettingResponse)
def update_proactive_setting(
    payload: ProactiveSettingRequest,
    principal: AuthPrincipal = Depends(require_write),
    service: ObserverService = Depends(get_observer_service),
):
    return service.update_setting(principal.user_id, payload)


@router.get("/sessions/{session_id}/stream")
def session_stream(
    session_id: UUID,
    principal: AuthPrincipal = Depends(require_write),
    service: ObserverService = Depends(get_observer_service),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
):
    try:
        after = int(last_event_id) if last_event_id is not None else 0
    except ValueError as error:
        raise ExperimentServiceError("LAST_EVENT_ID_INVALID", "续传序号无效。", 422) from error
    events = service.stream(principal.user_id, session_id, after)

    def encode():
        if not events:
            yield ": heartbeat\n\n"
        for event in events:
            payload = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
            yield f"id: {event['sequence']}\nevent: intervention\ndata: {payload}\n\n"

    return StreamingResponse(
        encode(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post(
    "/sessions/{session_id}/interventions/{candidate_id}/respond",
    response_model=InterventionResponseResult,
)
def respond_to_intervention(
    session_id: UUID,
    candidate_id: UUID,
    payload: InterventionResponseRequest,
    principal: AuthPrincipal = Depends(require_write),
    service: ObserverService = Depends(get_observer_service),
):
    return service.respond(principal.user_id, session_id, candidate_id, payload)
