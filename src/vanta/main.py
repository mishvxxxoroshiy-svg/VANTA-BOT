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
from vanta.security.encryption import FieldCipher

logger = logging.getLogger(__name__)


async def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level.upper())
    if settings.app_environment == "production":
        raise RuntimeError(
            "Production startup blocked: encrypted migration/backfill is not yet complete "
            "for episodic memories, relationship records, and derived embeddings. "
            "Do not expose private VANTA storage until every private repository is encrypted."
        )

    has_encryption_keys = settings.vanta_encryption_keys is not None
    has_active_key_id = bool(settings.vanta_active_encryption_key_id)
    if has_encryption_keys != has_active_key_id:
        raise RuntimeError(
            "Configure both VANTA_ENCRYPTION_KEYS and VANTA_ACTIVE_ENCRYPTION_KEY_ID, "
            "or leave both unset in development."
        )

    field_cipher = None
    if has_encryption_keys and has_active_key_id:
        field_cipher = FieldCipher.from_environment_values(
            settings.vanta_encryption_keys.get_secret_value(),
            settings.vanta_active_encryption_key_id,
        )
    else:
        logger.warning(
            "Private field encryption is not configured; development writes remain "
            "plaintext. Configure the VANTA keyring before any production deployment."
        )
    database = create_database(settings.database_url, field_cipher=field_cipher)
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
