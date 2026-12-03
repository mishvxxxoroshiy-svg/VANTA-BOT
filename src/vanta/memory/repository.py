"""Owner-scoped persistence, retrieval, and audit history for episodic memories."""

import hashlib
import math
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import set_committed_value

from vanta.infrastructure.database import (
    ConversationRecord,
    EpisodicMemoryRecord,
    MemoryEmbeddingRecord,
    MemoryEventRecord,
    MessageEmbeddingRecord,
    MessageRecord,
)
from vanta.memory.models import EpisodicMemory, MemoryStatus
from vanta.security.private_fields import (
    reveal_message,
    reveal_private_json,
    reveal_private_text,
    seal_private_json,
    seal_private_text,
)



def _memory_context(owner_id: int, memory_id: str, field: str) -> str:
    return f"memory:{owner_id}:{memory_id}:{field}"


def _decode_memory(session: AsyncSession, record: EpisodicMemoryRecord, owner_id: int):
    for field in ("event_summary", "evidence_text", "interpretation"):
        value = getattr(record, field)
        if value is None:
            continue
        plaintext = reveal_private_text(
            session,
            value,
            context=_memory_context(owner_id, record.memory_id, field),
        )
        if plaintext != value:
            set_committed_value(record, field, plaintext)
    return record


def _encode_memory_field(
    session: AsyncSession,
    *,
    owner_id: int,
    memory_id: str,
    field: str,
    value: str | None,
) -> str | None:
    if value is None:
        return None
    return seal_private_text(
        session,
        value,
        context=_memory_context(owner_id, memory_id, field),
    )


def _decode_memory_event(session: AsyncSession, record: MemoryEventRecord, owner_id: int):
    for field in ("note", "evidence_text"):
        value = getattr(record, field)
        if value is None:
            continue
        plaintext = reveal_private_text(
            session,
            value,
            context=f"memory_event:{owner_id}:{record.event_id}:{field}",
        )
        if plaintext != value:
            set_committed_value(record, field, plaintext)
    return record


async def _verify_source_message(
    session: AsyncSession,
    *,
    source_message_id: int,
    authenticated_telegram_user_id: int,
) -> MessageRecord:
    source = await session.scalar(
        select(MessageRecord)
        .join(
            ConversationRecord,
            MessageRecord.conversation_id == ConversationRecord.id,
        )
        .where(
            MessageRecord.id == source_message_id,
            ConversationRecord.telegram_user_id == authenticated_telegram_user_id,
        )
    )
    if source is None:
        raise PermissionError("Memory source message does not belong to this user.")
    return reveal_message(
        session, source, owner_id=authenticated_telegram_user_id
    )


def _message_embedding_text(message: MessageRecord) -> str:
    return f"Роль: {message.role}. Сообщение: {message.content}"


async def save_message_embedding(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    message_id: int,
    vector: list[float],
    provider: str,
    model: str,
) -> MessageEmbeddingRecord:
    """Persist an embedding only for a message owned by the authenticated user."""
    message = await _verify_source_message(
        session,
        source_message_id=message_id,
        authenticated_telegram_user_id=authenticated_telegram_user_id,
    )
    if not vector or not all(math.isfinite(float(value)) for value in vector):
        raise ValueError("Embedding vector must contain finite numeric values.")

    normalized = [float(value) for value in vector]
    digest = hashlib.sha256(_message_embedding_text(message).encode("utf-8")).hexdigest()
    record = await session.get(MessageEmbeddingRecord, message_id)
    if record is None:
        record = MessageEmbeddingRecord(
            message_id=message_id,
            telegram_user_id=authenticated_telegram_user_id,
        )
        session.add(record)

    record.provider = provider
    record.model = model
    record.dimensions = len(normalized)
    record.content_hash = seal_private_text(
        session,
        digest,
        context=f"message_embedding:{authenticated_telegram_user_id}:{message_id}:content_hash",
    )
    record.vector = seal_private_json(
        session,
        normalized,
        context=f"message_embedding:{authenticated_telegram_user_id}:{message_id}:vector",
    )
    await session.flush()
    return record


