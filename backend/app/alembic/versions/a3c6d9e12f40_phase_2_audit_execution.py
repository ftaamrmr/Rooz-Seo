"""Persist audit execution leases, pages, and findings.

Revision ID: a3c6d9e12f40
Revises: 72d4b8c1a6ef
Create Date: 2026-12-20 15:40:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a3c6d9e12f40"
down_revision = "72d4b8c1a6ef"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "auditreservation", sa.Column("approved_domain", sa.String(length=253))
    )
    op.add_column(
        "auditreservation",
        sa.Column("execution_requested_at", sa.DateTime(timezone=True)),
    )
    op.add_column(
        "auditreservation",
        sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
    )
    op.add_column(
        "auditreservation",
        sa.Column("lease_token", postgresql.UUID(as_uuid=True)),
    )
    op.add_column(
        "auditreservation",
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "auditreservation",
        sa.Column(
            "retryable_failure", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
    )
    op.add_column(
        "auditreservation", sa.Column("last_error_type", sa.String(length=200))
    )
    op.create_check_constraint(
        "ck_auditreservation_attempt_count", "auditreservation", "attempt_count >= 0"
    )
    op.alter_column("auditreservation", "attempt_count", server_default=None)
    op.alter_column("auditreservation", "retryable_failure", server_default=None)

    op.create_table(
        "auditpage",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "audit_reservation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("auditreservation.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("status_code", sa.Integer()),
        sa.Column("content_type", sa.String(length=200)),
        sa.Column("title", sa.String(length=1000)),
        sa.Column("meta_description", sa.String(length=2000)),
        sa.Column("h1_count", sa.Integer(), nullable=False),
        sa.Column("canonical_url", sa.String(length=2048)),
        sa.Column("robots_noindex", sa.Boolean(), nullable=False),
        sa.Column("response_bytes", sa.Integer(), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.Column("discovered_urls", sa.Text(), nullable=False),
        sa.Column("requested_urls", sa.Text(), nullable=False),
        sa.Column("error_type", sa.String(length=200)),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("h1_count >= 0", name="ck_auditpage_h1_count"),
        sa.CheckConstraint(
            "response_bytes >= 0", name="ck_auditpage_response_bytes"
        ),
        sa.CheckConstraint("request_count >= 0", name="ck_auditpage_request_count"),
        sa.UniqueConstraint(
            "audit_reservation_id", "url", name="uq_auditpage_reservation_url"
        ),
    )
    op.create_index(
        "ix_auditpage_reservation", "auditpage", ["audit_reservation_id"]
    )

    op.create_table(
        "auditfinding",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "audit_reservation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("auditreservation.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("evidence", sa.String(length=1000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "severity IN ('critical', 'warning', 'info')",
            name="ck_auditfinding_severity",
        ),
    )
    op.create_index(
        "ix_auditfinding_reservation", "auditfinding", ["audit_reservation_id"]
    )
    op.create_index("ix_auditfinding_code", "auditfinding", ["code"])


def downgrade() -> None:
    op.drop_index("ix_auditfinding_code", table_name="auditfinding")
    op.drop_index("ix_auditfinding_reservation", table_name="auditfinding")
    op.drop_table("auditfinding")
    op.drop_index("ix_auditpage_reservation", table_name="auditpage")
    op.drop_table("auditpage")
    op.drop_constraint(
        "ck_auditreservation_attempt_count", "auditreservation", type_="check"
    )
    op.drop_column("auditreservation", "attempt_count")
    op.drop_column("auditreservation", "last_error_type")
    op.drop_column("auditreservation", "retryable_failure")
    op.drop_column("auditreservation", "lease_token")
    op.drop_column("auditreservation", "lease_expires_at")
    op.drop_column("auditreservation", "execution_requested_at")
    op.drop_column("auditreservation", "approved_domain")
