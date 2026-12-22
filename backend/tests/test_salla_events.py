import hmac
import json
import unittest
from typing import Any

from app.services.salla_events import (
    MAX_EVENT_BYTES,
    SallaAuthorization,
    SallaEventError,
    SallaSubscriptionObservation,
    SallaUninstallation,
    verify_lifecycle_event,
)

TEST_SECRET = b"synthetic-webhook-signing-key"
NOW = 1_800_000_000


def authorization() -> dict[str, Any]:
    return {
        "event": "app.store.authorize",
        "merchant": 12345,
        "data": {
            "access_token": "synthetic-access",
            "refresh_token": "synthetic-refresh",
            "expires": NOW + 3600,
            "token_type": "bearer",
            "scope": "products.read categories.read offline_access",
        },
    }


def verify(
    raw_body: bytes, signature: str | None = None
) -> SallaAuthorization | SallaUninstallation | SallaSubscriptionObservation:
    return verify_lifecycle_event(
        raw_body,
        security_strategy="Signature",
        signature=signature or hmac.digest(TEST_SECRET, raw_body, "sha256").hex(),
        secret=TEST_SECRET,
        now_epoch=NOW,
    )


class TestSallaEvents(unittest.TestCase):
    def test_signed_authorization_and_redacted_repr(self) -> None:
        result = verify(json.dumps(authorization()).encode())
        self.assertIsInstance(result, SallaAuthorization)
        self.assertEqual(result.merchant_id, 12345)
        self.assertNotIn("synthetic-access", repr(result))
        self.assertNotIn("synthetic-refresh", repr(result))

    def test_exact_signed_bytes(self) -> None:
        body = json.dumps(authorization()).encode()
        signature = hmac.digest(TEST_SECRET, body, "sha256").hex()
        with self.assertRaises(SallaEventError):
            verify(body + b" ", signature)

    def test_invalid_signature(self) -> None:
        with self.assertRaises(SallaEventError):
            verify(b"{}", "0" * 64)

    def test_token_strategy_rejected(self) -> None:
        body = json.dumps(authorization()).encode()
        with self.assertRaises(SallaEventError):
            verify_lifecycle_event(
                body,
                security_strategy="Token",
                signature=hmac.digest(TEST_SECRET, body, "sha256").hex(),
                secret=TEST_SECRET,
                now_epoch=NOW,
            )

    def test_oversized_event(self) -> None:
        with self.assertRaises(SallaEventError):
            verify(b" " * (MAX_EVENT_BYTES + 1))

    def test_duplicate_fields(self) -> None:
        with self.assertRaises(SallaEventError):
            verify(b'{"merchant":1,"merchant":2,"event":"app.uninstalled"}')

    def test_invalid_merchant_identity(self) -> None:
        for merchant in (True, 0, -1, "123", 2**63):
            with self.subTest(merchant=merchant), self.assertRaises(SallaEventError):
                verify(
                    json.dumps(
                        {"event": "app.uninstalled", "merchant": merchant}
                    ).encode()
                )

    def test_invalid_authorizations(self) -> None:
        cases = {
            "expires": NOW,
            "token_type": "basic",
            "scope": "products.read offline_access orders.read",
            "access_token": "secret\r\nvalue",
            "refresh_token": "",
        }
        for field, value in cases.items():
            payload = authorization()
            payload["data"][field] = value
            with self.subTest(field=field), self.assertRaises(SallaEventError) as error:
                verify(json.dumps(payload).encode())
            self.assertNotIn("synthetic-access", str(error.exception))
        payload = authorization()
        payload["data"]["scope"] = "offline_access"
        with self.assertRaises(SallaEventError):
            verify(json.dumps(payload).encode())

    def test_signed_uninstallation(self) -> None:
        self.assertEqual(
            verify(b'{"event":"app.uninstalled","merchant":12345}'),
            SallaUninstallation(merchant_id=12345),
        )

    def test_other_events_are_not_entitlement_authority(self) -> None:
        with self.assertRaises(SallaEventError):
            verify(b'{"event":"app.subscription.started","merchant":12345}')

    def test_invalid_json(self) -> None:
        with self.assertRaises(SallaEventError):
            verify(b'{"event":')
