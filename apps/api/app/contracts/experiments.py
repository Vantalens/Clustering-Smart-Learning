from __future__ import annotations

from typing import Annotated
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from .common import (
    AlgorithmId,
    ContractModel,
    JsonObject,
    VersionedContractModel,
    ensure_unique,
    validate_json_value,
)


class Point2D(ContractModel):
    id: Annotated[str, Field(min_length=1, max_length=128)]
    x: float = Field(allow_inf_nan=False)
    y: float = Field(allow_inf_nan=False)


class ExperimentDataset(ContractModel):
    dataset_version: Annotated[str, Field(min_length=1, max_length=128)]
    points: Annotated[list[Point2D], Field(min_length=1, max_length=500)]

    @field_validator("points")
    @classmethod
    def point_ids_must_be_unique(cls, points: list[Point2D]) -> list[Point2D]:
        ensure_unique([point.id for point in points], field_name="points.id")
        return points


class ExperimentFrame(VersionedContractModel):
    frame_id: UUID
    experiment_id: UUID
    experiment_version: Annotated[int, Field(ge=1)]
    dataset_version: Annotated[str, Field(min_length=1, max_length=128)]
    preprocess_version: Annotated[str, Field(min_length=1, max_length=128)]
    algorithm: AlgorithmId
    configuration: JsonObject
    step_index: Annotated[int, Field(ge=0)]
    object_ids: list[str]
    terminal: bool
    payload: JsonObject

    @field_validator("configuration", "payload")
    @classmethod
    def values_must_be_json(cls, value: JsonObject) -> JsonObject:
        validate_json_value(value)
        return value

    @field_validator("object_ids")
    @classmethod
    def object_ids_must_be_unique(cls, values: list[str]) -> list[str]:
        return ensure_unique(values, field_name="objectIds")


class ExperimentSnapshotExport(VersionedContractModel):
    experiment_id: UUID
    session_id: UUID
    version: Annotated[int, Field(ge=1)]
    dataset: ExperimentDataset
    preprocess_version: Annotated[str, Field(min_length=1, max_length=128)]
    random_seed: Annotated[int, Field(ge=0, le=2**32 - 1)]
    algorithm: AlgorithmId
    configuration: JsonObject
    frames: Annotated[list[ExperimentFrame], Field(min_length=1)]

    @field_validator("configuration")
    @classmethod
    def configuration_must_be_json(cls, value: JsonObject) -> JsonObject:
        validate_json_value(value)
        return value

    @model_validator(mode="after")
    def frames_must_match_snapshot(self) -> "ExperimentSnapshotExport":
        for frame in self.frames:
            if frame.experiment_id != self.experiment_id:
                raise ValueError("frame.experimentId 必须匹配快照")
            if frame.experiment_version > self.version:
                raise ValueError("frame.experimentVersion 不能高于快照版本")
            if frame.dataset_version != self.dataset.dataset_version:
                raise ValueError("frame.datasetVersion 必须匹配快照")
            if frame.preprocess_version != self.preprocess_version:
                raise ValueError("frame.preprocessVersion 必须匹配快照")
            if frame.algorithm != self.algorithm:
                raise ValueError("frame.algorithm 必须匹配快照")
        return self
