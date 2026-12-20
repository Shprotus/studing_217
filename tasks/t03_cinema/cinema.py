"""Система бронирования мест в кинозале.

Запуск: python cinema.py ЗАЛ.txt
Команды читаются из стандартного ввода: time, session, book, pay, cancel, show, free, history.
"""
import heapq
import re
import sys

HOLD_MINUTES = 10
MINUTES_IN_DAY = 1440
PRICES = {"o": 300, "D": 300, "V": 600}
HALL_SYMBOLS = "oVD."
TIME_RE = re.compile(r"^([01][0-9]|2[0-3]):([0-5][0-9])$")
NUMBER_RE = re.compile(r"^[0-9]+$")
SEAT_RE = re.compile(r"^([0-9]+):([0-9]+)$")


class HallError(ValueError):
    """Ошибка в файле зала."""


class UsageError(ValueError):
    """Неверные аргументы командной строки."""


class CommandError(ValueError):
    """Ошибка в команде пользователя: состояние не меняется."""


def parse_clock(text):
    """Время ЧЧ:ММ в минутах от начала суток."""
    match = TIME_RE.match(text)
    if match is None:
        raise CommandError(f"неверное время '{text}' (нужен формат ЧЧ:ММ, от 00:00 до 23:59)")
    return int(match.group(1)) * 60 + int(match.group(2))


def format_clock(minutes):
    """Минуты в текст ЧЧ:ММ (сутки по кругу)."""
    minutes %= MINUTES_IN_DAY
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


class Hall:
    """Схема зала: ряды строк из символов o, V, D и «.» (проход)."""

    def __init__(self, rows):
        self.rows = rows
        self.width = max(len(row) for row in rows)
        self.total = sum(len(row) - row.count(".") for row in rows)

    def kind(self, row, seat):
        """Символ места или None, если такого места нет (в том числе проход)."""
        if not 1 <= row <= len(self.rows) or not 1 <= seat <= len(self.rows[row - 1]):
            return None
        symbol = self.rows[row - 1][seat - 1]
        return None if symbol == "." else symbol


def parse_hall(text):
    """Разбирает файл зала; пустые строки и пробелы по краям пропускаются."""
    rows = []
    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            continue
        for symbol in line:
            if symbol not in HALL_SYMBOLS:
                raise HallError(f"ряд {len(rows) + 1}: недопустимый символ {symbol!r} (допустимы o, V, D и «.»)")
        rows.append(line)
    if not rows:
        raise HallError("файл зала пуст")
    hall = Hall(rows)
    if hall.total == 0:
        raise HallError("в зале нет ни одного места")
    return hall


def load_hall(path):
    try:
        with open(path, encoding="utf-8-sig") as source:
            return parse_hall(source.read())
    except UnicodeDecodeError:
        raise HallError(f"файл {path} не в кодировке UTF-8") from None
    except OSError:
        raise HallError(f"не удалось открыть файл {path}") from None


class Booking:
    """Бронь одного места."""

    def __init__(self, number, user, session, row, seat, price, created):
        self.number = number
        self.user = user
        self.session = session
        self.row = row
        self.seat = seat
        self.price = price
        self.created = created
        self.state = "active"       # active, paid, cancelled
        self.changed = created      # момент отмены

    @property
    def expires(self):
        return self.created + HOLD_MINUTES

    def is_expired(self, now):
        return self.state == "active" and now >= self.expires

    def holds_seat(self, now):
        """Место занято: бронь оплачена или ещё не истекла."""
        return self.state == "paid" or (self.state == "active" and now < self.expires)

    def status_text(self, now):
        if self.state == "paid":
            return "оплачено"
        if self.state == "cancelled":
            return f"отменено в {format_clock(self.changed)}"
        if self.is_expired(now):
            return f"истекло в {format_clock(self.expires)}"
        return "активно"


