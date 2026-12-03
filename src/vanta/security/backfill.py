"""Bounded, idempotent encryption backfills for legacy private VANTA records."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vanta.infrastructure.database import (
    ConversationRecord,
    EpisodicMemoryRecord,
    MemoryEmbeddingRecord,
    MemoryEventRecord,
    MessageEmbeddingRecord,
    MessageRecord,
    RelationshipEpisodeRecord,
    RelationshipProfileRecord,
    UserRecord,
)
from vanta.security.private_fields import (
    message_ciphertext,
    seal_private_json,
    seal_private_text,
)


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


def _require_cipher(session: AsyncSession) -> None:
    if session.info.get("field_cipher") is None:
        raise RuntimeError("Private-data backfill requires a configured FieldCipher.")


def _validate_batch_size(batch_size: int) -> None:
    if batch_size < 1 or batch_size > 1_000:
        raise ValueError("batch_size must be between 1 and 1000.")



async def encrypt_legacy_memories_page(
    session: AsyncSession, *, after_memory_id: str = "", batch_size: int = 250
) -> tuple[int, str, bool]:
    """Encrypt one keyset page of episodic-memory text fields."""
    _require_cipher(session)
    _validate_batch_size(batch_size)
    records = list((await session.scalars(
        select(EpisodicMemoryRecord)
        .where(EpisodicMemoryRecord.memory_id > after_memory_id)
        .order_by(EpisodicMemoryRecord.memory_id)
        .limit(batch_size)
    )).all())
    changed = 0
    for record in records:
        row_changed = False
        for field in ("event_summary", "evidence_text", "interpretation"):
            value = getattr(record, field)
            if value is not None and not value.startswith("v1:"):
                setattr(
                    record,
                    field,
                    seal_private_text(
                        session,
                        value,
                        context=f"memory:{record.telegram_user_id}:{record.memory_id}:{field}",
                    ),
                )
                row_changed = True
        changed += int(row_changed)
    await session.commit()
    return changed, (records[-1].memory_id if records else after_memory_id), len(records) == batch_size


async def encrypt_legacy_memory_events_page(
    session: AsyncSession, *, after_event_id: str = "", batch_size: int = 250
) -> tuple[int, str, bool]:
    """Encrypt one keyset page of private memory lifecycle notes and evidence."""
    _require_cipher(session)
    _validate_batch_size(batch_size)
    records = list((await session.scalars(
        select(MemoryEventRecord)
        .where(MemoryEventRecord.event_id > after_event_id)
        .order_by(MemoryEventRecord.event_id)
        .limit(batch_size)
    )).all())
    changed = 0
    for record in records:
        row_changed = False
        for field in ("note", "evidence_text"):
            value = getattr(record, field)
            if value is not None and not value.startswith("v1:"):
                setattr(
                    record,
                    field,
                    seal_private_text(
                        session,
                        value,
                        context=f"memory_event:{record.telegram_user_id}:{record.event_id}:{field}",
                    ),
                )
                row_changed = True
        changed += int(row_changed)
    await session.commit()
    return changed, (records[-1].event_id if records else after_event_id), len(records) == batch_size


async def encrypt_legacy_relationship_profiles_page(
    session: AsyncSession, *, after_owner_id: int = 0, batch_size: int = 250
) -> tuple[int, int, bool]:
    """Encrypt one keyset page of relationship profiles and their list fields."""
    _require_cipher(session)
    _validate_batch_size(batch_size)
    records = list((await session.scalars(
        select(RelationshipProfileRecord)
        .where(RelationshipProfileRecord.telegram_user_id > after_owner_id)
        .order_by(RelationshipProfileRecord.telegram_user_id)
        .limit(batch_size)
    )).all())
    changed = 0
    for record in records:
        owner_id = record.telegram_user_id
        row_changed = False
        if record.relationship_summary and not record.relationship_summary.startswith("v1:"):
            record.relationship_summary = seal_private_text(
                session,
                record.relationship_summary,
                context=f"relationship:{owner_id}:profile:relationship_summary",
            )
            row_changed = True
        for field in ("communication_observations", "boundaries"):
            values = list(getattr(record, field) or [])
            encoded = []
            for index, value in enumerate(values):
                if isinstance(value, str) and not value.startswith("v1:"):
                    value = seal_private_text(
                        session,
                        value,
                        context=f"relationship:{owner_id}:profile:{field}:{index}",
                    )
                    row_changed = True
                encoded.append(value)
            setattr(record, field, encoded)
        changed += int(row_changed)
    await session.commit()
    return changed, (records[-1].telegram_user_id if records else after_owner_id), len(records) == batch_size


async def encrypt_legacy_relationship_episodes_page(
    session: AsyncSession, *, after_episode_id: str = "", batch_size: int = 250
) -> tuple[int, str, bool]:
    """Encrypt one keyset page of relationship episode text fields."""
    _require_cipher(session)
    _validate_batch_size(batch_size)
    records = list((await session.scalars(
        select(RelationshipEpisodeRecord)
        .where(RelationshipEpisodeRecord.episode_id > after_episode_id)
        .order_by(RelationshipEpisodeRecord.episode_id)
        .limit(batch_size)
    )).all())
    changed = 0
    for record in records:
        row_changed = False
        for field in (
            "event_description", "observed_user_response", "evidence_text",
            "vanta_interpretation", "revision_note",
        ):
            value = getattr(record, field)
            if value is not None and not value.startswith("v1:"):
                setattr(
                    record,
                    field,
                    seal_private_text(
                        session,
                        value,
                        context=f"relationship:{record.telegram_user_id}:{record.episode_id}:{field}",
                    ),
                )
                row_changed = True
        changed += int(row_changed)
    await session.commit()
    return changed, (records[-1].episode_id if records else after_episode_id), len(records) == batch_size


async def encrypt_legacy_message_embeddings_page(
    session: AsyncSession, *, after_message_id: int = 0, batch_size: int = 250
) -> tuple[int, int, bool]:
    """Encrypt one keyset page of message vectors and content digests."""
    _require_cipher(session)
    _validate_batch_size(batch_size)
    records = list((await session.scalars(
        select(MessageEmbeddingRecord)
        .where(MessageEmbeddingRecord.message_id > after_message_id)
        .order_by(MessageEmbeddingRecord.message_id)
        .limit(batch_size)
    )).all())
    changed = 0
    for record in records:
        row_changed = False
        if not isinstance(record.vector, str) or not record.vector.startswith("v1:"):
            record.vector = seal_private_json(
                session,
                record.vector,
                context=f"message_embedding:{record.telegram_user_id}:{record.message_id}:vector",
            )
            row_changed = True
        if not record.content_hash.startswith("v1:"):
            record.content_hash = seal_private_text(
                session,
                record.content_hash,
                context=f"message_embedding:{record.telegram_user_id}:{record.message_id}:content_hash",
            )
            row_changed = True
        changed += int(row_changed)
    await session.commit()
    return changed, (records[-1].message_id if records else after_message_id), len(records) == batch_size


async def encrypt_legacy_memory_embeddings_page(
    session: AsyncSession, *, after_memory_id: str = "", batch_size: int = 250
) -> tuple[int, str, bool]:
    """Encrypt one keyset page of memory vectors and content digests."""
    _require_cipher(session)
    _validate_batch_size(batch_size)
    records = list((await session.scalars(
        select(MemoryEmbeddingRecord)
        .where(MemoryEmbeddingRecord.memory_id > after_memory_id)
        .order_by(MemoryEmbeddingRecord.memory_id)
        .limit(batch_size)
    )).all())
    changed = 0
    for record in records:
        row_changed = False
        if not isinstance(record.vector, str) or not record.vector.startswith("v1:"):
            record.vector = seal_private_json(
                session,
                record.vector,
                context=f"memory_embedding:{record.telegram_user_id}:{record.memory_id}:vector",
            )
            row_changed = True
        if not record.content_hash.startswith("v1:"):
            record.content_hash = seal_private_text(
                session,
                record.content_hash,
                context=f"memory_embedding:{record.telegram_user_id}:{record.memory_id}:content_hash",
            )
            row_changed = True
        changed += int(row_changed)
    await session.commit()
    return changed, (records[-1].memory_id if records else after_memory_id), len(records) == batch_size



async def encrypt_legacy_user_profiles_page(
    session: AsyncSession, *, after_owner_id: int = 0, batch_size: int = 250
) -> tuple[int, int, bool]:
    """Encrypt one keyset page of legacy Telegram username and first-name fields."""
    _require_cipher(session)
    _validate_batch_size(batch_size)
    records = list((await session.scalars(
        select(UserRecord)
        .where(UserRecord.telegram_user_id > after_owner_id)
        .order_by(UserRecord.telegram_user_id)
        .limit(batch_size)
    )).all())
    changed = 0
    for record in records:
        row_changed = False
        for field in ("username", "first_name"):
            value = getattr(record, field)
            if value is not None and not value.startswith("v1:"):
                setattr(
                    record,
                    field,
                    seal_private_text(
                        session,
                        value,
                        context=f"user_profile:{record.telegram_user_id}:{field}",
                    ),
                )
                row_changed = True
        changed += int(row_changed)
    await session.commit()
    return changed, (records[-1].telegram_user_id if records else after_owner_id), len(records) == batch_size
