import fitz  # PyMuPDF
import pdfplumber
import re
from loguru import logger
from utils import normalize_group
from data.valid_groups import VALID_GROUPS

extracted_cache: dict[str, str] = {}


def get_course_from_group(group_name: str) -> int | None:
    """Определяет курс по номеру группы (1-4)"""
    match = re.match(r'^(\d)', group_name)
    if match:
        course = int(match.group(1))
        if 1 <= course <= 4:
            return course
    return None


def extract_replacements(pdf_path: str, group_name: str | None = None) -> dict[str, str]:
    """
    Извлекает замены из PDF.
    Если указана группа — возвращает только для неё.
    Собирает ВСЕ вхождения группы (если несколько дней/страниц).
    """
    global extracted_cache

    cache_key = f"{pdf_path}:{group_name}" if group_name else pdf_path
    if group_name and cache_key in extracted_cache:
        return {group_name: extracted_cache[cache_key]}

    try:
        doc = fitz.open(pdf_path)
        all_groups: dict[str, list[str]] = {}

        for page in doc:
            text = page.get_text("text")
            lines = [line.strip() for line in text.split("\n") if line.strip()]

            current_group = None
            block = []

            for line in lines:
                possible_group = normalize_group(line[:20])
                if possible_group in VALID_GROUPS:
                    if current_group and block:
                        if current_group not in all_groups:
                            all_groups[current_group] = []
                        all_groups[current_group].extend(block)
                    current_group = possible_group
                    block = []
                    continue

                if current_group:
                    block.append(line)

            if current_group and block:
                if current_group not in all_groups:
                    all_groups[current_group] = []
                all_groups[current_group].extend(block)

        # Заполняем кэш
        for g, txt in all_groups.items():
            extracted_cache[f"{pdf_path}:{g}"] = "\n".join(txt)

        if group_name:
            result = {group_name: extracted_cache.get(
                f"{pdf_path}:{group_name}",
                ""
            )}
        else:
            result = {g: "\n".join(txt) for g, txt in all_groups.items()}

        return result

    except Exception as e:
        logger.error(f"Ошибка при парсинге PDF {pdf_path}: {e}")
        return {group_name: ""} if group_name else {}


def extract_subject(text: str) -> str:
    """Извлекает название предмета из ячейки расписания"""
    text = text.strip()
    if not text:
        return ""

    if re.match(r'^[_\-.]+$', text):
        return ""

    # Берём первую строку
    first_line = text.split('\n')[0].strip()

    # Особые случаи
    if 'Классный час' in first_line:
        return 'Классный час'
    if 'Иностранный язык' in first_line:
        return 'Иностранный язык'
    if 'Физическая культура' in first_line or 'Физ-ра' in first_line:
        return 'Физическая культура'
    if 'Метрол. станд. и серт' in first_line:
        return 'Метрол. станд. и серт'
    if 'Основы деловой культуры' in first_line:
        return 'Основы деловой культуры'
    if 'Основы электроники' in first_line:
        return 'Основы электроники'
    if 'Инженерная графика' in first_line or 'Инж. графика' in first_line:
        return 'Инженерная графика'
    if 'Экологич. основы' in first_line:
        return 'Экологич. основы'
    if 'Основы предпр. деят.' in first_line:
        return 'Основы предпр. деят.'
    if 'Психология общения' in first_line:
        return 'Психология общения'

    # Убираем номер кабинета в начале (2к103, Л304, 230, 2к404 и т.д.)
    first_line = re.sub(r'^[А-ЯЁа-яё0-9]+\s+', '', first_line)
    # Убираем номер кабинета в конце
    first_line = re.sub(r'\s+[А-ЯЁа-яё0-9]+\s*$', '', first_line)
    first_line = first_line.strip()

    if not first_line:
        return ""

    # Ищем фамилию препода — берём всё до неё
    words = first_line.split()
    subject_words = []
    for w in words:
        if re.match(r'^[А-ЯЁ][а-яё]{2,}$', w) and '.' not in w and not re.match(r'^\d', w):
            break
        subject_words.append(w)

    if subject_words:
        result = ' '.join(subject_words)
        # Если получилось одно слово "язык" — значит "Иностранный" потерялся
        if result == 'язык':
            return 'Иностранный язык'
        return result

    return first_line

    if len(words) > 1:
        second = words[1]
        if not re.match(r'^[А-ЯЁ][а-яё]{2,}$', second):
            return second

    return first


