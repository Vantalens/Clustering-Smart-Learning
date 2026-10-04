"""Default-off proactive settings, worker offsets and intervention audit.

Revision ID: 20261003_0004
Revises: 20261003_0003
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261003_0004"
down_revision = "20261003_0003"
branch_labels = None
depends_on = None
json_type = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "proactive_settings",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "observer_offsets",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("last_event_sequence", sa.Integer(), server_default="0", nullable=False),
        sa.Column("worker_id", sa.String(length=64), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("last_event_sequence >= 0", name="observer_offsets_sequence_valid"),
        sa.ForeignKeyConstraint(
            ["session_id", "user_id"],
            ["learning_sessions.id", "learning_sessions.user_id"],
            name="fk_observer_offsets_session_owner",
        ),
        sa.PrimaryKeyConstraint("session_id"),
    )
    op.create_table(
        "intervention_candidates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("rule_code", sa.String(length=64), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("evidence_event_ids", json_type, nullable=False),
        sa.Column("experiment_id", sa.Uuid(), nullable=False),
        sa.Column("experiment_version", sa.Integer(), nullable=False),
        sa.Column("prompt", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="pending", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("sequence >= 1", name="interventions_sequence_valid"),
        sa.CheckConstraint("score >= 0 AND score <= 1", name="interventions_score_valid"),
        sa.CheckConstraint(
            "status IN ('pending','delivered','accepted','dismissed',"
            "'ignored','cancelled','expired')",
            name="interventions_status_valid",
        ),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"]),
        sa.ForeignKeyConstraint(
            ["session_id", "user_id"],
            ["learning_sessions.id", "learning_sessions.user_id"],
            name="fk_interventions_session_owner",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "sequence", name="uq_interventions_session_sequence"),
    )
    op.create_index(
        "ix_interventions_owner_session",
        "intervention_candidates",
        ["user_id", "session_id", "sequence"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_interventions_owner_session", table_name="intervention_candidates")
    op.drop_table("intervention_candidates")
    op.drop_table("observer_offsets")
    op.drop_table("proactive_settings")
