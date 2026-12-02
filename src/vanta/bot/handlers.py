"""Telegram handlers connected to persistent, user-scoped conversations."""

import logging

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message


from vanta.bot.access import is_user_allowed
from vanta.character.context import CharacterContext, ConversationTurn
from vanta.character.core import CharacterCore
from vanta.config import Settings
from vanta.infrastructure.database import Database
from vanta.infrastructure.repositories import (
    append_message,
    ensure_user,
    get_or_create_conversation,
    load_recent_messages,
    load_relationship_profile,
    save_relationship_profile,
)
from vanta.models.base import LLMProvider, ModelProviderError
from vanta.relationships.engine import RelationshipEngine

logger = logging.getLogger(__name__)
HISTORY_LIMIT = 12


def create_router(
    settings: Settings,
    database: Database,
    provider: LLMProvider | None,
    character_core: CharacterCore,
) -> Router:
    """Build Telegram routes with explicit persistence and model dependencies."""
    router = Router(name="vanta")

    def allowed(message: Message) -> bool:
        user = message.from_user
        return user is not None and is_user_allowed(
            user.id, settings.allowed_telegram_user_ids
        )

    @router.message(CommandStart())
    async def handle_start(message: Message) -> None:
        if not allowed(message):
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return
        await message.answer(
            "Привет. Я VANTA. Пока я только начинаю знакомиться с этим миром.\n\n"
            "Моя система ещё развивается, поэтому сейчас доступны базовые команды.\n\n"
            "Напиши /help, чтобы посмотреть их список."
        )

    @router.message(Command("help"))
    async def handle_help(message: Message) -> None:
        if not allowed(message):
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return
        await message.answer(
            "Доступные команды:\n/start — начать знакомство\n/help — список команд"
        )

    @router.message()
    async def handle_message(message: Message) -> None:
        user = message.from_user
        if user is None or not allowed(message):
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return

        user_text = (message.text or "").strip()
        if user_text.startswith("/"):
            return

        is_text_message = bool(user_text)
        if not is_text_message:
            attachment_label = f"[Вложение Telegram: {message.content_type}]"
            if message.caption:
                attachment_label += f"\nПодпись: {message.caption.strip()}"
            user_text = attachment_label

        # Persist every supported incoming Telegram message before model generation.
        # History is read
        # before the current turn is appended, so it cannot appear twice in context.
        async with database.sessions() as session:
            await ensure_user(
                session,
                user.id,
                username=user.username,
                first_name=user.first_name,
            )
            conversation = await get_or_create_conversation(
                session,
                authenticated_telegram_user_id=user.id,
                telegram_chat_id=message.chat.id,
                chat_type=message.chat.type,
            )
            previous_messages = await load_recent_messages(
                session,
                authenticated_telegram_user_id=user.id,
                telegram_chat_id=message.chat.id,
                limit=HISTORY_LIMIT,
            )
            profile = await load_relationship_profile(session, user.id)
            if profile is None:
                profile = RelationshipEngine().create_profile(str(user.id))
                await save_relationship_profile(
                    session,
                    profile,
                    authenticated_telegram_user_id=user.id,
                )

            await append_message(
                session,
                authenticated_telegram_user_id=user.id,
                conversation_id=conversation.id,
                role="user",
                content=user_text,
                telegram_message_id=message.message_id,
            )
            await session.commit()

        history = tuple(
            ConversationTurn(role=item.role, content=item.content)
            for item in previous_messages
        )
        relationship_summary = RelationshipEngine().build_context_summary(
            profile,
            telegram_user_id=str(user.id),
        )

        if not is_text_message:
            reply_text = (
                "Я получила вложение и сохранила факт его отправки и подпись. "
                "Но пока ещё не умею разбирать содержимое таких файлов."
            )
        elif provider is None:
            reply_text = (
                "Я пока не могу ответить содержательно: модель не подключена. "
                "Моё сообщение и твой текст сохранены, так что история не потеряется."
            )
        else:
            request = character_core.build_request(
                CharacterContext(
                    user_message=user_text,
                    recent_history=history,
                    relationship_summary=relationship_summary,
                    max_history_turns=HISTORY_LIMIT,
                )
            )
            try:
                result = await provider.generate(request)
                reply_text = result.text
            except ModelProviderError:
                logger.exception("VANTA model provider failed for user_id=%s", user.id)
                reply_text = (
                    "Сейчас у меня не получилось сформировать ответ. "
                    "Твоё сообщение сохранено — попробуй написать ещё раз чуть позже."
                )
            except Exception:
                logger.exception("Unexpected VANTA generation error for user_id=%s", user.id)
                reply_text = (
                    "У меня возникла внутренняя ошибка при подготовке ответа. "
                    "Твоё сообщение сохранено."
                )

        sent_message = await message.answer(reply_text)

        # Store only the text Telegram actually accepted for delivery.
        try:
            async with database.sessions() as session:
                conversation = await get_or_create_conversation(
                    session,
                    authenticated_telegram_user_id=user.id,
                    telegram_chat_id=message.chat.id,
                    chat_type=message.chat.type,
                )
                await append_message(
                    session,
                    authenticated_telegram_user_id=user.id,
                    conversation_id=conversation.id,
                    role="assistant",
                    content=reply_text,
                    telegram_message_id=sent_message.message_id,
                )
                await session.commit()
        except Exception:
            logger.exception("Could not persist VANTA reply for user_id=%s", user.id)

    return router
