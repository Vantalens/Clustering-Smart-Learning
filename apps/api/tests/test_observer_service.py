from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, insert, select
from sqlalchemy.pool import StaticPool

from apps.api.app.auth.service import AuthService
from apps.api.app.experiments.service import ExperimentServiceError, InitializeExperimentRequest
from apps.api.app.observer.service import (
    InterventionResponseRequest,
    ObserverService,
    ProactiveSettingRequest,
    derive_observation,
)
from apps.api.app.persistence.experiments import PersistentExperimentStore
from apps.api.app.persistence.schema import (
    experiments,
    intervention_candidates,
    learning_events,
    metadata,
    observer_offsets,
)
from apps.api.app.sessions.service import CreateSessionRequest, SessionService
from apps.api.app.tutor.service import CreateConversationRequest, CreateTurnRequest, TutorService
from workers.observer.main import run_batch


@pytest.fixture
def observer_context():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    metadata.create_all(engine)
    auth = AuthService(engine, "http://127.0.0.1:3000")
    owner = auth.register("observer-owner@example.invalid", "LearningPass123").user_id
    stranger = auth.register("observer-other@example.invalid", "LearningPass123").user_id
    session_id = UUID(
        SessionService(engine).create(
            owner,
            CreateSessionRequest(knowledge_node_id="kmeans.assignment"),
            "observer-session",
        )["id"]
    )
    snapshot = PersistentExperimentStore(engine).initialize(
        owner,
        InitializeExperimentRequest.model_validate(
            {
                "sessionId": str(session_id),
                "dataset": {
                    "datasetVersion": "observer-synthetic-v1",
                    "points": [{"id": "p1", "x": 0, "y": 0}, {"id": "p2", "x": 2, "y": 0}],
                },
                "randomSeed": 7,
                "configuration": {"k": 1},
            }
        ),
        "observer-experiment",
    )
    return engine, owner, stranger, session_id, snapshot.experiment_id


def add_event(
    engine,
    owner: UUID,
    session_id: UUID,
    experiment_id: UUID,
    sequence: int,
    event_type: str,
    now: datetime,
    *,
    detail: dict | None = None,
    typing: bool = False,
    playing: bool = False,
    visible: bool = True,
) -> UUID:
    event_id = uuid4()
    with engine.begin() as connection:
        connection.execute(
            insert(learning_events).values(
                event_id=event_id,
                user_id=owner,
                session_id=session_id,
                sequence=sequence,
                event_type=event_type,
                server_time=now,
                payload={
                    "source": "student",
                    "target": str(experiment_id),
                    "experimentVersion": 1,
                    "viewState": {
                        "visible": visible,
                        "typing": typing,
                        "animationState": "playing" if playing else "idle",
                    },
                    "payload": detail or {},
                },
            )
        )
    return event_id


def test_observation_rules_cite_only_semantic_event_ids() -> None:
    now = datetime.now(timezone.utc)

    def event(sequence: int, event_type: str, detail: dict | None = None) -> dict:
        return {
            "event_id": uuid4(),
            "sequence": sequence,
            "event_type": event_type,
            "server_time": now,
            "payload": {"source": "student", "payload": detail or {}},
        }

    reset_rows = [event(1, "experiment.reset"), event(2, "experiment.reset")]
    reset = derive_observation(reset_rows, now)
    assert reset.rule_code == "repeated_reset"
    assert reset.evidence_event_ids == tuple(str(row["event_id"]) for row in reset_rows)
    assert "焦虑" not in reset.prompt
    changes = [
        event(1, "parameter.changed", {"name": "k", "value": 2}),
        event(2, "parameter.changed", {"name": "k", "value": 3}),
        event(3, "parameter.changed", {"name": "k", "value": 2}),
    ]
    assert derive_observation(changes, now).rule_code == "parameter_oscillation"
    runs = [event(index, "experiment.run") for index in (1, 2, 3)]
    assert derive_observation(runs, now).rule_code == "metric_not_viewed"
    assert derive_observation(runs + [event(4, "metric.viewed")], now) is None


