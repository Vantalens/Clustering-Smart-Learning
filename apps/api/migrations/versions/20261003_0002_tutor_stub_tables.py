"""Tutor Stub, approved content and auditable conversation tables.

Revision ID: 20261003_0002
Revises: 20261003_0001
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261003_0002"
down_revision = "20261003_0001"
branch_labels = None
depends_on = None
json_type = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "knowledge_snippets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("node_id", sa.String(length=128), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="draft", nullable=False),
        sa.Column("title", sa.String(length=256), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('draft','approved','retired')", name="knowledge_snippets_status_valid"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("node_id", "version", name="uq_knowledge_snippets_node_version"),
    )
    op.create_index(
        "ix_knowledge_snippets_node_status",
        "knowledge_snippets",
        ["node_id", "status"],
        unique=False,
    )
    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="active", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("status IN ('active','closed')", name="conversations_status_valid"),
        sa.ForeignKeyConstraint(
            ["session_id", "user_id"],
            ["learning_sessions.id", "learning_sessions.user_id"],
            name="fk_conversations_session_owner",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "user_id", name="uq_conversations_owner"),
    )
    op.create_index(
        "ix_conversations_owner_session", "conversations", ["user_id", "session_id"], unique=False
    )
    op.create_table(
        "tutor_turns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("experiment_id", sa.Uuid(), nullable=False),
        sa.Column("experiment_version", sa.Integer(), nullable=False),
        sa.Column("frame_id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_anchor", json_type, nullable=False),
        sa.Column("student_message", sa.Text(), nullable=False),
        sa.Column("assistant_text", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=24), server_default="queued", nullable=False),
        sa.Column("provider", sa.String(length=64), server_default="stub", nullable=False),
        sa.Column("based_on_turn_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued','completed','stopped','failed')", name="tutor_turns_status_valid"
        ),
        sa.CheckConstraint("experiment_version >= 1", name="tutor_turns_version_positive"),
        sa.ForeignKeyConstraint(
            ["based_on_turn_id"],
            ["tutor_turns.id"],
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id", "user_id"],
            ["conversations.id", "conversations.user_id"],
            name="fk_tutor_turns_conversation_owner",
        ),
        sa.ForeignKeyConstraint(
            ["experiment_id"],
            ["experiments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "user_id", name="uq_tutor_turns_owner"),
    )
    op.create_index(
        "ix_tutor_turns_owner_conversation",
        "tutor_turns",
        ["user_id", "conversation_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "teaching_actions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("turn_id", sa.Uuid(), nullable=False),
        sa.Column("experiment_id", sa.Uuid(), nullable=False),
        sa.Column("experiment_version", sa.Integer(), nullable=False),
        sa.Column("action", json_type, nullable=False),
        sa.Column("status", sa.String(length=24), server_default="pending", nullable=False),
        sa.Column("decision_reason", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending','confirmed','rejected','expired')",
            name="teaching_actions_status_valid",
        ),
        sa.ForeignKeyConstraint(
            ["experiment_id"],
            ["experiments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["turn_id", "user_id"],
            ["tutor_turns.id", "tutor_turns.user_id"],
            name="fk_teaching_actions_turn_owner",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_teaching_actions_owner_turn", "teaching_actions", ["user_id", "turn_id"], unique=False
    )
    op.create_table(
        "tutor_stream_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("turn_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event", json_type, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("sequence >= 1", name="tutor_stream_events_sequence_positive"),
        sa.ForeignKeyConstraint(
            ["turn_id"],
            ["tutor_turns.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("turn_id", "sequence", name="uq_tutor_stream_events_sequence"),
    )
    op.create_index(
        "ix_tutor_stream_events_turn_sequence",
        "tutor_stream_events",
        ["turn_id", "sequence"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_tutor_stream_events_turn_sequence", table_name="tutor_stream_events")
    op.drop_table("tutor_stream_events")
    op.drop_index("ix_teaching_actions_owner_turn", table_name="teaching_actions")
    op.drop_table("teaching_actions")
    op.drop_index("ix_tutor_turns_owner_conversation", table_name="tutor_turns")
    op.drop_table("tutor_turns")
    op.drop_index("ix_conversations_owner_session", table_name="conversations")
    op.drop_table("conversations")
    op.drop_index("ix_knowledge_snippets_node_status", table_name="knowledge_snippets")
    op.drop_table("knowledge_snippets")
