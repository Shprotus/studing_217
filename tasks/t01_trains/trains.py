import heapq
import re
import sys

LINE_RE = re.compile(
    r"^\s*(?P<name>.+?)\s*:\s*прибытие\s+(?P<arr>\S+?)\s*,\s*отправление\s+(?P<dep>\S+?)\s*$",
    re.IGNORECASE,
)

def error(message: str, code: int = 1) -> None:
    print(f"Ошибка: {message}", file=sys.stderr)
    sys.exit(code)

def parse_time(time_str: str, is_departure: bool, line_num: int) -> tuple[int, str]:
    if not re.fullmatch(r"\d{1,2}:\d{2}", time_str):
        error(f"строка {line_num}: некорректный формат времени '{time_str}'")

    parts = time_str.split(":")
    hours = int(parts[0])
    minutes = int(parts[1])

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

def main() -> None:
    raw_lines = read_lines()
    trains = []
    seen_names: set[str] = set()

    for idx, raw_line in enumerate(raw_lines, start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        match = LINE_RE.match(raw_line.rstrip("\r\n"))
        if not match:
            error(f"строка {idx}: неверный формат записи")

        name = match.group("name").strip()
        if not name or ":" in name:
            error(f"строка {idx}: некорректное название поезда")

        if name in seen_names:
            error(f"строка {idx}: дублирующееся название поезда '{name}'")
        seen_names.add(name)

        arr_raw = match.group("arr")
        dep_raw = match.group("dep")

        arr_min, arr_fmt = parse_time(arr_raw, is_departure=False, line_num=idx)
        dep_min, dep_fmt = parse_time(dep_raw, is_departure=True, line_num=idx)

        if dep_min == arr_min:
            error(f"строка {idx}: нулевое время стоянки у поезда '{name}'")

        actual_dep_min = dep_min if dep_min > arr_min else dep_min + 24 * 60
        duration = actual_dep_min - arr_min

        if duration > 120:
            error(
                f"строка {idx}: поезд '{name}' стоит на платформе больше 2 часов"
            )

        trains.append((arr_min, len(trains), name, arr_fmt, dep_fmt, actual_dep_min))

    if not trains:
        print("Минимальное количество платформ: 0")
        return

    trains.sort(key=lambda x: (x[0], x[1]))

    occupied: list[tuple[int, int]] = []
    free_platforms: list[int] = []
    platforms: list[list[str]] = []

    for arr_min, _, name, arr_fmt, dep_fmt, actual_dep_min in trains:
        while occupied and occupied[0][0] <= arr_min:
            _, plat_idx = heapq.heappop(occupied)
            heapq.heappush(free_platforms, plat_idx)

        if free_platforms:
            plat_idx = heapq.heappop(free_platforms)
        else:
            plat_idx = len(platforms)
            platforms.append([])

        platforms[plat_idx].append(f"{name} ({arr_fmt}\u2013{dep_fmt})")
        heapq.heappush(occupied, (actual_dep_min, plat_idx))

    print(f"Минимальное количество платформ: {len(platforms)}")
    print()
    print("Распределение по платформам:")
    for i, p_trains in enumerate(platforms, start=1):
        print(f"  Платформа {i}: {', '.join(p_trains)}")

if __name__ == "__main__":
    main()
