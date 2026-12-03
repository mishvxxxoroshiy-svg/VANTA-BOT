"""Tests for VANTA's initial SQLite persistence layer."""

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from vanta.infrastructure.database import (
    ConversationRecord,
    Database,
    RelationshipEpisodeRecord,
    RelationshipProfileRecord,
    UserRecord,
    create_database,
)


@pytest.fixture
async def database(tmp_path):
    db: Database = create_database(f"sqlite+aiosqlite:///{tmp_path / 'vanta.db'}")
    await db.initialize()
    yield db
    await db.close()


@pytest.mark.asyncio
async def test_initial_schema_contains_expected_tables(database):
    async with database.engine.connect() as connection:
        result = await connection.execute(
            text("SELECT name FROM sqlite_master WHERE type='table'")
        )
        names = {row[0] for row in result}
        message_columns = await connection.execute(text("PRAGMA table_info(messages)"))
        column_names = {row[1] for row in message_columns}

    assert {"telegram_message_id", "reply_to_message_id"}.issubset(column_names)
    assert {
        "users",
        "conversations",
        "messages",
        "user_memories",
        "relationship_profiles",
        "relationship_episodes",
        "episodic_memories",
        "memory_events",
        "memory_embeddings",
        "message_embeddings",
        "character_state",
        "character_contributions",
        "character_development_events",
    }.issubset(names)


@pytest.mark.asyncio
async def test_user_and_conversation_are_persisted(database):
    async with database.sessions() as session:
        session.add(UserRecord(telegram_user_id=101, username="first"))
        await session.flush()
        session.add(
            ConversationRecord(
                telegram_user_id=101,
                telegram_chat_id=9001,
                chat_type="private",
            )
        )
        await session.commit()

    async with database.sessions() as session:
        users = await session.scalar(select(func.count()).select_from(UserRecord))
        conversations = await session.scalar(
            select(func.count()).select_from(ConversationRecord)
        )

    assert users == 1
    assert conversations == 1


@pytest.mark.asyncio
async def test_group_chat_conversations_are_separated_by_user(database):
    async with database.sessions() as session:
        session.add_all(
            [
                UserRecord(telegram_user_id=101),
                UserRecord(telegram_user_id=202),
            ]
        )
        await session.flush()
        session.add_all(
            [
                ConversationRecord(
                    telegram_user_id=101,
                    telegram_chat_id=-500,
                    chat_type="group",
                ),
                ConversationRecord(
                    telegram_user_id=202,
                    telegram_chat_id=-500,
                    chat_type="group",
                ),
            ]
        )
        await session.commit()

    async with database.sessions() as session:
        count = await session.scalar(
            select(func.count()).select_from(ConversationRecord)
        )

    assert count == 2


@pytest.mark.asyncio
async def test_relationship_episodes_require_their_own_user_profile(database):
    async with database.sessions() as session:
        session.add(UserRecord(telegram_user_id=101))
        await session.flush()
        session.add(
            RelationshipProfileRecord(
                telegram_user_id=101,
                relationship_summary="A private relationship summary.",
            )
        )
        await session.flush()
        session.add(
            RelationshipEpisodeRecord(
                telegram_user_id=101,
                signal="conflict",
                event_description="A private event.",
                observed_user_response="The user went quiet.",
                vanta_interpretation="I may have hurt them.",
                interpretation_confidence="low",
            )
        )
        await session.commit()

    async with database.sessions() as session:
        episode = await session.scalar(select(RelationshipEpisodeRecord))
    assert episode.telegram_user_id == 101
    assert episode.observed_user_response == "The user went quiet."


