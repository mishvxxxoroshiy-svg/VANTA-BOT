"""Tests for VANTA's initial SQLite persistence layer."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from vanta.infrastructure.database import (
    Base,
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
        names = await connection.run_sync(
            lambda sync_connection: set(Base.metadata.tables)
        )

    assert {
        "users",
        "conversations",
        "messages",
        "user_memories",
        "relationship_profiles",
        "relationship_episodes",
        "character_state",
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