async def search_messages_semantic(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    query_vector: list[float],
    model: str,
    limit: int = 8,
    minimum_similarity: float = 0.4,
) -> list[tuple[MessageRecord, float]]:
    """Rank archived messages by cosine similarity without crossing user boundaries."""
    if limit < 1 or not query_vector:
        return []
    if not all(math.isfinite(float(value)) for value in query_vector):
        raise ValueError("Query embedding must contain finite numeric values.")
    query = [float(value) for value in query_vector]
    query_norm = math.sqrt(sum(value * value for value in query))
    if query_norm == 0:
        return []

    rows = await session.execute(
        select(MessageEmbeddingRecord, MessageRecord)
        .join(MessageRecord, MessageEmbeddingRecord.message_id == MessageRecord.id)
        .join(ConversationRecord, MessageRecord.conversation_id == ConversationRecord.id)
        .where(
            MessageEmbeddingRecord.telegram_user_id == authenticated_telegram_user_id,
            ConversationRecord.telegram_user_id == authenticated_telegram_user_id,
            MessageEmbeddingRecord.model == model,
        )
    )

    ranked: list[tuple[MessageRecord, float]] = []
    for embedding, message in rows.all():
        vector = embedding.vector
        message = reveal_message(
            session, message, owner_id=authenticated_telegram_user_id
        )
        if embedding.dimensions != len(query):
            continue
        digest = hashlib.sha256(_message_embedding_text(message).encode("utf-8")).hexdigest()
        stored_digest = reveal_private_text(
            session,
            embedding.content_hash,
            context=f"message_embedding:{authenticated_telegram_user_id}:{message.id}:content_hash",
        )
        if digest != stored_digest:
            continue
        vector = reveal_private_json(
            session,
            vector,
            context=f"message_embedding:{authenticated_telegram_user_id}:{message.id}:vector",
        )
        if not isinstance(vector, list) or len(vector) != len(query):
            continue
        if not isinstance(vector, list) or len(vector) != len(query):
            continue
        vector = [float(value) for value in vector]
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            continue
        similarity = sum(a * b for a, b in zip(query, vector, strict=True)) / (
            query_norm * norm
        )
        if similarity >= minimum_similarity:
            ranked.append((message, similarity))

    ranked.sort(key=lambda item: item[1], reverse=True)
    return ranked[:limit]


