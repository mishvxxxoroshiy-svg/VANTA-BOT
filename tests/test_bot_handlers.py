from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from vanta.bot.handlers import create_router
from vanta.character.core import CharacterCore
from vanta.config import Settings


def _build_router(allowed_ids: str = ""):
    settings = Settings(
        telegram_bot_token="123456:TEST_TOKEN",
        allowed_telegram_user_ids_raw=allowed_ids,
    )
    return create_router(
        settings=settings,
        database=None,
        provider=None,
        character_core=CharacterCore(),
    )


def _handler(router, name: str):
    for registered in router.message.handlers:
        if registered.callback.__name__ == name:
            return registered.callback
    raise AssertionError(f"Handler not registered: {name}")


def _message(*, user_id: int = 42, chat_type: str = "private"):
    return SimpleNamespace(
        from_user=SimpleNamespace(id=user_id),
        chat=SimpleNamespace(type=chat_type),
        answer=AsyncMock(),
    )


@pytest.mark.asyncio
async def test_my_id_is_available_in_private_chat_before_allowlist_setup():
    router = _build_router()
    message = _message()

    await _handler(router, "handle_my_id")(message)

    message.answer.assert_awaited_once()
    assert "42" in message.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_my_id_refuses_group_chat():
    router = _build_router()
    message = _message(chat_type="group")

    await _handler(router, "handle_my_id")(message)

    message.answer.assert_awaited_once()
    assert "личном чате" in message.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_start_fails_closed_when_allowlist_is_empty():
    router = _build_router()
    message = _message()

    await _handler(router, "handle_start")(message)

    message.answer.assert_awaited_once()
    assert "не открыт" in message.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_personal_learning_command_is_refused_in_group_chat():
    router = _build_router("42")
    message = _message(chat_type="group")

    await _handler(router, "handle_learn_on")(message)

    message.answer.assert_awaited_once()
    assert "личном чате" in message.answer.await_args.args[0]
