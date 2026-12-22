"""Server-side Salla identity proof for the gated demo link flow."""

import json
import socket
import ssl
from dataclasses import dataclass
from datetime import datetime
from http.client import HTTPException, HTTPSConnection
from time import monotonic
from typing import Literal, Protocol

from app.models import normalize_store_domain
from app.security.ssrf import validate_resolved_ip
from app.services.salla_events import MAX_TOKEN_LENGTH, SallaAuthorization

_MAX_RESPONSE = 256 * 1024
_TIMEOUT_SECONDS = 10
type IdentityEndpoint = Literal["userinfo", "introspect"]


class SallaIdentityError(ValueError):
    """Fixed error messages only; never attach provider bodies or tokens."""


def _positive_id(value: object) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 0 < value <= 2**63 - 1
    ):
        raise SallaIdentityError("Invalid provider identity")
    return value


def _valid_token(value: str) -> bool:
    return (
        1 <= len(value) <= MAX_TOKEN_LENGTH
        and value.isascii()
        and all(33 <= ord(character) <= 126 for character in value)
    )


def _resolve(host: str) -> str:
    try:
        records = socket.getaddrinfo(
            host, 443, family=socket.AF_UNSPEC, type=socket.SOCK_STREAM
        )
        addresses = []
        for record in records:
            address = record[4][0]
            if not isinstance(address, str):
                raise SallaIdentityError("Unsafe provider address")
            addresses.append(validate_resolved_ip(address))
        if not addresses:
            raise SallaIdentityError("Provider address unavailable")
        return addresses[0]
    except OSError, ValueError:
        raise SallaIdentityError("Provider address unavailable") from None


class _PinnedProviderConnection(HTTPSConnection):
    def __init__(self, host: str, pinned_ip: str) -> None:
        self._provider_context = ssl.create_default_context()
        super().__init__(
            host, port=443, timeout=_TIMEOUT_SECONDS, context=self._provider_context
        )
        self._pinned_ip = pinned_ip

    def connect(self) -> None:
        # The socket connects to the previously validated numeric address.
        # Host/SNI and certificate verification remain the official hostname.
        raw = socket.create_connection((self._pinned_ip, 443), self.timeout)
        try:
            self.sock = self._provider_context.wrap_socket(
                raw, server_hostname=self.host
            )
        except BaseException:
            raw.close()
            raise


class IdentityTransport(Protocol):
    def request(
        self, endpoint: IdentityEndpoint, token: str, *, app_id: int | None = None
    ) -> bytes: ...


class PinnedIdentityTransport:
    """Fixed Salla HTTPS paths, no proxy, redirects, or caller-supplied URLs."""

    def request(
        self, endpoint: IdentityEndpoint, token: str, *, app_id: int | None = None
    ) -> bytes:
        if not _valid_token(token):
            raise SallaIdentityError("Invalid provider token")
        headers = {"Accept": "application/json", "Accept-Encoding": "identity"}
        body = None
        if endpoint == "userinfo" and app_id is None:
            host, path, method = "accounts.salla.sa", "/oauth2/user/info", "GET"
            headers["Authorization"] = f"Bearer {token}"
        elif endpoint == "introspect":
            host, path, method = (
                "api.salla.dev",
                "/exchange-authority/v1/introspect",
                "POST",
            )
            headers["S-Source"] = str(_positive_id(app_id))
            headers["Content-Type"] = "application/json"
            body = json.dumps({"token": token}).encode("utf-8")
        else:
            raise SallaIdentityError("Unsupported provider request")
        return _pinned_json_request(host, path, method, headers, body, _MAX_RESPONSE)


def _pinned_json_request(
    host: str,
    path: str,
    method: str,
    headers: dict[str, str],
    body: bytes | None,
    max_response: int,
) -> bytes:
    """Internal fixed-endpoint transport; callers choose constants only."""
    deadline = monotonic() + _TIMEOUT_SECONDS
    connection = _PinnedProviderConnection(host, _resolve(host))
    try:
        if monotonic() >= deadline:
            raise SallaIdentityError("Provider request timed out")
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        # Never follow even a same-host redirect carrying credentials.
        if response.status != 200:
            raise SallaIdentityError("Provider rejected identity request")
        if response.getheader("Content-Encoding", "identity").lower() != "identity":
            raise SallaIdentityError("Unsupported provider response encoding")
        if response.getheader("Content-Type", "").split(";")[0].strip().lower() != (
            "application/json"
        ):
            raise SallaIdentityError("Invalid provider response")
        declared = response.getheader("Content-Length")
        if declared is not None and not 0 <= int(declared) <= max_response:
            raise SallaIdentityError("Provider response too large")
        output = bytearray()
        while True:
            if monotonic() >= deadline:
                raise SallaIdentityError("Provider request timed out")
            chunk = response.read1(min(16384, max_response + 1 - len(output)))
            output.extend(chunk)
            if len(output) > max_response:
                raise SallaIdentityError("Provider response too large")
            if not chunk:
                return bytes(output)
    except OSError, HTTPException, ValueError:
        raise SallaIdentityError("Provider identity request failed") from None
    finally:
        connection.close()


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise SallaIdentityError("Invalid provider response")
        result[key] = value
    return result


