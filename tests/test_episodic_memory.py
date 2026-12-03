"""Tests for evidence-linked episodic memory and owner isolation."""

import pytest

from vanta.infrastructure.database import (
    CharacterContributionRecord,
    CharacterDevelopmentEventRecord,
    MessageEmbeddingRecord,
    MessageRecord,
    RelationshipEpisodeRecord,
    RelationshipProfileRecord,
    UserRecord,
    create_database,
)
from vanta.infrastructure.repositories import (
    append_message,
    delete_user_data,
    get_or_create_conversation,
)
from vanta.memory.extraction import extract_memories
from vanta.memory.models import (
    EpisodicMemory,
    MemoryActor,
    MemoryConfidence,
    MemoryKind,
    MemoryStatus,
)
from vanta.memory.repository import (
    delete_user_memory,
    list_user_memories,
    load_memory_events,
    load_open_commitments,
    load_unindexed_messages,
    save_memory,
    save_memory_embedding,
    save_message_embedding,
    search_memories,
    search_memories_semantic,
    search_messages_semantic,
    update_memory_status,
)
from vanta.models.base import GenerationResult


@pytest.fixture
async def database(tmp_path):
    db = create_database(f"sqlite+aiosqlite:///{tmp_path / 'episodic.db'}")
    await db.initialize()
    yield db
    await db.close()


async def create_source_message(database, user_id: int, text: str) -> int:
    async with database.sessions() as session:
        conversation = await get_or_create_conversation(
            session,
            authenticated_telegram_user_id=user_id,
            telegram_chat_id=user_id,
            chat_type="private",
        )
        record = await append_message(
            session,
            authenticated_telegram_user_id=user_id,
            conversation_id=conversation.id,
            role="user",
            content=text,
        )
        await session.commit()
        return record.id


@pytest.mark.asyncio
async def test_memory_is_persisted_with_exact_evidence_and_retrieved(database):
    source_id = await create_source_message(
        database, 101, "Обещаю, что на выходных расскажу тебе эту историю."
    )
    memory = EpisodicMemory(
        telegram_user_id=101,
        source_message_id=source_id,
        memory_kind=MemoryKind.PROMISE,
        actor=MemoryActor.USER,
        event_summary="Пользователь пообещал рассказать историю на выходных.",
        evidence_text="Обещаю, что на выходных расскажу тебе эту историю.",
        confidence=MemoryConfidence.HIGH,
    )

    async with database.sessions() as session:
        saved = await save_memory(
            session, memory, authenticated_telegram_user_id=101
        )
        await session.commit()
        memory_id = saved.memory_id

    async with database.sessions() as session:
        found = await search_memories(
            session,
            authenticated_telegram_user_id=101,
            terms=["историю"],
        )
        open_items = await load_open_commitments(
            session, authenticated_telegram_user_id=101
        )

    assert len(found) == 1
    assert found[0].memory_id == memory_id
    assert found[0].evidence_text == memory.evidence_text
    assert len(open_items) == 1
    assert open_items[0].status == MemoryStatus.ACTIVE.value


@pytest.mark.asyncio
async def test_memory_source_message_must_belong_to_authenticated_user(database):
    source_id = await create_source_message(database, 101, "Моё обещание.")

    async with database.sessions() as session:
        with pytest.raises(PermissionError):
            await save_memory(
                session,
                EpisodicMemory(
                    telegram_user_id=202,
                    source_message_id=source_id,
                    memory_kind=MemoryKind.PROMISE,
                    actor=MemoryActor.USER,
                    event_summary="Чужое обещание.",
                    evidence_text="Моё обещание.",
                ),
                authenticated_telegram_user_id=202,
            )


@pytest.mark.asyncio
async def test_user_cannot_search_or_change_another_users_memory(database):
    source_id = await create_source_message(database, 101, "Я обещаю вернуться.")
    async with database.sessions() as session:
        saved = await save_memory(
            session,
            EpisodicMemory(
                telegram_user_id=101,
                source_message_id=source_id,
                memory_kind=MemoryKind.PROMISE,
                actor=MemoryActor.USER,
                event_summary="Пользователь обещал вернуться.",
                evidence_text="Я обещаю вернуться.",
            ),
            authenticated_telegram_user_id=101,
        )
        await session.commit()
        memory_id = saved.memory_id

    async with database.sessions() as session:
        assert await search_memories(
            session,
            authenticated_telegram_user_id=202,
            terms=["обещаю"],
        ) == []
        with pytest.raises(LookupError):
            await update_memory_status(
                session,
                authenticated_telegram_user_id=202,
                memory_id=memory_id,
                status=MemoryStatus.FULFILLED,
            )


