"""Immutable teaching releases. Only the operator CLI can import review receipts."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from pydantic import AwareDatetime, Field
from sqlalchemy import Engine, insert, select, update

from ..contracts.common import ContractModel
from ..contrast.cases import CASES
from ..contrast.verify import CHECKER_VERSION, verify_case
from ..experiments.service import ExperimentServiceError
from ..learning.catalog import CATALOG_IDS
from ..persistence.schema import content_release_audit, content_releases, knowledge_snippets


def digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    ).hexdigest()


def case_digest(case_id: str) -> str:
    case = next((entry for entry in CASES if entry.case_id == case_id), None)
    if case is None:
        raise ValueError("Unknown fixed case")
    return digest({"case": asdict(case), "checkerVersion": CHECKER_VERSION})


class ReviewRecord(ContractModel):
    reviewer_id: UUID
    reviewer_name: str = Field(min_length=1, max_length=128)
    reviewed_at: AwareDatetime
    reason: str = Field(min_length=1, max_length=512)
    content_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class ReleaseSnippet(ContractModel):
    id: UUID
    node_id: str
    version: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=500)
    review: ReviewRecord | None = None

    def content_hash(self) -> str:
        return digest(self.model_dump(mode="json", by_alias=True, exclude={"review"}))


class ReleaseCase(ContractModel):
    case_id: str
    content_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    rubric_version: str = Field(min_length=1, max_length=64)
    rubric: list[str] = Field(min_length=1, max_length=12)
    node_id: str
    prediction_prompt: str = Field(min_length=1, max_length=512)
    expected_conclusion: Literal["yes", "no"]
    review: ReviewRecord | None = None

    def reviewed_hash(self) -> str:
        return digest(self.model_dump(mode="json", by_alias=True, exclude={"review"}))


def reviewed_case(item: ReleaseCase):
    """Reject stale approval before exposing or executing changed in-code material."""
    try:
        current = case_digest(item.case_id)
    except ValueError:
        current = None
    if current != item.content_hash:
        raise ExperimentServiceError(
            "CONTENT_CHANGED", "审核案例或核验器已变更，请等待重新审核。", 409
        )
    return next(case for case in CASES if case.case_id == item.case_id)


class ContentPackage(ContractModel):
    schema_version: Literal["teaching-release-v1"]
    release_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")
    status: Literal["pending_review", "approved", "synthetic"] = "pending_review"
    catalog_version: str = Field(min_length=1, max_length=64)
    snippets: list[ReleaseSnippet] = Field(max_length=100)
    cases: list[ReleaseCase] = Field(max_length=24)


class ContentService:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    @staticmethod
    def _lock_releases(connection):
        # Operator writes take the same order before touching shared snippets.
        return connection.execute(
            select(content_releases).order_by(content_releases.c.id).with_for_update()
        ).mappings().all()

    @staticmethod
    def _publish_snippet(connection, item: ReleaseSnippet):
        if connection.dialect.name == "postgresql":
            from sqlalchemy.dialects.postgresql import insert as conflict_insert
        else:
            from sqlalchemy.dialects.sqlite import insert as conflict_insert
        content = {
            "id": item.id, "node_id": item.node_id, "version": item.version,
            "title": item.title, "body": item.body,
        }
        connection.execute(
            conflict_insert(knowledge_snippets).values(
                **content, status="approved", reviewed_by=item.review.reviewer_id,
                reviewed_at=item.review.reviewed_at,
            ).on_conflict_do_nothing()
        )
        stored = connection.execute(
            select(knowledge_snippets).where(knowledge_snippets.c.id == item.id).with_for_update()
        ).mappings().first()
        if stored is None or any(stored[key] != value for key, value in content.items()):
            raise ValueError("Snippet ID/version is immutable; changed content needs a new version")
        connection.execute(
            update(knowledge_snippets).where(knowledge_snippets.c.id == item.id).values(
                status="approved", reviewed_by=item.review.reviewer_id,
                reviewed_at=item.review.reviewed_at,
            )
        )

    @staticmethod
    def _review(review: ReviewRecord | None, expected: str, status: str):
        if status == "synthetic":
            if review is not None:
                raise ValueError("Synthetic fixtures cannot contain pretend human review records")
            return
        if review is None or review.content_hash != expected:
            raise ValueError("Matching per-item human review receipt is required")
        if not review.reviewer_name.strip() or not review.reason.strip():
            raise ValueError("Review identity and rationale cannot be blank")
        if review.reviewed_at > datetime.now(timezone.utc):
            raise ValueError("Review date cannot be in the future")

    def import_package(self, package: ContentPackage, *, actor: str, synthetic: bool = False):
        if not actor.strip() or len(actor) > 128:
            raise ValueError("Import actor is required")
        if package.status == "synthetic":
            if not synthetic or os.environ.get("APP_ENV", "local") != "local":
                raise ValueError("Synthetic fixtures require explicit local opt-in")
        elif package.status != "approved":
            raise ValueError("Pending material cannot enter a student release")
        elif synthetic:
            raise ValueError("Approved material cannot be imported as a synthetic fixture")
        if (
            len({item.id for item in package.snippets}) != len(package.snippets)
            or len({(item.node_id, item.version) for item in package.snippets})
            != len(package.snippets)
            or len({item.case_id for item in package.cases}) != len(package.cases)
        ):
            raise ValueError("Duplicate teaching item")
        for item in package.snippets:
            if item.node_id not in CATALOG_IDS:
                raise ValueError("Unknown course node")
            self._review(item.review, item.content_hash(), package.status)
        for item in package.cases:
            if item.node_id not in CATALOG_IDS:
                raise ValueError("Unknown challenge knowledge node")
            if item.content_hash != case_digest(item.case_id):
                raise ValueError("Case content changed after review")
            verify_case(next(case for case in CASES if case.case_id == item.case_id))
            self._review(item.review, item.reviewed_hash(), package.status)
        manifest = package.model_dump(mode="json", by_alias=True)
        package_digest = digest(manifest)
        with self.engine.begin() as connection:
            previous = next(
                (row for row in self._lock_releases(connection) if row["id"] == package.release_id),
                None,
            )
            if previous is not None:
                if previous["digest"] != package_digest or previous["status"] == "retired":
                    raise ValueError(
                        "Release IDs are immutable; retired content needs a new version"
                    )
                return {"releaseId": package.release_id, "digest": package_digest, "replayed": True}
            connection.execute(
                insert(content_releases).values(
                    id=package.release_id,
                    digest=package_digest,
                    manifest=manifest,
                    status=package.status,
                )
            )
            # Synthetic material never becomes a real approved Tutor source.
            for item in package.snippets if package.status == "approved" else ():
                self._publish_snippet(connection, item)
            connection.execute(
                insert(content_release_audit).values(
                    id=uuid4(),
                    release_id=package.release_id,
                    operation="import",
                    actor=actor,
                    reason="synthetic fixture only"
                    if package.status == "synthetic"
                    else "per-item human review manifest",
                )
            )
        return {"releaseId": package.release_id, "digest": package_digest, "replayed": False}

    def retire(self, release_id: str, *, actor: str, reason: str) -> None:
        if not actor.strip() or not reason.strip() or len(actor) > 128 or len(reason) > 512:
            raise ValueError("Retirement needs actor and reason")
        with self.engine.begin() as connection:
            releases = self._lock_releases(connection)
            row = next((release for release in releases if release["id"] == release_id), None)
            if row is None:
                raise ValueError("Release does not exist")
            already_retired = row["status"] == "retired"
            connection.execute(
                update(content_releases)
                .where(
                    content_releases.c.id == release_id,
                )
                .values(status="retired")
            )
            shared_ids = {
                item["id"] for release in releases
                if release["id"] != release_id and release["status"] == "approved"
                for item in release["manifest"]["snippets"]
            }
            for item in row["manifest"]["snippets"]:
                if item["id"] in shared_ids:
                    continue
                connection.execute(
                    update(knowledge_snippets)
                    .where(
                        knowledge_snippets.c.id == UUID(item["id"]),
                    )
                    .values(status="retired")
                )
            if not already_retired:
                connection.execute(
                    insert(content_release_audit).values(
                        id=uuid4(),
                        release_id=release_id,
                        operation="retire",
                        actor=actor,
                        reason=reason,
                    )
                )
        # Finish per-owner invalidation after releasing the content lock, avoiding lock inversion.
        # Safe to retry a withdrawn release if cleanup was interrupted.
        from ..learning.service import LearningService
        from ..persistence.schema import challenge_attempts, learning_evidence

        with self.engine.connect() as connection:
            evidence = connection.execute(
                select(
                    learning_evidence.c.user_id,
                    learning_evidence.c.id,
                ).where(
                    learning_evidence.c.source_id.in_(
                        select(challenge_attempts.c.id).where(
                            challenge_attempts.c.release_id == release_id
                        )
                    ),
                    learning_evidence.c.status == "accepted",
                )
            ).all()
        learning = LearningService(self.engine)
        for owner, evidence_id in evidence:
            learning.invalidate_evidence(owner, evidence_id, "teaching_release_retired")

    @staticmethod
    def visible_release(connection, release_id: str, *, synthetic_allowed: bool):
        row = (
            connection.execute(
                select(content_releases)
                .where(
                    content_releases.c.id == release_id,
                )
                .with_for_update()
            )
            .mappings()
            .first()
        )
        allowed = ("approved", "synthetic") if synthetic_allowed else ("approved",)
        if row is None or row["status"] not in allowed:
            raise ExperimentServiceError("CONTENT_NOT_APPROVED", "任务资料尚未审核或已撤回。", 409)
        return ContentPackage.model_validate(row["manifest"])
