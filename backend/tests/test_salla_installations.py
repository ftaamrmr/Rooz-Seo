import base64
import hmac
import json
import secrets
from collections.abc import Iterator

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete

from app.models import SallaInstallation, SallaSubscriptionReceipt
from app.services.salla_events import SallaEventError
from app.services.salla_installations import stage_signed_event
from app.services.salla_vault import EncryptedSallaCredentials, SallaCredentialVault

NOW = 1_800_000_000
TEST_SECRET = b"synthetic-signature-key"


@pytest.fixture
def merchant_id(db: Session) -> Iterator[int]:
    merchant = secrets.randbelow(2**62) + 1
    try:
        yield merchant
    finally:
        db.rollback()
        db.exec(
            delete(SallaSubscriptionReceipt).where(
                col(SallaSubscriptionReceipt.merchant_id) == merchant
            )
        )
        db.exec(
            delete(SallaInstallation).where(
                col(SallaInstallation.merchant_id) == merchant
            )
        )
        db.commit()


def vault() -> SallaCredentialVault:
    key = base64.urlsafe_b64encode(b"\x01" * 32).decode("ascii")
    return SallaCredentialVault(json.dumps({"test": key}), "test")


def stage(
    db: Session,
    merchant: int,
    *,
    uninstall: bool = False,
    access: str = "synthetic-access",
    signature: str | None = None,
) -> None:
    payload = (
        {"event": "app.uninstalled", "merchant": merchant}
        if uninstall
        else {
            "event": "app.store.authorize",
            "merchant": merchant,
            "data": {
                "access_token": access,
                "refresh_token": "synthetic-refresh",
                "expires": NOW + 60,
                "scope": "products.read offline_access",
                "token_type": "bearer",
            },
        }
    )
    raw = json.dumps(payload).encode()
    stage_signed_event(
        db,
        raw,
        security_strategy="Signature",
        signature=signature or hmac.digest(TEST_SECRET, raw, "sha256").hex(),
        secret=TEST_SECRET,
        now_epoch=NOW,
        vault=vault(),
    )


def test_pending_credentials_are_encrypted_and_cannot_be_replaced(
    db: Session, merchant_id: int
) -> None:
    stage(db, merchant_id)
    db.commit()
    row = db.get(SallaInstallation, merchant_id)
    assert row is not None and row.status == "pending"
    assert row.key_id and row.ciphertext
    ciphertext = row.ciphertext
    assert "synthetic-access" not in ciphertext
    assert ciphertext not in repr(row)
    event = vault().decrypt(
        merchant_id, EncryptedSallaCredentials(row.key_id, ciphertext)
    )
    assert event.access_token == "synthetic-access"
    stage(db, merchant_id, access="different-access")
    db.commit()
    db.refresh(row)
    assert row.ciphertext == ciphertext


def test_uninstall_clears_secrets_and_replay_cannot_resurrect(
    db: Session, merchant_id: int
) -> None:
    stage(db, merchant_id)
    db.commit()
    stage(db, merchant_id, uninstall=True)
    db.commit()
    stage(db, merchant_id)
    db.commit()
    row = db.get(SallaInstallation, merchant_id)
    assert row is not None and row.status == "revoked"
    assert row.key_id is None and row.ciphertext is None and row.expires_at is None


def test_out_of_order_uninstall_and_invalid_signature(
    db: Session, merchant_id: int
) -> None:
    with pytest.raises(SallaEventError):
        stage(db, merchant_id, signature="0" * 64)
    assert db.get(SallaInstallation, merchant_id) is None
    stage(db, merchant_id, uninstall=True)
    db.commit()
    stage(db, merchant_id)
    db.commit()
    row = db.get(SallaInstallation, merchant_id)
    assert row is not None and row.status == "revoked"
    assert row.ciphertext is None


