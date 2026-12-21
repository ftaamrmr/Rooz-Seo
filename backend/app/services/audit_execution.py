import json
import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlsplit

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.core.config import settings
from app.core.db import engine
from app.models import (
    Account,
    AccountMembership,
    AuditFinding,
    AuditPage,
    AuditReservation,
    Store,
    SubscriptionPlan,
    User,
    get_datetime_utc,
)
from app.services.audit_admission import audit_page_cap
from app.services.audit_crawler import (
    CrawlFinding,
    FetchedPage,
    ParsedPage,
    crawl_site,
)

MAX_AUDIT_ATTEMPTS = 3
logger = logging.getLogger(__name__)


class AuditExecutionError(RuntimeError):
    pass


class RetryableAuditError(RuntimeError):
    """Explicitly classified transient failure that may be retried."""


@dataclass(frozen=True)
class AuditExecution:
    reservation_id: uuid.UUID
    approved_domain: str
    page_limit: int
    lease_token: uuid.UUID


def _requester_is_owner(session: Session, reservation: AuditReservation) -> bool:
    if reservation.requested_by_user_id is None:
        return False
    membership = session.exec(
        select(AccountMembership)
        .join(User, col(User.id) == col(AccountMembership.user_id))
        .where(
            AccountMembership.account_id == reservation.account_id,
            AccountMembership.user_id == reservation.requested_by_user_id,
            AccountMembership.role == "owner",
            col(User.is_active).is_(True),
        )
    ).first()
    return membership is not None


def _approved_store(session: Session, reservation: AuditReservation) -> Store | None:
    store = session.exec(
        select(Store).where(
            Store.id == reservation.store_id,
            Store.account_id == reservation.account_id,
        )
    ).first()
    if (
        store is None
        or store.crawl_approved_at is None
        or store.crawl_approved_domain != store.domain
        or reservation.approved_domain is None
        or reservation.approved_domain != store.domain
    ):
        return None
    return store


def _within_execution_quotas(
    session: Session, reservation: AuditReservation, plan: SubscriptionPlan
) -> bool:
    if plan.monthly_audits < 1:
        return False
    month_start = reservation.created_at.replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )
    if month_start.month == 12:
        month_end = month_start.replace(year=month_start.year + 1, month=1)
    else:
        month_end = month_start.replace(month=month_start.month + 1)
    monthly_count = session.exec(
        select(func.count())
        .select_from(AuditReservation)
        .where(
            AuditReservation.account_id == reservation.account_id,
            AuditReservation.created_at >= month_start,
            AuditReservation.created_at < month_end,
        )
    ).one()
    if monthly_count > plan.monthly_audits:
        return False
    account_active = session.exec(
        select(func.count())
        .select_from(AuditReservation)
        .where(
            AuditReservation.account_id == reservation.account_id,
            col(AuditReservation.status).in_(("reserved", "running")),
        )
    ).one()
    global_active = session.exec(
        select(func.count())
        .select_from(AuditReservation)
        .where(col(AuditReservation.status).in_(("reserved", "running")))
    ).one()
    # A failed reservation is not active yet; a retry must reserve one slot.
    additional_slot = int(reservation.status not in ("reserved", "running"))
    return (
        account_active + additional_slot
        <= min(plan.max_concurrent_audits, settings.AUDIT_MAX_CONCURRENT_PER_ACCOUNT)
        and global_active + additional_slot <= settings.AUDIT_MAX_CONCURRENT_GLOBAL
    )


def _terminalize(
    session: Session, reservation: AuditReservation, status: str, reason: str
) -> None:
    reservation.status = status
    reservation.retryable_failure = False
    reservation.last_error_type = reason
    reservation.lease_expires_at = None
    reservation.lease_token = None
    reservation.execution_requested_at = None
    reservation.updated_at = get_datetime_utc()
    session.add(reservation)


