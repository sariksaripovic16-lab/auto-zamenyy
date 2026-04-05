from aiogram import Router, types, F
from aiogram.filters import Command
from loguru import logger

from utils import is_valid_group, normalize_group
from database import set_user_group, get_user_group
from scheduler import send_latest_to_new_user
from keyboards.inline import main_menu_keyboard, confirm_change_keyboard

router = Router()


@router.message(F.text, ~F.text.startswith("/"))
async def handle_group_input(message: types.Message):
    """Обрабатывает ввод названия группы"""
    text = message.text.strip()
    logger.info(f"Получен текст: '{text}' (len={len(text)}, bytes={text.encode('utf-8')})")

    existing_group = await get_user_group(message.chat.id)

    # Если пользователь ввёл валидную группу — предлагаем подтвердить смену
    if is_valid_group(text):
        normalized_group = normalize_group(text)

        # Если группы ещё нет — сразу сохраняем
        if not existing_group:
            await set_user_group(message.chat.id, normalized_group)
            await message.answer(
                f'<tg-emoji emoji-id="4985686771221136053">✅</tg-emoji> <b>Группа успешно сохранена!</b>\n\n'
                f"Ваша группа: <b>{normalized_group}</b>\n\n"
                f"Отправляю последние замены...",
                parse_mode="HTML",
                reply_markup=main_menu_keyboard()
            )
            logger.info(f"Пользователь {message.chat.id} сохранил группу: {normalized_group}")
            await send_latest_to_new_user(message.bot, message.chat.id, normalized_group)
        elif existing_group == normalized_group:
            # Группа совпадает с текущей
            await message.answer(
                f'<tg-emoji emoji-id="4985686771221136053">✅</tg-emoji> Верно, у вас уже выбрана группа <b>{normalized_group}</b>.\n\n'
                f"Что будем делать?",
                parse_mode="HTML",
                reply_markup=main_menu_keyboard()
            )
        else:
            # Группа уже есть и она другая — спрашиваем подтверждение
            await message.answer(
                f"🔄 Вы хотите поменять группу на <b>{normalized_group}</b>?",
                parse_mode="HTML",
                reply_markup=confirm_change_keyboard(normalized_group)
            )
        return

    # Если группа уже сохранена и текст не валидная группа — неизвестная команда
    if existing_group:
        await message.answer("❌ Неизвестная команда")
        return

    # Группы нет и текст не валидный — ошибка
    normalized = normalize_group(text)
    logger.info(f"Нормализовано: '{normalized}'")
    await message.answer(
        "❌ <b>Такой группы нет в техникуме.</b>\n\n"
        "Проверьте написание и попробуйте ещё раз.\n\n"
        "Примеры:\n"
        "• 310 Тда\n"
        "• 112ТЭ\n"
        "• 203ПМА\n"
        "• 301Нп",
        parse_mode="HTML"
    )
