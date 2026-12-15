import sys

PRICES = {"o": 300, "V": 600, "D": 300}


def parse_time(s):
    parts = s.split(":")
    if len(parts) != 2 or len(parts[0]) != 2 or len(parts[1]) != 2:
        raise ValueError(f"неверный формат времени '{s}' (ожидается ЧЧ:ММ)")
    if not (parts[0].isdigit() and parts[1].isdigit()):
        raise ValueError(f"время должно состоять из цифр '{s}'")
    h, m = int(parts[0]), int(parts[1])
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


def update_expirations(bookings, current_time):
    for b in bookings:
        if b["status"] == "active" and current_time >= b["created_at"] + 10:
            b["status"] = "expired"
            b["expired_at"] = b["created_at"] + 10
            session = b["session"]
            session["occupied"].pop((b["row"], b["col"]), None)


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
    update_expirations(state["bookings"], state["current_time"])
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


def handle_book(rest, state):
    book_parts = rest.split(None, 2)
    if len(book_parts) < 3:
        print("ОШИБКА: ожидается формат 'book СЕАНС РЯД:МЕСТО[,РЯД:МЕСТО…] ИМЯ'")
        return
    sess_name, seats_spec, user = (
        book_parts[0],
        book_parts[1],
        book_parts[2].strip(),
    )
    if not user:
        print("ОШИБКА: не указано имя пользователя")
        return
    sessions = state["sessions"]
    if sess_name not in sessions:
        print(f"ОШИБКА: сеанс '{sess_name}' не найден")
        return

    session = sessions[sess_name]
    current_time = state["current_time"]
    if session["start"] is not None and current_time >= session["start"]:
        print(
            f"ОШИБКА: бронирование на сеанс '{sess_name}' закрыто (начало в {format_time(session['start'])})"
        )
        return

    hall_rows = state["hall_rows"]
    num_rows = len(hall_rows)
    seat_tokens = seats_spec.split(",")
    parsed_seats = []
    seen_in_request = set()
    error_msg = None

    for item in seat_tokens:
        coords = item.split(":")
        if len(coords) != 2 or not (coords[0].isdigit() and coords[1].isdigit()):
            error_msg = f"некорректный формат места '{item}'"
            break
        r, c = int(coords[0]), int(coords[1])
        if not (1 <= r <= num_rows and 1 <= c <= len(hall_rows[r - 1])):
            error_msg = f"ряд {r}, место {c} не существует"
            break
        cell_type = hall_rows[r - 1][c - 1]
        if cell_type == ".":
            error_msg = f"ряд {r}, место {c} является проходом"
            break
        if (r, c) in seen_in_request:
            error_msg = f"ряд {r}, место {c} указано дважды"
            break
        if (r, c) in session["occupied"]:
            error_msg = f"ряд {r}, место {c} уже забронировано"
            break
        seen_in_request.add((r, c))
        parsed_seats.append((r, c, PRICES[cell_type]))

    if error_msg is not None:
        print(f"ОШИБКА: {error_msg}")
        return

    bookings = state["bookings"]
    for r, c, price in parsed_seats:
        booking_id = len(bookings) + 1
        booking = {
            "id": booking_id,
            "user": user,
            "sess_name": sess_name,
            "session": session,
            "row": r,
            "col": c,
            "price": price,
            "created_at": current_time,
            "status": "active",
            "cancelled_at": None,
            "expired_at": None,
        }
        bookings.append(booking)
        session["occupied"][(r, c)] = booking
        session["history"].append(booking)
        print(
            f"Бронь {booking_id}: {user}, сеанс {sess_name}, ряд {r}, место {c}, {price} руб. - УСПЕШНО"
        )


def handle_pay(rest, state):
    pay_parts = rest.split(None, 1)
    if len(pay_parts) < 2 or not pay_parts[0].isdigit():
        print("ОШИБКА: ожидается формат 'pay НОМЕР ИМЯ'")
        return
    bid, user = int(pay_parts[0]), pay_parts[1].strip()
    bookings = state["bookings"]
    if not (1 <= bid <= len(bookings)):
        print(f"ОШИБКА: бронь {bid} не найдена")
        return
    b = bookings[bid - 1]
    if b["user"] != user:
        print(f"ОШИБКА: бронь {bid} принадлежит другому пользователю")
        return
    if b["status"] == "expired":
        print(f"ОШИБКА: бронь {bid} уже истекла")
        return
    if b["status"] == "cancelled":
        print(f"ОШИБКА: бронь {bid} отменена")
        return
    if b["status"] == "paid":
        print(f"ОШИБКА: бронь {bid} уже оплачена")
        return
    b["status"] = "paid"
    print(f"Бронь {bid} оплачена")


