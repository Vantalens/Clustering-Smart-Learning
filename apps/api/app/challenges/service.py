from __future__ import annotations

import os
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field
from sqlalchemy import Engine, insert, select, update

from ..content.service import ContentService, ReleaseCase, digest, reviewed_case
from ..contracts.common import ContractModel
from ..contracts.learning import VerifiedEvidence
from ..contracts.tutor import CompletedEvent
from ..contrast.cases import CaseArm
from ..contrast.verify import CHECKER_VERSION, frame_digest, verify_case
from ..experiments.service import (
    CONFIGURATION_TYPES,
    ExperimentServiceError,
    InitializeExperimentRequest,
    RunExperimentRequest,
)
from ..learning.service import LearningService
from ..persistence.experiments import PersistentExperimentStore
from ..persistence.schema import (
    challenge_attempts,
    content_releases,
    idempotency_records,
    intervention_candidates,
    learning_sessions,
    review_schedules,
    tutor_stream_events,
    tutor_turns,
    users,
)


class StartChallenge(ContractModel):
    session_id: UUID
    release_id: str = Field(min_length=1, max_length=96)
    case_id: str = Field(min_length=1, max_length=32)
    mode: Literal["practice", "assessment"] = "practice"
    prediction: Literal["yes", "no", "insufficient"]


class SubmitChallenge(ContractModel):
    conclusion: Literal["yes", "no", "insufficient"]
    explanation: str = Field(min_length=1, max_length=2000)
    evidence_frame_ids: list[UUID] = Field(min_length=2, max_length=4)


def assessment_active(connection, user_id: UUID) -> bool:
    # Account lock serializes assessment entry and Tutor claim/commit across processes.
    connection.execute(select(users.c.id).where(users.c.id == user_id).with_for_update()).first()
    active = connection.execute(
        select(challenge_attempts.c.id)
        .where(
            challenge_attempts.c.user_id == user_id,
            challenge_attempts.c.mode == "assessment",
            challenge_attempts.c.status.in_(("predicted", "running")),
        )
        .limit(1)
    ).first()
    return active is not None


def require_tutor_allowed(connection, user_id: UUID) -> None:
    if assessment_active(connection, user_id):
        raise ExperimentServiceError(
            "ASSESSMENT_TUTOR_DISABLED", "无辅助测评期间 Tutor 已关闭。", 403
        )


