from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from threading import RLock
from uuid import UUID, uuid4

from pydantic import Field

from ..algorithm import KMeansConfiguration as DomainConfiguration
from ..algorithm import KMeansDomainError, KMeansEngine, KMeansPoint
from ..contracts import (
    ExperimentDataset,
    ExperimentFrame,
    ExperimentSnapshotExport,
    KMeansConfiguration,
)
from ..contracts.common import ContractModel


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
    configuration: KMeansConfiguration


class ExperimentStepRequest(ContractModel):
    experiment_id: UUID
    expected_version: int = Field(ge=1)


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
    configuration: KMeansConfiguration
    engine: KMeansEngine
    version: int
    frames: list[ExperimentFrame]


def _domain_configuration(configuration: KMeansConfiguration) -> DomainConfiguration:
    return DomainConfiguration(
        k=configuration.k,
        initialization=configuration.initialization,
        max_iterations=configuration.max_iterations,
        tolerance=configuration.tolerance,
    )


def _domain_points(dataset: ExperimentDataset) -> list[KMeansPoint]:
    return [KMeansPoint(id=point.id, x=point.x, y=point.y) for point in dataset.points]


class ExperimentStore:
    """Single-process store; persistence and authentication remain future tasks."""

    def __init__(self) -> None:
        self._records: dict[UUID, _ExperimentRecord] = {}
        self._idempotency: dict[str, tuple[str, ExperimentSnapshotExport]] = {}
        self._lock = RLock()

    def initialize(
        self, request: InitializeExperimentRequest, idempotency_key: str
    ) -> ExperimentSnapshotExport:
        if not idempotency_key.strip():
            raise ExperimentServiceError(
                "IDEMPOTENCY_KEY_REQUIRED", "必须提供 Idempotency-Key。", 400
            )
        fingerprint = hashlib.sha256(
            json.dumps(
                request.model_dump(mode="json", by_alias=True), sort_keys=True
            ).encode("utf-8")
        ).hexdigest()
        with self._lock:
            previous = self._idempotency.get(idempotency_key)
            if previous:
                if previous[0] != fingerprint:
                    raise ExperimentServiceError(
                        "IDEMPOTENCY_KEY_CONFLICT",
                        "同一 Idempotency-Key 不能复用不同请求。",
                        409,
                    )
                return previous[1]
            experiment_id = uuid4()
            try:
                engine = KMeansEngine(
                    _domain_points(request.dataset),
                    _domain_configuration(request.configuration),
                    request.random_seed,
                )
            except KMeansDomainError as error:
                raise ExperimentServiceError(
                    error.code, error.message, 422, error.details
                ) from error
            frame = self._make_frame(
                experiment_id,
                request.dataset,
                request.preprocess_version,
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
                configuration=request.configuration,
                engine=engine,
                version=1,
                frames=[frame],
            )
            self._records[experiment_id] = record
            snapshot = self._snapshot(record)
            self._idempotency[idempotency_key] = (fingerprint, snapshot)
            return snapshot

    def step(self, request: ExperimentStepRequest) -> ExperimentStepResponse:
        with self._lock:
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
                record.configuration,
                record.version,
                payload,
            )
            record.frames.append(frame)
            return ExperimentStepResponse(version=record.version, frame=frame)

    def run(self, request: ExperimentStepRequest) -> RunExperimentResponse:
        with self._lock:
            record = self._record(request.experiment_id)
            self._check_version(record, request.expected_version)
            try:
                payloads = record.engine.run_until_terminal()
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
                    record.configuration,
                    record.version,
                    payload,
                )
                for payload in payloads
            ]
            record.frames.extend(frames)
            final_payload = payloads[-1]
            return RunExperimentResponse(
                version=record.version,
                frames=frames,
                converged=bool(final_payload.get("converged", False)),
                termination_reason=str(final_payload.get("terminationReason", "unknown")),
            )

    def reset(self, request: ExperimentStepRequest) -> ExperimentStepResponse:
        with self._lock:
            record = self._record(request.experiment_id)
            self._check_version(record, request.expected_version)
            record.engine = KMeansEngine(
                _domain_points(record.dataset),
                _domain_configuration(record.configuration),
                record.random_seed,
                auto_initialize=False,
            )
            record.version += 1
            frame = self._make_frame(
                record.experiment_id,
                record.dataset,
                record.preprocess_version,
                record.configuration,
                record.version,
                record.engine.idle_frame(),
            )
            record.frames.append(frame)
            return ExperimentStepResponse(version=record.version, frame=frame)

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
        configuration: KMeansConfiguration,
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
            algorithm="kmeans",
            configuration=configuration.model_dump(mode="json", by_alias=True),
            step_index=int(payload.get("iteration", 0)),
            object_ids=object_ids,
            terminal=phase == "converged",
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
            algorithm="kmeans",
            configuration=record.configuration.model_dump(mode="json", by_alias=True),
            frames=record.frames.copy(),
        )
