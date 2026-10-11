from __future__ import annotations

from typing import TypeVar
from uuid import UUID, uuid4

from sqlalchemy import Engine, and_, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from ..algorithm import KMeansDomainError, KMeansEngine
from ..contracts import (
    ExperimentDataset,
    ExperimentFrame,
    ExperimentSnapshotExport,
)
from ..experiments.service import (
    CONFIGURATION_TYPES,
    ExperimentServiceError,
    ExperimentStepRequest,
    ExperimentStepResponse,
    ExperimentStore,
    InitializeExperimentRequest,
    RunExperimentRequest,
    RunExperimentResponse,
    _engine,
)
from .schema import (
    experiment_commands,
    experiment_frames,
    experiments,
    idempotency_records,
    learning_sessions,
)

ResponseType = TypeVar(
    "ResponseType", ExperimentSnapshotExport, ExperimentStepResponse, RunExperimentResponse
)


class PersistentExperimentStore:
    """Owner-scoped K-Means commands, frames and idempotency in one DB transaction."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    @staticmethod
    def _key_and_hash(operation: str, request: object, key: str) -> tuple[str, bytes]:
        if not key.strip() or len(key) > 128:
            raise ExperimentServiceError(
                "IDEMPOTENCY_KEY_REQUIRED", "必须提供 1–128 位 Idempotency-Key。", 400
            )
        return key, bytes.fromhex(ExperimentStore._fingerprint(operation, request))

    @staticmethod
    def _cached(
        connection, user_id: UUID, key: str, digest: bytes, response_type: type[ResponseType]
    ):
        row = connection.execute(
            select(idempotency_records.c.request_hash, idempotency_records.c.response).where(
                and_(idempotency_records.c.user_id == user_id, idempotency_records.c.key == key)
            )
        ).first()
        if row is None:
            return None
        if row.request_hash != digest:
            raise ExperimentServiceError(
                "IDEMPOTENCY_KEY_CONFLICT", "同一 Idempotency-Key 不能复用不同请求。", 409
            )
        return response_type.model_validate(row.response)

    @staticmethod
    def _save_idempotency(connection, user_id: UUID, key: str, digest: bytes, response) -> None:
        connection.execute(
            insert(idempotency_records).values(
                id=uuid4(),
                user_id=user_id,
                key=key,
                request_hash=digest,
                response=response.model_dump(mode="json", by_alias=True),
            )
        )

    @staticmethod
    def _save_frame(
        connection, experiment_id: UUID, version: int, frame_order: int, frame: ExperimentFrame
    ) -> None:
        connection.execute(
            insert(experiment_frames).values(
                id=frame.frame_id,
                experiment_id=experiment_id,
                experiment_version=version,
                frame_order=frame_order,
                step_index=frame.step_index,
                frame=frame.model_dump(mode="json", by_alias=True),
            )
        )

    @staticmethod
    def _save_command(
        connection,
        experiment_id: UUID,
        version: int,
        operation: str,
        request,
        response,
        *,
        metadata: dict | None = None,
    ) -> None:
        stored_response = response.model_dump(mode="json", by_alias=True)
        if metadata:
            # Step/run/reset responses carry frames only; persist the version's frozen
            # configuration and dataset so historical Tutor anchors stay verifiable.
            stored_response = {**stored_response, **metadata}
        connection.execute(
            insert(experiment_commands).values(
                id=uuid4(),
                experiment_id=experiment_id,
                version=version,
                operation=operation,
                request=request.model_dump(mode="json", by_alias=True),
                response=stored_response,
            )
        )

    def initialize(
        self, user_id: UUID, request: InitializeExperimentRequest, idempotency_key: str
    ) -> ExperimentSnapshotExport:
        key, digest = self._key_and_hash("initialize", request, idempotency_key)
        try:
            with self.engine.begin() as connection:
                cached = self._cached(connection, user_id, key, digest, ExperimentSnapshotExport)
                if cached is not None:
                    return cached
                session = connection.execute(
                    select(learning_sessions.c.id).where(
                        and_(
                            learning_sessions.c.id == request.session_id,
                            learning_sessions.c.user_id == user_id,
                        )
                    )
                ).first()
                if session is None:
                    raise ExperimentServiceError(
                        "RESOURCE_NOT_FOUND", "学习会话不存在或无权访问。", 404
                    )
                try:
                    engine = _engine(request.dataset, request.configuration, request.random_seed)
                except KMeansDomainError as error:
                    raise ExperimentServiceError(
                        error.code, error.message, 422, error.details
                    ) from error
                experiment_id = uuid4()
                frame = ExperimentStore._make_frame(
                    experiment_id,
                    request.dataset,
                    request.preprocess_version,
                    request.algorithm,
                    request.configuration,
                    1,
                    engine.current_frame(),
                )
                snapshot = ExperimentSnapshotExport(
                    experiment_id=experiment_id,
                    session_id=request.session_id,
                    version=1,
                    dataset=request.dataset,
                    preprocess_version=request.preprocess_version,
                    random_seed=request.random_seed,
                    algorithm=request.algorithm,
                    configuration=request.configuration.model_dump(
                        mode="json", by_alias=True, exclude_none=True
                    ),
                    frames=[frame],
                )
                connection.execute(
                    insert(experiments).values(
                        id=experiment_id,
                        user_id=user_id,
                        session_id=request.session_id,
                        algorithm=request.algorithm,
                        dataset=request.dataset.model_dump(mode="json", by_alias=True),
                        configuration=request.configuration.model_dump(
                            mode="json", by_alias=True, exclude_none=True
                        ),
                        preprocess_version=request.preprocess_version,
                        random_seed=request.random_seed,
                        current_version=1,
                    )
                )
                self._save_frame(connection, experiment_id, 1, 0, frame)
                self._save_command(connection, experiment_id, 1, "initialize", request, snapshot)
                self._save_idempotency(connection, user_id, key, digest, snapshot)
                return snapshot
        except IntegrityError:
            return self._after_unique_race(user_id, key, digest, ExperimentSnapshotExport)

    def _after_unique_race(
        self, user_id: UUID, key: str, digest: bytes, response_type: type[ResponseType]
    ) -> ResponseType:
        with self.engine.connect() as connection:
            cached = self._cached(connection, user_id, key, digest, response_type)
        if cached is None:
            raise ExperimentServiceError("DATABASE_CONFLICT", "并发写入冲突，请重试。", 409)
        return cached

    @staticmethod
    def _record(connection, user_id: UUID, experiment_id: UUID, *, lock: bool = True):
        query = select(experiments).where(
            and_(experiments.c.id == experiment_id, experiments.c.user_id == user_id)
        )
        if lock:
            query = query.with_for_update()
        row = (
            connection.execute(query)
            .mappings()
            .first()
        )
        if row is None:
            raise ExperimentServiceError("RESOURCE_NOT_FOUND", "实验不存在或无权访问。", 404)
        return row

    @staticmethod
    def _frames(connection, experiment_id: UUID) -> list[ExperimentFrame]:
        rows = connection.execute(
            select(experiment_frames.c.frame)
            .where(experiment_frames.c.experiment_id == experiment_id)
            .order_by(experiment_frames.c.experiment_version, experiment_frames.c.frame_order)
        ).scalars()
        return [ExperimentFrame.model_validate(frame) for frame in rows]

    @staticmethod
    def _engine(connection, row):
        dataset = ExperimentDataset.model_validate(row["dataset"])
        configuration_type = CONFIGURATION_TYPES.get(row["algorithm"])
        if configuration_type is None:
            raise ExperimentServiceError("STATE_CORRUPT", "实验算法类型无效。", 500)
        configuration = configuration_type.model_validate(row["configuration"])
        engine = _engine(dataset, configuration, row["random_seed"])
        # Replay needs the committed frame count, not each historical frame's full JSON payload.
        # Project the array length in the database to keep long histories off the wire.
        frame_count = (
            func.jsonb_array_length(experiment_commands.c.response["frames"])
            if connection.dialect.name == "postgresql"
            else func.json_array_length(experiment_commands.c.response, "$.frames")
        )
        commands = connection.execute(
            select(experiment_commands.c.operation, frame_count.label("frame_count"))
            .where(experiment_commands.c.experiment_id == row["id"])
            .order_by(experiment_commands.c.version)
        )
        for command in commands:
            if command.operation == "initialize":
                continue
            if command.operation == "reset":
                engine = _engine(
                    dataset, configuration, row["random_seed"], auto_initialize=False
                )
            elif command.operation == "step":
                engine.step()
            elif command.operation == "run":
                if not isinstance(command.frame_count, int) or command.frame_count < 1:
                    raise ExperimentServiceError("STATE_CORRUPT", "运行命令帧计数无效。", 500)
                for _ in range(command.frame_count):
                    engine.step()
            else:
                raise ExperimentServiceError("STATE_CORRUPT", "实验命令类型无效。", 500)
        latest = connection.execute(
            select(experiment_frames.c.frame)
            .where(experiment_frames.c.experiment_id == row["id"])
            .order_by(
                experiment_frames.c.experiment_version.desc(),
                experiment_frames.c.frame_order.desc(),
            )
            .limit(1)
        ).scalar_one_or_none()
        if latest is None or latest.get("payload") != engine.current_frame():
            raise ExperimentServiceError("STATE_CORRUPT", "实验快照与命令不一致。", 500)
        return engine

    def _mutate(
        self,
        operation: str,
        user_id: UUID,
        request: ExperimentStepRequest | RunExperimentRequest,
        idempotency_key: str,
        response_type: type[ResponseType],
    ) -> ResponseType:
        key, digest = self._key_and_hash(operation, request, idempotency_key)
        try:
            with self.engine.begin() as connection:
                cached = self._cached(connection, user_id, key, digest, response_type)
                if cached is not None:
                    return cached
                row = self._record(connection, user_id, request.experiment_id)
                if row["current_version"] != request.expected_version:
                    raise ExperimentServiceError(
                        "EXPERIMENT_VERSION_CONFLICT",
                        "实验版本已变化，请刷新后重新提交。",
                        409,
                        {"currentVersion": row["current_version"]},
                    )
                dataset = ExperimentDataset.model_validate(row["dataset"])
                configuration_type = CONFIGURATION_TYPES.get(row["algorithm"])
                if configuration_type is None:
                    raise ExperimentServiceError("STATE_CORRUPT", "实验算法类型无效。", 500)
                configuration = configuration_type.model_validate(row["configuration"])
                engine = self._engine(connection, row)
                version = request.expected_version + 1
                try:
                    if operation == "step":
                        payload = engine.step()
                        frame = ExperimentStore._make_frame(
                            request.experiment_id,
                            dataset,
                            row["preprocess_version"],
                            row["algorithm"],
                            configuration,
                            version,
                            payload,
                        )
                        response = ExperimentStepResponse(version=version, frame=frame)
                        frames = [frame]
                    elif operation == "run":
                        if engine.terminal:
                            raise KMeansDomainError(
                                "STATE_TRANSITION_CONFLICT", "实验已经终止，不能重复运行。"
                            )
                        max_frames = (
                            request.max_frames
                            if isinstance(request, RunExperimentRequest)
                            else None
                        )
                        if max_frames is None and row["algorithm"] != "kmeans":
                            max_frames = 100
                        if row["algorithm"] != "kmeans":
                            # maxFrames is an upper bound. Bound total point/frame work as well,
                            # so large datasets can continue in responsive versioned batches.
                            max_frames = min(max_frames, max(1, 16_000 // len(dataset.points)))
                        if max_frames is None:
                            payloads = engine.run_until_terminal()
                        else:
                            payloads = []
                            for _ in range(max_frames):
                                if engine.terminal:
                                    break
                                payloads.append(engine.step())
                        frames = [
                            ExperimentStore._make_frame(
                                request.experiment_id,
                                dataset,
                                row["preprocess_version"],
                                row["algorithm"],
                                configuration,
                                version,
                                payload,
                            )
                            for payload in payloads
                        ]
                        response = RunExperimentResponse(
                            version=version,
                            frames=frames,
                            converged=engine.terminal,
                            termination_reason=(
                                str(payloads[-1].get("terminationReason", "unknown"))
                                if engine.terminal
                                else "frame_limit"
                            ),
                        )
                    elif operation == "reset":
                        engine = _engine(
                            dataset, configuration, row["random_seed"], auto_initialize=False
                        )
                        frame = ExperimentStore._make_frame(
                            request.experiment_id,
                            dataset,
                            row["preprocess_version"],
                            row["algorithm"],
                            configuration,
                            version,
                            engine.idle_frame()
                            if isinstance(engine, KMeansEngine)
                            else engine.current_frame(),
                        )
                        response = ExperimentStepResponse(version=version, frame=frame)
                        frames = [frame]
                    else:
                        raise AssertionError(operation)
                except KMeansDomainError as error:
                    raise ExperimentServiceError(
                        error.code, error.message, 409, error.details
                    ) from error
                connection.execute(
                    update(experiments)
                    .where(experiments.c.id == request.experiment_id)
                    .values(current_version=version)
                )
                # One transactional batch preserves frame order, uniqueness and rollback while
                # avoiding a network round trip for every frame in bounded run commands.
                connection.execute(insert(experiment_frames), [
                    {"id": frame.frame_id, "experiment_id": request.experiment_id,
                     "experiment_version": version, "frame_order": frame_order,
                     "step_index": frame.step_index,
                     "frame": frame.model_dump(mode="json", by_alias=True)}
                    for frame_order, frame in enumerate(frames)
                ])
                self._save_command(
                    connection,
                    request.experiment_id,
                    version,
                    operation,
                    request,
                    response,
                    metadata={
                        "configuration": configuration.model_dump(
                            mode="json", by_alias=True, exclude_none=True
                        ),
                        "dataset": dataset.model_dump(mode="json", by_alias=True),
                    },
                )
                self._save_idempotency(connection, user_id, key, digest, response)
                return response_type.model_validate(response)
        except IntegrityError:
            return self._after_unique_race(user_id, key, digest, response_type)

    def step(
        self, user_id: UUID, request: ExperimentStepRequest, idempotency_key: str
    ) -> ExperimentStepResponse:
        return self._mutate("step", user_id, request, idempotency_key, ExperimentStepResponse)

    def run(
        self, user_id: UUID, request: RunExperimentRequest, idempotency_key: str
    ) -> RunExperimentResponse:
        return self._mutate("run", user_id, request, idempotency_key, RunExperimentResponse)

    def reset(
        self, user_id: UUID, request: ExperimentStepRequest, idempotency_key: str
    ) -> ExperimentStepResponse:
        return self._mutate("reset", user_id, request, idempotency_key, ExperimentStepResponse)

    def get_snapshot(self, user_id: UUID, experiment_id: UUID) -> ExperimentSnapshotExport:
        with self.engine.connect() as connection:
            row = self._record(connection, user_id, experiment_id, lock=False)
            frames = self._frames(connection, experiment_id)
        return ExperimentSnapshotExport(
            experiment_id=experiment_id,
            session_id=row["session_id"],
            version=row["current_version"],
            dataset=ExperimentDataset.model_validate(row["dataset"]),
            preprocess_version=row["preprocess_version"],
            random_seed=row["random_seed"],
            algorithm=row["algorithm"],
            configuration=row["configuration"],
            frames=frames,
        )
