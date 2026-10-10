from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import Engine, and_, insert, select, update
from sqlalchemy.exc import IntegrityError

from ..contracts.learning import (
    AssessmentAttempt,
    AssessmentOutcome,
    AssessmentRunResult,
    AssessmentTask,
    CompleteAssessmentRequest,
    StartAssessmentRequest,
    VerifiedEvidence,
)
from ..experiments.service import (
    ExperimentServiceError,
    InitializeExperimentRequest,
    RunExperimentRequest,
)
from ..persistence.experiments import PersistentExperimentStore
from ..persistence.schema import learning_assessment_attempts, learning_sessions
from .service import LearningService

TASK = AssessmentTask(
    id="kmeans-assignment-pilot",
    version="program-v1",
    knowledge_node_id="kmeans.assignment",
    title="预测一次 K-Means 分配",
    prediction_prompt="固定中心 c1=(0,0)、c2=(10,0) 时，点 p2=(9,0) 会被分配给哪个中心？",
    prediction_choices=["c1", "c2"],
    explanation_prompt="哪条规则直接支持程序显示的分配结果？",
    explanation_choices=["nearest_center", "largest_cluster", "random_seed"],
)

_DATASET = {
    "datasetVersion": "kmeans-assignment-pilot-v1",
    "points": [
        {"id": "p1", "x": 1, "y": 0},
        {"id": "p2", "x": 9, "y": 0},
        {"id": "p3", "x": 2, "y": 0},
    ],
}
_CONFIGURATION = {
    "k": 2,
    "initialization": "manual",
    "initialCenters": [
        {"id": "c1", "x": 0, "y": 0},
        {"id": "c2", "x": 10, "y": 0},
    ],
}


