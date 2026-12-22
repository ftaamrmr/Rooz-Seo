import uuid
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from sqlmodel import Session

from app.core.config import settings
from app.models import (
    Account,
    AccountMembership,
    AuditReservation,
    Store,
    SubscriptionPlan,
)
from app.services import audit_execution
from app.services.audit_execution import AuditExecutionError, RetryableAuditError
from tests.utils.user import create_random_user


@pytest.fixture
def audit_reservation(db: Session) -> Generator[AuditReservation]:
    owner = create_random_user(db)
    plan = SubscriptionPlan(
        id=f"test-{uuid.uuid4().hex[:24]}",
        name="Execution test",
        max_stores=1,
        monthly_audits=5,
        max_audit_pages=5,
        max_concurrent_audits=1,
    )
    account = Account(name="Execution test", plan_id=plan.id)
    store = Store(
        account_id=account.id,
        name="Execution test",
        domain="shop.example.com",
        crawl_approved_at=datetime.now(UTC),
        crawl_approved_domain="shop.example.com",
    )
    reservation = AuditReservation(
        account_id=account.id,
        store_id=store.id,
        requested_by_user_id=owner.id,
        page_limit=3,
        status="reserved",
        approved_domain=store.domain,
        execution_requested_at=datetime.now(UTC),
    )
    db.add(plan)
    db.flush()
    db.add(account)
    db.flush()
    db.add(store)
    db.add(AccountMembership(account_id=account.id, user_id=owner.id, role="owner"))
    db.flush()
    db.add(reservation)
    db.commit()
    db.refresh(reservation)
    yield reservation
    db.delete(reservation)
    db.flush()
    db.delete(store)
    db.flush()
    db.delete(account)
    db.flush()
    db.delete(plan)
    db.delete(owner)
    db.commit()


