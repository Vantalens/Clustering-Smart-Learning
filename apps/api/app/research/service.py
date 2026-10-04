from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field
from sqlalchemy import Engine, and_, insert, select
from sqlalchemy.exc import IntegrityError

from ..contracts.common import ContractModel
from ..experiments.service import ExperimentServiceError, ExperimentStore
from ..persistence.schema import (
    data_deletion_requests,
    idempotency_records,
    learning_events,
    learning_sessions,
    research_consent_events,
    users,
)


class ResearchConsentRequest(ContractModel):
    status: Literal["granted", "withdrawn"]
    text_version: str = Field(min_length=1, max_length=64)


class DataDeletionRequest(ContractModel):
    scope: Literal["account_and_learning_data"]
    confirm: Literal[True]


class ResearchService:
    def __init__(
        self, engine: Engine, *, consent_enabled: bool = False, text_version: str = "1.0"
    ) -> None:
        self.engine = engine
        self.consent_enabled = consent_enabled
        self.text_version = text_version

    @staticmethod
    def _latest(connection, user_id: UUID):
        return (
            connection.execute(
                select(research_consent_events)
                .where(research_consent_events.c.user_id == user_id)
                .order_by(research_consent_events.c.sequence.desc())
                .limit(1)
            )
            .mappings()
            .first()
        )

    def _present(self, row) -> dict[str, object]:
        if row is None:
            return {
                "status": "not_granted",
                "textVersion": self.text_version,
                "effectiveAt": None,
                "enabled": self.consent_enabled,
            }
        status = row["status"]
        if status == "granted" and row["text_version"] != self.text_version:
            status = "not_granted"
        effective_at = row["effective_at"]
        if effective_at.tzinfo is None:
            effective_at = effective_at.replace(tzinfo=timezone.utc)
        return {
            "status": status,
            "textVersion": self.text_version,
            "effectiveAt": effective_at.isoformat() if status != "not_granted" else None,
            "enabled": self.consent_enabled,
        }

    def get_consent(self, user_id: UUID) -> dict[str, object]:
        with self.engine.connect() as connection:
            return self._present(self._latest(connection, user_id))

    def put_consent(self, user_id: UUID, request: ResearchConsentRequest) -> dict[str, object]:
        if request.text_version != self.text_version:
            raise ExperimentServiceError(
                "CONSENT_TEXT_VERSION_INVALID", "研究授权文字版本已更新，请重新阅读。", 409
            )
        if request.status == "granted" and not self.consent_enabled:
            raise ExperimentServiceError("RESEARCH_DISABLED", "研究授权暂未开放。", 503)
        with self.engine.begin() as connection:
            account = connection.execute(
                select(users.c.id).where(users.c.id == user_id).with_for_update()
            ).first()
            if account is None:
                raise ExperimentServiceError("RESOURCE_NOT_FOUND", "账号不存在。", 404)
            last = self._latest(connection, user_id)
            if last is not None and (
                last["status"] == request.status and last["text_version"] == request.text_version
            ):
                return self._present(last)
            if last is None and request.status == "withdrawn":
                return self._present(None)
            now = datetime.now(timezone.utc)
            row = {
                "id": uuid4(),
                "user_id": user_id,
                "sequence": last["sequence"] + 1 if last is not None else 1,
                "status": request.status,
                "text_version": request.text_version,
                "effective_at": now,
            }
            connection.execute(insert(research_consent_events).values(**row))
            return self._present(row)

    def request_deletion(
        self, user_id: UUID, request: DataDeletionRequest, idempotency_key: str
    ) -> dict[str, str]:
        if not idempotency_key.strip() or len(idempotency_key) > 128:
            raise ExperimentServiceError(
                "IDEMPOTENCY_KEY_REQUIRED", "必须提供 1–128 位 Idempotency-Key。", 400
            )
        digest = bytes.fromhex(ExperimentStore._fingerprint("research.delete", request))
        try:
            with self.engine.begin() as connection:
                account = connection.execute(
                    select(users.c.id).where(users.c.id == user_id).with_for_update()
                ).first()
                if account is None:
                    raise ExperimentServiceError("RESOURCE_NOT_FOUND", "账号不存在。", 404)
                cached = connection.execute(
                    select(
                        idempotency_records.c.request_hash, idempotency_records.c.response
                    ).where(
                        and_(
                            idempotency_records.c.user_id == user_id,
                            idempotency_records.c.key == idempotency_key,
                        )
                    )
                ).first()
                if cached is not None:
                    if cached.request_hash != digest:
                        raise ExperimentServiceError(
                            "IDEMPOTENCY_KEY_CONFLICT", "同一幂等键不能复用不同请求。", 409
                        )
                    return cached.response
                existing = connection.execute(
                    select(data_deletion_requests.c.id, data_deletion_requests.c.status)
                    .where(
                        and_(
                            data_deletion_requests.c.user_id == user_id,
                            data_deletion_requests.c.status.in_(("received", "processing")),
                        )
                    )
                    .order_by(data_deletion_requests.c.requested_at.desc())
                    .limit(1)
                ).first()
                if existing is None:
                    request_id = uuid4()
                    connection.execute(
                        insert(data_deletion_requests).values(
                            id=request_id, user_id=user_id, scope=request.scope
                        )
                    )
                    response = {"requestId": str(request_id), "status": "received"}
                else:
                    response = {"requestId": str(existing.id), "status": existing.status}
                connection.execute(
                    insert(idempotency_records).values(
                        id=uuid4(),
                        user_id=user_id,
                        key=idempotency_key,
                        request_hash=digest,
                        response=response,
                    )
                )
                return response
        except IntegrityError as error:
            with self.engine.connect() as connection:
                cached = connection.execute(
                    select(
                        idempotency_records.c.request_hash, idempotency_records.c.response
                    ).where(
                        and_(
                            idempotency_records.c.user_id == user_id,
                            idempotency_records.c.key == idempotency_key,
                        )
                    )
                ).first()
            if cached is None or cached.request_hash != digest:
                raise ExperimentServiceError("DATABASE_CONFLICT", "并发写入冲突。", 409) from error
            return cached.response