@pytest.mark.asyncio
async def test_memory_status_changes_without_deleting_evidence(database):
    source_id = await create_source_message(database, 101, "Я расскажу позже.")
    async with database.sessions() as session:
        saved = await save_memory(
            session,
            EpisodicMemory(
                telegram_user_id=101,
                source_message_id=source_id,
                memory_kind=MemoryKind.PROMISE,
                actor=MemoryActor.USER,
                event_summary="Обещал рассказать позже.",
                evidence_text="Я расскажу позже.",
            ),
            authenticated_telegram_user_id=101,
        )
        await session.commit()
        memory_id = saved.memory_id

    async with database.sessions() as session:
        updated = await update_memory_status(
            session,
            authenticated_telegram_user_id=101,
            memory_id=memory_id,
            status=MemoryStatus.FULFILLED,
            changed_by="user",
            note="Пользователь подтвердил, что уже рассказал эту историю.",
            evidence_text="Я расскажу позже.",
            source_message_id=source_id,
        )
        events = await load_memory_events(
            session,
            authenticated_telegram_user_id=101,
            memory_id=memory_id,
        )
        await session.commit()

    assert updated.status == MemoryStatus.FULFILLED.value
    assert updated.evidence_text == "Я расскажу позже."
    assert [event.event_type for event in events] == ["created", "status_changed"]
    assert events[0].new_status == MemoryStatus.ACTIVE.value
    assert events[1].previous_status == MemoryStatus.ACTIVE.value
    assert events[1].new_status == MemoryStatus.FULFILLED.value
    assert events[1].actor == "user"
    assert events[1].evidence_text == "Я расскажу позже."


class FakeProvider:
    def __init__(self, response: str) -> None:
        self.response = response

    async def generate(self, request):
        return GenerationResult(
            text=self.response,
            provider="fake",
            model="test",
        )

    async def close(self):
        return None


@pytest.mark.asyncio
async def test_extractor_accepts_only_candidates_with_verbatim_evidence():
    provider = FakeProvider(
        '[{"memory_kind":"promise","actor":"user",'
        '"event_summary":"Пользователь обещал рассказать историю.",'
        '"evidence_text":"Я обещаю рассказать историю.",'
        '"interpretation":null,"confidence":"high","due_at":null}]'
    )
    candidates = await extract_memories(
        provider,
        user_message="Я обещаю рассказать историю.",
        assistant_message="Хорошо, буду ждать.",
    )
    assert len(candidates) == 1
    assert candidates[0].memory_kind is MemoryKind.PROMISE


@pytest.mark.asyncio
async def test_extractor_discards_candidates_without_verbatim_evidence():
    provider = FakeProvider(
        '[{"memory_kind":"promise","actor":"user",'
        '"event_summary":"Пользователь обещал приехать.",'
        '"evidence_text":"Я обещаю приехать завтра.",'
        '"interpretation":null,"confidence":"high","due_at":null}]'
    )
    candidates = await extract_memories(
        provider,
        user_message="Может быть, когда-нибудь приеду.",
        assistant_message="Понятно.",
    )
    assert candidates == []


@pytest.mark.asyncio
async def test_semantic_search_finds_paraphrase_and_is_owner_scoped(database):
    source_id = await create_source_message(
        database, 101, "Надо будет как-нибудь съездить к морю."
    )
    async with database.sessions() as session:
        saved = await save_memory(
            session,
            EpisodicMemory(
                telegram_user_id=101,
                source_message_id=source_id,
                memory_kind=MemoryKind.PLAN,
                actor=MemoryActor.SHARED,
                event_summary="Мы обсуждали будущую поездку к морскому побережью.",
                evidence_text="Надо будет как-нибудь съездить к морю.",
            ),
            authenticated_telegram_user_id=101,
        )
        await save_memory_embedding(
            session,
            authenticated_telegram_user_id=101,
            memory_id=saved.memory_id,
            vector=[1.0, 0.0, 0.0],
            provider="test",
            model="test-embedding",
        )
        await session.commit()
        memory_id = saved.memory_id

    async with database.sessions() as session:
        found = await search_memories_semantic(
            session,
            authenticated_telegram_user_id=101,
            query_vector=[0.99, 0.1, 0.0],
            model="test-embedding",
            minimum_similarity=0.8,
        )
        other_user = await search_memories_semantic(
            session,
            authenticated_telegram_user_id=202,
            query_vector=[1.0, 0.0, 0.0],
            model="test-embedding",
        )

    assert len(found) == 1
    assert found[0][0].memory_id == memory_id
    assert found[0][1] > 0.99
    assert other_user == []


