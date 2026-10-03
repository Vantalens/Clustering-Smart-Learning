from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from threading import RLock
from typing import cast
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from ..algorithm import AgglomerativeConfiguration as DomainAgglomerativeConfiguration
from ..algorithm import (
    AgglomerativeEngine,
    DBSCANEngine,
    FuzzyCMeansEngine,
    GMMEngine,
    KMeansDomainError,
    KMeansEngine,
    KMeansPoint,
    SpectralEngine,
)
from ..algorithm import DBSCANConfiguration as DomainDBSCANConfiguration
from ..algorithm import FuzzyCMeansConfiguration as DomainFuzzyCMeansConfiguration
from ..algorithm import GMMConfiguration as DomainGMMConfiguration
from ..algorithm import KMeansConfiguration as DomainKMeansConfiguration
from ..algorithm import SpectralConfiguration as DomainSpectralConfiguration
from ..contracts import (
    AgglomerativeConfiguration,
    DBSCANConfiguration,
    ExperimentDataset,
    ExperimentFrame,
    ExperimentSnapshotExport,
    FuzzyCMeansConfiguration,
    GMMConfiguration,
    KMeansConfiguration,
    SpectralConfiguration,
)
from ..contracts.common import AlgorithmId, ContractModel

AlgorithmConfiguration = (
    KMeansConfiguration
    | DBSCANConfiguration
    | AgglomerativeConfiguration
    | GMMConfiguration
    | SpectralConfiguration
    | FuzzyCMeansConfiguration
)
AlgorithmEngine = (
    KMeansEngine
    | DBSCANEngine
    | AgglomerativeEngine
    | GMMEngine
    | SpectralEngine
    | FuzzyCMeansEngine
)
CONFIGURATION_TYPES = {
    "kmeans": KMeansConfiguration,
    "dbscan": DBSCANConfiguration,
    "agglomerative": AgglomerativeConfiguration,
    "gmm": GMMConfiguration,
    "spectral": SpectralConfiguration,
    "fuzzy_cmeans": FuzzyCMeansConfiguration,
}


class ExperimentServiceError(RuntimeError):
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int,
        details: dict[str, object] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


class InitializeExperimentRequest(ContractModel):
    session_id: UUID
    dataset: ExperimentDataset
    preprocess_version: str = Field(min_length=1, max_length=128, default="none-v1")
    random_seed: int = Field(ge=0, le=2**32 - 1)
    algorithm: AlgorithmId = "kmeans"
    configuration: AlgorithmConfiguration

    @model_validator(mode="before")
    @classmethod
    def parse_algorithm_configuration(cls, value):
        if isinstance(value, dict):
            expected_type = CONFIGURATION_TYPES.get(value.get("algorithm", "kmeans"))
            if expected_type is not None and isinstance(value.get("configuration"), dict):
                return {
                    **value,
                    "configuration": expected_type.model_validate(value["configuration"]),
                }
        return value

    @model_validator(mode="after")
    def point_ids_do_not_collide_with_centers(self) -> "InitializeExperimentRequest":
        expected_type = CONFIGURATION_TYPES[self.algorithm]
        if not isinstance(self.configuration, expected_type):
            raise ValueError("configuration 与 algorithm 不匹配")
        if self.algorithm != "kmeans":
            return self
        center_ids = {f"c{index}" for index in range(1, self.configuration.k + 1)}
        collisions = sorted(
            point.id for point in self.dataset.points if point.id in center_ids
        )
        if collisions:
            raise ValueError(
                "点 ID 不能与生成的中心 ID 冲突：" + ", ".join(collisions)
            )
        return self


class ExperimentStepRequest(ContractModel):
    experiment_id: UUID
    expected_version: int = Field(ge=1)


class RunExperimentRequest(ExperimentStepRequest):
    max_frames: int | None = Field(default=None, ge=1, le=100)


class ExperimentStepResponse(ContractModel):
    version: int
    frame: ExperimentFrame


class RunExperimentResponse(ContractModel):
    version: int
    frames: list[ExperimentFrame]
    converged: bool
    termination_reason: str