def _data(raw: bytes) -> dict[str, object]:
    try:
        if not 0 < len(raw) <= _MAX_RESPONSE:
            raise SallaIdentityError("Invalid provider response")
        response = json.loads(raw, object_pairs_hook=_unique_object)
        if (
            not isinstance(response, dict)
            or response.get("status") != 200
            or response.get("success") is not True
            or not isinstance(response.get("data"), dict)
        ):
            raise SallaIdentityError("Invalid provider response")
        data: dict[str, object] = response["data"]
        return data
    except ValueError, RecursionError:
        raise SallaIdentityError("Invalid provider response") from None


@dataclass(frozen=True, slots=True)
class SallaIdentity:
    merchant_id: int
    user_id: int
    domain: str
    session_expires_at: datetime


def verify_store_identity(
    transport: IdentityTransport,
    authorization: SallaAuthorization,
    *,
    embedded_token: str,
    app_id: int,
    expected_domain: str,
    now: datetime,
) -> SallaIdentity:
    """Verify two independent provider identities and an exact store domain.

    The result is only an identity candidate, not a local account session,
    membership, ownership decision, crawl approval, or entitlement.
    """
    try:
        if now.utcoffset() is None or authorization.expires_at <= now.timestamp():
            raise SallaIdentityError("Expired provider authorization")
        if not _valid_token(embedded_token) or not _valid_token(
            authorization.access_token
        ):
            raise SallaIdentityError("Invalid provider token")
        _positive_id(app_id)
        embedded = _data(transport.request("introspect", embedded_token, app_id=app_id))
        merchant_id = _positive_id(embedded.get("merchant_id"))
        user_id = _positive_id(embedded.get("user_id"))
        expiry = embedded.get("exp")
        if not isinstance(expiry, str) or len(expiry) > 64:
            raise SallaIdentityError("Invalid provider session expiry")
        expires_at = datetime.fromisoformat(expiry)
        if expires_at.utcoffset() is None or expires_at <= now:
            raise SallaIdentityError("Expired provider session")
        if merchant_id != authorization.merchant_id:
            raise SallaIdentityError("Provider merchant mismatch")

        normalized = verify_authorized_merchant(
            transport, authorization, expected_domain=expected_domain, now=now
        )
        return SallaIdentity(merchant_id, user_id, normalized, expires_at)
    except ValueError, OverflowError:
        raise SallaIdentityError("Salla identity could not be verified") from None


def verify_authorized_merchant(
    transport: IdentityTransport,
    authorization: SallaAuthorization,
    *,
    expected_domain: str,
    now: datetime,
) -> str:
    """Recheck the current merchant/domain before read-only provider work."""
    try:
        if (
            now.utcoffset() is None
            or authorization.expires_at <= now.timestamp()
            or not _valid_token(authorization.access_token)
        ):
            raise SallaIdentityError("Expired or invalid provider authorization")
        user_info = _data(transport.request("userinfo", authorization.access_token))
        merchant = user_info.get("merchant")
        if not isinstance(merchant, dict):
            raise SallaIdentityError("Invalid provider merchant")
        if _positive_id(merchant.get("id")) != authorization.merchant_id:
            raise SallaIdentityError("Provider merchant mismatch")
        domain = merchant.get("domain")
        if not isinstance(domain, str) or len(domain) > 2048:
            raise SallaIdentityError("Invalid provider domain")
        if merchant.get("status") != "active":
            raise SallaIdentityError("Provider merchant is inactive")
        normalized = normalize_store_domain(domain)
        if normalized != normalize_store_domain(expected_domain):
            raise SallaIdentityError("Provider domain mismatch")
        return normalized
    except ValueError, OverflowError:
        raise SallaIdentityError("Salla identity could not be verified") from None
