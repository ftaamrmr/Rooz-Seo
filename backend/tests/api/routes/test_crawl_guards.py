import hashlib
import hmac
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError
from sqlmodel import Session, col, func, select

from app import crud
from app.core.config import settings
from app.core.db import engine
from app.models import (
    Account,
    AccountMembership,
    AuditReservation,
    Store,
    SubscriptionPlan,
    UserUpdate,
)
from app.security.rate_limit import signup_rate_limiter
from tests.utils.user import create_random_user, user_authentication_headers
from tests.utils.utils import random_email, random_lower_string


def new_owner(client: TestClient, db: Session) -> tuple[uuid.UUID, dict[str, str]]:
    user = create_random_user(db)
    password = random_lower_string()
    user = crud.update_user(
        session=db, db_user=user, user_in=UserUpdate(password=password)
    )
    return user.id, user_authentication_headers(
        client=client, email=user.email, password=password
    )


def new_account(db: Session, owner_id: uuid.UUID) -> tuple[Account, Store]:
    plan = SubscriptionPlan(
        id=uuid.uuid4().hex,
        name="Guard test",
        max_stores=1,
        monthly_audits=2,
        max_audit_pages=4,
        max_concurrent_audits=1,
    )
    account = Account(name="Guard test", plan_id=plan.id)
    store = Store(account_id=account.id, name="Test", domain="shop.example.com")
    db.add(plan)
    db.flush()
    db.add(account)
    db.flush()
    db.add_all(
        [
            store,
            AccountMembership(account_id=account.id, user_id=owner_id, role="owner"),
        ]
    )
    db.commit()
    return account, store


def test_approval_and_audit_limits(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    superuser_token_headers: dict[str, str],
) -> None:
    owner_id, owner_headers = new_owner(client, db)
    outsider_id, outsider_headers = new_owner(client, db)
    account, store = new_account(db, owner_id)
    url = f"{settings.API_V1_STR}/accounts/{account.id}/audit-reservations"
    approval = f"{settings.API_V1_STR}/admin/stores/{store.id}/crawl-approval"
    body = {"store_id": str(store.id), "page_limit": 4}
    capability_url = (
        f"{settings.API_V1_STR}/accounts/{account.id}"
        f"/stores/{store.id}/audit-capabilities"
    )
    assert client.get(capability_url, headers=outsider_headers).status_code == 404
    capability = client.get(capability_url, headers=owner_headers)
    assert capability.status_code == 200
    assert capability.json() == {
        "dispatch_enabled": False,
        "can_request": False,
        "domain_approved": False,
        "is_owner": True,
        "max_pages": 4,
        "monthly_audits": 2,
    }

    assert client.post(url, headers=outsider_headers, json=body).status_code == 404
    assert client.post(url, headers=owner_headers, json=body).status_code == 503
    assert client.post(approval, headers=owner_headers).status_code == 403
    monkeypatch.setattr(settings, "AUDIT_RESERVATIONS_ENABLED", True)
    monkeypatch.setattr(settings, "AUDIT_MAX_CONCURRENT_GLOBAL", 10)
    assert client.post(url, headers=owner_headers, json=body).status_code == 403
    assert client.post(approval, headers=superuser_token_headers).status_code == 200
    assert (
        client.post(
            url, headers=owner_headers, json={**body, "page_limit": 5}
        ).status_code
        == 422
    )
    first = client.post(url, headers=owner_headers, json=body)
    assert first.status_code == 201
    results_url = f"{url}/{first.json()['id']}/results"
    assert client.get(url, headers=outsider_headers).status_code == 404
    assert client.get(results_url, headers=outsider_headers).status_code == 404
    other_account, other_store = new_account(db, outsider_id)
    other_results_url = (
        f"{settings.API_V1_STR}/accounts/{other_account.id}"
        f"/audit-reservations/{first.json()['id']}/results"
    )
    assert client.get(other_results_url, headers=outsider_headers).status_code == 404
    listed = client.get(url, headers=owner_headers)
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()] == [first.json()["id"]]
    assert first.json()["execution_requested_at"] is None
    assert (
        client.get(
            url, headers=owner_headers, params={"store_id": str(store.id)}
        ).json()
        == listed.json()
    )
    assert (
        client.get(
            url, headers=owner_headers, params={"store_id": str(other_store.id)}
        ).json()
        == []
    )
    assert (
        client.get(
            f"{settings.API_V1_STR}/accounts/{other_account.id}"
            f"/stores/{store.id}/audit-capabilities",
            headers=outsider_headers,
        ).status_code
        == 404
    )
    results = client.get(results_url, headers=owner_headers)
    assert results.status_code == 200
    assert results.json()["status"] == "reserved"
    assert results.json()["pages"] == []
    assert results.json()["findings"] == []
    assert first.json()["page_limit"] == 4
    assert client.post(url, headers=owner_headers, json=body).status_code == 409
    reservation = db.get(AuditReservation, uuid.UUID(first.json()["id"]))
    assert reservation is not None
    assert reservation.execution_requested_at is None
    reservation.status = "completed"
    db.add(reservation)
    db.commit()
    monkeypatch.setattr(settings, "AUDIT_CRAWLING_ENABLED", True)
    monkeypatch.setattr(settings, "AUDIT_DISPATCH_ENABLED", True)
    capability = client.get(capability_url, headers=owner_headers).json()
    assert capability["dispatch_enabled"] and capability["can_request"]
    assert capability["domain_approved"]
    second = client.post(url, headers=owner_headers, json=body)
    assert second.status_code == 201
    queued = db.get(AuditReservation, uuid.UUID(second.json()["id"]))
    assert queued is not None and queued.execution_requested_at is not None
    assert second.json()["execution_requested_at"] is not None
    cancel_url = f"{url}/{second.json()['id']}"
    assert client.delete(cancel_url, headers=outsider_headers).status_code == 404
    assert client.delete(cancel_url, headers=owner_headers).status_code == 200
    assert client.delete(cancel_url, headers=owner_headers).status_code == 409
    assert client.post(url, headers=owner_headers, json=body).status_code == 429
    assert client.delete(approval, headers=superuser_token_headers).status_code == 200
    assert client.post(url, headers=owner_headers, json=body).status_code == 403


