"""Disposable PostgreSQL integration evidence; never run against an existing data store."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, func, inspect, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import URL, make_url

from apps.api.app.auth.service import AuthService
from apps.api.app.contracts import LearningEvent
from apps.api.app.experiments.service import (
    ExperimentServiceError,
    ExperimentStepRequest,
    InitializeExperimentRequest,
)
from apps.api.app.persistence.experiments import PersistentExperimentStore
from apps.api.app.persistence.schema import (
    experiment_commands,
    experiment_frames,
    experiments,
    learning_events,
    users,
)
from apps.api.app.sessions.service import (
    CreateSessionRequest,
    EventBatchRequest,
    SessionService,
)


def _revision(engine: Engine) -> str | None:
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def _validated_postgres_test_url(raw_url: str) -> URL:
    url = make_url(raw_url)
    if url.query:
        raise RuntimeError(
            "PostgreSQL integration test URL must not include query parameters"
        )
    if (url.drivername, url.host, url.port, url.database) != (
        "postgresql+psycopg",
        "127.0.0.1",
        5432,
        "clustering_ci",
    ):
        raise RuntimeError(
            "PostgreSQL integration tests require the dedicated loopback CI database"
        )
    return url


@pytest.mark.parametrize(
    "query",
    [
        "host=db.internal",
        "hostaddr=10.0.0.8",
        "port=5433",
        "dbname=existing",
        "service=remote",
    ],
)
def test_postgres_test_url_rejects_connection_overrides(query: str) -> None:
    raw_url = f"postgresql+psycopg://postgres:postgres@127.0.0.1:5432/clustering_ci?{query}"
    with pytest.raises(RuntimeError, match="must not include query parameters"):
        _validated_postgres_test_url(raw_url)


def test_postgres_test_url_accepts_dedicated_loopback_database() -> None:
    raw_url = "postgresql+psycopg://postgres:postgres@127.0.0.1:5432/clustering_ci"
    url = _validated_postgres_test_url(raw_url)
    assert (url.host, url.port, url.database) == ("127.0.0.1", 5432, "clustering_ci")


@pytest.fixture(scope="module")
def postgres_engine() -> Engine:
    raw_url = os.environ.get("POSTGRES_TEST_URL")
    if not raw_url:
        pytest.skip("Requires an explicit disposable PostgreSQL CI database")
    _validated_postgres_test_url(raw_url)
    engine = create_engine(
        raw_url,
        pool_pre_ping=True,
        connect_args={"options": "-c lock_timeout=10000 -c statement_timeout=25000"},
    )
    config = Config("alembic.ini")
    head = ScriptDirectory.from_config(config).get_current_head()
    try:
        if inspect(engine).get_table_names():
            raise RuntimeError("Refusing to migrate a nonempty database")
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("DATABASE_URL", raw_url)
            command.upgrade(config, "head")
            assert _revision(engine) == head
            command.check(config)
            with engine.connect() as connection:
                assert connection.execute(select(func.count()).select_from(users)).scalar_one() == 0
            command.downgrade(config, "-1")
            assert _revision(engine) != head
            command.upgrade(config, "head")
            assert _revision(engine) == head
        yield engine
    finally:
        engine.dispose()


def test_migrated_experiment_payload_is_jsonb(postgres_engine: Engine) -> None:
    columns = inspect(postgres_engine).get_columns("experiments")
    dataset_type = next(column["type"] for column in columns if column["name"] == "dataset")
    assert isinstance(dataset_type, JSONB)


def _experiment_request(session_id: UUID) -> InitializeExperimentRequest:
    return InitializeExperimentRequest.model_validate(
        {
            "sessionId": str(session_id),
            "dataset": {
                "datasetVersion": "postgres-ci-v1",
                "points": [
                    {"id": "p1", "x": 0, "y": 0},
                    {"id": "p2", "x": 0, "y": 1},
                    {"id": "p3", "x": 10, "y": 10},
                    {"id": "p4", "x": 10, "y": 11},
                ],
            },
            "randomSeed": 7,
            "configuration": {"k": 2, "initialization": "kmeans++"},
        }
    )


def _experiment_counts(engine: Engine, experiment_id: UUID) -> tuple[int, int]:
    with engine.connect() as connection:
        commands = connection.execute(
            select(func.count())
            .select_from(experiment_commands)
            .where(experiment_commands.c.experiment_id == experiment_id)
        ).scalar_one()
        frames = connection.execute(
            select(func.count())
            .select_from(experiment_frames)
            .where(experiment_frames.c.experiment_id == experiment_id)
        ).scalar_one()
    return commands, frames


def test_row_lock_idempotency_owner_and_rollback(postgres_engine: Engine, monkeypatch) -> None:
    auth = AuthService(postgres_engine, "http://127.0.0.1:3000")
    owner = auth.register("pg-owner@example.invalid", "LearningPass123").user_id
    outsider = auth.register("pg-outsider@example.invalid", "LearningPass123").user_id
    sessions = SessionService(postgres_engine)
    created = sessions.create(
        owner, CreateSessionRequest(knowledge_node_id="kmeans.basics"), "pg-session"
    )
    session_id = UUID(created["id"])
    store = PersistentExperimentStore(postgres_engine)
    initial = store.initialize(owner, _experiment_request(session_id), "pg-init")
    experiment_id = initial.experiment_id
    request = ExperimentStepRequest(experiment_id=experiment_id, expected_version=1)
    barrier = Barrier(2)

    def step(key: str):
        barrier.wait(timeout=10)
        try:
            return key, store.step(owner, request, key)
        except ExperimentServiceError as error:
            return key, error

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(step, key) for key in ("pg-step-a", "pg-step-b")]
        outcomes = [future.result(timeout=30) for future in futures]
    successes = [(key, result) for key, result in outcomes if not isinstance(result, Exception)]
    failures = [result for _, result in outcomes if isinstance(result, Exception)]
    assert len(successes) == len(failures) == 1
    assert failures[0].code == "EXPERIMENT_VERSION_CONFLICT"
    winner_key, response = successes[0]
    assert response.version == 2
    assert store.step(owner, request, winner_key) == response
    assert store.get_snapshot(owner, experiment_id).version == 2
    assert _experiment_counts(postgres_engine, experiment_id) == (2, 2)
    with pytest.raises(ExperimentServiceError) as denied:
        store.get_snapshot(outsider, experiment_id)
    assert denied.value.status_code == 404

    def fail_command(*args, **kwargs) -> None:
        raise RuntimeError("injected command write failure")

    monkeypatch.setattr(PersistentExperimentStore, "_save_command", staticmethod(fail_command))
    with pytest.raises(RuntimeError, match="injected command"):
        store.step(
            owner,
            ExperimentStepRequest(experiment_id=experiment_id, expected_version=2),
            "pg-failed-step",
        )
    assert store.get_snapshot(owner, experiment_id).version == 2
    assert _experiment_counts(postgres_engine, experiment_id) == (2, 2)
    with postgres_engine.connect() as connection:
        assert connection.execute(
            select(experiments.c.current_version).where(experiments.c.id == experiment_id)
        ).scalar_one() == 2


def _event(session_id: UUID, sequence: int) -> LearningEvent:
    return LearningEvent.model_validate(
        {
            "eventId": str(uuid4()),
            "sessionId": str(session_id),
            "sequence": sequence,
            "clientTime": "2026-10-04T00:00:00Z",
            "eventType": "metric.viewed",
            "target": None,
            "payload": {"metric": "sse"},
            "experimentVersion": None,
            "viewState": {
                "route": "/lab/demo",
                "visible": True,
                "focusedPanel": None,
                "selectedObjectIds": [],
                "animationState": "idle",
                "typing": False,
            },
            "source": "student",
        }
    )


def test_event_batch_gap_deduplication_and_rollback(postgres_engine: Engine) -> None:
    owner = AuthService(postgres_engine, "http://127.0.0.1:3000").register(
        "pg-events@example.invalid", "LearningPass123"
    ).user_id
    sessions = SessionService(postgres_engine)
    created = sessions.create(
        owner, CreateSessionRequest(knowledge_node_id="kmeans.basics"), "pg-events"
    )
    session_id = UUID(created["id"])
    first, third = _event(session_id, 1), _event(session_id, 3)
    ack = sessions.events(owner, session_id, EventBatchRequest(events=[first, third]))
    assert ack["highestContiguousSequence"] == 1
    assert ack["missingRanges"] == [{"from": 2, "to": 2}]
    second = _event(session_id, 2)
    ack = sessions.events(owner, session_id, EventBatchRequest(events=[third, second]))
    assert ack["highestContiguousSequence"] == 3
    assert ack["missingRanges"] == []
    assert len(sessions.replay(owner, session_id)["items"]) == 3

    fourth = _event(session_id, 4)
    wrong_session = _event(uuid4(), 5)
    with pytest.raises(ExperimentServiceError) as error:
        sessions.events(owner, session_id, EventBatchRequest(events=[fourth, wrong_session]))
    assert error.value.code == "EVENT_SESSION_MISMATCH"
    with postgres_engine.connect() as connection:
        assert connection.execute(
            select(func.count())
            .select_from(learning_events)
            .where(learning_events.c.session_id == session_id)
        ).scalar_one() == 3
