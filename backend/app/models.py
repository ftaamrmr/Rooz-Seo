import re
import uuid
from datetime import UTC, datetime
from ipaddress import ip_address
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, EmailStr, field_validator
from pydantic import Field as PydanticField
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
)
from sqlmodel import Field, Relationship, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


# Shared properties
class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on creation
class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserRegister(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = PydanticField(max_length=255)
    password: str = PydanticField(min_length=8, max_length=128)
    full_name: str | None = PydanticField(default=None, max_length=255)


# Properties to receive via API on update, all are optional
class UserUpdate(SQLModel):
    email: EmailStr | None = Field(default=None, max_length=255)
    is_active: bool | None = None
    is_superuser: bool | None = None
    full_name: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# Database model, database table inferred from class name
class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    items: list[Item] = Relationship(back_populates="owner", cascade_delete=True)


# Properties to return via API, id is always required
class UserPublic(UserBase):
    id: uuid.UUID
    created_at: datetime | None = None


class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: int


# Shared properties
class ItemBase(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)


# Properties to receive on item creation
class ItemCreate(ItemBase):
    pass


# Properties to receive on item update
class ItemUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)


# Database model, database table inferred from class name
class Item(ItemBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE"
    )
    owner: User | None = Relationship(back_populates="items")


# Properties to return via API, id is always required
class ItemPublic(ItemBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime | None = None


class ItemsPublic(SQLModel):
    data: list[ItemPublic]
    count: int


# Generic message
class Message(SQLModel):
    message: str


# JSON payload containing access token
class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


# Contents of JWT token
class TokenPayload(SQLModel):
    sub: str | None = None


class NewPassword(SQLModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class SubscriptionPlan(SQLModel, table=True):
    __tablename__ = "subscriptionplan"

    id: str = Field(primary_key=True, max_length=32)
    name: str = Field(max_length=100)
    max_stores: int = Field(ge=1)
    monthly_audits: int = Field(ge=0)
    max_audit_pages: int = Field(default=100, ge=1)
    max_concurrent_audits: int = Field(default=1, ge=1)
    created_at: datetime = Field(default_factory=get_datetime_utc)


class SubscriptionPlanCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = PydanticField(pattern=r"^[a-z][a-z0-9-]{0,31}$")
    name: str = PydanticField(min_length=1, max_length=100)
    max_stores: int = PydanticField(strict=True, ge=1, le=100)
    monthly_audits: int = PydanticField(strict=True, ge=0, le=10000)
    max_audit_pages: int = PydanticField(strict=True, ge=1, le=10000)
    max_concurrent_audits: int = PydanticField(strict=True, ge=1, le=100)


class AccountPlanAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_id: str = PydanticField(min_length=1, max_length=32)
    expected_plan_id: str = PydanticField(min_length=1, max_length=32)


class AccountPlanPublic(SQLModel):
    id: uuid.UUID
    name: str
    plan_id: str


class AccountPlanUsagePublic(SQLModel):
    plan_id: str
    plan_name: str
    stores_used: int
    stores_limit: int
    audits_used: int
    audits_limit: int
    audits_remaining: int
    active_audits: int
    concurrent_limit: int
    max_audit_pages: int
    period_end: datetime


class SubscriptionPlanUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    max_stores: int | None = Field(default=None, ge=1)
    monthly_audits: int | None = Field(default=None, ge=0)
    max_audit_pages: int | None = Field(default=None, ge=1)
    max_concurrent_audits: int | None = Field(default=None, ge=1)

    @field_validator(
        "name",
        "max_stores",
        "monthly_audits",
        "max_audit_pages",
        "max_concurrent_audits",
        mode="before",
    )
    @classmethod
    def reject_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Null is not permitted")
        return value


class Account(SQLModel, table=True):
    __tablename__ = "account"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(min_length=1, max_length=120)
    plan_id: str = Field(
        default="free", foreign_key="subscriptionplan.id", max_length=32
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)


class AccountMembership(SQLModel, table=True):
    __tablename__ = "accountmembership"
    __table_args__ = (
        UniqueConstraint("account_id", "user_id", name="uq_account_membership"),
        CheckConstraint(
            "role IN ('owner', 'member')", name="ck_account_membership_role"
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    account_id: uuid.UUID = Field(foreign_key="account.id", ondelete="CASCADE")
    user_id: uuid.UUID = Field(foreign_key="user.id", ondelete="CASCADE")
    role: str = Field(max_length=16)
    created_at: datetime = Field(default_factory=get_datetime_utc)


def normalize_store_domain(value: str) -> str:
    candidate = value.strip()
    parsed = urlsplit(candidate if "://" in candidate else f"https://{candidate}")
    if parsed.scheme not in {"http", "https"} or parsed.username or parsed.password:
        raise ValueError("Enter a public store domain without credentials")
    try:
        if parsed.port is not None:
            raise ValueError("Enter a domain without a port")
    except ValueError as exc:
        raise ValueError("Enter a valid public store domain") from exc
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise ValueError("Enter a domain only, without a path or query")

    hostname = parsed.hostname
    if not hostname:
        raise ValueError("Enter a valid store domain")
    try:
        hostname = hostname.rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise ValueError("Enter a valid public store domain") from exc
    try:
        ip_address(hostname)
    except ValueError:
        pass
    else:
        raise ValueError("Enter a public store domain, not an IP address")

    if (
        hostname == "localhost"
        or hostname.endswith((".localhost", ".local", ".internal", ".test"))
        or "." not in hostname
        or any(
            not label
            or len(label) > 63
            or not label[0].isalnum()
            or not label[-1].isalnum()
            or re.fullmatch(r"[a-z0-9-]+", label) is None
            for label in hostname.split(".")
        )
    ):
        raise ValueError("Enter a public store domain")
    return hostname


class StoreCreate(SQLModel):
    name: str = Field(min_length=1, max_length=120)
    domain: str = Field(min_length=3, max_length=253)
    platform: Literal["salla"] = "salla"

    @field_validator("domain")
    @classmethod
    def validate_domain(cls, value: str) -> str:
        return normalize_store_domain(value)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return value.strip()


class Store(SQLModel, table=True):
    __tablename__ = "store"
    __table_args__ = (
        UniqueConstraint("account_id", "domain", name="uq_store_account_domain"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    account_id: uuid.UUID = Field(foreign_key="account.id", ondelete="CASCADE")
    name: str = Field(min_length=1, max_length=120)
    domain: str = Field(min_length=3, max_length=253)
    platform: str = Field(default="salla", max_length=32)
    crawl_approved_at: datetime | None = None
    crawl_approved_domain: str | None = Field(default=None, max_length=253)
    crawl_approved_by_user_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)


class SallaInstallation(SQLModel, table=True):
    """Provider-side pending credentials; never exposed as a tenant public model."""

    __tablename__ = "sallainstallation"
    __table_args__ = (
        CheckConstraint("merchant_id > 0", name="ck_salla_installation_merchant"),
        CheckConstraint(
            "(last_product_attempt_epoch IS NULL AND product_attempt_day IS NULL "
            "AND product_daily_attempts = 0) OR "
            "(last_product_attempt_epoch IS NOT NULL AND last_product_attempt_epoch >= 0 "
            "AND product_attempt_day IS NOT NULL AND product_attempt_day >= 0 "
            "AND product_daily_attempts BETWEEN 1 AND 5)",
            name="ck_salla_installation_product_quota",
        ),
        CheckConstraint(
            "(last_ai_attempt_epoch IS NULL AND ai_attempt_day IS NULL "
            "AND ai_daily_attempts = 0) OR "
            "(last_ai_attempt_epoch IS NOT NULL AND last_ai_attempt_epoch >= 0 "
            "AND ai_attempt_day IS NOT NULL AND ai_attempt_day >= 0 "
            "AND ai_daily_attempts BETWEEN 1 AND 5)",
            name="ck_salla_installation_ai_quota",
        ),
        CheckConstraint(
            "last_link_attempt_epoch IS NULL OR last_link_attempt_epoch >= 0",
            name="ck_salla_installation_attempt",
        ),
        CheckConstraint(
            "(status = 'pending' AND key_id IS NOT NULL AND ciphertext IS NOT NULL "
            "AND expires_at IS NOT NULL AND expires_at > 0) OR "
            "(status = 'revoked' AND key_id IS NULL AND ciphertext IS NULL "
            "AND expires_at IS NULL)",
            name="ck_salla_installation_state",
        ),
    )

    merchant_id: int = Field(sa_column=Column(BigInteger, primary_key=True))
    status: str = Field(max_length=16)
    key_id: str | None = Field(default=None, max_length=32)
    ciphertext: str | None = Field(
        default=None, repr=False, sa_column=Column(Text, nullable=True)
    )
    expires_at: int | None = Field(
        default=None, sa_column=Column(BigInteger, nullable=True)
    )
    updated_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    last_link_attempt_epoch: int | None = Field(
        default=None, sa_column=Column(BigInteger, nullable=True)
    )
    last_product_attempt_epoch: int | None = Field(
        default=None, sa_column=Column(BigInteger, nullable=True)
    )
    product_attempt_day: int | None = None
    product_daily_attempts: int = 0
    last_ai_attempt_epoch: int | None = Field(
        default=None, sa_column=Column(BigInteger, nullable=True)
    )
    ai_attempt_day: int | None = None
    ai_daily_attempts: int = 0


class SallaSubscriptionReceipt(SQLModel, table=True):
    """Latest observed demo event, never authoritative billing status."""

    __tablename__ = "sallasubscriptionreceipt"
    __table_args__ = (
        CheckConstraint(
            "merchant_id > 0 AND subscription_id > 0 AND item_id > 0",
            name="ck_salla_receipt_ids",
        ),
        CheckConstraint(
            "event_type IN ('app.subscription.started', 'app.subscription.renewed', "
            "'app.subscription.canceled', 'app.subscription.expired')",
            name="ck_salla_receipt_event",
        ),
        CheckConstraint(
            "store_type IN ('demo', 'development')", name="ck_salla_receipt_store"
        ),
        CheckConstraint("period_end > period_start", name="ck_salla_receipt_period"),
    )

    merchant_id: int = Field(sa_column=Column(BigInteger, primary_key=True))
    subscription_id: int = Field(sa_column=Column(BigInteger, nullable=False))
    item_id: int = Field(sa_column=Column(BigInteger, nullable=False))
    event_type: str = Field(max_length=40)
    provider_created_at: str = Field(max_length=19)
    period_start: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False)
    )
    period_end: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False)
    )
    store_type: str = Field(max_length=16)
    fingerprint: str = Field(max_length=64, repr=False)
    has_conflict: bool = False
    received_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class SallaStoreLink(SQLModel, table=True):
    """Unique merchant-to-store association, not a crawl approval or a plan."""

    __tablename__ = "sallastorelink"
    __table_args__ = (UniqueConstraint("store_id", name="uq_salla_link_store"),)

    merchant_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("sallainstallation.merchant_id", ondelete="CASCADE"),
            primary_key=True,
        )
    )
    store_id: uuid.UUID = Field(foreign_key="store.id", ondelete="CASCADE")
    verified_domain: str = Field(max_length=253)
    linked_by_user_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    linked_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class SallaProductSnapshot(SQLModel, table=True):
    """Latest evidence only; no raw provider response, prices or credentials."""

    __tablename__ = "sallaproductsnapshot"
    merchant_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("sallastorelink.merchant_id", ondelete="CASCADE"),
            primary_key=True,
        )
    )
    last_success_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False)
    )
    evidence_json: str = Field(sa_column=Column(Text, nullable=False), repr=False)


