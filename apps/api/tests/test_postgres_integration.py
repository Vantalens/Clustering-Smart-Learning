"""Disposable PostgreSQL integration evidence; never run against an existing data store."""

from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event, Lock
from time import sleep
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, event, func, inspect, select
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
    provider_call_audit,
    tutor_stream_events,
    tutor_turns,
    users,
)
from apps.api.app.sessions.service import (
    CreateSessionRequest,
    EventBatchRequest,
    SessionService,
)
from apps.api.app.tutor.deepseek import DeepSeekAdapter
from apps.api.app.tutor.service import CreateConversationRequest, CreateTurnRequest, TutorService


def _revision(engine: Engine) -> str | None:
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def _validated_postgres_test_url(raw_url: str) -> URL:
    url = make_url(raw_url)
    if url.query:
        raise RuntimeError("PostgreSQL integration test URL must not include query parameters")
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
        assert (
            connection.execute(
                select(experiments.c.current_version).where(experiments.c.id == experiment_id)
            ).scalar_one()
            == 2
        )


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
    owner = (
        AuthService(postgres_engine, "http://127.0.0.1:3000")
        .register("pg-events@example.invalid", "LearningPass123")
        .user_id
    )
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
        assert (
            connection.execute(
                select(func.count())
                .select_from(learning_events)
                .where(learning_events.c.session_id == session_id)
            ).scalar_one()
            == 3
        )


def test_tutor_followup_freezes_jsonb_context_in_postgres(postgres_engine: Engine) -> None:
    owner = (
        AuthService(postgres_engine, "http://127.0.0.1:3000")
        .register("pg-tutor-followup@example.invalid", "LearningPass123")
        .user_id
    )
    session_id = UUID(
        SessionService(postgres_engine).create(
            owner,
            CreateSessionRequest(knowledge_node_id="kmeans.basics"),
            "pg-tutor-followup-session",
        )["id"]
    )
    store = PersistentExperimentStore(postgres_engine)
    experiment = store.initialize(owner, _experiment_request(session_id), "pg-tutor-followup-init")
    stepped = store.step(
        owner,
        ExperimentStepRequest(experiment_id=experiment.experiment_id, expected_version=1),
        "pg-tutor-followup-step",
    )
    tutor = TutorService(postgres_engine)
    conversation_id = UUID(
        tutor.create_conversation(owner, CreateConversationRequest(session_id=session_id))["id"]
    )

    def ask(message: str, key: str) -> UUID:
        request = CreateTurnRequest(
            conversation_id=conversation_id,
            student_message=message,
            experiment_id=experiment.experiment_id,
            experiment_version=stepped.version,
        )
        return UUID(tutor.create_turn(owner, request, key)["turnId"])

    prior_id = ask("请解释当前 SSE。", "pg-tutor-prior")
    tutor.stream_events(owner, prior_id)
    followup_id = ask("那它为什么会下降？", "pg-tutor-followup")
    with postgres_engine.connect() as connection:
        anchor = connection.execute(
            select(tutor_turns.c.snapshot_anchor).where(tutor_turns.c.id == followup_id)
        ).scalar_one()
    assert anchor["contextTurnIds"] == [str(prior_id)]

    events = tutor.stream_events(owner, followup_id)
    response = "".join(event["data"]["text"] for event in events if event["type"] == "text_delta")
    assert "上一轮关于SSE" in response
    assert not any(event["type"] == "teaching_action" for event in events)


