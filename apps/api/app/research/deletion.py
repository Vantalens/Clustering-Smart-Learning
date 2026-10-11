"""Explicit, retryable deletion of allowlisted synthetic accounts only."""

from __future__ import annotations

import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import Engine, delete, insert, select, update

from ..operations import ACCOUNT_RATE_LIMIT_SCOPES, rate_limit_bucket_id
from ..persistence.schema import (
    auth_sessions,
    data_deletion_requests,
    deletion_receipts,
    experiment_commands,
    experiment_frames,
    experiments,
    metadata,
    provider_call_audit,
    rate_limit_buckets,
    refresh_credentials,
    research_exports,
    tutor_stream_events,
    tutor_turns,
    users,
)

POLICY_VERSION = "synthetic-delete-v1"


class SyntheticDeletionExecutor:
    def __init__(self, engine: Engine, *, salt: bytes, allowed_users: frozenset[UUID]):
        if len(salt) < 32 or not allowed_users:
            raise ValueError(
                "Deletion needs a private 32-byte salt and explicit synthetic user IDs"
            )
        if os.environ.get("APP_ENV", "local") != "local":
            raise ValueError(
                "Real research deletion requires an approved policy; synthetic-only now"
            )
        self.engine, self.salt, self.allowed_users = engine, salt, allowed_users

    def subject_digest(self, user_id: UUID) -> str:
        return hmac.new(self.salt, str(user_id).encode("ascii"), hashlib.sha256).hexdigest()

    def register_export(self, user_ids: set[UUID], file_digest: str) -> UUID:
        if not user_ids.issubset(self.allowed_users) or len(file_digest) != 64:
            raise ValueError("Export must be an explicitly managed synthetic artifact")
        with self.engine.begin() as connection:
            for user_id in user_ids:
                email = connection.execute(
                    select(users.c.email).where(users.c.id == user_id)
                ).scalar()
                if email is None or not email.casefold().endswith(".invalid"):
                    raise ValueError("Export manifest includes a non-synthetic account")
            export_id = uuid4()
            connection.execute(
                insert(research_exports).values(
                    id=export_id,
                    file_digest=file_digest,
                    subject_digests=[
                        self.subject_digest(user) for user in sorted(user_ids, key=str)
                    ],
                )
            )
        return export_id

    def purge_expired(self, *, retention_days: int, now: datetime | None = None):
        """Only explicit synthetic allowlists; this is not an approved real retention policy."""
        if not 1 <= retention_days <= 3650:
            raise ValueError("Explicit synthetic retention must be 1..3650 days")
        cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=retention_days)
        with self.engine.connect() as connection:
            expired = (
                connection.execute(
                    select(users.c.id).where(
                        users.c.id.in_(self.allowed_users),
                        users.c.created_at < cutoff,
                    )
                )
                .scalars()
                .all()
            )
        return self._delete_selected(expired, "synthetic-retention")

    def exclude_restored(self, subjects: set[str]):
        if any(
            len(value) != 64 or any(char not in "0123456789abcdef" for char in value)
            for value in subjects
        ):
            raise ValueError("Invalid restore exclusion digest")
        with self.engine.connect() as connection:
            restored = (
                connection.execute(
                    select(users.c.id).where(
                        users.c.id.in_(self.allowed_users),
                    )
                )
                .scalars()
                .all()
            )
        return self._delete_selected(
            [user_id for user_id in restored if self.subject_digest(user_id) in subjects],
            "synthetic-restore-exclusion",
        )

    def _delete_selected(self, selected: list[UUID], purpose: str):
        from .service import DataDeletionRequest, ResearchService

        # Validate the entire set before enqueueing any action.
        with self.engine.connect() as connection:
            emails = connection.execute(
                select(users.c.email).where(users.c.id.in_(selected))
            ).scalars()
            if any(not email.casefold().endswith(".invalid") for email in emails):
                raise ValueError("Real accounts cannot use synthetic retention or restore cleanup")
        proofs = []
        for user_id in selected:
            requested = ResearchService(self.engine).request_deletion(
                user_id,
                DataDeletionRequest(scope="account_and_learning_data", confirm=True),
                f"{purpose}:{self.subject_digest(user_id)}",
            )
            proofs.append(self.execute(UUID(requested["requestId"])))
        return proofs

    def execute(self, request_id: UUID):
        with self.engine.begin() as connection:
            receipt = (
                connection.execute(
                    select(deletion_receipts).where(
                        deletion_receipts.c.request_id == request_id,
                    )
                )
                .mappings()
                .first()
            )
            if receipt is not None:
                if receipt["subject_digest"] not in {
                    self.subject_digest(user) for user in self.allowed_users
                }:
                    raise ValueError("Receipt does not belong to the explicit synthetic allowlist")
                return receipt["proof"]
            # Lock owner before request row, matching account writes and consent requests.
            request = (
                connection.execute(
                    select(data_deletion_requests).where(
                        data_deletion_requests.c.id == request_id,
                    )
                )
                .mappings()
                .first()
            )
            if request is None or request["user_id"] not in self.allowed_users:
                raise ValueError("Deletion request is not allowlisted")
            user_id = request["user_id"]
            user = (
                connection.execute(select(users).where(users.c.id == user_id).with_for_update())
                .mappings()
                .one()
            )
            if not user["email"].casefold().endswith(".invalid"):
                raise ValueError("Real accounts cannot be processed by the synthetic executor")
            request = (
                connection.execute(
                    select(data_deletion_requests)
                    .where(
                        data_deletion_requests.c.id == request_id,
                    )
                    .with_for_update()
                )
                .mappings()
                .one()
            )
            if request["status"] not in ("received", "processing"):
                raise ValueError("Deletion request is not executable")
            connection.execute(
                update(users).where(users.c.id == user_id).values(status="deletion_pending")
            )
            connection.execute(
                update(data_deletion_requests)
                .where(
                    data_deletion_requests.c.id == request_id,
                )
                .values(status="processing")
            )
            subject = self.subject_digest(user_id)
            invalidated = []
            for export in connection.execute(select(research_exports).with_for_update()).mappings():
                if subject in export["subject_digests"]:
                    invalidated.append(export["file_digest"])
                    connection.execute(
                        update(research_exports)
                        .where(
                            research_exports.c.id == export["id"],
                        )
                        .values(status="invalidated", invalidated_at=datetime.now(timezone.utc))
                    )
            # Receipts and aggregate cost records contain no email, text or experiment payloads.
            turns = select(tutor_turns.c.id).where(tutor_turns.c.user_id == user_id)
            exp_ids = select(experiments.c.id).where(experiments.c.user_id == user_id)
            sessions = select(auth_sessions.c.id).where(auth_sessions.c.user_id == user_id)
            counts = {}
            for table, predicate in (
                (tutor_stream_events, tutor_stream_events.c.turn_id.in_(turns)),
                (experiment_commands, experiment_commands.c.experiment_id.in_(exp_ids)),
                (experiment_frames, experiment_frames.c.experiment_id.in_(exp_ids)),
                (refresh_credentials, refresh_credentials.c.auth_session_id.in_(sessions)),
                (
                    rate_limit_buckets,
                    rate_limit_buckets.c.id.in_(
                        [
                            rate_limit_bucket_id(scope, str(user_id))
                            for scope in ACCOUNT_RATE_LIMIT_SCOPES
                        ]
                    ),
                ),
            ):
                counts[table.name] = connection.execute(delete(table).where(predicate)).rowcount
            # Remove the link between surviving token receipts and deleted Tutor turn IDs.
            for call_id, status in connection.execute(
                select(
                    provider_call_audit.c.id,
                    provider_call_audit.c.status,
                ).where(provider_call_audit.c.turn_id.in_(turns))
            ):
                connection.execute(
                    update(provider_call_audit)
                    .where(
                        provider_call_audit.c.id == call_id,
                    )
                    .values(
                        turn_id=uuid4(),
                        status="unknown" if status == "reserved" else status,
                        disposition="account_deleted",
                    )
                )
            for table in reversed(metadata.sorted_tables):
                if "user_id" in table.c:
                    counts[table.name] = connection.execute(
                        delete(table).where(
                            table.c.user_id == user_id,
                        )
                    ).rowcount
            connection.execute(delete(users).where(users.c.id == user_id))
            proof = {
                "status": "fulfilled",
                "requestId": str(request_id),
                "policyVersion": POLICY_VERSION,
                "deletedRows": counts,
                "invalidatedExportDigests": sorted(set(invalidated)),
                "backupAction": "exclude-on-restore; physical backup retention requires approval",
                "completedAt": datetime.now(timezone.utc).isoformat(),
            }
            connection.execute(
                insert(deletion_receipts).values(
                    id=uuid4(),
                    request_id=request_id,
                    subject_digest=subject,
                    policy_version=POLICY_VERSION,
                    proof=proof,
                )
            )
            return proof