def test_expired_lease_rejects_stale_worker_and_is_terminally_recovered(
    audit_reservation: AuditReservation,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", True)
    execution = audit_execution.acquire_audit_lease(audit_reservation.id)
    assert execution is not None
    db.refresh(audit_reservation)
    audit_reservation.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.add(audit_reservation)
    db.commit()

    with pytest.raises(AuditExecutionError, match="lease is no longer active"):
        audit_execution.refresh_audit_lease(execution)
    with pytest.raises(AuditExecutionError, match="lease is no longer active"):
        audit_execution.finish_audit(execution)
    with pytest.raises(AuditExecutionError, match="lease is no longer active"):
        audit_execution.finish_audit(execution, failed=True)

    assert audit_reservation.id not in audit_execution.recover_expired_audit_leases()
    db.refresh(audit_reservation)
    assert audit_reservation.status == "failed"
    assert audit_reservation.last_error_type == "LeaseExpired"
    with pytest.raises(AuditExecutionError, match="lease is no longer active"):
        audit_execution.finish_audit(execution)
    with pytest.raises(AuditExecutionError, match="lease is no longer active"):
        audit_execution.finish_audit(execution, failed=True)


def test_only_one_concurrent_worker_acquires_a_reservation(
    audit_reservation: AuditReservation,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", True)
    barrier = Barrier(2)

    def acquire() -> object:
        barrier.wait(timeout=10)
        return audit_execution.acquire_audit_lease(audit_reservation.id)

    with ThreadPoolExecutor(max_workers=2) as executor:
        attempts = list(executor.map(lambda _: acquire(), range(2)))

    assert sum(attempt is not None for attempt in attempts) == 1


def test_failed_audit_is_failed_under_lease_then_recovered(
    audit_reservation: AuditReservation,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", True)

    def fail_crawl(
        *_args: object, **_kwargs: object
    ) -> tuple[list[object], list[object]]:
        raise RetryableAuditError("controlled failure")

    monkeypatch.setattr(audit_execution, "crawl_site", fail_crawl)
    with pytest.raises(RetryableAuditError, match="controlled failure"):
        audit_execution.execute_audit(audit_reservation.id)

    db.refresh(audit_reservation)
    assert audit_reservation.status == "failed"
    audit_reservation.updated_at = datetime.now(UTC) - timedelta(
        seconds=settings.AUDIT_JOB_LEASE_SECONDS + 1
    )
    db.add(audit_reservation)
    db.commit()

    recovered_ids = audit_execution.recover_expired_audit_leases()
    assert audit_reservation.id in recovered_ids
    db.refresh(audit_reservation)
    assert audit_reservation.status == "reserved"


@pytest.mark.parametrize("failure", [RuntimeError, AuditExecutionError])
def test_terminal_failures_are_not_retried(
    audit_reservation: AuditReservation,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    failure: type[Exception],
) -> None:
    monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", True)

    def fail_crawl(*_args: object, **_kwargs: object) -> None:
        raise failure("terminal")

    monkeypatch.setattr(audit_execution, "crawl_site", fail_crawl)
    with pytest.raises(failure):
        audit_execution.execute_audit(audit_reservation.id)
    db.refresh(audit_reservation)
    assert audit_reservation.status == "failed"
    assert not audit_reservation.retryable_failure
    audit_reservation.updated_at = datetime.now(UTC) - timedelta(hours=1)
    db.add(audit_reservation)
    db.commit()
    assert audit_reservation.id not in audit_execution.recover_expired_audit_leases()
    db.refresh(audit_reservation)
    assert audit_reservation.status == "failed"


@pytest.mark.parametrize("rejection", ["approval", "quota", "attempts"])
def test_retry_revalidates_approval_quotas_and_attempts(
    audit_reservation: AuditReservation,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    rejection: str,
) -> None:
    monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", True)
    execution = audit_execution.acquire_audit_lease(audit_reservation.id)
    assert execution is not None
    audit_execution.finish_audit(
        execution, failed=True, failure=RetryableAuditError("temporary")
    )
    db.refresh(audit_reservation)
    audit_reservation.updated_at = datetime.now(UTC) - timedelta(hours=1)
    if rejection == "approval":
        store = db.get(Store, audit_reservation.store_id)
        assert store is not None
        store.crawl_approved_at = None
        db.add(store)
    elif rejection == "quota":
        account = db.get(Account, audit_reservation.account_id)
        assert account is not None
        plan = db.get(SubscriptionPlan, account.plan_id)
        assert plan is not None
        plan.monthly_audits = 0
        db.add(plan)
    else:
        audit_reservation.attempt_count = audit_execution.MAX_AUDIT_ATTEMPTS
    db.add(audit_reservation)
    db.commit()

    assert audit_reservation.id not in audit_execution.recover_expired_audit_leases()
    db.refresh(audit_reservation)
    assert audit_reservation.status == "failed"
    assert not audit_reservation.retryable_failure


def test_retry_uses_original_monthly_reservation(
    audit_reservation: AuditReservation,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", True)
    account = db.get(Account, audit_reservation.account_id)
    assert account is not None
    plan = db.get(SubscriptionPlan, account.plan_id)
    assert plan is not None
    plan.monthly_audits = 1
    db.add(plan)
    db.commit()

    first = audit_execution.acquire_audit_lease(audit_reservation.id)
    assert first is not None
    audit_execution.finish_audit(
        first, failed=True, failure=RetryableAuditError("temporary")
    )
    db.refresh(audit_reservation)
    audit_reservation.updated_at = datetime.now(UTC) - timedelta(hours=1)
    db.add(audit_reservation)
    db.commit()
    assert audit_reservation.id in audit_execution.recover_expired_audit_leases()
    assert audit_execution.acquire_audit_lease(audit_reservation.id) is not None


@pytest.mark.parametrize(
    ("reason", "expected"),
    [("disabled", "cancelled"), ("expired", "expired"), ("approval", "failed")],
)
def test_rejected_unleased_reservations_reach_terminal_state(
    audit_reservation: AuditReservation,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    reason: str,
    expected: str,
) -> None:
    monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", reason != "disabled")
    if reason == "expired":
        audit_reservation.created_at = datetime.now(UTC) - timedelta(
            seconds=settings.AUDIT_RESERVATION_TTL_SECONDS + 1
        )
    elif reason == "approval":
        store = db.get(Store, audit_reservation.store_id)
        assert store is not None
        store.crawl_approved_at = None
        db.add(store)
    db.add(audit_reservation)
    db.commit()
    assert audit_execution.acquire_audit_lease(audit_reservation.id) is None
    db.refresh(audit_reservation)
    assert audit_reservation.status == expected


def test_request_budget_survives_retry_before_page_persistence(
    audit_reservation: AuditReservation,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", True)
    first = audit_execution.acquire_audit_lease(audit_reservation.id)
    assert first is not None
    url = "https://shop.example.com/"
    audit_execution.charge_audit_request(first, url)
    audit_execution.finish_audit(
        first, failed=True, failure=RetryableAuditError("controlled failure")
    )
    db.refresh(audit_reservation)
    audit_reservation.updated_at = datetime.now(UTC) - timedelta(hours=1)
    db.add(audit_reservation)
    db.commit()

    assert audit_reservation.id in audit_execution.recover_expired_audit_leases()
    second = audit_execution.acquire_audit_lease(audit_reservation.id)
    assert second is not None
    assert audit_execution._resume_state(audit_reservation.id)[2] == 1
    with pytest.raises(AuditExecutionError, match="lease is no longer active"):
        audit_execution.charge_audit_request(first, url)
    audit_execution.charge_audit_request(second, url)
    audit_execution.charge_audit_request(second, url)
    with pytest.raises(AuditExecutionError, match="budget has been exhausted"):
        audit_execution.charge_audit_request(second, url)
    db.refresh(audit_reservation)
    assert audit_reservation.requests_consumed == 3


def test_missing_requester_cannot_acquire_lease(
    audit_reservation: AuditReservation,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", True)
    audit_reservation.requested_by_user_id = None
    db.add(audit_reservation)
    db.commit()
    assert audit_execution.acquire_audit_lease(audit_reservation.id) is None
    db.refresh(audit_reservation)
    assert audit_reservation.last_error_type == "RequesterForbidden"


def test_live_plan_reduction_blocks_next_request(
    audit_reservation: AuditReservation,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", True)
    execution = audit_execution.acquire_audit_lease(audit_reservation.id)
    assert execution is not None
    url = "https://shop.example.com/"
    audit_execution.charge_audit_request(execution, url)
    account = db.get(Account, audit_reservation.account_id)
    assert account is not None
    plan = db.get(SubscriptionPlan, account.plan_id)
    assert plan is not None
    plan.max_audit_pages = 1
    db.add(plan)
    db.commit()
    with pytest.raises(AuditExecutionError, match="budget has been exhausted"):
        audit_execution.charge_audit_request(execution, url)


def test_audit_persists_real_findings_with_mock_network(
    audit_reservation: AuditReservation,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sqlmodel import select

    from app.models import AuditFinding, AuditPage
    from app.services.audit_crawler import FetchedPage, SafeHTTPFetcher

    monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", True)
    url = "https://shop.example.com/"

    def fetch(_self: SafeHTTPFetcher, target: str, **kwargs: object) -> FetchedPage:
        request_guard = kwargs["request_guard"]
        connection_guard = kwargs["connection_guard"]
        assert callable(request_guard) and callable(connection_guard)
        request_guard(target)
        connection_guard(target)
        return FetchedPage(
            url=target,
            status_code=200,
            content_type="text/html",
            body=b"<title>Shop</title><h1>Shop</h1>",
            requests_used=1,
            request_urls=(target,),
        )

    monkeypatch.setattr(SafeHTTPFetcher, "fetch", fetch)
    audit_execution.execute_audit(audit_reservation.id)
    db.refresh(audit_reservation)
    assert audit_reservation.status == "completed"
    assert audit_reservation.requests_consumed == 1
    page = db.exec(
        select(AuditPage).where(AuditPage.audit_reservation_id == audit_reservation.id)
    ).one()
    assert page.url == url
    assert page.title == "Shop"
    assert page.h1_count == 1
    assert page.request_count == 1
    findings = db.exec(
        select(AuditFinding).where(
            AuditFinding.audit_reservation_id == audit_reservation.id
        )
    ).all()
    assert "meta_description_missing" in {finding.code for finding in findings}
    visited, _, used = audit_execution._resume_state(audit_reservation.id)
    assert visited == {url}
    assert used == 1
    # Duplicate Celery delivery cannot acquire a completed reservation.
    audit_execution.execute_audit(audit_reservation.id)
    db.refresh(audit_reservation)
    assert audit_reservation.requests_consumed == 1


def test_duplicate_result_does_not_replace_or_refund(
    audit_reservation: AuditReservation,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sqlmodel import select

    from app.models import AuditPage
    from app.services.audit_crawler import FetchedPage

    monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", True)
    execution = audit_execution.acquire_audit_lease(audit_reservation.id)
    assert execution is not None
    url = "https://shop.example.com/"
    page = FetchedPage(url, 200, "text/html", b"", 1, request_urls=(url,))
    with pytest.raises(AuditExecutionError, match="page budget"):
        audit_execution.persist_audit_page(execution, page, None, [], [])
    audit_execution.charge_audit_request(execution, url)
    audit_execution.persist_audit_page(execution, page, None, [], [])
    audit_execution.charge_audit_request(execution, url)
    audit_execution.persist_audit_page(execution, page, None, [], [])
    db.refresh(audit_reservation)
    assert audit_reservation.requests_consumed == 2
    rows = db.exec(
        select(AuditPage).where(AuditPage.audit_reservation_id == audit_reservation.id)
    ).all()
    assert len(rows) == 1
    assert rows[0].request_count == 1


@pytest.mark.parametrize("reason", ["approval", "owner", "disabled", "cross-domain"])
def test_live_worker_guards_recheck_eligibility(
    audit_reservation: AuditReservation,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    reason: str,
) -> None:
    monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", True)
    execution = audit_execution.acquire_audit_lease(audit_reservation.id)
    assert execution is not None
    url = "https://shop.example.com/"
    if reason == "approval":
        store = db.get(Store, audit_reservation.store_id)
        assert store is not None
        store.crawl_approved_at = None
        db.add(store)
    elif reason == "owner":
        db.refresh(audit_reservation)
        audit_reservation.requested_by_user_id = None
        db.add(audit_reservation)
    elif reason == "disabled":
        monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", False)
    else:
        url = "https://other.example.com/"
    db.commit()
    with pytest.raises(AuditExecutionError):
        audit_execution.charge_audit_request(execution, url)
    db.refresh(audit_reservation)
    assert audit_reservation.requests_consumed == 0


def test_pending_dispatch_uses_database_cooldown(
    audit_reservation: AuditReservation,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", True)
    assert audit_reservation.id not in audit_execution.recover_expired_audit_leases()
    audit_reservation.updated_at = datetime.now(UTC) - timedelta(seconds=31)
    db.add(audit_reservation)
    db.commit()
    assert audit_reservation.id in audit_execution.recover_expired_audit_leases()
    db.refresh(audit_reservation)
    assert audit_reservation.status == "reserved"
    assert audit_reservation.id not in audit_execution.recover_expired_audit_leases()
    # Simulate a broker failure with no worker acquisition.
    audit_reservation.updated_at = datetime.now(UTC) - timedelta(seconds=31)
    db.add(audit_reservation)
    db.commit()
    assert audit_reservation.id in audit_execution.recover_expired_audit_leases()
    assert audit_execution.acquire_audit_lease(audit_reservation.id) is not None
