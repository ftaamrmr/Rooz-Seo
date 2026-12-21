"""Track request attempts before network I/O.

Revision ID: b7e4c9a2d610
Revises: a3c6d9e12f40
"""

import sqlalchemy as sa
from alembic import op

revision = "b7e4c9a2d610"
down_revision = "a3c6d9e12f40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "auditreservation",
        sa.Column("requests_consumed", sa.Integer(), server_default="0", nullable=False),
    )
    op.execute(
        """
        UPDATE auditreservation AS reservation
        SET requests_consumed = COALESCE((
            SELECT SUM(page.request_count)
            FROM auditpage AS page
            WHERE page.audit_reservation_id = reservation.id
        ), 0)
        """
    )
    # Existing attempts may contain unrecorded network requests. Never retry
    # such attempts under a new counter. Stop old workers before migrating.
    op.execute(
        """
        UPDATE auditreservation
        SET status = 'failed',
            requests_consumed = GREATEST(requests_consumed, page_limit),
            retryable_failure = false,
            last_error_type = 'LegacyRequestBudgetUnknown',
            execution_requested_at = NULL,
            lease_expires_at = NULL,
            lease_token = NULL,
            updated_at = now()
        WHERE attempt_count > 0
          AND (status IN ('reserved', 'running') OR
               (status = 'failed' AND retryable_failure))
        """
    )
    op.create_check_constraint(
        "ck_auditreservation_requests_consumed",
        "auditreservation",
        "requests_consumed >= 0",
    )
    op.alter_column("auditreservation", "requests_consumed", server_default=None)


def downgrade() -> None:
    op.drop_constraint(
        "ck_auditreservation_requests_consumed", "auditreservation", type_="check"
    )
    op.drop_column("auditreservation", "requests_consumed")
