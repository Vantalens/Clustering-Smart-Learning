from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, insert, select, text, update
from sqlalchemy.pool import StaticPool

from apps.api.app.auth.service import AuthService
from apps.api.app.challenges.service import ChallengeService, StartChallenge, SubmitChallenge
from apps.api.app.content.service import ContentService, ReviewRecord, digest
from apps.api.app.contrast.cases import CASES
from apps.api.app.experiments.service import ExperimentServiceError
from apps.api.app.learning.service import LearningService
from apps.api.app.observer.service import (
    InterventionResponseRequest,
    ObserverService,
    ProactiveSettingRequest,
)
from apps.api.app.operations import OperationalMetrics, RateLimiter
from apps.api.app.persistence.revision import REQUIRED_REVISION
from apps.api.app.persistence.schema import (
    challenge_attempts,
    content_release_audit,
    content_releases,
    deletion_receipts,
    experiments,
    intervention_candidates,
    knowledge_snippets,
    learning_events,
    learning_evidence,
    learning_sessions,
    metadata,
    provider_budgets,
    provider_call_audit,
    rate_limit_buckets,
    research_exports,
    review_schedules,
    tutor_stream_events,
    users,
)
from apps.api.app.research.deletion import SyntheticDeletionExecutor
from apps.api.app.research.service import DataDeletionRequest, ResearchService
from apps.api.app.sessions.service import CreateSessionRequest, SessionService
from apps.api.app.tutor.budget import RESERVED_TOKENS, ProviderBudget
from apps.api.app.tutor.planner import ProviderDraft
from apps.api.app.tutor.service import (
    ConfirmActionRequest,
    CreateConversationRequest,
    CreateTurnRequest,
    TutorService,
    _ProviderOutcome,
)
from scripts.teaching_content import review_pack