def acquire_audit_lease(reservation_id: uuid.UUID) -> AuditExecution | None:
    with Session(engine) as session:
        session.exec(select(func.pg_advisory_xact_lock(724810624)))
        reservation = session.exec(
            select(AuditReservation)
            .where(AuditReservation.id == reservation_id)
            .with_for_update()
        ).first()
        if reservation is None or reservation.status != "reserved":
            return None
        if reservation.execution_requested_at is None:
            return None
        now = get_datetime_utc()
        if not settings.AUDIT_CRAWLING_ENABLED:
            _terminalize(session, reservation, "cancelled", "CrawlingDisabled")
            session.commit()
            return None
        if reservation.attempt_count == 0 and reservation.created_at <= now - timedelta(
            seconds=settings.AUDIT_RESERVATION_TTL_SECONDS
        ):
            _terminalize(session, reservation, "expired", "ReservationExpired")
            session.commit()
            return None

        account = session.exec(
            select(Account)
            .where(Account.id == reservation.account_id)
            .with_for_update()
        ).first()
        if not _requester_is_owner(session, reservation):
            _terminalize(session, reservation, "failed", "RequesterForbidden")
            session.commit()
            return None
        store = _approved_store(session, reservation)
        if store is None:
            _terminalize(session, reservation, "failed", "DomainApprovalInvalid")
            session.commit()
            return None

        plan = (
            session.exec(
                select(SubscriptionPlan)
                .where(SubscriptionPlan.id == account.plan_id)
                .with_for_update()
            ).first()
            if account
            else None
        )
        if plan is None:
            _terminalize(session, reservation, "failed", "PlanUnavailable")
            session.commit()
            return None

        page_limit = min(reservation.page_limit, audit_page_cap(plan))
        if (
            page_limit <= reservation.requests_consumed
            or reservation.attempt_count >= MAX_AUDIT_ATTEMPTS
            or not _within_execution_quotas(session, reservation, plan)
        ):
            _terminalize(session, reservation, "failed", "AuditLimitExceeded")
            session.commit()
            return None

        lease_token = uuid.uuid4()
        reservation.page_limit = page_limit
        reservation.status = "running"
        reservation.lease_token = lease_token
        reservation.lease_expires_at = now + timedelta(
            seconds=settings.AUDIT_JOB_LEASE_SECONDS
        )
        reservation.attempt_count += 1
        reservation.retryable_failure = False
        reservation.last_error_type = None
        reservation.updated_at = now
        session.add(reservation)
        session.commit()
        return AuditExecution(
            reservation_id=reservation.id,
            approved_domain=store.domain,
            page_limit=page_limit,
            lease_token=lease_token,
        )


def _assert_active_lease(
    session: Session, execution: AuditExecution, url: str | None = None
) -> tuple[AuditReservation, Store]:
    # Serialize audit lifecycle transitions with admission, cancellation and admin
    # controls; never hold this lock during DNS or socket I/O.
    session.exec(select(func.pg_advisory_xact_lock(724810624)))
    reservation = session.exec(
        select(AuditReservation)
        .where(AuditReservation.id == execution.reservation_id)
        .with_for_update()
    ).first()
    if (
        reservation is None
        or reservation.status != "running"
        or reservation.lease_token != execution.lease_token
        or reservation.lease_expires_at is None
        or reservation.lease_expires_at <= get_datetime_utc()
    ):
        raise AuditExecutionError("Audit execution lease is no longer active")
    if not _requester_is_owner(session, reservation):
        raise AuditExecutionError("Audit requester is no longer authorized")
    store = _approved_store(session, reservation)
    if store is None or store.domain != execution.approved_domain:
        raise AuditExecutionError("Domain approval is no longer valid")
    if url is not None:
        hostname = (urlsplit(url).hostname or "").rstrip(".").lower()
        if hostname != execution.approved_domain:
            raise AuditExecutionError("Requested host is outside the approved domain")
    if not settings.AUDIT_CRAWLING_ENABLED:
        raise AuditExecutionError("Crawling has been disabled")
    account = session.get(Account, reservation.account_id)
    plan = session.get(SubscriptionPlan, account.plan_id) if account else None
    if (
        plan is None
        or reservation.requests_consumed > min(
            reservation.page_limit, execution.page_limit, audit_page_cap(plan)
        )
        or not _within_execution_quotas(session, reservation, plan)
    ):
        raise AuditExecutionError("Audit limits are no longer valid")
    return reservation, store


def refresh_audit_lease(execution: AuditExecution, url: str | None = None) -> None:
    with Session(engine) as session:
        reservation, _ = _assert_active_lease(session, execution, url)
        now = get_datetime_utc()
        reservation.lease_expires_at = now + timedelta(
            seconds=settings.AUDIT_JOB_LEASE_SECONDS
        )
        reservation.updated_at = now
        session.add(reservation)
        session.commit()


