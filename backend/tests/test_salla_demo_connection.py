import base64
import hmac
import json
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.api.deps import get_current_user, get_db
from app.api.routes.salla_demo import router
from app.core.config import settings
from app.models import (
    Account,
    AccountMembership,
    SallaInstallation,
    SallaProductSnapshot,
    SallaStoreLink,
    Store,
    SubscriptionPlan,
    User,
    get_datetime_utc,
)
from app.services.salla_identity import IdentityEndpoint, SallaIdentityError
from app.services.salla_links import SallaLinkError, SallaLinkRateLimit
from app.services.salla_sync import begin_sync, read_snapshot

SECRET = b"synthetic-demo-webhook-secret"
MERCHANT = 12345
DOMAIN = "demo.example.com"


@dataclass
class DemoFixture:
    client: TestClient
    session: Session
    account: uuid.UUID
    store: uuid.UUID
    owner: uuid.UUID
    member: uuid.UUID
    selected_user: list[uuid.UUID]

    @property
    def prefix(self) -> str:
        return f"/salla/demo/accounts/{self.account}/stores/{self.store}"

    def begin(self) -> None:
        begin_sync(
            self.session,
            account_id=self.account,
            store_id=self.store,
            user_id=self.owner,
            merchant_id=MERCHANT,
        )


@pytest.fixture
def demo(monkeypatch: pytest.MonkeyPatch) -> Iterator[DemoFixture]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        owner = User(email="owner@example.com", hashed_password="synthetic")
        member = User(email="member@example.com", hashed_password="synthetic")
        account = Account(name="Demo")
        store = Store(account_id=account.id, name="Demo", domain=DOMAIN)
        plan = SubscriptionPlan(id="free", name="Free", max_stores=1, monthly_audits=0)
        db.add_all([owner, member, account, plan, store])
        db.add_all(
            [
                AccountMembership(
                    account_id=account.id, user_id=owner.id, role="owner"
                ),
                AccountMembership(
                    account_id=account.id, user_id=member.id, role="member"
                ),
            ]
        )
        db.commit()
        owner_id, member_id, account_id, store_id = (
            owner.id,
            member.id,
            account.id,
            store.id,
        )
        selected_user = [owner_id]
        db.rollback()

        app = FastAPI()
        app.include_router(router)

        def local_db() -> Iterator[Session]:
            with Session(engine) as session:
                yield session

        def user() -> User:
            with Session(engine) as session:
                return session.get_one(User, selected_user[0])

        app.dependency_overrides[get_db] = local_db
        app.dependency_overrides[get_current_user] = user
        key = base64.urlsafe_b64encode(b"\x03" * 32).decode("ascii")
        for name, value in {
            "SALLA_DEMO_ENABLED": True,
            "SALLA_DEMO_LINK_ENABLED": True,
            "SALLA_DEMO_PRODUCT_SYNC_ENABLED": True,
            "SALLA_DEMO_MULTI_PAGE_ENABLED": False,
            "SALLA_DEMO_EGRESS_VERIFIED": True,
            "SALLA_DEMO_ACCOUNT_ID": account_id,
            "SALLA_DEMO_APP_ID": 765,
            "SALLA_DEMO_MERCHANT_ID": MERCHANT,
            "SALLA_WEBHOOK_SECRET": SecretStr(SECRET.decode()),
            "SALLA_VAULT_KEYS": SecretStr(json.dumps({"test": key})),
            "SALLA_VAULT_ACTIVE_KEY_ID": "test",
        }.items():
            monkeypatch.setattr(settings, name, value)
        with TestClient(app) as client:
            yield DemoFixture(
                client, db, account_id, store_id, owner_id, member_id, selected_user
            )
    engine.dispose()


def authorize(demo: DemoFixture, *, uninstall: bool = False) -> None:
    raw = json.dumps(
        {"event": "app.uninstalled", "merchant": MERCHANT}
        if uninstall
        else {
            "event": "app.store.authorize",
            "merchant": MERCHANT,
            "data": {
                "access_token": "synthetic-access",
                "refresh_token": "synthetic-refresh",
                "expires": int(get_datetime_utc().timestamp()) + 86400 * 3,
                "scope": "products.read offline_access",
                "token_type": "bearer",
            },
        },
    ).encode()
    response = demo.client.post(
        "/salla/demo/webhook",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Salla-Security-Strategy": "Signature",
            "X-Salla-Signature": hmac.digest(SECRET, raw, "sha256").hex(),
        },
    )
    assert response.status_code == 204