async def load_unindexed_messages(
    session: AsyncSession,
    *,
    after_message_id: int = 0,
    limit: int = 25,
) -> list[MessageRecord]:
    """Return a bounded page of archive messages that do not yet have vectors."""
    if limit < 1:
        return []
    rows = await session.execute(
        select(MessageRecord, ConversationRecord.telegram_user_id)
        .join(ConversationRecord, MessageRecord.conversation_id == ConversationRecord.id)
        .outerjoin(
            MessageEmbeddingRecord,
            MessageEmbeddingRecord.message_id == MessageRecord.id,
        )
        .where(
            MessageRecord.id > after_message_id,
            MessageEmbeddingRecord.message_id.is_(None),
        )
        .order_by(MessageRecord.id)
        .limit(limit * 3)
    )
    results = []
    for record, owner_id in rows.all():
        record = reveal_message(session, record, owner_id=owner_id)
        if record.content.startswith("[Вложение Telegram:") and "\nПодпись:" not in record.content:
            continue
        results.append(record)
        if len(results) >= limit:
            break
    return results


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
        await _verify_source_message(
            session,
            source_message_id=memory.source_message_id,
            authenticated_telegram_user_id=authenticated_telegram_user_id,
        )

    if memory.supersedes_memory_id is not None:
        previous = await session.get(EpisodicMemoryRecord, memory.supersedes_memory_id)
        if previous is None or previous.telegram_user_id != authenticated_telegram_user_id:
            raise PermissionError("Superseded memory does not belong to this user.")

    memory_id = memory.memory_id or str(uuid4())
    record = await session.get(EpisodicMemoryRecord, memory_id)
    if record is not None and record.telegram_user_id != authenticated_telegram_user_id:
        raise PermissionError("Cannot modify another user's memory.")

    is_new = record is None
    previous_status = record.status if record is not None else None
    if record is None:
        record = EpisodicMemoryRecord(
            memory_id=memory_id,
            telegram_user_id=authenticated_telegram_user_id,
        )
        session.add(record)

    record.source_message_id = memory.source_message_id
    record.memory_kind = memory.memory_kind.value
    record.actor = memory.actor.value
    record.event_summary = _encode_memory_field(
        session, owner_id=authenticated_telegram_user_id, memory_id=memory_id,
        field="event_summary", value=memory.event_summary,
    )
    record.evidence_text = _encode_memory_field(
        session, owner_id=authenticated_telegram_user_id, memory_id=memory_id,
        field="evidence_text", value=memory.evidence_text,
    )
    record.interpretation = _encode_memory_field(
        session, owner_id=authenticated_telegram_user_id, memory_id=memory_id,
        field="interpretation", value=memory.interpretation,
    )
    record.confidence = memory.confidence.value
    record.status = memory.status.value
    record.due_at = memory.due_at
    record.last_recalled_at = memory.last_recalled_at
    record.supersedes_memory_id = memory.supersedes_memory_id
    await session.flush()

    if is_new or previous_status != record.status:
        event_id = str(uuid4())
        event_type = "created" if is_new else "status_changed"
        session.add(
            MemoryEventRecord(
                event_id=event_id,
                memory_id=record.memory_id,
                telegram_user_id=authenticated_telegram_user_id,
                event_type=event_type,
                previous_status=previous_status,
                new_status=record.status,
                actor="system",
                note=seal_private_text(
                    session,
                    (
                        "Memory extracted and saved; this is not proof that its interpretation is certain."
                        if is_new
                        else "Status changed while saving an updated memory."
                    ),
                    context=f"memory_event:{authenticated_telegram_user_id}:{event_id}:note",
                ),
                evidence_text=(
                    seal_private_text(
                        session,
                        memory.evidence_text,
                        context=f"memory_event:{authenticated_telegram_user_id}:{event_id}:evidence_text",
                    )
                    if memory.evidence_text
                    else None
                ),
                source_message_id=record.source_message_id,
            )
        )
    await session.flush()
    return _decode_memory(session, record, authenticated_telegram_user_id)


async def list_user_memories(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    limit: int = 10,
) -> list[EpisodicMemoryRecord]:
    """List recent memories belonging only to the authenticated user."""
    if limit < 1:
        return []
    records = await session.scalars(
        select(EpisodicMemoryRecord)
        .where(EpisodicMemoryRecord.telegram_user_id == authenticated_telegram_user_id)
        .order_by(EpisodicMemoryRecord.created_at.desc())
        .limit(min(limit, 30))
    )
    return [
        _decode_memory(session, record, authenticated_telegram_user_id)
        for record in records.all()
    ]


async def delete_user_memory(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    memory_id: str,
) -> bool:
    """Delete one memory and its audit/vector rows, after verifying its owner."""
    result = await session.execute(
        delete(EpisodicMemoryRecord).where(
            EpisodicMemoryRecord.memory_id == memory_id,
            EpisodicMemoryRecord.telegram_user_id == authenticated_telegram_user_id,
        )
    )
    await session.flush()
    return result.rowcount == 1


