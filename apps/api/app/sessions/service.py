from __future__ import annotations

import base64
import binascii
import json
from uuid import UUID, uuid4

from pydantic import Field
from sqlalchemy import Engine, and_, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from ..contracts import LearningEvent
from ..contracts.common import ContractModel
from ..experiments.service import ExperimentServiceError, ExperimentStore
from ..persistence.schema import (
    experiment_commands,
    experiments,
    idempotency_records,
    learning_events,
    learning_sessions,
)


class CreateSessionRequest(ContractModel):
    knowledge_node_id: str = Field(min_length=1, max_length=128)


class CompleteSessionRequest(ContractModel):
    expected_status: str = Field(pattern=r"^(active|paused|completed)$")


class EventBatchRequest(ContractModel):
    events: list[LearningEvent] = Field(min_length=1, max_length=100)


class SessionService:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    @staticmethod
    def _owned_session(connection, user_id: UUID, session_id: UUID, *, lock: bool = False):
        query = select(learning_sessions).where(
            and_(learning_sessions.c.id == session_id, learning_sessions.c.user_id == user_id)
        )
        if lock:
            query = query.with_for_update()
        row = connection.execute(query).mappings().first()
        if row is None:
            raise ExperimentServiceError("RESOURCE_NOT_FOUND", "学习会话不存在或无权访问。", 404)
        return row

    def create(self, user_id: UUID, request: CreateSessionRequest, key: str) -> dict[str, str]:
        if not key.strip() or len(key) > 128:
            raise ExperimentServiceError(
                "IDEMPOTENCY_KEY_REQUIRED", "必须提供 1–128 位 Idempotency-Key。", 400
            )
        digest = bytes.fromhex(ExperimentStore._fingerprint("session.create", request))
        try:
            with self.engine.begin() as connection:
                row = connection.execute(
                    select(
                        idempotency_records.c.request_hash, idempotency_records.c.response
                    ).where(
                        and_(
                            idempotency_records.c.user_id == user_id,
                            idempotency_records.c.key == key,
                        )
                    )
                ).first()
                if row is not None:
                    if row.request_hash != digest:
                        raise ExperimentServiceError(
                            "IDEMPOTENCY_KEY_CONFLICT",
                            "同一 Idempotency-Key 不能复用不同请求。",
                            409,
                        )
                    return row.response
                session_id = uuid4()
                response = {"id": str(session_id), "status": "active"}
                connection.execute(
                    insert(learning_sessions).values(
                        id=session_id,
                        user_id=user_id,
                        knowledge_node_id=request.knowledge_node_id,
                    )
                )
                connection.execute(
                    insert(idempotency_records).values(
                        id=uuid4(),
                        user_id=user_id,
                        key=key,
                        request_hash=digest,
                        response=response,
                    )
                )
                return response
        except IntegrityError as error:
            with self.engine.connect() as connection:
                row = connection.execute(
                    select(
                        idempotency_records.c.request_hash, idempotency_records.c.response
                    ).where(
                        and_(
                            idempotency_records.c.user_id == user_id,
                            idempotency_records.c.key == key,
                        )
                    )
                ).first()
            if row is None:
                raise ExperimentServiceError(
                    "DATABASE_CONFLICT", "并发写入冲突，请重试。", 409
                ) from error
            if row.request_hash != digest:
                raise ExperimentServiceError(
                    "IDEMPOTENCY_KEY_CONFLICT", "同一 Idempotency-Key 不能复用不同请求。", 409
                ) from error
            return row.response

    def get(self, user_id: UUID, session_id: UUID) -> dict[str, object]:
        with self.engine.connect() as connection:
            row = self._owned_session(connection, user_id, session_id)
            latest = connection.execute(
                select(experiments.c.id, experiments.c.current_version)
                .where(
                    and_(experiments.c.session_id == session_id, experiments.c.user_id == user_id)
                )
                .order_by(experiments.c.created_at.desc(), experiments.c.id.desc())
                .limit(1)
            ).first()
            highest_event_sequence = connection.execute(
                select(func.max(learning_events.c.sequence)).where(
                    and_(
                        learning_events.c.session_id == session_id,
                        learning_events.c.user_id == user_id,
                    )
                )
            ).scalar_one()
        return {
            "id": str(row["id"]),
            "status": row["status"],
            "knowledgeNodeId": row["knowledge_node_id"],
            "latestExperimentId": str(latest.id) if latest else None,
            "latestExperimentVersion": latest.current_version if latest else None,
            "nextEventSequence": (highest_event_sequence or 0) + 1,
        }

    def list_recent(self, user_id: UUID, limit: int = 20) -> dict[str, list[dict[str, object]]]:
        if not 1 <= limit <= 50:
            raise ExperimentServiceError("LIMIT_INVALID", "limit 必须位于 1 到 50。", 422)
        with self.engine.connect() as connection:
            rows = (
                connection.execute(
                    select(learning_sessions)
                    .where(learning_sessions.c.user_id == user_id)
                    .order_by(learning_sessions.c.created_at.desc(), learning_sessions.c.id.desc())
                    .limit(limit)
                )
                .mappings()
                .all()
            )
        return {
            "items": [
                {
                    "id": str(row["id"]),
                    "knowledgeNodeId": row["knowledge_node_id"],
                    "status": row["status"],
                    "createdAt": row["created_at"].isoformat(),
                }
                for row in rows
            ]
        }

    def complete(
        self, user_id: UUID, session_id: UUID, request: CompleteSessionRequest
    ) -> dict[str, str]:
        with self.engine.begin() as connection:
            row = self._owned_session(connection, user_id, session_id, lock=True)
            if row["status"] == "completed":
                return {"status": "completed"}
            if row["status"] != request.expected_status:
                raise ExperimentServiceError("SESSION_STATUS_CONFLICT", "学习会话状态已变化。", 409)
            connection.execute(
                update(learning_sessions)
                .where(learning_sessions.c.id == session_id)
                .values(status="completed")
            )
            return {"status": "completed"}

    def events(
        self, user_id: UUID, session_id: UUID, request: EventBatchRequest
    ) -> dict[str, object]:
        with self.engine.begin() as connection:
            self._owned_session(connection, user_id, session_id, lock=True)
            acked: list[str] = []
            for event in request.events:
                if event.session_id != session_id:
                    raise ExperimentServiceError(
                        "EVENT_SESSION_MISMATCH", "事件会话 ID 与路径不一致。", 422
                    )
                event_json = event.model_dump(mode="json", by_alias=True)
                previous_id = (
                    connection.execute(
                        select(learning_events).where(learning_events.c.event_id == event.event_id)
                    )
                    .mappings()
                    .first()
                )
                if previous_id is not None:
                    if (
                        previous_id["user_id"] != user_id
                        or previous_id["session_id"] != session_id
                        or previous_id["payload"] != event_json
                    ):
                        raise ExperimentServiceError(
                            "EVENT_ID_CONFLICT", "eventId 已用于不同事件。", 409
                        )
                    acked.append(str(event.event_id))
                    continue
                previous_sequence = connection.execute(
                    select(learning_events.c.event_id).where(
                        and_(
                            learning_events.c.session_id == session_id,
                            learning_events.c.sequence == event.sequence,
                        )
                    )
                ).scalar_one_or_none()
                if previous_sequence is not None:
                    raise ExperimentServiceError(
                        "EVENT_SEQUENCE_CONFLICT", "该会话序号已有其他事件。", 409
                    )
                connection.execute(
                    insert(learning_events).values(
                        event_id=event.event_id,
                        user_id=user_id,
                        session_id=session_id,
                        sequence=event.sequence,
                        event_type=event.event_type,
                        payload=event_json,
                        client_time=event.client_time,
                    )
                )
                acked.append(str(event.event_id))
            sequences = (
                connection.execute(
                    select(learning_events.c.sequence)
                    .where(learning_events.c.session_id == session_id)
                    .order_by(learning_events.c.sequence)
                )
                .scalars()
                .all()
            )
            highest = 0
            previous = 0
            missing_ranges: list[dict[str, int]] = []
            gap_seen = False
            for sequence in sequences:
                if sequence > previous + 1:
                    missing_ranges.append({"from": previous + 1, "to": sequence - 1})
                    gap_seen = True
                if not gap_seen:
                    highest = sequence
                previous = sequence
            return {
                "ackedEventIds": acked,
                "highestContiguousSequence": highest,
                "missingRanges": missing_ranges,
            }

    @staticmethod
    def _replay_key(item: dict[str, object]) -> tuple[str, str, str, int]:
        record_id = item.get("eventId", item.get("experimentId"))
        order = item.get("sequence", item.get("version"))
        return str(item["at"]), str(item["kind"]), str(record_id), int(order)

    @staticmethod
    def _encode_cursor(key: tuple[str, str, str, int]) -> str:
        data = json.dumps(key, separators=(",", ":")).encode("utf-8")
        return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")

    @staticmethod
    def _decode_cursor(cursor: str | None) -> tuple[str, str, str, int] | None:
        if cursor is None:
            return None
        if len(cursor) > 512 or not cursor or any(
            character not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
            for character in cursor
        ):
            raise ExperimentServiceError("CURSOR_INVALID", "回放游标无效。", 422)
        try:
            decoded = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
            value = json.loads(decoded)
            if (
                not isinstance(value, list)
                or len(value) != 4
                or not all(isinstance(part, str) for part in value[:3])
                or type(value[3]) is not int
                or value[3] < 1
                or len(value[0]) > 64
                or value[1] not in {"event", "experiment"}
                or not value[2]
                or len(value[2]) > 64
            ):
                raise ValueError("invalid cursor shape")
            return value[0], value[1], value[2], value[3]
        except (ValueError, UnicodeDecodeError, binascii.Error) as error:
            raise ExperimentServiceError("CURSOR_INVALID", "回放游标无效。", 422) from error

    def replay(
        self, user_id: UUID, session_id: UUID, cursor: str | None = None, limit: int = 50
    ) -> dict[str, object]:
        if not 1 <= limit <= 100:
            raise ExperimentServiceError("LIMIT_INVALID", "limit 必须位于 1 到 100。", 422)
        after = self._decode_cursor(cursor)
        with self.engine.connect() as connection:
            self._owned_session(connection, user_id, session_id)
            commands = connection.execute(
                select(
                    experiment_commands.c.experiment_id,
                    experiment_commands.c.version,
                    experiment_commands.c.operation,
                    experiment_commands.c.created_at,
                )
                .join(experiments, experiments.c.id == experiment_commands.c.experiment_id)
                .where(
                    and_(experiments.c.session_id == session_id, experiments.c.user_id == user_id)
                )
            ).all()
            events = connection.execute(
                select(
                    learning_events.c.event_id,
                    learning_events.c.sequence,
                    learning_events.c.server_time,
                ).where(
                    and_(
                        learning_events.c.session_id == session_id,
                        learning_events.c.user_id == user_id,
                    )
                )
            ).all()
        items = [
            {
                "kind": "experiment",
                "experimentId": str(row.experiment_id),
                "version": row.version,
                "operation": row.operation,
                "at": row.created_at.isoformat(),
            }
            for row in commands
        ] + [
            {
                "kind": "event",
                "eventId": str(row.event_id),
                "sequence": row.sequence,
                "at": row.server_time.isoformat(),
            }
            for row in events
        ]
        items.sort(key=self._replay_key)
        if after is not None:
            items = [item for item in items if self._replay_key(item) > after]
        page = items[:limit]
        next_cursor = (
            self._encode_cursor(self._replay_key(page[-1])) if len(items) > limit else None
        )
        return {"items": page, "nextCursor": next_cursor}
