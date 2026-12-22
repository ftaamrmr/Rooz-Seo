import uuid
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import col, func, select

from app.api.deps import CurrentUser, SessionDep
from app.core.config import audit_dispatch_enabled, settings
from app.models import (
    Account,
    AccountMembership,
    AccountOnboard,
    AccountPlanUsagePublic,
    AccountsPublic,
    AccountSummary,
    AuditCapabilitiesPublic,
    AuditFinding,
    AuditFindingPublic,
    AuditLog,
    AuditLogPublic,
    AuditPage,
    AuditPagePublic,
    AuditReservation,
    AuditReservationCreate,
    AuditReservationPublic,
    AuditResultsPublic,
    Store,
    StoreCreate,
    StorePublic,
    StoresPublic,
    SubscriptionPlan,
    User,
    get_datetime_utc,
)
from app.services.audit_admission import (
    audit_month_bounds,
    audit_page_cap,
    reserve_audit,
)

router = APIRouter(tags=["accounts"])


def validate_membership_role(value: str) -> Literal["owner", "member"]:
    if value == "owner":
        return "owner"
    if value == "member":
        return "member"
    raise RuntimeError("Account membership has an invalid role")


def require_membership(
    session: SessionDep, current_user: CurrentUser, account_id: uuid.UUID
) -> AccountMembership:
    membership = session.exec(
        select(AccountMembership).where(
            AccountMembership.account_id == account_id,
            AccountMembership.user_id == current_user.id,
        )
    ).first()
    if membership is None:
        raise HTTPException(status_code=404, detail="Account not found")
    return membership


def add_audit_log(
    session: SessionDep,
    *,
    account_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    action: str,
    resource_type: str,
    resource_id: uuid.UUID,
) -> None:
    session.add(
        AuditLog(
            account_id=account_id,
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id),
        )
    )


@router.get("/accounts", response_model=AccountsPublic)
def list_accounts(session: SessionDep, current_user: CurrentUser) -> AccountsPublic:
    memberships = session.exec(
        select(AccountMembership)
        .where(AccountMembership.user_id == current_user.id)
        .order_by(col(AccountMembership.created_at))
    ).all()
    summaries = []
    for membership in memberships:
        account = session.get(Account, membership.account_id)
        if account is not None:
            summaries.append(
                AccountSummary(
                    id=account.id,
                    name=account.name,
                    plan_id=account.plan_id,
                    role=validate_membership_role(membership.role),
                    created_at=account.created_at,
                )
            )
    return AccountsPublic(data=summaries, count=len(summaries))


@router.get(
    "/accounts/{account_id}/plan-usage",
    response_model=AccountPlanUsagePublic,
    include_in_schema=False,
)
def read_plan_usage(
    account_id: uuid.UUID, session: SessionDep, current_user: CurrentUser
) -> AccountPlanUsagePublic:
    require_membership(session, current_user, account_id)
    account = session.get(Account, account_id)
    plan = session.get(SubscriptionPlan, account.plan_id) if account else None
    if plan is None:
        raise HTTPException(status_code=404, detail="Account not found")
    start, end = audit_month_bounds(get_datetime_utc())
    stores = session.exec(
        select(func.count()).select_from(Store).where(Store.account_id == account_id)
    ).one()
    audits = session.exec(
        select(func.count())
        .select_from(AuditReservation)
        .where(
            AuditReservation.account_id == account_id,
            AuditReservation.created_at >= start,
            AuditReservation.created_at < end,
        )
    ).one()
    active = session.exec(
        select(func.count())
        .select_from(AuditReservation)
        .where(
            AuditReservation.account_id == account_id,
            col(AuditReservation.status).in_(("reserved", "running")),
        )
    ).one()
    return AccountPlanUsagePublic(
        plan_id=plan.id,
        plan_name=plan.name,
        stores_used=stores,
        stores_limit=plan.max_stores,
        audits_used=audits,
        audits_limit=plan.monthly_audits,
        audits_remaining=max(0, plan.monthly_audits - audits),
        active_audits=active,
        concurrent_limit=min(
            plan.max_concurrent_audits, settings.AUDIT_MAX_CONCURRENT_PER_ACCOUNT
        ),
        max_audit_pages=audit_page_cap(plan),
        period_end=end,
    )


