import base64
import hmac
import json
import secrets
from collections.abc import Iterator

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete

from app.models import SallaInstallation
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