@dataclass
class _ExperimentRecord:
    experiment_id: UUID
    session_id: UUID
    dataset: ExperimentDataset
    preprocess_version: str
    random_seed: int
    algorithm: AlgorithmId
    configuration: AlgorithmConfiguration
    engine: AlgorithmEngine
    version: int
    frames: list[ExperimentFrame]


def _domain_points(dataset: ExperimentDataset) -> list[KMeansPoint]:
    return [KMeansPoint(id=point.id, x=point.x, y=point.y) for point in dataset.points]


def _domain_configuration(configuration: KMeansConfiguration) -> DomainKMeansConfiguration:
    return DomainKMeansConfiguration(
        k=configuration.k,
        initialization=configuration.initialization,
        max_iterations=configuration.max_iterations,
        tolerance=configuration.tolerance,
        initial_centers=(
            tuple(
                KMeansPoint(id=center.id, x=center.x, y=center.y)
                for center in configuration.initial_centers
            )
            if configuration.initial_centers is not None
            else None
        ),
    )


def _engine(
    dataset: ExperimentDataset,
    configuration: AlgorithmConfiguration,
    random_seed: int,
    *,
    auto_initialize: bool = True,
) -> AlgorithmEngine:
    points = _domain_points(dataset)
    if isinstance(configuration, KMeansConfiguration):
        return KMeansEngine(
            points,
            _domain_configuration(configuration),
            random_seed,
            auto_initialize=auto_initialize,
        )
    if isinstance(configuration, DBSCANConfiguration):
        return DBSCANEngine(
            points,
            DomainDBSCANConfiguration(
                eps=configuration.eps, min_samples=configuration.min_samples
            ),
        )
    if isinstance(configuration, AgglomerativeConfiguration):
        return AgglomerativeEngine(
            points,
            DomainAgglomerativeConfiguration(k=configuration.k, linkage=configuration.linkage),
        )
    if isinstance(configuration, GMMConfiguration):
        return GMMEngine(
            points,
            DomainGMMConfiguration(
                k=configuration.k,
                max_iterations=configuration.max_iterations,
                tolerance=configuration.tolerance,
                regularization=configuration.regularization,
            ),
            random_seed,
        )
    if isinstance(configuration, SpectralConfiguration):
        return SpectralEngine(
            points,
            DomainSpectralConfiguration(
                k=configuration.k,
                n_neighbors=configuration.n_neighbors,
                sigma=configuration.sigma,
                max_iterations=configuration.max_iterations,
            ),
            random_seed,
        )
    return FuzzyCMeansEngine(
        points,
        DomainFuzzyCMeansConfiguration(
            k=configuration.k,
            fuzzifier=configuration.fuzzifier,
            max_iterations=configuration.max_iterations,
            tolerance=configuration.tolerance,
        ),
        random_seed,
    )