@router.post(
    "/accounts/onboard",
    response_model=StorePublic,
    status_code=status.HTTP_201_CREATED,
)
def onboard_account(
    *, session: SessionDep, current_user: CurrentUser, onboarding: AccountOnboard
) -> Any:
    locked_user = session.exec(
        select(User).where(User.id == current_user.id).with_for_update()
    ).first()
    if locked_user is None:
        raise HTTPException(status_code=404, detail="User not found")
    account_count = session.exec(
        select(func.count())
        .select_from(AccountMembership)
        .where(AccountMembership.user_id == current_user.id)
    ).one()
    if account_count >= settings.MAX_ACCOUNTS_PER_USER:
        raise HTTPException(
            status_code=409,
            detail="Your account has reached its account-creation limit",
        )

    account = Account(name=onboarding.account_name.strip())
    store = Store(
        account_id=account.id,
        name=onboarding.store_name.strip(),
        domain=onboarding.store_domain,
        platform=onboarding.platform,
    )
    session.add(account)
    session.add(
        AccountMembership(account_id=account.id, user_id=current_user.id, role="owner")
    )
    session.add(store)
    add_audit_log(
        session,
        account_id=account.id,
        actor_user_id=current_user.id,
        action="account.onboarded",
        resource_type="store",
        resource_id=store.id,
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="This store domain is already registered"
        )
    session.refresh(store)
    return store


@router.get("/stores", response_model=StoresPublic)
def list_stores(session: SessionDep, current_user: CurrentUser) -> StoresPublic:
    statement = (
        select(Store)
        .join(
            AccountMembership,
            col(AccountMembership.account_id) == col(Store.account_id),
        )
        .where(AccountMembership.user_id == current_user.id)
        .order_by(col(Store.created_at).desc())
    )
    stores = list(session.exec(statement).all())
    return StoresPublic(
        data=[StorePublic.model_validate(store) for store in stores],
        count=len(stores),
    )


@router.post(
    "/accounts/{account_id}/stores",
    response_model=StorePublic,
    status_code=status.HTTP_201_CREATED,
)
def create_store(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    account_id: uuid.UUID,
    store_in: StoreCreate,
) -> Any:
    membership = require_membership(session, current_user, account_id)
    if membership.role != "owner":
        raise HTTPException(
            status_code=403, detail="Only account owners can add stores"
        )

    account = session.exec(
        select(Account).where(Account.id == account_id).with_for_update()
    ).first()
    plan = session.get(SubscriptionPlan, account.plan_id) if account else None
    if account is None or plan is None:
        raise HTTPException(status_code=404, detail="Account not found")

    store_count = session.exec(
        select(func.count()).select_from(Store).where(Store.account_id == account_id)
    ).one()
    if store_count >= plan.max_stores:
        raise HTTPException(
            status_code=409,
            detail="Your current plan has reached its store limit",
        )

    store = Store(
        account_id=account_id,
        name=store_in.name.strip(),
        domain=store_in.domain,
        platform=store_in.platform,
    )
    session.add(store)
    try:
        session.flush()
        add_audit_log(
            session,
            account_id=account_id,
            actor_user_id=current_user.id,
            action="store.created",
            resource_type="store",
            resource_id=store.id,
        )
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="This store domain is already registered"
        )
    session.refresh(store)
    return store