@pytest.fixture
def engine(monkeypatch):
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("CONTENT_SYNTHETIC_PREVIEW", "1")
    value = create_engine(
        "sqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    metadata.create_all(value)
    yield value
    value.dispose()


def owner_and_package(engine, email="fixture@example.invalid"):
    owner = AuthService(engine, "http://127.0.0.1:3000").register(email, "LearningPass123").user_id
    package = review_pack().model_copy(update={"release_id": "synthetic-v1", "status": "synthetic"})
    ContentService(engine).import_package(package, actor="synthetic-test", synthetic=True)
    return owner, package


def approved_fixture(release_id):
    # Test-only receipts exercise re-review; no real teacher approval is asserted.
    pack = review_pack().model_copy(update={"release_id": release_id, "status": "approved"})
    def receipt(content_hash):
        return ReviewRecord(
            reviewer_id=uuid4(), reviewer_name="synthetic-review-fixture",
            reviewed_at=datetime.now(timezone.utc), reason="fixture", content_hash=content_hash,
        )
    for item in pack.snippets:
        item.review = receipt(item.content_hash())
    for item in pack.cases:
        item.review = receipt(item.reviewed_hash())
    return pack


def test_local_legacy_readiness_bridge_preserves_rows_and_adds_published_assessment(
    tmp_path, monkeypatch,
):
    import importlib.util
    from pathlib import Path

    database = tmp_path / "legacy-readiness.sqlite"
    url = f"sqlite:///{database.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("APP_ENV", "local")
    cfg = Config("alembic.ini")
    command.upgrade(cfg, "20261008_0006")
    source = Path("apps/api/migrations/versions/20261011_0008_product_readiness.py")
    spec = importlib.util.spec_from_file_location("readiness_legacy_fixture", source)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    value = create_engine(url)
    with value.begin() as connection:
        for name in migration._TABLES:
            migration.metadata.tables[name].create(connection)
        connection.execute(insert(migration.metadata.tables["content_releases"]).values(
            id="legacy-fixture", digest="a" * 64, status="synthetic", manifest={"fixture": True},
        ))
    command.stamp(cfg, "20261010_0007")
    command.upgrade(cfg, "head")
    with value.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == (
            REQUIRED_REVISION
        )
        assert connection.execute(
            text("SELECT count(*) FROM learning_assessment_attempts")
        ).scalar_one() == 0
        assert connection.execute(select(
            migration.metadata.tables["content_releases"].c.manifest
        )).scalar_one() == {
            "fixture": True,
        }
    with pytest.raises(RuntimeError, match="Archive"):
        command.downgrade(cfg, "-1")
    value.dispose()


def start(engine, owner, package, case_id="MC-01-A", mode="practice"):
    task = next(item for item in package.cases if item.case_id == case_id)
    session_id = UUID(
        SessionService(engine).create(
            owner, CreateSessionRequest(knowledge_node_id=task.node_id), f"session:{uuid4()}"
        )["id"]
    )
    payload = StartChallenge(
        session_id=session_id,
        release_id=package.release_id,
        case_id=case_id,
        mode=mode,
        prediction="no",
    )
    response = ChallengeService(engine).start(owner, payload, f"start:{uuid4()}")
    return UUID(response["attemptId"]), session_id, payload


def test_content_requires_human_receipts_and_immutable_hashes(engine, monkeypatch):
    service = ContentService(engine)
    pack = review_pack()
    with pytest.raises(ValueError, match="Pending"):
        service.import_package(pack, actor="operator")
    approved = pack.model_copy(update={"status": "approved"})
    with pytest.raises(ValueError, match="receipt"):
        service.import_package(approved, actor="operator")
    # An explicit fixture receipt tests the import path; never ships as an actual review record.
    for item in approved.snippets:
        item.review = ReviewRecord(
            reviewer_id=uuid4(),
            reviewer_name="synthetic-review-fixture",
            reviewed_at=datetime.now(timezone.utc),
            reason="fixture",
            content_hash=item.content_hash(),
        )
    for item in approved.cases:
        item.review = ReviewRecord(
            reviewer_id=uuid4(),
            reviewer_name="synthetic-review-fixture",
            reviewed_at=datetime.now(timezone.utc),
            reason="fixture",
            content_hash=item.reviewed_hash(),
        )
    with pytest.raises(ValueError, match="Approved material"):
        service.import_package(approved, actor="fixture-test-only", synthetic=True)
    with engine.connect() as connection:
        for table in (content_releases, content_release_audit, knowledge_snippets):
            assert connection.execute(select(func.count()).select_from(table)).scalar_one() == 0
    result = service.import_package(approved, actor="fixture-test-only")
    assert service.import_package(approved, actor="fixture-test-only")["replayed"]
    with engine.connect() as connection:
        assert connection.execute(select(content_release_audit.c.reason)).scalar_one() == (
            "per-item human review manifest"
        )
    assert result["digest"] == digest(approved.model_dump(mode="json", by_alias=True))
    changed = approved.model_copy(deep=True)
    changed.snippets[0].body += "tampered"
    with pytest.raises(ValueError, match="receipt"):
        service.import_package(changed, actor="fixture-test-only")
    service.retire(approved.release_id, actor="fixture-test-only", reason="revoke")
    with pytest.raises(ValueError, match="retired"):
        service.import_package(approved, actor="fixture-test-only")
    monkeypatch.setenv("APP_ENV", "rc")
    with pytest.raises(ValueError, match="local"):
        service.import_package(
            pack.model_copy(update={"status": "synthetic"}),
            actor="fixture-test-only",
            synthetic=True,
        )


@pytest.mark.parametrize("retire_first", [False, True])
def test_rereview_reuses_unchanged_snippets_and_retires_only_unshared_sources(
    engine, monkeypatch, retire_first,
):
    import apps.api.app.content.service as content

    owner = AuthService(engine, "http://127.0.0.1:3000").register(
        "rereview@example.invalid", "LearningPass123"
    ).user_id
    service = ContentService(engine)
    first = approved_fixture("approved-first")
    service.import_package(first, actor="fixture-only")
    monkeypatch.setattr(content, "CHECKER_VERSION", content.CHECKER_VERSION + "-rereview")
    assert ChallengeService(engine).catalog(owner)["items"] == []
    if retire_first:
        service.retire(first.release_id, actor="fixture-only", reason="checker update")
    replacement = approved_fixture("approved-replacement")
    service.import_package(replacement, actor="fixture-only")
    service.retire(first.release_id, actor="fixture-only", reason="checker update")
    assert len(ChallengeService(engine).catalog(owner)["items"]) == 24
    with engine.connect() as connection:
        snippets = connection.execute(select(knowledge_snippets)).mappings().all()
        assert len(snippets) == len(replacement.snippets) == 9
        assert all(row["status"] == "approved" for row in snippets)
    changed = approved_fixture("approved-conflicting-snippet")
    changed.snippets[0].body += "changed"
    changed.snippets[0].review = replacement.snippets[0].review.model_copy(
        update={"content_hash": changed.snippets[0].content_hash()}
    )
    with pytest.raises(ValueError, match="immutable"):
        service.import_package(changed, actor="fixture-only")
    with engine.connect() as connection:
        assert connection.execute(select(content_releases.c.id).where(
            content_releases.c.id == changed.release_id
        )).first() is None
    service.retire(replacement.release_id, actor="fixture-only", reason="withdraw fixture")
    with engine.connect() as connection:
        assert set(connection.execute(select(knowledge_snippets.c.status)).scalars()) == {"retired"}


def test_drafts_and_synthetic_reviews_never_open_to_real_accounts(engine):
    owner, pack = owner_and_package(engine, email="learner@example.edu")
    assert ChallengeService(engine).catalog(owner)["items"] == []
    with pytest.raises(ExperimentServiceError, match="审核"):
        start(engine, owner, pack)


@pytest.mark.parametrize("change", ["case", "checker", "missing"])
def test_existing_release_rejects_deployed_case_or_checker_drift(engine, monkeypatch, change):
    import apps.api.app.content.service as content

    owner, pack = owner_and_package(engine)
    svc = ChallengeService(engine)
    predicted, _, _ = start(engine, owner, pack)
    running, _, _ = start(engine, owner, pack)
    ran = svc.run(owner, running)
    original = content.CASES[0]
    if change == "case":
        monkeypatch.setattr(content, "CASES", (replace(original, title="changed"), *CASES[1:]))
    elif change == "checker":
        monkeypatch.setattr(content, "CHECKER_VERSION", "unreviewed-checker")
    else:
        monkeypatch.setattr(content, "CASES", CASES[1:])
    assert not any(item["caseId"] == original.case_id for item in svc.catalog(owner)["items"])
    with pytest.raises(ExperimentServiceError) as error:
        start(engine, owner, pack)
    assert error.value.code == "CONTENT_CHANGED"
    with pytest.raises(ExperimentServiceError) as error:
        svc.run(owner, predicted)
    assert error.value.code == "CONTENT_CHANGED"
    with pytest.raises(ExperimentServiceError) as error:
        svc.submit(owner, running, SubmitChallenge(
            conclusion="no", explanation="冻结旧帧。",
            evidence_frame_ids=[ran["result"][side]["frames"][-1]["frameId"]
                                for side in ("left", "right")],
        ))
    assert error.value.code == "CONTENT_CHANGED"
    with engine.connect() as connection:
        assert connection.execute(
            select(func.count()).select_from(learning_evidence)
        ).scalar_one() == 0


@pytest.mark.parametrize("case_id", [case.case_id for case in CASES])
def test_six_algorithm_persisted_pairs_and_immutable_answer(engine, case_id):
    owner, pack = owner_and_package(engine)
    svc = ChallengeService(engine)
    attempt_id, session_id, _ = start(engine, owner, pack, case_id)
    ran = svc.run(owner, attempt_id)
    assert svc.run(owner, attempt_id) == ran
    frames = [ran["result"][side]["frames"][-1]["frameId"] for side in ("left", "right")]
    submission = SubmitChallenge(
        conclusion="no", explanation="两侧固定条件与完成帧可核验。", evidence_frame_ids=frames
    )
    answered = svc.submit(owner, attempt_id, submission)
    assert answered["status"] == "completed"
    assert answered["submission"]["explanationReview"] == "pending_human_review"
    assert answered["contentStatus"] == "synthetic"
    assert answered["predictionPrompt"]
    assert svc.submit(owner, attempt_id, submission) == answered
    with pytest.raises(ExperimentServiceError, match="不可改写"):
        svc.submit(owner, attempt_id, submission.model_copy(update={"conclusion": "yes"}))
    with engine.connect() as connection:
        assert (
            connection.execute(select(func.count()).select_from(learning_evidence)).scalar_one()
            == 2
        )
        assert (
            connection.execute(
                select(learning_sessions.c.id).where(learning_sessions.c.id == session_id)
            ).scalar_one()
            == session_id
        )


def test_assessment_enforces_tutor_block_on_all_server_paths_and_reassesses(engine):
    owner, pack = owner_and_package(engine)
    svc = ChallengeService(engine)
    practice_id, _, _ = start(engine, owner, pack)
    practice = svc.run(owner, practice_id)
    svc.submit(
        owner,
        practice_id,
        SubmitChallenge(
            conclusion="no",
            explanation="同数据同 K 比较 SSE。",
            evidence_frame_ids=[
                practice["result"][side]["frames"][-1]["frameId"] for side in ("left", "right")
            ],
        ),
    )

    assessment_id, session_id, _ = start(engine, owner, pack, case_id="MC-01-B", mode="assessment")
    assessment = svc.run(owner, assessment_id)
    assert "programTruth" not in assessment["result"]
    tutor = TutorService(engine)
    conversation = UUID(
        tutor.create_conversation(owner, CreateConversationRequest(session_id=session_id))["id"]
    )
    experiment = assessment["result"]["right"]
    with pytest.raises(ExperimentServiceError) as error:
        tutor.create_turn(
            owner,
            CreateTurnRequest(
                conversation_id=conversation,
                student_message="提示",
                experiment_id=experiment["experimentId"],
                experiment_version=experiment["version"],
            ),
            "exam-turn",
        )
    assert error.value.code == "ASSESSMENT_TUTOR_DISABLED"
    with pytest.raises(ExperimentServiceError, match="关闭"):
        tutor.messages(owner, conversation)
    with pytest.raises(ExperimentServiceError, match="关闭"):
        tutor.regenerate(owner, uuid4())
    with pytest.raises(ExperimentServiceError, match="关闭"):
        tutor.confirm_action(owner, uuid4(), ConfirmActionRequest(expected_experiment_version=1))
    with pytest.raises(ExperimentServiceError, match="关闭"):
        tutor.stream_events(owner, uuid4())
    done = svc.submit(
        owner,
        assessment_id,
        SubmitChallenge(
            conclusion="no",
            explanation="初始化不同导致不同局部终止。",
            evidence_frame_ids=[
                assessment["result"][side]["frames"][-1]["frameId"] for side in ("left", "right")
            ],
        ),
    )
    assert done["submission"]["programScores"]["transfer"] == 1
    assert LearningService(engine).learning_map(owner).nodes[2].mastery is not None
    assert (
        tutor.create_turn(
            owner,
            CreateTurnRequest(
                conversation_id=conversation,
                student_message="当前阶段",
                experiment_id=experiment["experimentId"],
                experiment_version=experiment["version"],
            ),
            "after-exam",
        )["status"]
        == "queued"
    )


def test_entering_assessment_persists_cancellation_for_a_pending_tutor(engine):
    owner, pack = owner_and_package(engine)
    svc = ChallengeService(engine)
    attempt_id, session_id, _ = start(engine, owner, pack)
    experiment = svc.run(owner, attempt_id)["result"]["left"]
    tutor = TutorService(engine)
    conversation = UUID(
        tutor.create_conversation(owner, CreateConversationRequest(session_id=session_id))["id"]
    )
    turn_id = UUID(
        tutor.create_turn(
            owner,
            CreateTurnRequest(
                conversation_id=conversation,
                student_message="当前帧",
                experiment_id=experiment["experimentId"],
                experiment_version=experiment["version"],
            ),
            "queued-before-exam",
        )["turnId"]
    )
    exam_id, _, _ = start(engine, owner, pack, case_id="MC-01-B", mode="assessment")
    with engine.connect() as connection:
        event = connection.execute(
            select(tutor_stream_events.c.event).where(
                tutor_stream_events.c.turn_id == turn_id,
            )
        ).scalar_one()
    assert event["type"] == "completed" and event["data"]["finishReason"] == "cancelled"
    svc.abandon(owner, exam_id)
    assert tutor.stream_events(owner, turn_id) == [event]


def test_catalog_recovers_orphaned_assessment_only_for_owner_even_after_retirement(engine):
    from apps.api.app.challenges.service import require_tutor_allowed

    owner, pack = owner_and_package(engine)
    exam_id, _, _ = start(engine, owner, pack, mode="assessment")
    other = AuthService(engine, "http://127.0.0.1:3000").register(
        "other-recovery@example.invalid", "LearningPass123"
    ).user_id
    recovered = ChallengeService(engine).catalog(owner)["activeAssessment"]
    assert recovered == {"attemptId": str(exam_id), "caseId": "MC-01-A", "status": "predicted"}
    assert ChallengeService(engine).catalog(other)["activeAssessment"] is None
    with engine.begin() as connection:
        with pytest.raises(ExperimentServiceError, match="关闭"):
            require_tutor_allowed(connection, owner)
    ContentService(engine).retire(pack.release_id, actor="fixture", reason="withdraw")
    assert ChallengeService(engine).catalog(owner)["activeAssessment"] == recovered
    with pytest.raises(ExperimentServiceError) as error:
        ChallengeService(engine).abandon(other, exam_id)
    assert error.value.code == "RESOURCE_NOT_FOUND"
    ChallengeService(engine).abandon(owner, exam_id)
    assert ChallengeService(engine).catalog(owner)["activeAssessment"] is None
    with engine.begin() as connection:
        require_tutor_allowed(connection, owner)


@pytest.mark.parametrize("mode", ["practice", "assessment"])
@pytest.mark.parametrize("withdrawal", ["retired", "stale"])
def test_start_retry_recovers_saved_attempt_before_mutable_content_checks(
    engine, monkeypatch, mode, withdrawal,
):
    import apps.api.app.content.service as content

    owner, pack = owner_and_package(engine)
    session_id = UUID(SessionService(engine).create(
        owner, CreateSessionRequest(knowledge_node_id=pack.cases[0].node_id), "lost-start-session"
    )["id"])
    payload = StartChallenge(session_id=session_id, release_id=pack.release_id,
        case_id=pack.cases[0].case_id, mode=mode, prediction="no")
    svc = ChallengeService(engine)
    saved = svc.start(owner, payload, "lost-start")
    if withdrawal == "retired":
        ContentService(engine).retire(pack.release_id, actor="fixture", reason="withdraw")
    else:
        monkeypatch.setattr(content, "CHECKER_VERSION", content.CHECKER_VERSION + "-stale")
    assert svc.start(owner, payload, "lost-start") == saved
    with pytest.raises(ExperimentServiceError) as error:
        svc.start(owner, payload.model_copy(update={"prediction": "yes"}), "lost-start")
    assert error.value.code == "IDEMPOTENCY_KEY_CONFLICT"
    with pytest.raises(ExperimentServiceError) as error:
        svc.start(owner, payload, "new-start")
    assert error.value.code in {"CONTENT_NOT_APPROVED", "CONTENT_CHANGED"}
    with engine.connect() as connection:
        assert connection.execute(
            select(func.count()).select_from(challenge_attempts)
        ).scalar_one() == 1


@pytest.mark.parametrize("candidate_status", ["pending", "delivered"])
def test_assessment_cancels_and_blocks_observer_hints_across_sessions(engine, candidate_status):
    owner, pack = owner_and_package(engine)
    practice_id, session_id, _ = start(engine, owner, pack)
    ChallengeService(engine).run(owner, practice_id)
    observer = ObserverService(engine)
    observer.update_setting(owner, ProactiveSettingRequest(enabled=True))
    now = datetime.now(timezone.utc)
    with engine.begin() as connection:
        latest = connection.execute(
            select(experiments.c.id, experiments.c.current_version)
            .where(experiments.c.session_id == session_id)
            .order_by(experiments.c.created_at.desc(), experiments.c.id.desc())
            .limit(1)
        ).one()
        for sequence in (1, 2):
            connection.execute(
                insert(learning_events).values(
                    event_id=uuid4(), user_id=owner, session_id=session_id, sequence=sequence,
                    event_type="experiment.reset", server_time=now,
                    payload={
                        "source": "student", "target": str(latest.id),
                        "experimentVersion": latest.current_version,
                        "viewState": {"visible": True, "typing": False, "animationState": "idle"},
                    },
                )
            )
    candidate = observer.process_session(owner, session_id, "fixture", now=now)
    assert candidate["status"] == "candidate_created"
    candidate_id = UUID(candidate["candidateId"])
    if candidate_status == "delivered":
        assert len(observer.stream(owner, session_id, now=now)) == 1
    exam_id, exam_session, _ = start(engine, owner, pack, mode="assessment")
    assert exam_session != session_id
    with engine.begin() as connection:
        assert connection.execute(
            select(intervention_candidates.c.status).where(
                intervention_candidates.c.id == candidate_id
            )
        ).scalar_one() == "cancelled"
        # A restored/pre-upgrade candidate must also be blocked at the delivery boundary.
        connection.execute(
            update(intervention_candidates).where(intervention_candidates.c.id == candidate_id)
            .values(status="delivered")
        )
        connection.execute(
            insert(learning_events).values(
                event_id=uuid4(), user_id=owner, session_id=session_id, sequence=3,
                event_type="experiment.reset", server_time=now,
                payload={
                    "source": "student", "target": str(latest.id),
                    "experimentVersion": latest.current_version,
                    "viewState": {"visible": True, "typing": False, "animationState": "idle"},
                },
            )
        )
    assert observer.stream(owner, session_id, now=now) == []
    assert observer.process_session(owner, session_id, "fixture", now=now) == {
        "status": "assessment_blocked", "lastEventSequence": 2,
    }
    with pytest.raises(ExperimentServiceError) as error:
        observer.respond(
            owner, session_id, candidate_id, InterventionResponseRequest(response="accepted")
        )
    assert error.value.code == "ASSESSMENT_TUTOR_DISABLED"
    with engine.begin() as connection:
        connection.execute(
            update(intervention_candidates).where(intervention_candidates.c.id == candidate_id)
            .values(status="cancelled")
        )
    ChallengeService(engine).abandon(owner, exam_id)
    assert observer.process_session(
        owner, session_id, "fixture", now=now + timedelta(minutes=3)
    )["status"] == "candidate_created"


@pytest.mark.parametrize("withdrawal", ["retired", "stale"])
def test_saved_answer_replays_without_new_evidence_after_content_withdrawal(
    engine, monkeypatch, withdrawal,
):
    import apps.api.app.content.service as content

    owner, pack = owner_and_package(engine)
    svc = ChallengeService(engine)
    attempt_id, _, _ = start(engine, owner, pack)
    ran = svc.run(owner, attempt_id)
    payload = SubmitChallenge(conclusion="no", explanation="两侧完成帧的结构化结论。",
        evidence_frame_ids=[ran["result"][side]["frames"][-1]["frameId"]
                            for side in ("left", "right")])
    saved = svc.submit(owner, attempt_id, payload)
    if withdrawal == "retired":
        ContentService(engine).retire(pack.release_id, actor="fixture", reason="withdraw")
    else:
        monkeypatch.setattr(content, "CHECKER_VERSION", content.CHECKER_VERSION + "-stale")
    assert svc.submit(owner, attempt_id, payload)["submission"] == saved["submission"]
    with pytest.raises(ExperimentServiceError) as error:
        svc.submit(owner, attempt_id, payload.model_copy(update={"conclusion": "yes"}))
    assert error.value.code == "ANSWER_IMMUTABLE"
    with engine.connect() as connection:
        assert connection.execute(
            select(func.count()).select_from(learning_evidence)
        ).scalar_one() == 2


def test_content_retirement_and_frame_forgery_block_learning_writes(engine):
    owner, pack = owner_and_package(engine)
    svc = ChallengeService(engine)
    attempt_id, _, _ = start(engine, owner, pack)
    svc.run(owner, attempt_id)
    with pytest.raises(ExperimentServiceError, match="完成帧"):
        svc.submit(
            owner,
            attempt_id,
            SubmitChallenge(
                conclusion="no", explanation="guess", evidence_frame_ids=[uuid4(), uuid4()]
            ),
        )
    ContentService(engine).retire(pack.release_id, actor="fixture", reason="revoke")
    with pytest.raises(ExperimentServiceError, match="撤回"):
        svc.run(owner, attempt_id)
    with engine.connect() as connection:
        assert (
            connection.execute(select(func.count()).select_from(learning_evidence)).scalar_one()
            == 0
        )


def test_retirement_invalidates_existing_scores_without_erasing_original_answers(engine):
    owner, pack = owner_and_package(engine)
    svc = ChallengeService(engine)
    attempt_id, _, _ = start(engine, owner, pack)
    ran = svc.run(owner, attempt_id)
    svc.submit(
        owner,
        attempt_id,
        SubmitChallenge(
            conclusion="no",
            explanation="引用两侧帧。",
            evidence_frame_ids=[
                ran["result"][side]["frames"][-1]["frameId"] for side in ("left", "right")
            ],
        ),
    )
    content = ContentService(engine)
    content.retire(pack.release_id, actor="fixture", reason="withdraw")
    content.retire(pack.release_id, actor="fixture", reason="retry")
    with engine.connect() as connection:
        assert set(connection.execute(select(learning_evidence.c.status)).scalars()) == {
            "invalidated"
        }
    historical = svc.get(owner, attempt_id)
    assert historical["contentStatus"] == "retired" and historical["submission"] is not None


def test_shared_budget_survives_restart_and_keeps_late_and_unknown_usage(engine):
    first = ProviderBudget(engine, call_limit=2, token_limit=2 * RESERVED_TOKENS)
    turn_id, claim = uuid4(), uuid4()
    assert first.reserve(turn_id, claim, "deepseek-flash")
    second = ProviderBudget(engine, call_limit=2, token_limit=2 * RESERVED_TOKENS)
    assert not second.reserve(turn_id, uuid4(), "deepseek-flash")
    first.settle(turn_id, claim, None, disposition="stopped")
    second.settle(
        turn_id,
        claim,
        _ProviderOutcome(
            draft=ProviderDraft("ok", (), input_tokens=20, output_tokens=7, model="deepseek-flash")
        ),
        disposition="stopped",
    )
    third_id, third_claim = uuid4(), uuid4()
    assert second.reserve(third_id, third_claim, "deepseek-flash")
    second.settle(
        third_id, third_claim, _ProviderOutcome(error=TimeoutError()), disposition="timeout"
    )
    assert not second.reserve(uuid4(), uuid4(), "deepseek-flash")
    second.settle(
        turn_id,
        claim,
        _ProviderOutcome(
            draft=ProviderDraft("ok", (), input_tokens=20, output_tokens=7, model="deepseek-flash")
        ),
        disposition="stopped",
    )
    with engine.connect() as connection:
        rows = connection.execute(select(provider_call_audit)).mappings().all()
        assert {row["status"] for row in rows} == {"known", "unknown"}
        assert (
            connection.execute(select(provider_budgets.c.tokens_reserved)).scalar_one()
            == RESERVED_TOKENS + 27
        )


def test_atomic_budget_competing_instances(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'quota.sqlite'}")
    metadata.create_all(engine)
    try:

        def reserve(_):
            return ProviderBudget(engine, call_limit=1, token_limit=RESERVED_TOKENS).reserve(
                uuid4(), uuid4(), "model"
            )

        with ThreadPoolExecutor(max_workers=4) as pool:
            assert sum(pool.map(reserve, range(8))) == 1
    finally:
        engine.dispose()


def test_stop_before_final_claim_lock_keeps_receipt_disposition_consistent(engine, monkeypatch):
    owner, pack = owner_and_package(engine)
    attempt_id, session_id, _ = start(engine, owner, pack)
    experiment = ChallengeService(engine).run(owner, attempt_id)["result"]["left"]
    tutor = TutorService(engine)
    tutor.budget = ProviderBudget(engine, call_limit=1, token_limit=RESERVED_TOKENS)
    conversation = UUID(tutor.create_conversation(
        owner, CreateConversationRequest(session_id=session_id)
    )["id"])
    turn_id = UUID(tutor.create_turn(owner, CreateTurnRequest(
        conversation_id=conversation, student_message="当前帧",
        experiment_id=experiment["experimentId"], experiment_version=experiment["version"],
    ), "receipt-stop-race")["turnId"])
    returned, stopped = False, False
    original_turn = tutor._turn

    def provider_outcome(turn, prepared):
        nonlocal returned
        assert tutor.budget.reserve(turn_id, turn["generation_token"], "synthetic")
        returned = True
        return _ProviderOutcome(draft=ProviderDraft(
            "synthetic", (), input_tokens=10, output_tokens=5, model="synthetic"
        ))

    def stop_before_lock(connection, user_id, requested_id, *, lock=False):
        nonlocal stopped
        if lock and returned and not stopped:
            stopped = True
            tutor.stop(owner, turn_id)
        return original_turn(connection, user_id, requested_id, lock=lock)

    monkeypatch.setattr(tutor, "_provider_outcome", provider_outcome)
    monkeypatch.setattr(tutor, "_turn", stop_before_lock)
    events = tutor.stream_events(owner, turn_id)
    assert stopped and events[0]["data"]["finishReason"] == "cancelled"
    with engine.connect() as connection:
        receipt = connection.execute(select(provider_call_audit)).mappings().one()
        assert receipt["status"] == "known" and receipt["disposition"] == "stopped"
        assert (receipt["input_tokens"], receipt["output_tokens"]) == (10, 5)


def test_new_answer_preserves_superseded_review_cancellation_history(engine):
    owner, pack = owner_and_package(engine)
    svc = ChallengeService(engine)
    prior_ids = []
    for index in range(3):
        attempt_id, _, _ = start(
            engine, owner, pack, case_id="MC-01-B" if index == 1 else "MC-01-A",
            mode="practice" if index == 0 else "assessment",
        )
        ran = svc.run(owner, attempt_id)
        svc.submit(owner, attempt_id, SubmitChallenge(
            conclusion="no", explanation="完成帧提供结构化依据。",
            evidence_frame_ids=[ran["result"][side]["frames"][-1]["frameId"]
                                for side in ("left", "right")],
        ))
        if index == 1:
            with engine.begin() as connection:
                prior_ids = list(connection.execute(select(review_schedules.c.id)).scalars())
                assert prior_ids
                connection.execute(update(review_schedules).where(
                    review_schedules.c.id.in_(prior_ids)
                ).values(status="cancelled",
                         created_at=datetime.now(timezone.utc) - timedelta(days=1)))
    with engine.connect() as connection:
        statuses = set(connection.execute(select(review_schedules.c.status).where(
            review_schedules.c.id.in_(prior_ids)
        )).scalars())
        assert statuses == {"cancelled"}


@pytest.mark.parametrize("previous_mode", ["practice", "assessment", "abandoned"])
def test_seen_case_is_review_and_only_unseen_case_creates_transfer(engine, previous_mode):
    owner, pack = owner_and_package(engine)
    svc = ChallengeService(engine)
    previous_id, _, _ = start(engine, owner, pack, case_id="MC-01-B",
        mode="assessment" if previous_mode == "assessment" else "practice")
    def finish(attempt_id):
        ran = svc.run(owner, attempt_id)
        return svc.submit(owner, attempt_id, SubmitChallenge(
            conclusion="no", explanation="比较两侧完成帧的结构化证据。",
            evidence_frame_ids=[ran["result"][side]["frames"][-1]["frameId"]
                                for side in ("left", "right")],
        ))
    if previous_mode == "abandoned":
        svc.abandon(owner, previous_id)
    else:
        finish(previous_id)
    repeated_id, _, _ = start(engine, owner, pack, case_id="MC-01-B", mode="assessment")
    repeated = finish(repeated_id)
    assert repeated["submission"]["transferEligible"] is False
    assert "transfer" not in repeated["submission"]["programScores"]
    with engine.connect() as connection:
        rows = connection.execute(select(learning_evidence).where(
            learning_evidence.c.source_id == repeated_id
        )).mappings().all()
        assert {row["category"] for row in rows} == {"prediction", "practice"}
        assert not any(row["assisted"] for row in rows)
    unseen_id, _, _ = start(engine, owner, pack, case_id="MC-01-A", mode="assessment")
    unseen = finish(unseen_id)
    assert unseen["submission"]["transferEligible"] is True
    assert unseen["submission"]["programScores"]["transfer"] == 1


def test_reassessment_completes_prior_pending_review_before_creating_new_schedule(engine):
    owner, pack = owner_and_package(engine)
    svc = ChallengeService(engine)
    def finish(case_id, mode):
        attempt_id, _, _ = start(engine, owner, pack, case_id=case_id, mode=mode)
        ran = svc.run(owner, attempt_id)
        payload = SubmitChallenge(conclusion="no", explanation="提交完成帧证据。",
            evidence_frame_ids=[ran["result"][side]["frames"][-1]["frameId"]
                                for side in ("left", "right")])
        return attempt_id, payload, svc.submit(owner, attempt_id, payload)
    finish("MC-01-A", "practice")
    finish("MC-01-B", "assessment")
    with engine.connect() as connection:
        before = dict(connection.execute(
            select(review_schedules.c.id, review_schedules.c.status)
        ).all())
    assert "pending" in before.values() and "cancelled" in before.values()
    attempt_id, payload, completed = finish("MC-01-A", "assessment")
    assert svc.submit(owner, attempt_id, payload) == completed
    with engine.connect() as connection:
        after = dict(connection.execute(
            select(review_schedules.c.id, review_schedules.c.status)
        ).all())
    for review_id, status in before.items():
        assert after[review_id] == ("completed" if status == "pending" else status)
    assert any(
        status == "pending" and review_id not in before for review_id, status in after.items()
    )


def test_deletion_is_atomic_retryable_and_invalidates_exports_without_deleting_other_user(engine):
    owner, pack = owner_and_package(engine)
    start(engine, owner, pack)
    keeper = (
        AuthService(engine, "http://127.0.0.1:3000")
        .register("keep@example.invalid", "LearningPass123")
        .user_id
    )
    executor = SyntheticDeletionExecutor(
        engine, salt=b"test-private-salt" * 3, allowed_users=frozenset({owner})
    )
    export_id = executor.register_export({owner}, "a" * 64)
    request = ResearchService(engine).request_deletion(
        owner,
        DataDeletionRequest(scope="account_and_learning_data", confirm=True),
        "delete-fixture",
    )
    limiter = RateLimiter(engine)
    for scope in ("compute", "tutor", "tutor-stream"):
        assert limiter.consume(scope, str(owner), 20, 60, account_id=owner, now=1)
        assert limiter.consume(scope, str(keeper), 20, 60, account_id=keeper, now=1)
    assert limiter.consume("compute", "127.0.0.1", 20, 60, now=1)
    assert limiter.consume("login", "127.0.0.1", 20, 60, now=1)
    owner_digest = sha256(str(owner).encode("utf-8")).hexdigest()
    with engine.connect() as connection:
        retained_buckets = {
            row.id: (row.window_start, row._mapping["count"])
            for row in connection.execute(select(rate_limit_buckets))
            if not row.id.endswith(owner_digest)
        }
    result = executor.execute(UUID(request["requestId"]))
    assert executor.execute(UUID(request["requestId"])) == result
    assert result["status"] == "fulfilled" and result["invalidatedExportDigests"] == ["a" * 64]
    assert result["deletedRows"]["rate_limit_buckets"] == 3
    for scope in ("compute", "tutor", "tutor-stream"):
        assert not limiter.consume(scope, str(owner), 20, 60, account_id=owner, now=1)
    with engine.connect() as connection:
        assert {
            row.id: (row.window_start, row._mapping["count"])
            for row in connection.execute(select(rate_limit_buckets))
        } == retained_buckets
        assert connection.execute(select(users.c.id)).scalars().all() == [keeper]
        assert (
            connection.execute(select(func.count()).select_from(deletion_receipts)).scalar_one()
            == 1
        )
        assert (
            connection.execute(
                select(research_exports.c.status).where(research_exports.c.id == export_id)
            ).scalar_one()
            == "invalidated"
        )


def test_real_account_and_foreign_deletion_request_are_rejected(engine):
    owner, _ = owner_and_package(engine, "real@example.edu")
    executor = SyntheticDeletionExecutor(
        engine, salt=b"test-private-salt" * 3, allowed_users=frozenset({owner})
    )
    request = ResearchService(engine).request_deletion(
        owner, DataDeletionRequest(scope="account_and_learning_data", confirm=True), "delete-real"
    )
    with pytest.raises(ValueError, match="Real"):
        executor.execute(UUID(request["requestId"]))
    with pytest.raises(ValueError, match="allowlisted"):
        executor.execute(uuid4())


def test_synthetic_retention_and_restore_exclusions_preserve_nonmatching_accounts(engine):
    expired, _ = owner_and_package(engine, "expired@example.invalid")
    keeper = (
        AuthService(engine, "http://127.0.0.1:3000")
        .register("keeper@example.invalid", "LearningPass123")
        .user_id
    )
    with engine.begin() as connection:
        connection.execute(
            update(users)
            .where(users.c.id == expired)
            .values(created_at=datetime.now(timezone.utc) - timedelta(days=31))
        )
    executor = SyntheticDeletionExecutor(
        engine, salt=b"test-private-salt" * 3, allowed_users=frozenset({expired, keeper})
    )
    proofs = executor.purge_expired(retention_days=30)
    assert len(proofs) == 1 and proofs[0]["status"] == "fulfilled"
    assert executor.purge_expired(retention_days=30) == []
    assert executor.exclude_restored({executor.subject_digest(expired)}) == []
    with engine.begin() as connection:
        # Simulated stale backup resurrects an old synthetic identity; this is not a live backup.
        connection.execute(
            insert(users).values(
                id=expired, email="expired@example.invalid", password_hash="synthetic-placeholder"
            )
        )
    assert len(executor.exclude_restored({executor.subject_digest(expired)})) == 1
    with engine.connect() as connection:
        assert connection.execute(select(users.c.id)).scalars().all() == [keeper]


def test_shared_rate_limit_reset_and_metrics_alerts(engine):
    first, second = RateLimiter(engine), RateLimiter(engine)
    owner = uuid4()
    with engine.begin() as connection:
        connection.execute(insert(users).values(
            id=owner, email="shared-limit@example.invalid", password_hash="fixture-only"
        ))
    assert first.consume("compute", str(owner), 2, 60, account_id=owner, now=1)
    assert second.consume("compute", str(owner), 2, 60, account_id=owner, now=1)
    assert not first.consume("compute", str(owner), 2, 60, account_id=owner, now=1)
    assert second.consume("compute", str(owner), 2, 60, account_id=owner, now=61)
    metrics = OperationalMetrics()
    for _ in range(20):
        metrics.record("/api/v1/experiments/run", 503, 600)
    assert {alert["code"] for alert in metrics.snapshot(engine)["alerts"]} == {
        "API_P95_HIGH",
        "API_ERROR_RATE",
    }


@pytest.mark.parametrize("persistent", [False, True])
def test_anonymous_rate_limits_expire_without_persisting_ip_identifiers(engine, persistent):
    from hashlib import sha256

    limiter = RateLimiter(engine if persistent else None)
    assert limiter.consume("login", "192.0.2.1", 2, 60, now=1)
    assert limiter.consume("login", "192.0.2.1", 2, 60, now=2)
    assert not limiter.consume("login", "192.0.2.1", 2, 60, now=3)
    assert limiter.consume("register", "192.0.2.2", 2, 60, now=3)
    assert all("192.0.2." not in key for key in limiter._memory)
    assert "login:" + sha256(b"192.0.2.1").hexdigest() not in limiter._memory
    with engine.connect() as connection:
        assert connection.execute(
            select(func.count()).select_from(rate_limit_buckets)
        ).scalar_one() == 0
    assert limiter.consume("login", "192.0.2.1", 2, 60, now=61)
    assert len(limiter._memory) == 1  # Expired counters from other scopes are also purged.


def test_anonymous_rate_limit_capacity_preserves_active_counters(engine, monkeypatch):
    monkeypatch.setattr("apps.api.app.operations.MAX_MEMORY_BUCKETS", 4)
    limiter = RateLimiter(engine)
    for suffix in range(4):
        assert limiter.consume("login", f"192.0.2.{suffix}", 1, 60, now=1)
    assert not limiter.consume("login", "192.0.2.99", 1, 60, now=2)
    assert not limiter.consume("login", "192.0.2.0", 1, 60, now=2)
    assert len(limiter._memory) == 4
    assert limiter.consume("login", "192.0.2.99", 1, 60, now=61)
    assert len(limiter._memory) == 1


def test_new_migration_roundtrip_and_data_bearing_rollback_guard(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migration.sqlite'}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            assert (
                connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
                == REQUIRED_REVISION
            )
        command.downgrade(config, "20261008_0006")
        command.upgrade(config, "head")
        with engine.begin() as connection:
            connection.execute(
                insert(content_releases).values(
                    id="receipt", digest="0" * 64, manifest={}, status="synthetic"
                )
            )
        with pytest.raises(RuntimeError, match="Archive"):
            command.downgrade(config, "20261008_0006")
        with engine.connect() as connection:
            assert connection.execute(select(content_releases.c.id)).scalar_one() == "receipt"
    finally:
        engine.dispose()