@pytest.mark.asyncio
async def test_semantic_search_ignores_stale_or_dimension_mismatched_vectors(database):
    source_id = await create_source_message(database, 101, "Я хочу путешествовать.")
    async with database.sessions() as session:
        saved = await save_memory(
            session,
            EpisodicMemory(
                telegram_user_id=101,
                source_message_id=source_id,
                memory_kind=MemoryKind.PLAN,
                actor=MemoryActor.USER,
                event_summary="Пользователь хочет путешествовать.",
                evidence_text="Я хочу путешествовать.",
            ),
            authenticated_telegram_user_id=101,
        )
        await save_memory_embedding(
            session,
            authenticated_telegram_user_id=101,
            memory_id=saved.memory_id,
            vector=[1.0, 0.0],
            provider="test",
            model="test-embedding",
        )
        await session.commit()

    async with database.sessions() as session:
        found = await search_memories_semantic(
            session,
            authenticated_telegram_user_id=101,
            query_vector=[1.0, 0.0, 0.0],
            model="test-embedding",
        )

    assert found == []


@pytest.mark.asyncio
async def test_semantic_archive_search_is_owner_scoped_and_hash_checked(database):
    first_id = await create_source_message(
        database, 101, "Когда-нибудь хочу увидеть северное сияние."
    )
    second_id = await create_source_message(
        database, 202, "Я мечтаю о путешествии на север."
    )

    async with database.sessions() as session:
        await save_message_embedding(
            session,
            authenticated_telegram_user_id=101,
            message_id=first_id,
            vector=[1.0, 0.0, 0.0],
            provider="test",
            model="test-embedding",
        )
        await save_message_embedding(
            session,
            authenticated_telegram_user_id=202,
            message_id=second_id,
            vector=[1.0, 0.0, 0.0],
            provider="test",
            model="test-embedding",
        )
        await session.commit()

    async with database.sessions() as session:
        found = await search_messages_semantic(
            session,
            authenticated_telegram_user_id=101,
            query_vector=[0.99, 0.1, 0.0],
            model="test-embedding",
            minimum_similarity=0.8,
        )
        assert [message.id for message, _score in found] == [first_id]

        source = await session.get(MessageRecord, first_id)
        source.content = "Исправленное содержание исходного сообщения."
        await session.commit()

    async with database.sessions() as session:
        stale = await search_messages_semantic(
            session,
            authenticated_telegram_user_id=101,
            query_vector=[1.0, 0.0, 0.0],
            model="test-embedding",
        )

    assert stale == []


@pytest.mark.asyncio
async def test_archive_backfill_lists_only_unindexed_text_messages(database):
    first_id = await create_source_message(database, 101, "Первое сообщение для индекса.")
    second_id = await create_source_message(database, 101, "Второе сообщение для индекса.")

    async with database.sessions() as session:
        await save_message_embedding(
            session,
            authenticated_telegram_user_id=101,
            message_id=first_id,
            vector=[0.5, 0.5],
            provider="test",
            model="test-embedding",
        )
        await session.commit()

    async with database.sessions() as session:
        pending = await load_unindexed_messages(session, limit=10)

    assert [message.id for message in pending] == [second_id]


@pytest.mark.asyncio
async def test_archive_embedding_rejects_message_owned_by_another_user(database):
    source_id = await create_source_message(database, 101, "Личное сообщение пользователя.")
    async with database.sessions() as session:
        with pytest.raises(PermissionError):
            await save_message_embedding(
                session,
                authenticated_telegram_user_id=202,
                message_id=source_id,
                vector=[1.0, 0.0],
                provider="test",
                model="test-embedding",
            )


