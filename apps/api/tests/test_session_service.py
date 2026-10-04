from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.pool import StaticPool

from apps.api.app.auth.service import AuthService
from apps.api.app.contracts import LearningEvent
from apps.api.app.experiments.service import ExperimentServiceError
from apps.api.app.persistence.schema import learning_events, metadata
from apps.api.app.sessions.service import (
    CompleteSessionRequest,
    CreateSessionRequest,
    EventBatchRequest,
    SessionService,
)


@pytest.fixture
def context() -> tuple[SessionService, UUID, UUID]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    metadata.create_all(engine)
    auth = AuthService(engine, "http://127.0.0.1:3000")
    owner = auth.register("session-owner@example.edu", "LearningPass123").user_id
    outsider = auth.register("session-other@example.edu", "LearningPass123").user_id
    return SessionService(engine), owner, outsider


def _event(session_id: UUID, sequence: int, event_id: UUID | None = None) -> LearningEvent:
    return LearningEvent.model_validate(
        {
            "eventId": str(event_id or uuid4()),
            "sessionId": str(session_id),
            "sequence": sequence,
            "clientTime": "2026-10-03T00:00:00Z",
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


def test_session_create_idempotency_ownership_and_completion(context) -> None:
    service, owner, outsider = context
    request = CreateSessionRequest(knowledge_node_id="kmeans.basics")
    first = service.create(owner, request, "session-create")
    assert service.create(owner, request, "session-create") == first
    session_id = UUID(first["id"])
    assert service.get(owner, session_id)["latestExperimentId"] is None
    assert service.get(owner, session_id)["nextEventSequence"] == 1
    assert service.list_recent(owner)["items"][0]["id"] == str(session_id)
    with pytest.raises(ExperimentServiceError) as error:
        service.get(outsider, session_id)
    assert error.value.status_code == 404
    assert service.complete(
        owner, session_id, CompleteSessionRequest(expected_status="active")
    ) == {"status": "completed"}
    assert service.complete(
        owner, session_id, CompleteSessionRequest(expected_status="active")
    ) == {"status": "completed"}


def test_offline_out_of_order_events_dedupe_and_gap_ack(context) -> None:
    (
        service,
        owner,
        _,
    ) = context
    session_id = UUID(
        service.create(owner, CreateSessionRequest(knowledge_node_id="kmeans"), "new")["id"]
    )
    first, third = _event(session_id, 1), _event(session_id, 3)
    ack = service.events(owner, session_id, EventBatchRequest(events=[first, third]))
    assert ack["highestContiguousSequence"] == 1
    assert ack["missingRanges"] == [{"from": 2, "to": 2}]
    second = _event(session_id, 2)
    ack = service.events(owner, session_id, EventBatchRequest(events=[third, second]))
    assert ack["highestContiguousSequence"] == 3
    assert ack["missingRanges"] == []
    assert service.get(owner, session_id)["nextEventSequence"] == 4
    assert len(service.replay(owner, session_id)["items"]) == 3
    with service.engine.connect() as connection:
        assert len(connection.execute(select(learning_events)).all()) == 3


def test_bad_event_batch_rolls_back_and_conflicting_event_id_is_rejected(context) -> None:
    (
        service,
        owner,
        _,
    ) = context
    session_id = UUID(
        service.create(owner, CreateSessionRequest(knowledge_node_id="kmeans"), "new")["id"]
    )
    valid = _event(session_id, 1)
    wrong_session = _event(uuid4(), 2)
    with pytest.raises(ExperimentServiceError) as error:
        service.events(owner, session_id, EventBatchRequest(events=[valid, wrong_session]))
    assert error.value.code == "EVENT_SESSION_MISMATCH"
    with service.engine.connect() as connection:
        assert connection.execute(select(learning_events)).first() is None
    service.events(owner, session_id, EventBatchRequest(events=[valid]))
    with pytest.raises(ExperimentServiceError) as error:
        service.events(
            owner, session_id, EventBatchRequest(events=[_event(session_id, 9, valid.event_id)])
        )
    assert error.value.code == "EVENT_ID_CONFLICT"


def test_replay_uses_stable_page_cursor_and_rejects_bad_cursor(context) -> None:
    service, owner, _ = context
    session_id = UUID(
        service.create(owner, CreateSessionRequest(knowledge_node_id="kmeans"), "paged")["id"]
    )
    service.events(
        owner,
        session_id,
        EventBatchRequest(events=[_event(session_id, sequence) for sequence in range(1, 6)]),
    )
    first = service.replay(owner, session_id, limit=2)
    assert len(first["items"]) == 2
    assert first["nextCursor"] is not None
    second = service.replay(owner, session_id, cursor=first["nextCursor"], limit=2)
    third = service.replay(owner, session_id, cursor=second["nextCursor"], limit=2)
    combined = first["items"] + second["items"] + third["items"]
    assert len({item["eventId"] for item in combined}) == 5
    assert third["nextCursor"] is None
    for cursor in ("??", "e30", "a" * 513):
        with pytest.raises(ExperimentServiceError) as error:
            service.replay(owner, session_id, cursor=cursor)
        assert error.value.code == "CURSOR_INVALID"
