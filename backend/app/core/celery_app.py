from typing import Any

from celery import Celery
from celery.signals import (
    before_task_publish,
    task_failure,
    task_postrun,
    task_prerun,
)
from sqlmodel import Session, select

from app.core.config import audit_dispatch_enabled, settings
from app.core.db import engine
from app.models import JobRun, get_datetime_utc

celery_app = Celery(
    "rooz_seo",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.tasks.audit"],
)
celery_app.conf.update(
    accept_content=["json"],
    task_serializer="json",
    result_serializer="json",
    task_track_started=True,
    result_expires=3600,
    broker_connection_retry_on_startup=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_default_queue="rooz-seo",
    beat_schedule=(
        {
            "audit-recovery": {
                "task": "audit.recover_expired_leases",
                "schedule": 15.0,
            }
        }
        if audit_dispatch_enabled()
        else {}
    ),
)


def _record_job(
    task_id: str | None,
    task_name: str,
    status: str,
    error_type: str | None = None,
) -> None:
    if not task_id:
        return
    with Session(engine) as session:
        job = session.exec(select(JobRun).where(JobRun.task_id == task_id)).first()
        if job is None:
            job = JobRun(task_id=task_id, task_name=task_name, status=status)
        else:
            job.status = status
            job.updated_at = get_datetime_utc()
        job.error_type = error_type
        session.add(job)
        session.commit()


def record_published_task(
    sender: str | None = None,
    headers: dict[str, Any] | None = None,
    **_: object,
) -> None:
    task_id = headers.get("id") if headers else None
    _record_job(task_id, sender or "unknown", "queued")


def record_started_task(
    sender: object = None, task_id: str | None = None, **_: object
) -> None:
    _record_job(task_id, getattr(sender, "name", "unknown"), "running")


def record_finished_task(
    sender: object = None,
    task_id: str | None = None,
    state: str | None = None,
    **_: object,
) -> None:
    status = "failed" if state == "FAILURE" else "completed"
    _record_job(task_id, getattr(sender, "name", "unknown"), status)


def record_failed_task(
    sender: object = None,
    task_id: str | None = None,
    exception: BaseException | None = None,
    **_: object,
) -> None:
    _record_job(
        task_id,
        getattr(sender, "name", "unknown"),
        "failed",
        type(exception).__name__ if exception else "TaskError",
    )


before_task_publish.connect(record_published_task)
task_prerun.connect(record_started_task)
task_postrun.connect(record_finished_task)
task_failure.connect(record_failed_task)
