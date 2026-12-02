"""VANTA application entry point."""

import asyncio
import logging

from aiogram import Bot, Dispatcher

from vanta.bot.handlers import create_router
from vanta.config import get_settings
from vanta.infrastructure.database import create_database


async def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level.upper())
    database = create_database(settings.database_url)
    bot = Bot(token=settings.telegram_bot_token.get_secret_value())
    dispatcher = Dispatcher()
    dispatcher.include_router(create_router(settings))

    try:
        await database.initialize()
        logging.info("VANTA database initialized")
        logging.info("Starting VANTA Telegram bot")
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()
        await database.close()


if __name__ == "__main__":
    asyncio.run(main())
