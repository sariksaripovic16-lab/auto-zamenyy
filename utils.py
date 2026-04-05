from data.valid_groups import VALID_GROUPS

LATIN_TO_CYRILLIC = {
    'A': 'А', 'B': 'В', 'E': 'Е', 'K': 'К', 'M': 'М',
    'H': 'Н', 'O': 'О', 'P': 'Р', 'C': 'С', 'T': 'Т', 'X': 'Х'
}


def normalize_group(text: str) -> str:
    """Убирает пробелы, приводит к верхнему регистру, заменяет латиницу на кириллицу"""
    if not text:
        return ""
    text = ''.join(text.split()).upper()
    for lat, cyr in LATIN_TO_CYRILLIC.items():
        text = text.replace(lat, cyr)
    return text


def is_valid_group(text: str) -> bool:
    """Проверяет, существует ли такая группа"""
    normalized = normalize_group(text)
    return normalized in VALID_GROUPS


__all__ = ["normalize_group", "is_valid_group"]