async def search_memories(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    terms: list[str],
    limit: int = 8,
) -> list[EpisodicMemoryRecord]:
    """Search one user's decrypted memories without querying ciphertext."""
    if limit < 1:
        return []
    clean_terms = [term.strip().casefold() for term in terms if term.strip()]
    if not clean_terms:
        return []

    records = await session.scalars(
        select(EpisodicMemoryRecord)
        .where(EpisodicMemoryRecord.telegram_user_id == authenticated_telegram_user_id)
        .order_by(EpisodicMemoryRecord.created_at.desc())
        .limit(5_000)
    )
    matches = []
    for record in records.all():
        record = _decode_memory(session, record, authenticated_telegram_user_id)
        searchable = f"{record.event_summary}\n{record.evidence_text}".casefold()
        if any(term in searchable for term in clean_terms):
            matches.append(record)
            if len(matches) >= limit:
                break
    return matches


def _memory_embedding_text(memory: EpisodicMemoryRecord) -> str:
    return (
        f"Тип: {memory.memory_kind}. "
        f"Событие: {memory.event_summary}. "
        f"Дословное свидетельство: {memory.evidence_text}"
    )


async def save_memory_embedding(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    memory_id: str,
    vector: list[float],
    provider: str,
    model: str,
) -> MemoryEmbeddingRecord:
    """Persist a validated vector only beside a memory owned by this user."""
    memory = await session.scalar(
        select(EpisodicMemoryRecord).where(
            EpisodicMemoryRecord.memory_id == memory_id,
            EpisodicMemoryRecord.telegram_user_id == authenticated_telegram_user_id,
        )
    )
    if memory is None:
        raise LookupError("Memory not found for this user.")
    memory = _decode_memory(session, memory, authenticated_telegram_user_id)
    if not vector or not all(math.isfinite(float(value)) for value in vector):
        raise ValueError("Embedding vector must contain finite numeric values.")

    normalized = [float(value) for value in vector]
    digest = hashlib.sha256(_memory_embedding_text(memory).encode("utf-8")).hexdigest()
    record = await session.get(MemoryEmbeddingRecord, memory_id)
    if record is None:
        record = MemoryEmbeddingRecord(
            memory_id=memory_id,
            telegram_user_id=authenticated_telegram_user_id,
        )
        session.add(record)

    record.provider = provider
    record.model = model
    record.dimensions = len(normalized)
    record.content_hash = seal_private_text(
        session,
        digest,
        context=f"memory_embedding:{authenticated_telegram_user_id}:{memory_id}:content_hash",
    )
    record.vector = seal_private_json(
        session,
        normalized,
        context=f"memory_embedding:{authenticated_telegram_user_id}:{memory_id}:vector",
    )
    await session.flush()
    return record


async def search_memories_semantic(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    query_vector: list[float],
    model: str,
    limit: int = 8,
    minimum_similarity: float = 0.35,
) -> list[tuple[EpisodicMemoryRecord, float]]:
    """Rank one user's indexed memories by cosine similarity."""
    if limit < 1 or not query_vector:
        return []
    if not all(math.isfinite(float(value)) for value in query_vector):
        raise ValueError("Query embedding must contain finite numeric values.")
    query = [float(value) for value in query_vector]
    query_norm = math.sqrt(sum(value * value for value in query))
    if query_norm == 0:
        return []

    rows = await session.execute(
        select(MemoryEmbeddingRecord, EpisodicMemoryRecord)
        .join(
            EpisodicMemoryRecord,
            MemoryEmbeddingRecord.memory_id == EpisodicMemoryRecord.memory_id,
        )
        .where(
            MemoryEmbeddingRecord.telegram_user_id == authenticated_telegram_user_id,
            EpisodicMemoryRecord.telegram_user_id == authenticated_telegram_user_id,
            MemoryEmbeddingRecord.model == model,
            EpisodicMemoryRecord.status != MemoryStatus.SUPERSEDED.value,
        )
    )

    ranked: list[tuple[EpisodicMemoryRecord, float]] = []
    for embedding, memory in rows.all():
        vector = embedding.vector
        memory = _decode_memory(session, memory, authenticated_telegram_user_id)
        if embedding.dimensions != len(query):
            continue
        digest = hashlib.sha256(_memory_embedding_text(memory).encode("utf-8")).hexdigest()
        stored_digest = reveal_private_text(
            session,
            embedding.content_hash,
            context=f"memory_embedding:{authenticated_telegram_user_id}:{memory.memory_id}:content_hash",
        )
        if digest != stored_digest:
            # A changed memory must be re-embedded before semantic recall.
            continue
        vector = reveal_private_json(
            session,
            vector,
            context=f"memory_embedding:{authenticated_telegram_user_id}:{memory.memory_id}:vector",
        )
        vector = [float(value) for value in vector]
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            continue
        similarity = sum(a * b for a, b in zip(query, vector, strict=True)) / (
            query_norm * norm
        )
        if similarity >= minimum_similarity:
            ranked.append((memory, similarity))

    ranked.sort(key=lambda item: item[1], reverse=True)
    return ranked[:limit]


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
    return [
        _decode_memory(session, record, authenticated_telegram_user_id)
        for record in records.all()
    ]


