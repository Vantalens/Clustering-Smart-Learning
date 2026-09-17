from __future__ import annotations

from typing import Annotated, Literal, Union
from uuid import UUID

from pydantic import AnyUrl, Field

from .actions import TeachingAction
from .common import ContractModel, VersionedContractModel


class TextDeltaData(ContractModel):
    text: Annotated[str, Field(min_length=1)]


class CitationData(ContractModel):
    citation_id: Annotated[str, Field(min_length=1, max_length=128)]
    source_id: Annotated[str, Field(min_length=1, max_length=128)]
    title: str | None
    url: AnyUrl | None


class TeachingActionData(ContractModel):
    action: TeachingAction


class UsageData(ContractModel):
    input_tokens: Annotated[int, Field(ge=0)]
    output_tokens: Annotated[int, Field(ge=0)]
    model: str | None


class CompletedData(ContractModel):
    finish_reason: Literal["stop", "length", "cancelled"]
    message_id: UUID | None


class FailedData(ContractModel):
    code: Annotated[str, Field(min_length=1, max_length=128)]
    message: Annotated[str, Field(min_length=1, max_length=1000)]
    retryable: bool


class TutorStreamEventBase(VersionedContractModel):
    event_id: UUID
    turn_id: UUID
    sequence: Annotated[int, Field(ge=1)]
    experiment_version: Annotated[int, Field(ge=1)] | None


class TextDeltaEvent(TutorStreamEventBase):
    type: Literal["text_delta"]
    data: TextDeltaData


class CitationEvent(TutorStreamEventBase):
    type: Literal["citation"]
    data: CitationData


class TeachingActionEvent(TutorStreamEventBase):
    type: Literal["teaching_action"]
    data: TeachingActionData


class UsageEvent(TutorStreamEventBase):
    type: Literal["usage"]
    data: UsageData


class CompletedEvent(TutorStreamEventBase):
    type: Literal["completed"]
    data: CompletedData


class FailedEvent(TutorStreamEventBase):
    type: Literal["failed"]
    data: FailedData


TutorStreamEvent = Annotated[
    Union[
        TextDeltaEvent,
        CitationEvent,
        TeachingActionEvent,
        UsageEvent,
        CompletedEvent,
        FailedEvent,
    ],
    Field(discriminator="type"),
]