def test_observer_default_off_gap_lease_and_owner_stream(observer_context) -> None:
    engine, owner, stranger, session_id, experiment_id = observer_context
    service = ObserverService(engine)
    now = datetime.now(timezone.utc)
    assert service.setting(owner) == {"enabled": False}
    add_event(engine, owner, session_id, experiment_id, 2, "experiment.reset", now)
    assert (
        service.process_session(owner, session_id, "worker-a", now=now)["status"]
        == "waiting_for_events"
    )
    with engine.begin() as connection:
        connection.execute(
            observer_offsets.update()
            .where(observer_offsets.c.session_id == session_id)
            .values(worker_id="worker-b", lease_until=now + timedelta(seconds=30))
        )
    assert service.process_session(owner, session_id, "worker-a", now=now)["status"] == "leased"
    add_event(engine, owner, session_id, experiment_id, 1, "experiment.reset", now)
    assert service.process_session(owner, session_id, "worker-b", now=now)["status"] == "processed"
    assert service.stream(owner, session_id, now=now) == []
    with pytest.raises(ExperimentServiceError) as denied:
        service.stream(stranger, session_id, now=now)
    assert denied.value.status_code == 404


def test_observer_delivers_once_and_respects_response_and_cooldown(observer_context) -> None:
    engine, owner, _, session_id, experiment_id = observer_context
    service = ObserverService(engine)
    now = datetime.now(timezone.utc)
    assert service.update_setting(owner, ProactiveSettingRequest(enabled=True)) == {"enabled": True}
    first = add_event(engine, owner, session_id, experiment_id, 1, "experiment.reset", now)
    second = add_event(engine, owner, session_id, experiment_id, 2, "experiment.reset", now)
    created = service.process_session(owner, session_id, "worker-a", now=now)
    assert created["status"] == "candidate_created"
    events = service.stream(owner, session_id, now=now)
    assert len(events) == 1
    assert events[0]["evidenceEventIds"] == [str(first), str(second)]
    assert service.stream(owner, session_id, after_sequence=1, now=now) == []
    candidate_id = UUID(events[0]["candidateId"])
    assert service.respond(
        owner, session_id, candidate_id, InterventionResponseRequest(response="dismissed")
    ) == {"status": "dismissed"}
    assert service.respond(
        owner, session_id, candidate_id, InterventionResponseRequest(response="dismissed")
    ) == {"status": "dismissed"}
    with pytest.raises(ExperimentServiceError) as conflict:
        service.respond(
            owner, session_id, candidate_id, InterventionResponseRequest(response="accepted")
        )
    assert conflict.value.status_code == 409
    add_event(engine, owner, session_id, experiment_id, 3, "experiment.reset", now)
    assert service.process_session(owner, session_id, "worker-a", now=now)["status"] == "processed"
    assert service.stream(owner, session_id, now=now) == []
    with engine.connect() as connection:
        count = connection.execute(select(intervention_candidates.c.id)).all()
    assert len(count) == 1


@pytest.mark.parametrize(
    "blocked_view",
    [
        {"typing": True},
        {"playing": True},
        {"visible": False},
    ],
)
def test_observer_dnd_view_suppresses_candidate(observer_context, blocked_view) -> None:
    engine, owner, _, session_id, experiment_id = observer_context
    service = ObserverService(engine)
    service.update_setting(owner, ProactiveSettingRequest(enabled=True))
    now = datetime.now(timezone.utc)
    add_event(engine, owner, session_id, experiment_id, 1, "experiment.reset", now)
    add_event(
        engine,
        owner,
        session_id,
        experiment_id,
        2,
        "experiment.reset",
        now,
        **blocked_view,
    )
    assert service.process_session(owner, session_id, "worker-a", now=now)["status"] == "processed"


