import heapq
import re
import sys

LINE_RE = re.compile(
    r"^\s*(?P<name>.+?)\s*:\s*прибытие\s+(?P<arr>\d{1,2}:\d{2})\s*,\s*отправление\s+(?P<dep>\d{1,2}:\d{2})\s*$",
    re.IGNORECASE,
)

def error(message: str, code: int = 1) -> None:
    print(f"Ошибка: {message}", file=sys.stderr)
    sys.exit(code)

def parse_time(time_str: str, is_departure: bool, line_num: int) -> tuple[int, str]:
    parts = time_str.split(":")
    if len(parts) != 2:
        error(f"строка {line_num}: некорректный формат времени '{time_str}'")
    try:
        hours = int(parts[0])
        minutes = int(parts[1])
    except ValueError:
        error(f"строка {line_num}: некорректный формат времени '{time_str}'")

    if not (0 <= minutes <= 59):
        error(f"строка {line_num}: некорректные минуты в '{time_str}'")

    if is_departure:
        if not (0 <= hours <= 24) or (hours == 24 and minutes != 0):
            error(f"строка {line_num}: некорректное время отправления '{time_str}'")
    else:
        if not (0 <= hours <= 23):
            error(f"строка {line_num}: некорректное время прибытия '{time_str}'")

    total_minutes = hours * 60 + minutes
    formatted = f"{hours:02d}:{minutes:02d}"
    return total_minutes, formatted

def read_lines() -> list[str]:
    if len(sys.argv) > 2:
        error("ожидается не более одного аргумента (путь к файлу расписания)", code=2)

    if len(sys.argv) == 2:
        filepath = sys.argv[1]
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return f.readlines()
        except OSError as exc:
            error(f"не удалось открыть файл '{filepath}': {exc.strerror}")
    else:
        try:
            return sys.stdin.readlines()
        except UnicodeDecodeError:
            error("ошибка кодировки входных данных (ожидается UTF-8)")


