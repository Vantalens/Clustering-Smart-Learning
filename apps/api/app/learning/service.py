from __future__ import annotations

import base64
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import Engine, and_, delete, insert, or_, select, update
from sqlalchemy.engine import Connection

from ..contracts.learning import (
    LearningMapResponse,
    LearningNode,
    MasteryInterval,
    ReviewItem,
    ReviewPage,
    VerifiedEvidence,
)
from ..experiments.service import ExperimentServiceError
from ..persistence.schema import (
    learner_states,
    learning_evidence,
    mastery_records,
    review_schedules,
    users,
)
from .catalog import CATALOG, CATALOG_IDS, CATALOG_VERSION
from .rules import RULES_VERSION, EvidenceSignal, ProjectedMastery, project_mastery


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _now(value: datetime | None) -> datetime:
    result = datetime.now(timezone.utc) if value is None else value
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError("now must include a timezone")
    return _utc(result)


def _encode_cursor(due_at: datetime, review_id: UUID) -> str:
    raw = f"{_utc(due_at).isoformat()}|{review_id}".encode("ascii")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        if not cursor or len(cursor) > 180:
            raise ValueError
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode("ascii")
        stamp, identifier = raw.split("|", 1)
        parsed = datetime.fromisoformat(stamp)
        if parsed.tzinfo is None:
            raise ValueError
        return _utc(parsed), UUID(identifier)
    except (ValueError, UnicodeError, base64.binascii.Error) as exc:
        raise ExperimentServiceError("CURSOR_INVALID", "复习游标无效。", 422) from exc


