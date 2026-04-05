import asyncio
import os
from loguru import logger

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.types import BufferedInputFile
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.exceptions import TelegramNetworkError

from config import settings
from database import init_db
from scheduler import check_new_zameny

from handlers.start import router as start_router
from handlers.group import router as group_router
from handlers.status import router as status_router
from handlers.admin import router as admin_router

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
IMAGE_PATH = os.path.join(BASE_DIR, "imake.png")


async def main():
    logger.info("Инициализация БД...")
    await init_db()
    logger.info("БД готова")

    if settings.PROXY_URL:
        try:
            from aiogram.client.session.aiohttp import AiohttpSession
            from aiohttp import ClientSession
            from aiohttp_socks import ProxyConnector

            logger.info(f"Настраиваю прокси: {settings.PROXY_URL}")
            connector = ProxyConnector.from_url(settings.PROXY_URL, ssl=False)
            aiohttp_session = ClientSession(connector=connector)
            session = AiohttpSession()
            session._session = aiohttp_session
            session._should_reset_connector = False
            bot = Bot(token=settings.BOT_TOKEN, session=session)
            logger.info("Прокси подключён")
        except ImportError:
            logger.error("Установи: pip install aiohttp-socks")
            return
        except Exception as e:
            logger.error(f"Ошибка настройки прокси: {e}")
            return
    else:
        bot = Bot(token=settings.BOT_TOKEN)

    dp = Dispatcher()

    logger.info("Получаю info о боте...")
    try:
        me = await bot.get_me()
        logger.info(f"Бот: @{me.username} (ID: {me.id})")
    except Exception as e:
        logger.error(f"Не удалось получить info о боте: {type(e).__name__}: {e}")
        me = None
        return

    dp.include_router(admin_router)
    dp.include_router(start_router)
    dp.include_router(group_router)
    dp.include_router(status_router)

    @dp.message(CommandStart())
    async def cmd_start_direct(message: types.Message):
        from database import get_user_group, get_user_notified
        from keyboards.inline import main_menu_keyboard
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

    @dp.message(F.text.startswith("/admin"))
    async def cmd_admin_direct(message: types.Message):
        from handlers.admin import cmd_admin as admin_cmd
        await admin_cmd(message)

    @dp.message(F.text.startswith("/"))
    async def unknown_command(message: types.Message):
        await message.answer("❌ Неизвестная команда")

    logger.success(f"🚀 Бот @{me.username} готов к работе")

    scheduler_task = asyncio.create_task(check_new_zameny(bot))
    scheduler_task.add_done_callback(
        lambda t: logger.error(f"Задача проверки замен завершилась с ошибкой: {t.exception()}")
        if t.exception() else None
    )

    while True:
        try:
            logger.info("Запускаем polling...")
            await dp.start_polling(bot, skip_updates=True)
            break
        except TelegramNetworkError as e:
            logger.warning(f"Ошибка сети Telegram: {e}. Повторная попытка через 15 секунд...")
            await asyncio.sleep(15)
        except Exception as e:
            logger.error(f"Неожиданная ошибка polling: {e}")
            await asyncio.sleep(10)


if __name__ == "__main__":
    logger.add("bot.log", rotation="10 MB", level="DEBUG", encoding="utf-8", enqueue=True)

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Бот остановлен вручную")
    except Exception as e:
        logger.critical(f"Критическая ошибка: {e}")