def handle_cancel(rest, state):
    cancel_parts = rest.split(None, 1)
    if len(cancel_parts) < 2 or not cancel_parts[0].isdigit():
        print("ОШИБКА: ожидается формат 'cancel НОМЕР ИМЯ'")
        return
    bid, user = int(cancel_parts[0]), cancel_parts[1].strip()
    bookings = state["bookings"]
    if not (1 <= bid <= len(bookings)):
        print(f"ОШИБКА: бронь {bid} не найдена")
        return
    b = bookings[bid - 1]
    if b["user"] != user:
        print(f"ОШИБКА: бронь {bid} принадлежит другому пользователю")
        return
    if b["status"] == "expired":
        print(f"ОШИБКА: бронь {bid} уже истекла")
        return
    if b["status"] == "cancelled":
        print(f"ОШИБКА: бронь {bid} уже отменена")
        return
    b["status"] = "cancelled"
    b["cancelled_at"] = state["current_time"]
    b["session"]["occupied"].pop((b["row"], b["col"]), None)
    print(f"Бронь {bid} отменена")


def handle_show(rest, state):
    tokens = rest.split()
    if len(tokens) != 1:
        print("ОШИБКА: ожидается формат 'show СЕАНС'")
        return
    sess_name = tokens[0]
    if sess_name not in state["sessions"]:
        print(f"ОШИБКА: сеанс '{sess_name}' не найден")
        return
    session = state["sessions"][sess_name]
    hall_rows = state["hall_rows"]
    max_cols = state["max_cols"]
    label_width = state["label_width"]
    header_cols = "".join(f"{col:<3}" for col in range(1, max_cols + 1)).rstrip()
    print(" " * label_width + header_cols)
    for r_idx, row_str in enumerate(hall_rows, 1):
        prefix = f"Ряд {r_idx}: ".ljust(label_width)
        cells = []
        for c_idx, ch in enumerate(row_str, 1):
            if (r_idx, c_idx) in session["occupied"]:
                sym = "x"
            elif ch == ".":
                sym = " "
            else:
                sym = ch
            cells.append(f"{sym:<3}")
        print(prefix + "".join(cells).rstrip())


def handle_free(rest, state):
    tokens = rest.split()
    if len(tokens) != 1:
        print("ОШИБКА: ожидается формат 'free СЕАНС'")
        return
    sess_name = tokens[0]
    if sess_name not in state["sessions"]:
        print(f"ОШИБКА: сеанс '{sess_name}' не найден")
        return
    session = state["sessions"][sess_name]
    total_seats = state["total_seats"]
    free_count = total_seats - len(session["occupied"])
    print(f"Свободно мест: {free_count} из {total_seats}")


def handle_history(rest, state):
    tokens = rest.split()
    if len(tokens) != 1:
        print("ОШИБКА: ожидается формат 'history СЕАНС'")
        return
    sess_name = tokens[0]
    if sess_name not in state["sessions"]:
        print(f"ОШИБКА: сеанс '{sess_name}' не найден")
        return
    history_list = state["sessions"][sess_name]["history"]
    if not history_list:
        print("История пуста")
        return
    for b in history_list:
        if b["status"] == "active":
            st = "активно"
        elif b["status"] == "paid":
            st = "оплачено"
        elif b["status"] == "cancelled":
            st = f"отменено в {format_time(b['cancelled_at'])}"
        else:
            st = f"истекло в {format_time(b['expired_at'])}"
        print(
            f"  {format_time(b['created_at'])} {b['user']} \u2192 ряд {b['row']}, место {b['col']} ({st})"
        )


HANDLERS = {
    "time": handle_time,
    "session": handle_session,
    "book": handle_book,
    "pay": handle_pay,
    "cancel": handle_cancel,
    "show": handle_show,
    "free": handle_free,
    "history": handle_history,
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