@pytest.mark.asyncio
async def test_user_can_list_and_delete_only_their_own_memory(database):
    first_source = await create_source_message(database, 101, "Я обещаю вернуться.")
    second_source = await create_source_message(database, 202, "Я планирую поездку.")
    async with database.sessions() as session:
        first = await save_memory(
            session,
            EpisodicMemory(
                telegram_user_id=101,
                source_message_id=first_source,
                memory_kind=MemoryKind.PROMISE,
                actor=MemoryActor.USER,
                event_summary="Обещание вернуться.",
                evidence_text="Я обещаю вернуться.",
            ),
            authenticated_telegram_user_id=101,
        )
        second = await save_memory(
            session,
            EpisodicMemory(
                telegram_user_id=202,
                source_message_id=second_source,
                memory_kind=MemoryKind.PLAN,
                actor=MemoryActor.USER,
                event_summary="План поездки.",
                evidence_text="Я планирую поездку.",
            ),
            authenticated_telegram_user_id=202,
        )
        await session.commit()

    async with database.sessions() as session:
        assert [item.memory_id for item in await list_user_memories(
            session, authenticated_telegram_user_id=101
        )] == [first.memory_id]
        assert await delete_user_memory(
            session,
            authenticated_telegram_user_id=101,
            memory_id=second.memory_id,
        ) is False
        assert await delete_user_memory(
            session,
            authenticated_telegram_user_id=101,
            memory_id=first.memory_id,
        ) is True
        await session.commit()

    async with database.sessions() as session:
        assert await list_user_memories(
            session, authenticated_telegram_user_id=101
        ) == []
        assert [item.memory_id for item in await list_user_memories(
            session, authenticated_telegram_user_id=202
        )] == [second.memory_id]


@pytest.mark.asyncio
async def test_full_private_data_deletion_cascades_to_archive_and_memories(database):
    source_id = await create_source_message(database, 101, "Мой частный план.")
    async with database.sessions() as session:
        saved = await save_memory(
            session,
            EpisodicMemory(
                telegram_user_id=101,
                source_message_id=source_id,
                memory_kind=MemoryKind.PLAN,
                actor=MemoryActor.USER,
                event_summary="Частный план.",
                evidence_text="Мой частный план.",
            ),
            authenticated_telegram_user_id=101,
        )
        await save_memory_embedding(
            session,
            authenticated_telegram_user_id=101,
            memory_id=saved.memory_id,
            vector=[1.0, 0.0],
            provider="test",
            model="test-embedding",
        )
        await session.commit()

        await session.execute(
            MessageEmbeddingRecord.__table__.insert().values(
                message_id=source_id,
                telegram_user_id=101,
                provider="test",
                model="test-embedding",
                dimensions=2,
                content_hash="a" * 64,
                vector=[1.0, 0.0],
            )
        )
        await session.execute(
            CharacterContributionRecord.__table__.insert().values(
                telegram_user_id=101,
                enabled=True,
            )
        )
        await session.execute(
            RelationshipProfileRecord.__table__.insert().values(
                telegram_user_id=101,
                relationship_summary="Private relationship.",
                communication_observations=[],
                boundaries=[],
            )
        )
        await session.execute(
            RelationshipEpisodeRecord.__table__.insert().values(
                episode_id="relationship-episode-101",
                telegram_user_id=101,
                signal="conflict",
                event_description="Private relationship event.",
                interpretation_confidence="low",
                unresolved=True,
            )
        )
        await session.execute(
            CharacterDevelopmentEventRecord.__table__.insert().values(
                event_id="global-development-event",
                decision="adopt_interest",
                summary="A shared VANTA interest.",
                state_version=1,
            )
        )
        await session.commit()

    async with database.sessions() as session:
        assert await delete_user_data(
            session, authenticated_telegram_user_id=101
        ) is True
        await session.commit()

    async with database.sessions() as session:
        assert await session.get(UserRecord, 101) is None
        assert await session.get(MessageRecord, source_id) is None
        assert await list_user_memories(
            session, authenticated_telegram_user_id=101
        ) == []


