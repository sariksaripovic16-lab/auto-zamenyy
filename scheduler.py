import asyncio
import hashlib
import os
import re
from datetime import datetime, timedelta, timezone

import aiohttp
from aiogram.types import BufferedInputFile
from bs4 import BeautifulSoup
from loguru import logger

from config import settings
from database import get_all_subscribers, set_user_notified
from parser import extract_replacements, extracted_cache, extract_subject, normalize_group
from data.valid_groups import VALID_GROUPS
from data.schedule import SCHEDULE

MSK = timezone(timedelta(hours=3))

CACHE_DIR = "cache"
os.makedirs(CACHE_DIR, exist_ok=True)
known_pdf_hashes: dict[str, str] = {}
latest_pdfs: list[tuple[str, bytes, str]] = []


def extract_date_from_filename(filename: str) -> str | None:
    match = re.search(r'(\d{2}-\d{2}-\d{4})', filename)
    if match:
        return match.group(1)
    match = re.search(r'(\d{2}-\d{2}-\d{2})', filename)
    if match:
        d, m, y = match.group(1).split('-')
        return f"{d}-{m}-20{y}"
    match = re.search(r'(\d{2}-\d{2})', filename)
    if match:
        d, m = match.group(1).split('-')
        year = datetime.now().year
        return f"{d}-{m}-{year}"
    return None


def format_date_display(date_str: str) -> str:
    return date_str.replace("-", ".")


async def send_pdf_to_user(bot, chat_id: int, group_name: str, content: bytes, filename: str, date_str: str):
    try:
        if group_name:
            pdf_path = f"{CACHE_DIR}/{filename}"
            extracted = extract_replacements(pdf_path, group_name)
            replacements_text = extracted.get(group_name, "")

            # Парсим замены по парам
            replacement_pairs = {}
            if replacements_text:
                lines = replacements_text.strip().split("\n")
                i = 0
                while i < len(lines):
                    line = lines[i].strip()
                    pair_match = re.match(r'^(\d+)[\s,\-–—]*(\d+)?\s*пар[аыу]', line, re.IGNORECASE)
                    if pair_match:
                        start_pair = int(pair_match.group(1))
                        end_pair = int(pair_match.group(2)) if pair_match.group(2) else start_pair
                        pair_content_lines = []
                        i += 1
                        while i < len(lines):
                            next_line = lines[i].strip()
                            if re.match(r'^\d+[\s,\-–—]*\d*?\s*пар[аыу]', next_line, re.IGNORECASE):
                                break
                            if normalize_group(next_line[:20]) in VALID_GROUPS:
                                break
                            if next_line:
                                pair_content_lines.append(next_line)
                            i += 1
                        content_text = "\n".join(pair_content_lines) if pair_content_lines else "Замена"
                        subject = extract_subject(content_text)
                        for p in range(start_pair, end_pair + 1):
                            replacement_pairs[str(p)] = subject
                    else:
                        i += 1

            # Определяем день недели из даты файла
            day_of_week = None
            try:
                date_obj = datetime.strptime(date_str, "%d.%m.%Y")
                day_of_week = date_obj.weekday()  # 0=ПН, 1=ВТ, ...
            except Exception as e:
                logger.error(f"Ошибка парсинга даты {date_str}: {e}")

            # Берём расписание из готового файла
            schedule = SCHEDULE.get(group_name, {})
            day_schedule = schedule.get(day_of_week, {}) if day_of_week is not None else {}

            # Совмещаем расписание и замены
            all_pairs = set(day_schedule.keys()) | set(int(k) for k in replacement_pairs.keys())
            schedule_text = ""
            if all_pairs:
                lines = []
                for p in sorted(all_pairs):
                    p_str = str(p)
                    if p_str in replacement_pairs:
                        lines.append(f"{p} пара {replacement_pairs[p_str]}")
                    elif p in day_schedule:
                        lines.append(f"{p} пара {day_schedule[p]}")
                schedule_text = "\n".join(lines)

            if schedule_text:
                text = (
                    f"{replacements_text if replacements_text else 'Нет замен'}\n\n"
                    f"📚 <b>Итоговое расписание:</b>\n"
                    f"<code>{schedule_text}</code>"
                )
            elif replacements_text:
                text = replacements_text
            else:
                text = "📄 На вашу группу замен нет.\n\nВы можете проверить полный файл замен."
        else:
            text = "📄 Полный файл замен"

        caption = (
            f"📋 <b>Замены пар на {date_str}</b>\n\n"
            f"👥 <b>Ваша группа: {group_name}</b>\n\n"
            f"{text}"
        )

        await bot.send_document(
            chat_id=chat_id,
            document=BufferedInputFile(content, filename=filename),
            caption=caption,
            parse_mode="HTML"
        )
    except Exception as e:
        logger.error(f"Ошибка отправки пользователю {chat_id}: {e}")


