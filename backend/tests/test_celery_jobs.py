import uuid
from types import SimpleNamespace

from sqlmodel import Session, select

from app.core.celery_app import (
    record_failed_task,
    record_finished_task,
    record_published_task,
    record_started_task,
)
from app.core.db import engine
from app.models import JobRun


def test_celery_signals_persist_job_lifecycle() -> None:
    task_id = str(uuid.uuid4())
    task = SimpleNamespace(name="audits.placeholder")

    record_published_task(sender=task.name, headers={"id": task_id})
    record_started_task(sender=task, task_id=task_id)
    record_finished_task(sender=task, task_id=task_id, state="SUCCESS")
    record_failed_task(
        sender=task,
        task_id=task_id,
        exception=RuntimeError("sensitive exception details are not persisted"),
    )

    with Session(engine) as session:
        job = session.exec(select(JobRun).where(JobRun.task_id == task_id)).one()
        assert job.task_name == task.name
        assert job.status == "failed"
        assert job.error_type == "RuntimeError"
        session.delete(job)
        session.commit()


def test_celery_signals_ignore_missing_task_ids() -> None:
    record_published_task(sender="audits.placeholder", headers=None)
    record_started_task(sender=None, task_id=None)
    record_finished_task(sender=None, task_id=None, state="SUCCESS")
    record_failed_task(sender=None, task_id=None, exception=None)
