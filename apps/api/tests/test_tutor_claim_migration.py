"""Data-bearing upgrade and downgrade for the Tutor generation claim."""

from datetime import datetime, timezone
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select, update

from apps.api.app.auth.service import AuthService
from apps.api.app.experiments.service import InitializeExperimentRequest
from apps.api.app.persistence.experiments import PersistentExperimentStore
from apps.api.app.persistence.schema import tutor_turns
from apps.api.app.sessions.service import CreateSessionRequest, SessionService
from apps.api.app.tutor.service import CreateConversationRequest, CreateTurnRequest, TutorService


def test_tutor_claim_migration_preserves_turn_and_normalizes_inflight_downgrade(
    tmp_path, monkeypatch
) -> None:
    url = f"sqlite:///{(tmp_path / 'tutor-claim.sqlite').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config("alembic.ini")
    command.upgrade(config, "20261004_0005")
    engine = create_engine(url)
    try:
        owner = AuthService(engine, "http://127.0.0.1:3000").register(
            "tutor-claim@example.invalid", "LearningPass123"
        ).user_id
        session_id = UUID(SessionService(engine).create(
            owner, CreateSessionRequest(knowledge_node_id="kmeans.basics"), "claim-session"
        )["id"])
        experiment = PersistentExperimentStore(engine).initialize(
            owner,
            InitializeExperimentRequest.model_validate({
                "sessionId": str(session_id),
                "dataset": {
                    "datasetVersion": "claim-v1",
                    "points": [{"id": "p1", "x": 0, "y": 0}, {"id": "p2", "x": 1, "y": 1}],
                },
                "randomSeed": 7,
                "configuration": {"k": 1},
            }),
            "claim-experiment",
        )
        tutor = TutorService(engine)
        conversation_id = UUID(tutor.create_conversation(
            owner, CreateConversationRequest(session_id=session_id)
        )["id"])
        turn_id = UUID(tutor.create_turn(owner, CreateTurnRequest(
            conversation_id=conversation_id,
            student_message="解释当前帧",
            experiment_id=experiment.experiment_id,
            experiment_version=1,
        ), "claim-turn")["turnId"])

        command.upgrade(config, "20261008_0006")
        with engine.connect() as connection:
            row = connection.execute(
                select(tutor_turns.c.status, tutor_turns.c.generation_token)
                .where(tutor_turns.c.id == turn_id)
            ).one()
        assert row == ("queued", None)

        with engine.begin() as connection:
            connection.execute(update(tutor_turns).where(tutor_turns.c.id == turn_id).values(
                status="processing",
                generation_token=uuid4(),
                generation_started_at=datetime.now(timezone.utc),
            ))
        command.downgrade(config, "20261004_0005")
        with engine.connect() as connection:
            status = connection.exec_driver_sql(
                "SELECT status FROM tutor_turns WHERE id = ?", (turn_id.hex,)
            ).scalar_one()
        assert status == "failed"
    finally:
        engine.dispose()