@pytest.mark.parametrize("stop_during_call", [False, True])
def test_concurrent_tutor_streams_share_one_out_of_transaction_call(
    postgres_engine: Engine,
    stop_during_call: bool,
    monkeypatch,
) -> None:
    monkeypatch.setenv("DEEPSEEK_TEST_CALL_LIMIT", "4")
    owner = (
        AuthService(postgres_engine, "http://127.0.0.1:3000")
        .register(f"pg-tutor-claim-{int(stop_during_call)}@example.invalid", "LearningPass123")
        .user_id
    )
    session_id = UUID(
        SessionService(postgres_engine).create(
            owner, CreateSessionRequest(knowledge_node_id="kmeans.basics"), "pg-claim-session"
        )["id"]
    )
    experiment = PersistentExperimentStore(postgres_engine).initialize(
        owner, _experiment_request(session_id), "pg-claim-init"
    )
    entered, release = Event(), Event()
    counter_lock = Lock()
    calls = []

    def transport(request, timeout):
        del request, timeout
        with counter_lock:
            calls.append(1)
        entered.set()
        assert release.wait(10), "synthetic provider was not released"
        return json.dumps(
            {
                "model": "deepseek-flash",
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": '{"fact_ids":["F0"],"snippet_ids":[]}'},
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            }
        ).encode()

    tutor = TutorService(
        postgres_engine,
        DeepSeekAdapter(
            "synthetic-test-key",
            transport=transport,
            test_user_ids=frozenset({owner}),
            test_call_limit=2,
        ),
    )
    conversation_id = UUID(
        tutor.create_conversation(owner, CreateConversationRequest(session_id=session_id))["id"]
    )
    turn_id = UUID(
        tutor.create_turn(
            owner,
            CreateTurnRequest(
                conversation_id=conversation_id,
                student_message="解释当前帧",
                experiment_id=experiment.experiment_id,
                experiment_version=1,
            ),
            "pg-claim-turn",
        )["turnId"]
    )

    with ThreadPoolExecutor(max_workers=3) as pool:
        first = pool.submit(tutor.stream_events, owner, turn_id)
        try:
            assert entered.wait(5), "provider did not start"
            with postgres_engine.connect() as connection:
                status = connection.execute(
                    select(tutor_turns.c.status).where(tutor_turns.c.id == turn_id)
                ).scalar_one()
            assert status == "processing"
            second = pool.submit(tutor.stream_events, owner, turn_id)
            sleep(0.15)
            if stop_during_call:
                stopped = pool.submit(tutor.stop, owner, turn_id)
                assert stopped.result(timeout=2) == {"status": "stopped"}
        finally:
            release.set()
        first_events = first.result(timeout=10)
        second_events = second.result(timeout=10)
    assert len(calls) == 1
    assert first_events == second_events
    assert first_events[-1]["type"] == "completed"
    if stop_during_call:
        assert [event["type"] for event in first_events] == ["completed"]
        assert first_events[0]["data"]["finishReason"] == "cancelled"
    with postgres_engine.connect() as connection:
        receipt = (
            connection.execute(
                select(provider_call_audit).where(
                    provider_call_audit.c.turn_id == turn_id,
                )
            )
            .mappings()
            .one()
        )
    assert receipt["status"] == "known"
    assert (receipt["input_tokens"], receipt["output_tokens"]) == (10, 5)
    assert receipt["disposition"] == ("stopped" if stop_during_call else "completed")


def test_postgres_shared_budget_parallel_restart_and_worker_main(
    postgres_engine, monkeypatch, capsys
):
    from apps.api.app.tutor.budget import RESERVED_TOKENS, ProviderBudget
    from workers.observer.main import main

    # Earlier protocol tests charged two calls; twelve instances compete for two remaining slots.
    budget = ProviderBudget(postgres_engine, call_limit=4, token_limit=4 * RESERVED_TOKENS)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: budget.reserve(uuid4(), uuid4(), "test"), range(12)))
    assert sum(results) == 2
    assert not ProviderBudget(
        postgres_engine, call_limit=4, token_limit=4 * RESERVED_TOKENS
    ).reserve(uuid4(), uuid4(), "test")
    monkeypatch.setenv("OBSERVER_ENABLED", "true")
    monkeypatch.setenv("PERSISTENCE_MODE", "postgres")
    monkeypatch.setenv("DATABASE_URL", os.environ["POSTGRES_TEST_URL"])
    main()
    assert json.loads(capsys.readouterr().out)["status"] == "ok"


