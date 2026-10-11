from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert
from sqlalchemy.pool import StaticPool

import apps.api.app.main as main_module
from apps.api.app.auth.service import AuthService
from apps.api.app.observer.service import ObserverService
from apps.api.app.persistence.experiments import PersistentExperimentStore
from apps.api.app.persistence.schema import learning_events, metadata
from apps.api.app.research.service import ResearchService
from apps.api.app.sessions.service import SessionService
from apps.api.app.tutor.service import TutorService


def _setup(monkeypatch) -> AuthService:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    metadata.create_all(engine)
    auth = AuthService(engine, "http://127.0.0.1:3000")
    main_module.app.state.auth_service = auth
    main_module.app.state.persistent_experiments = PersistentExperimentStore(engine)
    main_module.app.state.session_service = SessionService(engine)
    main_module.app.state.research_service = ResearchService(engine)
    main_module.app.state.observer_service = ObserverService(engine)
    main_module.app.state.tutor_service = TutorService(engine)
    main_module.app.state.secure_cookies = False
    monkeypatch.setattr(main_module, "_persistence_mode", lambda: "postgres")
    return auth


def _headers(client: TestClient, key: str | None = None) -> dict[str, str]:
    headers = {
        "Origin": "http://127.0.0.1:3000",
        "X-CSRF-Token": client.cookies.get("csl_csrf") or "",
    }
    if key:
        headers["Idempotency-Key"] = key
    return headers


def test_http_auth_ownership_recovery_and_version_conflict(monkeypatch) -> None:
    _setup(monkeypatch)
    first = TestClient(main_module.app)
    assert (
        first.post(
            "/api/v1/experiments/initialize",
            json={
                "sessionId": str(uuid4()),
                "dataset": {
                    "datasetVersion": "unauth-v1",
                    "points": [{"id": "p1", "x": 0, "y": 0}],
                },
                "randomSeed": 7,
                "configuration": {"k": 1},
            },
        ).status_code
        == 401
    )
    registered = first.post(
        "/api/v1/auth/register",
        json={"email": "first@example.edu", "password": "LearningPass123"},
        headers={"Origin": "http://127.0.0.1:3000"},
    )
    assert registered.status_code == 200
    session = first.post(
        "/api/v1/sessions",
        json={"knowledgeNodeId": "kmeans.basics"},
        headers=_headers(first, f"session-{uuid4()}"),
    )
    assert session.status_code == 200, session.text
    session_id = session.json()["id"]
    initialization = {
        "sessionId": session_id,
        "dataset": {
            "datasetVersion": "http-v1",
            "points": [
                {"id": "p1", "x": 0, "y": 0},
                {"id": "p2", "x": 1, "y": 0},
            ],
        },
        "randomSeed": 7,
        "configuration": {"k": 1},
    }
    wrong_origin = first.post(
        "/api/v1/experiments/initialize",
        json=initialization,
        headers={"Origin": "http://evil.example", "X-CSRF-Token": first.cookies.get("csl_csrf")},
    )
    assert wrong_origin.status_code == 403
    initialized = first.post(
        "/api/v1/experiments/initialize",
        json=initialization,
        headers=_headers(first, f"init-{uuid4()}"),
    )
    assert initialized.status_code == 200, initialized.text
    experiment_id = initialized.json()["experimentId"]
    assert first.get(f"/api/v1/experiments/{experiment_id}").json() == initialized.json()
    step = first.post(
        "/api/v1/experiments/step",
        json={"experimentId": experiment_id, "expectedVersion": 1},
        headers=_headers(first, f"step-{uuid4()}"),
    )
    assert step.status_code == 200
    stale = first.post(
        "/api/v1/experiments/step",
        json={"experimentId": experiment_id, "expectedVersion": 1},
        headers=_headers(first, f"stale-{uuid4()}"),
    )
    assert stale.status_code == 409
    assert stale.json()["details"]["currentVersion"] == 2

    other = TestClient(main_module.app)
    assert (
        other.post(
            "/api/v1/auth/register",
            json={"email": "other@example.edu", "password": "LearningPass123"},
            headers={"Origin": "http://127.0.0.1:3000"},
        ).status_code
        == 200
    )
    assert other.get(f"/api/v1/experiments/{experiment_id}").status_code == 404
    assert other.get(f"/api/v1/sessions/{session_id}").status_code == 404

    restored_device = TestClient(main_module.app)
    assert (
        restored_device.post(
            "/api/v1/auth/login",
            json={"email": "first@example.edu", "password": "LearningPass123"},
            headers={"Origin": "http://127.0.0.1:3000"},
        ).status_code
        == 200
    )
    assert (
        restored_device.get(f"/api/v1/sessions/{session_id}").json()["latestExperimentId"]
        == experiment_id
    )
    assert restored_device.get(f"/api/v1/experiments/{experiment_id}").json()["version"] == 2


