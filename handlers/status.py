from aiogram import Router, types
from aiogram.filters import Command

from database import get_all_subscribers

router = Router()


@router.message(Command("status"))
async def cmd_status(message: types.Message):
    """Показывает количество подписанных пользователей"""
    subscribers = await get_all_subscribers()
    count = len(subscribers)

    await message.answer(
        f"👥 <b>Статистика бота</b>\n\n"
        f"Подписано пользователей: <b>{count}</b>",
        parse_mode="HTML"
    )