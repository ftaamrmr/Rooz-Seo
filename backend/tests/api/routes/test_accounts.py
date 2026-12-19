import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from app import crud
from app.core.config import settings
from app.models import AccountMembership, UserUpdate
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

    account_response = client.get(
        f"{base_url}/accounts", headers=normal_user_token_headers
    )
    assert account_response.status_code == 200
    account = account_response.json()["data"][0]
    assert account["role"] == "owner"
    assert account["plan_id"] == "free"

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
        item
        for item in account_response.json()["data"]
        if item["name"] == "Plan limit"
    )
    for number in (2, 3):
        created = client.post(
            f"{base_url}/accounts/{account['id']}/stores",
            headers=normal_user_token_headers,
            json={
                "name": f"Store {number}",
                "domain": f"store-{number}.plan-limit.example",
                "platform": "salla",
            },
        )
        assert created.status_code == 201
    limit_response = client.post(
        f"{base_url}/accounts/{account['id']}/stores",
        headers=normal_user_token_headers,
        json={
            "name": "Fourth shop",
            "domain": "fourth.plan-limit.example",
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
