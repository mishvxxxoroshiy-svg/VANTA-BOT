"""Tests for authenticated encryption and key rotation of VANTA private data."""

import base64
import json
import secrets

import pytest

from vanta.security.encryption import (
    EncryptedValueError,
    EncryptionConfigurationError,
    FieldCipher,
)


def _key() -> bytes:
    return secrets.token_bytes(32)


def test_encrypts_and_decrypts_with_bound_owner_context():
    key = _key()
    cipher = FieldCipher({"k1": key}, "k1")
    encrypted = cipher.encrypt("личное воспоминание", context="user:42:memory:7")

    assert encrypted != "личное воспоминание"
    assert cipher.decrypt(encrypted, context="user:42:memory:7") == "личное воспоминание"
    with pytest.raises(EncryptedValueError):
        cipher.decrypt(encrypted, context="user:43:memory:7")


def test_tampering_is_detected():
    cipher = FieldCipher({"k1": _key()}, "k1")
    encrypted = cipher.encrypt("private", context="user:42:message:1")
    version, key_id, payload = encrypted.split(":")
    replacement = ("A" if payload[0] != "A" else "B") + payload[1:]

    with pytest.raises(EncryptedValueError):
        cipher.decrypt(f"{version}:{key_id}:{replacement}", context="user:42:message:1")


def test_old_key_can_decrypt_while_new_key_encrypts_after_rotation():
    old_key, new_key = _key(), _key()
    old_cipher = FieldCipher({"old": old_key}, "old")
    envelope = old_cipher.encrypt("conversation", context="user:42:conversation:9")

    rotated = FieldCipher({"old": old_key, "new": new_key}, "new")
    assert rotated.decrypt(envelope, context="user:42:conversation:9") == "conversation"
    new_envelope = rotated.encrypt("updated", context="user:42:conversation:9")
    assert new_envelope.startswith("v1:new:")
    assert rotated.decrypt(new_envelope, context="user:42:conversation:9") == "updated"


def test_keyring_requires_real_32_byte_keys_and_active_key():
    with pytest.raises(EncryptionConfigurationError):
        FieldCipher({"short": b"not-a-key"}, "short")
    with pytest.raises(EncryptionConfigurationError):
        FieldCipher({"old": _key()}, "missing")


def test_environment_keyring_has_no_plaintext_default():
    with pytest.raises(EncryptionConfigurationError):
        FieldCipher.from_environment_values(None, None)

    key = _key()
    encoded = base64.urlsafe_b64encode(key).decode("ascii")
    cipher = FieldCipher.from_environment_values(json.dumps({"k1": encoded}), "k1")
    assert cipher.decrypt(cipher.encrypt("ok", context="test"), context="test") == "ok"