def test_admin_plan_and_domain_controls(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    superuser_token_headers: dict[str, str],
) -> None:
    owner_id, headers = new_owner(client, db)
    member_id, member_headers = new_owner(client, db)
    account, store = new_account(db, owner_id)
    db.add(AccountMembership(account_id=account.id, user_id=member_id, role="member"))
    db.commit()
    monkeypatch.setattr(settings, "AUDIT_RESERVATIONS_ENABLED", True)
    plan_url = f"{settings.API_V1_STR}/admin/plans/{account.plan_id}"
    assert (
        client.patch(plan_url, headers=headers, json={"monthly_audits": 5}).status_code
        == 403
    )
    assert (
        client.patch(
            plan_url, headers=superuser_token_headers, json={"max_audit_pages": None}
        ).status_code
        == 422
    )
    assert (
        client.patch(
            plan_url, headers=superuser_token_headers, json={"max_audit_pages": 2}
        ).status_code
        == 200
    )
    approval = f"{settings.API_V1_STR}/admin/stores/{store.id}/crawl-approval"
    assert client.post(approval, headers=superuser_token_headers).status_code == 200
    url = f"{settings.API_V1_STR}/accounts/{account.id}/audit-reservations"
    body = {"store_id": str(store.id), "page_limit": 3}
    assert client.post(url, headers=member_headers, json=body).status_code == 403
    capability_url = (
        f"{settings.API_V1_STR}/accounts/{account.id}"
        f"/stores/{store.id}/audit-capabilities"
    )
    capability = client.get(capability_url, headers=member_headers)
    assert capability.status_code == 200
    assert not capability.json()["is_owner"]
    assert not capability.json()["can_request"]
    assert capability.json()["max_pages"] == 2
    assert client.post(url, headers=headers, json=body).status_code == 422
    db.refresh(store)
    store.domain = "different.example.com"
    db.add(store)
    db.commit()
    assert not client.get(capability_url, headers=headers).json()["domain_approved"]
    assert (
        client.post(url, headers=headers, json={**body, "page_limit": 1}).status_code
        == 403
    )


def test_concurrent_reservations_cannot_exceed_limit(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    superuser_token_headers: dict[str, str],
) -> None:
    owner_id, headers = new_owner(client, db)
    account, store = new_account(db, owner_id)
    monkeypatch.setattr(settings, "AUDIT_RESERVATIONS_ENABLED", True)
    monkeypatch.setattr(settings, "AUDIT_MAX_CONCURRENT_GLOBAL", 10)
    approval = f"{settings.API_V1_STR}/admin/stores/{store.id}/crawl-approval"
    assert client.post(approval, headers=superuser_token_headers).status_code == 200
    url = f"{settings.API_V1_STR}/accounts/{account.id}/audit-reservations"
    body = {"store_id": str(store.id), "page_limit": 1}
    barrier = Barrier(2)

    def request_reservation(_: int) -> int:
        barrier.wait(timeout=10)
        return client.post(url, headers=headers, json=body).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(request_reservation, range(2)))
    assert sorted(results) == [201, 409]
    with Session(engine) as session:
        reservation = session.exec(
            select(AuditReservation).where(AuditReservation.account_id == account.id)
        ).one()
        reservation.status = "completed"
        session.add(reservation)
        session.commit()


