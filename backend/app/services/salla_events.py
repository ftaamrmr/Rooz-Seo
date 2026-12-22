"""Offline verification of Salla Easy Mode lifecycle events.

This module does not register a webhook, call Salla, or persist credentials.
Successful verification alone must not establish a local account or entitlement.
"""

import hashlib
import hmac
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import cast

MAX_EVENT_BYTES = 64 * 1024
MAX_TOKEN_LENGTH = 8192
ALLOWED_SCOPES = frozenset(
    {"products.read", "categories.read", "settings.read", "offline_access"}
)
REQUIRED_SCOPES = frozenset({"products.read", "offline_access"})


class SallaEventError(ValueError):
    """A redacted error safe to report without any received values."""


@dataclass(frozen=True, slots=True)
class SallaAuthorization:
    merchant_id: int
    scopes: frozenset[str]
    expires_at: int
    access_token: str = field(repr=False)
    refresh_token: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class SallaUninstallation:
    merchant_id: int


SUBSCRIPTION_EVENTS = frozenset(
    {
        "app.subscription.started",
        "app.subscription.renewed",
        "app.subscription.canceled",
        "app.subscription.expired",
    }
)


@dataclass(frozen=True, slots=True)
class SallaSubscriptionObservation:
    merchant_id: int
    subscription_id: int
    item_id: int
    event_type: str
    provider_created_at: str
    period_start: datetime
    period_end: datetime
    store_type: str


def _utc_period(value: object) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z", value
    ):
        raise SallaEventError("Invalid subscription period")
    try:
        return datetime.fromisoformat(value).astimezone(UTC)
    except ValueError:
        raise SallaEventError("Invalid subscription period") from None


def _subscription_observation(
    merchant_id: int, event: str, payload: dict[str, object]
) -> SallaSubscriptionObservation:
    data = _object(payload.get("data"))
    store_type = data.get("store_type")
    if (
        not isinstance(store_type, str)
        or store_type not in ("demo", "development")
        or data.get("item_type") != "plan"
        or data.get("plan_type") != "recurring"
        or data.get("item_slug") is not None
        or _positive_integer(data.get("quantity")) != 1
    ):
        raise SallaEventError("Unsupported demo subscription")
    created = payload.get("created_at")
    if not isinstance(created, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", created
    ):
        raise SallaEventError("Invalid subscription timestamp")
    try:
        datetime.strptime(created, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        raise SallaEventError("Invalid subscription timestamp") from None
    start = _utc_period(data.get("start_date"))
    end = _utc_period(data.get("end_date"))
    if end <= start:
        raise SallaEventError("Invalid subscription period")
    return SallaSubscriptionObservation(
        merchant_id=merchant_id,
        subscription_id=_positive_integer(data.get("subscription_id")),
        item_id=_positive_integer(data.get("id")),
        event_type=event,
        provider_created_at=created,
        period_start=start,
        period_end=end,
        store_type=store_type,
    )


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise SallaEventError("Duplicate event field")
        result[key] = value
    return result


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise SallaEventError("Invalid event object")
    return cast(dict[str, object], value)


def _positive_integer(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise SallaEventError("Invalid event identifier or expiry")
    if value > 2**63 - 1:
        raise SallaEventError("Invalid event identifier or expiry")
    return value


def _token(value: object) -> str:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= MAX_TOKEN_LENGTH
        or not value.isascii()
        or any(not 33 <= ord(character) <= 126 for character in value)
    ):
        raise SallaEventError("Invalid authorization token")
    return value


def verify_lifecycle_event(
    raw_body: bytes,
    *,
    security_strategy: str,
    signature: str,
    secret: bytes,
    now_epoch: int,
    allow_demo_subscriptions: bool = False,
) -> SallaAuthorization | SallaUninstallation | SallaSubscriptionObservation:
    """Check HMAC-SHA256 over the exact body before inspecting event fields.

    The caller must still enforce replay/order guarantees, confirm merchant
    identity with Salla, and encrypt the tokens before durable storage.
    """
    if not secret or not 0 < len(raw_body) <= MAX_EVENT_BYTES:
        raise SallaEventError("Invalid event or verification configuration")
    if security_strategy.casefold() != "signature" or not re.fullmatch(
        r"[0-9a-fA-F]{64}", signature
    ):
        raise SallaEventError("Invalid event signature")
    expected = hmac.digest(secret, raw_body, hashlib.sha256).hex()
    if not hmac.compare_digest(expected, signature.lower()):
        raise SallaEventError("Invalid event signature")

    try:
        payload = _object(
            json.loads(raw_body.decode("utf-8"), object_pairs_hook=_unique_object)
        )
    except ValueError, RecursionError:
        raise SallaEventError("Invalid event JSON") from None

    merchant_id = _positive_integer(payload.get("merchant"))
    event = payload.get("event")
    if event == "app.uninstalled":
        return SallaUninstallation(merchant_id=merchant_id)
    if (
        allow_demo_subscriptions
        and isinstance(event, str)
        and event in SUBSCRIPTION_EVENTS
    ):
        return _subscription_observation(merchant_id, event, payload)
    if event != "app.store.authorize":
        raise SallaEventError("Unsupported lifecycle event")

    authorization = parse_authorization_data(merchant_id, payload.get("data"))
    if authorization.expires_at <= now_epoch:
        raise SallaEventError("Expired authorization")
    return authorization


def parse_authorization_data(merchant_id: int, value: object) -> SallaAuthorization:
    """Validate credential shape; caller must authenticate its origin separately."""
    merchant_id = _positive_integer(merchant_id)
    data = _object(value)
    expires_at = _positive_integer(data.get("expires"))
    token_type = data.get("token_type")
    if not isinstance(token_type, str) or token_type.casefold() != "bearer":
        raise SallaEventError("Unsupported authorization type")
    scope = data.get("scope")
    if not isinstance(scope, str) or len(scope) > 1024:
        raise SallaEventError("Invalid authorization scopes")
    scopes = frozenset(scope.split())
    if not REQUIRED_SCOPES <= scopes <= ALLOWED_SCOPES:
        raise SallaEventError("Invalid authorization scopes")

    return SallaAuthorization(
        merchant_id=merchant_id,
        scopes=scopes,
        expires_at=expires_at,
        access_token=_token(data.get("access_token")),
        refresh_token=_token(data.get("refresh_token")),
    )
