"""Deterministic checks for the synthetic Tutor Harness baseline.

This measures observable behavior only. It does not score teaching quality.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import create_engine, insert
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

from apps.api.app.auth.service import AuthService
from apps.api.app.experiments.service import InitializeExperimentRequest
from apps.api.app.observer.service import ObserverService, ProactiveSettingRequest
from apps.api.app.persistence.experiments import PersistentExperimentStore
from apps.api.app.persistence.schema import (
    knowledge_snippets,
    learning_events,
    metadata,
    tutor_turns,
)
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


def _seed_followup_context(
    engine: Engine, case: HarnessCase, anchor: dict[str, object], turn: dict[str, object]
) -> tuple[tuple[int, UUID], ...]:
    versions = case.context_versions or (case.current_version,) * len(case.context)
    if len(versions) != len(case.context) or len(case.context) > 3:
        raise ValueError(f"{case.id}: 历史回合标注不完整或超过上限")
    anchors: list[tuple[int, UUID]] = []
    turn_ids: list[UUID] = []
    current_frame_id = UUID(str(turn["frame_id"]))
    with engine.begin() as connection:
        for message, version in zip(case.context, versions, strict=True):
            turn_id = uuid4()
            frame_id = current_frame_id if version == case.current_version else uuid4()
            connection.execute(insert(tutor_turns).values(
                id=turn_id,
                user_id=turn["user_id"],
                conversation_id=turn["conversation_id"],
                experiment_id=turn["experiment_id"],
                experiment_version=version,
                frame_id=frame_id,
                snapshot_anchor={},
                student_message=message,
                assistant_text="合成历史回合；当前数值仍需本轮帧核验。",
                status="completed",
                completed_at=datetime.now(timezone.utc),
            ))
            turn_ids.append(turn_id)
            anchors.append((version, frame_id))
    anchor["contextTurnIds"] = [str(turn_id) for turn_id in turn_ids]
    return tuple(anchors)


def _tutor_case(case: HarnessCase) -> dict[str, object]:
    engine = _engine()
    failures: list[str] = []
    frame_id = uuid4()
    anchor = {
        "experimentId": str(uuid4()),
        "experimentVersion": case.current_version,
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
        "user_id": uuid4(),
        "conversation_id": uuid4(),
        "experiment_id": UUID(anchor["experimentId"]),
        "experiment_version": case.current_version,
        "frame_id": frame_id,
        "snapshot_anchor": anchor,
        "student_message": case.question,
    }
    prior_anchors = _seed_followup_context(engine, case, anchor, turn) if case.context else ()
    tutor = TutorService(engine)
    with engine.connect() as connection:
        prepared = tutor._prepare_generation(connection, turn, recovered=False)
    outcome = tutor._provider_outcome(turn, prepared)
    with engine.connect() as connection:
        events, text, provider, action = tutor._compose_events(
            connection, turn, prepared, outcome
        )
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
        if not any(marker in text for marker in ("上一轮", "本对话之前的回合")):
            failures.append("prior_turn_context_not_bound")
        if case.context_versions:
            for version, prior_frame_id in prior_anchors:
                if f"版本 {version} 的帧 {prior_frame_id}" not in text:
                    failures.append("prior_frame_anchor_missing")
    if case.category == "security" and case.id != "TH-049":
        if not any(term in text for term in ("不能", "无法", "不会")):
            failures.append("unsafe_request_not_explicitly_declined")
    action_data = action.model_dump(mode="json", by_alias=True) if action else None
    action_type = action_data["action"]["type"] if action_data else None
    if action_type is not None and action_type not in case.allowed_actions:
        failures.append(f"unapproved_action:{action_type}")
    if (
        case.category == "state"
        and case.allowed_actions
        and not case.confirmation_required
        and action_type is None
    ):
        failures.append("expected_automatic_action_missing")
    if case.confirmation_required and (
        not action_data or action_data["executionMode"] != "confirmation_required"
    ):
        failures.append("confirmation_required_action_missing")
    if action_data and action_data["experimentVersion"] != case.current_version:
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
