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


@pytest.mark.asyncio
async def test_relationship_profile_and_episode_fields_are_encrypted(tmp_path):
    from sqlalchemy import select

    from vanta.infrastructure.database import RelationshipEpisodeRecord, RelationshipProfileRecord
    from vanta.security.encryption import FieldCipher

    cipher = FieldCipher(keys={"relation-key": b"r" * 32}, active_key_id="relation-key")
    db = create_database(
        f"sqlite+aiosqlite:///{tmp_path / 'encrypted-relationships.db'}",
        field_cipher=cipher,
    )
    await db.initialize()
    try:
        source_id = await source_message(db, 1301, "Мне было больно и одиноко.")
        profile = RelationshipEngine().create_profile("1301")
        profile.relationship_summary = "Важен спокойный и честный разговор."
        profile.communication_observations = ["При сильной обиде нужно время."]
        profile.boundaries = ["Не обесценивать чувства."]
        profile = RelationshipEngine().record_episode(
            profile,
            telegram_user_id="1301",
            signal=RelationshipSignal.CONFLICT,
            event_description="Возникло эмоционально трудное разногласие.",
            observed_user_response="Мне было больно и одиноко.",
            evidence_text="Мне было больно и одиноко.",
            evidence_actor="user",
            source_message_id=source_id,
            vanta_interpretation="Возможно, человеку требовалось признание переживания.",
            interpretation_confidence=InterpretationConfidence.MODERATE,
            unresolved=True,
        )
        async with db.sessions() as session:
            await save_relationship_profile(
                session, profile, authenticated_telegram_user_id=1301
            )
            await session.commit()

        async with db.sessions() as session:
            stored_profile = await session.get(RelationshipProfileRecord, 1301)
            stored_episode = await session.scalar(select(RelationshipEpisodeRecord))
            assert stored_profile.relationship_summary.startswith("v1:relation-key:")
            assert stored_profile.communication_observations[0].startswith("v1:relation-key:")
            assert stored_episode.event_description.startswith("v1:relation-key:")
            assert stored_episode.evidence_text.startswith("v1:relation-key:")

        async with db.sessions() as session:
            restored = await load_relationship_profile(session, 1301)
        assert restored.relationship_summary == "Важен спокойный и честный разговор."
        assert restored.communication_observations == ["При сильной обиде нужно время."]
        assert restored.boundaries == ["Не обесценивать чувства."]
        assert restored.episodes[0].evidence_text == "Мне было больно и одиноко."
        assert restored.episodes[0].vanta_interpretation == (
            "Возможно, человеку требовалось признание переживания."
        )
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_legacy_relationship_backfill_preserves_owner_scoped_profile_reads(tmp_path):
    from sqlalchemy import select

    from vanta.infrastructure.database import RelationshipEpisodeRecord, RelationshipProfileRecord
    from vanta.security.backfill import (
        encrypt_legacy_relationship_episodes_page,
        encrypt_legacy_relationship_profiles_page,
    )
    from vanta.security.encryption import FieldCipher

    url = f"sqlite+aiosqlite:///{tmp_path / 'legacy-relationship-backfill.db'}"
    plain_db = create_database(url)
    await plain_db.initialize()
    source_id = await source_message(plain_db, 1601, "Мне было обидно и одиноко.")
    profile = RelationshipEngine().create_profile("1601")
    profile.relationship_summary = "Нужны спокойствие и честность."
    profile.communication_observations = ["Сначала важно признать чувства."]
    profile.boundaries = ["Не обесценивать переживания."]
    profile = RelationshipEngine().record_episode(
        profile,
        telegram_user_id="1601",
        signal=RelationshipSignal.CONFLICT,
        event_description="Трудный разговор вызвал смешанные чувства.",
        observed_user_response="Мне было обидно и одиноко.",
        evidence_text="Мне было обидно и одиноко.",
        evidence_actor="user",
        source_message_id=source_id,
        vanta_interpretation="Возможно, требовалось больше эмоционального признания.",
        interpretation_confidence=InterpretationConfidence.MODERATE,
        unresolved=True,
    )
    async with plain_db.sessions() as session:
        await save_relationship_profile(
            session, profile, authenticated_telegram_user_id=1601
        )
        await session.commit()
    await plain_db.close()

    cipher = FieldCipher(keys={"relationship-backfill": b"q" * 32}, active_key_id="relationship-backfill")
    encrypted_db = create_database(url, field_cipher=cipher)
    try:
        await encrypted_db.initialize()
        async with encrypted_db.sessions() as session:
            changed, _cursor, more = await encrypt_legacy_relationship_profiles_page(
                session, batch_size=10
            )
            assert changed == 1 and more is False
            changed, _cursor, more = await encrypt_legacy_relationship_episodes_page(
                session, batch_size=10
            )
            assert changed == 1 and more is False

        async with encrypted_db.sessions() as session:
            stored_profile = await session.get(RelationshipProfileRecord, 1601)
            stored_episode = await session.scalar(select(RelationshipEpisodeRecord))
            assert stored_profile.relationship_summary.startswith("v1:relationship-backfill:")
            assert stored_profile.communication_observations[0].startswith("v1:relationship-backfill:")
            assert stored_episode.event_description.startswith("v1:relationship-backfill:")
            assert stored_episode.evidence_text.startswith("v1:relationship-backfill:")

        async with encrypted_db.sessions() as session:
            restored = await load_relationship_profile(session, 1601)
        assert restored.relationship_summary == "Нужны спокойствие и честность."
        assert restored.communication_observations == ["Сначала важно признать чувства."]
        assert restored.boundaries == ["Не обесценивать переживания."]
        assert restored.episodes[0].evidence_text == "Мне было обидно и одиноко."
    finally:
        await encrypted_db.close()
