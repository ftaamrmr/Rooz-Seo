"""Store encrypted pending Salla installations and revocation tombstones.

Revision ID: c5d7a9e1f203
Revises: b7e4c9a2d610
"""

import sqlalchemy as sa
from alembic import op

revision = "c5d7a9e1f203"
down_revision = "b7e4c9a2d610"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sallainstallation",
        sa.Column("merchant_id", sa.BigInteger(), primary_key=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("key_id", sa.String(length=32), nullable=True),
        sa.Column("ciphertext", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.BigInteger(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("merchant_id > 0", name="ck_salla_installation_merchant"),
        sa.CheckConstraint(
            "(status = 'pending' AND key_id IS NOT NULL AND ciphertext IS NOT NULL "
            "AND expires_at IS NOT NULL AND expires_at > 0) OR "
            "(status = 'revoked' AND key_id IS NULL AND ciphertext IS NULL "
            "AND expires_at IS NULL)",
            name="ck_salla_installation_state",
        ),
    )


def downgrade() -> None:
    op.drop_table("sallainstallation")