class AccountOnboard(SQLModel):
    account_name: str = Field(min_length=1, max_length=120)
    store_name: str = Field(min_length=1, max_length=120)
    store_domain: str = Field(min_length=3, max_length=253)
    platform: Literal["salla"] = "salla"

    @field_validator("store_domain")
    @classmethod
    def validate_store_domain(cls, value: str) -> str:
        return normalize_store_domain(value)

    @field_validator("account_name", "store_name", mode="before")
    @classmethod
    def normalize_names(cls, value: str) -> str:
        return value.strip()


class AccountSummary(SQLModel):
    id: uuid.UUID
    name: str
    plan_id: str
    role: Literal["owner", "member"]
    created_at: datetime


class AccountsPublic(SQLModel):
    data: list[AccountSummary]
    count: int


class StorePublic(SQLModel):
    id: uuid.UUID
    account_id: uuid.UUID
    name: str
    domain: str
    platform: str
    crawl_approved_at: datetime | None
    created_at: datetime


class StoresPublic(SQLModel):
    data: list[StorePublic]
    count: int


class AuditLog(SQLModel, table=True):
    __tablename__ = "auditlog"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    account_id: uuid.UUID | None = Field(
        default=None, foreign_key="account.id", ondelete="CASCADE"
    )
    actor_user_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    action: str = Field(max_length=100)
    resource_type: str = Field(max_length=80)
    resource_id: str | None = Field(default=None, max_length=100)
    created_at: datetime = Field(default_factory=get_datetime_utc)


