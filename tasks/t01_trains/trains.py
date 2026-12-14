#!/usr/bin/env python3
"""Задача 1. Расписание поездов: минимальное число платформ и их распределение.

Запуск:  python trains.py schedule.txt
         python trains.py < schedule.txt
"""
import heapq
import re
import sys

MAX_STAY = 120  # минут
DAY = 24 * 60

LINE_RE = re.compile(
    r"^([^:]*?)\s*:\s*прибытие\s+([^,]*?)\s*,\s*отправление\s+(.+)$",
    re.IGNORECASE,
)
TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


class ScheduleError(ValueError):
    pass


def parse_time(token, name, what, allow_24):
    """Время ЧЧ:ММ -> минуты от начала суток; 24:00 допустимо только для отправления."""
    m = TIME_RE.match(token)
    limit = "00:00-24:00" if allow_24 else "00:00-23:59"
    error = ScheduleError(
        f"«{name}»: неверное время {what} «{token}» (нужно ЧЧ:ММ, {limit})"
    )
    if not m:
        raise error
    h, mi = int(m.group(1)), int(m.group(2))
    if mi > 59 or not (h <= 23 or (allow_24 and h == 24 and mi == 0)):
        raise error
    return h * 60 + mi


def fmt(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def parse_line(line):
    """Возвращает (название, прибытие, отправление, строка_прибытия, строка_отправления).

    Время - в минутах от начала суток; отправление уже приведено к «следующим суткам»,
    если оно раньше прибытия.
    """
    m = LINE_RE.match(line)
    if not m:
        head = line.split(":", 1)[0].strip() if ":" in line else ""
        who = f"«{head}»: " if head else ""
        raise ScheduleError(
            f"{who}неверный формат строки "
            "(ожидается «Название: прибытие ЧЧ:ММ, отправление ЧЧ:ММ»)"
        )
    name = m.group(1).strip()
    if not name:
        raise ScheduleError("пустое название поезда")

    arrival = parse_time(m.group(2), name, "прибытия", allow_24=False)
    departure = parse_time(m.group(3).strip(), name, "отправления", allow_24=True)

    if departure == arrival:
        raise ScheduleError(f"«{name}»: отправление совпадает с прибытием (стоянка 0 минут)")
    shown_departure = fmt(departure)
    if departure < arrival:
        departure += DAY  # отправление на следующие сутки
    if departure - arrival > MAX_STAY:
        raise ScheduleError(
            f"«{name}»: поезд стоит {departure - arrival} мин, больше 2 часов"
        )

    return name, arrival, departure, fmt(arrival), shown_departure


def parse_schedule(text):
    trains = []
    seen = {}
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            train = parse_line(line)
            if train[0] in seen:
                raise ScheduleError(
                    f"«{train[0]}»: название уже встречалось в строке {seen[train[0]]}"
                )
        except ScheduleError as e:
            raise ScheduleError(f"строка {lineno}, {e}") from None
        seen[train[0]] = lineno
        trains.append(train)
    return trains


def assign_platforms(trains):
    """Жадное распределение. Возвращает список платформ: [[поезд, ...], ...].

    Поезда идут по порядку прибытия (при равенстве - по порядку ввода, сортировка
    устойчива); каждый встаёт на свободную платформу с наименьшим номером,
    иначе открывается новая. Платформа свободна, если free_at <= прибытие.
    """
    order = sorted(range(len(trains)), key=lambda i: trains[i][1])
    busy = []        # куча (время освобождения, номер платформы)
    free = []        # куча номеров свободных платформ
    platforms = []   # платформа -> список поездов

    for i in order:
        train = trains[i]
        arrival, departure = train[1], train[2]
        while busy and busy[0][0] <= arrival:
            heapq.heappush(free, heapq.heappop(busy)[1])
        if free:
            p = heapq.heappop(free)
        else:
            p = len(platforms)
            platforms.append([])
        platforms[p].append(train)
        heapq.heappush(busy, (departure, p))
    return platforms


def format_result(platforms):
    lines = [f"Минимальное количество платформ: {len(platforms)}"]
    if platforms:
        lines.append("")
        lines.append("Распределение по платформам:")
        for n, plat in enumerate(platforms, 1):
            items = ", ".join(f"{t[0]} ({t[3]}\u2013{t[4]})" for t in plat)
            lines.append(f"  Платформа {n}: {items}")
    return "\n".join(lines)


def main(argv):
    if len(argv) > 2:
        print("Ошибка: ожидается не более одного аргумента - имени файла "
              "с расписанием", file=sys.stderr)
        return 2
    try:
        if len(argv) == 2:
            with open(argv[1], "rb") as f:
                data = f.read()
        else:
            data = sys.stdin.buffer.read()
        text = data.decode("utf-8-sig")
        trains = parse_schedule(text)
    except UnicodeDecodeError:
        print("Ошибка: файл не в кодировке UTF-8", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"Ошибка: не удалось прочитать файл «{argv[1] if len(argv) == 2 else 'stdin'}»: "
              f"{e.strerror or e}", file=sys.stderr)
        return 1
    except ScheduleError as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        return 1

    out = format_result(assign_platforms(trains)) + "\n"
    sys.stdout.buffer.write(out.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
