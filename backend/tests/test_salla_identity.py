import json
import socket
import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock, patch

from app.services.salla_events import SallaAuthorization
from app.services.salla_identity import (
    IdentityEndpoint,
    PinnedIdentityTransport,
    SallaIdentityError,
    _PinnedProviderConnection,
    _resolve,
    verify_store_identity,
)

NOW = datetime(2030, 1, 1, tzinfo=UTC)
APP_ID = 654321


def authorization() -> SallaAuthorization:
    return SallaAuthorization(
        merchant_id=12345,
        scopes=frozenset({"products.read", "offline_access"}),
        expires_at=int((NOW + timedelta(hours=1)).timestamp()),
        access_token="synthetic-access",
        refresh_token="synthetic-refresh",
    )


def response(data: dict[str, Any]) -> bytes:
    return json.dumps({"status": 200, "success": True, "data": data}).encode()


class FakeTransport:
    def __init__(self) -> None:
        self.embedded: dict[str, object] = {
            "merchant_id": 12345,
            "user_id": 45678,
            "exp": (NOW + timedelta(minutes=5)).isoformat(),
        }
        self.merchant: dict[str, object] = {
            "id": 12345,
            "domain": "https://shop.example.com",
            "status": "active",
        }
        self.calls: list[tuple[IdentityEndpoint, str, int | None]] = []

    def request(
        self, endpoint: IdentityEndpoint, token: str, *, app_id: int | None = None
    ) -> bytes:
        self.calls.append((endpoint, token, app_id))
        if endpoint == "introspect":
            return response(self.embedded)
        return response({"merchant": self.merchant, "email": "discard@example.com"})


def verify(
    transport: FakeTransport,
    event: SallaAuthorization | None = None,
    expected_domain: str = "shop.example.com",
) -> None:
    identity = verify_store_identity(
        transport,
        event or authorization(),
        embedded_token="synthetic-embedded",
        app_id=APP_ID,
        expected_domain=expected_domain,
        now=NOW,
    )
    assert identity.merchant_id == 12345
    assert identity.user_id == 45678
    assert identity.domain == "shop.example.com"
    assert "discard@example.com" not in repr(identity)


