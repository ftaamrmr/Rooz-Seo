import uuid

from app.core.celery_app import celery_app
from app.services.audit_execution import (
    execute_audit,
    recover_expired_audit_leases,
)


@celery_app.task(name="audit.execute_reservation")
def execute_audit_reservation(reservation_id: str) -> None:
    execute_audit(uuid.UUID(reservation_id))


@celery_app.task(name="audit.recover_expired_leases")
def recover_expired_leases() -> int:
    reservation_ids = recover_expired_audit_leases()
    for reservation_id in reservation_ids:
        celery_app.send_task(
            "audit.execute_reservation",
            args=[str(reservation_id)],
        )
    return len(reservation_ids)
