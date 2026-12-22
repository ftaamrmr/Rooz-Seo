"""Opt-in, single-merchant lifecycle ingress; never an entitlement endpoint."""

from dataclasses import dataclass, field

import anyio
from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.api.deps import SessionDep
from app.core.config import settings
from app.models import get_datetime_utc
from app.services.salla_events import MAX_EVENT_BYTES, SallaEventError
from app.services.salla_installations import stage_signed_event
from app.services.salla_vault import SallaCredentialVault, SallaVaultError

router = APIRouter(prefix="/salla/demo", tags=["salla-demo"])


@dataclass(frozen=True, slots=True)
class DemoIngress:
    merchant_id: int
    secret: bytes = field(repr=False)
    vault: SallaCredentialVault = field(repr=False)


def _configuration() -> DemoIngress:
    if not settings.SALLA_DEMO_ENABLED:
        raise HTTPException(404, "Not found")
    merchant = settings.SALLA_DEMO_MERCHANT_ID
    secret = settings.SALLA_WEBHOOK_SECRET
    keyring = settings.SALLA_VAULT_KEYS
    active = settings.SALLA_VAULT_ACTIVE_KEY_ID
    if merchant is None or secret is None or keyring is None or active is None:
        raise HTTPException(503, "Demo ingress unavailable")
    raw_secret = secret.get_secret_value()
    if (
        not 16 <= len(raw_secret.encode("utf-8")) <= 1024
        or raw_secret == settings.SECRET_KEY
        or raw_secret.lower().startswith(("replace_with_", "changethis"))
    ):
        raise HTTPException(503, "Demo ingress unavailable")
    try:
        vault = SallaCredentialVault(keyring.get_secret_value(), active)
    except SallaVaultError:
        raise HTTPException(503, "Demo ingress unavailable") from None
    return DemoIngress(merchant, raw_secret.encode("utf-8"), vault)


def _single_header(request: Request, name: str) -> str:
    values = request.headers.getlist(name)
    if len(values) != 1:
        raise HTTPException(400, "Malformed event headers")
    return values[0]


async def _bounded_body(request: Request) -> bytes:
    content_type = _single_header(request, "content-type")
    if content_type.split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Unsupported event content")
    encodings = request.headers.getlist("content-encoding")
    if encodings and [value.lower() for value in encodings] != ["identity"]:
        raise HTTPException(415, "Unsupported event encoding")
    lengths = request.headers.getlist("content-length")
    if lengths:
        if (
            len(lengths) != 1
            or not lengths[0].isascii()
            or not lengths[0].isdigit()
            or len(lengths[0]) > 10
        ):
            raise HTTPException(400, "Malformed event headers")
        if int(lengths[0]) > MAX_EVENT_BYTES:
            raise HTTPException(413, "Event too large")
    output = bytearray()
    try:
        with anyio.fail_after(5):
            async for chunk in request.stream():
                if len(output) + len(chunk) > MAX_EVENT_BYTES:
                    raise HTTPException(413, "Event too large")
                output.extend(chunk)
    except TimeoutError, ClientDisconnect:
        raise HTTPException(400, "Incomplete event") from None
    return bytes(output)


# Hidden from generated merchant clients: this is a provider callback only.
@router.post("/webhook", include_in_schema=False, status_code=204)
async def demo_webhook(request: Request, session: SessionDep) -> Response:
    config = _configuration()
    strategy = _single_header(request, "x-salla-security-strategy")
    signature = _single_header(request, "x-salla-signature")
    raw = await _bounded_body(request)

    def persist() -> None:
        try:
            stage_signed_event(
                session,
                raw,
                security_strategy=strategy,
                signature=signature,
                secret=config.secret,
                now_epoch=int(get_datetime_utc().timestamp()),
                vault=config.vault,
                expected_merchant_id=config.merchant_id,
            )
            session.commit()
        except SallaEventError:
            session.rollback()
            raise HTTPException(400, "Invalid or unsupported event") from None
        except SallaVaultError, SQLAlchemyError:
            session.rollback()
            raise HTTPException(503, "Demo ingress unavailable") from None

    await run_in_threadpool(persist)
    return Response(status_code=204)
