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
    r"^([^:]+?)\s*:\s*прибытие\s+(\d{1,2})\s*:\s*(\d{2})\s*,\s*"
    r"отправление\s+(\d{1,2})\s*:\s*(\d{2})$",
    re.IGNORECASE,
)


class ScheduleError(ValueError):
    pass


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
    ah, am, dh, dm = (int(m.group(i)) for i in (2, 3, 4, 5))

    if ah > 23 or am > 59:
        raise ScheduleError(
            f"«{name}»: неверное время прибытия {ah}:{am:02d} (допустимо 00:00-23:59)"
        )
    if not (dh <= 23 and dm <= 59) and not (dh == 24 and dm == 0):
        raise ScheduleError(
            f"«{name}»: неверное время отправления {dh}:{dm:02d} (допустимо 00:00-24:00)"
        )

    arrival = ah * 60 + am
    departure = dh * 60 + dm
    if departure < arrival:
        departure += DAY  # отправление на следующие сутки
    if departure - arrival > MAX_STAY:
        raise ScheduleError(
            f"«{name}»: поезд стоит {departure - arrival} мин, больше 2 часов"
        )

    return name, arrival, departure, f"{ah:02d}:{am:02d}", f"{dh:02d}:{dm:02d}"


def parse_schedule(text):
    trains = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            trains.append(parse_line(line))
        except ScheduleError as e:
            raise ScheduleError(f"строка {lineno}, {e}") from None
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


def format_result(platforms):  # этап 1: только число платформ
    lines = [f"Минимальное количество платформ: {len(platforms)}"]
    if False:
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
