"""Add auditable learning assessment attempts.

Revision ID: 20261010_0007
Revises: 20261008_0006
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261010_0007"
down_revision = "20261008_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "learning_assessment_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.String(length=128), nullable=False),
        sa.Column("task_version", sa.String(length=64), nullable=False),
        sa.Column("prediction", sa.String(length=64), nullable=False),
        sa.Column("prediction_source_id", sa.Uuid(), nullable=False),
        sa.Column("explanation", sa.String(length=64), nullable=True),
        sa.Column("explanation_source_id", sa.Uuid(), nullable=False),
        sa.Column("experiment_id", sa.Uuid(), nullable=False),
        sa.Column("experiment_version", sa.Integer(), nullable=False),
        sa.Column("frame_id", sa.Uuid(), nullable=False),
        sa.Column(
            "result", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False
        ),
        sa.Column("prediction_score", sa.Float(), nullable=True),
        sa.Column("explanation_score", sa.Float(), nullable=True),
        sa.Column(
            "status", sa.String(length=24), nullable=False, server_default="awaiting_explanation"
        ),
        sa.Column(
            "idempotency_key", sa.String(length=128), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('awaiting_explanation','completed')",
            name="assessment_attempts_status_valid",
        ),
        sa.CheckConstraint(
            "experiment_version >= 1", name="assessment_attempts_version_positive"
        ),
        sa.CheckConstraint(
            "prediction_score IS NULL OR (prediction_score >= 0 AND prediction_score <= 1)",
            name="assessment_attempts_prediction_score_valid",
        ),
        sa.CheckConstraint(
            "explanation_score IS NULL OR (explanation_score >= 0 AND explanation_score <= 1)",
            name="assessment_attempts_explanation_score_valid",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"]),
        sa.ForeignKeyConstraint(
            ["session_id", "user_id"],
            ["learning_sessions.id", "learning_sessions.user_id"],
            name="fk_assessment_attempts_session_owner",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "idempotency_key", name="uq_assessment_attempts_owner_key"
        ),
    )
    op.create_index(
        "ix_assessment_attempts_owner_created",
        "learning_assessment_attempts",
        ["user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_assessment_attempts_owner_created", table_name="learning_assessment_attempts"
    )
    op.drop_table("learning_assessment_attempts")
