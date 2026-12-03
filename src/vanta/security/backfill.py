"""Bounded, idempotent encryption backfill for legacy conversation rows."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vanta.infrastructure.database import ConversationRecord, MessageRecord
from vanta.security.private_fields import message_ciphertext


async def encrypt_legacy_messages(
    session: AsyncSession,
    *,
    batch_size: int = 250,
) -> int:
    """Encrypt one bounded page of legacy plaintext messages and commit it.

    Run repeatedly until the returned count is zero. Back up the database and
    separately preserve the keyring before starting. No message text is logged.
    """
    if batch_size < 1 or batch_size > 1_000:
        raise ValueError("batch_size must be between 1 and 1000.")
    if session.info.get("field_cipher") is None:
        raise RuntimeError("Legacy message backfill requires a configured FieldCipher.")

    rows = await session.execute(
        select(MessageRecord, ConversationRecord.telegram_user_id)
        .join(ConversationRecord, MessageRecord.conversation_id == ConversationRecord.id)
        .where(~MessageRecord.content.startswith("v1:"))
        .order_by(MessageRecord.id)
        .limit(batch_size)
    )
    records = rows.all()
    for record, owner_id in records:
        record.content = message_ciphertext(
            session,
            owner_id=owner_id,
            conversation_id=record.conversation_id,
            role=record.role,
            context_id=record.encryption_context_id,
            content=record.content,
        )
    await session.commit()
    return len(records)