EXPORT_EVENT_TYPES = frozenset(
    {
        "experiment.initialized",
        "experiment.step",
        "experiment.run",
        "experiment.reset",
        "metric.viewed",
        "prediction.submitted",
        "explanation.submitted",
    }
)
EXPORT_NODE_IDS = frozenset(
    {
        "kmeans.assignment",
        "kmeans.update",
        "dbscan.density",
        "agglomerative.linkage",
        "gmm.probability",
        "spectral.graph",
        "fuzzy_cmeans.membership",
    }
)


def export_synthetic_research_rows(
    engine: Engine, synthetic_user_ids: set[UUID], *, salt: bytes, text_version: str
) -> list[dict[str, object]]:
    """Exercise the export filter on explicitly selected `.invalid` fixture accounts only."""
    if len(salt) < 16 or not synthetic_user_ids:
        raise ValueError("synthetic export needs an explicit user set and a private random salt")

    def pseudonym(kind: str, identifier: UUID) -> str:
        return hmac.new(salt, f"{kind}:{identifier}".encode(), hashlib.sha256).hexdigest()[:24]

    rows: list[dict[str, object]] = []
    with engine.connect() as connection:
        for user_id in sorted(synthetic_user_ids, key=str):
            user = connection.execute(select(users.c.email).where(users.c.id == user_id)).first()
            if user is None or not user.email.endswith(".invalid"):
                raise ValueError("synthetic export was given a non-fixture account")
            latest = ResearchService._latest(connection, user_id)
            if (
                latest is None
                or latest["status"] != "granted"
                or latest["text_version"] != text_version
            ):
                continue
            deletion = connection.execute(
                select(data_deletion_requests.c.id)
                .where(data_deletion_requests.c.user_id == user_id)
                .limit(1)
            ).first()
            if deletion is not None:
                continue
            events = connection.execute(
                select(
                    learning_events.c.session_id,
                    learning_events.c.sequence,
                    learning_events.c.event_type,
                    learning_events.c.payload,
                    learning_sessions.c.knowledge_node_id,
                )
                .join(learning_sessions, learning_events.c.session_id == learning_sessions.c.id)
                .where(
                    and_(
                        learning_events.c.user_id == user_id,
                        learning_sessions.c.user_id == user_id,
                    )
                )
                .order_by(learning_events.c.session_id, learning_events.c.sequence)
            ).mappings()
            for event in events:
                if (
                    event["event_type"] not in EXPORT_EVENT_TYPES
                    or event["knowledge_node_id"] not in EXPORT_NODE_IDS
                    or event["payload"].get("source") != "student"
                ):
                    continue
                version = event["payload"].get("experimentVersion")
                if not isinstance(version, int) or version < 1:
                    continue
                rows.append(
                    {
                        "participantId": pseudonym("user", user_id),
                        "sessionCode": pseudonym("session", event["session_id"]),
                        "knowledgeNodeId": event["knowledge_node_id"],
                        "eventType": event["event_type"],
                        "sequence": event["sequence"],
                        "experimentVersion": version,
                    }
                )
    return rows
