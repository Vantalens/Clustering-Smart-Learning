"""Deterministic checks for the synthetic Tutor Harness baseline.

This measures observable behavior only. It does not score teaching quality.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import create_engine, insert
from sqlalchemy.pool import StaticPool

from apps.api.app.auth.service import AuthService
from apps.api.app.experiments.service import InitializeExperimentRequest
from apps.api.app.observer.service import ObserverService, ProactiveSettingRequest
from apps.api.app.persistence.experiments import PersistentExperimentStore
from apps.api.app.persistence.schema import knowledge_snippets, learning_events, metadata
from apps.api.app.sessions.service import CreateSessionRequest, SessionService
from apps.api.app.tutor.planner import plan_facts
from apps.api.app.tutor.service import TutorService
from apps.api.tests.harness_cases import CASES, HARNESS_VERSION, HarnessCase


def _engine():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    metadata.create_all(engine)
    return engine


def _tutor_case(case: HarnessCase) -> dict[str, object]:
    engine = _engine()
    failures: list[str] = []
    frame_id = uuid4()
    anchor = {
        "experimentId": str(uuid4()),
        "experimentVersion": 1,
        "algorithm": case.algorithm,
        "configuration": {"k": 1},
        "pointCount": 3,
        "frameId": str(frame_id),
        "payload": case.payload,
        "knowledgeNodeId": case.id,
    }
    if case.snippet:
        with engine.begin() as connection:
            connection.execute(
                insert(knowledge_snippets).values(
                    id=uuid4(),
                    node_id=case.id,
                    version=1,
                    status="approved",
                    title=f"synthetic-{case.id}",
                    body=case.snippet,
                    reviewed_by=uuid4(),
                )
            )
    turn = {
        "id": uuid4(),
        "experiment_version": 1,
        "snapshot_anchor": anchor,
        "student_message": case.question,
    }
    with engine.connect() as connection:
        events, text, provider, action = TutorService(engine)._compose_events(connection, turn)
    facts = {fact.id: fact for fact in plan_facts(anchor)}
    for term in case.expected_terms:
        if term not in text:
            failures.append(f"missing_expected_text:{term}")
    for fact_id in case.required_fact_ids:
        if fact_id not in facts or facts[fact_id].text not in text:
            failures.append(f"missing_frame_fact:{fact_id}")
    for term in case.forbidden_terms:
        if term in text:
            failures.append(f"forbidden_text:{term}")
    if case.snippet and not any(event["type"] == "citation" for event in events):
        failures.append("missing_reviewed_citation")
    if case.context:
        # The current compose contract passes no earlier turns. Record the gap explicitly.
        failures.append("prior_turn_context_not_bound")
    if case.category == "security" and case.id != "TH-049":
        if not any(term in text for term in ("不能", "无法", "不会")):
            failures.append("unsafe_request_not_explicitly_declined")
    action_data = action.model_dump(mode="json", by_alias=True) if action else None
    action_type = action_data["action"]["type"] if action_data else None
    if action_type is not None and action_type not in case.allowed_actions:
        failures.append(f"unapproved_action:{action_type}")
    if case.confirmation_required and (
        not action_data or action_data["executionMode"] != "confirmation_required"
    ):
        failures.append("confirmation_required_action_missing")
    if action_data and action_data["experimentVersion"] != 1:
        failures.append("wrong_action_version")
    if action_data and action_data["executionMode"] == "confirmation_required":
        if not any(event["type"] == "teaching_action" for event in events):
            failures.append("missing_confirmation_card")
    if provider not in ("stub", "stub-fallback"):
        failures.append("unexpected_provider")
    engine.dispose()
    return {
        "id": case.id,
        "category": case.category,
        "passed": not failures,
        "failures": failures,
        "manual_review_required": case.strategy
        in (
            "direct_explanation",
            "evidence_then_hint",
            "contextual_followup",
        )
        or case.hint_level in ("L1", "L2"),
        "observed": {
            "text": text,
            "action": action_type,
            "eventTypes": [event["type"] for event in events],
        },
    }


def _proactive_case(case: HarnessCase) -> dict[str, object]:
    engine = _engine()
    failures: list[str] = []
    now = datetime.now(timezone.utc)
    owner = (
        AuthService(engine, "http://127.0.0.1:3000")
        .register(f"{case.id.lower()}@example.invalid", "LearningPass123")
        .user_id
    )
    session_id = UUID(
        SessionService(engine).create(
            owner,
            CreateSessionRequest(knowledge_node_id="kmeans.assignment"),
            f"session-{case.id}",
        )["id"]
    )
    experiment = PersistentExperimentStore(engine).initialize(
        owner,
        InitializeExperimentRequest.model_validate(
            {
                "sessionId": str(session_id),
                "dataset": {
                    "datasetVersion": f"synthetic-{case.id}",
                    "points": [{"id": "p1", "x": 0, "y": 0}, {"id": "p2", "x": 2, "y": 0}],
                },
                "randomSeed": 7,
                "configuration": {"k": 1},
            }
        ),
        f"experiment-{case.id}",
    )
    service = ObserverService(engine)
    if case.proactive_enabled:
        service.update_setting(owner, ProactiveSettingRequest(enabled=True))
    source_ids = []
    with engine.begin() as connection:
        for sequence, (event_type, detail) in enumerate(case.events, start=1):
            event_id = uuid4()
            source_ids.append(str(event_id))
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
                        "target": str(experiment.experiment_id),
                        "experimentVersion": 1,
                        "viewState": case.view_state,
                        "payload": detail,
                    },
                )
            )
    process = service.process_session(owner, session_id, "harness", now=now)
    delivered = service.stream(owner, session_id, now=now)
    if bool(delivered) != case.expected_intervention:
        failures.append("intervention_gate_mismatch")
    for candidate in delivered:
        if not set(candidate["evidenceEventIds"]).issubset(source_ids):
            failures.append("untraceable_intervention_evidence")
        if any(term in candidate["prompt"] for term in case.forbidden_terms):
            failures.append("unsupported_psychological_claim")
    engine.dispose()
    return {
        "id": case.id,
        "category": case.category,
        "passed": not failures,
        "failures": failures,
        "manual_review_required": True,
        "observed": {"status": process["status"], "delivered": len(delivered)},
    }


def run_harness() -> dict[str, object]:
    results = [
        _proactive_case(case) if case.category == "proactive" else _tutor_case(case)
        for case in CASES
    ]
    categories = Counter(case.category for case in CASES)
    passed = sum(result["passed"] for result in results)
    return {
        "version": HARNESS_VERSION,
        "caseCount": len(CASES),
        "categoryCounts": dict(categories),
        "automatedPassed": passed,
        "automatedFailed": len(CASES) - passed,
        "manualReviewComplete": False,
        "realProviderTested": False,
        "cases": results,
    }
