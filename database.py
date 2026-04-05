import aiosqlite
from loguru import logger

DB_NAME = "users.db"


async def init_db():
    """Инициализация базы данных"""
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute('''
            CREATE TABLE IF NOT EXISTS users (
                chat_id INTEGER PRIMARY KEY,
                group_name TEXT,
                subscribed INTEGER DEFAULT 1,
                last_notified_date TEXT,
                changing_group INTEGER DEFAULT 0
            )
        ''')
        await db.commit()

        try:
            await db.execute("ALTER TABLE users ADD COLUMN changing_group INTEGER DEFAULT 0")
            await db.commit()
        except Exception:
            pass

    logger.info("База данных инициализирована")


async def set_changing_group(chat_id: int, value: bool):
    """Установить режим смены группы"""
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "UPDATE users SET changing_group = ? WHERE chat_id = ?",
            (1 if value else 0, chat_id)
        )
        await db.commit()


async def is_changing_group(chat_id: int) -> bool:
    """Проверить режим смены группы"""
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT changing_group FROM users WHERE chat_id = ?", (chat_id,)) as cursor:
            result = await cursor.fetchone()
            return bool(result and result[0])


async def set_user_group(chat_id: int, group_name: str):
    """Сохранить или обновить группу пользователя. Если group_name пустой — удалить группу"""
    async with aiosqlite.connect(DB_NAME) as db:
        if not group_name:
            await db.execute(
                "UPDATE users SET group_name = NULL WHERE chat_id = ?",
                (chat_id,)
            )
        else:
            await db.execute(
                "UPDATE users SET group_name = ? WHERE chat_id = ?",
                (group_name, chat_id)
            )
            if db.total_changes == 0:
                await db.execute(
                    "INSERT INTO users (chat_id, group_name, subscribed) VALUES (?, ?, 1)",
                    (chat_id, group_name)
                )
        await db.commit()


async def set_user_notified(chat_id: int, date_str: str):
    """Отметить что пользователю отправлены замены за эту дату"""
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "UPDATE users SET last_notified_date = ? WHERE chat_id = ?",
            (date_str, chat_id)
        )
        await db.commit()


async def get_user_notified(chat_id: int):
    """Получить дату последних отправленных замен"""
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT last_notified_date FROM users WHERE chat_id = ?", (chat_id,)) as cursor:
            result = await cursor.fetchone()
            return result[0] if result else None


async def get_all_subscribers():
    """Получить всех подписанных пользователей с их группами"""
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT chat_id, group_name FROM users WHERE subscribed = 1") as cursor:
            return list(await cursor.fetchall())


async def get_user_group(chat_id: int):
    """Получить группу конкретного пользователя"""
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT group_name FROM users WHERE chat_id = ?", (chat_id,)) as cursor:
            result = await cursor.fetchone()
            return result[0] if result else None


async def get_all_users():
    """Получить всех пользователей (включая без подписки)"""
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT chat_id, group_name, subscribed FROM users") as cursor:
            return list(await cursor.fetchall())


async def get_users_count():
    """Общее количество пользователей"""
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as cursor:
            result = await cursor.fetchone()
            return result[0] if result else 0
