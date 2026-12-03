"""Helpers for owner-bound encryption of private SQL text fields."""

from sqlalchemy.orm.attributes import set_committed_value
from sqlalchemy.ext.asyncio import AsyncSession

from vanta.security.encryption import EncryptedValueError, FieldCipher


def _cipher(session: AsyncSession) -> FieldCipher | None:
    value = session.info.get("field_cipher")
    if value is not None and not isinstance(value, FieldCipher):
        raise TypeError("Invalid field cipher attached to database session.")
    return value


def seal_private_text(session: AsyncSession, value: str, *, context: str) -> str:
    """Encrypt new private text when a keyring is configured."""
    cipher = _cipher(session)
    return cipher.encrypt(value, context=context) if cipher is not None else value


def reveal_private_text(session: AsyncSession, value: str, *, context: str) -> str:
    """Decrypt an envelope; permit legacy plaintext only during staged migration."""
    if not value.startswith("v1:"):
        return value
    cipher = _cipher(session)
    if cipher is None:
        raise EncryptedValueError("Encrypted private data requires the configured keyring.")
    return cipher.decrypt(value, context=context)


def reveal_message(session: AsyncSession, record):
    """Decode a loaded message in memory without marking plaintext as a DB update."""
    from vanta.infrastructure.database import ConversationRecord

    # The conversation owner is required for authenticated associated data.
    owner_id = session.info.get("authenticated_owner_id")
    if owner_id is None:
        raise RuntimeError("Message decryption requires an authenticated owner context.")
    context = f"message:{owner_id}:{record.conversation_id}:{record.role}"
    plaintext = reveal_private_text(session, record.content, context=context)
    if plaintext != record.content:
        set_committed_value(record, "content", plaintext)
    return record


def message_ciphertext(
    session: AsyncSession,
    *,
    owner_id: int,
    conversation_id: int,
    role: str,
    content: str,
) -> str:
    context = f"message:{owner_id}:{conversation_id}:{role}"
    return seal_private_text(session, content, context=context)
