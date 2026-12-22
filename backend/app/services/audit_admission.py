from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import update
from sqlmodel import Session, col, func, select

from app.core.config import audit_dispatch_enabled, settings
from app.models import (
    Account,
    AccountMembership,
    AuditReservation,
    Store,
    SubscriptionPlan,
)


def audit_page_cap(plan: SubscriptionPlan) -> int:
    return min(plan.max_audit_pages, settings.AUDIT_MAX_PAGES_PER_RUN)


def audit_month_bounds(now: datetime) -> tuple[datetime, datetime]:
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if month_start.month == 12:
        month_end = month_start.replace(year=month_start.year + 1, month=1)
    else:
        month_end = month_start.replace(month=month_start.month + 1)
    return month_start, month_end


def reserve_audit(
    session: Session,
    *,
    account_id: UUID,
    store_id: UUID,
    requested_by_user_id: UUID,
    page_limit: int,
) -> AuditReservation:
    if not settings.AUDIT_RESERVATIONS_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Audit reservations are disabled",
        )

    session.exec(select(func.pg_advisory_xact_lock(724810624)))
    now = datetime.now(UTC)
    cutoff = now - timedelta(seconds=settings.AUDIT_RESERVATION_TTL_SECONDS)
    session.exec(
        update(AuditReservation)
        .where(
            col(AuditReservation.status) == "reserved",
            col(AuditReservation.created_at) <= cutoff,
            col(AuditReservation.attempt_count) == 0,
        )
        .values(status="expired", updated_at=now, execution_requested_at=None)
    )
    account = session.exec(
        select(Account).where(Account.id == account_id).with_for_update()
    ).first()
    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Account not found"
        )

    membership = session.exec(
        select(AccountMembership).where(
            AccountMembership.account_id == account_id,
            AccountMembership.user_id == requested_by_user_id,
        )
    ).first()
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Account not found"
        )
    if membership.role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only account owners can reserve audits",
        )

    store = session.exec(
        select(Store).where(
            Store.id == store_id,
            Store.account_id == account_id,
        )
    ).first()
    if store is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Store not found"
        )
    if store.crawl_approved_at is None or store.crawl_approved_domain != store.domain:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This store has not been approved for crawling",
        )

    plan = session.exec(
        select(SubscriptionPlan)
        .where(SubscriptionPlan.id == account.plan_id)
        .with_for_update()
    ).first()
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Plan not found"
        )
    if plan.monthly_audits < 1:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Your plan does not include audits",
        )

    allowed_page_limit = audit_page_cap(plan)
    if page_limit < 1 or page_limit > allowed_page_limit:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Page limit must be between 1 and {allowed_page_limit}",
        )

    month_start, month_end = audit_month_bounds(now)

    monthly_count = session.exec(
        select(func.count())
        .select_from(AuditReservation)
        .where(
            AuditReservation.account_id == account_id,
            AuditReservation.created_at >= month_start,
            AuditReservation.created_at < month_end,
        )
    ).one()
    if monthly_count >= plan.monthly_audits:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Your plan has reached its monthly audit limit",
        )

    active_count = session.exec(
        select(func.count())
        .select_from(AuditReservation)
        .where(
            AuditReservation.account_id == account_id,
            col(AuditReservation.status).in_(("reserved", "running")),
        )
    ).one()
    concurrency_limit = min(
        plan.max_concurrent_audits,
        settings.AUDIT_MAX_CONCURRENT_PER_ACCOUNT,
    )
    if active_count >= concurrency_limit:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Your account has reached its concurrent audit limit",
        )

    global_active_count = session.exec(
        select(func.count())
        .select_from(AuditReservation)
        .where(col(AuditReservation.status).in_(("reserved", "running")))
    ).one()
    if global_active_count >= settings.AUDIT_MAX_CONCURRENT_GLOBAL:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The global concurrent audit limit has been reached",
        )

    reservation = AuditReservation(
        account_id=account_id,
        store_id=store_id,
        requested_by_user_id=requested_by_user_id,
        page_limit=page_limit,
        status="reserved",
        approved_domain=store.domain,
        execution_requested_at=now if audit_dispatch_enabled() else None,
        created_at=now,
        updated_at=now,
    )
    session.add(reservation)
    session.commit()
    session.refresh(reservation)
    return reservation
