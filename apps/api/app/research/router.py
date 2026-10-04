from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Request

from ..auth.router import get_principal, require_write
from ..auth.service import AuthError, AuthPrincipal
from .service import DataDeletionRequest, ResearchConsentRequest, ResearchService

router = APIRouter(prefix="/api/v1", tags=["research"])


def get_research_service(request: Request) -> ResearchService:
    service = getattr(request.app.state, "research_service", None)
    if service is None:
        raise AuthError("PERSISTENCE_REQUIRED", "研究设置仅在持久化模式下可用。", 503)
    return service


@router.get("/research-consent")
def research_consent(
    principal: AuthPrincipal = Depends(get_principal),
    service: ResearchService = Depends(get_research_service),
):
    return service.get_consent(principal.user_id)


@router.put("/research-consent")
def update_research_consent(
    payload: ResearchConsentRequest,
    principal: AuthPrincipal = Depends(require_write),
    service: ResearchService = Depends(get_research_service),
):
    return service.put_consent(principal.user_id, payload)


@router.post("/account/data-deletion-requests")
def request_data_deletion(
    payload: DataDeletionRequest,
    principal: AuthPrincipal = Depends(require_write),
    service: ResearchService = Depends(get_research_service),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    return service.request_deletion(principal.user_id, payload, idempotency_key or "")