def test_database_rejects_pending_without_ciphertext(
    db: Session, merchant_id: int
) -> None:
    db.add(SallaInstallation(merchant_id=merchant_id, status="pending"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_postgres_link_constraint_and_revocation(db: Session, merchant_id: int) -> None:
    """Exercise the real migrated table and row-lock flow in CI."""
    import uuid
    from datetime import timedelta

    from app.models import (
        Account,
        AccountMembership,
        SallaProductSnapshot,
        SallaStoreLink,
        Store,
        User,
        get_datetime_utc,
    )
    from app.services.salla_identity import SallaIdentity
    from app.services.salla_links import SallaLinkError, begin_link, finish_link
    from app.services.salla_products import ProductFinding, ProductPageAudit
    from app.services.salla_sync import begin_sync, finish_sync, read_snapshot

    account = Account(name="Link migration test")
    owner = User(email=f"{uuid.uuid4()}@example.com", hashed_password="synthetic")
    store = Store(
        account_id=account.id,
        name="Link migration test",
        domain="demo.example.com",
    )
    account_id, user_id, store_id = account.id, owner.id, store.id
    try:
        db.add_all([account, owner])
        db.commit()
        db.add_all(
            [
                store,
                AccountMembership(account_id=account_id, user_id=user_id, role="owner"),
            ]
        )
        db.commit()
        stage(db, merchant_id)
        db.commit()
        row = db.get_one(SallaInstallation, merchant_id)
        row.expires_at = int(get_datetime_utc().timestamp()) + 600
        db.add(row)
        db.commit()
        attempt = begin_link(
            db,
            account_id=account_id,
            user_id=user_id,
            store_id=store_id,
            merchant_id=merchant_id,
        )
        proof = SallaIdentity(
            merchant_id, 42, store.domain, get_datetime_utc() + timedelta(minutes=2)
        )
        finish_link(db, attempt, proof)
        db.commit()
        assert db.get_one(SallaStoreLink, merchant_id).store_id == store_id
        sync = begin_sync(
            db,
            account_id=account_id,
            store_id=store_id,
            user_id=user_id,
            merchant_id=merchant_id,
        )
        saved = finish_sync(
            db,
            sync,
            ProductPageAudit(
                page=1,
                total_pages=1,
                reported_total_products=1,
                inspected_products=1,
                incomplete_product_ids=(),
                findings=(ProductFinding(123, "missing_description"),),
            ),
        )
        assert saved.evidence is not None
        assert saved.evidence.findings[0].product_id == "123"
        current = read_snapshot(
            db,
            account_id=account_id,
            store_id=store_id,
            user_id=user_id,
            merchant_id=merchant_id,
        )
        assert current.evidence == saved.evidence
        db.commit()
        stage(db, merchant_id, uninstall=True)
        db.commit()
        assert db.get(SallaProductSnapshot, merchant_id) is None
        assert db.get_one(SallaInstallation, merchant_id).product_daily_attempts == 1
        with pytest.raises(SallaLinkError):
            finish_link(db, attempt, proof)
    finally:
        db.rollback()
        db.exec(
            delete(SallaStoreLink).where(col(SallaStoreLink.merchant_id) == merchant_id)
        )
        db.exec(delete(Account).where(col(Account.id) == account_id))
        db.exec(delete(User).where(col(User.id) == user_id))
        db.commit()



def test_subscription_receipt_is_durable_and_does_not_create_installation(
    db: Session, merchant_id: int
) -> None:
    payload = {
        "event": "app.subscription.expired",
        "merchant": merchant_id,
        "created_at": "2026-12-22 12:00:00",
        "data": {
            "id": 42,
            "subscription_id": 987,
            "item_type": "plan",
            "item_slug": None,
            "quantity": 1,
            "plan_type": "recurring",
            "start_date": "2026-11-22T00:00:00Z",
            "end_date": "2026-12-22T00:00:00Z",
            "store_type": "demo",
        },
    }
    raw = json.dumps(payload).encode()
    for _ in range(2):
        stage_signed_event(
            db,
            raw,
            security_strategy="Signature",
            signature=hmac.digest(TEST_SECRET, raw, "sha256").hex(),
            secret=TEST_SECRET,
            now_epoch=NOW,
            vault=vault(),
            expected_merchant_id=merchant_id,
        )
        db.commit()
    db.expire_all()
    receipt = db.get_one(SallaSubscriptionReceipt, merchant_id)
    assert receipt.event_type == "app.subscription.expired"
    assert not receipt.has_conflict
    assert db.get(SallaInstallation, merchant_id) is None