class ExperimentStore:
    """Single-process algorithm store for isolated tests and local demos."""

    def __init__(self) -> None:
        self._records: dict[UUID, _ExperimentRecord] = {}
        self._idempotency: dict[str, tuple[str, object]] = {}
        self._lock = RLock()

    def get_snapshot(self, experiment_id: UUID) -> ExperimentSnapshotExport:
        with self._lock:
            return self._snapshot(self._record(experiment_id))

    @staticmethod
    def _fingerprint(operation: str, request: object) -> str:
        if isinstance(request, ContractModel):
            body = request.model_dump(mode="json", by_alias=True)
        else:  # pragma: no cover - all current mutation requests are Pydantic models
            body = request
        return hashlib.sha256(
            json.dumps({"operation": operation, "request": body}, sort_keys=True).encode(
                "utf-8"
            )
        ).hexdigest()

    @staticmethod
    def _require_idempotency_key(idempotency_key: str) -> str:
        if not idempotency_key.strip():
            raise ExperimentServiceError(
                "IDEMPOTENCY_KEY_REQUIRED", "必须提供 Idempotency-Key。", 400
            )
        return idempotency_key

    def _cached_mutation(self, idempotency_key: str, fingerprint: str) -> object | None:
        previous = self._idempotency.get(idempotency_key)
        if previous:
            if previous[0] != fingerprint:
                raise ExperimentServiceError(
                    "IDEMPOTENCY_KEY_CONFLICT",
                    "同一 Idempotency-Key 不能复用不同请求。",
                    409,
                )
            return previous[1]
        return None

    def _store_mutation(
        self, idempotency_key: str, fingerprint: str, response: object
    ) -> None:
        self._idempotency[idempotency_key] = (fingerprint, response)

    def initialize(
        self, request: InitializeExperimentRequest, idempotency_key: str
    ) -> ExperimentSnapshotExport:
        idempotency_key = self._require_idempotency_key(idempotency_key)
        fingerprint = self._fingerprint("initialize", request)
        with self._lock:
            cached = self._cached_mutation(idempotency_key, fingerprint)
            if cached is not None:
                return cast(ExperimentSnapshotExport, cached)
            experiment_id = uuid4()
            try:
                engine = _engine(request.dataset, request.configuration, request.random_seed)
            except KMeansDomainError as error:
                raise ExperimentServiceError(
                    error.code, error.message, 422, error.details
                ) from error
            frame = self._make_frame(
                experiment_id,
                request.dataset,
                request.preprocess_version,
                request.algorithm,
                request.configuration,
                1,
                engine.current_frame(),
            )
            record = _ExperimentRecord(
                experiment_id=experiment_id,
                session_id=request.session_id,
                dataset=request.dataset,
                preprocess_version=request.preprocess_version,
                random_seed=request.random_seed,
                algorithm=request.algorithm,
                configuration=request.configuration,
                engine=engine,
                version=1,
                frames=[frame],
            )
            self._records[experiment_id] = record
            snapshot = self._snapshot(record)
            self._store_mutation(idempotency_key, fingerprint, snapshot)
            return snapshot

    def step(
        self, request: ExperimentStepRequest, idempotency_key: str
    ) -> ExperimentStepResponse:
        idempotency_key = self._require_idempotency_key(idempotency_key)
        fingerprint = self._fingerprint("step", request)
        with self._lock:
            cached = self._cached_mutation(idempotency_key, fingerprint)
            if cached is not None:
                return cast(ExperimentStepResponse, cached)
            record = self._record(request.experiment_id)
            self._check_version(record, request.expected_version)
            try:
                payload = record.engine.step()
            except KMeansDomainError as error:
                raise ExperimentServiceError(
                    error.code, error.message, 409, error.details
                ) from error
            record.version += 1
            frame = self._make_frame(
                record.experiment_id,
                record.dataset,
                record.preprocess_version,
                record.algorithm,
                record.configuration,
                record.version,
                payload,
            )
            record.frames.append(frame)
            response = ExperimentStepResponse(version=record.version, frame=frame)
            self._store_mutation(idempotency_key, fingerprint, response)
            return response

    def run(
        self, request: RunExperimentRequest, idempotency_key: str
    ) -> RunExperimentResponse:
        idempotency_key = self._require_idempotency_key(idempotency_key)
        fingerprint = self._fingerprint("run", request)
        with self._lock:
            cached = self._cached_mutation(idempotency_key, fingerprint)
            if cached is not None:
                return cast(RunExperimentResponse, cached)
            record = self._record(request.experiment_id)
            self._check_version(record, request.expected_version)
            try:
                if record.engine.terminal:
                    raise KMeansDomainError(
                        "STATE_TRANSITION_CONFLICT", "实验已经终止，不能重复运行。"
                    )
                max_frames = request.max_frames
                if max_frames is None and record.algorithm != "kmeans":
                    max_frames = 100
                if max_frames is None:
                    payloads = record.engine.run_until_terminal()
                else:
                    payloads = []
                    for _ in range(max_frames):
                        if record.engine.terminal:
                            break
                        payloads.append(record.engine.step())
            except KMeansDomainError as error:
                raise ExperimentServiceError(
                    error.code, error.message, 409, error.details
                ) from error
            record.version += 1
            frames = [
                self._make_frame(
                    record.experiment_id,
                    record.dataset,
                    record.preprocess_version,
                    record.algorithm,
                    record.configuration,
                    record.version,
                    payload,
                )
                for payload in payloads
            ]
            record.frames.extend(frames)
            final_payload = payloads[-1]
            response = RunExperimentResponse(
                version=record.version,
                frames=frames,
                converged=record.engine.terminal,
                termination_reason=(
                    str(final_payload.get("terminationReason", "unknown"))
                    if record.engine.terminal
                    else "frame_limit"
                ),
            )
            self._store_mutation(idempotency_key, fingerprint, response)
            return response

    def reset(
        self, request: ExperimentStepRequest, idempotency_key: str
    ) -> ExperimentStepResponse:
        idempotency_key = self._require_idempotency_key(idempotency_key)
        fingerprint = self._fingerprint("reset", request)
        with self._lock:
            cached = self._cached_mutation(idempotency_key, fingerprint)
            if cached is not None:
                return cast(ExperimentStepResponse, cached)
            record = self._record(request.experiment_id)
            self._check_version(record, request.expected_version)
            record.engine = _engine(
                record.dataset, record.configuration, record.random_seed, auto_initialize=False
            )
            record.version += 1
            frame = self._make_frame(
                record.experiment_id,
                record.dataset,
                record.preprocess_version,
                record.algorithm,
                record.configuration,
                record.version,
                (
                    record.engine.idle_frame()
                    if isinstance(record.engine, KMeansEngine)
                    else record.engine.current_frame()
                ),
            )
            record.frames.append(frame)
            response = ExperimentStepResponse(version=record.version, frame=frame)
            self._store_mutation(idempotency_key, fingerprint, response)
            return response

    def _record(self, experiment_id: UUID) -> _ExperimentRecord:
        record = self._records.get(experiment_id)
        if record is None:
            raise ExperimentServiceError("RESOURCE_NOT_FOUND", "实验不存在或已失效。", 404)
        return record

    @staticmethod
    def _check_version(record: _ExperimentRecord, expected_version: int) -> None:
        if record.version != expected_version:
            raise ExperimentServiceError(
                "EXPERIMENT_VERSION_CONFLICT",
                "实验版本已变化，请刷新后重新提交。",
                409,
                {"currentVersion": record.version},
            )

    @staticmethod
    def _make_frame(
        experiment_id: UUID,
        dataset: ExperimentDataset,
        preprocess_version: str,
        algorithm: AlgorithmId,
        configuration: AlgorithmConfiguration,
        version: int,
        payload: dict[str, object],
    ) -> ExperimentFrame:
        phase = payload.get("phase")
        center_ids = [
            str(center["id"])
            for center in payload.get("centers", [])
            if isinstance(center, dict)
        ]
        object_ids = [
            point.id for point in sorted(dataset.points, key=lambda point: point.id)
        ] + center_ids
        return ExperimentFrame(
            frame_id=uuid4(),
            experiment_id=experiment_id,
            experiment_version=version,
            dataset_version=dataset.dataset_version,
            preprocess_version=preprocess_version,
            algorithm=algorithm,
            configuration=configuration.model_dump(mode="json", by_alias=True, exclude_none=True),
            step_index=int(payload.get("stepIndex", payload.get("iteration", 0))),
            object_ids=object_ids,
            terminal=phase in ("converged", "complete"),
            payload=payload,
        )

    @staticmethod
    def _snapshot(record: _ExperimentRecord) -> ExperimentSnapshotExport:
        return ExperimentSnapshotExport(
            experiment_id=record.experiment_id,
            session_id=record.session_id,
            version=record.version,
            dataset=record.dataset,
            preprocess_version=record.preprocess_version,
            random_seed=record.random_seed,
            algorithm=record.algorithm,
            configuration=record.configuration.model_dump(
                mode="json", by_alias=True, exclude_none=True
            ),
            frames=record.frames.copy(),
        )