@pytest.mark.parametrize(
    "algorithm,configuration",
    [
        ("kmeans", {"k": 2}),
        ("dbscan", {"eps": 1.1, "minSamples": 2}),
        ("agglomerative", {"k": 2, "linkage": "average"}),
        ("gmm", {"k": 2, "regularization": 0.001}),
        ("spectral", {"k": 2, "nNeighbors": 2, "sigma": 2}),
        ("fuzzy_cmeans", {"k": 2, "fuzzifier": 2}),
    ],
)
def test_persistent_http_accepts_six_algorithm_contracts(
    monkeypatch, algorithm: str, configuration: dict[str, object]
) -> None:
    _setup(monkeypatch)
    client = TestClient(main_module.app)
    assert (
        client.post(
            "/api/v1/auth/register",
            json={"email": f"{algorithm}@example.edu", "password": "LearningPass123"},
            headers={"Origin": "http://127.0.0.1:3000"},
        ).status_code
        == 200
    )
    session = client.post(
        "/api/v1/sessions",
        json={"knowledgeNodeId": "algorithm.basics"},
        headers=_headers(client, f"session-{algorithm}"),
    )
    assert session.status_code == 200
    initialized = client.post(
        "/api/v1/experiments/initialize",
        json={
            "sessionId": session.json()["id"],
            "dataset": {
                "datasetVersion": "six-v1",
                "points": [
                    {"id": "p1", "x": 0, "y": 0},
                    {"id": "p2", "x": 0, "y": 1},
                    {"id": "p3", "x": 10, "y": 10},
                    {"id": "p4", "x": 10, "y": 11},
                ],
            },
            "randomSeed": 7,
            "algorithm": algorithm,
            "configuration": configuration,
        },
        headers=_headers(client, f"init-{algorithm}"),
    )
    assert initialized.status_code == 200, initialized.text
    experiment_id = initialized.json()["experimentId"]
    assert client.get(f"/api/v1/experiments/{experiment_id}").json()["algorithm"] == algorithm
    run = client.post(
        "/api/v1/experiments/run",
        json={"experimentId": experiment_id, "expectedVersion": 1, "maxFrames": 2},
        headers=_headers(client, f"run-{algorithm}"),
    )
    assert run.status_code == 200, run.text
    assert len(run.json()["frames"]) <= 2