def test_student_question_cancels_unseen_proactive_candidate(observer_context) -> None:
    engine, owner, _, session_id, experiment_id = observer_context
    observer = ObserverService(engine)
    observer.update_setting(owner, ProactiveSettingRequest(enabled=True))
    now = datetime.now(timezone.utc)
    add_event(engine, owner, session_id, experiment_id, 1, "experiment.reset", now)
    add_event(engine, owner, session_id, experiment_id, 2, "experiment.reset", now)
    candidate = observer.process_session(owner, session_id, "worker-a", now=now)
    tutor = TutorService(engine)
    conversation_id = UUID(
        tutor.create_conversation(owner, CreateConversationRequest(session_id=session_id))["id"]
    )
    tutor.create_turn(
        owner,
        CreateTurnRequest(
            conversation_id=conversation_id,
            student_message="这一步发生了什么？",
            experiment_id=experiment_id,
            experiment_version=1,
        ),
        "student-question",
    )
    with engine.connect() as connection:
        status = connection.execute(
            select(intervention_candidates.c.status).where(
                intervention_candidates.c.id == UUID(candidate["candidateId"])
            )
        ).scalar_one()
    assert status == "cancelled"
    assert observer.stream(owner, session_id, now=now) == []


def test_worker_batch_selects_only_opted_in_sessions_with_contiguous_events(
    observer_context,
) -> None:
    engine, owner, _, session_id, experiment_id = observer_context
    now = datetime.now(timezone.utc)
    add_event(engine, owner, session_id, experiment_id, 2, "experiment.reset", now)
    assert run_batch(engine)["examined"] == 0
    ObserverService(engine).update_setting(owner, ProactiveSettingRequest(enabled=True))
    assert run_batch(engine)["examined"] == 0
    add_event(engine, owner, session_id, experiment_id, 1, "experiment.reset", now)
    result = run_batch(engine)
    assert result == {"examined": 1, "processed": 0, "candidate_created": 1, "leased": 0}
    assert run_batch(engine)["examined"] == 0
    with pytest.raises(ValueError):
        run_batch(engine, limit=0)


def test_observer_excludes_other_experiment_evidence_and_cancels_viewed_metric(
    observer_context,
) -> None:
    engine, owner, _, session_id, experiment_id = observer_context
    service = ObserverService(engine)
    service.update_setting(owner, ProactiveSettingRequest(enabled=True))
    now = datetime.now(timezone.utc)
    add_event(engine, owner, session_id, uuid4(), 1, "experiment.reset", now)
    add_event(engine, owner, session_id, experiment_id, 2, "experiment.reset", now)
    assert service.process_session(owner, session_id, "worker-a", now=now)["status"] == "processed"
    for sequence in (3, 4, 5):
        add_event(engine, owner, session_id, experiment_id, sequence, "experiment.run", now)
    candidate = service.process_session(owner, session_id, "worker-a", now=now)
    assert candidate["status"] == "candidate_created"
    add_event(engine, owner, session_id, experiment_id, 6, "metric.viewed", now)
    assert service.process_session(owner, session_id, "worker-a", now=now)["status"] == "processed"
    with engine.connect() as connection:
        status = connection.execute(
            select(intervention_candidates.c.status).where(
                intervention_candidates.c.id == UUID(candidate["candidateId"])
            )
        ).scalar_one()
    assert status == "cancelled"
    assert service.stream(owner, session_id, now=now) == []


def test_observer_rejects_stale_version_and_disabling_cancels_delivered_candidate(
    observer_context,
) -> None:
    engine, owner, _, session_id, experiment_id = observer_context
    service = ObserverService(engine)
    service.update_setting(owner, ProactiveSettingRequest(enabled=True))
    now = datetime.now(timezone.utc)
    add_event(engine, owner, session_id, experiment_id, 1, "experiment.reset", now)
    add_event(engine, owner, session_id, experiment_id, 2, "experiment.reset", now)
    candidate = service.process_session(owner, session_id, "worker-a", now=now)
    assert service.stream(owner, session_id, now=now)
    candidate_id = UUID(candidate["candidateId"])
    with engine.begin() as connection:
        connection.execute(
            experiments.update().where(experiments.c.id == experiment_id).values(current_version=2)
        )
    with pytest.raises(ExperimentServiceError) as conflict:
        service.respond(
            owner, session_id, candidate_id, InterventionResponseRequest(response="accepted")
        )
    assert conflict.value.status_code == 409
    service.update_setting(owner, ProactiveSettingRequest(enabled=False))
    with engine.connect() as connection:
        status = connection.execute(
            select(intervention_candidates.c.status).where(
                intervention_candidates.c.id == candidate_id
            )
        ).scalar_one()
    assert status == "cancelled"
    assert service.stream(owner, session_id, now=now) == []
