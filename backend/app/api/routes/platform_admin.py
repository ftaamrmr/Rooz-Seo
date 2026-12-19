from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlmodel import col, func, select

from app.api.deps import SessionDep, get_current_active_superuser
from app.models import (
    ApplicationError,
    ApplicationErrorPublic,
    AuditLog,
    AuditLogPublic,
    JobRun,
    JobRunPublic,
    Store,
    StorePublic,
    SubscriptionPlan,
    User,
    UserPublic,
    UsersPublic,
)

router = APIRouter(
    prefix="/admin",
    tags=["platform-admin"],
    dependencies=[Depends(get_current_active_superuser)],
)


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


@router.get("/plans", response_model=list[SubscriptionPlan])
def list_plans(session: SessionDep) -> list[SubscriptionPlan]:
    return list(
        session.exec(select(SubscriptionPlan).order_by(SubscriptionPlan.name)).all()
    )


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