class Session:
    """Сеанс: название, необязательное начало и брони мест."""

    def __init__(self, name, start):
        self.name = name
        self.start = start
        self.bookings = []
        self.seats = {}   # (ряд, место) -> последняя бронь этого места
        self.taken = 0    # сколько мест занято сейчас (оплачено или бронь не истекла)


class Cinema:
    """Состояние программы: зал, часы, сеансы и брони."""

    def __init__(self, hall):
        self.hall = hall
        self.now = 0
        self.sessions = {}
        self.bookings = []
        self.expiry = []  # очередь (момент истечения, номер брони)

    def get_session(self, name):
        session = self.sessions.get(name)
        if session is None:
            raise CommandError(f"сеанс {name} не найден")
        return session

    def is_taken(self, session, row, seat, now):
        booking = session.seats.get((row, seat))
        return booking is not None and booking.holds_seat(now)

    def find_booking(self, number_text, user):
        if NUMBER_RE.match(number_text) is None:
            raise CommandError(f"неверный номер брони '{number_text}'")
        number = int(number_text)
        if not 1 <= number <= len(self.bookings):
            raise CommandError(f"бронь {number} не найдена")
        booking = self.bookings[number - 1]
        if booking.user != user:
            raise CommandError(f"бронь {number} оформлена на другого пользователя")
        return booking

    def release_expired(self):
        """Освобождает места неоплаченных броней, срок которых вышел."""
        while self.expiry and self.expiry[0][0] <= self.now:
            booking = self.bookings[heapq.heappop(self.expiry)[1] - 1]
            if booking.state == "active":
                self.sessions[booking.session].taken -= 1

    def do_time(self, args):
        if len(args) != 1:
            raise CommandError("команда time: нужно одно значение ЧЧ:ММ")
        moment = parse_clock(args[0])
        if moment < self.now:
            raise CommandError(f"время нельзя вернуть назад (сейчас {format_clock(self.now)})")
        self.now = moment
        self.release_expired()
        return [f"Время: {format_clock(moment)}"]

    def do_session(self, args):
        if not 1 <= len(args) <= 2:
            raise CommandError("команда session: нужно ИМЯ и, возможно, время начала ЧЧ:ММ")
        name = args[0]
        start = parse_clock(args[1]) if len(args) == 2 else None
        if name in self.sessions:
            raise CommandError(f"сеанс {name} уже существует")
        self.sessions[name] = Session(name, start)
        suffix = "" if start is None else f" (начало в {format_clock(start)})"
        return [f"Сеанс {name} добавлен{suffix}"]

    def parse_seats(self, token):
        """Список мест (ряд, место) из «Р:М,Р:М»; все места должны существовать и не повторяться."""
        seats = []
        for piece in token.split(","):
            match = SEAT_RE.match(piece)
            if match is None:
                raise CommandError(f"неверный формат места '{piece}' (нужно РЯД:МЕСТО)")
            row, seat = int(match.group(1)), int(match.group(2))
            if self.hall.kind(row, seat) is None:
                raise CommandError(f"ряд {row}, место {seat} не существует")
            if (row, seat) in seats:
                raise CommandError(f"ряд {row}, место {seat} указано дважды")
            seats.append((row, seat))
        return seats

    def do_book(self, line):
        parts = line.split(None, 3)
        if len(parts) < 4:
            raise CommandError("команда book: нужно СЕАНС РЯД:МЕСТО[,РЯД:МЕСТО…] ИМЯ")
        session = self.get_session(parts[1])
        if session.start is not None and self.now >= session.start:
            raise CommandError(f"сеанс {session.name} уже начался (начало в {format_clock(session.start)})")
        seats = self.parse_seats(parts[2])
        user = parts[3]
        for row, seat in seats:
            if self.is_taken(session, row, seat, self.now):
                raise CommandError(f"ряд {row}, место {seat} уже забронировано")
        answer = []
        for row, seat in seats:
            price = PRICES[self.hall.kind(row, seat)]
            booking = Booking(len(self.bookings) + 1, user, session.name, row, seat, price, self.now)
            self.bookings.append(booking)
            session.bookings.append(booking)
            session.seats[(row, seat)] = booking
            session.taken += 1
            heapq.heappush(self.expiry, (booking.expires, booking.number))
            answer.append(f"Бронь {booking.number}: {user}, сеанс {session.name}, ряд {row}, место {seat}, "
                          f"{price} руб. - УСПЕШНО")
        return answer

    def do_change(self, line, command):
        """Команды pay и cancel: НОМЕР ИМЯ."""
        parts = line.split(None, 2)
        if len(parts) < 3:
            raise CommandError(f"команда {command}: нужно НОМЕР ИМЯ")
        booking = self.find_booking(parts[1], parts[2])
        if booking.state == "cancelled":
            raise CommandError(f"бронь {booking.number} уже отменена")
        if booking.is_expired(self.now):
            raise CommandError(f"бронь {booking.number} истекла в {format_clock(booking.expires)}")
        if command == "pay":
            if booking.state == "paid":
                raise CommandError(f"бронь {booking.number} уже оплачена")
            booking.state = "paid"
            return [f"Бронь {booking.number} оплачена"]
        booking.state = "cancelled"
        booking.changed = self.now
        self.sessions[booking.session].taken -= 1
        return [f"Бронь {booking.number} отменена"]

    def session_arg(self, args, command):
        if len(args) != 1:
            raise CommandError(f"команда {command}: нужно название сеанса")
        return self.get_session(args[0])

    def do_show(self, args):
        session = self.session_arg(args, "show")
        label_width = len(f"Ряд {len(self.hall.rows)}: ")
        lines = [(" " * label_width + "".join(f"{number:<3}" for number in range(1, self.hall.width + 1))).rstrip()]
        for number, row in enumerate(self.hall.rows, 1):
            cells = []
            for seat, symbol in enumerate(row, 1):
                if symbol == ".":
                    cells.append(" ")
                elif self.is_taken(session, number, seat, self.now):
                    cells.append("x")
                else:
                    cells.append(symbol)
            lines.append((f"Ряд {number}: ".ljust(label_width) + "".join(f"{cell:<3}" for cell in cells)).rstrip())
        return lines

    def do_free(self, args):
        session = self.session_arg(args, "free")
        return [f"Свободно мест: {self.hall.total - session.taken} из {self.hall.total}"]

    def do_history(self, args):
        session = self.session_arg(args, "history")
        if not session.bookings:
            return ["История пуста"]
        return [f"  {format_clock(b.created)} {b.user} → ряд {b.row}, место {b.seat} ({b.status_text(self.now)})"
                for b in session.bookings]

    def execute(self, raw):
        """Выполняет одну команду; возвращает строки ответа (пустая строка команды - пустой список)."""
        line = raw.strip()
        if not line:
            return []
        parts = line.split()
        command, args = parts[0], parts[1:]
        try:
            if command == "time":
                return self.do_time(args)
            if command == "session":
                return self.do_session(args)
            if command == "book":
                return self.do_book(line)
            if command in ("pay", "cancel"):
                return self.do_change(line, command)
            if command == "show":
                return self.do_show(args)
            if command == "free":
                return self.do_free(args)
            if command == "history":
                return self.do_history(args)
            raise CommandError(f"неизвестная команда '{command}'")
        except CommandError as error:
            return [f"ОШИБКА: {error}"]


def main(argv):
    if len(argv) != 1:
        print("Ошибка: нужно указать один аргумент - файл зала. Запуск: python cinema.py ЗАЛ.txt", file=sys.stderr)
        return 2
    try:
        hall = load_hall(argv[0])
    except HallError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    cinema = Cinema(hall)
    for raw in sys.stdin:
        for answer in cinema.execute(raw):
            sys.stdout.write(answer + "\n")
    return 0


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        code = main(sys.argv[1:])
        sys.stdout.flush()
    except BrokenPipeError:
        code = 0
    sys.exit(code)
