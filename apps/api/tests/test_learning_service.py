from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, event, func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool

import apps.api.app.main as main_module
from apps.api.app.auth.service import AuthService
from apps.api.app.contracts.learning import LearningMapResponse, ReviewPage, VerifiedEvidence
from apps.api.app.experiments.service import ExperimentServiceError
from apps.api.app.learning.service import LearningService
from apps.api.app.persistence.schema import (
    learner_states,
    learning_evidence,
    mastery_records,
    metadata,
    review_schedules,
)

ROOT = Path(__file__).parents[3]
GOLDEN = json.loads(
    (ROOT / "packages/contracts/fixtures/learning-valid.json").read_text(encoding="utf-8")
)
NOW = datetime(2026, 10, 4, 12, tzinfo=timezone.utc)


@pytest.fixture
def learning_context():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    metadata.create_all(engine)
    auth = AuthService(engine, "http://127.0.0.1:3000")
    first = auth.register("learning-first@example.invalid", "LearningPass123").user_id
    second = auth.register("learning-second@example.invalid", "LearningPass123").user_id
    yield engine, LearningService(engine), first, second
    engine.dispose()


def evidence(category: str, score: float, *, assisted: bool = False, source_id=None):
    return VerifiedEvidence(
        category=category,
        score=score,
        assisted=assisted,
        source_kind="program_check",
        source_id=source_id or uuid4(),
        source_version="case-v1",
    )


def test_shared_learning_contracts_round_trip_and_reject_invalid_values() -> None:
    assert (
        LearningMapResponse.model_validate(GOLDEN["learningMap"]).model_dump(
            mode="json", by_alias=True
        )
        == GOLDEN["learningMap"]
    )
    assert (
        ReviewPage.model_validate(GOLDEN["reviewPage"]).model_dump(mode="json", by_alias=True)
        == GOLDEN["reviewPage"]
    )
    with pytest.raises(ValidationError):
        evidence("prediction", float("nan"))
    with pytest.raises(ValidationError):
        evidence("unknown", 1)


def test_mastery_requires_multiple_independent_verified_categories(learning_context) -> None:
    engine, service, user_id, other_user = learning_context
    assert len(service.learning_map(user_id).nodes) == 9
    assert all(node.mastery is None for node in service.learning_map(user_id).nodes)
    assert service.reviews(user_id).items == []
    first = evidence("prediction", 1)
    first_id = service.record_verified_evidence(user_id, "kmeans.assignment", first, now=NOW)
    assert service.learning_map(user_id).nodes[1].mastery is None
    assert service.reviews(user_id).items == []
    second = evidence("explanation", 0.8)
    second_id = service.record_verified_evidence(user_id, "kmeans.assignment", second, now=NOW)
    mastery = service.learning_map(user_id).nodes[1].mastery
    assert mastery is not None
    assert (mastery.lower, mastery.upper, mastery.rules_version) == (0.7, 1.0, "mastery-v1")
    assert set(mastery.evidence_ids) == {first_id, second_id}
    review = service.reviews(user_id).items[0]
    assert review.reason == "reinforce"
    assert review.due_at == NOW + timedelta(days=3)
    assert service.learning_map(other_user).nodes[1].mastery is None
    assert service.reviews(other_user).items == []

    assert (
        service.record_verified_evidence(user_id, "kmeans.assignment", second, now=NOW) == second_id
    )
    with pytest.raises(ExperimentServiceError) as conflicting:
        service.record_verified_evidence(
            user_id,
            "kmeans.assignment",
            second.model_copy(update={"score": 0.2}),
            now=NOW,
        )
    assert conflicting.value.status_code == 409
    with engine.connect() as connection:
        assert (
            connection.execute(select(func.count()).select_from(learning_evidence)).scalar_one()
            == 2
        )
        assert (
            connection.execute(select(func.count()).select_from(mastery_records)).scalar_one() == 1
        )

    with pytest.raises(ExperimentServiceError) as denied:
        service.invalidate_evidence(other_user, second_id, "not mine", now=NOW)
    assert denied.value.status_code == 404
    service.invalidate_evidence(user_id, second_id, "scoring invalidated", now=NOW)
    service.invalidate_evidence(user_id, second_id, "scoring invalidated", now=NOW)
    assert service.learning_map(user_id).nodes[1].mastery is None
    assert service.reviews(user_id).items == []
    with engine.connect() as connection:
        assert (
            connection.execute(select(func.count()).select_from(learner_states)).scalar_one() == 0
        )
        records = (
            connection.execute(
                select(mastery_records).order_by(mastery_records.c.created_at, mastery_records.c.id)
            )
            .mappings()
            .all()
        )
        assert len(records) == 2
        invalidated = next(row for row in records if row["reason"] == "evidence_invalidated")
        assert invalidated["before_lower"] == 0.7
        assert invalidated["after_lower"] is None
        assert invalidated["evidence_ids"] == [str(first_id)]
        assert (
            connection.execute(select(func.count()).select_from(review_schedules)).scalar_one() == 1
        )