class AuditLogPublic(SQLModel):
    id: uuid.UUID
    account_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    action: str
    resource_type: str
    resource_id: str | None
    created_at: datetime


class JobRun(SQLModel, table=True):
    __tablename__ = "jobrun"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    task_id: str = Field(unique=True, max_length=100)
    task_name: str = Field(max_length=200)
    status: str = Field(default="queued", max_length=32)
    error_type: str | None = Field(default=None, max_length=200)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class JobRunPublic(SQLModel):
    id: uuid.UUID
    task_id: str
    task_name: str
    status: str
    error_type: str | None
    created_at: datetime
    updated_at: datetime


class AuditReservation(SQLModel, table=True):
    __tablename__ = "auditreservation"
    __table_args__ = (
        Index("ix_auditreservation_account_created", "account_id", "created_at"),
        Index("ix_auditreservation_account_status", "account_id", "status"),
        CheckConstraint(
            "requests_consumed >= 0", name="ck_auditreservation_requests_consumed"
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    account_id: uuid.UUID = Field(foreign_key="account.id", ondelete="CASCADE")
    store_id: uuid.UUID = Field(foreign_key="store.id", ondelete="CASCADE")
    requested_by_user_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    page_limit: int = Field(ge=1)
    status: str = Field(default="reserved", max_length=32)
    approved_domain: str | None = Field(default=None, max_length=253)
    execution_requested_at: datetime | None = None
    lease_expires_at: datetime | None = None
    lease_token: uuid.UUID | None = None
    attempt_count: int = Field(default=0, ge=0)
    requests_consumed: int = Field(default=0, ge=0)
    retryable_failure: bool = False
    last_error_type: str | None = Field(default=None, max_length=200)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class AuditReservationPublic(SQLModel):
    id: uuid.UUID
    account_id: uuid.UUID
    store_id: uuid.UUID
    page_limit: int
    status: str
    created_at: datetime
    execution_requested_at: datetime | None


class AuditCapabilitiesPublic(SQLModel):
    dispatch_enabled: bool
    can_request: bool
    domain_approved: bool
    is_owner: bool
    max_pages: int
    monthly_audits: int


class AuditReservationCreate(SQLModel):
    store_id: uuid.UUID
    page_limit: int = Field(ge=1)


class AuditPage(SQLModel, table=True):
    __tablename__ = "auditpage"
    __table_args__ = (
        UniqueConstraint(
            "audit_reservation_id", "url", name="uq_auditpage_reservation_url"
        ),
        Index("ix_auditpage_reservation", "audit_reservation_id"),
        CheckConstraint("h1_count >= 0", name="ck_auditpage_h1_count"),
        CheckConstraint("response_bytes >= 0", name="ck_auditpage_response_bytes"),
        CheckConstraint("request_count >= 0", name="ck_auditpage_request_count"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    audit_reservation_id: uuid.UUID = Field(
        foreign_key="auditreservation.id", ondelete="CASCADE"
    )
    url: str = Field(max_length=2048)
    status_code: int | None = None
    content_type: str | None = Field(default=None, max_length=200)
    title: str | None = Field(default=None, max_length=1000)
    meta_description: str | None = Field(default=None, max_length=2000)
    h1_count: int = Field(default=0, ge=0)
    canonical_url: str | None = Field(default=None, max_length=2048)
    robots_noindex: bool = False
    response_bytes: int = Field(default=0, ge=0)
    request_count: int = Field(default=1, ge=0)
    discovered_urls: str = Field(default="")
    requested_urls: str = Field(default="")
    error_type: str | None = Field(default=None, max_length=200)
    fetched_at: datetime = Field(default_factory=get_datetime_utc)


class AuditPagePublic(SQLModel):
    id: uuid.UUID
    url: str
    status_code: int | None
    content_type: str | None
    title: str | None
    meta_description: str | None
    h1_count: int
    canonical_url: str | None
    robots_noindex: bool
    response_bytes: int
    request_count: int
    error_type: str | None
    fetched_at: datetime


class AuditFinding(SQLModel, table=True):
    __tablename__ = "auditfinding"
    __table_args__ = (
        Index("ix_auditfinding_reservation", "audit_reservation_id"),
        Index("ix_auditfinding_code", "code"),
        CheckConstraint(
            "severity IN ('critical', 'warning', 'info')",
            name="ck_auditfinding_severity",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    audit_reservation_id: uuid.UUID = Field(
        foreign_key="auditreservation.id", ondelete="CASCADE"
    )
    url: str = Field(max_length=2048)
    code: str = Field(max_length=80)
    severity: str = Field(max_length=16)
    evidence: str = Field(max_length=1000)
    created_at: datetime = Field(default_factory=get_datetime_utc)


class AuditFindingPublic(SQLModel):
    id: uuid.UUID
    url: str
    code: str
    severity: str
    evidence: str
    created_at: datetime


class AuditResultsPublic(SQLModel):
    reservation_id: uuid.UUID
    status: str
    pages: list[AuditPagePublic]
    findings: list[AuditFindingPublic]


class ApplicationError(SQLModel, table=True):
    __tablename__ = "applicationerror"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    path: str = Field(max_length=500)
    error_type: str = Field(max_length=200)
    created_at: datetime = Field(default_factory=get_datetime_utc)


class ApplicationErrorPublic(SQLModel):
    id: uuid.UUID
    path: str
    error_type: str
    created_at: datetime


class Notification(SQLModel, table=True):
    __tablename__ = "notification"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    account_id: uuid.UUID = Field(foreign_key="account.id", ondelete="CASCADE")
    user_id: uuid.UUID = Field(foreign_key="user.id", ondelete="CASCADE")
    title: str = Field(max_length=160)
    body: str = Field(max_length=1000)
    read_at: datetime | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)
