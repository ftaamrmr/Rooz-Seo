"""Reserve a separate durable AI quota against an authorized demo snapshot."""

import uuid
from dataclasses import dataclass, field
from datetime import datetime

from sqlmodel import Session

from app.models import get_datetime_utc
from app.services.salla_links import (
    SallaLinkAccessError,
    SallaLinkError,
    SallaLinkRateLimit,
)
from app.services.salla_sync import MAX_EVIDENCE_BYTES, ProductEvidencePublic, _context
from app.services.seo_ai import plain_text

COOLDOWN_SECONDS = 60
DAILY_ATTEMPTS = 5


@dataclass(frozen=True, slots=True)
class DraftAttempt:
    account_id: uuid.UUID
    store_id: uuid.UUID
    user_id: uuid.UUID
    merchant_id: int
    product_id: str
    name: str
    success_at: datetime
    domain: str
    started: int
    key_id: str
    ciphertext: str = field(repr=False)


def begin_draft(
    session: Session,
    *,
    account_id: uuid.UUID,
    store_id: uuid.UUID,
    user_id: uuid.UUID,
    merchant_id: int,
    product_id: str,
) -> DraftAttempt:
    store, row, snapshot = _context(
        session,
        account_id=account_id,
        store_id=store_id,
        user_id=user_id,
        merchant_id=merchant_id,
    )
    if snapshot is None or not row.key_id or not row.ciphertext:
        raise SallaLinkAccessError("Product not found")
    if len(snapshot.evidence_json.encode("utf-8")) > MAX_EVIDENCE_BYTES:
        raise SallaLinkError("Invalid product evidence")
    evidence = ProductEvidencePublic.model_validate_json(snapshot.evidence_json)
    name = next(
        (item.name for item in evidence.product_names if item.product_id == product_id),
        None,
    )
    if name is None:
        raise SallaLinkAccessError("Product not found")
    name = plain_text(name, 200)
    now = int(get_datetime_utc().timestamp())
    day = now // 86400
    if (
        row.last_ai_attempt_epoch is not None
        and now < row.last_ai_attempt_epoch + COOLDOWN_SECONDS
    ):
        raise SallaLinkRateLimit("Try again later")
    if row.ai_attempt_day == day:
        if row.ai_daily_attempts >= DAILY_ATTEMPTS:
            raise SallaLinkRateLimit("Try again later")
        row.ai_daily_attempts += 1
    elif row.ai_attempt_day is None or row.ai_attempt_day < day:
        row.ai_attempt_day = day
        row.ai_daily_attempts = 1
    else:
        raise SallaLinkRateLimit("Try again later")
    row.last_ai_attempt_epoch = now
    attempt = DraftAttempt(
        account_id,
        store_id,
        user_id,
        merchant_id,
        product_id,
        name,
        snapshot.last_success_at,
        store.domain,
        now,
        row.key_id,
        row.ciphertext,
    )
    session.add(row)
    session.commit()
    return attempt


def recheck_draft(session: Session, attempt: DraftAttempt) -> None:
    store, row, snapshot = _context(
        session,
        account_id=attempt.account_id,
        store_id=attempt.store_id,
        user_id=attempt.user_id,
        merchant_id=attempt.merchant_id,
    )
    if (
        not attempt.started
        <= get_datetime_utc().timestamp()
        < attempt.started + COOLDOWN_SECONDS
        or row.last_ai_attempt_epoch != attempt.started
        or store.domain != attempt.domain
        or row.key_id != attempt.key_id
        or row.ciphertext != attempt.ciphertext
        or snapshot is None
        or snapshot.last_success_at != attempt.success_at
    ):
        raise SallaLinkError("Draft context changed")
    session.commit()
