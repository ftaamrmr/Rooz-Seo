import uuid

from app.core.celery_app import celery_app
from app.core.config import audit_dispatch_enabled
from app.services.audit_execution import execute_audit, recover_expired_audit_leases


def execute_audit_reservation(reservation_id: str) -> None:
    if audit_dispatch_enabled():
        execute_audit(uuid.UUID(reservation_id))


def recover_expired_leases() -> int:
    if not audit_dispatch_enabled():
        return 0
    reservation_ids = recover_expired_audit_leases()
    for reservation_id in reservation_ids:
        # Recovery timestamps the reservation before publishing. If publishing
        # fails, the database will make it eligible again after its cooldown.
        celery_app.send_task(
            "audit.execute_reservation",
            args=[str(reservation_id)],
            retry=False,
        )
    return len(reservation_ids)


celery_app.task(name="audit.execute_reservation", soft_time_limit=930, time_limit=960)(
    execute_audit_reservation
)
celery_app.task(name="audit.recover_expired_leases")(recover_expired_leases)
