"""VANTA application entry point."""

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.types import BotCommand

from vanta.bot.handlers import create_router
from vanta.character.core import CharacterCore
from vanta.config import get_settings
from vanta.infrastructure.database import create_database
from vanta.models.base import LLMProvider
from vanta.models.factory import create_model_provider

logger = logging.getLogger(__name__)


async def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level.upper())
    database = create_database(settings.database_url)
    bot: Bot | None = None
    provider: LLMProvider | None = None

    try:
        bot = Bot(token=settings.telegram_bot_token.get_secret_value())
        dispatcher = Dispatcher()

        if settings.gemini_api_key is not None:
            provider = create_model_provider(settings)
        else:
            logger.warning(
                "GEMINI_API_KEY is not configured; VANTA will persist messages "
                "but cannot generate model responses."
            )

        character_core = CharacterCore()
        dispatcher.include_router(
            create_router(settings, database, provider, character_core)
        )

        await database.initialize()
        logger.info("VANTA database initialized")
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Начать знакомство"),
                BotCommand(command="help", description="Список команд"),
                BotCommand(command="my_id", description="Показать мой Telegram ID"),
                BotCommand(command="growth", description="Общий дневник развития VANTA"),
                BotCommand(command="relationship", description="История отношений с VANTA"),
                BotCommand(command="memories", description="Мои сохранённые воспоминания"),
                BotCommand(command="memory_forget", description="Удалить одно воспоминание по ID"),
                BotCommand(command="forget_me", description="Удаление личного архива"),
                BotCommand(command="learn_status", description="Состояние согласия на развитие"),
                BotCommand(command="learn_on", description="Разрешить обобщённое развитие"),
                BotCommand(command="learn_off", description="Отключить обобщённое развитие"),
            ]
        )
        logger.info("Telegram command menu configured")
        logger.info("Starting VANTA Telegram bot")
        await dispatcher.start_polling(bot, handle_as_tasks=False)
    finally:
        try:
            if provider is not None:
                await provider.close()
        finally:
            try:
                if bot is not None:
                    await bot.session.close()
            finally:
                await database.close()


if __name__ == "__main__":
    asyncio.run(main())