def test_stale_reservations_release_capacity_but_count_against_quota(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    superuser_token_headers: dict[str, str],
) -> None:
    owner_id, headers = new_owner(client, db)
    account, store = new_account(db, owner_id)
    monkeypatch.setattr(settings, "AUDIT_RESERVATIONS_ENABLED", True)
    monkeypatch.setattr(settings, "AUDIT_MAX_CONCURRENT_GLOBAL", 10)
    monkeypatch.setattr(settings, "AUDIT_RESERVATION_TTL_SECONDS", 60)
    approval = f"{settings.API_V1_STR}/admin/stores/{store.id}/crawl-approval"
    assert client.post(approval, headers=superuser_token_headers).status_code == 200
    url = f"{settings.API_V1_STR}/accounts/{account.id}/audit-reservations"
    body = {"store_id": str(store.id), "page_limit": 1}
    first = client.post(url, headers=headers, json=body)
    assert first.status_code == 201
    reservation = db.get(AuditReservation, uuid.UUID(first.json()["id"]))
    assert reservation is not None
    reservation.created_at = datetime.now(UTC) - timedelta(seconds=61)
    db.add(reservation)
    db.commit()
    second = client.post(url, headers=headers, json=body)
    assert second.status_code == 201
    db.refresh(reservation)
    assert reservation.status == "expired"
    assert (
        client.delete(f"{url}/{second.json()['id']}", headers=headers).status_code
        == 200
    )
    if reservation.created_at.month == datetime.now(UTC).month:
        assert client.post(url, headers=headers, json=body).status_code == 429


def test_global_concurrency_is_serialized_across_accounts(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    superuser_token_headers: dict[str, str],
) -> None:
    first_owner, first_headers = new_owner(client, db)
    second_owner, second_headers = new_owner(client, db)
    first_account, first_store = new_account(db, first_owner)
    second_account, second_store = new_account(db, second_owner)
    monkeypatch.setattr(settings, "AUDIT_RESERVATIONS_ENABLED", True)
    active = db.exec(
        select(func.count())
        .select_from(AuditReservation)
        .where(col(AuditReservation.status).in_(("reserved", "running")))
    ).one()
    monkeypatch.setattr(settings, "AUDIT_MAX_CONCURRENT_GLOBAL", active + 1)
    for store in (first_store, second_store):
        approval = f"{settings.API_V1_STR}/admin/stores/{store.id}/crawl-approval"
        assert client.post(approval, headers=superuser_token_headers).status_code == 200
    barrier = Barrier(2)

    def request(args: tuple[Account, Store, dict[str, str]]) -> tuple[int, str | None]:
        account, store, headers = args
        url = f"{settings.API_V1_STR}/accounts/{account.id}/audit-reservations"
        barrier.wait(timeout=10)
        response = client.post(
            url, headers=headers, json={"store_id": str(store.id), "page_limit": 1}
        )
        return response.status_code, response.json().get("id")

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                request,
                [
                    (first_account, first_store, first_headers),
                    (second_account, second_store, second_headers),
                ],
            )
        )
    assert sorted(result[0] for result in results) == [201, 409]
    for result, account, headers in zip(
        results,
        (first_account, second_account),
        (first_headers, second_headers),
        strict=True,
    ):
        if result[0] == 201:
            url = f"{settings.API_V1_STR}/accounts/{account.id}/audit-reservations/{result[1]}"
            assert client.delete(url, headers=headers).status_code == 200


def test_signup_rate_limit_fails_closed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = (
        "signup-rate:"
        + hmac.new(
            settings.SECRET_KEY.encode(), b"testclient", hashlib.sha256
        ).hexdigest()
    )
    signup_rate_limiter.delete(key)
    monkeypatch.setattr(settings, "SIGNUP_RATE_LIMIT", 1)
    body = {"email": random_email(), "password": random_lower_string()}
    assert (
        client.post(f"{settings.API_V1_STR}/users/signup", json=body).status_code == 200
    )
    blocked = client.post(f"{settings.API_V1_STR}/users/signup", json=body)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0
    signup_rate_limiter.delete(key)

    def unavailable(*_args: object, **_kwargs: object) -> None:
        raise ConnectionError("unavailable")

    monkeypatch.setattr(signup_rate_limiter, "eval", unavailable)
    assert (
        client.post(f"{settings.API_V1_STR}/users/signup", json=body).status_code == 503
    )


def test_onboarding_account_cap(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, headers = new_owner(client, db)
    monkeypatch.setattr(settings, "MAX_ACCOUNTS_PER_USER", 1)
    body = {
        "account_name": "Merchant",
        "store_name": "Store",
        "store_domain": "merchant.example.com",
        "platform": "salla",
    }
    url = f"{settings.API_V1_STR}/accounts/onboard"
    assert client.post(url, headers=headers, json=body).status_code == 201
    assert client.post(url, headers=headers, json=body).status_code == 409


def test_onboarding_account_cap_handles_concurrency(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, headers = new_owner(client, db)
    monkeypatch.setattr(settings, "MAX_ACCOUNTS_PER_USER", 1)
    url = f"{settings.API_V1_STR}/accounts/onboard"
    barrier = Barrier(2)

    def onboard(number: int) -> int:
        barrier.wait(timeout=10)
        return client.post(
            url,
            headers=headers,
            json={
                "account_name": f"Merchant {number}",
                "store_name": "Store",
                "store_domain": f"merchant-{number}.example.com",
                "platform": "salla",
            },
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(onboard, range(2)))
    assert sorted(results) == [201, 409]
