"""Reserve durable demo AI draft attempts.

Revision ID: c8d3e5f7012a
Revises: e7a1c2d4b609
"""

import sqlalchemy as sa
from alembic import op

revision = "c8d3e5f7012a"
down_revision = "e7a1c2d4b609"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "sallainstallation", sa.Column("last_ai_attempt_epoch", sa.BigInteger())
    )
    op.add_column("sallainstallation", sa.Column("ai_attempt_day", sa.Integer()))
    op.add_column(
        "sallainstallation",
        sa.Column("ai_daily_attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_check_constraint(
        "ck_salla_installation_ai_quota",
        "sallainstallation",
        "(last_ai_attempt_epoch IS NULL AND ai_attempt_day IS NULL "
        "AND ai_daily_attempts = 0) OR "
        "(last_ai_attempt_epoch IS NOT NULL AND last_ai_attempt_epoch >= 0 "
        "AND ai_attempt_day IS NOT NULL AND ai_attempt_day >= 0 "
        "AND ai_daily_attempts BETWEEN 1 AND 5)",
    )
    op.alter_column("sallainstallation", "ai_daily_attempts", server_default=None)


def downgrade() -> None:
    op.drop_constraint(
        "ck_salla_installation_ai_quota", "sallainstallation", type_="check"
    )
    op.drop_column("sallainstallation", "ai_daily_attempts")
    op.drop_column("sallainstallation", "ai_attempt_day")
    op.drop_column("sallainstallation", "last_ai_attempt_epoch")
