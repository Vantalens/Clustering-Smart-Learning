from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request

from ..auth.router import get_principal, require_write
from ..auth.service import AuthError, AuthPrincipal
from .service import ChallengeService, StartChallenge, SubmitChallenge

router = APIRouter(prefix="/api/v1/challenges", tags=["challenges"])


def service(request: Request) -> ChallengeService:
    result = getattr(request.app.state, "challenge_service", None)
    if result is None:
        raise AuthError("PERSISTENCE_REQUIRED", "学习任务需要持久化模式。", 503)
    return result


@router.get("")
def catalog(actor: AuthPrincipal = Depends(get_principal), svc=Depends(service)):
    return svc.catalog(actor.user_id)


@router.post("/attempts")
def start(
    payload: StartChallenge,
    actor: AuthPrincipal = Depends(require_write),
    svc=Depends(service),
    key: str = Header(default="", alias="Idempotency-Key"),
):
    return svc.start(actor.user_id, payload, key)


@router.get("/attempts/{attempt_id}")
def get(attempt_id: UUID, actor: AuthPrincipal = Depends(get_principal), svc=Depends(service)):
    return svc.get(actor.user_id, attempt_id)


@router.post("/attempts/{attempt_id}/run")
def run(attempt_id: UUID, actor: AuthPrincipal = Depends(require_write), svc=Depends(service)):
    return svc.run(actor.user_id, attempt_id)


@router.post("/attempts/{attempt_id}/submit")
def submit(
    attempt_id: UUID,
    payload: SubmitChallenge,
    actor: AuthPrincipal = Depends(require_write),
    svc=Depends(service),
):
    return svc.submit(actor.user_id, attempt_id, payload)


@router.post("/attempts/{attempt_id}/abandon")
def abandon(attempt_id: UUID, actor: AuthPrincipal = Depends(require_write), svc=Depends(service)):
    return svc.abandon(actor.user_id, attempt_id)
