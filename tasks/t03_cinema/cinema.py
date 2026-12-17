import re
import sys
from dataclasses import dataclass

PRICES = {"o": 300, "V": 600, "D": 300}
TIME_RE = re.compile(r"^\d{2}:\d{2}$")


def fmt_time(minutes: int) -> str:
    h = (minutes // 60) % 24
    m = minutes % 60
    return f"{h:02d}:{m:02d}"


def parse_time(raw: str) -> int | None:
    if not TIME_RE.match(raw):
        return None
    h = int(raw[:2])
    m = int(raw[3:])
    if h > 23 or m > 59:
        return None
    return h * 60 + m


@dataclass
class Booking:
    booking_id: int
    user: str
    session: str
    row: int
    seat: int
    price: int
    created_at: int
    status: str = "active"
    status_time: int | None = None

    def refresh(self, now: int) -> None:
        if self.status == "active" and now >= self.created_at + 10:
            self.status = "expired"
            self.status_time = self.created_at + 10

    def is_occupying(self, now: int) -> bool:
        self.refresh(now)
        return self.status in ("active", "paid")

    def history_label(self, now: int) -> str:
        self.refresh(now)
        if self.status == "active":
            return "(активно)"
        if self.status == "paid":
            return "(оплачено)"
        if self.status == "cancelled":
            return f"(отменено в {fmt_time(self.status_time or 0)})"
        return f"(истекло в {fmt_time(self.status_time or 0)})"


class Session:
    def __init__(self, name: str, start_time: int | None) -> None:
        self.name = name
        self.start_time = start_time
        self.bookings: list[Booking] = []
        self.active_map: dict[tuple[int, int], Booking] = {}


def load_hall(path: str) -> list[str]:
    try:
        with open(path, encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    except OSError as exc:
        raise ValueError(f"файл '{path}' не найден") from exc

    hall: list[str] = []
    for line_num, raw in enumerate(lines, start=1):
        row = raw.strip()
        if not row:
            continue
        for ch in row:
            if ch not in ("o", "V", "D", "."):
                raise ValueError(f"ряд {line_num}: недопустимый символ '{ch}'")
        hall.append(row)

    if not hall or all(ch == "." for row in hall for ch in row):
        raise ValueError("в зале нет ни одного места")
    return hall


def format_hall(hall: list[str], occupied: set[tuple[int, int]]) -> str:
    num_rows = len(hall)
    max_cols = max(len(r) for r in hall)
    label_width = len(f"Ряд {num_rows}:")

    lines: list[str] = []
    header = " " * (label_width + 1) + "".join(f"{c:<3}" for c in range(1, max_cols + 1)).rstrip()
    lines.append(header)

    for r_idx, row_str in enumerate(hall, start=1):
        prefix = f"Ряд {r_idx}:".ljust(label_width)
        syms: list[str] = []
        for c_idx, ch in enumerate(row_str, start=1):
            if ch == ".":
                syms.append(" ")
            elif (r_idx, c_idx) in occupied:
                syms.append("x")
            else:
                syms.append(ch)
        row_body = " " + "".join(f"{s:<3}" for s in syms).rstrip()
        lines.append(prefix + row_body)

    return "\n".join(lines)


def process_commands(hall: list[str]) -> None:
    now = 0
    sessions: dict[str, Session] = {}
    all_bookings: dict[int, Booking] = {}
    next_id = 1
    total_seats = sum(1 for row in hall for ch in row if ch != ".")

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue

        parts = line.split(None, 1)
        cmd = parts[0]
        rest = parts[1].strip() if len(parts) > 1 else ""

        if cmd == "time":
            if not rest or len(rest.split()) != 1:
                print("ОШИБКА: неверный формат команды time")
                continue
            t = parse_time(rest)
            if t is None:
                print(f"ОШИБКА: некорректное время '{rest}'")
                continue
            if t < now:
                print("ОШИБКА: время не может идти назад")
                continue
            now = t
            print(f"Время: {fmt_time(now)}")

        elif cmd == "session":
            tokens = rest.split()
            if len(tokens) not in (1, 2):
                print("ОШИБКА: неверный формат команды session")
                continue
            name = tokens[0]
            if name in sessions:
                print(f"ОШИБКА: сеанс '{name}' уже существует")
                continue
            start_t: int | None = None
            if len(tokens) == 2:
                start_t = parse_time(tokens[1])
                if start_t is None:
                    print(f"ОШИБКА: некорректное время начала '{tokens[1]}'")
                    continue
            sessions[name] = Session(name, start_t)
            if start_t is None:
                print(f"Сеанс {name} добавлен")
            else:
                print(f"Сеанс {name} добавлен (начало в {fmt_time(start_t)})")
        elif cmd == "book":
            tokens = rest.split(None, 2)
            if len(tokens) < 3:
                print("ОШИБКА: неверный формат команды book")
                continue
            s_name, seats_raw, user = tokens[0], tokens[1], tokens[2].strip()
            if not user:
                print("ОШИБКА: не указано имя пользователя")
                continue
            if s_name not in sessions:
                print(f"ОШИБКА: сеанс '{s_name}' не найден")
                continue
            sess = sessions[s_name]
            if sess.start_time is not None and now >= sess.start_time:
                print("ОШИБКА: бронирование закрыто, сеанс уже начался")
                continue

            seat_specs = seats_raw.split(",")
            parsed_coords: list[tuple[int, int]] = []
            seen_coords: set[tuple[int, int]] = set()
            error_msg: str | None = None

            for spec in seat_specs:
                if ":" not in spec:
                    error_msg = f"ОШИБКА: неверный формат места '{spec}'"
                    break
                r_s, c_s = spec.split(":", 1)
                if not r_s.isdigit() or not c_s.isdigit():
                    error_msg = f"ОШИБКА: некорректные координаты места '{spec}'"
                    break
                r, c = int(r_s), int(c_s)
                if r < 1 or r > len(hall) or c < 1 or c > len(hall[r - 1]) or hall[r - 1][c - 1] == ".":
                    error_msg = f"ОШИБКА: ряд {r}, место {c} не существует"
                    break
                if (r, c) in seen_coords:
                    error_msg = f"ОШИБКА: ряд {r}, место {c} указано дважды"
                    break
                seen_coords.add((r, c))
                existing = sess.active_map.get((r, c))
                if existing is not None and existing.is_occupying(now):
                    error_msg = f"ОШИБКА: ряд {r}, место {c} уже забронировано"
                    break
                parsed_coords.append((r, c))

            if error_msg is not None:
                print(error_msg)
                continue

            for r, c in parsed_coords:
                price = PRICES[hall[r - 1][c - 1]]
                b = Booking(next_id, user, s_name, r, c, price, now)
                all_bookings[next_id] = b
                sess.bookings.append(b)
                sess.active_map[(r, c)] = b
                print(f"Бронь {next_id}: {user}, сеанс {s_name}, ряд {r}, место {c}, {price} руб. - УСПЕШНО")
                next_id += 1

        elif cmd == "pay":
            tokens = rest.split(None, 1)
            if len(tokens) < 2 or not tokens[0].isdigit():
                print("ОШИБКА: неверный формат команды pay")
                continue
            b_id = int(tokens[0])
            user = tokens[1].strip()
            b = all_bookings.get(b_id)
            if b is None:
                print(f"ОШИБКА: бронь {b_id} не найдена")
                continue
            if b.user != user:
                print("ОШИБКА: имя пользователя не совпадает")
                continue
            b.refresh(now)
            if b.status == "expired":
                print(f"ОШИБКА: бронь {b_id} истекла")
                continue
            if b.status == "cancelled":
                print(f"ОШИБКА: бронь {b_id} отменена")
                continue
            if b.status == "paid":
                print(f"ОШИБКА: бронь {b_id} уже оплачена")
                continue
            b.status = "paid"
            b.status_time = now
            print(f"Бронь {b_id} оплачена")

        elif cmd == "cancel":
            tokens = rest.split(None, 1)
            if len(tokens) < 2 or not tokens[0].isdigit():
                print("ОШИБКА: неверный формат команды cancel")
                continue
            b_id = int(tokens[0])
            user = tokens[1].strip()
            b = all_bookings.get(b_id)
            if b is None:
                print(f"ОШИБКА: бронь {b_id} не найдена")
                continue
            if b.user != user:
                print("ОШИБКА: имя пользователя не совпадает")
                continue
            b.refresh(now)
            if b.status == "expired":
                print(f"ОШИБКА: бронь {b_id} уже истекла")
                continue
            if b.status == "cancelled":
                print(f"ОШИБКА: бронь {b_id} уже отменена")
                continue
            b.status = "cancelled"
            b.status_time = now
            sess = sessions[b.session]
            if sess.active_map.get((b.row, b.seat)) is b:
                del sess.active_map[(b.row, b.seat)]
            print(f"Бронь {b_id} отменена")

        elif cmd == "show":
            if not rest or len(rest.split()) != 1:
                print("ОШИБКА: неверный формат команды show")
                continue
            if rest not in sessions:
                print(f"ОШИБКА: сеанс '{rest}' не найден")
                continue
            sess = sessions[rest]
            occ = {coord for coord, b in sess.active_map.items() if b.is_occupying(now)}
            print(format_hall(hall, occ))

        elif cmd == "free":
            if not rest or len(rest.split()) != 1:
                print("ОШИБКА: неверный формат команды free")
                continue
            if rest not in sessions:
                print(f"ОШИБКА: сеанс '{rest}' не найден")
                continue
            sess = sessions[rest]
            occ_count = sum(1 for b in sess.active_map.values() if b.is_occupying(now))
            print(f"Свободно мест: {total_seats - occ_count} из {total_seats}")

        elif cmd == "history":
            if not rest or len(rest.split()) != 1:
                print("ОШИБКА: неверный формат команды history")
                continue
            if rest not in sessions:
                print(f"ОШИБКА: сеанс '{rest}' не найден")
                continue
            sess = sessions[rest]
            if not sess.bookings:
                print("История пуста")
            else:
                for b in sess.bookings:
                    lbl = b.history_label(now)
                    print(f"  {fmt_time(b.created_at)} {b.user} \u2192 ряд {b.row}, место {b.seat} {lbl}")

        else:
            print(f"ОШИБКА: неизвестная команда '{cmd}'")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Ошибка: ожидается ровно один аргумент — путь к файлу зала", file=sys.stderr)
        return 2
    try:
        hall = load_hall(argv[1])
    except ValueError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1

    process_commands(hall)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

