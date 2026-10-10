from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.pool import StaticPool

from apps.api.app.auth.service import AuthService
from apps.api.app.contracts.learning import CompleteAssessmentRequest, StartAssessmentRequest
from apps.api.app.experiments.service import ExperimentServiceError
from apps.api.app.learning.assessments import TASK, AssessmentService
from apps.api.app.learning.service import LearningService
from apps.api.app.persistence.schema import (
    learning_assessment_attempts,
    learning_evidence,
    metadata,
    review_schedules,
)
from apps.api.app.sessions.service import CreateSessionRequest, SessionService

ROOT = Path(__file__).parents[3]


@pytest.fixture
def assessment_context():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    metadata.create_all(engine)
    auth = AuthService(engine, "http://127.0.0.1:3000")
    owner = auth.register("assessment-owner@example.invalid", "LearningPass123").user_id
    outsider = auth.register("assessment-other@example.invalid", "LearningPass123").user_id
    session_id = UUID(
        SessionService(engine).create(
            owner,
            CreateSessionRequest(knowledge_node_id=TASK.knowledge_node_id),
            "assessment-session",
        )["id"]
    )
    yield engine, AssessmentService(engine), LearningService(engine), owner, outsider, session_id
    engine.dispose()


def test_prediction_run_explanation_creates_verified_evidence_and_review(
    assessment_context,
) -> None:
    engine, assessments, learning, owner, _, session_id = assessment_context
    request = StartAssessmentRequest(session_id=session_id, prediction="c2")
    attempt = assessments.start(owner, TASK.id, request, "assessment-attempt-1")

    assert attempt.result.selected_center_id == "c2"
    assert attempt.result.squared_distances == {"c1": 81.0, "c2": 1.0}
    assert attempt.status == "awaiting_explanation"
    assert learning.learning_map(owner).nodes[1].mastery is None
    assert learning.reviews(owner).items == []
    with engine.connect() as connection:
        assert (
            connection.execute(select(func.count()).select_from(learning_evidence)).scalar_one()
            == 0
        )

    outcome = assessments.complete(
        owner, attempt.attempt_id, CompleteAssessmentRequest(explanation="nearest_center")
    )

    assert outcome.prediction_score == outcome.explanation_score == 1
    assert len(outcome.evidence_ids) == 2
    assert outcome.mastery is not None
    assert (outcome.mastery.lower, outcome.mastery.upper) == (0.8, 1.0)
    assert outcome.review is not None and outcome.review.reason == "maintain"
    with engine.connect() as connection:
        stored = connection.execute(
            select(learning_assessment_attempts).where(
                learning_assessment_attempts.c.id == attempt.attempt_id
            )
        ).mappings().one()
        assert stored["task_version"] == TASK.version
        assert stored["frame_id"] == attempt.frame_id
        assert stored["status"] == "completed"


def test_assessment_is_idempotent_owned_and_cannot_be_rewritten(assessment_context) -> None:
    engine, assessments, _, owner, outsider, session_id = assessment_context
    request = StartAssessmentRequest(session_id=session_id, prediction="c1")
    first = assessments.start(owner, TASK.id, request, "assessment-idempotent")
    assert assessments.start(owner, TASK.id, request, "assessment-idempotent") == first
    with pytest.raises(ExperimentServiceError) as conflict:
        assessments.start(
            owner,
            TASK.id,
            request.model_copy(update={"prediction": "c2"}),
            "assessment-idempotent",
        )
    assert conflict.value.code == "IDEMPOTENCY_KEY_CONFLICT"
    with pytest.raises(ExperimentServiceError) as denied:
        assessments.complete(
            outsider, first.attempt_id, CompleteAssessmentRequest(explanation="nearest_center")
        )
    assert denied.value.status_code == 404

    outcome = assessments.complete(
        owner, first.attempt_id, CompleteAssessmentRequest(explanation="largest_cluster")
    )
    assert outcome.prediction_score == outcome.explanation_score == 0
    assert assessments.complete(
        owner, first.attempt_id, CompleteAssessmentRequest(explanation="largest_cluster")
    ) == outcome
    with pytest.raises(ExperimentServiceError) as rewrite:
        assessments.complete(
            owner, first.attempt_id, CompleteAssessmentRequest(explanation="nearest_center")
        )
    assert rewrite.value.code == "ASSESSMENT_ALREADY_COMPLETED"
    with engine.connect() as connection:
        assert (
            connection.execute(select(func.count()).select_from(learning_evidence)).scalar_one()
            == 2
        )


def test_assessment_rejects_a_session_for_another_knowledge_node(assessment_context) -> None:
    _, assessments, _, owner, _, _ = assessment_context
    other_session = UUID(
        SessionService(assessments.engine).create(
            owner,
            CreateSessionRequest(knowledge_node_id="dbscan.neighborhood"),
            "other-node-session",
        )["id"]
    )
    with pytest.raises(ExperimentServiceError) as error:
        assessments.start(
            owner,
            TASK.id,
            StartAssessmentRequest(session_id=other_session, prediction="c2"),
            "wrong-node-assessment",
        )
    assert error.value.status_code == 404


def test_retest_adds_independent_evidence_and_replaces_pending_review(
    assessment_context,
) -> None:
    engine, assessments, _, owner, _, session_id = assessment_context
    first = assessments.start(
        owner,
        TASK.id,
        StartAssessmentRequest(session_id=session_id, prediction="c1"),
        "assessment-first",
    )
    low = assessments.complete(
        owner, first.attempt_id, CompleteAssessmentRequest(explanation="random_seed")
    )
    assert low.mastery is not None and low.mastery.upper == 0.2
    assert low.review is not None and low.review.reason == "review_foundations"

    second = assessments.start(
        owner,
        TASK.id,
        StartAssessmentRequest(session_id=session_id, prediction="c2"),
        "assessment-retest",
    )
    high = assessments.complete(
        owner, second.attempt_id, CompleteAssessmentRequest(explanation="nearest_center")
    )
    assert high.mastery is not None
    assert (high.mastery.lower, high.mastery.upper) == (0.3, 0.7)
    with engine.connect() as connection:
        pending = connection.execute(
            select(func.count()).select_from(review_schedules).where(
                review_schedules.c.user_id == owner,
                review_schedules.c.status == "pending",
            )
        ).scalar_one()
        cancelled = connection.execute(
            select(func.count()).select_from(review_schedules).where(
                review_schedules.c.user_id == owner,
                review_schedules.c.status == "cancelled",
            )
        ).scalar_one()
    assert (pending, cancelled) == (1, 1)


def test_assessment_attempt_migration_round_trip(tmp_path, monkeypatch) -> None:
    database = tmp_path / "assessment-migration.sqlite3"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+pysqlite:///{database.as_posix()}")
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "apps/api/migrations"))
    command.upgrade(config, "head")
    engine = create_engine(f"sqlite+pysqlite:///{database.as_posix()}")
    assert "learning_assessment_attempts" in inspect(engine).get_table_names()
    command.downgrade(config, "20261008_0006")
    assert "learning_assessment_attempts" not in inspect(engine).get_table_names()
    engine.dispose()
