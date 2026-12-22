"""Opt-in, single-merchant lifecycle ingress; never an entitlement endpoint."""

import json
import uuid
from dataclasses import dataclass, field

import anyio
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.api.deps import CurrentUser, SessionDep
from app.core.config import settings
from app.models import get_datetime_utc
from app.services.salla_ai_draft import begin_draft, recheck_draft
from app.services.salla_events import MAX_EVENT_BYTES, MAX_TOKEN_LENGTH, SallaEventError
from app.services.salla_identity import (
    SallaIdentityError,
    _valid_token,
    verify_authorized_merchant,
    verify_store_identity,
)
from app.services.salla_installations import stage_signed_event
from app.services.salla_links import (
    SallaLinkAccessError,
    SallaLinkError,
    SallaLinkRateLimit,
    begin_link,
    finish_link,
)
from app.services.salla_products import (
    MAX_DEMO_PAGES,
    SallaProductError,
    audit_product_catalog,
    audit_product_page,
)
from app.services.salla_remote import (
    DeadlineIdentityTransport,
    DeadlineProductTransport,
)
from app.services.salla_sync import (
    ProductSnapshotPublic,
    begin_sync,
    decrypt_current,
    finish_sync,
    read_snapshot,
    recheck_before_fetch,
)
from app.services.salla_vault import SallaCredentialVault, SallaVaultError
from app.services.seo_ai import (
    MAX_INPUT_BYTES,
    SeoDraft,
    SeoDraftError,
    generate_draft,
    parse_input,
    valid_key,
)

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


async def _bounded_body(request: Request, max_bytes: int = MAX_EVENT_BYTES) -> bytes:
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
        if int(lengths[0]) > max_bytes:
            raise HTTPException(413, "Event too large")
    output = bytearray()
    try:
        with anyio.fail_after(5):
            async for chunk in request.stream():
                if len(output) + len(chunk) > max_bytes:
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


def _demo_access(
    account_id: uuid.UUID, *, products: bool = False
) -> tuple[DemoIngress, int]:
    # This is an operator-declared deployment gate, not a test of the firewall.
    # Keep all flags false until a restricted staging deployment is verified.
    if (
        not settings.SALLA_DEMO_LINK_ENABLED
        or not settings.SALLA_DEMO_EGRESS_VERIFIED
        or settings.SALLA_DEMO_ACCOUNT_ID != account_id
        or (products and not settings.SALLA_DEMO_PRODUCT_SYNC_ENABLED)
    ):
        raise HTTPException(404, "Not found")
    config = _configuration()
    app_id = settings.SALLA_DEMO_APP_ID
    if app_id is None:
        raise HTTPException(503, "Demo connection unavailable")
    return config, app_id


def _ai_available() -> bool:
    key = settings.GROQ_API_KEY
    return (
        settings.SALLA_DEMO_AI_DRAFT_ENABLED
        and settings.SALLA_DEMO_AI_EGRESS_VERIFIED
        and key is not None
        and valid_key(key.get_secret_value())
    )


def _unique_token_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields: dict[str, object] = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Duplicate field")
        fields[key] = value
    return fields


def _embedded_token(raw: bytes) -> str:
    try:
        parsed = json.loads(raw, object_pairs_hook=_unique_token_fields)
        if not isinstance(parsed, dict) or set(parsed) != {"embedded_token"}:
            raise ValueError("Invalid link request")
        token = parsed["embedded_token"]
        if not isinstance(token, str) or not _valid_token(token):
            raise ValueError("Invalid link request")
        return token
    except ValueError, RecursionError:
        # Never expose raw token input via framework validation responses.
        raise HTTPException(400, "Invalid link request") from None


def _connection_error(exc: Exception) -> HTTPException:
    if isinstance(exc, SallaLinkAccessError):
        return HTTPException(404, "Store not found")
    if isinstance(exc, SallaLinkRateLimit):
        return HTTPException(429, "Try again later")
    if isinstance(exc, SallaLinkError):
        return HTTPException(409, "Salla connection unavailable")
    return HTTPException(503, "Salla request unavailable")


@router.post(
    "/accounts/{account_id}/stores/{store_id}/link",
    include_in_schema=False,
    status_code=204,
)
async def demo_link(
    account_id: uuid.UUID,
    store_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser,
    session: SessionDep,
) -> Response:
    config, app_id = _demo_access(account_id)
    user_id = current_user.id
    token = _embedded_token(await _bounded_body(request, MAX_TOKEN_LENGTH * 2 + 1024))

    def link() -> None:
        try:
            attempt = begin_link(
                session,
                account_id=account_id,
                store_id=store_id,
                user_id=user_id,
                merchant_id=config.merchant_id,
            )
            authorization = config.vault.decrypt(attempt.merchant_id, attempt.encrypted)
            if authorization.expires_at != attempt.expires_at:
                raise SallaVaultError("Invalid provider authorization")
            proof = verify_store_identity(
                DeadlineIdentityTransport(),
                authorization,
                embedded_token=token,
                app_id=app_id,
                expected_domain=attempt.domain,
                now=get_datetime_utc(),
            )
            finish_link(session, attempt, proof)
            session.commit()
        except (
            SallaLinkError,
            SallaVaultError,
            SallaIdentityError,
            SQLAlchemyError,
        ) as exc:
            session.rollback()
            raise _connection_error(exc) from None

    await run_in_threadpool(link)
    return Response(status_code=204)