@pytest.mark.asyncio
async def test_foreign_keys_reject_unknown_user(database):
    async with database.sessions() as session:
        session.add(
            ConversationRecord(
                telegram_user_id=404,
                telegram_chat_id=9900,
                chat_type="private",
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


@pytest.mark.asyncio
async def test_profiles_are_keyed_separately_by_telegram_user(database):
    async with database.sessions() as session:
        session.add_all(
            [
                UserRecord(telegram_user_id=101),
                UserRecord(telegram_user_id=202),
            ]
        )
        await session.flush()
        session.add_all(
            [
                RelationshipProfileRecord(
                    telegram_user_id=101,
                    relationship_summary="Summary A",
                ),
                RelationshipProfileRecord(
                    telegram_user_id=202,
                    relationship_summary="Summary B",
                ),
            ]
        )
        await session.commit()

    async with database.sessions() as session:
        profiles = (
            await session.scalars(
                select(RelationshipProfileRecord).order_by(
                    RelationshipProfileRecord.telegram_user_id
                )
            )
        ).all()

    assert [profile.relationship_summary for profile in profiles] == [
        "Summary A",
        "Summary B",
    ]


@pytest.mark.asyncio
async def test_relationship_profile_round_trips_through_sqlite(database):
    from vanta.infrastructure.repositories import (
        load_relationship_profile,
        save_relationship_profile,
    )
    from vanta.relationships import (
        InterpretationConfidence,
        RelationshipEngine,
        RelationshipSignal,
    )

    engine = RelationshipEngine()
    profile = engine.create_profile("101")
    profile = engine.record_episode(
        profile,
        telegram_user_id="101",
        signal=RelationshipSignal.CONFLICT,
        event_description="A joke landed badly.",
        observed_user_response="The user stopped replying.",
        vanta_interpretation="I may have hurt them.",
        interpretation_confidence=InterpretationConfidence.LOW,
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
    assert restored.telegram_user_id == "101"
    assert len(restored.episodes) == 1
    assert restored.episodes[0].event_description == "A joke landed badly."
    assert restored.episodes[0].observed_user_response == "The user stopped replying."
    assert restored.episodes[0].interpretation_confidence is InterpretationConfidence.LOW


@pytest.mark.asyncio
async def test_relationship_repository_never_returns_another_users_profile(database):
    from vanta.infrastructure.repositories import (
        load_relationship_profile,
        save_relationship_profile,
    )
    from vanta.relationships import RelationshipEngine

    engine = RelationshipEngine()
    async with database.sessions() as session:
        await save_relationship_profile(
            session, engine.create_profile("101"), authenticated_telegram_user_id=101
        )
        await save_relationship_profile(
            session, engine.create_profile("202"), authenticated_telegram_user_id=202
        )
        await session.commit()

    async with database.sessions() as session:
        first = await load_relationship_profile(session, 101)
        second = await load_relationship_profile(session, 202)

    assert first is not None and second is not None
    assert first.telegram_user_id == "101"
    assert second.telegram_user_id == "202"
    assert first.telegram_user_id != second.telegram_user_id


@pytest.mark.asyncio
async def test_repository_rejects_episode_owned_by_different_user(database):
    from vanta.infrastructure.repositories import save_relationship_profile
    from vanta.relationships import RelationshipEngine, RelationshipSignal

    engine = RelationshipEngine()
    owner_profile = engine.create_profile("101")
    owner_profile = engine.record_episode(
        owner_profile,
        telegram_user_id="101",
        signal=RelationshipSignal.OBSERVATION,
        event_description="Private event for user 101.",
    )
    other_profile = engine.create_profile("202")
    other_profile.episodes = owner_profile.episodes

    async with database.sessions() as session:
        await save_relationship_profile(session, owner_profile, authenticated_telegram_user_id=101)
        await session.commit()

    async with database.sessions() as session:
        with pytest.raises(PermissionError):
            await save_relationship_profile(
                session, other_profile, authenticated_telegram_user_id=202
            )
        await session.rollback()


@pytest.mark.asyncio
async def test_repository_rejects_profile_not_owned_by_authenticated_user(database):
    from vanta.infrastructure.repositories import save_relationship_profile
    from vanta.relationships import RelationshipEngine

    profile = RelationshipEngine().create_profile("101")
    async with database.sessions() as session:
        with pytest.raises(PermissionError):
            await save_relationship_profile(
                session,
                profile,
                authenticated_telegram_user_id=202,
            )


@pytest.mark.asyncio
async def test_initialize_upgrades_legacy_sqlite_columns(tmp_path):
    legacy_path = tmp_path / "legacy.db"
    db = create_database(f"sqlite+aiosqlite:///{legacy_path}")
    async with db.engine.begin() as connection:
        await connection.exec_driver_sql(
            "CREATE TABLE users (telegram_user_id BIGINT PRIMARY KEY, "
            "username VARCHAR(64), first_name VARCHAR(128), "
            "created_at DATETIME, updated_at DATETIME)"
        )
        await connection.exec_driver_sql(
            "CREATE TABLE conversations (id INTEGER PRIMARY KEY, "
            "telegram_user_id BIGINT NOT NULL, telegram_chat_id BIGINT NOT NULL, "
            "chat_type VARCHAR(32), created_at DATETIME, updated_at DATETIME)"
        )
        await connection.exec_driver_sql(
            "CREATE TABLE messages (id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL, "
            "role VARCHAR(16) NOT NULL, content TEXT NOT NULL, created_at DATETIME)"
        )
        await connection.exec_driver_sql(
            "INSERT INTO messages (id, conversation_id, role, content) VALUES "
            "(1, 1, 'user', 'Привет'), (2, 1, 'assistant', 'Здравствуй')"
        )
        await connection.exec_driver_sql(
            "CREATE TABLE relationship_profiles (telegram_user_id BIGINT PRIMARY KEY, "
            "relationship_summary TEXT, communication_observations JSON, boundaries JSON, "
            "created_at DATETIME, updated_at DATETIME)"
        )
        await connection.exec_driver_sql(
            "CREATE TABLE relationship_episodes (episode_id VARCHAR(36) PRIMARY KEY, "
            "telegram_user_id BIGINT NOT NULL, signal VARCHAR(32) NOT NULL, "
            "event_description TEXT NOT NULL, observed_user_response TEXT, "
            "vanta_interpretation TEXT, interpretation_confidence VARCHAR(16), "
            "unresolved BOOLEAN NOT NULL, revision_note TEXT, occurred_at DATETIME, "
            "created_at DATETIME)"
        )

    await db.initialize()
    async with db.engine.connect() as connection:
        message_columns = {
            row[1] for row in (await connection.exec_driver_sql("PRAGMA table_info(messages)"))
        }
        reply_link = (
            await connection.exec_driver_sql(
                "SELECT reply_to_message_id FROM messages WHERE id = 2"
            )
        ).scalar_one()
        relationship_columns = {
            row[1]
            for row in (
                await connection.exec_driver_sql("PRAGMA table_info(relationship_episodes)")
            )
        }
    await db.close()

    assert "telegram_message_id" in message_columns
    assert "reply_to_message_id" in message_columns
    assert reply_link == 1
    assert {"evidence_text", "evidence_actor", "source_message_id"}.issubset(
        relationship_columns
    )


@pytest.mark.asyncio
async def test_character_development_history_is_append_only(database):
    from vanta.infrastructure.database import CharacterDevelopmentEventRecord

    async with database.sessions() as session:
        session.add(
            CharacterDevelopmentEventRecord(
                decision="adopt_interest",
                summary="VANTA became interested in oceanography.",
                state_version=2,
            )
        )
        await session.commit()

    with pytest.raises(DBAPIError, match="append-only"):
        async with database.engine.begin() as connection:
            await connection.execute(
                text("UPDATE character_development_events SET summary='rewritten'")
            )

    with pytest.raises(DBAPIError, match="append-only"):
        async with database.engine.begin() as connection:
            await connection.execute(
                text("DELETE FROM character_development_events")
            )

    async with database.sessions() as session:
        count = await session.scalar(
            select(func.count()).select_from(CharacterDevelopmentEventRecord)
        )
    assert count == 1