def test_postgres_paired_learning_and_synthetic_deletion_with_foreign_keys(
    postgres_engine, monkeypatch
):
    from apps.api.app.challenges.service import ChallengeService, StartChallenge, SubmitChallenge
    from apps.api.app.content.service import ContentService
    from apps.api.app.research.deletion import SyntheticDeletionExecutor
    from apps.api.app.research.service import DataDeletionRequest, ResearchService
    from scripts.teaching_content import review_pack

    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("CONTENT_SYNTHETIC_PREVIEW", "1")
    owner = (
        AuthService(postgres_engine, "http://127.0.0.1:3000")
        .register("pg-challenge-delete@example.invalid", "LearningPass123")
        .user_id
    )
    pack = review_pack().model_copy(update={"status": "synthetic", "release_id": "pg-fixture-v1"})
    ContentService(postgres_engine).import_package(pack, actor="synthetic-test", synthetic=True)
    session = UUID(
        SessionService(postgres_engine).create(
            owner,
            CreateSessionRequest(knowledge_node_id=pack.cases[0].node_id),
            "pg-challenge-session",
        )["id"]
    )
    challenges = ChallengeService(postgres_engine)
    attempt = UUID(
        challenges.start(
            owner,
            StartChallenge(
                session_id=session,
                release_id=pack.release_id,
                case_id=pack.cases[0].case_id,
                prediction="no",
            ),
            "pg-challenge-start",
        )["attemptId"]
    )
    ran = challenges.run(owner, attempt)
    finished = challenges.submit(
        owner,
        attempt,
        SubmitChallenge(
            conclusion="no",
            explanation="合成解释等待实际审核人评分。",
            evidence_frame_ids=[
                ran["result"][side]["frames"][-1]["frameId"] for side in ("left", "right")
            ],
        ),
    )
    assert finished["status"] == "completed"
    executor = SyntheticDeletionExecutor(
        postgres_engine, salt=b"synthetic-private-salt" * 2, allowed_users=frozenset({owner})
    )
    executor.register_export({owner}, "f" * 64)
    requested = ResearchService(postgres_engine).request_deletion(
        owner,
        DataDeletionRequest(scope="account_and_learning_data", confirm=True),
        "pg-delete-request",
    )
    receipt = executor.execute(UUID(requested["requestId"]))
    assert executor.execute(UUID(requested["requestId"])) == receipt
    assert receipt["invalidatedExportDigests"] == ["f" * 64]
    with postgres_engine.connect() as connection:
        assert connection.execute(select(users.c.id).where(users.c.id == owner)).first() is None


def test_postgres_rereview_reuses_identical_snippets_and_preserves_active_release(postgres_engine):
    from apps.api.app.content.service import ContentService
    from apps.api.app.persistence.schema import knowledge_snippets
    from apps.api.tests.test_product_readiness import approved_fixture

    service = ContentService(postgres_engine)
    first = approved_fixture("pg-approved-rereview-first")
    replacement = approved_fixture("pg-approved-rereview-replacement")
    service.import_package(first, actor="fixture-only")
    service.retire(first.release_id, actor="fixture-only", reason="re-review fixture")
    service.import_package(replacement, actor="fixture-only")
    service.retire(first.release_id, actor="fixture-only", reason="retry old withdrawal")
    with postgres_engine.connect() as connection:
        rows = connection.execute(select(knowledge_snippets).where(
            knowledge_snippets.c.id.in_([item.id for item in replacement.snippets])
        )).mappings().all()
        assert len(rows) == 9 and all(row["status"] == "approved" for row in rows)
    service.retire(replacement.release_id, actor="fixture-only", reason="withdraw fixture")
    with postgres_engine.connect() as connection:
        statuses = set(connection.execute(select(knowledge_snippets.c.status).where(
            knowledge_snippets.c.id.in_([item.id for item in replacement.snippets])
        )).scalars())
        assert statuses == {"retired"}


