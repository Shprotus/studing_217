"""Расписание поездов: минимальное число платформ и распределение поездов.

Запуск: python trains.py schedule.txt  или  python trains.py < schedule.txt
"""
import heapq
import re
import sys

MINUTES_IN_DAY = 1440
MAX_STAY = 120

LINE_RE = re.compile(r"^([^:]+?)\s*:\s*прибытие\s+([^\s,]+)\s*,\s*отправление\s+([^\s,]+)$", re.IGNORECASE)
TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


class ScheduleError(ValueError):
    """Ошибка во входных данных."""


def parse_time(text, allow_24):
    """Время ЧЧ:ММ в минутах от начала суток; 24:00 допустимо только при allow_24."""
    match = TIME_RE.match(text)
    if match is None:
        raise ScheduleError(f"неверный формат времени '{text}'")
    hours = int(match.group(1))
    minutes = int(match.group(2))
    if minutes > 59 or hours > 24 or (hours == 24 and not (allow_24 and minutes == 0)):
        raise ScheduleError(f"время '{text}' вне допустимого диапазона")
    return hours * 60 + minutes


def format_time(minutes):
    """Минуты от начала суток в текст ЧЧ:ММ."""
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def parse_schedule(text):
    """Разбирает расписание; возвращает список (название, прибытие, отправление, конец стоянки)."""
    trains = []
    names = set()
    for number, raw in enumerate(text.split("\n"), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = LINE_RE.match(line)
        if match is None:
            raise ScheduleError(f"строка {number}: не удалось разобрать строку")
        name = match.group(1).strip()
        try:
            arrival = parse_time(match.group(2), False)
            departure = parse_time(match.group(3), True)
        except ScheduleError as error:
            raise ScheduleError(f"строка {number}: {error}") from None
        if name in names:
            raise ScheduleError(f"строка {number}: название '{name}' повторяется")
        names.add(name)
        end = departure if departure >= arrival else departure + MINUTES_IN_DAY
        if end == arrival:
            raise ScheduleError(f"{name}: нулевая стоянка")
        if end - arrival > MAX_STAY:
            raise ScheduleError(f"{name}: стоянка дольше 2 часов")
        trains.append((name, arrival, departure, end))
    return trains


def read_input(args):
    """Текст расписания из файла (первый аргумент) или со стандартного ввода (UTF-8, без BOM)."""
    if len(args) > 1:
        raise UsageError("ожидается не больше одного аргумента - имя файла")
    if args:
        try:
            with open(args[0], encoding="utf-8-sig") as source:
                return source.read().replace("\r", "")
        except UnicodeDecodeError:
            raise ScheduleError(f"файл {args[0]} не в кодировке UTF-8") from None
        except OSError:
            raise ScheduleError(f"не удалось открыть файл {args[0]}") from None
    return sys.stdin.buffer.read().decode("utf-8-sig", errors="replace").replace("\r", "")


class UsageError(ValueError):
    """Неверные аргументы командной строки."""


def assign_platforms(trains):
    """Раздаёт поезда по платформам; возвращает списки поездов по номерам платформ."""
    order = sorted(range(len(trains)), key=lambda i: (trains[i][1], i))
    busy = []   # (конец стоянки, номер платформы)
    free = []   # номера свободных платформ
    platforms = []
    for index in order:
        name, arrival, departure, end = trains[index]
        while busy and busy[0][0] <= arrival:
            heapq.heappush(free, heapq.heappop(busy)[1])
        if free:
            number = heapq.heappop(free)
        else:
            platforms.append([])
            number = len(platforms) - 1
        platforms[number].append(trains[index])
        heapq.heappush(busy, (end, number))
    return platforms


def build_report(platforms):
    """Текст результата: число платформ и распределение поездов."""
    lines = [f"Минимальное количество платформ: {len(platforms)}"]
    if platforms:
        lines.append("")
        lines.append("Распределение по платформам:")
        for number, items in enumerate(platforms, 1):
            parts = [f"{name} ({format_time(arrival)}–{format_time(departure)})"
                     for name, arrival, departure, end in items]
            lines.append(f"  Платформа {number}: " + ", ".join(parts))
    return "\n".join(lines)


def main(argv):
    try:
        text = read_input(argv)
        trains = parse_schedule(text)
    except UsageError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 2
    except ScheduleError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    sys.stdout.write(build_report(assign_platforms(trains)) + "\n")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
