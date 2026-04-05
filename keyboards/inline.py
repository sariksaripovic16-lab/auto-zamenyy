from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardButton

EMOJI_CHANGE_GROUP = "5220141871904341034"
EMOJI_SEND_ZAMENY = "5442896399341473998"


def main_menu_keyboard():
    """Главное меню"""
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(
        text="Поменять группу",
        callback_data="change_group",
        style="success",
        icon_custom_emoji_id=EMOJI_CHANGE_GROUP
    ))
    builder.row(InlineKeyboardButton(
        text="Прислать замены",
        callback_data="check_zameny",
        style="primary",
        icon_custom_emoji_id=EMOJI_SEND_ZAMENY
    ))
    return builder.as_markup()


def confirm_change_keyboard(new_group: str):
    """Подтверждение смены группы"""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="Да", callback_data=f"confirm_change:{new_group}", style="success"),
        InlineKeyboardButton(text="❌ Нет", callback_data="cancel_change", style="danger")
    )
    return builder.as_markup()


def admin_menu_keyboard():
    """Меню админа"""
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="👥 Пользователи", callback_data="admin_users"))
    builder.row(InlineKeyboardButton(text="📢 Рассылка", callback_data="admin_broadcast"))
    builder.row(InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats"))
    return builder.as_markup()


def back_to_admin_keyboard():
    """Кнопка назад в админку"""
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="🔙 Назад в админку", callback_data="back_to_admin"))
    return builder.as_markup()