def test_assessment_waits_for_concurrent_stop_without_duplicate_completion(
    postgres_engine, monkeypatch,
):
    from apps.api.app.challenges.service import ChallengeService, StartChallenge
    from apps.api.app.content.service import ContentService
    from scripts.teaching_content import review_pack

    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("CONTENT_SYNTHETIC_PREVIEW", "1")
    owner = AuthService(postgres_engine, "http://127.0.0.1:3000").register(
        f"pg-stop-assessment-{uuid4().hex}@example.invalid", "LearningPass123"
    ).user_id
    pack = review_pack().model_copy(update={
        "status": "synthetic", "release_id": "pg-stop-assessment-fixture",
    })
    ContentService(postgres_engine).import_package(pack, actor="fixture", synthetic=True)
    session = UUID(SessionService(postgres_engine).create(
        owner, CreateSessionRequest(knowledge_node_id=pack.cases[0].node_id), "stop-race-session"
    )["id"])
    snapshot = PersistentExperimentStore(postgres_engine).initialize(
        owner, _experiment_request(session), "stop-race-experiment"
    )
    tutor = TutorService(postgres_engine)
    conversation = UUID(tutor.create_conversation(
        owner, CreateConversationRequest(session_id=session)
    )["id"])
    turn_id = UUID(tutor.create_turn(owner, CreateTurnRequest(
        conversation_id=conversation, student_message="当前阶段",
        experiment_id=snapshot.experiment_id,
        experiment_version=snapshot.version,
    ), "stop-race-turn")["turnId"])
    stop_locked, continue_stop, stop_finished = Event(), Event(), Event()
    original_turn = tutor._turn
    def hold_stop(connection, user_id, requested_id, *, lock=False):
        row = original_turn(connection, user_id, requested_id, lock=lock)
        if lock and requested_id == turn_id:
            stop_locked.set()
            assert continue_stop.wait(timeout=10)
        return row
    monkeypatch.setattr(tutor, "_turn", hold_stop)

    def pending_query(statement):
        return (statement.lstrip().upper().startswith("SELECT") and
                "FROM tutor_turns" in statement and "tutor_turns.status IN" in statement)
    def before_query(connection, cursor, statement, parameters, context, executemany):
        if pending_query(statement) and "FOR UPDATE" in statement.upper():
            continue_stop.set()
    def after_query(connection, cursor, statement, parameters, context, executemany):
        if pending_query(statement) and "FOR UPDATE" not in statement.upper():
            # Force the old unlocked read to become stale before assessment inserts its event.
            continue_stop.set()
            assert stop_finished.wait(timeout=10)
    def stop():
        try:
            return tutor.stop(owner, turn_id)
        finally:
            stop_finished.set()
    event.listen(postgres_engine, "before_cursor_execute", before_query)
    event.listen(postgres_engine, "after_cursor_execute", after_query)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            try:
                stopped = executor.submit(stop)
                assert stop_locked.wait(timeout=10)
                started = executor.submit(ChallengeService(postgres_engine).start, owner,
                    StartChallenge(session_id=session, release_id=pack.release_id,
                        case_id=pack.cases[0].case_id, mode="assessment", prediction="no"),
                    "stop-race-assessment")
                assert started.result(timeout=20)["status"] == "predicted"
                assert stopped.result(timeout=20) == {"status": "stopped"}
            finally:
                continue_stop.set()
    finally:
        event.remove(postgres_engine, "before_cursor_execute", before_query)
        event.remove(postgres_engine, "after_cursor_execute", after_query)
    with postgres_engine.connect() as connection:
        assert connection.execute(select(func.count()).select_from(tutor_stream_events).where(
            tutor_stream_events.c.turn_id == turn_id
        )).scalar_one() == 1