def parse_schedule_pairs(pdf_path: str, group_name: str) -> dict[str, str]:
    """
    Парсит расписание из PDF через pdfplumber.
    Структура: верхняя строка = группы, каждая следующая строка = пара по порядку (1,2,3...).
    """
    try:
        pairs = {}
        normalized_target = normalize_group(group_name)
        target_prefix = re.match(r'^(\d+)', normalized_target)
        if not target_prefix:
            return {}
        target_prefix = target_prefix.group(1)

        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables()
                if not tables:
                    continue

                for table in tables:
                    header_row_idx = None
                    target_col_idx = None

                    for row_idx, row in enumerate(table):
                        if not row:
                            continue
                        group_cols = []
                        for col_idx, cell in enumerate(row):
                            if cell:
                                cell_first = cell.strip().split()[0] if cell.strip() else ""
                                if re.match(r'^\d{3}', cell_first):
                                    group_cols.append((cell_first, col_idx))

                        if len(group_cols) >= 3:
                            header_row_idx = row_idx
                            for gc, ci in group_cols:
                                if gc.startswith(target_prefix):
                                    target_col_idx = ci
                                    break
                            if target_col_idx is not None:
                                break

                    if header_row_idx is None or target_col_idx is None:
                        continue

                    # Каждая строка после заголовка = пара по порядку (1, 2, 3...)
                    pair_num = 0
                    for row_idx in range(header_row_idx + 1, len(table)):
                        row = table[row_idx]
                        if not row or target_col_idx >= len(row):
                            continue

                        cell = row[target_col_idx]
                        if not cell or not cell.strip():
                            continue

                        pair_num += 1
                        if pair_num > 6:
                            break

                        cell_text = cell.strip()
                        subject = extract_subject(cell_text)
                        if subject and len(subject) > 1 and not subject.startswith('«'):
                            pairs[str(pair_num)] = subject

        if pairs:
            logger.info(f"Расписание для {normalized_target}: {pairs}")
        else:
            logger.info(f"Расписание для {normalized_target}: пусто")

        return pairs

    except Exception as e:
        logger.error(f"Ошибка при парсинге расписания {pdf_path}: {e}")
        return {}


def parse_replacement_pairs(replacements_text: str) -> dict[str, str]:
    """
    Парсит текст замен и возвращает dict {номер_пары: замена_предмет}.
    """
    replacements = {}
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

            content = "\n".join(pair_content_lines) if pair_content_lines else "Замена"
            subject = extract_subject(content)
            for p in range(start_pair, end_pair + 1):
                replacements[str(p)] = subject
        else:
            i += 1

    return replacements


def merge_schedule_and_replacements(schedule_pairs: dict[str, str], replacement_pairs: dict[str, str]) -> str:
    """
    Совмещает расписание и замены.
    Если для пары есть замена — использует замену, иначе — расписание.
    """
    all_pairs = set(schedule_pairs.keys()) | set(replacement_pairs.keys())
    if not all_pairs:
        return ""

    result_lines = []
    for pair_num in sorted(all_pairs, key=lambda x: int(x)):
        if pair_num in replacement_pairs:
            result_lines.append(f"{pair_num} пара {replacement_pairs[pair_num]}")
        elif pair_num in schedule_pairs:
            result_lines.append(f"{pair_num} пара {schedule_pairs[pair_num]}")

    return "\n".join(result_lines)