def fake_identity(
    _self: object, endpoint: IdentityEndpoint, token: str, *, app_id: int | None = None
) -> bytes:
    if endpoint == "introspect":
        assert token == "synthetic-embedded" and app_id == 765
        data: dict[str, object] = {
            "merchant_id": MERCHANT,
            "user_id": 42,
            "exp": (get_datetime_utc() + timedelta(minutes=5)).isoformat(),
        }
    else:
        assert token == "synthetic-access" and app_id is None
        data = {
            "merchant": {"id": MERCHANT, "domain": DOMAIN, "status": "active"},
            "email": "discard@example.com",
        }
    return json.dumps({"status": 200, "success": True, "data": data}).encode()


def fake_products(_self: object, token: str) -> bytes:
    assert token == "synthetic-access"
    return json.dumps(
        {
            "status": 200,
            "success": True,
            "data": [
                {
                    "id": 555,
                    "name": "<b>عود فاخر</b>",
                    "description": "",
                    "metadata": {"title": "", "description": "وصف"},
                    "images": [],
                    "price": 999,
                    "cost_price": 123,
                }
            ],
            "pagination": {
                "count": 1,
                "total": 30,
                "perPage": 20,
                "currentPage": 1,
                "totalPages": 2,
            },
            "links": {"next": "http://untrusted.example.com"},
        }
    ).encode()


@pytest.fixture
def linked(demo: DemoFixture, monkeypatch: pytest.MonkeyPatch) -> DemoFixture:
    monkeypatch.setattr(
        "app.services.salla_remote.DeadlineIdentityTransport.request", fake_identity
    )
    monkeypatch.setattr(
        "app.services.salla_remote.DeadlineProductTransport.first_page", fake_products
    )
    authorize(demo)
    response = demo.client.post(
        demo.prefix + "/link", json={"embedded_token": "synthetic-embedded"}
    )
    assert response.status_code == 204, response.text
    return demo


