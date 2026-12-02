"""Owner-scoped persistence and retrieval for episodic memories."""

from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from vanta.infrastructure.database import (
    ConversationRecord,
    EpisodicMemoryRecord,
    MessageRecord,
)
from vanta.memory.models import (
    EpisodicMemory,
    MemoryStatus,
)


async def save_memory(
    session: AsyncSession,
    memory: EpisodicMemory,
    *,
    authenticated_telegram_user_id: int,
) -> EpisodicMemoryRecord:
    """Save a memory only for its authenticated owner and verified source message."""
    if memory.telegram_user_id != authenticated_telegram_user_id:
        raise PermissionError("Cannot save a memory for another Telegram user.")

    if memory.source_message_id is not None:
        source = await session.scalar(
            select(MessageRecord)
            .join(
                ConversationRecord,
                MessageRecord.conversation_id == ConversationRecord.id,
            )
            .where(
                MessageRecord.id == memory.source_message_id,
                ConversationRecord.telegram_user_id == authenticated_telegram_user_id,
            )
        )
        if source is None:
            raise PermissionError("Memory source message does not belong to this user.")

    if memory.supersedes_memory_id is not None:
        previous = await session.get(EpisodicMemoryRecord, memory.supersedes_memory_id)
        if previous is None or previous.telegram_user_id != authenticated_telegram_user_id:
            raise PermissionError("Superseded memory does not belong to this user.")

    record = (
        await session.get(EpisodicMemoryRecord, memory.memory_id)
        if memory.memory_id
        else None
    )
    if record is not None and record.telegram_user_id != authenticated_telegram_user_id:
        raise PermissionError("Cannot modify another user's memory.")

    if record is None:
        record = EpisodicMemoryRecord(
            telegram_user_id=authenticated_telegram_user_id,
        )
        session.add(record)

    record.source_message_id = memory.source_message_id
    record.memory_kind = memory.memory_kind.value
    record.actor = memory.actor.value
    record.event_summary = memory.event_summary
    record.evidence_text = memory.evidence_text
    record.interpretation = memory.interpretation
    record.confidence = memory.confidence.value
    record.status = memory.status.value
    record.due_at = memory.due_at
    record.last_recalled_at = memory.last_recalled_at
    record.supersedes_memory_id = memory.supersedes_memory_id
    await session.flush()
    return record


async def search_memories(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    terms: list[str],
    limit: int = 8,
) -> list[EpisodicMemoryRecord]:
    """Search one user's memories; every term is matched against summary and evidence."""
    if limit < 1:
        return []
    clean_terms = [term.strip() for term in terms if term.strip()]
    if not clean_terms:
        return []

    statement = select(EpisodicMemoryRecord).where(
        EpisodicMemoryRecord.telegram_user_id == authenticated_telegram_user_id,
    )
    matching_terms = []
    for term in clean_terms:
        pattern = f"%{term}%"
        matching_terms.extend(
            [
                EpisodicMemoryRecord.event_summary.ilike(pattern),
                EpisodicMemoryRecord.evidence_text.ilike(pattern),
            ]
        )
    statement = statement.where(or_(*matching_terms))

    records = await session.scalars(
        statement.order_by(EpisodicMemoryRecord.created_at.desc()).limit(limit)
    )
    return list(records.all())


async def load_open_commitments(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    limit: int = 20,
) -> list[EpisodicMemoryRecord]:
    """Load active promises and commitments made by either participant."""
    if limit < 1:
        return []
    records = await session.scalars(
        select(EpisodicMemoryRecord)
        .where(
            EpisodicMemoryRecord.telegram_user_id == authenticated_telegram_user_id,
            EpisodicMemoryRecord.memory_kind.in_(["promise", "commitment", "plan"]),
            EpisodicMemoryRecord.status == MemoryStatus.ACTIVE.value,
        )
        .order_by(EpisodicMemoryRecord.due_at.is_(None), EpisodicMemoryRecord.due_at)
        .limit(limit)
    )
    return list(records.all())


async def update_memory_status(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    memory_id: str,
    status: MemoryStatus,
) -> EpisodicMemoryRecord:
    """Change lifecycle status without deleting the original evidence."""
    record = await session.scalar(
        select(EpisodicMemoryRecord).where(
            EpisodicMemoryRecord.memory_id == memory_id,
            EpisodicMemoryRecord.telegram_user_id == authenticated_telegram_user_id,
        )
    )
    if record is None:
        raise LookupError("Memory not found for this user.")
    record.status = status.value
    record.updated_at = datetime.now(UTC)
    await session.flush()
    return record


async def mark_memory_recalled(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    memory_id: str,
) -> None:
    """Record that VANTA surfaced this memory in a conversation."""
    record = await session.scalar(
        select(EpisodicMemoryRecord).where(
            EpisodicMemoryRecord.memory_id == memory_id,
            EpisodicMemoryRecord.telegram_user_id == authenticated_telegram_user_id,
        )
    )
    if record is None:
        raise LookupError("Memory not found for this user.")
    record.last_recalled_at = datetime.now(UTC)
    await session.flush()
