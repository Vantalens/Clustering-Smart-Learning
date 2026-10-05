from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from ..auth.router import get_principal
from ..auth.service import AuthError, AuthPrincipal
from ..contracts.learning import LearningMapResponse, ReviewPage
from .service import LearningService

router = APIRouter(prefix="/api/v1", tags=["learning"])


def get_learning_service(request: Request) -> LearningService:
    service = getattr(request.app.state, "learning_service", None)
    if service is None:
        raise AuthError("PERSISTENCE_REQUIRED", "学习状态仅在持久化模式下可用。", 503)
    return service


@router.get("/learning-map", response_model=LearningMapResponse)
def learning_map(
    principal: AuthPrincipal = Depends(get_principal),
    service: LearningService = Depends(get_learning_service),
) -> LearningMapResponse:
    return service.learning_map(principal.user_id)


@router.get("/reviews", response_model=ReviewPage)
def reviews(
    cursor: str | None = None,
    limit: int = 20,
    principal: AuthPrincipal = Depends(get_principal),
    service: LearningService = Depends(get_learning_service),
) -> ReviewPage:
    return service.reviews(principal.user_id, cursor, limit)
