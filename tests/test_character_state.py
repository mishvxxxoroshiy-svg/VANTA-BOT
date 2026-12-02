"""Tests for the shared, user-independent VANTA character state."""

import pytest

from vanta.character.context import CharacterContext
from vanta.character.core import CharacterCore
from vanta.character.state import CharacterState
from vanta.infrastructure.database import create_database
from vanta.infrastructure.repositories import (
    load_character_state,
    save_character_state,
)


@pytest.fixture
async def database(tmp_path):
    db = create_database(f"sqlite+aiosqlite:///{tmp_path / 'character-state.db'}")
    await db.initialize()
    yield db
    await db.close()


@pytest.mark.asyncio
async def test_shared_character_state_round_trips_and_is_not_user_scoped(database):
    async with database.sessions() as session:
        initial = await load_character_state(session)
        assert initial.version == 0
        assert initial.active_interests == []
        saved = await save_character_state(
            session,
            initial.model_copy(
                update={
                    "active_interests": ["морская биология"],
                    "current_focus": "изучение океана",
                }
            ),
            expected_version=initial.version,
        )
        await session.commit()

    async with database.sessions() as session:
        restored = await load_character_state(session)

    assert saved.version == 1
    assert restored.version == 1
    assert restored.active_interests == ["морская биология"]
    assert restored.current_focus == "изучение океана"


@pytest.mark.asyncio
async def test_shared_state_uses_optimistic_version_checks(database):
    async with database.sessions() as session:
        first = await load_character_state(session)
        saved = await save_character_state(
            session,
            first.model_copy(update={"recent_self_reflection": "Первая версия."}),
            expected_version=first.version,
        )
        await session.commit()

    async with database.sessions() as session:
        current = await load_character_state(session)
        updated = await save_character_state(
            session,
            current.model_copy(update={"recent_self_reflection": "Вторая версия."}),
            expected_version=saved.version,
        )
        await session.commit()

    assert updated.version == 2

    async with database.sessions() as session:
        stale = await load_character_state(session)
        with pytest.raises(RuntimeError, match="changed"):
            await save_character_state(
                session,
                stale.model_copy(update={"recent_self_reflection": "Устаревшая запись."}),
                expected_version=1,
            )


def test_character_core_can_use_a_shared_snapshot_without_mutating_its_default():
    core = CharacterCore()
    shared = CharacterState(active_interests=["астрономия"])
    context = CharacterContext(user_message="Что тебе сейчас интересно?")

    request = core.build_request(
        context,
        state=shared,
        development_history=("adopt_interest: морская биология",),
    )

    assert "астрономия" in request.system_instruction
    assert "adopt_interest: морская биология" in request.system_instruction
    assert core.state.active_interests == []
