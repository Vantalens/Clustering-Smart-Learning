from __future__ import annotations

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()
json_type = JSON().with_variant(JSONB(), "postgresql")

users = Table(
    "users",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("email", String(320), nullable=False, unique=True),
    Column("password_hash", String(256), nullable=False),
    Column("status", String(24), nullable=False, server_default="active"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(
        "status IN ('active','disabled','deletion_pending')", name="users_status_valid"
    ),
)

auth_sessions = Table(
    "auth_sessions",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("access_hash", LargeBinary(32), nullable=False, unique=True),
    Column("access_expires_at", DateTime(timezone=True), nullable=False),
    Column("csrf_hash", LargeBinary(32), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("revoked_at", DateTime(timezone=True)),
    Index("ix_auth_sessions_user", "user_id"),
)

refresh_credentials = Table(
    "refresh_credentials",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("auth_session_id", Uuid(as_uuid=True), ForeignKey("auth_sessions.id"), nullable=False),
    Column("token_hash", LargeBinary(32), nullable=False, unique=True),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("consumed_at", DateTime(timezone=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_refresh_credentials_session", "auth_session_id"),
)

learning_sessions = Table(
    "learning_sessions",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("knowledge_node_id", String(128), nullable=False),
    Column("status", String(24), nullable=False, server_default="active"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(
        "status IN ('active','paused','completed','abandoned')",
        name="learning_sessions_status_valid",
    ),
    UniqueConstraint("id", "user_id", name="uq_learning_sessions_owner"),
    Index("ix_learning_sessions_user_created", "user_id", "created_at"),
)

experiments = Table(
    "experiments",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("session_id", Uuid(as_uuid=True), nullable=False),
    Column("algorithm", String(32), nullable=False),
    Column("dataset", json_type, nullable=False),
    Column("configuration", json_type, nullable=False),
    Column("preprocess_version", String(128), nullable=False),
    Column("random_seed", BigInteger, nullable=False),
    Column("current_version", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("current_version >= 1", name="experiments_version_positive"),
    ForeignKeyConstraint(
        ["session_id", "user_id"],
        ["learning_sessions.id", "learning_sessions.user_id"],
        name="fk_experiments_session_owner",
    ),
    Index("ix_experiments_user_session", "user_id", "session_id"),
)

experiment_commands = Table(
    "experiment_commands",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("experiment_id", Uuid(as_uuid=True), ForeignKey("experiments.id"), nullable=False),
    Column("version", Integer, nullable=False),
    Column("operation", String(24), nullable=False),
    Column("request", json_type, nullable=False),
    Column("response", json_type, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("experiment_id", "version", name="uq_experiment_commands_version"),
)

experiment_frames = Table(
    "experiment_frames",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("experiment_id", Uuid(as_uuid=True), ForeignKey("experiments.id"), nullable=False),
    Column("experiment_version", Integer, nullable=False),
    Column("frame_order", Integer, nullable=False),
    Column("step_index", Integer, nullable=False),
    Column("frame", json_type, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint(
        "experiment_id", "experiment_version", "frame_order", name="uq_experiment_frames_order"
    ),
    Index("ix_experiment_frames_order", "experiment_id", "experiment_version", "frame_order"),
)

idempotency_records = Table(
    "idempotency_records",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("key", String(128), nullable=False),
    Column("request_hash", LargeBinary(32), nullable=False),
    Column("response", json_type, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("user_id", "key", name="uq_idempotency_owner_key"),
)

learning_events = Table(
    "learning_events",
    metadata,
    Column("event_id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("session_id", Uuid(as_uuid=True), nullable=False),
    Column("sequence", Integer, nullable=False),
    Column("event_type", String(128), nullable=False),
    Column("payload", json_type, nullable=False),
    Column("client_time", DateTime(timezone=True)),
    Column("server_time", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("session_id", "sequence", name="uq_learning_events_sequence"),
    CheckConstraint("sequence >= 1", name="learning_events_sequence_positive"),
    ForeignKeyConstraint(
        ["session_id", "user_id"],
        ["learning_sessions.id", "learning_sessions.user_id"],
        name="fk_learning_events_session_owner",
    ),
    Index("ix_learning_events_owner_session", "user_id", "session_id"),
)

knowledge_snippets = Table(
    "knowledge_snippets",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("node_id", String(128), nullable=False),
    Column("version", Integer, nullable=False),
    Column("status", String(24), nullable=False, server_default="draft"),
    Column("title", String(256), nullable=False),
    Column("body", Text, nullable=False),
    Column("reviewed_by", Uuid(as_uuid=True)),
    Column("reviewed_at", DateTime(timezone=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("node_id", "version", name="uq_knowledge_snippets_node_version"),
    CheckConstraint(
        "status IN ('draft','approved','retired')", name="knowledge_snippets_status_valid"
    ),
    Index("ix_knowledge_snippets_node_status", "node_id", "status"),
)

conversations = Table(
    "conversations",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("session_id", Uuid(as_uuid=True), nullable=False),
    Column("status", String(24), nullable=False, server_default="active"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("id", "user_id", name="uq_conversations_owner"),
    ForeignKeyConstraint(
        ["session_id", "user_id"],
        ["learning_sessions.id", "learning_sessions.user_id"],
        name="fk_conversations_session_owner",
    ),
    CheckConstraint("status IN ('active','closed')", name="conversations_status_valid"),
    Index("ix_conversations_owner_session", "user_id", "session_id"),
)

tutor_turns = Table(
    "tutor_turns",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("conversation_id", Uuid(as_uuid=True), nullable=False),
    Column("experiment_id", Uuid(as_uuid=True), ForeignKey("experiments.id"), nullable=False),
    Column("experiment_version", Integer, nullable=False),
    Column("frame_id", Uuid(as_uuid=True), nullable=False),
    Column("snapshot_anchor", json_type, nullable=False),
    Column("student_message", Text, nullable=False),
    Column("assistant_text", Text),
    Column("status", String(24), nullable=False, server_default="queued"),
    Column("generation_token", Uuid(as_uuid=True)),
    Column("generation_started_at", DateTime(timezone=True)),
    Column("provider", String(64), nullable=False, server_default="stub"),
    Column("based_on_turn_id", Uuid(as_uuid=True), ForeignKey("tutor_turns.id")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("completed_at", DateTime(timezone=True)),
    UniqueConstraint("id", "user_id", name="uq_tutor_turns_owner"),
    ForeignKeyConstraint(
        ["conversation_id", "user_id"],
        ["conversations.id", "conversations.user_id"],
        name="fk_tutor_turns_conversation_owner",
    ),
    CheckConstraint("experiment_version >= 1", name="tutor_turns_version_positive"),
    CheckConstraint(
        "status IN ('queued','processing','completed','stopped','failed')",
        name="tutor_turns_status_valid",
    ),
    CheckConstraint(
        "(status = 'processing' AND generation_token IS NOT NULL "
        "AND generation_started_at IS NOT NULL) OR "
        "(status <> 'processing' AND generation_token IS NULL "
        "AND generation_started_at IS NULL)",
        name="tutor_turns_generation_claim_valid",
    ),
    Index("ix_tutor_turns_owner_conversation", "user_id", "conversation_id", "created_at"),
)

tutor_stream_events = Table(
    "tutor_stream_events",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("turn_id", Uuid(as_uuid=True), ForeignKey("tutor_turns.id"), nullable=False),
    Column("sequence", Integer, nullable=False),
    Column("event", json_type, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("turn_id", "sequence", name="uq_tutor_stream_events_sequence"),
    CheckConstraint("sequence >= 1", name="tutor_stream_events_sequence_positive"),
    Index("ix_tutor_stream_events_turn_sequence", "turn_id", "sequence"),
)

teaching_actions = Table(
    "teaching_actions",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("turn_id", Uuid(as_uuid=True), nullable=False),
    Column("experiment_id", Uuid(as_uuid=True), ForeignKey("experiments.id"), nullable=False),
    Column("experiment_version", Integer, nullable=False),
    Column("action", json_type, nullable=False),
    Column("status", String(24), nullable=False, server_default="pending"),
    Column("decision_reason", String(64)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("decided_at", DateTime(timezone=True)),
    CheckConstraint(
        "status IN ('pending','confirmed','rejected','expired')",
        name="teaching_actions_status_valid",
    ),
    ForeignKeyConstraint(
        ["turn_id", "user_id"],
        ["tutor_turns.id", "tutor_turns.user_id"],
        name="fk_teaching_actions_turn_owner",
    ),
    Index("ix_teaching_actions_owner_turn", "user_id", "turn_id"),
)

research_consent_events = Table(
    "research_consent_events",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("sequence", Integer, nullable=False),
    Column("status", String(24), nullable=False),
    Column("text_version", String(64), nullable=False),
    Column("effective_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("status IN ('granted','withdrawn')", name="research_consent_status_valid"),
    UniqueConstraint("user_id", "sequence", name="uq_research_consent_user_sequence"),
    Index("ix_research_consent_user_time", "user_id", "effective_at"),
)

data_deletion_requests = Table(
    "data_deletion_requests",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("scope", String(64), nullable=False),
    Column("status", String(24), nullable=False, server_default="received"),
    Column("requested_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("resolved_at", DateTime(timezone=True)),
    CheckConstraint(
        "scope IN ('account_and_learning_data')", name="data_deletion_scope_valid"
    ),
    CheckConstraint(
        "status IN ('received','processing','fulfilled','rejected')",
        name="data_deletion_status_valid",
    ),
    Index("ix_data_deletion_user_time", "user_id", "requested_at"),
)

proactive_settings = Table(
    "proactive_settings",
    metadata,
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), primary_key=True),
    Column("enabled", Boolean, nullable=False, server_default="false"),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

observer_offsets = Table(
    "observer_offsets",
    metadata,
    Column("session_id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), nullable=False),
    Column("last_event_sequence", Integer, nullable=False, server_default="0"),
    Column("worker_id", String(64)),
    Column("lease_until", DateTime(timezone=True)),
    ForeignKeyConstraint(
        ["session_id", "user_id"],
        ["learning_sessions.id", "learning_sessions.user_id"],
        name="fk_observer_offsets_session_owner",
    ),
    CheckConstraint("last_event_sequence >= 0", name="observer_offsets_sequence_valid"),
)

intervention_candidates = Table(
    "intervention_candidates",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), nullable=False),
    Column("session_id", Uuid(as_uuid=True), nullable=False),
    Column("sequence", Integer, nullable=False),
    Column("rule_code", String(64), nullable=False),
    Column("rule_version", String(32), nullable=False),
    Column("score", Float, nullable=False),
    Column("evidence_event_ids", json_type, nullable=False),
    Column("experiment_id", Uuid(as_uuid=True), ForeignKey("experiments.id"), nullable=False),
    Column("experiment_version", Integer, nullable=False),
    Column("prompt", String(512), nullable=False),
    Column("status", String(24), nullable=False, server_default="pending"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("delivered_at", DateTime(timezone=True)),
    Column("responded_at", DateTime(timezone=True)),
    ForeignKeyConstraint(
        ["session_id", "user_id"],
        ["learning_sessions.id", "learning_sessions.user_id"],
        name="fk_interventions_session_owner",
    ),
    UniqueConstraint("session_id", "sequence", name="uq_interventions_session_sequence"),
    CheckConstraint("sequence >= 1", name="interventions_sequence_valid"),
    CheckConstraint("score >= 0 AND score <= 1", name="interventions_score_valid"),
    CheckConstraint(
        "status IN ('pending','delivered','accepted','dismissed','ignored','cancelled','expired')",
        name="interventions_status_valid",
    ),
    Index("ix_interventions_owner_session", "user_id", "session_id", "sequence"),
)

learning_evidence = Table(
    "learning_evidence",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("node_id", String(128), nullable=False),
    Column("category", String(24), nullable=False),
    Column("score", Float, nullable=False),
    Column("assisted", Boolean, nullable=False, server_default="false"),
    Column("source_kind", String(32), nullable=False),
    Column("source_id", Uuid(as_uuid=True), nullable=False),
    Column("source_version", String(64), nullable=False),
    Column("status", String(24), nullable=False, server_default="accepted"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("invalidated_at", DateTime(timezone=True)),
    Column("invalidation_reason", String(128)),
    UniqueConstraint(
        "user_id", "node_id", "category", "source_kind", "source_id",
        name="uq_learning_evidence_source",
    ),
    CheckConstraint("score >= 0 AND score <= 1", name="learning_evidence_score_valid"),
    CheckConstraint(
        "category IN ('prediction','explanation','operation','practice','transfer')",
        name="learning_evidence_category_valid",
    ),
    CheckConstraint(
        "source_kind IN ('program_check','approved_challenge')",
        name="learning_evidence_source_valid",
    ),
    CheckConstraint(
        "status IN ('accepted','invalidated')", name="learning_evidence_status_valid"
    ),
    Index("ix_learning_evidence_owner_node", "user_id", "node_id", "created_at"),
)

learning_assessment_attempts = Table(
    "learning_assessment_attempts",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("session_id", Uuid(as_uuid=True), nullable=False),
    Column("task_id", String(128), nullable=False),
    Column("task_version", String(64), nullable=False),
    Column("prediction", String(64), nullable=False),
    Column("prediction_source_id", Uuid(as_uuid=True), nullable=False),
    Column("explanation", String(64)),
    Column("explanation_source_id", Uuid(as_uuid=True), nullable=False),
    Column("experiment_id", Uuid(as_uuid=True), ForeignKey("experiments.id"), nullable=False),
    Column("experiment_version", Integer, nullable=False),
    Column("frame_id", Uuid(as_uuid=True), nullable=False),
    Column("result", json_type, nullable=False),
    Column("prediction_score", Float),
    Column("explanation_score", Float),
    Column("status", String(24), nullable=False, server_default="awaiting_explanation"),
    Column("idempotency_key", String(128), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("completed_at", DateTime(timezone=True)),
    ForeignKeyConstraint(
        ["session_id", "user_id"],
        ["learning_sessions.id", "learning_sessions.user_id"],
        name="fk_assessment_attempts_session_owner",
    ),
    UniqueConstraint("user_id", "idempotency_key", name="uq_assessment_attempts_owner_key"),
    CheckConstraint("experiment_version >= 1", name="assessment_attempts_version_positive"),
    CheckConstraint(
        "status IN ('awaiting_explanation','completed')",
        name="assessment_attempts_status_valid",
    ),
    CheckConstraint(
        "prediction_score IS NULL OR (prediction_score >= 0 AND prediction_score <= 1)",
        name="assessment_attempts_prediction_score_valid",
    ),
    CheckConstraint(
        "explanation_score IS NULL OR (explanation_score >= 0 AND explanation_score <= 1)",
        name="assessment_attempts_explanation_score_valid",
    ),
    Index("ix_assessment_attempts_owner_created", "user_id", "created_at"),
)

learner_states = Table(
    "learner_states",
    metadata,
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), primary_key=True),
    Column("node_id", String(128), primary_key=True),
    Column("mastery_lower", Float, nullable=False),
    Column("mastery_upper", Float, nullable=False),
    Column("rules_version", String(32), nullable=False),
    Column("evidence_ids", json_type, nullable=False),
    Column("reason", String(128), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    CheckConstraint(
        "mastery_lower >= 0 AND mastery_lower <= mastery_upper AND mastery_upper <= 1",
        name="learner_states_interval_valid",
    ),
)

mastery_records = Table(
    "mastery_records",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("node_id", String(128), nullable=False),
    Column("before_lower", Float),
    Column("before_upper", Float),
    Column("after_lower", Float),
    Column("after_upper", Float),
    Column("evidence_ids", json_type, nullable=False),
    Column("reason", String(128), nullable=False),
    Column("rules_version", String(32), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("id", "user_id", "node_id", name="uq_mastery_records_owner_node"),
    Index("ix_mastery_records_owner_node", "user_id", "node_id", "created_at"),
)

review_schedules = Table(
    "review_schedules",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("user_id", Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("node_id", String(128), nullable=False),
    Column("mastery_record_id", Uuid(as_uuid=True), nullable=False),
    Column("due_at", DateTime(timezone=True), nullable=False),
    Column("reason", String(32), nullable=False),
    Column("status", String(24), nullable=False, server_default="pending"),
    Column("created_at", DateTime(timezone=True), nullable=False),
    CheckConstraint(
        "reason IN ('review_foundations','reinforce','maintain')",
        name="review_schedules_reason_valid",
    ),
    CheckConstraint(
        "status IN ('pending','completed','cancelled')",
        name="review_schedules_status_valid",
    ),
    ForeignKeyConstraint(
        ["mastery_record_id", "user_id", "node_id"],
        ["mastery_records.id", "mastery_records.user_id", "mastery_records.node_id"],
        name="fk_review_schedules_mastery_owner_node",
    ),
    Index("ix_review_schedules_owner_due", "user_id", "status", "due_at", "id"),
)

content_releases = Table(
    "content_releases", metadata,
    Column("id", String(96), primary_key=True),
    Column("digest", String(64), nullable=False),
    Column("manifest", json_type, nullable=False),
    Column("status", String(24), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("status IN ('approved','synthetic','retired')", name="content_status_valid"),
)
content_release_audit = Table(
    "content_release_audit", metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("release_id", String(96), ForeignKey("content_releases.id"), nullable=False),
    Column("operation", String(24), nullable=False),
    Column("actor", String(128), nullable=False),
    Column("reason", String(512), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)
challenge_attempts = Table(
    "challenge_attempts", metadata,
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
    CheckConstraint("status IN ('predicted','running','completed','abandoned')",
                    name="challenge_status_valid"),
    Index("ix_challenge_owner_session", "user_id", "session_id", "status"),
)
provider_budgets = Table(
    "provider_budgets", metadata,
    Column("id", String(96), primary_key=True),
    Column("call_limit", Integer, nullable=False),
    Column("token_limit", Integer, nullable=False),
    Column("calls_reserved", Integer, nullable=False, server_default="0"),
    Column("tokens_reserved", Integer, nullable=False, server_default="0"),
    CheckConstraint("calls_reserved >= 0 AND calls_reserved <= call_limit",
                    name="budget_calls_valid"),
    CheckConstraint("tokens_reserved >= 0 AND tokens_reserved <= token_limit",
                    name="budget_tokens_valid"),
)
provider_call_audit = Table(
    "provider_call_audit", metadata,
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
    "deletion_receipts", metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("request_id", Uuid(as_uuid=True), nullable=False, unique=True),
    Column("subject_digest", String(64), nullable=False),
    Column("policy_version", String(64), nullable=False),
    Column("proof", json_type, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)
research_exports = Table(
    "research_exports", metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("file_digest", String(64), nullable=False),
    Column("subject_digests", json_type, nullable=False),
    Column("status", String(24), nullable=False, server_default="active"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("invalidated_at", DateTime(timezone=True)),
    CheckConstraint("status IN ('active','invalidated')", name="export_status_valid"),
)
rate_limit_buckets = Table(
    "rate_limit_buckets", metadata,
    Column("id", String(96), primary_key=True),
    Column("window_start", BigInteger, nullable=False),
    Column("count", Integer, nullable=False),
)
