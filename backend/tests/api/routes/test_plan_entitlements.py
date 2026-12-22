import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import crud
from app.core.config import settings
from app.models import (
    Account,
    AccountMembership,
    AuditLog,
    AuditReservation,
    Store,
    UserUpdate,
    get_datetime_utc,
)
from app.services.audit_admission import audit_month_bounds
from tests.utils.user import create_random_user, user_authentication_headers
from tests.utils.utils import random_lower_string


def test_audit_month_bounds() -> None:
    start, end = audit_month_bounds(datetime(2026, 12, 22, tzinfo=UTC))
    assert start == datetime(2026, 12, 1, tzinfo=UTC)
    assert end == datetime(2027, 1, 1, tzinfo=UTC)


def test_manual_plan_assignment_and_usage(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
) -> None:
    base = settings.API_V1_STR
    admin = superuser_token_headers
    user = create_random_user(db)
    password = random_lower_string()
    user = crud.update_user(
        session=db, db_user=user, user_in=UserUpdate(password=password)
    )
    owner = user_authentication_headers(
        client=client, email=user.email, password=password
    )
    account = Account(name="Entitlement pilot")
    db.add(account)
    db.flush()
    db.add(AccountMembership(account_id=account.id, user_id=user.id, role="owner"))
    store = Store(
        account_id=account.id,
        name="Pilot",
        domain=f"{uuid.uuid4().hex}.example",
        platform="salla",
    )
    db.add(store)
    db.commit()
    account_id = account.id
    store_id = store.id
    plan_id = f"pilot-{uuid.uuid4().hex[:16]}"
    plan = {
        "id": plan_id,
        "name": "Pilot",
        "max_stores": 2,
        "monthly_audits": 3,
        "max_audit_pages": 20,
        "max_concurrent_audits": 1,
    }
    plan_url = f"{base}/admin/plans"
    assign_url = f"{base}/admin/accounts/{account_id}/plan"
    usage_url = f"{base}/accounts/{account_id}/plan-usage"
    assign = {"plan_id": plan_id, "expected_plan_id": "free"}
    assert client.post(plan_url, headers=owner, json=plan).status_code == 403
    assert client.get(usage_url, headers=normal_user_token_headers).status_code == 404
    assert client.put(assign_url, headers=owner, json=assign).status_code == 403
    assert (
        client.post(
            plan_url, headers=admin, json={**plan, "monthly_audits": True}
        ).status_code
        == 422
    )
    assert client.post(plan_url, headers=admin, json=plan).status_code == 201
    assert client.post(plan_url, headers=admin, json=plan).status_code == 409
    initial = client.get(usage_url, headers=owner)
    assert initial.status_code == 200
    assert initial.json()["plan_id"] == "free"

    start, _ = audit_month_bounds(get_datetime_utc())
    prior = AuditReservation(
        account_id=account_id,
        store_id=store_id,
        status="failed",
        page_limit=1,
        created_at=start - timedelta(seconds=1),
    )
    current = AuditReservation(
        account_id=account_id, store_id=store_id, status="cancelled", page_limit=1
    )
    active = AuditReservation(
        account_id=account_id, store_id=store_id, status="reserved", page_limit=1
    )
    db.add_all([prior, current, active])
    db.commit()
    assert client.put(assign_url, headers=admin, json=assign).status_code == 409
    active.status = "failed"
    db.add(active)
    db.commit()
    response = client.put(assign_url, headers=admin, json=assign)
    assert response.status_code == 200
    assert response.json()["plan_id"] == plan_id
    assert client.put(assign_url, headers=admin, json=assign).status_code == 409
    same = {"plan_id": plan_id, "expected_plan_id": plan_id}
    assert client.put(assign_url, headers=admin, json=same).status_code == 200
    usage = client.get(usage_url, headers=owner).json()
    assert usage["stores_limit"] == 2
    assert usage["stores_used"] == 1
    assert usage["audits_used"] == 2
    assert usage["audits_remaining"] == 1
    assert usage["active_audits"] == 0
    logs = db.exec(
        select(AuditLog).where(
            AuditLog.account_id == account_id,
            AuditLog.action == "account.plan_assigned",
        )
    ).all()
    assert len(logs) == 1
    assert logs[0].resource_id == plan_id

    # Existing store creation enforces the newly assigned plan without
    # granting extra memberships or resetting the audit ledger.
    response = client.post(
        f"{base}/accounts/{account_id}/stores",
        headers=owner,
        json={
            "name": "Second",
            "domain": f"{uuid.uuid4().hex}.example",
            "platform": "salla",
        },
    )
    assert response.status_code == 201
    assert (
        client.put(
            assign_url,
            headers=admin,
            json={"plan_id": "free", "expected_plan_id": plan_id},
        ).status_code
        == 409
    )
