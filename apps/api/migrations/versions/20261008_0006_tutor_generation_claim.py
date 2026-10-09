"""Keep external Tutor calls outside the turn transaction.

Revision ID: 20261008_0006
Revises: 20261004_0005
"""

import sqlalchemy as sa
from alembic import op

revision = "20261008_0006"
down_revision = "20261004_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("tutor_turns") as batch_op:
        batch_op.add_column(sa.Column("generation_token", sa.Uuid(), nullable=True))
        batch_op.add_column(
            sa.Column("generation_started_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.drop_constraint("tutor_turns_status_valid", type_="check")
        batch_op.create_check_constraint(
            "tutor_turns_status_valid",
            "status IN ('queued','processing','completed','stopped','failed')",
        )
        batch_op.create_check_constraint(
            "tutor_turns_generation_claim_valid",
            "(status = 'processing' AND generation_token IS NOT NULL "
            "AND generation_started_at IS NOT NULL) OR "
            "(status <> 'processing' AND generation_token IS NULL "
            "AND generation_started_at IS NULL)",
        )


def downgrade() -> None:
    # Run only after Tutor traffic is quiesced. The old schema cannot represent a claim.
    op.execute(sa.text(
        "UPDATE tutor_turns SET status = 'failed', generation_token = NULL, "
        "generation_started_at = NULL WHERE status = 'processing'"
    ))
    with op.batch_alter_table("tutor_turns") as batch_op:
        batch_op.drop_constraint("tutor_turns_generation_claim_valid", type_="check")
        batch_op.drop_constraint("tutor_turns_status_valid", type_="check")
        batch_op.create_check_constraint(
            "tutor_turns_status_valid", "status IN ('queued','completed','stopped','failed')"
        )
        batch_op.drop_column("generation_started_at")
        batch_op.drop_column("generation_token")
