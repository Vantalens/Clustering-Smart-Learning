from __future__ import annotations

from typing import Annotated, Literal, Union
from uuid import UUID

from pydantic import Field, model_serializer, model_validator

from .common import ContractModel, VersionedContractModel, validate_json_value

MetricId = Literal["inertia", "centroid_shift", "label_changes"]
ExecutionMode = Literal["automatic", "confirmation_required"]


class HighlightPointsAction(ContractModel):
    type: Literal["highlight_points"]
    point_ids: Annotated[list[str], Field(min_length=1)]


class HighlightCentroidsAction(ContractModel):
    type: Literal["highlight_centroids"]
    centroid_ids: Annotated[list[str], Field(min_length=1)]


class ShowDistanceLinesAction(ContractModel):
    type: Literal["show_distance_lines"]
    point_ids: Annotated[list[str], Field(min_length=1)]


class FocusIterationAction(ContractModel):
    type: Literal["focus_iteration"]
    iteration: Annotated[int, Field(ge=0)]


class ShowMetricAction(ContractModel):
    type: Literal["show_metric"]
    metric: MetricId


class PauseAnimationAction(ContractModel):
    type: Literal["pause_animation"]


class CreatePredictionPromptAction(ContractModel):
    type: Literal["create_prediction_prompt"]
    prompt: Annotated[str, Field(min_length=1, max_length=1000)]


class SuggestParameterAction(ContractModel):
    type: Literal["suggest_parameter"]
    name: Annotated[str, Field(min_length=1, max_length=128)]
    value: object
    reason: Annotated[str, Field(min_length=1, max_length=1000)]

    @model_validator(mode="after")
    def value_must_be_json(self) -> "SuggestParameterAction":
        validate_json_value(self.value, path="$.value")
        return self


class SuggestScenarioAction(ContractModel):
    type: Literal["suggest_scenario"]
    scenario_id: Annotated[str, Field(min_length=1, max_length=128)]
    reason: Annotated[str, Field(min_length=1, max_length=1000)]


TeachingActionPayload = Annotated[
    Union[
        HighlightPointsAction,
        HighlightCentroidsAction,
        ShowDistanceLinesAction,
        FocusIterationAction,
        ShowMetricAction,
        PauseAnimationAction,
        CreatePredictionPromptAction,
        SuggestParameterAction,
        SuggestScenarioAction,
    ],
    Field(discriminator="type"),
]

_CONFIRMATION_TYPES = {"suggest_parameter", "suggest_scenario"}


class TeachingAction(VersionedContractModel):
    action_id: UUID
    experiment_id: UUID | None = None
    frame_id: UUID | None = None
    experiment_version: Annotated[int, Field(ge=1)]
    execution_mode: ExecutionMode
    action: TeachingActionPayload

    @model_serializer(mode="wrap")
    def serialize_compatible_anchor(self, handler):
        payload = handler(self)
        for key in ("experimentId", "frameId", "experiment_id", "frame_id"):
            if payload.get(key) is None:
                payload.pop(key, None)
        return payload

    @model_validator(mode="after")
    def execution_mode_must_match_action(self) -> "TeachingAction":
        expected = (
            "confirmation_required" if self.action.type in _CONFIRMATION_TYPES else "automatic"
        )
        if self.execution_mode != expected:
            raise ValueError(f"{self.action.type} 必须使用 executionMode={expected}")
        return self
