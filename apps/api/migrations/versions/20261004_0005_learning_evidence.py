"""Add verified learning evidence, mastery audit and review projections.

Revision ID: 20261004_0005
Revises: 20261003_0004
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261004_0005"
down_revision = "20261003_0004"
branch_labels = None
depends_on = None

json_type = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "learning_evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("node_id", sa.String(length=128), nullable=False),
        sa.Column("category", sa.String(length=24), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("assisted", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("source_kind", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("source_version", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="accepted", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.Column("invalidated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invalidation_reason", sa.String(length=128), nullable=True),
        sa.CheckConstraint("score >= 0 AND score <= 1", name="learning_evidence_score_valid"),
        sa.CheckConstraint(
            "category IN ('prediction','explanation','operation','practice','transfer')",
            name="learning_evidence_category_valid",
        ),
        sa.CheckConstraint(
            "source_kind IN ('program_check','approved_challenge')",
            name="learning_evidence_source_valid",
        ),
        sa.CheckConstraint(
            "status IN ('accepted','invalidated')", name="learning_evidence_status_valid"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "node_id", "category", "source_kind", "source_id",
            name="uq_learning_evidence_source",
        ),
    )
    op.create_index(
        "ix_learning_evidence_owner_node", "learning_evidence",
        ["user_id", "node_id", "created_at"], unique=False,
    )
    op.create_table(
        "learner_states",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("node_id", sa.String(length=128), nullable=False),
        sa.Column("mastery_lower", sa.Float(), nullable=False),
        sa.Column("mastery_upper", sa.Float(), nullable=False),
        sa.Column("rules_version", sa.String(length=32), nullable=False),
        sa.Column("evidence_ids", json_type, nullable=False),
        sa.Column("reason", sa.String(length=128), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "mastery_lower >= 0 AND mastery_lower <= mastery_upper AND mastery_upper <= 1",
            name="learner_states_interval_valid",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("user_id", "node_id"),
    )
    op.create_table(
        "mastery_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("node_id", sa.String(length=128), nullable=False),
        sa.Column("before_lower", sa.Float(), nullable=True),
        sa.Column("before_upper", sa.Float(), nullable=True),
        sa.Column("after_lower", sa.Float(), nullable=True),
        sa.Column("after_upper", sa.Float(), nullable=True),
        sa.Column("evidence_ids", json_type, nullable=False),
        sa.Column("reason", sa.String(length=128), nullable=False),
        sa.Column("rules_version", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "id", "user_id", "node_id", name="uq_mastery_records_owner_node"
        ),
    )
    op.create_index(
        "ix_mastery_records_owner_node", "mastery_records",
        ["user_id", "node_id", "created_at"], unique=False,
    )
    op.create_table(
        "review_schedules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("node_id", sa.String(length=128), nullable=False),
        sa.Column("mastery_record_id", sa.Uuid(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="pending", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "reason IN ('review_foundations','reinforce','maintain')",
            name="review_schedules_reason_valid",
        ),
        sa.CheckConstraint(
            "status IN ('pending','completed','cancelled')",
            name="review_schedules_status_valid",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(
            ["mastery_record_id", "user_id", "node_id"],
            ["mastery_records.id", "mastery_records.user_id", "mastery_records.node_id"],
            name="fk_review_schedules_mastery_owner_node",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_review_schedules_owner_due", "review_schedules",
        ["user_id", "status", "due_at", "id"], unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_review_schedules_owner_due", table_name="review_schedules")
    op.drop_table("review_schedules")
    op.drop_index("ix_mastery_records_owner_node", table_name="mastery_records")
    op.drop_table("mastery_records")
    op.drop_table("learner_states")
    op.drop_index("ix_learning_evidence_owner_node", table_name="learning_evidence")
    op.drop_table("learning_evidence")