def charge_audit_request(execution: AuditExecution, url: str) -> None:
    """Consume one attempt before I/O; retries never refund consumed slots."""
    with Session(engine) as session:
        reservation, _ = _assert_active_lease(session, execution, url)
        account = session.get(Account, reservation.account_id)
        plan = session.get(SubscriptionPlan, account.plan_id) if account else None
        if plan is None or reservation.requests_consumed >= min(
            reservation.page_limit, execution.page_limit, audit_page_cap(plan)
        ):
            raise AuditExecutionError("Audit request budget has been exhausted")
        reservation.requests_consumed += 1
        now = get_datetime_utc()
        reservation.lease_expires_at = now + timedelta(
            seconds=settings.AUDIT_JOB_LEASE_SECONDS
        )
        reservation.updated_at = now
        session.add(reservation)
        session.commit()


def _resume_state(reservation_id: uuid.UUID) -> tuple[set[str], list[str], int]:
    with Session(engine) as session:
        rows = session.exec(
            select(AuditPage).where(AuditPage.audit_reservation_id == reservation_id)
        ).all()
        reservation = session.get(AuditReservation, reservation_id)
        if reservation is None:
            raise AuditExecutionError("Audit reservation not found")
        requests_used = reservation.requests_consumed
    visited_urls: set[str] = set()
    initial_urls: list[str] = []
    for row in rows:
        visited_urls.add(row.url)
        visited_urls.update(json.loads(row.requested_urls or "[]"))
        initial_urls.extend(json.loads(row.discovered_urls or "[]"))
    return visited_urls, initial_urls, requests_used


def persist_audit_page(
    execution: AuditExecution,
    page: FetchedPage,
    parsed: ParsedPage | None,
    findings: list[CrawlFinding],
    discovered_urls: list[str],
) -> None:
    with Session(engine) as session:
        reservation, _ = _assert_active_lease(session, execution, page.url)
        existing = session.exec(
            select(AuditPage).where(
                AuditPage.audit_reservation_id == execution.reservation_id,
                AuditPage.url == page.url,
            )
        ).first()
        if existing is not None:
            # First persisted result wins. A repeated destination must not replace
            # earlier data or refund any request slots consumed by redirects.
            return
        page_count = session.exec(
            select(func.count())
            .select_from(AuditPage)
            .where(AuditPage.audit_reservation_id == execution.reservation_id)
        ).one()
        request_count = session.exec(
            select(func.coalesce(func.sum(AuditPage.request_count), 0)).where(
                AuditPage.audit_reservation_id == execution.reservation_id
            )
        ).one()
        if (
            page_count >= execution.page_limit
            or request_count + page.requests_used > reservation.requests_consumed
        ):
            raise AuditExecutionError("Audit page budget has been exhausted")

        audit_page = AuditPage(
            audit_reservation_id=execution.reservation_id,
            url=page.url[:2048],
            status_code=page.status_code,
            content_type=(page.content_type or "")[:200] or None,
            title=parsed.title[:1000] if parsed and parsed.title else None,
            meta_description=(
                parsed.meta_description[:2000]
                if parsed and parsed.meta_description
                else None
            ),
            h1_count=parsed.h1_count if parsed else 0,
            canonical_url=(
                parsed.canonical_url[:2048] if parsed and parsed.canonical_url else None
            ),
            robots_noindex=parsed.robots_noindex if parsed else False,
            response_bytes=len(page.body),
            request_count=page.requests_used,
            discovered_urls=json.dumps(discovered_urls),
            requested_urls=json.dumps(page.request_urls),
            error_type=page.error_type,
        )
        session.add(audit_page)
        for finding in findings:
            session.add(
                AuditFinding(
                    audit_reservation_id=execution.reservation_id,
                    url=finding.url[:2048],
                    code=finding.code[:80],
                    severity=finding.severity,
                    evidence=finding.evidence[:1000],
                )
            )
        reservation.lease_expires_at = get_datetime_utc() + timedelta(
            seconds=settings.AUDIT_JOB_LEASE_SECONDS
        )
        reservation.updated_at = get_datetime_utc()
        session.add(reservation)
        session.commit()


def finish_audit(
    execution: AuditExecution,
    *,
    failed: bool = False,
    failure: Exception | None = None,
) -> None:
    with Session(engine) as session:
        reservation, _ = _assert_active_lease(session, execution)
        reservation.status = "failed" if failed else "completed"
        reservation.retryable_failure = failed and isinstance(
            failure, RetryableAuditError
        )
        reservation.last_error_type = (
            type(failure).__name__[:200] if failed and failure else None
        )
        reservation.lease_expires_at = None
        reservation.lease_token = None
        reservation.updated_at = get_datetime_utc()
        session.add(reservation)
        session.commit()


