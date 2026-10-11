from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import Engine, and_, func, insert, select, update

from ..challenges.service import assessment_active, require_tutor_allowed
from ..contracts.common import ContractModel
from ..experiments.service import ExperimentServiceError
from ..persistence.schema import (
    conversations,
    experiments,
    intervention_candidates,
    learning_events,
    learning_sessions,
    observer_offsets,
    proactive_settings,
    tutor_turns,
    users,
)

RULE_VERSION = "observer-v1"


class ProactiveSettingRequest(ContractModel):
    enabled: bool


class ProactiveSettingResponse(ContractModel):
    enabled: bool


class InterventionResponseRequest(ContractModel):
    response: Literal["accepted", "dismissed", "ignored"]


class InterventionResponseResult(ContractModel):
    status: Literal["accepted", "dismissed", "ignored"]


@dataclass(frozen=True, slots=True)
class Observation:
    rule_code: str
    score: float
    evidence_event_ids: tuple[str, ...]
    prompt: str


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def derive_observation(rows: list[dict[str, object]], now: datetime) -> Observation | None:
    """Describe only visible semantic behavior; never infer emotion or ability."""
    recent = [
        row
        for row in rows
        if _aware(row["server_time"]) >= now - timedelta(minutes=5)
        and row["payload"].get("source") == "student"
    ]
    resets = [row for row in recent if row["event_type"] == "experiment.reset"]
    if len(resets) >= 2:
        return Observation(
            "repeated_reset",
            0.9,
            tuple(str(row["event_id"]) for row in resets[-2:]),
            "观察到两次重置。要不要一起比较这两次运行的变化？",
        )

    changes = [
        row
        for row in recent
        if row["event_type"] == "parameter.changed"
        and isinstance(row["payload"].get("payload"), dict)
    ]
    if len(changes) >= 3:
        last_three = changes[-3:]
        details = [row["payload"]["payload"] for row in last_three]
        names = [item.get("name") for item in details]
        values = [item.get("value") for item in details]
        if names[0] == names[1] == names[2] and values[0] == values[2] != values[1]:
            return Observation(
                "parameter_oscillation",
                0.85,
                tuple(str(row["event_id"]) for row in last_three),
                "观察到同一参数来回调整。要不要先预测它会改变哪一步？",
            )

    runs = [row for row in recent if row["event_type"] == "experiment.run"]
    if len(runs) >= 3:
        first_sequence = runs[-3]["sequence"]
        viewed = any(
            row["event_type"] == "metric.viewed" and row["sequence"] >= first_sequence
            for row in recent
        )
        if not viewed:
            return Observation(
                "metric_not_viewed",
                0.8,
                tuple(str(row["event_id"]) for row in runs[-3:]),
                "观察到几次连续运行。要不要一起查看该算法的关键证据？",
            )
    return None


