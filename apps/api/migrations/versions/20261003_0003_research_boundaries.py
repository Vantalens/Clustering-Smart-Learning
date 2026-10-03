"""Append-only research consent and deletion request registration.

Revision ID: 20261003_0003
Revises: 20261003_0002
"""

import sqlalchemy as sa
from alembic import op

revision = "20261003_0003"
down_revision = "20261003_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_consent_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("text_version", sa.String(length=64), nullable=False),
        sa.Column(
            "effective_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('granted','withdrawn')", name="research_consent_status_valid"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "sequence", name="uq_research_consent_user_sequence"),
    )
    op.create_index(
        "ix_research_consent_user_time", "research_consent_events",
        ["user_id", "effective_at"], unique=False,
    )
    op.create_table(
        "data_deletion_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("scope", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="received", nullable=False),
        sa.Column(
            "requested_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "scope IN ('account_and_learning_data')", name="data_deletion_scope_valid"
        ),
        sa.CheckConstraint(
            "status IN ('received','processing','fulfilled','rejected')",
            name="data_deletion_status_valid",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_data_deletion_user_time", "data_deletion_requests",
        ["user_id", "requested_at"], unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_data_deletion_user_time", table_name="data_deletion_requests")
    op.drop_table("data_deletion_requests")
    op.drop_index("ix_research_consent_user_time", table_name="research_consent_events")
    op.drop_table("research_consent_events")