@router.post(
    "/accounts/{account_id}/stores/{store_id}/products/sync", include_in_schema=False
)
def demo_sync_products(
    account_id: uuid.UUID,
    store_id: uuid.UUID,
    current_user: CurrentUser,
    session: SessionDep,
) -> ProductSnapshotPublic:
    config, _ = _demo_access(account_id, products=True)
    try:
        attempt = begin_sync(
            session,
            account_id=account_id,
            store_id=store_id,
            user_id=current_user.id,
            merchant_id=config.merchant_id,
        )
        authorization = decrypt_current(config.vault, attempt)
        verify_authorized_merchant(
            DeadlineIdentityTransport(),
            authorization,
            expected_domain=attempt.domain,
            now=get_datetime_utc(),
        )
        transport = DeadlineProductTransport()

        def fetch_page(number: int) -> bytes:
            recheck_before_fetch(session, attempt)
            if number == 1:
                return transport.first_page(authorization.access_token)
            return transport.page(authorization.access_token, number)

        expanded = settings.SALLA_DEMO_MULTI_PAGE_ENABLED
        result = (
            audit_product_catalog(fetch_page)
            if expanded
            else audit_product_page(fetch_page(1), requested_page=1)
        )
        snapshot = finish_sync(session, attempt, result)
        return snapshot.model_copy(
            update={
                "page_limit": MAX_DEMO_PAGES if expanded else 1,
                "ai_draft_enabled": _ai_available(),
            }
        )
    except (
        SallaLinkError,
        SallaVaultError,
        SallaIdentityError,
        SallaProductError,
        ValidationError,
        SQLAlchemyError,
    ) as exc:
        session.rollback()
        raise _connection_error(exc) from None


@router.get(
    "/accounts/{account_id}/stores/{store_id}/products", include_in_schema=False
)
def demo_product_report(
    account_id: uuid.UUID,
    store_id: uuid.UUID,
    current_user: CurrentUser,
    session: SessionDep,
) -> ProductSnapshotPublic:
    config, _ = _demo_access(account_id, products=True)
    try:
        snapshot = read_snapshot(
            session,
            account_id=account_id,
            store_id=store_id,
            user_id=current_user.id,
            merchant_id=config.merchant_id,
        )
        return snapshot.model_copy(
            update={
                "page_limit": MAX_DEMO_PAGES
                if settings.SALLA_DEMO_MULTI_PAGE_ENABLED
                else 1,
                "ai_draft_enabled": _ai_available(),
            }
        )
    except (SallaLinkError, SQLAlchemyError) as exc:
        session.rollback()
        raise _connection_error(exc) from None


@router.post(
    "/accounts/{account_id}/stores/{store_id}/products/ai-draft",
    include_in_schema=False,
)
async def demo_product_draft(
    account_id: uuid.UUID,
    store_id: uuid.UUID,
    request: Request,
    response: Response,
    current_user: CurrentUser,
    session: SessionDep,
) -> SeoDraft:
    config, _ = _demo_access(account_id, products=True)
    key = settings.GROQ_API_KEY
    if not _ai_available() or key is None:
        raise HTTPException(404, "Not found")
    try:
        draft_input = parse_input(await _bounded_body(request, MAX_INPUT_BYTES))
    except SeoDraftError:
        raise HTTPException(400, "Invalid draft input") from None
    user_id = current_user.id

    def draft() -> SeoDraft:
        try:
            attempt = begin_draft(
                session,
                account_id=account_id,
                store_id=store_id,
                user_id=user_id,
                merchant_id=config.merchant_id,
                product_id=draft_input.product_id,
            )
            recheck_draft(session, attempt)
            result = generate_draft(key.get_secret_value(), attempt.name, draft_input)
            recheck_draft(session, attempt)
            if not _ai_available():
                raise SallaLinkError("Draft unavailable")
            return result
        except (SallaLinkError, SQLAlchemyError) as exc:
            session.rollback()
            raise _connection_error(exc) from None
        except (SeoDraftError, ValidationError):
            session.rollback()
            raise HTTPException(503, "Draft unavailable") from None

    response.headers["Cache-Control"] = "no-store"
    return await run_in_threadpool(draft)
