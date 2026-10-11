from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request

from ..auth.router import get_principal, require_write
from ..auth.service import AuthError, AuthPrincipal
from ..contracts.learning import (
    AssessmentAttempt,
    AssessmentOutcome,
    AssessmentTask,
    CompleteAssessmentRequest,
    LearningMapResponse,
    ReviewPage,
    StartAssessmentRequest,
)
from .assessments import AssessmentService
from .service import LearningService

router = APIRouter(prefix="/api/v1", tags=["learning"])


def get_learning_service(request: Request) -> LearningService:
    service = getattr(request.app.state, "learning_service", None)
    if service is None:
        raise AuthError("PERSISTENCE_REQUIRED", "学习状态仅在持久化模式下可用。", 503)
    return service


def get_assessment_service(request: Request) -> AssessmentService:
    service = getattr(request.app.state, "assessment_service", None)
    if service is None:
        raise AuthError("PERSISTENCE_REQUIRED", "学习评估仅在持久化模式下可用。", 503)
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


@router.get("/learning-tasks/{task_id}", response_model=AssessmentTask)
def assessment_task(
    task_id: str,
    _principal: AuthPrincipal = Depends(get_principal),
    service: AssessmentService = Depends(get_assessment_service),
) -> AssessmentTask:
    return service.task(task_id)


@router.post("/learning-tasks/{task_id}/attempts", response_model=AssessmentAttempt)
def start_assessment(
    task_id: str,
    payload: StartAssessmentRequest,
    principal: AuthPrincipal = Depends(require_write),
    service: AssessmentService = Depends(get_assessment_service),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> AssessmentAttempt:
    return service.start(principal.user_id, task_id, payload, idempotency_key or "")


@router.post("/learning-attempts/{attempt_id}/complete", response_model=AssessmentOutcome)
def complete_assessment(
    attempt_id: UUID,
    payload: CompleteAssessmentRequest,
    principal: AuthPrincipal = Depends(require_write),
    service: AssessmentService = Depends(get_assessment_service),
) -> AssessmentOutcome:
    return service.complete(principal.user_id, attempt_id, payload)
