"""Authenticated encryption for Salla credentials, isolated from login secrets."""

import base64
import json
import re
import secrets
from dataclasses import dataclass, field

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.services.salla_events import (
    SallaAuthorization,
    SallaEventError,
    parse_authorization_data,
)

_KEY_ID = re.compile(r"[A-Za-z0-9_-]{1,32}")
_MAX_ENVELOPE_BYTES = 40 * 1024


class SallaVaultError(ValueError):
    """A fixed, redacted error for malformed configuration or credentials."""


@dataclass(frozen=True, slots=True)
class EncryptedSallaCredentials:
    key_id: str
    ciphertext: str = field(repr=False)


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise SallaVaultError("Invalid vault key configuration")
        result[key] = value
    return result


def _decode_key(value: object) -> bytes:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}=", value):
        raise SallaVaultError("Invalid vault key configuration")
    try:
        key = base64.b64decode(value, altchars=b"-_", validate=True)
    except ValueError:
        raise SallaVaultError("Invalid vault key configuration") from None
    if len(key) != 32 or base64.urlsafe_b64encode(key).decode("ascii") != value:
        raise SallaVaultError("Invalid vault key configuration")
    return key


class SallaCredentialVault:
    """AES-256-GCM with versioned deployment keys and merchant-bound AAD."""

    def __init__(self, keyring_json: str, active_key_id: str) -> None:
        try:
            if not 0 < len(keyring_json) <= 8192:
                raise SallaVaultError("Invalid vault key configuration")
            values = json.loads(keyring_json, object_pairs_hook=_unique_keys)
            if not isinstance(values, dict) or not 1 <= len(values) <= 16:
                raise SallaVaultError("Invalid vault key configuration")
            keys: dict[str, bytes] = {}
            for key_id, value in values.items():
                if not isinstance(key_id, str) or not _KEY_ID.fullmatch(key_id):
                    raise SallaVaultError("Invalid vault key configuration")
                keys[key_id] = _decode_key(value)
            if active_key_id not in keys or len(set(keys.values())) != len(keys):
                raise SallaVaultError("Invalid vault key configuration")
        except ValueError, RecursionError:
            raise SallaVaultError("Invalid vault key configuration") from None
        self._keys = keys
        self._active_key_id = active_key_id

    @staticmethod
    def _associated_data(merchant_id: int, key_id: str) -> bytes:
        if (
            isinstance(merchant_id, bool)
            or not 0 < merchant_id <= 2**63 - 1
            or not _KEY_ID.fullmatch(key_id)
        ):
            raise SallaVaultError("Invalid vault context")
        return f"rooz-seo:salla:credentials:v1:{merchant_id}:{key_id}".encode("ascii")

    def encrypt(self, authorization: SallaAuthorization) -> EncryptedSallaCredentials:
        data = {
            "access_token": authorization.access_token,
            "refresh_token": authorization.refresh_token,
            "scope": " ".join(sorted(authorization.scopes)),
            "expires": authorization.expires_at,
            "token_type": "bearer",
        }
        try:
            parse_authorization_data(authorization.merchant_id, data)
        except SallaEventError:
            raise SallaVaultError("Invalid vault credentials") from None
        key_id = self._active_key_id
        aad = self._associated_data(authorization.merchant_id, key_id)
        nonce = secrets.token_bytes(12)
        ciphertext = AESGCM(self._keys[key_id]).encrypt(
            nonce, json.dumps(data, separators=(",", ":")).encode("utf-8"), aad
        )
        return EncryptedSallaCredentials(
            key_id=key_id,
            ciphertext=base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii"),
        )

    def decrypt(
        self, merchant_id: int, encrypted: EncryptedSallaCredentials
    ) -> SallaAuthorization:
        try:
            aad = self._associated_data(merchant_id, encrypted.key_id)
            if not 1 <= len(encrypted.ciphertext) <= _MAX_ENVELOPE_BYTES * 2:
                raise SallaVaultError("Invalid encrypted credentials")
            envelope = base64.b64decode(
                encrypted.ciphertext, altchars=b"-_", validate=True
            )
            if not 29 <= len(envelope) <= _MAX_ENVELOPE_BYTES:
                raise SallaVaultError("Invalid encrypted credentials")
            plaintext = AESGCM(self._keys[encrypted.key_id]).decrypt(
                envelope[:12], envelope[12:], aad
            )
            data = json.loads(plaintext)
            return parse_authorization_data(merchant_id, data)
        except ValueError, KeyError, InvalidTag, RecursionError:
            raise SallaVaultError("Unable to decrypt credentials") from None

    def rotate(
        self, merchant_id: int, encrypted: EncryptedSallaCredentials
    ) -> EncryptedSallaCredentials:
        """Re-encrypt using the active key; the caller must persist atomically."""
        return self.encrypt(self.decrypt(merchant_id, encrypted))