async def broadcast_new_pdf(bot, content: bytes, filename: str, date_str: str):
    subscribers = await get_all_subscribers()

    if not subscribers:
        logger.info(f"Новый PDF найден ({filename}), но пока нет подписчиков")
        return

    logger.info(f"🚀 Новый PDF: {filename} → рассылаем {len(subscribers)} пользователям")

    for chat_id, group_name in subscribers:
        await send_pdf_to_user(bot, chat_id, group_name, content, filename, date_str)
        await set_user_notified(chat_id, date_str)
        await asyncio.sleep(0.08)


async def send_latest_to_new_user(bot, chat_id: int, group_name: str):
    if not latest_pdfs:
        logger.info(f"Нет сохранённых PDF для отправки пользователю {chat_id}")
        return

    for filename, content, date_str in latest_pdfs:
        await send_pdf_to_user(bot, chat_id, group_name, content, filename, date_str)
        await asyncio.sleep(0.08)


async def check_new_zameny(bot):
    global known_pdf_hashes, latest_pdfs

    async with aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=20),
        connector=aiohttp.TCPConnector(ssl=False, limit=5)
    ) as session:
        while True:
            now_msk = datetime.now(MSK)
            now = now_msk.replace(tzinfo=None)

            is_sunday = now.weekday() == 6

            if not is_sunday:
                if now.hour < 10 or now.hour > 20:
                    await asyncio.sleep(settings.CHECK_INTERVAL)
                    continue

            try:
                async with session.get("https://www.auto-meh.ru/student/zameni/", timeout=15) as resp:
                    html = await resp.text()
                    soup = BeautifulSoup(html, "html.parser")

                    today_str = now.strftime("%d-%m-%Y")
                    today_short = now.strftime("%d-%m-%y")
                    today_day = now.strftime("%d-%m")
                    tomorrow = now + timedelta(days=1)
                    tomorrow_str = tomorrow.strftime("%d-%m-%Y")
                    tomorrow_short = tomorrow.strftime("%d-%m-%y")
                    tomorrow_day = tomorrow.strftime("%d-%m")

                    zameny_files = []
                    for a in soup.find_all("a", href=True):
                        href = a["href"].strip()
                        if not href.lower().endswith(".pdf"):
                            continue

                        filename = os.path.basename(href)

                        is_zameny = (filename.lower().startswith("zameny-na") or
                                     filename.lower().startswith("замены"))
                        is_date_file = bool(re.match(r'^\d{2}-\d{2}', filename))

                        if not (is_zameny or is_date_file):
                            continue

                        date_in_file = extract_date_from_filename(filename)
                        zameny_files.append((filename, href, date_in_file))

                    target_file = None
                    target_date = None

                    today_variants = [today_str, today_short, today_day]
                    tomorrow_variants = [tomorrow_str, tomorrow_short, tomorrow_day]

                    for fname, href, date_in_file in zameny_files:
                        if date_in_file in today_variants:
                            target_file = (fname, href)
                            target_date = format_date_display(today_str)
                            break

                    if not target_file:
                        for fname, href, date_in_file in zameny_files:
                            if date_in_file in tomorrow_variants:
                                target_file = (fname, href)
                                target_date = format_date_display(tomorrow_str)
                                break

                    if not target_file:
                        logger.debug(f"Файлы замен на сегодня ({today_str}) и завтра ({tomorrow_str}) не найдены. Доступные: {[f[0] for f in zameny_files]}")
                        await asyncio.sleep(settings.CHECK_INTERVAL)
                        continue

                    filename, href = target_file
                    if not target_date:
                        target_date = format_date_display(today_str)
                    logger.info(f"Выбран файл: {filename} (дата: {target_date})")

                    full_url = href if href.startswith("http") else f"https://www.auto-meh.ru{href}"

                    async with session.get(full_url, timeout=15) as pdf_resp:
                        if pdf_resp.status != 200:
                            logger.warning(f"Не удалось скачать {filename}, статус: {pdf_resp.status}")
                        else:
                            content = await pdf_resp.read()
                            file_hash = hashlib.md5(content).hexdigest()

                            if known_pdf_hashes.get(filename) != file_hash:
                                known_pdf_hashes[filename] = file_hash

                                pdf_path = f"{CACHE_DIR}/{filename}"
                                with open(pdf_path, "wb") as f:
                                    f.write(content)

                                latest_pdfs.append((filename, content, str(target_date)))
                                if len(latest_pdfs) > 10:
                                    latest_pdfs = latest_pdfs[-10:]

                                extracted_cache.clear()

                                await broadcast_new_pdf(bot, content, filename, str(target_date))
                                logger.success(f"✅ Новый файл обработан: {filename} (дата: {target_date})")
                            else:
                                logger.debug(f"Файл {filename} уже обработан ранее")

            except aiohttp.ClientConnectorError:
                logger.warning("Проблемы с подключением к сайту auto-meh.ru")
            except Exception as e:
                logger.error(f"Ошибка проверки сайта: {e}")

            await asyncio.sleep(settings.CHECK_INTERVAL)
