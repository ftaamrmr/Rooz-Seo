"""Two-transaction Salla link flow with a fresh tenant and credential recheck."""

import uuid
from dataclasses import dataclass, field

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.models import (
    AccountMembership,
    AuditLog,
    SallaInstallation,
    SallaStoreLink,
    Store,
    User,
    get_datetime_utc,
)
from app.services.salla_identity import SallaIdentity
from app.services.salla_vault import EncryptedSallaCredentials

LINK_COOLDOWN_SECONDS = 15
LINK_ATTEMPT_TTL_SECONDS = 60


class SallaLinkError(ValueError):
    """A redacted error; must not expose provider identity or credentials."""


class SallaLinkAccessError(SallaLinkError):
    pass


class SallaLinkRateLimit(SallaLinkError):
    pass


@dataclass(frozen=True, slots=True)
class SallaLinkAttempt:
    account_id: uuid.UUID
    store_id: uuid.UUID
    user_id: uuid.UUID
    merchant_id: int
    domain: str
    expires_at: int
    started_epoch: int
    encrypted: EncryptedSallaCredentials = field(repr=False)


def _owner_store(
    session: Session,
    account_id: uuid.UUID,
    store_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Store:
    # Lock in a consistent order, and refresh ORM identities before trusting them.
    user = session.exec(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    membership = session.exec(
        select(AccountMembership)
        .where(
            AccountMembership.account_id == account_id,
            AccountMembership.user_id == user_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if (
        not user
        or not user.is_active
        or membership is None
        or membership.role != "owner"
    ):
        raise SallaLinkAccessError("Store not found")
    store = session.exec(
        select(Store)
        .where(Store.id == store_id, Store.account_id == account_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if store is None or store.platform != "salla":
        raise SallaLinkAccessError("Store not found")
    return store


def _installation(session: Session, merchant_id: int) -> SallaInstallation:
    row = session.exec(
        select(SallaInstallation)
        .where(SallaInstallation.merchant_id == merchant_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if row is None or row.status != "pending":
        raise SallaLinkError("Salla connection is unavailable")
    return row


def _check_link_conflict(
    session: Session, merchant_id: int, store: Store
) -> SallaStoreLink | None:
    existing = session.get(SallaStoreLink, merchant_id, populate_existing=True)
    by_store = session.exec(
        select(SallaStoreLink)
        .where(SallaStoreLink.store_id == store.id)
        .execution_options(populate_existing=True)
    ).first()
    if existing is not None and (
        existing.store_id != store.id or existing.verified_domain != store.domain
    ):
        raise SallaLinkError("Salla connection is unavailable")
    if by_store is not None and by_store.merchant_id != merchant_id:
        raise SallaLinkError("Salla connection is unavailable")
    return existing


def begin_link(
    session: Session,
    *,
    account_id: uuid.UUID,
    store_id: uuid.UUID,
    user_id: uuid.UUID,
    merchant_id: int,
) -> SallaLinkAttempt:
    """Reserve a rate-limited attempt, then COMMIT before provider I/O."""
    store = _owner_store(session, account_id, store_id, user_id)
    row = _installation(session, merchant_id)
    _check_link_conflict(session, merchant_id, store)
    now = int(get_datetime_utc().timestamp())
    if (
        row.expires_at is None
        or row.expires_at <= now
        or not row.key_id
        or not row.ciphertext
    ):
        raise SallaLinkError("Salla connection is unavailable")
    if (
        row.last_link_attempt_epoch is not None
        and now < row.last_link_attempt_epoch + LINK_COOLDOWN_SECONDS
    ):
        raise SallaLinkRateLimit("Try again later")
    row.last_link_attempt_epoch = now
    attempt = SallaLinkAttempt(
        account_id=account_id,
        store_id=store_id,
        user_id=user_id,
        merchant_id=merchant_id,
        domain=store.domain,
        expires_at=row.expires_at,
        started_epoch=now,
        encrypted=EncryptedSallaCredentials(row.key_id, row.ciphertext),
    )
    session.add(row)
    session.commit()
    return attempt


def finish_link(
    session: Session, attempt: SallaLinkAttempt, proof: SallaIdentity
) -> None:
    """Persist only a fresh verified matching proof; caller commits transaction."""
    store = _owner_store(session, attempt.account_id, attempt.store_id, attempt.user_id)
    row = _installation(session, attempt.merchant_id)
    now = get_datetime_utc()
    if (
        not attempt.started_epoch
        <= now.timestamp()
        < attempt.started_epoch + LINK_ATTEMPT_TTL_SECONDS
        or proof.merchant_id != attempt.merchant_id
        or proof.domain != attempt.domain
        or store.domain != attempt.domain
        or proof.session_expires_at.utcoffset() is None
        or proof.session_expires_at <= now
        or row.expires_at != attempt.expires_at
        or attempt.expires_at <= now.timestamp()
        or row.key_id != attempt.encrypted.key_id
        or row.ciphertext != attempt.encrypted.ciphertext
        or row.last_link_attempt_epoch != attempt.started_epoch
    ):
        raise SallaLinkError("Salla connection is unavailable")
    existing = _check_link_conflict(session, attempt.merchant_id, store)
    if existing is not None:
        return
    session.add(
        SallaStoreLink(
            merchant_id=attempt.merchant_id,
            store_id=store.id,
            verified_domain=store.domain,
            linked_by_user_id=attempt.user_id,
        )
    )
    session.add(
        AuditLog(
            account_id=attempt.account_id,
            actor_user_id=attempt.user_id,
            action="salla.demo_linked",
            resource_type="store",
            resource_id=str(store.id),
        )
    )
    try:
        session.flush()
    except IntegrityError:
        raise SallaLinkError("Salla connection is unavailable") from None