def test_review_schedule_database_rejects_other_owner_or_node() -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _record) -> None:
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    metadata.create_all(engine)
    auth = AuthService(engine, "http://127.0.0.1:3000")
    owner = auth.register("review-owner@example.invalid", "LearningPass123").user_id
    other = auth.register("review-other@example.invalid", "LearningPass123").user_id
    service = LearningService(engine)
    service.record_verified_evidence(owner, "kmeans.assignment", evidence("prediction", 0.8))
    service.record_verified_evidence(owner, "kmeans.assignment", evidence("explanation", 0.9))
    with engine.connect() as connection:
        record_id = connection.execute(select(mastery_records.c.id)).scalar_one()
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1

    for user_id, node_id in (
        (other, "kmeans.assignment"),
        (owner, "dbscan.neighborhood"),
    ):
        with pytest.raises(IntegrityError):
            with engine.begin() as connection:
                connection.execute(insert(review_schedules).values(
                    id=uuid4(),
                    user_id=user_id,
                    node_id=node_id,
                    mastery_record_id=record_id,
                    due_at=NOW,
                    reason="reinforce",
                    status="pending",
                    created_at=NOW,
                ))
    engine.dispose()


def test_assisted_evidence_is_capped_and_review_cursor_is_stable(learning_context) -> None:
    _, service, user_id, _ = learning_context
    for node_id in ("kmeans.assignment", "dbscan.neighborhood", "spectral.graph"):
        service.record_verified_evidence(
            user_id, node_id, evidence("prediction", 1, assisted=True), now=NOW
        )
        service.record_verified_evidence(user_id, node_id, evidence("explanation", 1), now=NOW)
    mastery = service.learning_map(user_id).nodes[1].mastery
    assert mastery is not None and mastery.upper == 0.75
    first_page = service.reviews(user_id, limit=1)
    assert len(first_page.items) == 1 and first_page.next_cursor
    second_page = service.reviews(user_id, first_page.next_cursor, limit=1)
    third_page = service.reviews(user_id, second_page.next_cursor, limit=1)
    assert len({page.items[0].id for page in (first_page, second_page, third_page)}) == 3
    assert third_page.next_cursor is None
    for invalid in ("bad!", "", "a" * 200):
        with pytest.raises(ExperimentServiceError) as error:
            service.reviews(user_id, invalid)
        assert error.value.status_code == 422


