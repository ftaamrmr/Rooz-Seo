"""Restricted demo product sync: one latest, quota-bounded evidence snapshot."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlmodel import Session, select

from app.models import (
    SallaInstallation,
    SallaProductSnapshot,
    SallaStoreLink,
    Store,
    get_datetime_utc,
)
from app.services.salla_events import SallaAuthorization
from app.services.salla_links import (
    SallaLinkAccessError,
    SallaLinkError,
    SallaLinkRateLimit,
    _installation,
    _owner_store,
)
from app.services.salla_products import (
    DEMO_PRODUCTS_PER_PAGE,
    MAX_DEMO_PAGES,
    FindingCode,
    ProductCatalogAudit,
    ProductPageAudit,
)
from app.services.salla_vault import (
    EncryptedSallaCredentials,
    SallaCredentialVault,
    SallaVaultError,
)

SYNC_COOLDOWN_SECONDS = 120
SYNC_ATTEMPT_TTL_SECONDS = 60
SYNC_DAILY_ATTEMPTS = 5
MAX_EVIDENCE_BYTES = 128 * 1024

# IDs are strings at the JSON boundary to preserve unsigned 64-bit precision in JS.
type ProductId = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,18}$")]


class ProductFindingPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: ProductId
    code: FindingCode
    affected_count: int = Field(ge=1, le=200)


class ProductNamePublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: ProductId
    name: str = Field(min_length=1, max_length=200)


class ProductEvidencePublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope: Literal["first_page", "bounded_pages"] = "first_page"
    inspected_pages: int = Field(default=1, ge=1, le=MAX_DEMO_PAGES)
    all_reported_pages_read: bool = False
    inspected_products: int = Field(ge=0, le=DEMO_PRODUCTS_PER_PAGE * MAX_DEMO_PAGES)
    reported_total_products: int = Field(ge=0, le=2**53 - 1)
    total_pages: int = Field(ge=0, le=2**53 - 1)
    incomplete_product_ids: list[ProductId] = Field(
        max_length=DEMO_PRODUCTS_PER_PAGE * MAX_DEMO_PAGES
    )
    findings: list[ProductFindingPublic] = Field(
        max_length=DEMO_PRODUCTS_PER_PAGE * MAX_DEMO_PAGES * 5
    )
    product_names: list[ProductNamePublic] = Field(
        max_length=DEMO_PRODUCTS_PER_PAGE * MAX_DEMO_PAGES
    )

    @model_validator(mode="after")
    def validate_coverage(self) -> Self:
        if (
            self.inspected_products > DEMO_PRODUCTS_PER_PAGE * self.inspected_pages
            or self.inspected_products > self.reported_total_products
            or len(self.incomplete_product_ids) > self.inspected_products
            or len(self.product_names) > self.inspected_products
            or len(self.findings) > self.inspected_products * 5
        ):
            raise ValueError("Invalid evidence coverage")
        if self.scope == "first_page":
            if self.inspected_pages != 1 or self.all_reported_pages_read:
                raise ValueError("Invalid first-page evidence")
        elif (
            (self.inspected_pages > max(1, self.total_pages))
            or (
                self.all_reported_pages_read
                != (self.inspected_pages >= self.total_pages)
            )
            or (
                self.inspected_products
                != min(
                    self.reported_total_products,
                    self.inspected_pages * DEMO_PRODUCTS_PER_PAGE,
                )
            )
        ):
            raise ValueError("Invalid expanded evidence")
        return self


class ProductSnapshotPublic(BaseModel):
    ai_draft_enabled: bool = False
    page_limit: int = Field(default=1, ge=1, le=MAX_DEMO_PAGES)
    last_attempt_at: datetime | None = None
    last_success_at: datetime | None = None
    evidence: ProductEvidencePublic | None = None


@dataclass(frozen=True, slots=True)
class ProductSyncAttempt:
    account_id: uuid.UUID
    store_id: uuid.UUID
    user_id: uuid.UUID
    merchant_id: int
    domain: str
    expires_at: int
    started_epoch: int
    encrypted: EncryptedSallaCredentials = field(repr=False)


def _context(
    session: Session,
    *,
    account_id: uuid.UUID,
    store_id: uuid.UUID,
    user_id: uuid.UUID,
    merchant_id: int,
) -> tuple[Store, SallaInstallation, SallaProductSnapshot | None]:
    # Same lock order as linking, then the snapshot. Uninstall locks the
    # installation before deleting the snapshot. No provider I/O under locks.
    store = _owner_store(session, account_id, store_id, user_id)
    installation = _installation(session, merchant_id)
    link = session.exec(
        select(SallaStoreLink)
        .where(SallaStoreLink.merchant_id == merchant_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if (
        link is None
        or link.store_id != store.id
        or link.verified_domain != store.domain
    ):
        raise SallaLinkAccessError("Store not found")
    if (
        installation.expires_at is None
        or installation.expires_at <= get_datetime_utc().timestamp()
        or not installation.key_id
        or not installation.ciphertext
    ):
        raise SallaLinkError("Salla connection is unavailable")
    snapshot = session.exec(
        select(SallaProductSnapshot)
        .where(SallaProductSnapshot.merchant_id == merchant_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    return store, installation, snapshot


def begin_sync(
    session: Session,
    *,
    account_id: uuid.UUID,
    store_id: uuid.UUID,
    user_id: uuid.UUID,
    merchant_id: int,
) -> ProductSyncAttempt:
    """Reserve an attempt and commit the demo quota before any provider call."""
    store, row, _ = _context(
        session,
        account_id=account_id,
        store_id=store_id,
        user_id=user_id,
        merchant_id=merchant_id,
    )
    now = int(get_datetime_utc().timestamp())
    day = now // 86400
    if row.expires_at is None or not row.key_id or not row.ciphertext:
        raise SallaLinkError("Salla connection is unavailable")
    if (
        row.last_product_attempt_epoch is not None
        and now < row.last_product_attempt_epoch + SYNC_COOLDOWN_SECONDS
    ):
        raise SallaLinkRateLimit("Try again later")
    if row.product_attempt_day == day:
        if row.product_daily_attempts >= SYNC_DAILY_ATTEMPTS:
            raise SallaLinkRateLimit("Try again later")
        row.product_daily_attempts += 1
    elif row.product_attempt_day is None or row.product_attempt_day < day:
        row.product_attempt_day = day
        row.product_daily_attempts = 1
    else:
        raise SallaLinkRateLimit("Try again later")
    row.last_product_attempt_epoch = now
    attempt = ProductSyncAttempt(
        account_id,
        store_id,
        user_id,
        merchant_id,
        store.domain,
        row.expires_at,
        now,
        EncryptedSallaCredentials(row.key_id, row.ciphertext),
    )
    session.add(row)
    session.commit()
    return attempt


def decrypt_current(
    vault: SallaCredentialVault, attempt: ProductSyncAttempt
) -> SallaAuthorization:
    authorization = vault.decrypt(attempt.merchant_id, attempt.encrypted)
    if (
        authorization.expires_at != attempt.expires_at
        or authorization.expires_at <= get_datetime_utc().timestamp()
        or "products.read" not in authorization.scopes
    ):
        raise SallaVaultError("Invalid provider authorization")
    return authorization


def _active_snapshot(
    session: Session, attempt: ProductSyncAttempt
) -> SallaProductSnapshot | None:
    store, row, snapshot = _context(
        session,
        account_id=attempt.account_id,
        store_id=attempt.store_id,
        user_id=attempt.user_id,
        merchant_id=attempt.merchant_id,
    )
    now = get_datetime_utc().timestamp()
    if (
        not attempt.started_epoch
        <= now
        < attempt.started_epoch + SYNC_ATTEMPT_TTL_SECONDS
        or row.last_product_attempt_epoch != attempt.started_epoch
        or store.domain != attempt.domain
        or row.expires_at != attempt.expires_at
        or row.key_id != attempt.encrypted.key_id
        or row.ciphertext != attempt.encrypted.ciphertext
    ):
        raise SallaLinkError("Salla connection is unavailable")
    return snapshot


def recheck_before_fetch(session: Session, attempt: ProductSyncAttempt) -> None:
    """Reject local revocation or changes between identity and product requests."""
    _active_snapshot(session, attempt)
    session.commit()


def finish_sync(
    session: Session,
    attempt: ProductSyncAttempt,
    result: ProductPageAudit | ProductCatalogAudit,
) -> ProductSnapshotPublic:
    snapshot = _active_snapshot(session, attempt)
    if isinstance(result, ProductCatalogAudit):
        scope: Literal["first_page", "bounded_pages"] = "bounded_pages"
        page_count = result.inspected_pages
        all_pages = result.all_reported_pages_read
        if not 1 <= page_count <= MAX_DEMO_PAGES:
            raise SallaLinkError("Invalid product evidence")
    else:
        scope = "first_page"
        page_count = 1
        all_pages = False
        if result.page != 1:
            raise SallaLinkError("Invalid product evidence")
    if result.inspected_products > DEMO_PRODUCTS_PER_PAGE * page_count:
        raise SallaLinkError("Invalid product evidence")
    evidence = ProductEvidencePublic(
        scope=scope,
        inspected_pages=page_count,
        all_reported_pages_read=all_pages,
        inspected_products=result.inspected_products,
        reported_total_products=result.reported_total_products,
        total_pages=result.total_pages,
        incomplete_product_ids=[str(i) for i in result.incomplete_product_ids],
        findings=[
            ProductFindingPublic(
                product_id=str(f.product_id),
                code=f.code,
                affected_count=f.affected_count,
            )
            for f in result.findings
        ],
        product_names=[
            ProductNamePublic(product_id=str(product_id), name=name)
            for product_id, name in result.product_names
        ],
    )
    serialized = evidence.model_dump_json()
    if len(serialized.encode("utf-8")) > MAX_EVIDENCE_BYTES:
        raise SallaLinkError("Invalid product evidence")
    now = get_datetime_utc()
    if snapshot is None:
        snapshot = SallaProductSnapshot(
            merchant_id=attempt.merchant_id,
            last_success_at=now,
            evidence_json=serialized,
        )
    else:
        snapshot.evidence_json = serialized
        snapshot.last_success_at = now
    session.add(snapshot)
    session.commit()
    return ProductSnapshotPublic(
        last_attempt_at=datetime.fromtimestamp(attempt.started_epoch, UTC),
        last_success_at=now,
        evidence=evidence,
    )


def read_snapshot(
    session: Session,
    *,
    account_id: uuid.UUID,
    store_id: uuid.UUID,
    user_id: uuid.UUID,
    merchant_id: int,
) -> ProductSnapshotPublic:
    _, installation, snapshot = _context(
        session,
        account_id=account_id,
        store_id=store_id,
        user_id=user_id,
        merchant_id=merchant_id,
    )
    last_attempt = (
        datetime.fromtimestamp(installation.last_product_attempt_epoch, UTC)
        if installation.last_product_attempt_epoch is not None
        else None
    )
    if snapshot is None:
        return ProductSnapshotPublic(last_attempt_at=last_attempt)
    if len(snapshot.evidence_json.encode("utf-8")) > MAX_EVIDENCE_BYTES:
        raise SallaLinkError("Invalid product evidence")
    try:
        evidence = ProductEvidencePublic.model_validate_json(snapshot.evidence_json)
    except ValidationError:
        raise SallaLinkError("Invalid product evidence") from None
    success = snapshot.last_success_at
    if success.tzinfo is None:
        success = success.replace(tzinfo=UTC)
    return ProductSnapshotPublic(
        last_attempt_at=last_attempt,
        last_success_at=success,
        evidence=evidence,
    )
