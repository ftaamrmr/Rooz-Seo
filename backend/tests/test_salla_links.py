import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta

import pytest
from sqlmodel import Session, SQLModel, create_engine, select

from app.models import (
    Account,
    AccountMembership,
    AuditLog,
    SallaInstallation,
    SallaStoreLink,
    Store,
    SubscriptionPlan,
    User,
    get_datetime_utc,
)
from app.services.salla_identity import SallaIdentity
from app.services.salla_links import (
    SallaLinkAccessError,
    SallaLinkAttempt,
    SallaLinkError,
    SallaLinkRateLimit,
    begin_link,
    finish_link,
)


@dataclass
class LinkFixture:
    session: Session
    account: uuid.UUID
    store: uuid.UUID
    owner: uuid.UUID
    member: uuid.UUID

    def begin(
        self,
        *,
        user: uuid.UUID | None = None,
        store: uuid.UUID | None = None,
        merchant: int = 123,
    ) -> SallaLinkAttempt:
        return begin_link(
            self.session,
            account_id=self.account,
            store_id=store or self.store,
            user_id=user or self.owner,
            merchant_id=merchant,
        )


@pytest.fixture
def link_db() -> Iterator[LinkFixture]:
    # Isolated, disposable in-memory database; CI separately applies the
    # PostgreSQL migration and tests the actual PostgreSQL row constraints.
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        owner = User(email="owner@example.com", hashed_password="synthetic")
        member = User(email="member@example.com", hashed_password="synthetic")
        plan = SubscriptionPlan(id="free", name="Free", max_stores=2, monthly_audits=0)
        account = Account(name="Demo")
        store = Store(account_id=account.id, name="Demo", domain="demo.example.com")
        session.add_all([owner, member, plan, account, store])
        session.add_all(
            [
                AccountMembership(
                    account_id=account.id, user_id=owner.id, role="owner"
                ),
                AccountMembership(
                    account_id=account.id, user_id=member.id, role="member"
                ),
                SallaInstallation(
                    merchant_id=123,
                    status="pending",
                    key_id="test",
                    ciphertext="synthetic-encrypted",
                    expires_at=int(get_datetime_utc().timestamp()) + 600,
                ),
            ]
        )
        session.commit()
        yield LinkFixture(session, account.id, store.id, owner.id, member.id)
    engine.dispose()


def proof(
    merchant: int = 123, domain: str = "demo.example.com", *, expired: bool = False
) -> SallaIdentity:
    return SallaIdentity(
        merchant,
        42,
        domain,
        get_datetime_utc() + timedelta(seconds=-1 if expired else 180),
    )


def test_successful_and_idempotent_link(link_db: LinkFixture) -> None:
    attempt = link_db.begin()
    finish_link(link_db.session, attempt, proof())
    link_db.session.commit()
    finish_link(link_db.session, attempt, proof())
    link_db.session.commit()
    link = link_db.session.get(SallaStoreLink, 123)
    assert link is not None and link.store_id == link_db.store
    store = link_db.session.get(Store, link_db.store)
    assert store is not None and store.crawl_approved_at is None
    account = link_db.session.get(Account, link_db.account)
    assert account is not None and account.plan_id == "free"
    assert len(link_db.session.exec(select(AuditLog)).all()) == 1


def test_owner_authorization_and_throttle(link_db: LinkFixture) -> None:
    for user, store in [
        (link_db.member, link_db.store),
        (uuid.uuid4(), link_db.store),
        (link_db.owner, uuid.uuid4()),
    ]:
        with pytest.raises(SallaLinkAccessError):
            link_db.begin(user=user, store=store)
        link_db.session.rollback()
    link_db.begin()
    with pytest.raises(SallaLinkRateLimit):
        link_db.begin()


@pytest.mark.parametrize(
    "merchant,domain,expired",
    [
        (456, "demo.example.com", False),
        (123, "other.example.com", False),
        (123, "demo.example.com", True),
    ],
)
def test_mismatched_or_expired_identity(
    link_db: LinkFixture, merchant: int, domain: str, expired: bool
) -> None:
    attempt = link_db.begin()
    with pytest.raises(SallaLinkError):
        finish_link(link_db.session, attempt, proof(merchant, domain, expired=expired))
    assert link_db.session.get(SallaStoreLink, 123) is None


@pytest.mark.parametrize(
    "change", ["domain", "role", "user", "token", "revoked", "superseded", "timeout"]
)
def test_authorization_changes_during_io(
    link_db: LinkFixture, change: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    attempt = link_db.begin()
    db = link_db.session
    if change == "domain":
        store = db.get_one(Store, link_db.store)
        store.domain = "other.example.com"
        db.add(store)
    elif change == "role":
        membership = db.exec(
            select(AccountMembership).where(AccountMembership.user_id == link_db.owner)
        ).one()
        membership.role = "member"
        db.add(membership)
    elif change == "user":
        user = db.get_one(User, link_db.owner)
        user.is_active = False
        db.add(user)
    else:
        installation = db.get_one(SallaInstallation, 123)
        if change == "token":
            installation.ciphertext = "changed-ciphertext"
        elif change == "revoked":
            installation.status = "revoked"
            installation.ciphertext = None
            installation.key_id = None
            installation.expires_at = None
        elif change == "superseded":
            installation.last_link_attempt_epoch = attempt.started_epoch + 1
        else:
            future = get_datetime_utc() + timedelta(seconds=61)
            monkeypatch.setattr(
                "app.services.salla_links.get_datetime_utc", lambda: future
            )
        db.add(installation)
    db.commit()
    with pytest.raises(SallaLinkError):
        finish_link(db, attempt, proof())
    assert db.get(SallaStoreLink, 123) is None


def test_unique_store_and_merchant(link_db: LinkFixture) -> None:
    attempt = link_db.begin()
    db = link_db.session
    finish_link(db, attempt, proof())
    db.commit()
    other = Store(account_id=link_db.account, name="Other", domain="other.example.com")
    db.add(other)
    db.add(
        SallaInstallation(
            merchant_id=456,
            status="pending",
            key_id="test",
            ciphertext="synthetic",
            expires_at=int(get_datetime_utc().timestamp()) + 600,
        )
    )
    db.commit()
    with pytest.raises(SallaLinkError):
        link_db.begin(store=other.id)
    db.rollback()
    with pytest.raises(SallaLinkError):
        link_db.begin(merchant=456)


def test_missing_or_expired_installation(link_db: LinkFixture) -> None:
    with pytest.raises(SallaLinkError):
        link_db.begin(merchant=999)
    link_db.session.rollback()
    row = link_db.session.get_one(SallaInstallation, 123)
    row.expires_at = int(get_datetime_utc().timestamp()) - 1
    link_db.session.add(row)
    link_db.session.commit()
    with pytest.raises(SallaLinkError):
        link_db.begin()
