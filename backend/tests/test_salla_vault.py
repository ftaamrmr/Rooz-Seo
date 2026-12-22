import base64
import json
import unittest
from dataclasses import replace

from app.services.salla_events import SallaAuthorization
from app.services.salla_vault import (
    EncryptedSallaCredentials,
    SallaCredentialVault,
    SallaVaultError,
)


def dummy_key(value: int) -> str:
    return base64.urlsafe_b64encode(bytes([value]) * 32).decode("ascii")


def authorization() -> SallaAuthorization:
    return SallaAuthorization(
        merchant_id=12345,
        scopes=frozenset({"products.read", "offline_access"}),
        expires_at=1_800_000_000,
        access_token="synthetic-access",
        refresh_token="synthetic-refresh",
    )


class TestSallaVault(unittest.TestCase):
    def setUp(self) -> None:
        self.keyring = json.dumps({"old": dummy_key(1), "new": dummy_key(2)})
        self.vault = SallaCredentialVault(self.keyring, "old")

    def test_encrypt_decrypt_and_random_nonce(self) -> None:
        event = authorization()
        first = self.vault.encrypt(event)
        second = self.vault.encrypt(event)
        self.assertNotEqual(first.ciphertext, second.ciphertext)
        self.assertNotIn(event.access_token, first.ciphertext)
        self.assertNotIn(first.ciphertext, repr(first))
        self.assertEqual(self.vault.decrypt(event.merchant_id, first), event)

    def test_merchant_binding(self) -> None:
        encrypted = self.vault.encrypt(authorization())
        with self.assertRaises(SallaVaultError):
            self.vault.decrypt(12346, encrypted)

    def test_tampering_and_key_binding(self) -> None:
        encrypted = self.vault.encrypt(authorization())
        envelope = bytearray(base64.urlsafe_b64decode(encrypted.ciphertext))
        envelope[-1] ^= 1
        tampered = replace(
            encrypted, ciphertext=base64.urlsafe_b64encode(envelope).decode("ascii")
        )
        for invalid in (
            tampered,
            replace(encrypted, key_id="new"),
            replace(encrypted, key_id="absent"),
            replace(encrypted, ciphertext="bad base64"),
            replace(encrypted, ciphertext=""),
            replace(encrypted, ciphertext="A" * 100_000),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(SallaVaultError):
                self.vault.decrypt(12345, invalid)

    def test_rotate_and_retire_old_key(self) -> None:
        encrypted = self.vault.encrypt(authorization())
        rotating = SallaCredentialVault(self.keyring, "new")
        rotated = rotating.rotate(12345, encrypted)
        self.assertEqual(rotated.key_id, "new")
        retired = SallaCredentialVault(json.dumps({"new": dummy_key(2)}), "new")
        self.assertEqual(retired.decrypt(12345, rotated), authorization())
        with self.assertRaises(SallaVaultError):
            retired.decrypt(12345, encrypted)

    def test_bad_configuration_redacted(self) -> None:
        bad_values = [
            "",
            "not json",
            '["secret"]',
            json.dumps({"old": "private-value"}),
            json.dumps({"bad key": dummy_key(1)}),
            json.dumps({"other": dummy_key(1)}),
            json.dumps({"old": dummy_key(1), "new": dummy_key(1)}),
            '{"old":"' + dummy_key(1) + '","old":"' + dummy_key(2) + '"}',
            "x" * 8193,
        ]
        for value in bad_values:
            with self.assertRaisesRegex(
                SallaVaultError, "^Invalid vault key configuration$"
            ):
                SallaCredentialVault(value, "old")

    def test_invalid_authorization_and_context(self) -> None:
        for event in (
            replace(authorization(), merchant_id=0),
            replace(authorization(), access_token="invalid\nsecret"),
            replace(authorization(), scopes=frozenset({"orders.read"})),
        ):
            with self.assertRaises(SallaVaultError):
                self.vault.encrypt(event)
        with self.assertRaises(SallaVaultError):
            self.vault.decrypt(0, EncryptedSallaCredentials("old", "none"))

    def test_maximum_valid_token_size(self) -> None:
        event = replace(
            authorization(),
            access_token='"' * 8192,
            refresh_token="\\" * 8192,
        )
        self.assertEqual(
            self.vault.decrypt(event.merchant_id, self.vault.encrypt(event)), event
        )
