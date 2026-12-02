"""VANTA application entry point."""

import asyncio
import logging

from aiogram import Bot, Dispatcher

from vanta.bot.handlers import create_router
from vanta.character.core import CharacterCore
from vanta.config import get_settings
from vanta.infrastructure.database import create_database
from vanta.models.base import LLMProvider
from vanta.models.factory import create_model_provider


async def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level.upper())
    database = create_database(settings.database_url)
    bot = Bot(token=settings.telegram_bot_token.get_secret_value())
    dispatcher = Dispatcher()
    provider: LLMProvider | None = None

    if settings.gemini_api_key is not None:
        provider = create_model_provider(settings)
    else:
        logging.warning(
            "GEMINI_API_KEY is not configured; VANTA will persist messages "
            "but cannot generate model responses."
        )

    character_core = CharacterCore()
    dispatcher.include_router(
        create_router(settings, database, provider, character_core)
    )

    try:
        await database.initialize()
        logging.info("VANTA database initialized")
        logging.info("Starting VANTA Telegram bot")
        await dispatcher.start_polling(bot)
    finally:
        if provider is not None:
            await provider.close()
        await bot.session.close()
        await database.close()


if __name__ == "__main__":
    asyncio.run(main())