class AssessmentService:
    def __init__(self, engine: Engine):
        self.engine = engine
        self.experiments = PersistentExperimentStore(engine)
        self.learning = LearningService(engine)

    @staticmethod
    def task(task_id: str) -> AssessmentTask:
        if task_id != TASK.id:
            raise ExperimentServiceError("RESOURCE_NOT_FOUND", "评估任务不存在。", 404)
        return TASK

    @staticmethod
    def _attempt_response(row) -> AssessmentAttempt:
        return AssessmentAttempt(
            attempt_id=row["id"],
            task=TASK,
            experiment_id=row["experiment_id"],
            experiment_version=row["experiment_version"],
            frame_id=row["frame_id"],
            result=AssessmentRunResult.model_validate(row["result"]),
            status=row["status"],
        )

    def start(
        self,
        user_id: UUID,
        task_id: str,
        request: StartAssessmentRequest,
        idempotency_key: str,
    ) -> AssessmentAttempt:
        self.task(task_id)
        if not idempotency_key.strip() or len(idempotency_key) > 96:
            raise ExperimentServiceError(
                "IDEMPOTENCY_KEY_REQUIRED", "必须提供 1–96 位 Idempotency-Key。", 400
            )
        with self.engine.connect() as connection:
            existing = connection.execute(
                select(learning_assessment_attempts).where(
                    and_(
                        learning_assessment_attempts.c.user_id == user_id,
                        learning_assessment_attempts.c.idempotency_key == idempotency_key,
                    )
                )
            ).mappings().first()
            if existing is not None:
                if (
                    existing["task_id"] != task_id
                    or existing["session_id"] != request.session_id
                    or existing["prediction"] != request.prediction
                ):
                    raise ExperimentServiceError(
                        "IDEMPOTENCY_KEY_CONFLICT", "同一幂等键不能复用不同评估提交。", 409
                    )
                return self._attempt_response(existing)
            owned = connection.execute(
                select(learning_sessions.c.id).where(
                    learning_sessions.c.id == request.session_id,
                    learning_sessions.c.user_id == user_id,
                    learning_sessions.c.knowledge_node_id == TASK.knowledge_node_id,
                )
            ).first()
            if owned is None:
                raise ExperimentServiceError(
                    "RESOURCE_NOT_FOUND", "学习会话不存在或无权访问。", 404
                )

        initialized = self.experiments.initialize(
            user_id,
            InitializeExperimentRequest.model_validate(
                {
                    "sessionId": str(request.session_id),
                    "dataset": _DATASET,
                    "randomSeed": 7,
                    "algorithm": "kmeans",
                    "configuration": _CONFIGURATION,
                }
            ),
            f"assessment-init:{idempotency_key}",
        )
        run = self.experiments.run(
            user_id,
            RunExperimentRequest(
                experiment_id=initialized.experiment_id,
                expected_version=initialized.version,
            ),
            f"assessment-run:{idempotency_key}",
        )
        if not run.converged or not run.frames:
            raise ExperimentServiceError(
                "ASSESSMENT_RUN_INCOMPLETE", "固定评估实验未完成，不能生成证据。", 409
            )
        frame = next(
            (candidate for candidate in run.frames if candidate.payload.get("phase") == "assign"),
            None,
        )
        if frame is None:
            raise ExperimentServiceError(
                "ASSESSMENT_RESULT_INVALID", "固定评估缺少第一次分配帧。", 500
            )
        payload = frame.payload
        assignment = next(
            (row for row in payload.get("assignments", []) if row.get("pointId") == "p2"),
            None,
        )
        if assignment is None:
            raise ExperimentServiceError(
                "ASSESSMENT_RESULT_INVALID", "固定评估结果缺少目标点。", 500
            )
        result = AssessmentRunResult(
            target_point_id="p2",
            selected_center_id=assignment["selectedCenterId"],
            squared_distances={
                row["centerId"]: row["squaredDistance"] for row in assignment["distances"]
            },
        )
        attempt_id = uuid4()
        values = {
            "id": attempt_id,
            "user_id": user_id,
            "session_id": request.session_id,
            "task_id": TASK.id,
            "task_version": TASK.version,
            "prediction": request.prediction,
            "prediction_source_id": uuid4(),
            "explanation_source_id": uuid4(),
            "experiment_id": initialized.experiment_id,
            "experiment_version": run.version,
            "frame_id": frame.frame_id,
            "result": result.model_dump(mode="json", by_alias=True),
            "idempotency_key": idempotency_key,
        }
        try:
            with self.engine.begin() as connection:
                connection.execute(insert(learning_assessment_attempts).values(**values))
        except IntegrityError:
            with self.engine.connect() as connection:
                row = connection.execute(
                    select(learning_assessment_attempts).where(
                        learning_assessment_attempts.c.user_id == user_id,
                        learning_assessment_attempts.c.idempotency_key == idempotency_key,
                    )
                ).mappings().one()
            return self._attempt_response(row)
        return AssessmentAttempt(
            attempt_id=attempt_id,
            task=TASK,
            experiment_id=initialized.experiment_id,
            experiment_version=run.version,
            frame_id=frame.frame_id,
            result=result,
            status="awaiting_explanation",
        )

    def complete(
        self, user_id: UUID, attempt_id: UUID, request: CompleteAssessmentRequest
    ) -> AssessmentOutcome:
        timestamp = datetime.now(timezone.utc)
        with self.engine.begin() as connection:
            LearningService._lock_owner(connection, user_id)
            row = connection.execute(
                select(learning_assessment_attempts)
                .where(
                    learning_assessment_attempts.c.id == attempt_id,
                    learning_assessment_attempts.c.user_id == user_id,
                )
                .with_for_update()
            ).mappings().first()
            if row is None:
                raise ExperimentServiceError(
                    "RESOURCE_NOT_FOUND", "评估尝试不存在或无权访问。", 404
                )
            if row["task_id"] != TASK.id or row["task_version"] != TASK.version:
                raise ExperimentServiceError(
                    "ASSESSMENT_VERSION_CONFLICT", "评估任务版本已变化，请重新开始。", 409
                )
            if row["status"] == "completed" and row["explanation"] != request.explanation:
                raise ExperimentServiceError(
                    "ASSESSMENT_ALREADY_COMPLETED", "评估已完成，不能修改解释。", 409
                )
            result = AssessmentRunResult.model_validate(row["result"])
            prediction_score = 1.0 if row["prediction"] == result.selected_center_id else 0.0
            nearest_center = min(result.squared_distances, key=result.squared_distances.__getitem__)
            explanation_score = 1.0 if (
                request.explanation == "nearest_center"
                and nearest_center == result.selected_center_id
            ) else 0.0
            prediction_id = self.learning.record_verified_evidence_in_transaction(
                connection,
                user_id,
                TASK.knowledge_node_id,
                VerifiedEvidence(
                    category="prediction",
                    score=prediction_score,
                    assisted=False,
                    source_kind="program_check",
                    source_id=row["prediction_source_id"],
                    source_version=TASK.version,
                ),
                now=timestamp,
                recompute=False,
            )
            explanation_id = self.learning.record_verified_evidence_in_transaction(
                connection,
                user_id,
                TASK.knowledge_node_id,
                VerifiedEvidence(
                    category="explanation",
                    score=explanation_score,
                    assisted=False,
                    source_kind="program_check",
                    source_id=row["explanation_source_id"],
                    source_version=TASK.version,
                ),
                now=timestamp,
                recompute=False,
            )
            self.learning._recompute(
                connection, user_id, TASK.knowledge_node_id, "assessment_completed", timestamp
            )
            connection.execute(
                update(learning_assessment_attempts)
                .where(learning_assessment_attempts.c.id == attempt_id)
                .values(
                    explanation=request.explanation,
                    prediction_score=prediction_score,
                    explanation_score=explanation_score,
                    status="completed",
                    completed_at=timestamp,
                )
            )
        node = next(
            item for item in self.learning.learning_map(user_id).nodes
            if item.id == TASK.knowledge_node_id
        )
        review = next(
            (
                item for item in self.learning.reviews(user_id).items
                if item.knowledge_node_id == TASK.knowledge_node_id
            ),
            None,
        )
        return AssessmentOutcome(
            attempt_id=attempt_id,
            prediction_score=prediction_score,
            explanation_score=explanation_score,
            evidence_ids=[prediction_id, explanation_id],
            mastery=node.mastery,
            review=review,
        )
