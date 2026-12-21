import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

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


def test_dispatch_tasks_are_registered_and_disabled_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.celery_app import celery_app
    from app.core.config import settings
    from app.tasks import audit

    monkeypatch.setattr(settings, "AUDIT_DISPATCH_ENABLED", False)
    execute = Mock()
    recover = Mock()
    monkeypatch.setattr(audit, "execute_audit", execute)
    monkeypatch.setattr(audit, "recover_expired_audit_leases", recover)
    audit.execute_audit_reservation(str(uuid.uuid4()))
    assert audit.recover_expired_leases() == 0
    execute.assert_not_called()
    recover.assert_not_called()
    assert "audit.execute_reservation" in celery_app.tasks
    assert "audit.recover_expired_leases" in celery_app.tasks


def test_dispatch_uses_reservation_ids_and_separate_flags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import settings
    from app.tasks import audit

    for name in (
        "AUDIT_DISPATCH_ENABLED",
        "AUDIT_RESERVATIONS_ENABLED",
        "AUDIT_CRAWLING_ENABLED",
    ):
        monkeypatch.setattr(settings, name, True)
    reservation_id = uuid.uuid4()
    execute = Mock()
    recover = Mock(return_value=[reservation_id])
    publish = Mock()
    monkeypatch.setattr(audit, "execute_audit", execute)
    monkeypatch.setattr(audit, "recover_expired_audit_leases", recover)
    monkeypatch.setattr(audit.celery_app, "send_task", publish)
    audit.execute_audit_reservation(str(reservation_id))
    execute.assert_called_once_with(reservation_id)
    assert audit.recover_expired_leases() == 1
    publish.assert_called_once_with(
        "audit.execute_reservation", args=[str(reservation_id)], retry=False
    )
    publish.side_effect = RuntimeError("broker unavailable")
    with pytest.raises(RuntimeError, match="broker unavailable"):
        audit.recover_expired_leases()
