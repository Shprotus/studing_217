import heapq
import re
import sys
from dataclasses import dataclass


class InputError(ValueError):
    """Ошибка во входных данных."""


@dataclass(frozen=True)
class Train:
    name: str
    arr_min: int
    dep_min: int
    arr_str: str
    dep_str: str
    index: int


LINE_RE = re.compile(
    r"^(?P<name>[^:]+?)\s*:\s*прибытие\s+(?P<arr>\S+)\s*,\s*отправление\s+(?P<dep>\S+)\s*$",
    re.IGNORECASE,
)

TIME_RE = re.compile(r"^\d{1,2}:\d{2}$")


def parse_time(time_str: str, allow_24: bool) -> tuple[int, str]:
    if not TIME_RE.match(time_str):
        raise InputError(f"неверный формат времени '{time_str}'")

    hours_str, minutes_str = time_str.split(":")
    hours = int(hours_str)
    minutes = int(minutes_str)

    if minutes > 59:
        raise InputError(f"некорректные минуты в '{time_str}'")
    if hours == 24 and minutes == 0 and allow_24:
        return 1440, "24:00"
    if hours > 23:
        raise InputError(f"некорректные часы в '{time_str}'")

    return hours * 60 + minutes, f"{hours:02d}:{minutes:02d}"


def parse_schedule(text: str) -> list[Train]:
    trains: list[Train] = []
    seen_names: set[str] = set()

    for line_num, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        match = LINE_RE.match(line)
        if not match:
            raise InputError(f"строка {line_num}: неверный формат записи")

        name = match.group("name").strip()
        if name in seen_names:
            raise InputError(f"строка {line_num}: дублирующееся название поезда '{name}'")
        seen_names.add(name)

        arr_raw = match.group("arr")
        dep_raw = match.group("dep")

        try:
            arr_min, arr_fmt = parse_time(arr_raw, allow_24=False)
            dep_min, dep_fmt = parse_time(dep_raw, allow_24=True)
        except InputError as exc:
            raise InputError(f"строка {line_num}: {exc}") from exc

        if dep_min == arr_min:
            raise InputError(f"строка {line_num}: нулевая стоянка поезда '{name}'")

        if dep_min < arr_min:
            dep_min += 1440

        if dep_min - arr_min > 120:
            raise InputError(f"строка {line_num}: стоянка поезда '{name}' превышает 2 часа")

        trains.append(Train(name, arr_min, dep_min, arr_fmt, dep_fmt, len(trains)))

    return trains


def assign_platforms(trains: list[Train]) -> list[list[Train]]:
    if not trains:
        return []

    sorted_trains = sorted(trains, key=lambda t: (t.arr_min, t.index))

    busy: list[tuple[int, int]] = []
    free: list[int] = []
    platforms: list[list[Train]] = []

    for train in sorted_trains:
        while busy and busy[0][0] <= train.arr_min:
            _, plat_idx = heapq.heappop(busy)
            heapq.heappush(free, plat_idx)

        if free:
            plat_idx = heapq.heappop(free)
        else:
            plat_idx = len(platforms)
            platforms.append([])

        platforms[plat_idx].append(train)
        heapq.heappush(busy, (train.dep_min, plat_idx))

    return platforms


def format_output(platforms: list[list[Train]]) -> str:
    if not platforms:
        return "Минимальное количество платформ: 0"

    lines = [
        f"Минимальное количество платформ: {len(platforms)}",
        "",
        "Распределение по платформам:",
    ]
    for idx, plat_trains in enumerate(platforms, start=1):
        items = ", ".join(
            f"{t.name} ({t.arr_str}\u2013{t.dep_str})" for t in plat_trains
        )
        lines.append(f"  Платформа {idx}: {items}")

    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if len(argv) > 2:
        print("Ошибка: ожидается не больше одного аргумента", file=sys.stderr)
        return 2

    try:
        if len(argv) == 2:
            with open(argv[1], encoding="utf-8-sig") as f:
                text = f.read()
        else:
            text = sys.stdin.read()

        trains = parse_schedule(text)
        platforms = assign_platforms(trains)
        print(format_output(platforms))
        return 0
    except OSError:
        print(f"Ошибка: файл '{argv[1]}' не найден", file=sys.stderr)
        return 1
    except InputError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