def execute_audit(reservation_id: uuid.UUID) -> None:
    execution = acquire_audit_lease(reservation_id)
    if execution is None:
        return

    try:
        visited_urls, initial_urls, requests_used = _resume_state(reservation_id)
        crawl_site(
            execution.approved_domain,
            execution.page_limit,
            connection_guard=lambda url: refresh_audit_lease(execution, url),
            request_guard=lambda url: charge_audit_request(execution, url),
            initial_urls=initial_urls,
            visited_urls=visited_urls,
            requests_used=requests_used,
            on_page=lambda page, parsed, findings, discovered: persist_audit_page(
                execution, page, parsed, findings, discovered
            ),
        )
        finish_audit(execution)
    except Exception as exc:
        try:
            finish_audit(execution, failed=True, failure=exc)
        except AuditExecutionError:
            logger.warning("Audit failure could not be recorded under its lease")
        raise


def recover_expired_audit_leases() -> list[uuid.UUID]:
    now = get_datetime_utc()
    retry_cutoff = now - timedelta(seconds=settings.AUDIT_JOB_LEASE_SECONDS)
    recovered: list[uuid.UUID] = []
    with Session(engine) as session:
        session.exec(select(func.pg_advisory_xact_lock(724810624)))
        reservations = session.exec(
            select(AuditReservation)
            .where(
                col(AuditReservation.execution_requested_at).is_not(None),
                col(AuditReservation.status).in_(("reserved", "running", "failed")),
                (
                    (col(AuditReservation.status) == "running")
                    & (
                        (col(AuditReservation.lease_expires_at) <= now)
                        | col(AuditReservation.lease_expires_at).is_(None)
                    )
                )
                | (
                    (col(AuditReservation.status) == "reserved")
                    & (col(AuditReservation.updated_at) <= now - timedelta(seconds=30))
                )
                | (
                    (col(AuditReservation.status) == "failed")
                    & col(AuditReservation.retryable_failure).is_(True)
                    & (col(AuditReservation.updated_at) <= retry_cutoff)
                ),
            )
            .with_for_update(skip_locked=True)
        ).all()
        for reservation in reservations:
            if not settings.AUDIT_CRAWLING_ENABLED:
                _terminalize(session, reservation, "cancelled", "CrawlingDisabled")
                continue
            if (
                reservation.attempt_count == 0
                and reservation.created_at
                <= now - timedelta(seconds=settings.AUDIT_RESERVATION_TTL_SECONDS)
            ):
                _terminalize(session, reservation, "expired", "ReservationExpired")
                continue
            if reservation.status == "running":
                # An expired worker cannot attest that its failure was retryable.
                _terminalize(session, reservation, "failed", "LeaseExpired")
                continue
            account = session.exec(
                select(Account)
                .where(Account.id == reservation.account_id)
                .with_for_update()
            ).first()
            plan = (
                session.exec(
                    select(SubscriptionPlan)
                    .where(SubscriptionPlan.id == account.plan_id)
                    .with_for_update()
                ).first()
                if account
                else None
            )
            if not _requester_is_owner(session, reservation):
                _terminalize(session, reservation, "failed", "RequesterForbidden")
                continue
            if _approved_store(session, reservation) is None:
                _terminalize(session, reservation, "failed", "DomainApprovalInvalid")
                continue
            if plan is None:
                _terminalize(session, reservation, "failed", "PlanUnavailable")
                continue
            if (
                reservation.attempt_count >= MAX_AUDIT_ATTEMPTS
                or reservation.requests_consumed >= min(
                    reservation.page_limit, audit_page_cap(plan)
                )
                or not _within_execution_quotas(session, reservation, plan)
            ):
                _terminalize(session, reservation, "failed", "AuditLimitExceeded")
                continue
            reservation.status = "reserved"
            reservation.page_limit = min(reservation.page_limit, audit_page_cap(plan))
            reservation.lease_expires_at = None
            reservation.lease_token = None
            reservation.retryable_failure = False
            reservation.updated_at = now
            session.add(reservation)
            recovered.append(reservation.id)
        session.commit()
    return recovered
