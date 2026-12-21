import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import col, func, select

from app.api.deps import CurrentUser, SessionDep, get_current_active_superuser
from app.models import (
    Account,
    ApplicationError,
    ApplicationErrorPublic,
    AuditLog,
    AuditLogPublic,
    JobRun,
    JobRunPublic,
    Store,
    StorePublic,
    SubscriptionPlan,
    SubscriptionPlanUpdate,
    User,
    UserPublic,
    UsersPublic,
    get_datetime_utc,
)

router = APIRouter(
    prefix="/admin",
    tags=["platform-admin"],
    dependencies=[Depends(get_current_active_superuser)],
)


def locked_store(session: SessionDep, store_id: uuid.UUID) -> Store:
    session.exec(select(func.pg_advisory_xact_lock(724810624)))
    account_id = session.exec(
        select(Store.account_id).where(Store.id == store_id)
    ).first()
    if account_id is None:
        raise HTTPException(status_code=404, detail="Store not found")
    session.exec(
        select(Account).where(Account.id == account_id).with_for_update()
    ).first()
    store = session.exec(
        select(Store).where(Store.id == store_id).with_for_update()
    ).first()
    if store is None:
        raise HTTPException(status_code=404, detail="Store not found")
    return store


@router.get("/users", response_model=UsersPublic)
def list_users(
    session: SessionDep,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> Any:
    count = session.exec(select(func.count()).select_from(User)).one()
    users = session.exec(
        select(User).order_by(col(User.created_at).desc()).offset(skip).limit(limit)
    ).all()
    return UsersPublic(
        data=[UserPublic.model_validate(user) for user in users], count=count
    )


@router.get("/stores", response_model=list[StorePublic])
def list_stores(
    session: SessionDep,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> list[Store]:
    return list(
        session.exec(
            select(Store)
            .order_by(col(Store.created_at).desc())
            .offset(skip)
            .limit(limit)
        ).all()
    )


@router.post("/stores/{store_id}/crawl-approval", response_model=StorePublic)
def approve_store_crawling(
    store_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> Store:
    store = locked_store(session, store_id)
    if store.crawl_approved_at is None or store.crawl_approved_domain != store.domain:
        store.crawl_approved_at = get_datetime_utc()
        store.crawl_approved_domain = store.domain
        store.crawl_approved_by_user_id = current_user.id
        session.add(store)
        session.add(
            AuditLog(
                account_id=store.account_id,
                actor_user_id=current_user.id,
                action="store.crawl_approved",
                resource_type="store",
                resource_id=str(store.id),
            )
        )
        session.commit()
        session.refresh(store)
    return store


@router.delete("/stores/{store_id}/crawl-approval", response_model=StorePublic)
def revoke_store_crawling_approval(
    store_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> Store:
    store = locked_store(session, store_id)
    if store.crawl_approved_at is not None:
        store.crawl_approved_at = None
        store.crawl_approved_domain = None
        store.crawl_approved_by_user_id = None
        session.add(store)
        session.add(
            AuditLog(
                account_id=store.account_id,
                actor_user_id=current_user.id,
                action="store.crawl_approval_revoked",
                resource_type="store",
                resource_id=str(store.id),
            )
        )
        session.commit()
        session.refresh(store)
    return store


@router.get("/plans", response_model=list[SubscriptionPlan])
def list_plans(session: SessionDep) -> list[SubscriptionPlan]:
    return list(
        session.exec(select(SubscriptionPlan).order_by(SubscriptionPlan.name)).all()
    )


@router.patch("/plans/{plan_id}", response_model=SubscriptionPlan)
def update_plan(
    plan_id: str,
    plan_in: SubscriptionPlanUpdate,
    session: SessionDep,
    current_user: CurrentUser,
) -> SubscriptionPlan:
    session.exec(select(func.pg_advisory_xact_lock(724810624)))
    plan = session.exec(
        select(SubscriptionPlan).where(SubscriptionPlan.id == plan_id).with_for_update()
    ).first()
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    plan.sqlmodel_update(plan_in.model_dump(exclude_unset=True))
    session.add(plan)
    session.add(
        AuditLog(
            actor_user_id=current_user.id,
            action="plan.limits_updated",
            resource_type="subscriptionplan",
            resource_id=plan.id,
        )
    )
    session.commit()
    session.refresh(plan)
    return plan


@router.get("/jobs", response_model=list[JobRunPublic])
def list_jobs(
    session: SessionDep,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> list[JobRun]:
    return list(
        session.exec(
            select(JobRun)
            .order_by(col(JobRun.created_at).desc())
            .offset(skip)
            .limit(limit)
        ).all()
    )


@router.get("/errors", response_model=list[ApplicationErrorPublic])
def list_errors(
    session: SessionDep,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> list[ApplicationError]:
    return list(
        session.exec(
            select(ApplicationError)
            .order_by(col(ApplicationError.created_at).desc())
            .offset(skip)
            .limit(limit)
        ).all()
    )


@router.get("/audit-logs", response_model=list[AuditLogPublic])
def list_audit_logs(
    session: SessionDep,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> list[AuditLog]:
    return list(
        session.exec(
            select(AuditLog)
            .order_by(col(AuditLog.created_at).desc())
            .offset(skip)
            .limit(limit)
        ).all()
    )
