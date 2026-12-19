import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app import crud
from app.api.routes import accounts as accounts_routes
from app.core.config import settings
from app.models import Account, AccountMembership, User, UserUpdate
from tests.utils.user import create_random_user, user_authentication_headers
from tests.utils.utils import random_lower_string


def test_onboarding_and_tenant_isolation(
    client: TestClient,
    db: Session,
    normal_user_token_headers: dict[str, str],
) -> None:
    base_url = settings.API_V1_STR
    response = client.post(
        f"{base_url}/accounts/onboard",
        headers=normal_user_token_headers,
        json={
            "account_name": "Acme",
            "store_name": "Acme Store",
            "store_domain": "HTTPS://Shop.Acme.Example/",
            "platform": "salla",
        },
    )
    assert response.status_code == 201
    store = response.json()
    assert store["domain"] == "shop.acme.example"
    duplicate_domain = client.post(
        f"{base_url}/accounts/onboard",
        headers=normal_user_token_headers,
        json={
            "account_name": "Duplicate",
            "store_name": "Duplicate Store",
            "store_domain": "shop.acme.example",
            "platform": "salla",
        },
    )
    assert duplicate_domain.status_code == 409

    account_response = client.get(
        f"{base_url}/accounts", headers=normal_user_token_headers
    )
    assert account_response.status_code == 200
    account = account_response.json()["data"][0]
    assert account["role"] == "owner"
    assert account["plan_id"] == "free"
    owner_audit_logs = client.get(
        f"{base_url}/accounts/{account['id']}/audit-logs",
        headers=normal_user_token_headers,
    )
    assert owner_audit_logs.status_code == 200
    assert len(owner_audit_logs.json()) == 1

    other_user = create_random_user(db)
    password = random_lower_string()
    other_user = crud.update_user(
        session=db,
        db_user=other_user,
        user_in=UserUpdate(password=password),
    )
    other_headers = user_authentication_headers(
        client=client, email=other_user.email, password=password
    )
    stores_response = client.get(f"{base_url}/stores", headers=other_headers)
    assert stores_response.status_code == 200
    assert stores_response.json() == {"data": [], "count": 0}
    denied = client.get(
        f"{base_url}/accounts/{account['id']}/audit-logs", headers=other_headers
    )
    assert denied.status_code == 404
    denied = client.post(
        f"{base_url}/accounts/{account['id']}/stores",
        headers=other_headers,
        json={
            "name": "Other shop",
            "domain": "other.example",
            "platform": "salla",
        },
    )
    assert denied.status_code == 404


def test_store_limit_and_member_permission(
    client: TestClient,
    db: Session,
    normal_user_token_headers: dict[str, str],
) -> None:
    base_url = settings.API_V1_STR
    response = client.post(
        f"{base_url}/accounts/onboard",
        headers=normal_user_token_headers,
        json={
            "account_name": "Plan limit",
            "store_name": "First shop",
            "store_domain": "first.plan-limit.example",
            "platform": "salla",
        },
    )
    assert response.status_code == 201
    account_response = client.get(
        f"{base_url}/accounts", headers=normal_user_token_headers
    )
    account = next(
        item for item in account_response.json()["data"] if item["name"] == "Plan limit"
    )
    limit_response = client.post(
        f"{base_url}/accounts/{account['id']}/stores",
        headers=normal_user_token_headers,
        json={
            "name": "Second shop",
            "domain": "second.plan-limit.example",
            "platform": "salla",
        },
    )
    assert limit_response.status_code == 409

    member = create_random_user(db)
    db.add(
        AccountMembership(
            account_id=uuid.UUID(account["id"]),
            user_id=member.id,
            role="member",
        )
    )
    db.commit()
    password = random_lower_string()
    member = crud.update_user(
        session=db,
        db_user=member,
        user_in=UserUpdate(password=password),
    )
    member_headers = user_authentication_headers(
        client=client, email=member.email, password=password
    )
    member_accounts = client.get(f"{base_url}/accounts", headers=member_headers)
    assert member_accounts.status_code == 200
    assert member_accounts.json()["data"][0]["role"] == "member"
    denied = client.post(
        f"{base_url}/accounts/{account['id']}/stores",
        headers=member_headers,
        json={
            "name": "Member shop",
            "domain": "member.plan-limit.example",
            "platform": "salla",
        },
    )
    assert denied.status_code == 403


def test_concurrent_store_creation_respects_one_store_limit(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base_url = settings.API_V1_STR
    user = create_random_user(db)
    password = random_lower_string()
    user = crud.update_user(
        session=db,
        db_user=user,
        user_in=UserUpdate(password=password),
    )
    headers = user_authentication_headers(
        client=client, email=user.email, password=password
    )
    account = Account(name="Concurrent account")
    db.add(account)
    db.add(
        AccountMembership(
            account_id=account.id,
            user_id=user.id,
            role="owner",
        )
    )
    db.commit()
    account_id = account.id

    barrier = Barrier(2)

    original_require_membership = accounts_routes.require_membership

    def wait_after_membership(
        session: Session, current_user: User, account_id: uuid.UUID
    ) -> AccountMembership:
        membership = original_require_membership(session, current_user, account_id)
        barrier.wait(timeout=5)
        return membership

    monkeypatch.setattr(accounts_routes, "require_membership", wait_after_membership)

    def create_store(number: int):
        return client.post(
            f"{base_url}/accounts/{account_id}/stores",
            headers=headers,
            json={
                "name": f"Concurrent store {number}",
                "domain": f"concurrent-{number}.example",
                "platform": "salla",
            },
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(create_store, (1, 2)))

    assert sorted(response.status_code for response in responses) == [201, 409]


def test_platform_admin_routes_are_role_protected(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    superuser_token_headers: dict[str, str],
) -> None:
    endpoint = f"{settings.API_V1_STR}/admin/plans"
    assert client.get(endpoint, headers=normal_user_token_headers).status_code == 403
    admin_response = client.get(endpoint, headers=superuser_token_headers)
    assert admin_response.status_code == 200
    assert admin_response.json()[0]["id"] == "free"
    assert admin_response.json()[0]["max_stores"] == 1
