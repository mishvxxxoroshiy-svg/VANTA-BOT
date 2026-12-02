"""Persistence tests for evidence-linked user relationship episodes."""

import pytest

from vanta.infrastructure.database import create_database
from vanta.infrastructure.repositories import (
    append_message,
    get_or_create_conversation,
    load_relationship_profile,
    save_relationship_profile,
)
from vanta.relationships.engine import RelationshipEngine
from vanta.relationships.models import (
    InterpretationConfidence,
    RelationshipSignal,
)


@pytest.fixture
async def database(tmp_path):
    db = create_database(f"sqlite+aiosqlite:///{tmp_path / 'relationships.db'}")
    await db.initialize()
    yield db
    await db.close()


async def source_message(database, user_id: int, content: str) -> int:
    async with database.sessions() as session:
        conversation = await get_or_create_conversation(
            session,
            authenticated_telegram_user_id=user_id,
            telegram_chat_id=user_id,
            chat_type="private",
        )
        message = await append_message(
            session,
            authenticated_telegram_user_id=user_id,
            conversation_id=conversation.id,
            role="user",
            content=content,
        )
        await session.commit()
        return message.id


@pytest.mark.asyncio
async def test_relationship_episode_persists_exact_source_evidence(database):
    source_id = await source_message(database, 101, "Мне было обидно.")
    engine = RelationshipEngine()
    profile = engine.create_profile("101")
    profile = engine.record_episode(
        profile,
        telegram_user_id="101",
        signal=RelationshipSignal.CONFLICT,
        event_description="Собеседник сообщил, что шутка его задела.",
        observed_user_response="Мне было обидно.",
        evidence_text="Мне было обидно.",
        evidence_actor="user",
        source_message_id=source_id,
        vanta_interpretation="Возможно, была задета личная граница.",
        interpretation_confidence=InterpretationConfidence.MODERATE,
        unresolved=True,
    )

    async with database.sessions() as session:
        await save_relationship_profile(
            session, profile, authenticated_telegram_user_id=101
        )
        await session.commit()

    async with database.sessions() as session:
        restored = await load_relationship_profile(session, 101)

    assert restored is not None
    episode = restored.episodes[0]
    assert episode.evidence_text == "Мне было обидно."
    assert episode.evidence_actor == "user"
    assert episode.source_message_id == source_id
    assert episode.unresolved is True


@pytest.mark.asyncio
async def test_relationship_episode_rejects_foreign_or_nonverbatim_evidence(database):
    source_id = await source_message(database, 101, "Мне было неприятно.")
    engine = RelationshipEngine()
    profile = engine.create_profile("202")
    profile = engine.record_episode(
        profile,
        telegram_user_id="202",
        signal=RelationshipSignal.CONFLICT,
        event_description="Произошёл конфликт.",
        evidence_text="Мне было неприятно.",
        evidence_actor="user",
        source_message_id=source_id,
    )

    async with database.sessions() as session:
        with pytest.raises(PermissionError):
            await save_relationship_profile(
                session, profile, authenticated_telegram_user_id=202
            )


@pytest.mark.asyncio
async def test_relationship_episode_rejects_nonverbatim_source_quote(database):
    source_id = await source_message(database, 101, "Мне было неприятно.")
    profile = RelationshipEngine().create_profile("101")
    profile = RelationshipEngine().record_episode(
        profile,
        telegram_user_id="101",
        signal=RelationshipSignal.CONFLICT,
        event_description="Произошёл конфликт.",
        evidence_text="Мне было очень неприятно.",
        evidence_actor="user",
        source_message_id=source_id,
    )

    async with database.sessions() as session:
        with pytest.raises(ValueError):
            await save_relationship_profile(
                session, profile, authenticated_telegram_user_id=101
            )
        await session.rollback()
