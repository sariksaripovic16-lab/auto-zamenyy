import os
from aiogram import Router, types, F
from aiogram.filters import CommandStart
from aiogram.types import BufferedInputFile
from loguru import logger

from database import get_user_group, get_user_notified
from keyboards.inline import main_menu_keyboard

router = Router()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGE_PATH = os.path.join(BASE_DIR, "imake.png")


@router.message(CommandStart())
async def cmd_start(message: types.Message):
    existing_group = await get_user_group(message.chat.id)

    if existing_group:
        notified_date = await get_user_notified(message.chat.id)
        text = f"👋 <b>Привет!</b>\n\n"
        text += f"Ваша группа: <b>{existing_group}</b>\n\n"
        if notified_date:
            text += f'<tg-emoji emoji-id="4985686771221136053">✅</tg-emoji> Замены на {notified_date} уже были отправлены вам.\n'
            text += "Если появятся новые замены — я пришлю их автоматически.\n\n"
        text += "Что вы хотите сделать?"
        await message.answer(text, parse_mode="HTML", reply_markup=main_menu_keyboard())
    else:
        with open(IMAGE_PATH, "rb") as f:
            image_bytes = f.read()
        photo = BufferedInputFile(image_bytes, filename="imake.png")
        await message.answer_photo(
            photo=photo,
            caption=(
                "👋 <b>Приветствую!</b>\n\n"
                "Напишите название своей группы.\n"
                "Можно с пробелами, например: <b>310 Тда</b>, <b>112ТЭ</b> или <b>203 ПМА</b>"
            ),
            parse_mode="HTML"
        )


@router.callback_query(F.data == "change_group")
async def cb_change_group(callback: types.CallbackQuery):
    from database import set_user_group
    await set_user_group(callback.from_user.id, "")
    await callback.message.edit_text(
        "✏️ Напишите название новой группы.\n\n"
        "Примеры: <b>310 Тда</b>, <b>112ТЭ</b>, <b>203 ПМА</b>",
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("confirm_change:"))
async def cb_confirm_change(callback: types.CallbackQuery):
    new_group = callback.data.split(":", 1)[1]
    from database import set_user_group
    await set_user_group(callback.from_user.id, new_group)
    from keyboards.inline import main_menu_keyboard
    await callback.message.edit_text(
        f'<tg-emoji emoji-id="4985686771221136053">✅</tg-emoji> <b>Группа изменена на {new_group}!</b>\n\n'
        f"Отправляю последние замены...",
        parse_mode="HTML",
        reply_markup=main_menu_keyboard()
    )
    await callback.answer()

    from scheduler import send_latest_to_new_user
    await send_latest_to_new_user(callback.message.bot, callback.from_user.id, new_group)


@router.callback_query(F.data == "cancel_change")
async def cb_cancel_change(callback: types.CallbackQuery):
    existing_group = await get_user_group(callback.from_user.id)
    text = f"👋 <b>Привет!</b>\n\n"
    text += f"Ваша группа: <b>{existing_group}</b>\n\n"
    text += "Что вы хотите сделать?"
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=main_menu_keyboard())
    await callback.answer()


@router.callback_query(F.data == "check_zameny")
async def cb_check_zameny(callback: types.CallbackQuery):
    from scheduler import send_latest_to_new_user
    existing_group = await get_user_group(callback.from_user.id)
    if not existing_group:
        await callback.answer("Сначала укажите группу!", show_alert=True)
        return
    await callback.answer("Отправляю последние замены...")
    await send_latest_to_new_user(callback.message.bot, callback.from_user.id, existing_group)


@router.callback_query(F.data == "back_to_menu")
async def cb_back_menu(callback: types.CallbackQuery):
    existing_group = await get_user_group(callback.from_user.id)
    text = f"👋 <b>Привет!</b>\n\n"
    text += f"Ваша группа: <b>{existing_group}</b>\n\n"
    text += "Что вы хотите сделать?"
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=main_menu_keyboard())
    await callback.answer()
