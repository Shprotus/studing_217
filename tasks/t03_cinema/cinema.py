"""Задача 3. Система бронирования мест в кинозале."""

import heapq
import re
import sys

TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")
SEAT_RE = re.compile(r"^(\d+):(\d+)$")
PRICES = {"o": 300, "V": 600, "D": 300}


class ArgError(Exception):
    pass


class HallError(Exception):
    pass


def format_time(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def parse_time(text):
    match = TIME_RE.match(text)
    if not match:
        return None
    hours = int(match.group(1))
    minutes = int(match.group(2))
    if hours > 23 or minutes > 59:
        return None
    return hours * 60 + minutes


class Booking:
    def __init__(self, number, session, user, row, seat, price, created):
        self.number = number
        self.session = session
        self.user = user
        self.row = row
        self.seat = seat
        self.price = price
        self.created = created
        self.status = "active"
        self.finished_at = None


class Hall:
    """Схема кинозала."""

    def __init__(self, rows):
        self.rows = rows
        self.total_seats = sum(1 for row in rows for ch in row if ch != ".")
        self.columns = max(len(row) for row in rows)

    def seat_char(self, row, seat):
        """Символ места или None, если места нет."""
        if row < 1 or row > len(self.rows):
            return None
        current = self.rows[row - 1]
        if seat < 1 or seat > len(current):
            return None
        ch = current[seat - 1]
        if ch == ".":
            return None
        return ch


def read_hall(path):
    try:
        with open(path, encoding="utf-8-sig") as file:
            text = file.read()
    except FileNotFoundError:
        raise HallError(f"файл {path} не найден")
    except OSError as error:
        raise HallError(f"не удалось прочитать файл {path}: {error}")
    except UnicodeDecodeError:
        raise HallError(f"файл {path} не в кодировке UTF-8")
    rows = []
    for line_no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        for ch in line:
            if ch not in "oVD.":
                raise HallError(f"строка {line_no}, ряд {len(rows) + 1}: недопустимый символ {ch!r}")
        rows.append(line)
    if not rows:
        raise HallError("зал пуст: нет ни одного ряда")
    hall = Hall(rows)
    if hall.total_seats == 0:
        raise HallError("в зале нет мест")
    return hall


class Session:
    def __init__(self, name, start=None):
        self.name = name
        self.start = start
        self.bookings = []
        self.occupied = {}   # (ряд, место) -> Booking


class Cinema:
    def __init__(self, hall):
        self.hall = hall
        self.now = 0
        self.sessions = {}
        self.bookings = []
        self.expiry_heap = []

    def expire(self):
        while self.expiry_heap and self.expiry_heap[0][0] <= self.now:
            finish, _, booking = heapq.heappop(self.expiry_heap)
            if booking.status == "active":
                booking.status = "expired"
                booking.finished_at = booking.created + 10
                session = self.sessions[booking.session]
                seat = (booking.row, booking.seat)
                if session.occupied.get(seat) is booking:
                    del session.occupied[seat]

    def handle(self, line):
        parts = line.split(None, 3)
        command = parts[0]
        self.expire()
        if command == "time":
            return self.cmd_time(line)
        if command == "session":
            return self.cmd_session(line)
        if command == "book":
            return self.cmd_book(line)
        if command == "pay":
            return self.cmd_pay(line)
        if command == "cancel":
            return self.cmd_cancel(line)
        if command == "show":
            return self.cmd_show(line)
        if command == "free":
            return self.cmd_free(line)
        if command == "history":
            return self.cmd_history(line)
        return "ОШИБКА: неизвестная команда"

    def cmd_time(self, line):
        tokens = line.split()
        if len(tokens) != 2:
            return "ОШИБКА: команда time требует время в формате ЧЧ:ММ"
        value = parse_time(tokens[1])
        if value is None:
            return f"ОШИБКА: неверное время {tokens[1]}"
        if value < self.now:
            return "ОШИБКА: время не может идти назад"
        self.now = value
        return f"Время: {format_time(self.now)}"

    def cmd_session(self, line):
        tokens = line.split()
        if len(tokens) < 2 or len(tokens) > 3:
            return "ОШИБКА: команда session требует имя и, возможно, время начала"
        name = tokens[1]
        start = None
        if len(tokens) == 3:
            start = parse_time(tokens[2])
            if start is None:
                return f"ОШИБКА: неверное время начала сеанса {tokens[2]}"
        if name in self.sessions:
            return f"ОШИБКА: сеанс {name} уже существует"
        self.sessions[name] = Session(name, start)
        if start is None:
            return f"Сеанс {name} добавлен"
        return f"Сеанс {name} добавлен (начало в {format_time(start)})"

    def parse_seats(self, text):
        tokens = text.split(",")
        seats = []
        seen = []
        for token in tokens:
            match = SEAT_RE.match(token)
            if not match:
                raise ValueError(f"неверное место {token}")
            row, seat = int(match.group(1)), int(match.group(2))
            pair = (row, seat)
            if pair in seen:
                raise ValueError(f"место {row}:{seat} указано дважды")
            seen.append(pair)
            seats.append(pair)
        return seats

    def cmd_book(self, line):
        parts = line.split(None, 3)
        if len(parts) < 4:
            return "ОШИБКА: команда book требует сеанс, места и имя"
        session_name = parts[1]
        seats_text = parts[2]
        user = parts[3].strip()
        if not user:
            return "ОШИБКА: не указано имя пользователя"
        session = self.sessions.get(session_name)
        if session is None:
            return f"ОШИБКА: сеанс {session_name} не найден"
        if session.start is not None and self.now >= session.start:
            return f"ОШИБКА: сеанс {session_name} уже начался"
        try:
            seats = self.parse_seats(seats_text)
        except ValueError as error:
            return f"ОШИБКА: {error}"
        if not seats:
            return "ОШИБКА: не указаны места"
        for row, seat in seats:
            ch = self.hall.seat_char(row, seat)
            if ch is None:
                return f"ОШИБКА: места {row}:{seat} не существует"
            if (row, seat) in session.occupied:
                return f"ОШИБКА: ряд {row}, место {seat} уже забронировано"
        answers = []
        for row, seat in seats:
            ch = self.hall.seat_char(row, seat)
            price = PRICES[ch]
            number = len(self.bookings) + 1
            booking = Booking(number, session_name, user, row, seat, price, self.now)
            self.bookings.append(booking)
            session.bookings.append(booking)
            session.occupied[(row, seat)] = booking
            heapq.heappush(self.expiry_heap, (self.now + 10, number, booking))
            answers.append(
                f"Бронь {number}: {user}, сеанс {session_name}, ряд {row}, место {seat}, "
                f"{price} руб. - УСПЕШНО"
            )
        return "\n".join(answers)

    def find_booking(self, number_text):
        if not number_text.isdigit():
            return None
        number = int(number_text)
        if number < 1 or number > len(self.bookings):
            return None
        return self.bookings[number - 1]

    def cmd_pay(self, line):
        parts = line.split(None, 2)
        if len(parts) < 3 or not parts[2].strip():
            return "ОШИБКА: команда pay требует номер брони и имя"
        booking = self.find_booking(parts[1])
        if booking is None:
            return f"ОШИБКА: бронь {parts[1]} не найдена"
        if booking.status != "active":
            return "ОШИБКА: бронь нельзя оплатить в текущем состоянии"
        if booking.user != parts[2].strip():
            return "ОШИБКА: имя не совпадает с владельцем брони"
        booking.status = "paid"
        return f"Бронь {booking.number} оплачена"

    def cmd_cancel(self, line):
        parts = line.split(None, 2)
        if len(parts) < 3 or not parts[2].strip():
            return "ОШИБКА: команда cancel требует номер брони и имя"
        booking = self.find_booking(parts[1])
        if booking is None:
            return f"ОШИБКА: бронь {parts[1]} не найдена"
        if booking.status not in ("active", "paid"):
            return "ОШИБКА: бронь нельзя отменить в текущем состоянии"
        if booking.user != parts[2].strip():
            return "ОШИБКА: имя не совпадает с владельцем брони"
        booking.status = "cancelled"
        booking.finished_at = self.now
        session = self.sessions[booking.session]
        seat = (booking.row, booking.seat)
        if session.occupied.get(seat) is booking:
            del session.occupied[seat]
        return f"Бронь {booking.number} отменена"

    def get_session(self, line, command):
        tokens = line.split()
        if len(tokens) != 2:
            return None, f"ОШИБКА: команда {command} требует название сеанса"
        session = self.sessions.get(tokens[1])
        if session is None:
            return None, f"ОШИБКА: сеанс {tokens[1]} не найден"
        return session, None

    def cmd_show(self, line):
        session, error = self.get_session(line, "show")
        if error:
            return error
        label_width = len(f"Ряд {len(self.hall.rows)}: ")
        header = "".join(f"{i:<3}" for i in range(1, self.hall.columns + 1)).rstrip()
        output = [" " * label_width + header]
        for row_no, row in enumerate(self.hall.rows, 1):
            cells = []
            for seat_no, ch in enumerate(row, 1):
                if ch == ".":
                    cells.append("   ")
                elif (row_no, seat_no) in session.occupied:
                    cells.append("x  ")
                else:
                    cells.append(ch + "  ")
            label = f"Ряд {row_no}: ".ljust(label_width)
            output.append((label + "".join(cells)).rstrip())
        return "\n".join(output)

    def cmd_free(self, line):
        session, error = self.get_session(line, "free")
        if error:
            return error
        occupied = 0
        for (row, seat), booking in session.occupied.items():
            if booking.status in ("active", "paid"):
                occupied += 1
        free = self.hall.total_seats - occupied
        return f"Свободно мест: {free} из {self.hall.total_seats}"

    def cmd_history(self, line):
        session, error = self.get_session(line, "history")
        if error:
            return error
        if not session.bookings:
            return "История пуста"
        lines = []
        for booking in session.bookings:
            if booking.status == "active":
                status = "активно"
            elif booking.status == "paid":
                status = "оплачено"
            elif booking.status == "cancelled":
                status = f"отменено в {format_time(booking.finished_at)}"
            else:
                status = f"истекло в {format_time(booking.created + 10)}"
            lines.append(
                f"  {format_time(booking.created)} {booking.user} → ряд {booking.row}, "
                f"место {booking.seat} ({status})"
            )
        return "\n".join(lines)


def main():
    args = sys.argv[1:]
    if len(args) != 1:
        print("Ошибка: ожидается один аргумент - файл со схемой зала", file=sys.stderr)
        return 2
    try:
        hall = read_hall(args[0])
    except HallError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    cinema = Cinema(hall)
    output = []
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        output.append(cinema.handle(line))
    if output:
        sys.stdout.write("\n".join(output) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