class LearningService:
    def __init__(self, engine: Engine):
        self.engine = engine

    @staticmethod
    def _lock_owner(connection: Connection, user_id: UUID) -> None:
        owned = connection.execute(
            select(users.c.id).where(users.c.id == user_id).with_for_update()
        ).scalar_one_or_none()
        if owned is None:
            raise ExperimentServiceError("RESOURCE_NOT_FOUND", "账号不存在。", 404)

    @staticmethod
    def _require_node(node_id: str) -> None:
        if node_id not in CATALOG_IDS:
            raise ExperimentServiceError("KNOWLEDGE_NODE_INVALID", "知识点不存在。", 422)

    def learning_map(self, user_id: UUID) -> LearningMapResponse:
        with self.engine.connect() as connection:
            states = {
                row["node_id"]: row
                for row in connection.execute(
                    select(learner_states).where(learner_states.c.user_id == user_id)
                ).mappings()
            }
        nodes = []
        for node in CATALOG:
            state = states.get(node.id)
            mastery = None if state is None else MasteryInterval(
                lower=state["mastery_lower"],
                upper=state["mastery_upper"],
                rules_version=state["rules_version"],
                evidence_ids=[UUID(value) for value in state["evidence_ids"]],
                reason=state["reason"],
            )
            nodes.append(LearningNode(
                id=node.id,
                label=node.label,
                prerequisite_ids=list(node.prerequisite_ids),
                mastery=mastery,
            ))
        return LearningMapResponse(catalog_version=CATALOG_VERSION, nodes=nodes)

    def reviews(self, user_id: UUID, cursor: str | None = None, limit: int = 20) -> ReviewPage:
        if not 1 <= limit <= 100:
            raise ExperimentServiceError("LIMIT_INVALID", "limit 必须位于 1 到 100。", 422)
        boundary = _decode_cursor(cursor) if cursor is not None else None
        query = select(review_schedules).where(
            review_schedules.c.user_id == user_id,
            review_schedules.c.status == "pending",
        )
        if boundary is not None:
            due_at, review_id = boundary
            query = query.where(or_(
                review_schedules.c.due_at > due_at,
                and_(review_schedules.c.due_at == due_at, review_schedules.c.id > review_id),
            ))
        query = query.order_by(review_schedules.c.due_at, review_schedules.c.id).limit(limit + 1)
        with self.engine.connect() as connection:
            rows = connection.execute(query).mappings().all()
        visible = rows[:limit]
        next_cursor = None
        if len(rows) > limit:
            last = visible[-1]
            next_cursor = _encode_cursor(last["due_at"], last["id"])
        return ReviewPage(
            items=[
                ReviewItem(
                    id=row["id"],
                    knowledge_node_id=row["node_id"],
                    due_at=_utc(row["due_at"]),
                    reason=row["reason"],
                )
                for row in visible
            ],
            next_cursor=next_cursor,
        )

    @staticmethod
    def _recompute(
        connection: Connection, user_id: UUID, node_id: str, reason: str, now: datetime
    ) -> ProjectedMastery | None:
        rows = connection.execute(
            select(learning_evidence)
            .where(
                learning_evidence.c.user_id == user_id,
                learning_evidence.c.node_id == node_id,
                learning_evidence.c.status == "accepted",
            )
            .order_by(learning_evidence.c.created_at, learning_evidence.c.id)
        ).mappings().all()
        projected = project_mastery([
            EvidenceSignal(
                id=row["id"],
                source_id=row["source_id"],
                category=row["category"],
                score=row["score"],
                assisted=row["assisted"],
            )
            for row in rows
        ])
        before = connection.execute(
            select(learner_states).where(
                learner_states.c.user_id == user_id,
                learner_states.c.node_id == node_id,
            ).with_for_update()
        ).mappings().first()
        if before is None and projected is None:
            return None
        # An unassessed transition still records the accepted evidence that remains.
        evidence_ids = [str(row["id"]) for row in rows]
        if before is not None and projected is not None and (
            before["mastery_lower"] == projected.lower
            and before["mastery_upper"] == projected.upper
            and before["rules_version"] == RULES_VERSION
            and before["evidence_ids"] == evidence_ids
        ):
            return projected

        record_id = uuid4()
        connection.execute(insert(mastery_records).values(
            id=record_id,
            user_id=user_id,
            node_id=node_id,
            before_lower=before["mastery_lower"] if before else None,
            before_upper=before["mastery_upper"] if before else None,
            after_lower=projected.lower if projected else None,
            after_upper=projected.upper if projected else None,
            evidence_ids=evidence_ids,
            reason=reason,
            rules_version=RULES_VERSION,
            created_at=now,
        ))
        if projected is None:
            connection.execute(delete(learner_states).where(
                learner_states.c.user_id == user_id,
                learner_states.c.node_id == node_id,
            ))
        elif before is None:
            connection.execute(insert(learner_states).values(
                user_id=user_id,
                node_id=node_id,
                mastery_lower=projected.lower,
                mastery_upper=projected.upper,
                rules_version=RULES_VERSION,
                evidence_ids=evidence_ids,
                reason=reason,
                updated_at=now,
            ))
        else:
            connection.execute(update(learner_states).where(
                learner_states.c.user_id == user_id,
                learner_states.c.node_id == node_id,
            ).values(
                mastery_lower=projected.lower,
                mastery_upper=projected.upper,
                rules_version=RULES_VERSION,
                evidence_ids=evidence_ids,
                reason=reason,
                updated_at=now,
            ))
        connection.execute(update(review_schedules).where(
            review_schedules.c.user_id == user_id,
            review_schedules.c.node_id == node_id,
            review_schedules.c.status == "pending",
        ).values(status="cancelled"))
        if projected is not None:
            if projected.lower >= 0.8:
                days, review_reason = 7, "maintain"
            elif projected.upper >= 0.5:
                days, review_reason = 3, "reinforce"
            else:
                days, review_reason = 1, "review_foundations"
            connection.execute(insert(review_schedules).values(
                id=uuid4(),
                user_id=user_id,
                node_id=node_id,
                mastery_record_id=record_id,
                due_at=now + timedelta(days=days),
                reason=review_reason,
                status="pending",
                created_at=now,
            ))
        return projected

    def record_verified_evidence(
        self,
        user_id: UUID,
        node_id: str,
        evidence: VerifiedEvidence,
        *,
        now: datetime | None = None,
        connection: Connection | None = None,
    ) -> UUID:
        """Internal-only write; callers must verify scoring and content before invoking."""
        self._require_node(node_id)
        timestamp = _now(now)
        with (self.engine.begin() if connection is None else nullcontext(connection)) as connection:
            self._lock_owner(connection, user_id)
            return self.record_verified_evidence_in_transaction(
                connection, user_id, node_id, evidence, now=timestamp
            )

    def record_verified_evidence_in_transaction(
        self,
        connection: Connection,
        user_id: UUID,
        node_id: str,
        evidence: VerifiedEvidence,
        *,
        now: datetime,
        recompute: bool = True,
    ) -> UUID:
        """Persist already-verified evidence inside a caller-owned transaction."""
        self._require_node(node_id)
        existing = connection.execute(select(learning_evidence).where(
                learning_evidence.c.user_id == user_id,
                learning_evidence.c.node_id == node_id,
                learning_evidence.c.category == evidence.category,
                learning_evidence.c.source_kind == evidence.source_kind,
                learning_evidence.c.source_id == evidence.source_id,
            )).mappings().first()
        if existing is not None:
            if (
                existing["status"] != "accepted"
                or existing["score"] != evidence.score
                or existing["assisted"] != evidence.assisted
                or existing["source_version"] != evidence.source_version
            ):
                raise ExperimentServiceError(
                    "EVIDENCE_SOURCE_CONFLICT", "证据来源已存在不同结果。", 409
                )
            return existing["id"]
        evidence_id = uuid4()
        connection.execute(insert(learning_evidence).values(
            id=evidence_id,
            user_id=user_id,
            node_id=node_id,
            category=evidence.category,
            score=evidence.score,
            assisted=evidence.assisted,
            source_kind=evidence.source_kind,
            source_id=evidence.source_id,
            source_version=evidence.source_version,
            status="accepted",
            created_at=now,
        ))
        if recompute:
            self._recompute(connection, user_id, node_id, "new_evidence", now)
        return evidence_id

    def invalidate_evidence(
        self, user_id: UUID, evidence_id: UUID, reason: str, *, now: datetime | None = None
    ) -> None:
        if not 1 <= len(reason) <= 128:
            raise ValueError("invalidation reason must be 1 to 128 characters")
        timestamp = _now(now)
        with self.engine.begin() as connection:
            self._lock_owner(connection, user_id)
            row = connection.execute(select(learning_evidence).where(
                learning_evidence.c.id == evidence_id,
                learning_evidence.c.user_id == user_id,
            ).with_for_update()).mappings().first()
            if row is None:
                raise ExperimentServiceError("RESOURCE_NOT_FOUND", "证据不存在。", 404)
            if row["status"] == "invalidated":
                return
            connection.execute(update(learning_evidence).where(
                learning_evidence.c.id == evidence_id,
                learning_evidence.c.user_id == user_id,
            ).values(status="invalidated", invalidated_at=timestamp, invalidation_reason=reason))
            self._recompute(connection, user_id, row["node_id"], "evidence_invalidated", timestamp)

    def recompute_node(self, user_id: UUID, node_id: str, *, now: datetime | None = None) -> None:
        """Run after a rule version change; safe to retry for the same inputs."""
        self._require_node(node_id)
        timestamp = _now(now)
        with self.engine.begin() as connection:
            self._lock_owner(connection, user_id)
            self._recompute(connection, user_id, node_id, "rule_recomputed", timestamp)
