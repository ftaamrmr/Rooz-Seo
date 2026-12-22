"""Durable, conservative staging of authenticated Salla lifecycle messages.

Only the opt-in, single-merchant demo ingress may invoke this service.
"""

import hashlib
import json

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session, col, delete

from app.models import (
    SallaInstallation,
    SallaProductSnapshot,
    SallaSubscriptionReceipt,
    get_datetime_utc,
)
from app.services.salla_events import (
    SallaAuthorization,
    SallaEventError,
    SallaSubscriptionObservation,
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
        allow_demo_subscriptions=expected_merchant_id is not None,
    )
    if expected_merchant_id is not None and event.merchant_id != expected_merchant_id:
        raise SallaEventError("Merchant not permitted")
    if isinstance(event, SallaSubscriptionObservation):
        _stage_subscription_receipt(session, event)
        return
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


def _stage_subscription_receipt(
    session: Session, event: SallaSubscriptionObservation
) -> None:
    # Compare only the documented provider timestamp string. Its timezone is
    # unspecified; it is not an entitlement clock or proof of freshness.
    values = {
        "subscription_id": event.subscription_id,
        "item_id": event.item_id,
        "event_type": event.event_type,
        "provider_created_at": event.provider_created_at,
        "period_start": event.period_start,
        "period_end": event.period_end,
        "store_type": event.store_type,
    }
    fingerprint = hashlib.sha256(
        json.dumps(values, sort_keys=True, default=str).encode()
    ).hexdigest()
    changes = {**values, "fingerprint": fingerprint, "received_at": get_datetime_utc()}
    statement = insert(SallaSubscriptionReceipt).values(
        merchant_id=event.merchant_id, has_conflict=False, **changes
    )
    session.exec(
        statement.on_conflict_do_update(
            index_elements=["merchant_id"],
            set_=changes,
            where=col(SallaSubscriptionReceipt.provider_created_at)
            < event.provider_created_at,
        )
    )
    # Equal-time conflicting messages are not ordered by arrival. Preserve the
    # stored observation and flag the ambiguity for manual reconciliation.
    session.exec(
        update(SallaSubscriptionReceipt)
        .where(
            col(SallaSubscriptionReceipt.merchant_id) == event.merchant_id,
            col(SallaSubscriptionReceipt.provider_created_at)
            == event.provider_created_at,
            col(SallaSubscriptionReceipt.fingerprint) != fingerprint,
        )
        .values(has_conflict=True)
    )
