from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from .common import ContractModel

EvidenceCategory = Literal["prediction", "explanation", "operation", "practice", "transfer"]
EvidenceSource = Literal["program_check", "approved_challenge"]
ReviewReason = Literal["review_foundations", "reinforce", "maintain"]


class VerifiedEvidence(ContractModel):
    """Internal input from a deterministic, reviewed assessment path; never an HTTP body."""

    category: EvidenceCategory
    score: float = Field(ge=0, le=1, allow_inf_nan=False)
    assisted: bool = False
    source_kind: EvidenceSource
    source_id: UUID
    source_version: str = Field(min_length=1, max_length=64)


class MasteryInterval(ContractModel):
    lower: float = Field(ge=0, le=1)
    upper: float = Field(ge=0, le=1)
    rules_version: str
    evidence_ids: list[UUID]
    reason: str

    @model_validator(mode="after")
    def ordered_interval(self) -> MasteryInterval:
        if self.lower > self.upper:
            raise ValueError("掌握区间下界不能高于上界")
        return self


class LearningNode(ContractModel):
    id: str
    label: str
    prerequisite_ids: list[str]
    content_status: Literal["pending_review"] = "pending_review"
    mastery: MasteryInterval | None


class LearningMapResponse(ContractModel):
    catalog_version: str
    nodes: list[LearningNode]


class ReviewItem(ContractModel):
    id: UUID
    knowledge_node_id: str
    due_at: AwareDatetime
    reason: ReviewReason


class ReviewPage(ContractModel):
    items: list[ReviewItem]
    next_cursor: str | None
