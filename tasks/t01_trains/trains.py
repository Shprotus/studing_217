"""Задача 1. Расписание поездов.

Программа читает расписание поездов и распределяет их по платформам так,
чтобы поезда не ждали освобождения места.
"""

import heapq
import re
import sys

LINE_RE = re.compile(
    r"^\s*(?P<name>.+?)\s*:\s*прибытие\s+(?P<arr>[^\s,]+)\s*,?\s*отправление\s+(?P<dep>[^\s,]+)\s*$",
    re.IGNORECASE,
)
TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


class InputError(Exception):
    """Ошибка в исходных данных."""


class Train:
    """Один поезд расписания."""

    def __init__(self, name, arrival_text, departure_text, arrival, departure):
        self.name = name
        self.arrival_text = arrival_text
        self.departure_text = departure_text
        self.arrival = arrival          # минуты от начала суток
        self.departure = departure      # минуты от начала суток, может быть > 1440
        self.end = departure            # момент освобождения платформы
        self.order = 0


def parse_time(text, allow_end_of_day, line_no, train_name):
    """Переводит ЧЧ:ММ в минуты. Возвращает (минуты, текст_для_вывода)."""
    match = TIME_RE.match(text)
    if not match:
        raise InputError(f"строка {line_no}: {train_name}: неверное время {text!r}")
    hours = int(match.group(1))
    minutes = int(match.group(2))
    if minutes > 59:
        raise InputError(f"строка {line_no}: {train_name}: неверное время {text!r}")
    if hours == 24 and minutes == 0 and allow_end_of_day:
        return 24 * 60, "24:00"
    if hours > 23:
        raise InputError(f"строка {line_no}: {train_name}: неверное время {text!r}")
    return hours * 60 + minutes, f"{hours:02d}:{minutes:02d}"


def parse_schedule(text):
    """Разбирает текст расписания и возвращает список поездов."""
    trains = []
    names = set()
    for line_no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = LINE_RE.match(raw)
        if not match:
            raise InputError(f"строка {line_no}: не удалось разобрать запись расписания")
        name = match.group("name").strip()
        if not name:
            raise InputError(f"строка {line_no}: пустое название поезда")
        if name in names:
            raise InputError(f"строка {line_no}: поезд {name!r} уже есть в расписании")
        arrival, arrival_text = parse_time(match.group("arr"), False, line_no, name)
        departure_raw = match.group("dep")
        departure_minutes, departure_text = parse_time(departure_raw, True, line_no, name)
        if departure_minutes == arrival:
            raise InputError(f"строка {line_no}: {name}: время стоянки должно быть больше нуля")
        end = departure_minutes
        if end < arrival:
            end += 24 * 60
        if end - arrival > 120:
            raise InputError(f"строка {line_no}: {name}: поезд стоит на платформе больше двух часов")
        train = Train(name, arrival_text, departure_text, arrival, departure_minutes)
        train.end = end
        trains.append(train)
        names.add(name)
    return trains


def distribute(trains):
    """Распределяет поезда по платформам.

    Возвращает список платформ, в каждой - список поездов в порядке прибытия.
    """
    ordered = sorted(enumerate(trains), key=lambda pair: (pair[1].arrival, pair[0]))
    platforms = []          # список списков поездов
    busy = []               # куча (момент освобождения, номер занятой платформы)
    available = []          # куча номеров свободных платформ
    for _, train in ordered:
        # Сначала освобождаем все платформы, которые успели освободиться.
        while busy and busy[0][0] <= train.arrival:
            _, number = heapq.heappop(busy)
            heapq.heappush(available, number)
        if available:
            number = heapq.heappop(available)
        else:
            number = len(platforms)
            platforms.append([])
        platforms[number].append(train)
        heapq.heappush(busy, (train.end, number))
    return platforms


def format_report(platforms):
    """Формирует текст отчёта."""
    lines = [f"Минимальное количество платформ: {len(platforms)}"]
    if not platforms:
        return "\n".join(lines)
    lines.append("")
    lines.append("Распределение по платформам:")
    for number, trains in enumerate(platforms, 1):
        parts = []
        for train in trains:
            parts.append(f"{train.name} ({train.arrival_text}–{train.departure_text})")
        lines.append(f"  Платформа {number}: " + ", ".join(parts))
    return "\n".join(lines)


def read_input(args):
    if len(args) > 1:
        raise SystemExitError("ожидается не больше одного аргумента", 2)
    if args:
        try:
            with open(args[0], encoding="utf-8-sig") as file:
                return file.read()
        except FileNotFoundError:
            raise SystemExitError(f"файл {args[0]} не найден", 1)
        except OSError as error:
            raise SystemExitError(f"не удалось прочитать файл {args[0]}: {error}", 1)
        except UnicodeDecodeError:
            raise SystemExitError(f"файл {args[0]} не в кодировке UTF-8", 1)
    return sys.stdin.read()


class SystemExitError(Exception):
    """Ошибка запуска с кодом возврата."""

    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


def main():
    try:
        text = read_input(sys.argv[1:])
        trains = parse_schedule(text)
        platforms = distribute(trains)
        print(format_report(platforms))
    except InputError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    except SystemExitError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return error.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
