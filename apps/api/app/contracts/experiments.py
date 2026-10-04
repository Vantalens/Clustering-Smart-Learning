from __future__ import annotations

from typing import Annotated, Literal, TypeAlias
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


class KMeansConfiguration(ContractModel):
    k: Annotated[int, Field(ge=1, le=10)]
    initialization: Literal["random", "kmeans++", "manual"] = "kmeans++"
    max_iterations: Annotated[int, Field(ge=1, le=1000)] = 300
    tolerance: float = Field(default=1e-4, ge=0, allow_inf_nan=False)
    initial_centers: list[Point2D] | None = None

    @model_validator(mode="after")
    def validate_initial_centers(self) -> "KMeansConfiguration":
        if self.initialization == "manual":
            if self.initial_centers is None or [center.id for center in self.initial_centers] != [
                f"c{index}" for index in range(1, self.k + 1)
            ]:
                raise ValueError("手动中心必须按 c1 至 cK 提供恰好 K 个坐标")
        elif self.initial_centers is not None:
            raise ValueError("非手动初始化不能提供 initialCenters")
        return self


class DBSCANConfiguration(ContractModel):
    eps: float = Field(gt=0, allow_inf_nan=False)
    min_samples: int = Field(ge=1, le=500)


class AgglomerativeConfiguration(ContractModel):
    k: int = Field(ge=1, le=500)
    linkage: Literal["single", "complete", "average"] = "average"


class GMMConfiguration(ContractModel):
    k: int = Field(ge=1, le=10)
    max_iterations: int = Field(default=100, ge=1, le=300)
    tolerance: float = Field(default=1e-5, ge=0, allow_inf_nan=False)
    regularization: float = Field(default=1e-6, ge=1e-12, le=1, allow_inf_nan=False)


class SpectralConfiguration(ContractModel):
    k: int = Field(ge=1, le=10)
    n_neighbors: int = Field(ge=1, le=20)
    sigma: float = Field(gt=0, allow_inf_nan=False)
    max_iterations: int = Field(default=100, ge=1, le=300)


class FuzzyCMeansConfiguration(ContractModel):
    k: int = Field(ge=1, le=10)
    fuzzifier: float = Field(default=2.0, gt=1, le=5, allow_inf_nan=False)
    max_iterations: int = Field(default=100, ge=1, le=300)
    tolerance: float = Field(default=1e-5, ge=0, allow_inf_nan=False)


class KMeansCenter(ContractModel):
    id: Annotated[str, Field(pattern=r"^c[1-9][0-9]*$")]
    x: float = Field(allow_inf_nan=False)
    y: float = Field(allow_inf_nan=False)
    source_point_id: str | None = None


class KMeansDistance(ContractModel):
    center_id: str
    squared_distance: float = Field(ge=0, allow_inf_nan=False)


class KMeansAssignment(ContractModel):
    point_id: str
    selected_center_id: str
    distances: list[KMeansDistance]


class KMeansIdlePayload(ContractModel):
    phase: Literal["idle"]
    iteration: Literal[0] = 0


class KMeansInitializedPayload(ContractModel):
    phase: Literal["initialized"]
    iteration: Literal[0] = 0
    centers: Annotated[list[KMeansCenter], Field(min_length=1)]


class KMeansAssignPayload(ContractModel):
    phase: Literal["assign"]
    iteration: Annotated[int, Field(ge=1)]
    centers: Annotated[list[KMeansCenter], Field(min_length=1)]
    assignments: Annotated[list[KMeansAssignment], Field(min_length=1)]
    sse: float = Field(ge=0, allow_inf_nan=False)
    labels_changed: bool | None = None


class KMeansReseed(ContractModel):
    center_id: str
    point_id: str
    reason: Literal["farthest_point"]


class KMeansUpdatePayload(ContractModel):
    phase: Literal["update"]
    iteration: Annotated[int, Field(ge=1)]
    centers: Annotated[list[KMeansCenter], Field(min_length=1)]
    assignments: Annotated[list[KMeansAssignment], Field(min_length=1)]
    sse: float = Field(ge=0, allow_inf_nan=False)
    labels_changed: bool | None = None
    center_shifts: Annotated[list[float], Field(min_length=1)]
    max_center_shift: float = Field(ge=0, allow_inf_nan=False)
    empty_cluster_reseeds: list[KMeansReseed] = Field(default_factory=list)


class KMeansConvergedPayload(ContractModel):
    phase: Literal["converged"]
    iteration: Annotated[int, Field(ge=1)]
    centers: Annotated[list[KMeansCenter], Field(min_length=1)]
    assignments: Annotated[list[KMeansAssignment], Field(min_length=1)]
    sse: float = Field(ge=0, allow_inf_nan=False)
    converged: bool
    termination_reason: Literal["labels_stable", "tolerance", "max_iterations"]


KMeansFramePayload: TypeAlias = Annotated[
    KMeansIdlePayload
    | KMeansInitializedPayload
    | KMeansAssignPayload
    | KMeansUpdatePayload
    | KMeansConvergedPayload,
    Field(discriminator="phase"),
]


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
