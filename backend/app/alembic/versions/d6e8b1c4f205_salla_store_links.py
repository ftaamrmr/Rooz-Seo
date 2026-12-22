"""Add unique local store links and persistent demo link-attempt throttle.

Revision ID: d6e8b1c4f205
Revises: c5d7a9e1f203
"""

import sqlalchemy as sa
from alembic import op

revision = "d6e8b1c4f205"
down_revision = "c5d7a9e1f203"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "sallainstallation",
        sa.Column("last_link_attempt_epoch", sa.BigInteger(), nullable=True),
    )
    op.create_check_constraint(
        "ck_salla_installation_attempt",
        "sallainstallation",
        "last_link_attempt_epoch IS NULL OR last_link_attempt_epoch >= 0",
    )
    op.create_table(
        "sallastorelink",
        sa.Column(
            "merchant_id",
            sa.BigInteger(),
            sa.ForeignKey("sallainstallation.merchant_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "store_id", sa.Uuid(), sa.ForeignKey("store.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("verified_domain", sa.String(253), nullable=False),
        sa.Column(
            "linked_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("store_id", name="uq_salla_link_store"),
    )


def downgrade() -> None:
    op.drop_table("sallastorelink")
    op.drop_constraint(
        "ck_salla_installation_attempt", "sallainstallation", type_="check"
    )
    op.drop_column("sallainstallation", "last_link_attempt_epoch")