def test_review_thresholds_and_evidence_transaction_rollback(learning_context, monkeypatch) -> None:
    engine, service, user_id, _ = learning_context
    shared_source = uuid4()
    service.record_verified_evidence(
        user_id, "distance.basics", evidence("prediction", 0.1, source_id=shared_source), now=NOW
    )
    service.record_verified_evidence(
        user_id, "distance.basics", evidence("explanation", 0.1, source_id=shared_source), now=NOW
    )
    assert service.learning_map(user_id).nodes[0].mastery is None
    service.record_verified_evidence(
        user_id, "distance.basics", evidence("explanation", 0.1), now=NOW
    )
    low_review = service.reviews(user_id).items[0]
    assert low_review.reason == "review_foundations"
    assert low_review.due_at == NOW + timedelta(days=1)

    for category in ("prediction", "explanation", "transfer"):
        service.record_verified_evidence(
            user_id, "kmeans.update", evidence(category, 1), now=NOW
        )
    high_review = next(
        item for item in service.reviews(user_id).items
        if item.knowledge_node_id == "kmeans.update"
    )
    assert high_review.reason == "maintain"
    assert high_review.due_at == NOW + timedelta(days=7)
    with engine.connect() as connection:
        record_count = connection.execute(
            select(func.count()).select_from(mastery_records)
        ).scalar_one()
    service.recompute_node(user_id, "kmeans.update", now=NOW)
    with engine.connect() as connection:
        assert connection.execute(
            select(func.count()).select_from(mastery_records)
        ).scalar_one() == record_count
        evidence_count = connection.execute(
            select(func.count()).select_from(learning_evidence)
        ).scalar_one()

    def fail_projection(*_args):
        raise RuntimeError("injected projection failure")

    monkeypatch.setattr(service, "_recompute", fail_projection)
    with pytest.raises(RuntimeError, match="injected projection failure"):
        service.record_verified_evidence(
            user_id, "kmeans.update", evidence("practice", 0.6), now=NOW
        )
    with engine.connect() as connection:
        assert connection.execute(
            select(func.count()).select_from(learning_evidence)
        ).scalar_one() == evidence_count


def test_learning_http_requires_auth_and_reads_only_own_state(
    learning_context, monkeypatch
) -> None:
    engine, service, user_id, _ = learning_context
    monkeypatch.setattr(
        main_module.app.state, "auth_service", AuthService(engine, "http://127.0.0.1:3000"),
        raising=False,
    )
    monkeypatch.setattr(main_module.app.state, "learning_service", service, raising=False)
    monkeypatch.setattr(main_module.app.state, "secure_cookies", False, raising=False)
    anonymous = TestClient(main_module.app)
    assert anonymous.get("/api/v1/learning-map").status_code == 401
    assert anonymous.get("/api/v1/reviews").status_code == 401
    first = TestClient(main_module.app)
    other = TestClient(main_module.app)
    for client, email in (
        (first, "learning-first@example.invalid"),
        (other, "learning-second@example.invalid"),
    ):
        response = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "LearningPass123"},
            headers={"Origin": "http://127.0.0.1:3000"},
        )
        assert response.status_code == 200
    assert all(
        node["mastery"] is None for node in first.get("/api/v1/learning-map").json()["nodes"]
    )
    service.record_verified_evidence(
        user_id, "kmeans.assignment", evidence("prediction", 1), now=NOW
    )
    service.record_verified_evidence(
        user_id, "kmeans.assignment", evidence("explanation", 1), now=NOW
    )
    assert first.get("/api/v1/learning-map").json()["nodes"][1]["mastery"] is not None
    assert other.get("/api/v1/learning-map").json()["nodes"][1]["mastery"] is None
    assert len(first.get("/api/v1/reviews").json()["items"]) == 1
    assert other.get("/api/v1/reviews").json()["items"] == []
    invalid = first.get("/api/v1/reviews?cursor=invalid")
    assert invalid.status_code == 422
    assert invalid.json()["code"] == "CURSOR_INVALID"
    assert first.get("/api/v1/reviews?limit=0").status_code == 422


def test_additive_migration_round_trip_on_empty_sqlite(tmp_path, monkeypatch) -> None:
    database = tmp_path / "learning-migration.sqlite3"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+pysqlite:///{database.as_posix()}")
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "apps/api/migrations"))
    command.upgrade(config, "head")
    command.check(config)
    engine = create_engine(f"sqlite+pysqlite:///{database.as_posix()}")
    with engine.connect() as connection:
        assert (
            connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
            == "20261004_0005"
        )
        assert "learning_evidence" in {
            row[0]
            for row in connection.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    command.downgrade(config, "-1")
    with engine.connect() as connection:
        assert (
            connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
            == "20261003_0004"
        )
    command.upgrade(config, "head")
    command.check(config)
    engine.dispose()