def test_tutor_http_sse_csrf_idempotency_and_action_ownership(monkeypatch) -> None:
    _setup(monkeypatch)
    owner = TestClient(main_module.app)
    stranger = TestClient(main_module.app)
    for client, email in ((owner, "tutor-http@example.edu"), (stranger, "stranger@example.edu")):
        assert (
            client.post(
                "/api/v1/auth/register",
                json={"email": email, "password": "LearningPass123"},
                headers={"Origin": "http://127.0.0.1:3000"},
            ).status_code
            == 200
        )
    session = owner.post(
        "/api/v1/sessions",
        json={"knowledgeNodeId": "kmeans.assignment"},
        headers=_headers(owner, "tutor-http-session"),
    )
    assert session.status_code == 200
    session_id = session.json()["id"]
    initialized = owner.post(
        "/api/v1/experiments/initialize",
        json={
            "sessionId": session_id,
            "dataset": {
                "datasetVersion": "tutor-http-v1",
                "points": [{"id": "p1", "x": 0, "y": 0}, {"id": "p2", "x": 1, "y": 0}],
            },
            "randomSeed": 7,
            "configuration": {"k": 1},
        },
        headers=_headers(owner, "tutor-http-experiment"),
    )
    assert initialized.status_code == 200, initialized.text
    conversation = owner.post(
        "/api/v1/conversations",
        json={"sessionId": session_id},
        headers=_headers(owner),
    )
    assert conversation.status_code == 200, conversation.text
    question = {
        "conversationId": conversation.json()["id"],
        "experimentId": initialized.json()["experimentId"],
        "experimentVersion": 1,
        "frameId": initialized.json()["frames"][0]["frameId"],
        "studentMessage": "请增加 k",
    }
    denied = owner.post("/api/v1/tutor/turns", json=question)
    assert denied.status_code == 403
    turn = owner.post(
        "/api/v1/tutor/turns", json=question, headers=_headers(owner, "tutor-http-turn")
    )
    assert turn.status_code == 200, turn.text
    assert (
        owner.post(
            "/api/v1/tutor/turns", json=question, headers=_headers(owner, "tutor-http-turn")
        ).json()
        == turn.json()
    )
    path = f"/api/v1/tutor/turns/{turn.json()['turnId']}/stream"
    assert owner.get(path).status_code == 403
    assert stranger.get(path, headers=_headers(stranger)).status_code == 404
    stream = owner.get(path, headers=_headers(owner))
    assert stream.status_code == 200, stream.text
    assert stream.headers["content-type"].startswith("text/event-stream")
    events = [
        json.loads(line[6:]) for line in stream.text.splitlines() if line.startswith("data: ")
    ]
    assert events[-1]["type"] == "completed"
    action = next(event["data"]["action"] for event in events if event["type"] == "teaching_action")
    resumed = owner.get(path, headers={**_headers(owner), "Last-Event-ID": "1"})
    assert "id: 1\n" not in resumed.text
    assert resumed.status_code == 200
    action_path = f"/api/v1/teaching-actions/{action['actionId']}/confirm"
    assert (
        stranger.post(
            action_path, json={"expectedExperimentVersion": 1}, headers=_headers(stranger)
        ).status_code
        == 404
    )
    confirmed = owner.post(
        action_path, json={"expectedExperimentVersion": 1}, headers=_headers(owner)
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["action"]["action"]["value"] == 2
    assert (
        owner.get(f"/api/v1/conversations/{conversation.json()['id']}/messages").json()["items"][1][
            "role"
        ]
        == "assistant"
    )


def test_research_http_default_off_withdrawal_and_explicit_deletion(monkeypatch) -> None:
    auth = _setup(monkeypatch)
    client = TestClient(main_module.app)
    assert client.get("/api/v1/research-consent").status_code == 401
    assert client.post(
        "/api/v1/auth/register",
        json={"email": "research-http@example.invalid", "password": "LearningPass123"},
        headers={"Origin": "http://127.0.0.1:3000"},
    ).status_code == 200
    state = client.get("/api/v1/research-consent")
    assert state.json()["status"] == "not_granted"
    assert state.json()["enabled"] is False
    assert client.put(
        "/api/v1/research-consent",
        json={"status": "granted", "textVersion": "1.0"},
        headers=_headers(client),
    ).status_code == 503
    main_module.app.state.research_service = ResearchService(auth.engine, consent_enabled=True)
    assert client.put(
        "/api/v1/research-consent",
        json={"status": "granted", "textVersion": "1.0"},
    ).status_code == 403
    granted = client.put(
        "/api/v1/research-consent",
        json={"status": "granted", "textVersion": "1.0"},
        headers=_headers(client),
    )
    assert granted.status_code == 200
    assert granted.json()["status"] == "granted"
    assert client.put(
        "/api/v1/research-consent",
        json={"status": "withdrawn", "textVersion": "1.0"},
        headers=_headers(client),
    ).json()["status"] == "withdrawn"
    assert client.post(
        "/api/v1/account/data-deletion-requests",
        json={"scope": "account_and_learning_data"},
        headers=_headers(client, "delete-http"),
    ).status_code == 422
    deletion = client.post(
        "/api/v1/account/data-deletion-requests",
        json={"scope": "account_and_learning_data", "confirm": True},
        headers=_headers(client, "delete-http"),
    )
    assert deletion.status_code == 200, deletion.text
    assert deletion.json()["status"] == "received"
    assert client.post(
        "/api/v1/account/data-deletion-requests",
        json={"scope": "account_and_learning_data", "confirm": True},
        headers=_headers(client, "delete-http"),
    ).json() == deletion.json()


def test_observer_http_settings_stream_and_response_ownership(monkeypatch) -> None:
    auth = _setup(monkeypatch)
    owner = TestClient(main_module.app)
    stranger = TestClient(main_module.app)
    for client, email in (
        (owner, "observer-http-owner@example.invalid"),
        (stranger, "observer-http-other@example.invalid"),
    ):
        assert client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "LearningPass123"},
            headers={"Origin": "http://127.0.0.1:3000"},
        ).status_code == 200
    assert owner.get("/api/v1/proactive-settings").json() == {"enabled": False}
    assert owner.put("/api/v1/proactive-settings", json={"enabled": True}).status_code == 403
    enabled = owner.put(
        "/api/v1/proactive-settings", json={"enabled": True}, headers=_headers(owner)
    )
    assert enabled.status_code == 200
    assert enabled.json() == {"enabled": True}
    session = owner.post(
        "/api/v1/sessions", json={"knowledgeNodeId": "kmeans.assignment"},
        headers=_headers(owner, "observer-http-session"),
    )
    assert session.status_code == 200
    session_id = session.json()["id"]
    initialized = owner.post(
        "/api/v1/experiments/initialize",
        json={
            "sessionId": session_id,
            "dataset": {
                "datasetVersion": "observer-http-v1",
                "points": [{"id": "p1", "x": 0, "y": 0}, {"id": "p2", "x": 1, "y": 0}],
            },
            "randomSeed": 7,
            "configuration": {"k": 1},
        },
        headers=_headers(owner, "observer-http-experiment"),
    )
    assert initialized.status_code == 200
    experiment_id = initialized.json()["experimentId"]
    owner_id = auth.principal(owner.cookies.get("csl_access")).user_id
    now = datetime.now(timezone.utc)
    with auth.engine.begin() as connection:
        for sequence in (1, 2):
            connection.execute(insert(learning_events).values(
                event_id=uuid4(), user_id=owner_id, session_id=UUID(session_id),
                sequence=sequence, event_type="experiment.reset", server_time=now,
                payload={
                    "source": "student", "target": experiment_id, "experimentVersion": 1,
                    "viewState": {
                        "visible": True, "typing": False, "animationState": "idle",
                    },
                },
            ))
    generated = main_module.app.state.observer_service.process_session(
        owner_id, UUID(session_id), "http-worker", now=now
    )
    assert generated["status"] == "candidate_created"
    stream_path = f"/api/v1/sessions/{session_id}/stream"
    assert owner.get(stream_path).status_code == 403
    assert stranger.get(stream_path, headers=_headers(stranger)).status_code == 404
    stream = owner.get(stream_path, headers=_headers(owner))
    assert stream.status_code == 200
    assert "event: intervention" in stream.text
    payload = json.loads(next(
        line[6:] for line in stream.text.splitlines() if line.startswith("data: ")
    ))
    assert payload["ruleCode"] == "repeated_reset"
    assert owner.get(
        stream_path, headers={**_headers(owner), "Last-Event-ID": "1"}
    ).text == ": heartbeat\n\n"
    respond_path = (
        f"/api/v1/sessions/{session_id}/interventions/{payload['candidateId']}/respond"
    )
    assert stranger.post(
        respond_path, json={"response": "dismissed"}, headers=_headers(stranger)
    ).status_code == 404
    response = owner.post(
        respond_path, json={"response": "dismissed"}, headers=_headers(owner)
    )
    assert response.status_code == 200
    assert response.json() == {"status": "dismissed"}