@pytest.mark.asyncio
async def test_private_memory_fields_are_encrypted_and_decrypted_for_owner(tmp_path):
    from sqlalchemy import select

    from vanta.infrastructure.database import EpisodicMemoryRecord, MemoryEventRecord
    from vanta.security.encryption import FieldCipher

    cipher = FieldCipher(keys={"memory-key": b"v" * 32}, active_key_id="memory-key")
    db = create_database(
        f"sqlite+aiosqlite:///{tmp_path / 'encrypted-memory.db'}",
        field_cipher=cipher,
    )
    await db.initialize()
    try:
        source_id = await create_source_message(
            db, 1201, "После разговора я почувствовал облегчение и грусть."
        )
        memory = EpisodicMemory(
            telegram_user_id=1201,
            source_message_id=source_id,
            memory_kind=MemoryKind.IMPORTANT_EVENT,
            actor=MemoryActor.USER,
            event_summary="Смешанные чувства после важного разговора.",
            evidence_text="После разговора я почувствовал облегчение и грусть.",
            interpretation="Возможны одновременно облегчение и печаль.",
            confidence=MemoryConfidence.MODERATE,
        )
        async with db.sessions() as session:
            saved = await save_memory(
                session, memory, authenticated_telegram_user_id=1201
            )
            memory_id = saved.memory_id
            await session.commit()

        async with db.sessions() as session:
            stored = await session.scalar(select(EpisodicMemoryRecord))
            event = await session.scalar(select(MemoryEventRecord))
            assert stored.event_summary.startswith("v1:memory-key:")
            assert stored.evidence_text.startswith("v1:memory-key:")
            assert stored.interpretation.startswith("v1:memory-key:")
            assert event.evidence_text.startswith("v1:memory-key:")
            assert "облегчение" not in stored.evidence_text

        async with db.sessions() as session:
            found = await list_user_memories(
                session, authenticated_telegram_user_id=1201
            )
            events = await load_memory_events(
                session,
                authenticated_telegram_user_id=1201,
                memory_id=memory_id,
            )
        assert found[0].event_summary == "Смешанные чувства после важного разговора."
        assert found[0].evidence_text == "После разговора я почувствовал облегчение и грусть."
        assert found[0].interpretation == "Возможны одновременно облегчение и печаль."
        assert events[0].evidence_text == "После разговора я почувствовал облегчение и грусть."
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_private_embedding_vectors_and_hashes_are_encrypted(tmp_path):
    from sqlalchemy import select

    from vanta.infrastructure.database import MemoryEmbeddingRecord
    from vanta.security.encryption import FieldCipher

    cipher = FieldCipher(keys={"vector-key": b"e" * 32}, active_key_id="vector-key")
    db = create_database(
        f"sqlite+aiosqlite:///{tmp_path / 'encrypted-vectors.db'}",
        field_cipher=cipher,
    )
    await db.initialize()
    try:
        source_id = await create_source_message(
            db, 1401, "Я хочу научиться лучше понимать сложные чувства."
        )
        async with db.sessions() as session:
            await save_message_embedding(
                session,
                authenticated_telegram_user_id=1401,
                message_id=source_id,
                vector=[1.0, 0.0, 0.0],
                provider="test",
                model="private-test",
            )
            memory = await save_memory(
                session,
                EpisodicMemory(
                    telegram_user_id=1401,
                    source_message_id=source_id,
                    memory_kind=MemoryKind.IMPORTANT_EVENT,
                    actor=MemoryActor.USER,
                    event_summary="Желание глубже понимать эмоции.",
                    evidence_text="Я хочу научиться лучше понимать сложные чувства.",
                ),
                authenticated_telegram_user_id=1401,
            )
            await save_memory_embedding(
                session,
                authenticated_telegram_user_id=1401,
                memory_id=memory.memory_id,
                vector=[0.0, 1.0, 0.0],
                provider="test",
                model="private-test",
            )
            await session.commit()
            memory_id = memory.memory_id

        async with db.sessions() as session:
            message_vector = await session.scalar(select(MessageEmbeddingRecord))
            memory_vector = await session.scalar(select(MemoryEmbeddingRecord))
            assert message_vector.content_hash.startswith("v1:vector-key:")
            assert isinstance(message_vector.vector, str)
            assert message_vector.vector.startswith("v1:vector-key:")
            assert memory_vector.content_hash.startswith("v1:vector-key:")
            assert isinstance(memory_vector.vector, str)
            assert memory_vector.vector.startswith("v1:vector-key:")

        async with db.sessions() as session:
            messages = await search_messages_semantic(
                session,
                authenticated_telegram_user_id=1401,
                query_vector=[1.0, 0.0, 0.0],
                model="private-test",
                minimum_similarity=0.9,
            )
            memories = await search_memories_semantic(
                session,
                authenticated_telegram_user_id=1401,
                query_vector=[0.0, 1.0, 0.0],
                model="private-test",
                minimum_similarity=0.9,
            )
        assert [item.id for item, _score in messages] == [source_id]
        assert [item.memory_id for item, _score in memories] == [memory_id]
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_legacy_memory_and_embedding_backfills_preserve_private_reads(tmp_path):
    from sqlalchemy import select

    from vanta.infrastructure.database import (
        EpisodicMemoryRecord,
        MemoryEmbeddingRecord,
        MemoryEventRecord,
        MessageEmbeddingRecord,
    )
    from vanta.security.backfill import (
        encrypt_legacy_memory_embeddings_page,
        encrypt_legacy_memory_events_page,
        encrypt_legacy_memories_page,
        encrypt_legacy_message_embeddings_page,
        encrypt_legacy_messages,
    )
    from vanta.security.encryption import FieldCipher

    url = f"sqlite+aiosqlite:///{tmp_path / 'legacy-private-backfill.db'}"
    plain_db = create_database(url)
    await plain_db.initialize()
    source_id = await create_source_message(
        plain_db, 1501, "Я хочу научиться понимать свои противоречивые чувства."
    )
    async with plain_db.sessions() as session:
        memory = await save_memory(
            session,
            EpisodicMemory(
                telegram_user_id=1501,
                source_message_id=source_id,
                memory_kind=MemoryKind.IMPORTANT_EVENT,
                actor=MemoryActor.USER,
                event_summary="Размышление о сложных чувствах.",
                evidence_text="Я хочу научиться понимать свои противоречивые чувства.",
            ),
            authenticated_telegram_user_id=1501,
        )
        await save_message_embedding(
            session,
            authenticated_telegram_user_id=1501,
            message_id=source_id,
            vector=[1.0, 0.0],
            provider="test",
            model="backfill-test",
        )
        await save_memory_embedding(
            session,
            authenticated_telegram_user_id=1501,
            memory_id=memory.memory_id,
            vector=[0.0, 1.0],
            provider="test",
            model="backfill-test",
        )
        await session.commit()
        memory_id = memory.memory_id
    await plain_db.close()

    cipher = FieldCipher(keys={"backfill": b"b" * 32}, active_key_id="backfill")
    encrypted_db = create_database(url, field_cipher=cipher)
    try:
        await encrypted_db.initialize()
        async with encrypted_db.sessions() as session:
            assert await encrypt_legacy_messages(session, batch_size=10) == 1
            changed, _cursor, more = await encrypt_legacy_memories_page(
                session, batch_size=10
            )
            assert changed == 1 and more is False
            changed, _cursor, more = await encrypt_legacy_memory_events_page(
                session, batch_size=10
            )
            assert changed == 1 and more is False
            changed, _cursor, more = await encrypt_legacy_message_embeddings_page(
                session, batch_size=10
            )
            assert changed == 1 and more is False
            changed, _cursor, more = await encrypt_legacy_memory_embeddings_page(
                session, batch_size=10
            )
            assert changed == 1 and more is False

        async with encrypted_db.sessions() as session:
            stored_memory = await session.scalar(select(EpisodicMemoryRecord))
            stored_event = await session.scalar(select(MemoryEventRecord))
            stored_message_vector = await session.scalar(select(MessageEmbeddingRecord))
            stored_memory_vector = await session.scalar(select(MemoryEmbeddingRecord))
            assert stored_memory.event_summary.startswith("v1:backfill:")
            assert stored_event.evidence_text.startswith("v1:backfill:")
            assert stored_message_vector.content_hash.startswith("v1:backfill:")
            assert stored_message_vector.vector.startswith("v1:backfill:")
            assert stored_memory_vector.content_hash.startswith("v1:backfill:")
            assert stored_memory_vector.vector.startswith("v1:backfill:")

        async with encrypted_db.sessions() as session:
            restored = await list_user_memories(
                session, authenticated_telegram_user_id=1501
            )
            semantic = await search_memories_semantic(
                session,
                authenticated_telegram_user_id=1501,
                query_vector=[0.0, 1.0],
                model="backfill-test",
            )
        assert restored[0].event_summary == "Размышление о сложных чувствах."
        assert semantic[0][0].memory_id == memory_id
    finally:
        await encrypted_db.close()