class ChallengeService:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.experiments = PersistentExperimentStore(engine)
        self.learning = LearningService(engine)

    @staticmethod
    def _synthetic(connection, user_id: UUID) -> bool:
        email = connection.execute(select(users.c.email).where(users.c.id == user_id)).scalar_one()
        return (
            os.environ.get("APP_ENV", "local") == "local"
            and os.environ.get("CONTENT_SYNTHETIC_PREVIEW") == "1"
            and email.casefold().endswith(".invalid")
        )

    def catalog(self, user_id: UUID):
        items = []
        with self.engine.connect() as connection:
            synthetic = self._synthetic(connection, user_id)
            rows = connection.execute(
                select(content_releases).where(
                    content_releases.c.status.in_(
                        ("approved", "synthetic") if synthetic else ("approved",)
                    ),
                )
            ).mappings()
            for row in rows:
                for item in row["manifest"]["cases"]:
                    try:
                        case = reviewed_case(ReleaseCase.model_validate(item))
                    except ExperimentServiceError as error:
                        if error.code != "CONTENT_CHANGED":
                            raise
                        continue
                    items.append(
                        {
                            "releaseId": row["id"],
                            "caseId": case.case_id,
                            "title": case.title,
                            "nodeId": item["nodeId"],
                            "predictionPrompt": item["predictionPrompt"],
                            "contentStatus": row["status"],
                            "rubric": item["rubric"],
                        }
                    )
            active = connection.execute(
                select(challenge_attempts.c.id, challenge_attempts.c.case_id,
                       challenge_attempts.c.status)
                .where(
                    challenge_attempts.c.user_id == user_id,
                    challenge_attempts.c.mode == "assessment",
                    challenge_attempts.c.status.in_(("predicted", "running")),
                )
                .order_by(challenge_attempts.c.created_at.desc())
                .limit(1)
            ).mappings().first()
        return {
            "items": items,
            "activeAssessment": {
                "attemptId": str(active["id"]), "caseId": active["case_id"],
                "status": active["status"],
            } if active is not None else None,
            "educationReviewComplete": bool(items)
            and all(item["contentStatus"] == "approved" for item in items),
        }

    @staticmethod
    def _owner(connection, user_id: UUID):
        row = connection.execute(
            select(users.c.id)
            .where(
                users.c.id == user_id,
                users.c.status == "active",
            )
            .with_for_update()
        ).first()
        if row is None:
            raise ExperimentServiceError("RESOURCE_NOT_FOUND", "账号不可用。", 404)

    def _attempt(self, connection, user_id: UUID, attempt_id: UUID):
        row = (
            connection.execute(
                select(challenge_attempts)
                .where(
                    challenge_attempts.c.id == attempt_id,
                    challenge_attempts.c.user_id == user_id,
                )
                .with_for_update()
            )
            .mappings()
            .first()
        )
        if row is None:
            raise ExperimentServiceError("RESOURCE_NOT_FOUND", "学习任务不存在或无权访问。", 404)
        release = (
            connection.execute(
                select(content_releases.c.manifest, content_releases.c.status).where(
                    content_releases.c.id == row["release_id"]
                )
            )
            .mappings()
            .one()
        )
        task = next(
            item for item in release["manifest"]["cases"] if item["caseId"] == row["case_id"]
        )
        return {
            **row,
            "prediction_prompt": task["predictionPrompt"],
            "rubric": task["rubric"],
            "content_status": release["status"],
        }

    def _task(self, connection, user_id: UUID, release_id: str, case_id: str) -> ReleaseCase:
        package = ContentService.visible_release(
            connection, release_id, synthetic_allowed=self._synthetic(connection, user_id)
        )
        task = next((item for item in package.cases if item.case_id == case_id), None)
        if task is None:
            raise ExperimentServiceError("RESOURCE_NOT_FOUND", "案例不在审核版本中。", 404)
        reviewed_case(task)
        return task

    def start(self, user_id: UUID, payload: StartChallenge, key: str):
        if not key.strip() or len(key) > 128:
            raise ExperimentServiceError("IDEMPOTENCY_KEY_REQUIRED", "需要幂等键。", 400)
        fingerprint = bytes.fromhex(digest(payload.model_dump(mode="json", by_alias=True)))
        with self.engine.begin() as connection:
            self._owner(connection, user_id)
            task = self._task(connection, user_id, payload.release_id, payload.case_id)
            cached = (
                connection.execute(
                    select(idempotency_records).where(
                        idempotency_records.c.user_id == user_id,
                        idempotency_records.c.key == key,
                    )
                )
                .mappings()
                .first()
            )
            if cached is not None:
                if cached["request_hash"] != fingerprint:
                    raise ExperimentServiceError(
                        "IDEMPOTENCY_KEY_CONFLICT", "幂等请求不一致。", 409
                    )
                return cached["response"]
            session = (
                connection.execute(
                    select(learning_sessions).where(
                        learning_sessions.c.id == payload.session_id,
                        learning_sessions.c.user_id == user_id,
                    )
                )
                .mappings()
                .first()
            )
            if session is None or session["knowledge_node_id"] != task.node_id:
                raise ExperimentServiceError(
                    "SESSION_NODE_MISMATCH", "任务与本人知识点会话不匹配。", 409
                )
            require_tutor_allowed(connection, user_id)
            if payload.mode == "assessment":
                connection.execute(
                    update(intervention_candidates)
                    .where(
                        intervention_candidates.c.user_id == user_id,
                        intervention_candidates.c.status.in_(("pending", "delivered")),
                    )
                    .values(status="cancelled", responded_at=datetime.now(timezone.utc))
                )
                # Revoke queued/processing turns before releasing the account lock.
                pending = (
                    connection.execute(
                        select(tutor_turns).where(
                            tutor_turns.c.user_id == user_id,
                            tutor_turns.c.status.in_(("queued", "processing")),
                        )
                    )
                    .mappings()
                    .all()
                )
                for turn in pending:
                    event = CompletedEvent(
                        event_id=uuid4(),
                        turn_id=turn["id"],
                        sequence=1,
                        experiment_version=turn["experiment_version"],
                        type="completed",
                        data={"finishReason": "cancelled", "messageId": None},
                    ).model_dump(mode="json", by_alias=True)
                    connection.execute(
                        insert(tutor_stream_events).values(
                            id=UUID(event["eventId"]),
                            turn_id=turn["id"],
                            sequence=1,
                            event=event,
                        )
                    )
                connection.execute(
                    update(tutor_turns)
                    .where(
                        tutor_turns.c.user_id == user_id,
                        tutor_turns.c.status.in_(("queued", "processing")),
                    )
                    .values(
                        status="stopped",
                        generation_token=None,
                        generation_started_at=None,
                        completed_at=datetime.now(timezone.utc),
                    )
                )
            attempt_id = uuid4()
            connection.execute(
                insert(challenge_attempts).values(
                    id=attempt_id,
                    user_id=user_id,
                    session_id=payload.session_id,
                    release_id=payload.release_id,
                    case_id=payload.case_id,
                    mode=payload.mode,
                    prediction=payload.prediction,
                )
            )
            response = {"attemptId": str(attempt_id), "status": "predicted", "mode": payload.mode}
            connection.execute(
                insert(idempotency_records).values(
                    id=uuid4(),
                    user_id=user_id,
                    key=key,
                    request_hash=fingerprint,
                    response=response,
                )
            )
            return response

    @staticmethod
    def _initialization(session_id: UUID, arm: CaseArm):
        raw = asdict(arm.configuration)
        if arm.algorithm == "kmeans" and raw.get("initial_centers") is not None:
            raw["initial_centers"] = list(raw["initial_centers"])
        return InitializeExperimentRequest(
            session_id=session_id,
            dataset={
                "datasetVersion": arm.dataset_version,
                "points": [asdict(point) for point in arm.points],
            },
            algorithm=arm.algorithm,
            configuration=CONFIGURATION_TYPES[arm.algorithm](**raw),
            random_seed=arm.random_seed,
            preprocess_version=arm.preprocess_version,
        )

    def run(self, user_id: UUID, attempt_id: UUID):
        with self.engine.begin() as connection:
            self._owner(connection, user_id)
            attempt = self._attempt(connection, user_id, attempt_id)
            task = self._task(connection, user_id, attempt["release_id"], attempt["case_id"])
            if attempt["result"] is not None:
                return self._present(attempt)
            if attempt["status"] == "abandoned":
                raise ExperimentServiceError("TASK_CLOSED", "任务已结束。", 409)
            case = reviewed_case(task)
        verification = verify_case(case)
        sides = {}
        for side, arm in (("left", case.left), ("right", case.right)):
            prefix = f"challenge:{attempt_id}:{side}"
            initialized = self.experiments.initialize(
                user_id, self._initialization(attempt["session_id"], arm), prefix + ":init"
            )
            version = 1
            for batch in range(20):
                ran = self.experiments.run(
                    user_id,
                    RunExperimentRequest(
                        experiment_id=initialized.experiment_id,
                        expected_version=version,
                        max_frames=100,
                    ),
                    prefix + f":run:{batch}",
                )
                version = ran.version
                if ran.termination_reason != "frame_limit":
                    break
            else:
                raise ExperimentServiceError("CASE_RUN_LIMIT", "案例超出有界运行批次。", 409)
            snapshot = self.experiments.get_snapshot(user_id, initialized.experiment_id)
            expected = getattr(verification, f"{side}_frame_digests")
            actual = tuple(frame_digest(arm.algorithm, frame.payload) for frame in snapshot.frames)
            if actual != expected:
                raise ExperimentServiceError(
                    "PROGRAM_CHECK_FAILED", "持久化帧与案例核验不一致。", 409
                )
            sides[side] = snapshot.model_dump(mode="json", by_alias=True)
        result = {**sides, "programTruth": asdict(verification), "checkerVersion": CHECKER_VERSION}
        with self.engine.begin() as connection:
            self._owner(connection, user_id)
            row = self._attempt(connection, user_id, attempt_id)
            self._task(connection, user_id, row["release_id"], row["case_id"])
            if row["status"] == "abandoned":
                raise ExperimentServiceError("TASK_CLOSED", "任务已结束。", 409)
            if row["result"] is None:
                connection.execute(
                    update(challenge_attempts)
                    .where(
                        challenge_attempts.c.id == attempt_id,
                    )
                    .values(status="running", result=result)
                )
            return self._present(self._attempt(connection, user_id, attempt_id))

    @staticmethod
    def _present(row):
        result = row["result"]
        if result is not None and row["mode"] == "assessment" and row["status"] != "completed":
            result = {key: value for key, value in result.items() if key != "programTruth"}
        return {
            "attemptId": str(row["id"]),
            "caseId": row["case_id"],
            "mode": row["mode"],
            "status": row["status"],
            "prediction": row["prediction"],
            "predictionPrompt": row["prediction_prompt"],
            "rubric": row["rubric"],
            "contentStatus": row["content_status"],
            "result": result,
            "submission": row["submission"],
        }

    def get(self, user_id: UUID, attempt_id: UUID):
        with self.engine.begin() as connection:
            return self._present(self._attempt(connection, user_id, attempt_id))

    def submit(self, user_id: UUID, attempt_id: UUID, payload: SubmitChallenge):
        if not payload.explanation.strip():
            raise ExperimentServiceError("EXPLANATION_REQUIRED", "请填写你的解释。", 422)
        submitted = payload.model_dump(mode="json", by_alias=True)
        with self.engine.begin() as connection:
            self._owner(connection, user_id)
            row = self._attempt(connection, user_id, attempt_id)
            task = self._task(connection, user_id, row["release_id"], row["case_id"])
            if row["submission"] is not None:
                if row["submission"]["answer"] != submitted:
                    raise ExperimentServiceError("ANSWER_IMMUTABLE", "已提交答案不可改写。", 409)
                return self._present(row)
            if row["status"] != "running" or row["result"] is None:
                raise ExperimentServiceError("RUN_REQUIRED", "请先运行两侧对照。", 409)
            required_frames = {
                row["result"][side]["frames"][-1]["frameId"] for side in ("left", "right")
            }
            if set(submitted["evidenceFrameIds"]) != required_frames:
                raise ExperimentServiceError(
                    "EVIDENCE_FRAME_INVALID", "必须引用本任务两侧完成帧。", 422
                )
            assisted = row["mode"] == "practice"
            prior_case = connection.execute(
                select(challenge_attempts.c.id).where(
                    challenge_attempts.c.user_id == user_id,
                    challenge_attempts.c.case_id == row["case_id"],
                    challenge_attempts.c.id != attempt_id,
                ).limit(1)
            ).first()
            transfer_eligible = not assisted and prior_case is None
            evidence_ids = []
            scores = [
                ("prediction", float(row["prediction"] == task.expected_conclusion)),
                (
                    "transfer" if transfer_eligible else "practice",
                    float(payload.conclusion == task.expected_conclusion),
                ),
            ]
            # These scores check only structured answers and frame references, never prose quality.
            for category, score in scores:
                evidence_id = self.learning.record_verified_evidence(
                    user_id,
                    task.node_id,
                    VerifiedEvidence(
                        category=category,
                        score=score,
                        assisted=assisted,
                        source_kind=(
                            "approved_challenge"
                            if row["content_status"] == "approved"
                            else "program_check"
                        ),
                        source_id=attempt_id,
                        source_version=task.rubric_version,
                    ),
                    connection=connection,
                )
                evidence_ids.append(str(evidence_id))
            submission = {
                "answer": submitted,
                "answerDigest": digest(submitted),
                "programScores": dict(scores),
                "transferEligible": transfer_eligible,
                "rubricVersion": task.rubric_version,
                "explanationReview": "pending_human_review",
                "evidenceIds": evidence_ids,
                "scoringScope": "structured conclusion and source frames only",
            }
            connection.execute(
                update(challenge_attempts)
                .where(
                    challenge_attempts.c.id == attempt_id,
                )
                .values(
                    status="completed",
                    submission=submission,
                    completed_at=datetime.now(timezone.utc),
                )
            )
            # A verified reassessment fulfills the prior review task; new schedules remain pending.
            connection.execute(
                update(review_schedules)
                .where(
                    review_schedules.c.user_id == user_id,
                    review_schedules.c.node_id == task.node_id,
                    review_schedules.c.created_at < row["created_at"],
                    review_schedules.c.status == "pending",
                )
                .values(status="completed")
            )
            return self._present(self._attempt(connection, user_id, attempt_id))

    def abandon(self, user_id: UUID, attempt_id: UUID):
        with self.engine.begin() as connection:
            self._owner(connection, user_id)
            row = self._attempt(connection, user_id, attempt_id)
            if row["status"] != "completed":
                connection.execute(
                    update(challenge_attempts)
                    .where(
                        challenge_attempts.c.id == attempt_id,
                    )
                    .values(status="abandoned", completed_at=datetime.now(timezone.utc))
                )
            return self._present(self._attempt(connection, user_id, attempt_id))