def test_disabled_wrong_account_member_and_bad_token(
    demo: DemoFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    authorize(demo)
    monkeypatch.setattr(settings, "SALLA_DEMO_EGRESS_VERIFIED", False)
    assert (
        demo.client.post(
            demo.prefix + "/link", json={"embedded_token": "synthetic-embedded"}
        ).status_code
        == 404
    )
    monkeypatch.setattr(settings, "SALLA_DEMO_EGRESS_VERIFIED", True)
    assert (
        demo.client.post(
            f"/salla/demo/accounts/{uuid.uuid4()}/stores/{demo.store}/link",
            json={"embedded_token": "synthetic-embedded"},
        ).status_code
        == 404
    )
    demo.selected_user[0] = demo.member
    assert (
        demo.client.post(
            demo.prefix + "/link", json={"embedded_token": "synthetic-embedded"}
        ).status_code
        == 404
    )
    demo.selected_user[0] = demo.owner
    response = demo.client.post(
        demo.prefix + "/link", json={"embedded_token": "secret\nvalue"}
    )
    assert response.status_code == 400 and "secret" not in response.text
    assert demo.session.get(SallaStoreLink, MERCHANT) is None


def test_link_and_sync_returns_only_current_sample(linked: DemoFixture) -> None:
    client, prefix = linked.client, linked.prefix
    assert client.get(prefix + "/products").json() == {
        "page_limit": 1,
        "ai_draft_enabled": False,
        "last_attempt_at": None,
        "last_success_at": None,
        "evidence": None,
    }
    response = client.post(prefix + "/products/sync")
    assert response.status_code == 200, response.text
    body = response.json()
    evidence = body["evidence"]
    assert evidence["scope"] == "first_page"
    assert (
        evidence["inspected_products"] == 1
        and evidence["reported_total_products"] == 30
    )
    assert evidence["product_names"] == [{"product_id": "555", "name": "عود فاخر"}]
    assert {finding["code"] for finding in evidence["findings"]} == {
        "missing_description",
        "missing_seo_title",
    }
    assert "cost_price" not in response.text and "synthetic" not in response.text
    assert body["last_attempt_at"] and body["last_success_at"]
    assert client.get(prefix + "/products").json() == body
    assert client.post(prefix + "/products/sync").status_code == 429
    store = linked.session.get_one(Store, linked.store)
    assert store.crawl_approved_at is None
    linked.selected_user[0] = linked.member
    assert client.get(prefix + "/products").status_code == 404
    assert client.post(prefix + "/products/sync").status_code == 404


def test_revocation_purges_snapshot_and_blocks_later_sync(linked: DemoFixture) -> None:
    client, prefix = linked.client, linked.prefix
    assert client.post(prefix + "/products/sync").status_code == 200
    authorize(linked, uninstall=True)
    assert client.get(prefix + "/products").status_code == 409
    assert client.post(prefix + "/products/sync").status_code == 409
    assert linked.session.get(SallaProductSnapshot, MERCHANT) is None
    row = linked.session.get_one(SallaInstallation, MERCHANT)
    assert row.ciphertext is None and row.product_daily_attempts == 1


def test_revoked_during_provider_fetch_cannot_publish(
    linked: DemoFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    def product_fetch(self: object, token: str) -> bytes:
        authorize(linked, uninstall=True)
        return fake_products(self, token)

    monkeypatch.setattr(
        "app.services.salla_remote.DeadlineProductTransport.first_page", product_fetch
    )
    assert linked.client.post(linked.prefix + "/products/sync").status_code == 409
    assert linked.session.get(SallaProductSnapshot, MERCHANT) is None


def test_failed_refresh_preserves_last_report(
    linked: DemoFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert linked.client.post(linked.prefix + "/products/sync").status_code == 200
    old = linked.client.get(linked.prefix + "/products").json()
    future = get_datetime_utc() + timedelta(seconds=121)
    monkeypatch.setattr("app.services.salla_sync.get_datetime_utc", lambda: future)

    def fail(_self: object, _token: str) -> bytes:
        raise SallaIdentityError("Provider request failed")

    monkeypatch.setattr(
        "app.services.salla_remote.DeadlineProductTransport.first_page", fail
    )
    assert linked.client.post(linked.prefix + "/products/sync").status_code == 503
    new = linked.client.get(linked.prefix + "/products").json()
    assert new["last_attempt_at"] != old["last_attempt_at"]
    assert new["last_success_at"] == old["last_success_at"]
    assert new["evidence"] == old["evidence"]


def test_daily_quota_and_store_role_changes(
    linked: DemoFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = get_datetime_utc().replace(hour=10, minute=0, second=0, microsecond=0)
    for i in range(5):
        current = now + timedelta(seconds=i * 121)
        monkeypatch.setattr(
            "app.services.salla_sync.get_datetime_utc", lambda current=current: current
        )
        linked.begin()
    monkeypatch.setattr(
        "app.services.salla_sync.get_datetime_utc", lambda: now + timedelta(minutes=20)
    )
    with pytest.raises(SallaLinkRateLimit):
        linked.begin()
    linked.session.rollback()
    row = linked.session.get_one(SallaInstallation, MERCHANT)
    assert row.product_daily_attempts == 5
    monkeypatch.setattr(
        "app.services.salla_sync.get_datetime_utc", lambda: now + timedelta(days=1)
    )
    linked.begin()
    linked.session.refresh(row)
    assert row.product_daily_attempts == 1
    membership = linked.session.exec(
        select(AccountMembership).where(AccountMembership.user_id == linked.owner)
    ).one()
    membership.role = "member"
    linked.session.add(membership)
    linked.session.commit()
    with pytest.raises(SallaLinkError):
        read_snapshot(
            linked.session,
            account_id=linked.account,
            store_id=linked.store,
            user_id=linked.owner,
            merchant_id=MERCHANT,
        )


def expanded_page(number: int) -> bytes:
    count = 20 if number == 1 else 1
    products = [
        {
            "id": product_id,
            "name": f"Product {product_id}",
            "description": "description",
            "metadata": {
                "title": "shared" if product_id in (1, 21) else str(product_id),
                "description": "description",
            },
            "images": [],
        }
        for product_id in range((number - 1) * 20 + 1, (number - 1) * 20 + 1 + count)
    ]
    return json.dumps(
        {
            "status": 200,
            "success": True,
            "data": products,
            "pagination": {
                "count": count,
                "total": 21,
                "perPage": 20,
                "currentPage": number,
                "totalPages": 2,
            },
        }
    ).encode()


def test_expanded_sync_is_explicit_and_persisted(
    linked: DemoFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "SALLA_DEMO_MULTI_PAGE_ENABLED", True)
    called: list[int] = []

    def fetch(_self: object, token: str, number: int = 1) -> bytes:
        assert token == "synthetic-access"
        called.append(number)
        return expanded_page(number)

    monkeypatch.setattr(
        "app.services.salla_remote.DeadlineProductTransport.first_page", fetch
    )
    monkeypatch.setattr(
        "app.services.salla_remote.DeadlineProductTransport.page", fetch
    )
    response = linked.client.post(linked.prefix + "/products/sync")
    assert response.status_code == 200, response.text
    assert called == [1, 2]
    result = response.json()
    assert result["page_limit"] == 3
    evidence = result["evidence"]
    assert evidence["scope"] == "bounded_pages"
    assert evidence["inspected_pages"] == 2
    assert evidence["inspected_products"] == 21
    assert evidence["all_reported_pages_read"] is True
    assert evidence["findings"] == [
        {
            "product_id": product_id,
            "code": "duplicate_seo_title_in_sample",
            "affected_count": 2,
        }
        for product_id in ("1", "21")
    ]
    assert "shared" not in response.text
    assert linked.client.get(linked.prefix + "/products").json() == result


def test_revocation_between_expanded_pages_prevents_next_request(
    linked: DemoFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "SALLA_DEMO_MULTI_PAGE_ENABLED", True)

    def fetch_first(_self: object, _token: str) -> bytes:
        authorize(linked, uninstall=True)
        return expanded_page(1)

    def forbidden(_self: object, _token: str, _number: int) -> bytes:
        pytest.fail("revoked installation made another product request")

    monkeypatch.setattr(
        "app.services.salla_remote.DeadlineProductTransport.first_page", fetch_first
    )
    monkeypatch.setattr(
        "app.services.salla_remote.DeadlineProductTransport.page", forbidden
    )
    assert linked.client.post(linked.prefix + "/products/sync").status_code == 409
    assert linked.session.get(SallaProductSnapshot, MERCHANT) is None


def test_failed_second_page_preserves_previous_success(
    linked: DemoFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert linked.client.post(linked.prefix + "/products/sync").status_code == 200
    old = linked.client.get(linked.prefix + "/products").json()
    future = get_datetime_utc() + timedelta(seconds=121)
    monkeypatch.setattr("app.services.salla_sync.get_datetime_utc", lambda: future)
    monkeypatch.setattr(settings, "SALLA_DEMO_MULTI_PAGE_ENABLED", True)

    def fetch_first(_self: object, _token: str) -> bytes:
        return expanded_page(1)

    def fail(_self: object, _token: str, _number: int) -> bytes:
        raise SallaIdentityError("Provider request failed")

    monkeypatch.setattr(
        "app.services.salla_remote.DeadlineProductTransport.first_page", fetch_first
    )
    monkeypatch.setattr("app.services.salla_remote.DeadlineProductTransport.page", fail)
    assert linked.client.post(linked.prefix + "/products/sync").status_code == 503
    new = linked.client.get(linked.prefix + "/products").json()
    assert new["page_limit"] == 3
    assert new["evidence"] == old["evidence"]
    assert new["last_success_at"] == old["last_success_at"]
    assert new["last_attempt_at"] != old["last_attempt_at"]


def enable_drafts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "SALLA_DEMO_AI_DRAFT_ENABLED", True)
    monkeypatch.setattr(settings, "SALLA_DEMO_AI_EGRESS_VERIFIED", True)
    monkeypatch.setattr(settings, "GROQ_API_KEY", SecretStr("synthetic-ai-key"))


def test_ai_draft_requires_explicit_consent_and_owner(
    linked: DemoFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services.seo_ai import DraftInput, SeoDraft

    client, prefix = linked.client, linked.prefix
    path = prefix + "/products/ai-draft"
    request = {
        "product_id": "555",
        "language": "ar",
        "facts": "عبوة 6 مل",
        "consent": True,
    }
    assert client.post(prefix + "/products/sync").status_code == 200
    assert client.post(path, json=request).status_code == 404
    enable_drafts(monkeypatch)
    calls: list[str] = []

    def generate(key: str, name: str, data: DraftInput) -> SeoDraft:
        assert key == "synthetic-ai-key"
        assert name == "عود فاخر"
        assert data.facts == "عبوة 6 مل"
        calls.append(name)
        return SeoDraft("عود فاخر", "عبوة 6 مل", "عود فاخر بعبوة 6 مل")

    monkeypatch.setattr("app.api.routes.salla_demo.generate_draft", generate)
    assert client.get(prefix + "/products").json()["ai_draft_enabled"] is True
    assert client.post(path, json={**request, "consent": False}).status_code == 400
    assert client.post(path, json={**request, "product_id": "999"}).status_code == 404
    linked.selected_user[0] = linked.member
    assert client.post(path, json=request).status_code == 404
    assert calls == []
    linked.selected_user[0] = linked.owner
    response = client.post(path, json=request)
    assert response.status_code == 200, response.text
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json()["title"] == "عود فاخر"
    assert "synthetic-ai-key" not in response.text
    assert client.post(path, json=request).status_code == 429
    assert calls == ["عود فاخر"]


def test_ai_draft_revocation_discards_output(
    linked: DemoFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services.seo_ai import DraftInput, SeoDraft

    enable_drafts(monkeypatch)
    assert linked.client.post(linked.prefix + "/products/sync").status_code == 200

    def generate(_key: str, _name: str, _request: DraftInput) -> SeoDraft:
        authorize(linked, uninstall=True)
        return SeoDraft("discard-me", "discard-me", "discard-me")

    monkeypatch.setattr("app.api.routes.salla_demo.generate_draft", generate)
    response = linked.client.post(
        linked.prefix + "/products/ai-draft",
        json={
            "product_id": "555",
            "language": "en",
            "facts": "6 ml",
            "consent": True,
        },
    )
    assert response.status_code == 409
    assert "discard-me" not in response.text


def test_ai_failure_spends_durable_attempt(
    linked: DemoFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services.seo_ai import DraftInput, SeoDraft, SeoDraftError

    enable_drafts(monkeypatch)
    assert linked.client.post(linked.prefix + "/products/sync").status_code == 200

    def fail(_key: str, _name: str, _request: DraftInput) -> SeoDraft:
        raise SeoDraftError("private failure information")

    monkeypatch.setattr("app.api.routes.salla_demo.generate_draft", fail)
    request = {
        "product_id": "555",
        "language": "en",
        "facts": "6 ml",
        "consent": True,
    }
    path = linked.prefix + "/products/ai-draft"
    response = linked.client.post(path, json=request)
    assert response.status_code == 503
    assert "private failure information" not in response.text
    linked.session.expire_all()
    row = linked.session.get_one(SallaInstallation, MERCHANT)
    assert row.ai_daily_attempts == 1
    assert linked.client.post(path, json=request).status_code == 429


def test_signed_demo_subscription_receipts_do_not_grant_entitlements(
    demo: DemoFixture,
) -> None:
    from app.models import SallaSubscriptionReceipt

    payload: dict[str, Any] = {
        "event": "app.subscription.started",
        "merchant": MERCHANT,
        "created_at": "2026-12-22 12:00:00",
        "data": {
            "id": 765,
            "subscription_id": 987654321,
            "item_type": "plan",
            "item_slug": None,
            "quantity": 1,
            "plan_type": "recurring",
            "start_date": "2026-12-22T00:00:00Z",
            "end_date": "2027-01-22T00:00:00Z",
            "store_type": "demo",
            "price": "discard",
        },
    }

    def send(event: dict[str, object], *, valid_signature: bool = True) -> int:
        raw = json.dumps(event).encode()
        return demo.client.post(
            "/salla/demo/webhook",
            content=raw,
            headers={
                "Content-Type": "application/json",
                "X-Salla-Security-Strategy": "Signature",
                "X-Salla-Signature": hmac.digest(SECRET, raw, "sha256").hex()
                if valid_signature
                else "0" * 64,
            },
        ).status_code

    assert send(payload, valid_signature=False) == 400
    assert send({**payload, "merchant": MERCHANT + 1}) == 400
    for changes in (
        {"item_type": "addon"},
        {"store_type": "live"},
        {"quantity": True},
        {"end_date": "invalid"},
    ):
        assert send({**payload, "data": {**payload["data"], **changes}}) == 400
    assert send(payload) == 204
    assert send(payload) == 204
    demo.session.expire_all()
    initial = demo.session.get(SallaSubscriptionReceipt, MERCHANT)
    assert initial is not None
    assert initial.event_type == "app.subscription.started"
    assert not initial.has_conflict
    assert "discard" not in repr(initial)
    assert demo.session.get(SallaInstallation, MERCHANT) is None

    renewed = {
        **payload,
        "event": "app.subscription.renewed",
        "created_at": "2026-12-23 12:00:00",
    }
    assert send(renewed) == 204
    assert send(payload) == 204
    demo.session.expire_all()
    latest = demo.session.get_one(SallaSubscriptionReceipt, MERCHANT)
    assert latest.event_type == "app.subscription.renewed"
    assert not latest.has_conflict
    assert send({**renewed, "event": "app.subscription.canceled"}) == 204
    demo.session.expire_all()
    latest = demo.session.get_one(SallaSubscriptionReceipt, MERCHANT)
    assert latest.has_conflict
    assert latest.event_type == "app.subscription.renewed"
    assert demo.session.get_one(Account, demo.account).plan_id == "free"
