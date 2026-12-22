"""Record a narrow demo subscription observation without granting access.

Revision ID: f1a4c7e8029d
Revises: c8d3e5f7012a
"""
import sqlalchemy as sa
from alembic import op

revision = "f1a4c7e8029d"
down_revision = "c8d3e5f7012a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sallasubscriptionreceipt",
        sa.Column("merchant_id", sa.BigInteger(), primary_key=True),
        sa.Column("subscription_id", sa.BigInteger(), nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("provider_created_at", sa.String(19), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("store_type", sa.String(16), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("has_conflict", sa.Boolean(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("merchant_id > 0 AND subscription_id > 0 AND item_id > 0", name="ck_salla_receipt_ids"),
        sa.CheckConstraint(
            "event_type IN ('app.subscription.started', 'app.subscription.renewed', "
            "'app.subscription.canceled', 'app.subscription.expired')",
            name="ck_salla_receipt_event",
        ),
        sa.CheckConstraint("store_type IN ('demo', 'development')", name="ck_salla_receipt_store"),
        sa.CheckConstraint("period_end > period_start", name="ck_salla_receipt_period"),
    )


def downgrade() -> None:
    op.drop_table("sallasubscriptionreceipt")