async def update_memory_status(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    memory_id: str,
    status: MemoryStatus,
    changed_by: str = "system",
    note: str | None = None,
    evidence_text: str | None = None,
    source_message_id: int | None = None,
) -> EpisodicMemoryRecord:
    """Update status and append an audit event without erasing prior evidence.

    A status change is an interpretation, not a rewrite of the original event.
    Callers should provide a source message and verbatim evidence when available.
    """
    if changed_by not in {"user", "vanta", "system"}:
        raise ValueError("changed_by must be user, vanta, or system.")
    if evidence_text is not None and source_message_id is None:
        raise ValueError("Evidence text requires a source message.")
    if source_message_id is not None:
        source = await _verify_source_message(
            session,
            source_message_id=source_message_id,
            authenticated_telegram_user_id=authenticated_telegram_user_id,
        )
        if evidence_text is not None and evidence_text not in source.content:
            raise ValueError("Lifecycle evidence must be verbatim source-message text.")

    record = await session.scalar(
        select(EpisodicMemoryRecord).where(
            EpisodicMemoryRecord.memory_id == memory_id,
            EpisodicMemoryRecord.telegram_user_id == authenticated_telegram_user_id,
        )
    )
    if record is None:
        raise LookupError("Memory not found for this user.")
    record = _decode_memory(session, record, authenticated_telegram_user_id)

    previous_status = record.status
    if previous_status == status.value:
        return record

    record.status = status.value
    record.updated_at = datetime.now(UTC)
    event_id = str(uuid4())
    session.add(
        MemoryEventRecord(
            event_id=event_id,
            memory_id=record.memory_id,
            telegram_user_id=authenticated_telegram_user_id,
            event_type="status_changed",
            previous_status=previous_status,
            new_status=status.value,
            actor=changed_by,
            note=(
                seal_private_text(
                    session, note,
                    context=f"memory_event:{authenticated_telegram_user_id}:{event_id}:note",
                )
                if note is not None
                else None
            ),
            evidence_text=(
                seal_private_text(
                    session, evidence_text,
                    context=f"memory_event:{authenticated_telegram_user_id}:{event_id}:evidence_text",
                )
                if evidence_text is not None
                else None
            ),
            source_message_id=source_message_id,
        )
    )
    await session.flush()
    return record


async def load_memory_events(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    memory_id: str,
    limit: int = 50,
) -> list[MemoryEventRecord]:
    """Load a memory's audit timeline, restricted to its authenticated owner."""
    if limit < 1:
        return []
    records = await session.scalars(
        select(MemoryEventRecord)
        .where(
            MemoryEventRecord.memory_id == memory_id,
            MemoryEventRecord.telegram_user_id == authenticated_telegram_user_id,
        )
        .order_by(MemoryEventRecord.created_at, MemoryEventRecord.event_id)
        .limit(limit)
    )
    return [
        _decode_memory_event(session, record, authenticated_telegram_user_id)
        for record in records.all()
    ]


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
