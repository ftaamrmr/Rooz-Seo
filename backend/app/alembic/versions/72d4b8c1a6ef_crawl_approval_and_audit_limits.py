"""Add crawl approval and bounded audit reservations.

Revision ID: 72d4b8c1a6ef
Revises: 4b8c2f6a1d30
Create Date: 2026-12-20 07:45:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "72d4b8c1a6ef"
down_revision = "4b8c2f6a1d30"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "subscriptionplan",
        sa.Column("max_audit_pages", sa.Integer(), server_default="100", nullable=False),
    )
    op.add_column(
        "subscriptionplan",
        sa.Column(
            "max_concurrent_audits", sa.Integer(), server_default="1", nullable=False
        ),
    )
    op.create_check_constraint(
        "ck_subscriptionplan_max_audit_pages",
        "subscriptionplan",
        "max_audit_pages >= 1",
    )
    op.create_check_constraint(
        "ck_subscriptionplan_max_concurrent_audits",
        "subscriptionplan",
        "max_concurrent_audits >= 1",
    )
    op.alter_column("subscriptionplan", "max_audit_pages", server_default=None)
    op.alter_column("subscriptionplan", "max_concurrent_audits", server_default=None)

    op.add_column("store", sa.Column("crawl_approved_at", sa.DateTime(timezone=True)))
    op.add_column("store", sa.Column("crawl_approved_domain", sa.String(length=253)))
    op.add_column(
        "store",
        sa.Column(
            "crawl_approved_by_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.create_foreign_key(
        "fk_store_crawl_approved_by_user",
        "store",
        "user",
        ["crawl_approved_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "auditreservation",
        sa.Column(
            "id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False
        ),
        sa.Column(
            "account_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("account.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "store_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("store.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "requested_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("page_limit", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("page_limit >= 1", name="ck_auditreservation_page_limit"),
        sa.CheckConstraint(
            "status IN ('reserved', 'running', 'completed', 'failed', 'cancelled', 'expired')",
            name="ck_auditreservation_status",
        ),
    )
    op.create_index(
        "ix_auditreservation_account_created",
        "auditreservation",
        ["account_id", "created_at"],
    )
    op.create_index(
        "ix_auditreservation_account_status",
        "auditreservation",
        ["account_id", "status"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_auditreservation_account_status", table_name="auditreservation"
    )
    op.drop_index(
        "ix_auditreservation_account_created", table_name="auditreservation"
    )
    op.drop_table("auditreservation")
    op.drop_constraint("fk_store_crawl_approved_by_user", "store", type_="foreignkey")
    op.drop_column("store", "crawl_approved_by_user_id")
    op.drop_column("store", "crawl_approved_domain")
    op.drop_column("store", "crawl_approved_at")
    op.drop_constraint(
        "ck_subscriptionplan_max_concurrent_audits", "subscriptionplan", type_="check"
    )
    op.drop_constraint(
        "ck_subscriptionplan_max_audit_pages", "subscriptionplan", type_="check"
    )
    op.drop_column("subscriptionplan", "max_concurrent_audits")
    op.drop_column("subscriptionplan", "max_audit_pages")