class ObserverService:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    @staticmethod
    def _session(connection, user_id: UUID, session_id: UUID, *, lock: bool = False):
        query = select(learning_sessions.c.id).where(
            and_(learning_sessions.c.id == session_id, learning_sessions.c.user_id == user_id)
        )
        if lock:
            query = query.with_for_update()
        row = connection.execute(query).first()
        if row is None:
            raise ExperimentServiceError("RESOURCE_NOT_FOUND", "学习会话不存在或无权访问。", 404)
        return row

    def setting(self, user_id: UUID) -> dict[str, bool]:
        with self.engine.connect() as connection:
            enabled = connection.execute(
                select(proactive_settings.c.enabled).where(proactive_settings.c.user_id == user_id)
            ).scalar_one_or_none()
        return {"enabled": bool(enabled)}

    def update_setting(self, user_id: UUID, request: ProactiveSettingRequest) -> dict[str, bool]:
        with self.engine.begin() as connection:
            account = connection.execute(
                select(users.c.id).where(users.c.id == user_id).with_for_update()
            ).first()
            if account is None:
                raise ExperimentServiceError("RESOURCE_NOT_FOUND", "账号不存在。", 404)
            existing = connection.execute(
                select(proactive_settings.c.enabled)
                .where(proactive_settings.c.user_id == user_id)
                .with_for_update()
            ).scalar_one_or_none()
            if existing is None:
                connection.execute(
                    insert(proactive_settings).values(
                        user_id=user_id,
                        enabled=request.enabled,
                    )
                )
            elif existing != request.enabled:
                connection.execute(
                    update(proactive_settings)
                    .where(proactive_settings.c.user_id == user_id)
                    .values(enabled=request.enabled, updated_at=datetime.now(timezone.utc))
                )
            if not request.enabled:
                connection.execute(
                    update(intervention_candidates)
                    .where(
                        and_(
                            intervention_candidates.c.user_id == user_id,
                            intervention_candidates.c.status.in_(("pending", "delivered")),
                        )
                    )
                    .values(status="cancelled", responded_at=datetime.now(timezone.utc))
                )
        return {"enabled": request.enabled}

    @staticmethod
    def _gate(connection, user_id: UUID, session_id: UUID, rows, now: datetime) -> bool:
        enabled = connection.execute(
            select(proactive_settings.c.enabled).where(proactive_settings.c.user_id == user_id)
        ).scalar_one_or_none()
        if enabled is not True or not rows:
            return False
        latest = rows[-1]
        view = latest["payload"].get("viewState") or {}
        if (
            _aware(latest["server_time"]) < now - timedelta(minutes=5)
            or view.get("visible") is not True
            or view.get("typing") is True
            or view.get("animationState") == "playing"
        ):
            return False
        recent_question = connection.execute(
            select(tutor_turns.c.id)
            .join(conversations, tutor_turns.c.conversation_id == conversations.c.id)
            .where(
                and_(
                    conversations.c.session_id == session_id,
                    tutor_turns.c.user_id == user_id,
                    tutor_turns.c.created_at >= now - timedelta(seconds=120),
                )
            )
            .limit(1)
        ).first()
        if recent_question is not None:
            return False
        unread = connection.execute(
            select(intervention_candidates.c.id)
            .where(
                and_(
                    intervention_candidates.c.session_id == session_id,
                    intervention_candidates.c.status.in_(("pending", "delivered")),
                    intervention_candidates.c.expires_at > now,
                )
            )
            .limit(1)
        ).first()
        if unread is not None:
            return False
        delivered = (
            connection.execute(
                select(intervention_candidates.c.delivered_at)
                .where(
                    and_(
                        intervention_candidates.c.session_id == session_id,
                        intervention_candidates.c.delivered_at >= now - timedelta(minutes=20),
                    )
                )
                .order_by(intervention_candidates.c.delivered_at.desc())
            )
            .scalars()
            .all()
        )
        if delivered and (
            len(delivered) >= 3 or _aware(delivered[0]) > now - timedelta(seconds=120)
        ):
            return False
        return True

    def process_session(
        self, user_id: UUID, session_id: UUID, worker_id: str, *, now: datetime | None = None
    ) -> dict[str, object]:
        now = now or datetime.now(timezone.utc)
        if not worker_id or len(worker_id) > 64:
            raise ValueError("worker_id must be 1–64 characters")
        with self.engine.begin() as connection:
            blocked = assessment_active(connection, user_id)
            self._session(connection, user_id, session_id, lock=True)
            if blocked:
                last_sequence = connection.execute(
                    select(observer_offsets.c.last_event_sequence).where(
                        observer_offsets.c.session_id == session_id
                    )
                ).scalar_one_or_none()
                return {"status": "assessment_blocked", "lastEventSequence": last_sequence or 0}
            offset = (
                connection.execute(
                    select(observer_offsets)
                    .where(observer_offsets.c.session_id == session_id)
                    .with_for_update()
                )
                .mappings()
                .first()
            )
            if offset is None:
                connection.execute(
                    insert(observer_offsets).values(
                        session_id=session_id,
                        user_id=user_id,
                        last_event_sequence=0,
                        worker_id=worker_id,
                        lease_until=now + timedelta(seconds=30),
                    )
                )
                last_sequence = 0
            else:
                lease_until = offset["lease_until"]
                if (
                    offset["worker_id"] not in (None, worker_id)
                    and lease_until is not None
                    and _aware(lease_until) > now
                ):
                    return {"status": "leased", "lastEventSequence": offset["last_event_sequence"]}
                last_sequence = offset["last_event_sequence"]
                connection.execute(
                    update(observer_offsets)
                    .where(observer_offsets.c.session_id == session_id)
                    .values(worker_id=worker_id, lease_until=now + timedelta(seconds=30))
                )
            new_rows = (
                connection.execute(
                    select(learning_events)
                    .where(
                        and_(
                            learning_events.c.session_id == session_id,
                            learning_events.c.sequence > last_sequence,
                        )
                    )
                    .order_by(learning_events.c.sequence)
                    .limit(100)
                )
                .mappings()
                .all()
            )
            contiguous = last_sequence
            for row in new_rows:
                if row["sequence"] != contiguous + 1:
                    break
                contiguous = row["sequence"]
            if contiguous == last_sequence:
                connection.execute(
                    update(observer_offsets)
                    .where(observer_offsets.c.session_id == session_id)
                    .values(worker_id=None, lease_until=None)
                )
                return {"status": "waiting_for_events", "lastEventSequence": last_sequence}
            rows = (
                connection.execute(
                    select(learning_events)
                    .where(
                        and_(
                            learning_events.c.session_id == session_id,
                            learning_events.c.sequence <= contiguous,
                        )
                    )
                    .order_by(learning_events.c.sequence.desc())
                    .limit(50)
                )
                .mappings()
                .all()
            )
            rows.reverse()
            latest = connection.execute(
                select(experiments.c.id, experiments.c.current_version)
                .where(
                    and_(
                        experiments.c.user_id == user_id,
                        experiments.c.session_id == session_id,
                    )
                )
                .order_by(experiments.c.created_at.desc(), experiments.c.id.desc())
                .limit(1)
            ).first()
            scoped_rows = (
                [row for row in rows if row["payload"].get("target") == str(latest.id)]
                if latest is not None
                else []
            )
            if any(
                row["sequence"] > last_sequence and row["event_type"] == "metric.viewed"
                for row in scoped_rows
            ):
                connection.execute(
                    update(intervention_candidates)
                    .where(
                        and_(
                            intervention_candidates.c.session_id == session_id,
                            intervention_candidates.c.rule_code == "metric_not_viewed",
                            intervention_candidates.c.status == "pending",
                        )
                    )
                    .values(status="cancelled", responded_at=now)
                )
            observation = derive_observation(scoped_rows, now)
            created_id: UUID | None = None
            evidence_is_new = observation is not None and any(
                row["sequence"] > last_sequence
                and str(row["event_id"]) in observation.evidence_event_ids
                for row in scoped_rows
            )
            if (
                evidence_is_new
                and observation.score >= 0.8
                and self._gate(connection, user_id, session_id, rows, now)
            ):
                last_payload = rows[-1]["payload"]
                if (
                    latest is not None
                    and last_payload.get("experimentVersion") == latest.current_version
                    and last_payload.get("target") == str(latest.id)
                ):
                    next_sequence = connection.execute(
                        select(func.max(intervention_candidates.c.sequence)).where(
                            intervention_candidates.c.session_id == session_id
                        )
                    ).scalar_one()
                    created_id = uuid4()
                    connection.execute(
                        insert(intervention_candidates).values(
                            id=created_id,
                            user_id=user_id,
                            session_id=session_id,
                            sequence=(next_sequence or 0) + 1,
                            rule_code=observation.rule_code,
                            rule_version=RULE_VERSION,
                            score=observation.score,
                            evidence_event_ids=list(observation.evidence_event_ids),
                            experiment_id=latest.id,
                            experiment_version=latest.current_version,
                            prompt=observation.prompt,
                            expires_at=now + timedelta(minutes=5),
                        )
                    )
            connection.execute(
                update(observer_offsets)
                .where(observer_offsets.c.session_id == session_id)
                .values(last_event_sequence=contiguous, worker_id=None, lease_until=None)
            )
            return {
                "status": "candidate_created" if created_id is not None else "processed",
                "candidateId": str(created_id) if created_id is not None else None,
                "lastEventSequence": contiguous,
            }

    def stream(
        self,
        user_id: UUID,
        session_id: UUID,
        after_sequence: int = 0,
        *,
        now: datetime | None = None,
    ) -> list[dict[str, object]]:
        if after_sequence < 0:
            raise ExperimentServiceError("LAST_EVENT_ID_INVALID", "续传序号无效。", 422)
        now = now or datetime.now(timezone.utc)
        with self.engine.begin() as connection:
            blocked = assessment_active(connection, user_id)
            self._session(connection, user_id, session_id, lock=True)
            if blocked:
                return []
            settings = connection.execute(
                select(proactive_settings.c.enabled).where(proactive_settings.c.user_id == user_id)
            ).scalar_one_or_none()
            if settings is not True:
                return []
            latest = connection.execute(
                select(experiments.c.id, experiments.c.current_version)
                .where(
                    and_(
                        experiments.c.user_id == user_id,
                        experiments.c.session_id == session_id,
                    )
                )
                .order_by(experiments.c.created_at.desc(), experiments.c.id.desc())
                .limit(1)
            ).first()
            rows = (
                connection.execute(
                    select(intervention_candidates)
                    .where(
                        and_(
                            intervention_candidates.c.session_id == session_id,
                            intervention_candidates.c.user_id == user_id,
                            intervention_candidates.c.sequence > after_sequence,
                            intervention_candidates.c.status.in_(("pending", "delivered")),
                        )
                    )
                    .order_by(intervention_candidates.c.sequence)
                    .limit(20)
                )
                .mappings()
                .all()
            )
            events = []
            for row in rows:
                if (
                    _aware(row["expires_at"]) <= now
                    or latest is None
                    or latest.id != row["experiment_id"]
                    or latest.current_version != row["experiment_version"]
                ):
                    connection.execute(
                        update(intervention_candidates)
                        .where(intervention_candidates.c.id == row["id"])
                        .values(status="expired", responded_at=now)
                    )
                    continue
                if row["status"] == "pending":
                    connection.execute(
                        update(intervention_candidates)
                        .where(intervention_candidates.c.id == row["id"])
                        .values(status="delivered", delivered_at=now)
                    )
                events.append(
                    {
                        "sequence": row["sequence"],
                        "candidateId": str(row["id"]),
                        "sessionId": str(session_id),
                        "experimentId": str(row["experiment_id"]),
                        "experimentVersion": row["experiment_version"],
                        "ruleCode": row["rule_code"],
                        "prompt": row["prompt"],
                        "evidenceEventIds": row["evidence_event_ids"],
                        "expiresAt": _aware(row["expires_at"]).isoformat(),
                    }
                )
            return events

    def respond(
        self,
        user_id: UUID,
        session_id: UUID,
        candidate_id: UUID,
        request: InterventionResponseRequest,
    ) -> dict[str, str]:
        with self.engine.begin() as connection:
            require_tutor_allowed(connection, user_id)
            self._session(connection, user_id, session_id, lock=True)
            row = (
                connection.execute(
                    select(intervention_candidates)
                    .where(
                        and_(
                            intervention_candidates.c.id == candidate_id,
                            intervention_candidates.c.session_id == session_id,
                            intervention_candidates.c.user_id == user_id,
                        )
                    )
                    .with_for_update()
                )
                .mappings()
                .first()
            )
            if row is None:
                raise ExperimentServiceError(
                    "RESOURCE_NOT_FOUND", "主动提示不存在或无权访问。", 404
                )
            if row["status"] == request.response:
                return {"status": row["status"]}
            if row["status"] != "delivered":
                raise ExperimentServiceError("INTERVENTION_STATE_CONFLICT", "提示状态已变化。", 409)
            latest = connection.execute(
                select(experiments.c.id, experiments.c.current_version)
                .where(
                    and_(
                        experiments.c.user_id == user_id,
                        experiments.c.session_id == session_id,
                    )
                )
                .order_by(experiments.c.created_at.desc(), experiments.c.id.desc())
                .limit(1)
            ).first()
            if (
                _aware(row["expires_at"]) <= datetime.now(timezone.utc)
                or latest is None
                or latest.id != row["experiment_id"]
                or latest.current_version != row["experiment_version"]
            ):
                raise ExperimentServiceError(
                    "INTERVENTION_STATE_CONFLICT", "提示对应的实验版本已变化或提示已过期。", 409
                )
            connection.execute(
                update(intervention_candidates)
                .where(intervention_candidates.c.id == candidate_id)
                .values(status=request.response, responded_at=datetime.now(timezone.utc))
            )
            return {"status": request.response}
