from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, func, insert, select
from sqlalchemy.pool import StaticPool

from apps.api.app.auth.service import AuthService
from apps.api.app.experiments.service import ExperimentServiceError
from apps.api.app.persistence.schema import (
    learning_events,
    metadata,
    research_consent_events,
)
from apps.api.app.research.service import (
    DataDeletionRequest,
    ResearchConsentRequest,
    ResearchService,
    export_synthetic_research_rows,
)
from apps.api.app.sessions.service import CreateSessionRequest, SessionService


@pytest.fixture
def research_context():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    metadata.create_all(engine)
    auth = AuthService(engine, "http://127.0.0.1:3000")
    users = [
        auth.register(f"research-{index}@example.invalid", "LearningPass123").user_id
        for index in range(3)
    ]
    sessions = []
    for index, user_id in enumerate(users):
        session_id = UUID(
            SessionService(engine).create(
                user_id,
                CreateSessionRequest(knowledge_node_id="kmeans.assignment"),
                f"research-session-{index}",
            )["id"]
        )
        sessions.append(session_id)
        with engine.begin() as connection:
            connection.execute(
                insert(learning_events).values(
                    event_id=uuid4(),
                    user_id=user_id,
                    session_id=session_id,
                    sequence=1,
                    event_type="experiment.step",
                    payload={
                        "eventType": "experiment.step",
                        "source": "student",
                        "experimentVersion": 1,
                    },
                )
            )
            connection.execute(
                insert(learning_events).values(
                    event_id=uuid4(),
                    user_id=user_id,
                    session_id=session_id,
                    sequence=2,
                    event_type="custom.email.leak",
                    payload={
                        "source": "student",
                        "experimentVersion": 1,
                        "email": "secret@example.com",
                    },
                )
            )
    return engine, users, sessions


def test_research_consent_defaults_off_and_withdrawal_is_append_only(research_context) -> None:
    engine, users, _ = research_context
    service = ResearchService(engine)
    assert service.get_consent(users[0])["status"] == "not_granted"
    assert service.get_consent(users[0])["enabled"] is False
    grant = ResearchConsentRequest(status="granted", text_version="1.0")
    with pytest.raises(ExperimentServiceError) as disabled:
        service.put_consent(users[0], grant)
    assert disabled.value.status_code == 503
    synthetic = ResearchService(engine, consent_enabled=True)
    accepted = synthetic.put_consent(users[0], grant)
    assert accepted["status"] == "granted"
    assert synthetic.put_consent(users[0], grant) == accepted
    with pytest.raises(ExperimentServiceError) as old_text:
        synthetic.put_consent(
            users[0], ResearchConsentRequest(status="withdrawn", text_version="old")
        )
    assert old_text.value.status_code == 409
    withdrawn = synthetic.put_consent(
        users[0], ResearchConsentRequest(status="withdrawn", text_version="1.0")
    )
    assert withdrawn["status"] == "withdrawn"
    assert (
        synthetic.put_consent(
            users[0], ResearchConsentRequest(status="withdrawn", text_version="1.0")
        )
        == withdrawn
    )
    with engine.connect() as connection:
        count = connection.execute(
            select(func.count()).select_from(research_consent_events)
        ).scalar_one()
    assert count == 2
    assert (
        ResearchService(engine, consent_enabled=True, text_version="2.0").get_consent(users[0])[
            "status"
        ]
        == "withdrawn"
    )


def test_synthetic_export_excludes_withdrawal_deletion_and_unlisted_fields(
    research_context,
) -> None:
    engine, users, _ = research_context
    service = ResearchService(engine, consent_enabled=True)
    for user_id in users:
        service.put_consent(user_id, ResearchConsentRequest(status="granted", text_version="1.0"))
    service.put_consent(users[1], ResearchConsentRequest(status="withdrawn", text_version="1.0"))
    request = DataDeletionRequest(scope="account_and_learning_data", confirm=True)
    created = service.request_deletion(users[2], request, "delete-synthetic-user")
    assert created["status"] == "received"
    assert service.request_deletion(users[2], request, "delete-synthetic-user") == created
    assert service.request_deletion(users[2], request, "another-key") == created
    rows = export_synthetic_research_rows(
        engine, set(users), salt=b"synthetic-private-salt", text_version="1.0"
    )
    assert len(rows) == 1
    assert set(rows[0]) == {
        "participantId",
        "sessionCode",
        "knowledgeNodeId",
        "eventType",
        "sequence",
        "experimentVersion",
    }
    assert rows[0]["eventType"] == "experiment.step"
    assert "@" not in str(rows)
    assert "secret" not in str(rows)
    service.put_consent(users[0], ResearchConsentRequest(status="withdrawn", text_version="1.0"))
    assert (
        export_synthetic_research_rows(
            engine, set(users), salt=b"synthetic-private-salt", text_version="1.0"
        )
        == []
    )


def test_synthetic_export_rejects_real_email_and_short_salt(research_context) -> None:
    engine, users, _ = research_context
    real = (
        AuthService(engine, "http://127.0.0.1:3000")
        .register("real@example.edu", "LearningPass123")
        .user_id
    )
    with pytest.raises(ValueError):
        export_synthetic_research_rows(
            engine, {real}, salt=b"synthetic-private-salt", text_version="1.0"
        )
    with pytest.raises(ValueError):
        export_synthetic_research_rows(engine, {users[0]}, salt=b"short", text_version="1.0")
