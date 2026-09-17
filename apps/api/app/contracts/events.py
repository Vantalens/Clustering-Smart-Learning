from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, field_validator

from .common import (
    ContractModel,
    JsonObject,
    VersionedContractModel,
    ensure_unique,
    validate_json_value,
)

AnimationState = Literal["idle", "playing", "paused"]
LearningEventSource = Literal["student", "system", "ai"]

_FORBIDDEN_PAYLOAD_KEYS = {
    "password",
    "accesstoken",
    "refreshtoken",
    "apikey",
    "keystrokes",
    "rawkeystrokes",
    "unsenttext",
    "screenshot",
    "screenrecording",
    "audiorecording",
}


def _normalized_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _reject_forbidden_keys(value: object, *, path: str = "payload") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if _normalized_key(key) in _FORBIDDEN_PAYLOAD_KEYS:
                raise ValueError(f"{path}.{key} 是禁止采集字段")
            _reject_forbidden_keys(item, path=f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _reject_forbidden_keys(item, path=f"{path}[{index}]")


class ViewState(ContractModel):
    route: Annotated[str, Field(min_length=1, max_length=512)]
    visible: bool
    focused_panel: str | None
    selected_object_ids: list[str]
    animation_state: AnimationState
    typing: bool

    @field_validator("selected_object_ids")
    @classmethod
    def selected_ids_must_be_unique(cls, values: list[str]) -> list[str]:
        return ensure_unique(values, field_name="selectedObjectIds")


class LearningEvent(VersionedContractModel):
    event_id: UUID
    session_id: UUID
    sequence: Annotated[int, Field(ge=1)]
    client_time: AwareDatetime
    event_type: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")]
    target: str | None
    payload: JsonObject
    experiment_version: Annotated[int, Field(ge=1)] | None
    view_state: ViewState
    source: LearningEventSource

    @field_validator("client_time")
    @classmethod
    def client_time_must_be_utc(cls, value: datetime) -> datetime:
        if value.utcoffset() is None or value.utcoffset().total_seconds() != 0:
            raise ValueError("clientTime 必须使用 UTC 时区")
        return value

    @field_validator("payload")
    @classmethod
    def payload_must_be_safe_json(cls, value: JsonObject) -> JsonObject:
        validate_json_value(value)
        _reject_forbidden_keys(value)
        return value
