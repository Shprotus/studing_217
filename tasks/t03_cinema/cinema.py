import sys

PRICES = {"o": 300, "V": 600, "D": 300}


def parse_uint(token):
    if not token or not (token.isascii() and token.isdigit()):
        return None
    return int(token)


def parse_time(s):
    parts = s.split(":")
    if len(parts) != 2 or len(parts[0]) != 2 or len(parts[1]) != 2:
        raise ValueError(f"неверный формат времени '{s}' (ожидается ЧЧ:ММ)")
    h = parse_uint(parts[0])
    m = parse_uint(parts[1])
    if h is None or m is None:
        raise ValueError(f"время должно состоять из цифр '{s}'")
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError(f"некорректное время '{s}'")
    return h * 60 + m


def format_time(minutes):
    minutes %= 24 * 60
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def load_hall(path):
    rows = []
    total_seats = 0
    with open(path, encoding="utf-8-sig") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            row_num = len(rows) + 1
            for ch in line:
                if ch not in PRICES and ch != ".":
                    raise ValueError(
                        f"ряд {row_num} схемы зала: недопустимый символ '{ch}'"
                    )
                if ch in PRICES:
                    total_seats += 1
            rows.append(line)

    if not rows or total_seats == 0:
        raise ValueError("схема зала не содержит ни одного посадочного места")
    return rows, total_seats


def handle_time(rest, state):
    tokens = rest.split()
    if len(tokens) != 1:
        print("ОШИБКА: ожидается формат 'time ЧЧ:ММ'")
        return
    try:
        new_time = parse_time(tokens[0])
    except ValueError as e:
        print(f"ОШИБКА: {e}")
        return
    if new_time < state["current_time"]:
        print(
            f"ОШИБКА: время не может идти назад (текущее {format_time(state['current_time'])})"
        )
        return
    state["current_time"] = new_time
    print(f"Время: {format_time(state['current_time'])}")


def handle_session(rest, state):
    tokens = rest.split()
    if len(tokens) not in (1, 2):
        print("ОШИБКА: ожидается формат 'session ИМЯ [ЧЧ:ММ]'")
        return
    name = tokens[0]
    sessions = state["sessions"]
    if name in sessions:
        print(f"ОШИБКА: сеанс '{name}' уже существует")
        return
    start_time = None
    if len(tokens) == 2:
        try:
            start_time = parse_time(tokens[1])
        except ValueError as e:
            print(f"ОШИБКА: {e}")
            return
    sessions[name] = {"start": start_time, "occupied": {}, "history": []}
    if start_time is None:
        print(f"Сеанс {name} добавлен")
    else:
        print(f"Сеанс {name} добавлен (начало в {format_time(start_time)})")


HANDLERS = {
    "time": handle_time,
    "session": handle_session,
}


def main():
    if len(sys.argv) != 2:
        print("Ошибка: использование: python cinema.py ЗАЛ.txt", file=sys.stderr)
        sys.exit(2)

    try:
        hall_rows, total_seats = load_hall(sys.argv[1])
    except (OSError, UnicodeDecodeError, ValueError) as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        sys.exit(1)

    num_rows = len(hall_rows)
    state = {
        "hall_rows": hall_rows,
        "total_seats": total_seats,
        "max_cols": max(len(r) for r in hall_rows),
        "label_width": len(f"Ряд {num_rows}: "),
        "current_time": 0,
        "sessions": {},
        "bookings": [],
    }

    sys.stdin.reconfigure(encoding="utf-8-sig")

    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        cmd = parts[0]
        rest = parts[1].strip() if len(parts) > 1 else ""
        handler = HANDLERS.get(cmd)
        if handler is None:
            print(f"ОШИБКА: неизвестная команда '{cmd}'")
            continue
        handler(rest, state)


if __name__ == "__main__":
    main()