from aiogram import Router, types, F
from aiogram.filters import Command, BaseFilter
from loguru import logger
import asyncio

from database import get_all_subscribers, get_all_users, get_users_count
from keyboards.inline import admin_menu_keyboard, back_to_admin_keyboard

router = Router()

ADMIN_ID = 5796147916

broadcast_mode = set()


class IsInBroadcastMode(BaseFilter):
    """Пропускает сообщение только если админ в режиме рассылки"""
    async def __call__(self, message: types.Message) -> bool:
        return message.from_user.id in broadcast_mode


def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID


@router.message(Command("admin"))
async def cmd_admin(message: types.Message):
    if not is_admin(message.from_user.id):
        return
    await message.answer(
        "🔧 <b>Админ-панель</b>\n\n"
        "Выберите действие:",
        parse_mode="HTML",
        reply_markup=admin_menu_keyboard()
    )


@router.callback_query(F.data == "admin_users")
async def cb_admin_users(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён", show_alert=True)
        return

    subscribers = await get_all_subscribers()
    if not subscribers:
        await callback.message.edit_text(
            "👥 <b>Пользователи</b>\n\n"
            "Пока нет подписчиков.",
            parse_mode="HTML",
            reply_markup=back_to_admin_keyboard()
        )
        await callback.answer()
        return

    text = f"👥 <b>Пользователи ({len(subscribers)})</b>\n\n"
    for chat_id, group_name in subscribers:
        text += f"• ID: <code>{chat_id}</code> → Группа: <b>{group_name or 'не указана'}</b>\n"

    if len(text) > 4000:
        text = text[:4000] + "\n\n...и ещё"

    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=back_to_admin_keyboard())
    await callback.answer()


@router.callback_query(F.data == "admin_broadcast")
async def cb_admin_broadcast(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён", show_alert=True)
        return

    broadcast_mode.add(callback.from_user.id)
    await callback.message.edit_text(
        "📢 <b>Рассылка</b>\n\n"
        "Отправьте сообщение (текст, фото, файл) — оно будет отправлено всем пользователям.\n\n"
        "Для отмены напишите /cancel",
        parse_mode="HTML",
        reply_markup=back_to_admin_keyboard()
    )
    await callback.answer()


@router.callback_query(F.data == "admin_stats")
async def cb_admin_stats(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён", show_alert=True)
        return

    total = await get_users_count()
    subs = await get_all_subscribers()

    await callback.message.edit_text(
        f"📊 <b>Статистика</b>\n\n"
        f"Всего пользователей: <b>{total}</b>\n"
        f"Подписано на замены: <b>{len(subs)}</b>",
        parse_mode="HTML",
        reply_markup=back_to_admin_keyboard()
    )
    await callback.answer()


@router.callback_query(F.data == "back_to_admin")
async def cb_back_to_admin(callback: types.CallbackQuery):
    broadcast_mode.discard(callback.from_user.id)
    await callback.message.edit_text(
        "🔧 <b>Админ-панель</b>\n\n"
        "Выберите действие:",
        parse_mode="HTML",
        reply_markup=admin_menu_keyboard()
    )
    await callback.answer()


@router.message(F.text == "/cancel", F.from_user.id == ADMIN_ID)
async def cmd_cancel(message: types.Message):
    if message.from_user.id in broadcast_mode:
        broadcast_mode.discard(message.from_user.id)
        await message.answer("❌ Рассылка отменена.", reply_markup=admin_menu_keyboard())


@router.message(IsInBroadcastMode())
async def handle_broadcast(message: types.Message):
    subscribers = await get_all_subscribers()
    if not subscribers:
        await message.answer("❌ Нет подписчиков для рассылки.", reply_markup=admin_menu_keyboard())
        broadcast_mode.discard(message.from_user.id)
        return

    sent = 0
    failed = 0

    for chat_id, _ in subscribers:
        try:
            if message.text:
                await message.bot.send_message(chat_id, message.text, parse_mode="HTML")
            elif message.photo:
                await message.bot.send_photo(chat_id, message.photo[-1].file_id, message.caption or "")
            elif message.document:
                await message.bot.send_document(chat_id, message.document.file_id, message.caption or "")
            elif message.video:
                await message.bot.send_video(chat_id, message.video.file_id, message.caption or "")
            elif message.sticker:
                await message.bot.send_sticker(chat_id, message.sticker.file_id)
            else:
                await message.bot.send_message(chat_id, message.text or "Сообщение")
            sent += 1
        except Exception as e:
            failed += 1
            logger.error(f"Ошибка рассылки пользователю {chat_id}: {e}")
        await asyncio.sleep(0.05)

    broadcast_mode.discard(message.from_user.id)
    await message.answer(
        f'<tg-emoji emoji-id="4985686771221136053">✅</tg-emoji> <b>Рассылка завершена!</b>\n\n'
        f"Отправлено: {sent}\n"
        f"Ошибок: {failed}",
        parse_mode="HTML",
        reply_markup=admin_menu_keyboard()
    )
