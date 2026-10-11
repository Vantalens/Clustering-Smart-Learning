"""Add content delivery, learning tasks, shared costs and synthetic governance.

Revision ID: 20261011_0008
Revises: 20261010_0007
"""

import importlib.util
import os
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261011_0008"
down_revision = "20261010_0007"
branch_labels = None
depends_on = None

_TABLES = (
    "content_releases",
    "content_release_audit",
    "challenge_attempts",
    "provider_budgets",
    "provider_call_audit",
    "deletion_receipts",
    "research_exports",
    "rate_limit_buckets",
)


# Frozen readiness schema; future application metadata cannot alter this migration.
metadata = MetaData()
json_type = JSON().with_variant(JSONB(), "postgresql")
Table("users", metadata, Column("id", Uuid(as_uuid=True), primary_key=True))
Table("learning_sessions", metadata, Column("id", Uuid(as_uuid=True), primary_key=True))

content_releases = Table(
    "content_releases",
    metadata,
    Column("id", String(96), primary_key=True),
    Column("digest", String(64), nullable=False),
    Column("manifest", json_type, nullable=False),
    Column("status", String(24), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("status IN ('approved','synthetic','retired')", name="content_status_valid"),
)
content_release_audit = Table(
    "content_release_audit",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("release_id", String(96), ForeignKey("content_releases.id"), nullable=False),
    Column("operation", String(24), nullable=False),
    Column("actor", String(128), nullable=False),
    Column("reason", String(512), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)
challenge_attempts = Table(
    "challenge_attempts",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("session_id", Uuid(as_uuid=True), ForeignKey("learning_sessions.id"), nullable=False),
    Column("release_id", String(96), ForeignKey("content_releases.id"), nullable=False),
    Column("case_id", String(32), nullable=False),
    Column("mode", String(24), nullable=False),
    Column("status", String(24), nullable=False, server_default="predicted"),
    Column("prediction", String(24), nullable=False),
    Column("result", json_type),
    Column("submission", json_type),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("completed_at", DateTime(timezone=True)),
    CheckConstraint("mode IN ('practice','assessment')", name="challenge_mode_valid"),
    CheckConstraint(
        "status IN ('predicted','running','completed','abandoned')", name="challenge_status_valid"
    ),
    Index("ix_challenge_owner_session", "user_id", "session_id", "status"),
)
provider_budgets = Table(
    "provider_budgets",
    metadata,
    Column("id", String(96), primary_key=True),
    Column("call_limit", Integer, nullable=False),
    Column("token_limit", Integer, nullable=False),
    Column("calls_reserved", Integer, nullable=False, server_default="0"),
    Column("tokens_reserved", Integer, nullable=False, server_default="0"),
    CheckConstraint(
        "calls_reserved >= 0 AND calls_reserved <= call_limit", name="budget_calls_valid"
    ),
    CheckConstraint(
        "tokens_reserved >= 0 AND tokens_reserved <= token_limit", name="budget_tokens_valid"
    ),
)
provider_call_audit = Table(
    "provider_call_audit",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("budget_id", String(96), ForeignKey("provider_budgets.id"), nullable=False),
    # Deliberately no learner FK: retain a minimal cost receipt after account deletion.
    Column("turn_id", Uuid(as_uuid=True), nullable=False, unique=True),
    Column("claim_token", Uuid(as_uuid=True), nullable=False),
    Column("reserved_tokens", Integer, nullable=False),
    Column("status", String(32), nullable=False, server_default="reserved"),
    Column("input_tokens", Integer),
    Column("output_tokens", Integer),
    Column("model", String(64), nullable=False),
    Column("disposition", String(32)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("settled_at", DateTime(timezone=True)),
    CheckConstraint("status IN ('reserved','known','unknown')", name="call_usage_status_valid"),
)
deletion_receipts = Table(
    "deletion_receipts",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("request_id", Uuid(as_uuid=True), nullable=False, unique=True),
    Column("subject_digest", String(64), nullable=False),
    Column("policy_version", String(64), nullable=False),
    Column("proof", json_type, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)
research_exports = Table(
    "research_exports",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("file_digest", String(64), nullable=False),
    Column("subject_digests", json_type, nullable=False),
    Column("status", String(24), nullable=False, server_default="active"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("invalidated_at", DateTime(timezone=True)),
    CheckConstraint("status IN ('active','invalidated')", name="export_status_valid"),
)
rate_limit_buckets = Table(
    "rate_limit_buckets",
    metadata,
    Column("id", String(96), primary_key=True),
    Column("window_start", BigInteger, nullable=False),
    Column("count", Integer, nullable=False),
)


def upgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    present = set(inspector.get_table_names())
    existing = present.intersection(_TABLES)
    if existing:
        # Only the recognized local, pre-merge 0007 draft may reuse these tables.
        # Main's published 0007 is immutable; this bridge adds its missing table
        # without relabelling, clearing or recreating the local readiness data.
        if existing != set(_TABLES) or os.environ.get("APP_ENV") != "local":
            raise RuntimeError("Unexpected readiness schema; explicit local draft required")
        for name in _TABLES:
            expected = {
                column.name: (str(column.type.compile(dialect=connection.dialect)), column.nullable)
                for column in metadata.tables[name].columns
            }
            found = {
                column["name"]: (
                    str(column["type"].compile(dialect=connection.dialect)), column["nullable"]
                )
                for column in inspector.get_columns(name)
            }
            if found != expected:
                raise RuntimeError("Local readiness draft does not match the frozen schema")
        if "learning_assessment_attempts" not in present:
            source = Path(__file__).with_name("20261010_0007_learning_assessment_attempts.py")
            spec = importlib.util.spec_from_file_location("published_learning_0007", source)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            module.upgrade()
        return
    if "learning_assessment_attempts" not in present:
        raise RuntimeError("Published learning revision 0007 must precede readiness 0008")
    for name in _TABLES:
        metadata.tables[name].create(connection)


def downgrade() -> None:
    connection = op.get_bind()
    for name in _TABLES:
        if (
            name != "rate_limit_buckets"
            and connection.execute(sa.text(f'SELECT COUNT(*) FROM "{name}"')).scalar_one()
        ):
            raise RuntimeError(
                "Archive new evidence and stop writes before a data-bearing downgrade"
            )
    for name in reversed(_TABLES):
        op.drop_table(name)
