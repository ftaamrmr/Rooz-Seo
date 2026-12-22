"""Durable, conservative staging of authenticated Salla lifecycle messages.

Only the opt-in, single-merchant demo ingress may invoke this service.
"""

from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session, col, delete

from app.models import SallaInstallation, SallaProductSnapshot, get_datetime_utc
from app.services.salla_events import (
    SallaAuthorization,
    SallaEventError,
    verify_lifecycle_event,
)
from app.services.salla_vault import SallaCredentialVault


def stage_signed_event(
    session: Session,
    raw_body: bytes,
    *,
    security_strategy: str,
    signature: str,
    secret: bytes,
    now_epoch: int,
    vault: SallaCredentialVault,
    expected_merchant_id: int | None = None,
) -> None:
    """Stage one verified event inside the caller's transaction.

    A new authorization can only create a pending row. It cannot overwrite
    an existing authorization or resurrect a revoked merchant. Uninstallation
    atomically clears secrets and creates a tombstone even when delivery is
    out of order. Verified reauthorization will require a separate flow.
    """
    event = verify_lifecycle_event(
        raw_body,
        security_strategy=security_strategy,
        signature=signature,
        secret=secret,
        now_epoch=now_epoch,
    )
    if expected_merchant_id is not None and event.merchant_id != expected_merchant_id:
        raise SallaEventError("Merchant not permitted")
    now = get_datetime_utc()
    if isinstance(event, SallaAuthorization):
        encrypted = vault.encrypt(event)
        statement = insert(SallaInstallation).values(
            merchant_id=event.merchant_id,
            status="pending",
            key_id=encrypted.key_id,
            ciphertext=encrypted.ciphertext,
            expires_at=event.expires_at,
            updated_at=now,
            product_daily_attempts=0,
        )
        session.exec(statement.on_conflict_do_nothing(index_elements=["merchant_id"]))
    else:
        statement = insert(SallaInstallation).values(
            merchant_id=event.merchant_id,
            status="revoked",
            key_id=None,
            ciphertext=None,
            expires_at=None,
            updated_at=now,
            product_daily_attempts=0,
        )
        session.exec(
            statement.on_conflict_do_update(
                index_elements=["merchant_id"],
                set_={
                    "status": "revoked",
                    "key_id": None,
                    "ciphertext": None,
                    "expires_at": None,
                    "updated_at": now,
                },
                where=col(SallaInstallation.status) != "revoked",
            )
        )

        session.exec(
            delete(SallaProductSnapshot).where(
                col(SallaProductSnapshot.merchant_id) == event.merchant_id
            )
        )