class TestSallaIdentity(unittest.TestCase):
    def test_two_provider_identities_match(self) -> None:
        transport = FakeTransport()
        verify(transport)
        self.assertEqual(
            transport.calls,
            [
                ("introspect", "synthetic-embedded", APP_ID),
                ("userinfo", "synthetic-access", None),
            ],
        )

    def test_embedded_session_mismatch_fails_before_access_token_use(self) -> None:
        transport = FakeTransport()
        transport.embedded["merchant_id"] = 999
        with self.assertRaises(SallaIdentityError):
            verify(transport)
        self.assertEqual(len(transport.calls), 1)

    def test_expired_invalid_or_naive_session(self) -> None:
        for expiry in (
            (NOW - timedelta(seconds=1)).isoformat(),
            "2030-01-01T01:00:00",
            "invalid",
            123,
        ):
            transport = FakeTransport()
            transport.embedded["exp"] = expiry
            with self.subTest(expiry=expiry), self.assertRaises(SallaIdentityError):
                verify(transport)
            self.assertEqual(len(transport.calls), 1)

    def test_expired_access_token_and_invalid_embedded_identity(self) -> None:
        transport = FakeTransport()
        with self.assertRaises(SallaIdentityError):
            verify(transport, replace(authorization(), expires_at=1))
        self.assertEqual(transport.calls, [])
        transport.embedded["user_id"] = True
        with self.assertRaises(SallaIdentityError):
            verify(transport)

    def test_userinfo_domain_merchant_and_status_must_match(self) -> None:
        for key, value in (
            ("id", 999),
            ("domain", "https://different.example.com"),
            ("domain", None),
            ("status", "inactive"),
        ):
            transport = FakeTransport()
            transport.merchant[key] = value
            with self.subTest(key=key), self.assertRaises(SallaIdentityError):
                verify(transport)
        with self.assertRaises(SallaIdentityError):
            verify(FakeTransport(), expected_domain="wrong.example.com")

    def test_malformed_or_duplicate_provider_json(self) -> None:
        for body in (
            b"not-json",
            b'{"status":200,"status":401,"success":true,"data":{}}',
            b'{"status":200,"success":false,"data":{}}',
            b'{"status":200,"success":true,"data":[]}',
            b"x" * (256 * 1024 + 1),
        ):
            transport = FakeTransport()
            with (
                patch.object(transport, "request", return_value=body),
                self.assertRaises(SallaIdentityError),
            ):
                verify(transport)

    def test_dns_rejects_private_and_mixed_answers(self) -> None:
        public = (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))
        private = (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))
        with patch("socket.getaddrinfo", return_value=[public]):
            self.assertEqual(_resolve("api.salla.dev"), "93.184.216.34")
        for records in ([private], [public, private], []):
            with (
                patch("socket.getaddrinfo", return_value=records),
                self.assertRaises(SallaIdentityError),
            ):
                _resolve("api.salla.dev")

    def test_pinned_connection_preserves_tls_hostname(self) -> None:
        connection = _PinnedProviderConnection("api.salla.dev", "93.184.216.34")
        with (
            patch("socket.create_connection") as connect,
            patch.object(connection._provider_context, "wrap_socket") as wrap,
        ):
            connection.connect()
            connect.assert_called_once_with(("93.184.216.34", 443), connection.timeout)
            wrap.assert_called_once_with(
                connect.return_value, server_hostname="api.salla.dev"
            )

    def test_fixed_transport_requests_and_redacted_errors(self) -> None:
        transport = PinnedIdentityTransport()
        with (
            patch("app.services.salla_identity._resolve", return_value="93.184.216.34"),
            patch("app.services.salla_identity._PinnedProviderConnection") as factory,
        ):
            connection = factory.return_value
            result = connection.getresponse.return_value = MagicMock()
            result.status = 200
            result.getheader.side_effect = lambda name, default=None: {
                "Content-Type": "application/json",
                "Content-Encoding": "identity",
                "Content-Length": "2",
            }.get(name, default)
            result.read1.side_effect = [b"{}", b""]
            self.assertEqual(transport.request("userinfo", "synthetic-access"), b"{}")
            factory.assert_called_with("accounts.salla.sa", "93.184.216.34")
            connection.request.assert_called_with(
                "GET",
                "/oauth2/user/info",
                body=None,
                headers={
                    "Accept": "application/json",
                    "Accept-Encoding": "identity",
                    "Authorization": "Bearer synthetic-access",
                },
            )
            result.read1.side_effect = [b"{}", b""]
            transport.request("introspect", "synthetic-embedded", app_id=APP_ID)
            factory.assert_called_with("api.salla.dev", "93.184.216.34")
            self.assertEqual(
                connection.request.call_args.kwargs["headers"]["S-Source"], str(APP_ID)
            )
            result.status = 302
            with self.assertRaises(SallaIdentityError) as error:
                transport.request("userinfo", "synthetic-access")
            self.assertNotIn("synthetic-access", str(error.exception))
            connection.close.assert_called()

    def test_rejects_invalid_credentials_and_response(self) -> None:
        transport = PinnedIdentityTransport()
        with self.assertRaises(SallaIdentityError):
            transport.request("userinfo", "invalid\r\nsecret")
        with self.assertRaises(SallaIdentityError):
            transport.request("introspect", "synthetic-embedded")
        with (
            patch("app.services.salla_identity._resolve", return_value="93.184.216.34"),
            patch("app.services.salla_identity._PinnedProviderConnection") as factory,
        ):
            result = factory.return_value.getresponse.return_value
            result.status = 200
            for headers in (
                {"Content-Encoding": "gzip"},
                {"Content-Type": "text/html"},
                {"Content-Type": "application/json", "Content-Length": "9999999"},
            ):
                result.getheader.side_effect = (
                    lambda name, default=None, current=headers: current.get(
                        name, default
                    )
                )
                with self.assertRaises(SallaIdentityError):
                    transport.request("userinfo", "synthetic-access")
