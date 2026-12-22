"""Latest bounded Salla product evidence and demo attempt limits.

Revision ID: e7a1c2d4b609
Revises: d6e8b1c4f205
"""

import sqlalchemy as sa
from alembic import op

revision = "e7a1c2d4b609"
down_revision = "d6e8b1c4f205"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "sallainstallation",
        sa.Column("last_product_attempt_epoch", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "sallainstallation",
        sa.Column("product_attempt_day", sa.Integer(), nullable=True),
    )
    op.add_column(
        "sallainstallation",
        sa.Column(
            "product_daily_attempts", sa.Integer(), nullable=False, server_default="0"
        ),
    )
    op.alter_column("sallainstallation", "product_daily_attempts", server_default=None)
    op.create_check_constraint(
        "ck_salla_installation_product_quota",
        "sallainstallation",
        "(last_product_attempt_epoch IS NULL AND product_attempt_day IS NULL "
        "AND product_daily_attempts = 0) OR "
        "(last_product_attempt_epoch IS NOT NULL AND last_product_attempt_epoch >= 0 "
        "AND product_attempt_day IS NOT NULL AND product_attempt_day >= 0 "
        "AND product_daily_attempts BETWEEN 1 AND 5)",
    )
    op.create_table(
        "sallaproductsnapshot",
        sa.Column(
            "merchant_id",
            sa.BigInteger(),
            sa.ForeignKey("sallastorelink.merchant_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evidence_json", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("sallaproductsnapshot")
    op.drop_constraint(
        "ck_salla_installation_product_quota", "sallainstallation", type_="check"
    )
    op.drop_column("sallainstallation", "product_daily_attempts")
    op.drop_column("sallainstallation", "product_attempt_day")
    op.drop_column("sallainstallation", "last_product_attempt_epoch")
