"""Initial identity, session, experiment and event tables.

Revision ID: 20261003_0001
Revises:
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261003_0001"
down_revision = None
branch_labels = None
depends_on = None

json_type = sa.JSON().with_variant(JSONB(), "postgresql")
created_at = lambda: sa.Column(  # noqa: E731
    "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(256), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="active"),
        created_at(),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "status IN ('active','disabled','deletion_pending')", name="users_status_valid"
        ),
    )
    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("access_hash", sa.LargeBinary(32), nullable=False, unique=True),
        sa.Column("access_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("csrf_hash", sa.LargeBinary(32), nullable=False),
        created_at(),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_auth_sessions_user", "auth_sessions", ["user_id"])
    op.create_table(
        "refresh_credentials",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "auth_session_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("auth_sessions.id"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.LargeBinary(32), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        created_at(),
    )
    op.create_index("ix_refresh_credentials_session", "refresh_credentials", ["auth_session_id"])
    op.create_table(
        "learning_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("knowledge_node_id", sa.String(128), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="active"),
        created_at(),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "status IN ('active','paused','completed','abandoned')",
            name="learning_sessions_status_valid",
        ),
        sa.UniqueConstraint("id", "user_id", name="uq_learning_sessions_owner"),
    )
    op.create_index(
        "ix_learning_sessions_user_created", "learning_sessions", ["user_id", "created_at"]
    )
    op.create_table(
        "experiments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("session_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("algorithm", sa.String(32), nullable=False),
        sa.Column("dataset", json_type, nullable=False),
        sa.Column("configuration", json_type, nullable=False),
        sa.Column("preprocess_version", sa.String(128), nullable=False),
        sa.Column("random_seed", sa.BigInteger(), nullable=False),
        sa.Column("current_version", sa.Integer(), nullable=False),
        created_at(),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("current_version >= 1", name="experiments_version_positive"),
        sa.ForeignKeyConstraint(
            ["session_id", "user_id"],
            ["learning_sessions.id", "learning_sessions.user_id"],
            name="fk_experiments_session_owner",
        ),
    )
    op.create_index("ix_experiments_user_session", "experiments", ["user_id", "session_id"])
    op.create_table(
        "experiment_commands",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "experiment_id", sa.Uuid(as_uuid=True), sa.ForeignKey("experiments.id"), nullable=False
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("operation", sa.String(24), nullable=False),
        sa.Column("request", json_type, nullable=False),
        sa.Column("response", json_type, nullable=False),
        created_at(),
        sa.UniqueConstraint("experiment_id", "version", name="uq_experiment_commands_version"),
    )
    op.create_table(
        "experiment_frames",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "experiment_id", sa.Uuid(as_uuid=True), sa.ForeignKey("experiments.id"), nullable=False
        ),
        sa.Column("experiment_version", sa.Integer(), nullable=False),
        sa.Column("frame_order", sa.Integer(), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("frame", json_type, nullable=False),
        created_at(),
        sa.UniqueConstraint(
            "experiment_id", "experiment_version", "frame_order", name="uq_experiment_frames_order"
        ),
    )
    op.create_index(
        "ix_experiment_frames_order",
        "experiment_frames",
        ["experiment_id", "experiment_version", "frame_order"],
    )
    op.create_table(
        "idempotency_records",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.LargeBinary(32), nullable=False),
        sa.Column("response", json_type, nullable=False),
        created_at(),
        sa.UniqueConstraint("user_id", "key", name="uq_idempotency_owner_key"),
    )
    op.create_table(
        "learning_events",
        sa.Column("event_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("session_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(128), nullable=False),
        sa.Column("payload", json_type, nullable=False),
        sa.Column("client_time", sa.DateTime(timezone=True)),
        sa.Column(
            "server_time", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("session_id", "sequence", name="uq_learning_events_sequence"),
        sa.CheckConstraint("sequence >= 1", name="learning_events_sequence_positive"),
        sa.ForeignKeyConstraint(
            ["session_id", "user_id"],
            ["learning_sessions.id", "learning_sessions.user_id"],
            name="fk_learning_events_session_owner",
        ),
    )
    op.create_index(
        "ix_learning_events_owner_session", "learning_events", ["user_id", "session_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_learning_events_owner_session", table_name="learning_events")
    op.drop_table("learning_events")
    op.drop_table("idempotency_records")
    op.drop_index("ix_experiment_frames_order", table_name="experiment_frames")
    op.drop_table("experiment_frames")
    op.drop_table("experiment_commands")
    op.drop_index("ix_experiments_user_session", table_name="experiments")
    op.drop_table("experiments")
    op.drop_index("ix_learning_sessions_user_created", table_name="learning_sessions")
    op.drop_table("learning_sessions")
    op.drop_index("ix_refresh_credentials_session", table_name="refresh_credentials")
    op.drop_table("refresh_credentials")
    op.drop_index("ix_auth_sessions_user", table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_table("users")
