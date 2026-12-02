"""Initial Telegram command handlers."""

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from vanta.bot.access import is_user_allowed
from vanta.config import Settings


def create_router(settings: Settings) -> Router:
    """Build the Telegram router with the current access policy."""
    router = Router(name="vanta_commands")

    @router.message(CommandStart())
    async def handle_start(message: Message) -> None:
        user = message.from_user
        if user is None or not is_user_allowed(user.id, settings.allowed_telegram_user_ids):
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return
        await message.answer("Привет. Я VANTA. Пока я только начинаю знакомиться с этим миром.\n\nМоя система ещё развивается, поэтому сейчас доступны базовые команды.\n\nНапиши /help, чтобы посмотреть их список.")

    @router.message(Command('help'))
    async def handle_help(message: Message) -> None:
        user = message.from_user
        if user is None or not is_user_allowed(user.id, settings.allowed_telegram_user_ids):
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return
        await message.answer("Доступные команды:\n/start — начать знакомство\n/help — список команд")

    return router