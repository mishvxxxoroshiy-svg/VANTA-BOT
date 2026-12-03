"""Authenticated encryption for private VANTA text fields.

Keys are supplied by the deployment secret manager as a JSON mapping of key IDs
to URL-safe base64-encoded 32-byte AES-256 keys. There is deliberately no
plaintext fallback and no development default key.
"""

import base64
import json
import re
import secrets
from collections.abc import Mapping
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_ENVELOPE_VERSION = "v1"
_KEY_ID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_NONCE_BYTES = 12


class EncryptionConfigurationError(RuntimeError):
    """Raised when the private-data keyring is missing or invalid."""


class EncryptedValueError(ValueError):
    """Raised when an encrypted value cannot be authenticated or decoded."""


@dataclass(frozen=True, slots=True)
class FieldCipher:
    """Encrypt private text with authenticated context and rotation-ready key IDs."""

    keys: Mapping[str, bytes]
    active_key_id: str

    def __post_init__(self) -> None:
        if not self.keys or self.active_key_id not in self.keys:
            raise EncryptionConfigurationError("Active VANTA encryption key is unavailable.")
        for key_id, key in self.keys.items():
            if not _KEY_ID.fullmatch(key_id):
                raise EncryptionConfigurationError("Invalid VANTA encryption key ID.")
            if not isinstance(key, bytes) or len(key) != 32:
                raise EncryptionConfigurationError(
                    "Every VANTA encryption key must be exactly 32 bytes."
                )

    @classmethod
    def from_environment_values(
        cls, keys_json: str | None, active_key_id: str | None
    ) -> "FieldCipher":
        if not keys_json or not active_key_id:
            raise EncryptionConfigurationError(
                "VANTA_ENCRYPTION_KEYS and VANTA_ACTIVE_ENCRYPTION_KEY_ID are required."
            )
        try:
            raw = json.loads(keys_json)
            if not isinstance(raw, dict):
                raise TypeError("Keyring must be an object.")
            decoded = {
                str(key_id): base64.urlsafe_b64decode(value.encode("ascii"))
                for key_id, value in raw.items()
                if isinstance(value, str)
            }
            if len(decoded) != len(raw):
                raise ValueError("Every key must be a base64 string.")
            return cls(keys=decoded, active_key_id=active_key_id)
        except (ValueError, TypeError, UnicodeError) as exc:
            raise EncryptionConfigurationError("Invalid VANTA encryption keyring.") from exc

    def encrypt(self, plaintext: str, *, context: str) -> str:
        if not context.strip():
            raise ValueError("Encryption context must not be empty.")
        nonce = secrets.token_bytes(_NONCE_BYTES)
        ciphertext = AESGCM(self.keys[self.active_key_id]).encrypt(
            nonce, plaintext.encode("utf-8"), context.encode("utf-8")
        )
        payload = base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")
        return f"{_ENVELOPE_VERSION}:{self.active_key_id}:{payload}"

    def decrypt(self, envelope: str, *, context: str) -> str:
        try:
            version, key_id, payload = envelope.split(":", 2)
            if version != _ENVELOPE_VERSION or key_id not in self.keys:
                raise ValueError("Unsupported envelope or missing key.")
            packed = base64.urlsafe_b64decode(payload.encode("ascii"))
            if len(packed) <= _NONCE_BYTES:
                raise ValueError("Encrypted payload is too short.")
            nonce, ciphertext = packed[:_NONCE_BYTES], packed[_NONCE_BYTES:]
            plaintext = AESGCM(self.keys[key_id]).decrypt(
                nonce, ciphertext, context.encode("utf-8")
            )
            return plaintext.decode("utf-8")
        except (ValueError, UnicodeError, InvalidTag) as exc:
            raise EncryptedValueError("VANTA private data could not be authenticated.") from exc