@router.get("/accounts/{account_id}/audit-logs", response_model=list[AuditLogPublic])
def list_account_audit_logs(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    account_id: uuid.UUID,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> list[AuditLog]:
    require_membership(session, current_user, account_id)
    return list(
        session.exec(
            select(AuditLog)
            .where(AuditLog.account_id == account_id)
            .order_by(col(AuditLog.created_at).desc())
            .offset(skip)
            .limit(limit)
        ).all()
    )


@router.get(
    "/accounts/{account_id}/stores/{store_id}/audit-capabilities",
    response_model=AuditCapabilitiesPublic,
)
def get_audit_capabilities(
    account_id: uuid.UUID,
    store_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> AuditCapabilitiesPublic:
    membership = require_membership(session, current_user, account_id)
    store = session.exec(
        select(Store).where(Store.id == store_id, Store.account_id == account_id)
    ).first()
    account = session.get(Account, account_id)
    if store is None or account is None:
        raise HTTPException(status_code=404, detail="Store not found")
    plan = session.get(SubscriptionPlan, account.plan_id)
    max_pages = audit_page_cap(plan) if plan else 0
    monthly_audits = plan.monthly_audits if plan else 0
    dispatch_enabled = audit_dispatch_enabled()
    domain_approved = (
        store.crawl_approved_at is not None
        and store.crawl_approved_domain == store.domain
    )
    is_owner = membership.role == "owner"
    return AuditCapabilitiesPublic(
        dispatch_enabled=dispatch_enabled,
        can_request=(
            dispatch_enabled
            and domain_approved
            and is_owner
            and max_pages > 0
            and monthly_audits > 0
        ),
        domain_approved=domain_approved,
        is_owner=is_owner,
        max_pages=max_pages,
        monthly_audits=monthly_audits,
    )


@router.post(
    "/accounts/{account_id}/audit-reservations",
    response_model=AuditReservationPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_audit_reservation(
    account_id: uuid.UUID,
    body: AuditReservationCreate,
    session: SessionDep,
    current_user: CurrentUser,
) -> AuditReservation:
    require_membership(session, current_user, account_id)
    return reserve_audit(
        session,
        account_id=account_id,
        store_id=body.store_id,
        requested_by_user_id=current_user.id,
        page_limit=body.page_limit,
    )


@router.delete(
    "/accounts/{account_id}/audit-reservations/{reservation_id}",
    response_model=AuditReservationPublic,
)
def cancel_audit_reservation(
    account_id: uuid.UUID,
    reservation_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> AuditReservation:
    membership = require_membership(session, current_user, account_id)
    if membership.role != "owner":
        raise HTTPException(
            status_code=403, detail="Only account owners can cancel audits"
        )
    session.exec(select(func.pg_advisory_xact_lock(724810624)))
    session.exec(
        select(Account).where(Account.id == account_id).with_for_update()
    ).first()
    reservation = session.exec(
        select(AuditReservation)
        .where(
            AuditReservation.id == reservation_id,
            AuditReservation.account_id == account_id,
        )
        .with_for_update()
    ).first()
    if reservation is None:
        raise HTTPException(status_code=404, detail="Audit reservation not found")
    if reservation.status != "reserved":
        raise HTTPException(
            status_code=409, detail="Audit reservation cannot be cancelled"
        )
    reservation.status = "cancelled"
    reservation.execution_requested_at = None
    reservation.retryable_failure = False
    reservation.updated_at = get_datetime_utc()
    session.add(reservation)
    session.commit()
    session.refresh(reservation)
    return reservation


@router.get(
    "/accounts/{account_id}/audit-reservations",
    response_model=list[AuditReservationPublic],
)
def list_audit_reservations(
    account_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
    store_id: uuid.UUID | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[AuditReservation]:
    require_membership(session, current_user, account_id)
    statement = select(AuditReservation).where(
        AuditReservation.account_id == account_id
    )
    if store_id is not None:
        statement = statement.where(AuditReservation.store_id == store_id)
    return list(
        session.exec(
            statement.order_by(
                col(AuditReservation.created_at).desc(), col(AuditReservation.id)
            )
            .offset(skip)
            .limit(limit)
        ).all()
    )


@router.get(
    "/accounts/{account_id}/audit-reservations/{reservation_id}/results",
    response_model=AuditResultsPublic,
)
def get_audit_results(
    account_id: uuid.UUID,
    reservation_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> AuditResultsPublic:
    require_membership(session, current_user, account_id)
    reservation = session.exec(
        select(AuditReservation).where(
            AuditReservation.id == reservation_id,
            AuditReservation.account_id == account_id,
        )
    ).first()
    if reservation is None:
        raise HTTPException(status_code=404, detail="Audit reservation not found")
    pages = session.exec(
        select(AuditPage)
        .where(AuditPage.audit_reservation_id == reservation.id)
        .order_by(col(AuditPage.fetched_at), col(AuditPage.id))
    ).all()
    findings = session.exec(
        select(AuditFinding)
        .where(AuditFinding.audit_reservation_id == reservation.id)
        .order_by(col(AuditFinding.created_at), col(AuditFinding.id))
    ).all()
    return AuditResultsPublic(
        reservation_id=reservation.id,
        status=reservation.status,
        pages=[AuditPagePublic.model_validate(page) for page in pages],
        findings=[AuditFindingPublic.model_validate(finding) for finding in findings],
    )
