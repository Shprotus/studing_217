#!/usr/bin/env python3
"""Задача 3. Система бронирования мест в кинозале.

Запуск:  python cinema.py ЗАЛ.txt
Команды читаются из стандартного ввода:
    time ЧЧ:ММ | session ИМЯ [ЧЧ:ММ] | book СЕАНС РЯД:МЕСТО[,РЯД:МЕСТО...] ИМЯ
    pay НОМЕР ИМЯ | cancel НОМЕР ИМЯ | show СЕАНС | free СЕАНС | history СЕАНС
"""
import re
import sys

PRICES = {"o": 300, "V": 600, "D": 300}   # цена места по символу из файла зала
AISLE = "."                               # проход: места нет
HOLD_MINUTES = 10                         # столько неоплаченная бронь держит место

TIME_RE = re.compile(r"([0-9]{2}):([0-9]{2})")
SEAT_RE = re.compile(r"([0-9]+):([0-9]+)")
NUMBER_RE = re.compile(r"[0-9]+")


class HallError(Exception):
    """Ошибка в файле зала."""


class CommandError(Exception):
    """Ошибка в команде: печатается как «ОШИБКА: ...», состояние не меняется."""


# ---------------------------------------------------------------------------
# Время
# ---------------------------------------------------------------------------
def parse_time(text):
    """«ЧЧ:ММ» -> минуты от начала суток или None, если запись неверная."""
    m = TIME_RE.fullmatch(text)
    if not m:
        return None
    hours, minutes = int(m.group(1)), int(m.group(2))
    if hours > 23 or minutes > 59:
        return None
    return hours * 60 + minutes


def format_time(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


# ---------------------------------------------------------------------------
# Зал
# ---------------------------------------------------------------------------
def load_hall(path):
    """Возвращает список рядов (строк из символов o, V, D и .)."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise HallError(f"не удалось прочитать файл зала «{path}»: {e.strerror or e}") from None
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HallError(f"файл зала «{path}» не в кодировке UTF-8") from None

    rows = []
    for line_no, raw in enumerate(text.split("\n"), 1):
        line = raw.strip()
        if not line:
            continue
        row_no = len(rows) + 1
        for position, ch in enumerate(line, 1):
            if ch != AISLE and ch not in PRICES:
                raise HallError(f"ряд {row_no} (строка {line_no} файла), место {position}: "
                                f"недопустимый символ «{ch}» (допустимы o, V, D и «.»)")
        rows.append(line)
    if not rows:
        raise HallError(f"в файле зала «{path}» нет ни одного ряда")
    if not any(ch != AISLE for row in rows for ch in row):
        raise HallError(f"в зале «{path}» нет ни одного места")
    return rows


# ---------------------------------------------------------------------------
# Брони и сеансы
# ---------------------------------------------------------------------------
class Booking:
    __slots__ = ("number", "user", "session", "row", "seat", "price", "created", "status", "closed_at")

    def __init__(self, number, user, session, row, seat, price, created):
        self.number = number
        self.user = user
        self.session = session
        self.row = row
        self.seat = seat
        self.price = price
        self.created = created      # минута создания брони
        self.status = "active"      # active / paid / cancelled
        self.closed_at = None       # минута отмены

    def state(self, now):
        """active, paid, cancelled или expired (неоплаченная бронь через 10 минут)."""
        if self.status == "active" and now >= self.created + HOLD_MINUTES:
            return "expired"
        return self.status

    def holds_seat(self, now):
        return self.state(now) in ("active", "paid")


class Session:
    def __init__(self, name, start):
        self.name = name
        self.start = start          # минута начала или None
        self.bookings = []          # брони сеанса по порядку создания
        self.holders = {}           # (ряд, место) -> последняя бронь на это место


# ---------------------------------------------------------------------------
# Кинотеатр: состояние и команды
# ---------------------------------------------------------------------------
class Cinema:
    def __init__(self, hall):
        self.hall = hall
        self.now = 0
        self.sessions = {}
        self.bookings = {}          # номер -> бронь (номера сквозные)
        self.total_seats = sum(1 for row in hall for ch in row if ch != AISLE)
        self.commands = {
            "time": self.cmd_time, "session": self.cmd_session, "book": self.cmd_book,
            "pay": self.cmd_pay, "cancel": self.cmd_cancel, "show": self.cmd_show,
            "free": self.cmd_free, "history": self.cmd_history,
        }

    def execute(self, line):
        """Выполняет команду и возвращает список строк ответа."""
        parts = line.split(None, 1)
        handler = self.commands.get(parts[0])
        if handler is None:
            raise CommandError(f"неизвестная команда «{parts[0]}»")
        return handler(parts[1].strip() if len(parts) > 1 else "")

    # -- вспомогательные --------------------------------------------------
    def find_session(self, name):
        session = self.sessions.get(name)
        if session is None:
            raise CommandError(f"сеанс «{name}» не найден")
        return session

    def single_session(self, args, command):
        names = args.split()
        if len(names) != 1:
            raise CommandError(f"формат команды: {command} СЕАНС")
        return self.find_session(names[0])

    def find_booking(self, args, command):
        """Разбирает «НОМЕР ИМЯ» и проверяет, что бронь есть и принадлежит этому имени."""
        parts = args.split(None, 1)
        if len(parts) != 2:
            raise CommandError(f"формат команды: {command} НОМЕР ИМЯ")
        number_text, user = parts[0], parts[1].strip()
        if not NUMBER_RE.fullmatch(number_text):
            raise CommandError(f"номер брони должен быть числом, получено «{number_text}»")
        booking = self.bookings.get(int(number_text))
        if booking is None:
            raise CommandError(f"бронь {number_text} не найдена")
        if booking.user != user:
            raise CommandError(f"бронь {booking.number} оформлена на другое имя")
        return booking

    # -- команды ------------------------------------------------------------
    def cmd_time(self, args):
        items = args.split()
        if len(items) != 1:
            raise CommandError("формат команды: time ЧЧ:ММ")
        moment = parse_time(items[0])
        if moment is None:
            raise CommandError(f"неверное время «{items[0]}» (нужно ЧЧ:ММ, 00:00-23:59)")
        if moment < self.now:
            raise CommandError(f"время нельзя вернуть назад: сейчас {format_time(self.now)}")
        self.now = moment
        return [f"Время: {format_time(moment)}"]

    def cmd_session(self, args):
        items = args.split()
        if len(items) not in (1, 2):
            raise CommandError("формат команды: session ИМЯ [ЧЧ:ММ]")
        name = items[0]
        start = None
        if len(items) == 2:
            start = parse_time(items[1])
            if start is None:
                raise CommandError(f"неверное время начала «{items[1]}» (нужно ЧЧ:ММ, 00:00-23:59)")
        if name in self.sessions:
            raise CommandError(f"сеанс «{name}» уже существует")
        self.sessions[name] = Session(name, start)
        if start is None:
            return [f"Сеанс {name} добавлен"]
        return [f"Сеанс {name} добавлен (начало в {format_time(start)})"]

    def parse_seats(self, text):
        """«3:5,3:6» -> [(3, 5), (3, 6)]; проверяет формат, повторы и существование мест."""
        seats = []
        for item in text.split(","):
            m = SEAT_RE.fullmatch(item)
            if not m:
                raise CommandError(f"неверное место «{item}» (нужно РЯД:МЕСТО)")
            row, seat = int(m.group(1)), int(m.group(2))
            if not (1 <= row <= len(self.hall)):
                raise CommandError(f"ряда {row} нет в зале")
            if not (1 <= seat <= len(self.hall[row - 1])) or self.hall[row - 1][seat - 1] == AISLE:
                raise CommandError(f"ряд {row}, место {seat}: такого места нет")
            if (row, seat) in seats:
                raise CommandError(f"ряд {row}, место {seat} указано дважды")
            seats.append((row, seat))
        return seats

    def cmd_book(self, args):
        parts = args.split(None, 2)
        if len(parts) != 3:
            raise CommandError("формат команды: book СЕАНС РЯД:МЕСТО[,РЯД:МЕСТО...] ИМЯ")
        session = self.find_session(parts[0])
        user = parts[2].strip()
        if session.start is not None and self.now >= session.start:
            raise CommandError(f"сеанс {session.name} уже начался (в {format_time(session.start)}), "
                               "бронировать нельзя")
        seats = self.parse_seats(parts[1])
        # групповая бронь - всё или ничего: сначала проверяем все места
        for row, seat in seats:
            holder = session.holders.get((row, seat))
            if holder is not None and holder.holds_seat(self.now):
                raise CommandError(f"ряд {row}, место {seat} уже забронировано")

        lines = []
        for row, seat in seats:
            price = PRICES[self.hall[row - 1][seat - 1]]
            booking = Booking(len(self.bookings) + 1, user, session.name, row, seat, price, self.now)
            self.bookings[booking.number] = booking
            session.bookings.append(booking)
            session.holders[(row, seat)] = booking
            lines.append(f"Бронь {booking.number}: {user}, сеанс {session.name}, ряд {row}, "
                         f"место {seat}, {price} руб. - УСПЕШНО")
        return lines

    def cmd_pay(self, args):
        booking = self.find_booking(args, "pay")
        state = booking.state(self.now)
        if state == "expired":
            raise CommandError(f"бронь {booking.number} истекла в "
                               f"{format_time(booking.created + HOLD_MINUTES)}, оплатить нельзя")
        if state != "active":
            raise CommandError(f"бронь {booking.number} уже {'оплачена' if state == 'paid' else 'отменена'}")
        booking.status = "paid"
        return [f"Бронь {booking.number} оплачена"]

    def cmd_cancel(self, args):
        booking = self.find_booking(args, "cancel")
        state = booking.state(self.now)
        if state == "expired":
            raise CommandError(f"бронь {booking.number} уже истекла, отменять нечего")
        if state == "cancelled":
            raise CommandError(f"бронь {booking.number} уже отменена")
        booking.status = "cancelled"
        booking.closed_at = self.now
        return [f"Бронь {booking.number} отменена"]

    def cmd_show(self, args):
        session = self.single_session(args, "show")
        rows = self.hall
        label_width = len(f"Ряд {len(rows)}: ")
        width = max(len(row) for row in rows)
        lines = [(" " * label_width + "".join(str(i).ljust(3) for i in range(1, width + 1))).rstrip()]
        for r, row in enumerate(rows, 1):
            cells = ""
            for s, ch in enumerate(row, 1):
                if ch == AISLE:
                    symbol = " "
                else:
                    holder = session.holders.get((r, s))
                    symbol = "x" if holder is not None and holder.holds_seat(self.now) else ch
                cells += symbol.ljust(3)
            lines.append((f"Ряд {r}: ".ljust(label_width) + cells).rstrip())
        return lines

    def cmd_free(self, args):
        session = self.single_session(args, "free")
        taken = sum(1 for b in session.holders.values() if b.holds_seat(self.now))
        return [f"Свободно мест: {self.total_seats - taken} из {self.total_seats}"]

    def cmd_history(self, args):
        session = self.single_session(args, "history")
        if not session.bookings:
            return ["История пуста"]
        lines = []
        for b in session.bookings:
            state = b.state(self.now)
            if state == "paid":
                note = "оплачено"
            elif state == "cancelled":
                note = f"отменено в {format_time(b.closed_at)}"
            elif state == "expired":
                note = f"истекло в {format_time(b.created + HOLD_MINUTES)}"
            else:
                note = "активно"
            lines.append(f"  {format_time(b.created)} {b.user} → ряд {b.row}, место {b.seat} ({note})")
        return lines


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    if len(argv) != 2:
        print("Ошибка: ожидается один аргумент - файл зала", file=sys.stderr)
        print("Использование: python cinema.py ЗАЛ.txt", file=sys.stderr)
        return 2
    try:
        cinema = Cinema(load_hall(argv[1]))
    except HallError as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        return 1

    out = sys.stdout.buffer
    interactive = sys.stdin.isatty()
    try:
        for raw in sys.stdin.buffer:
            line = raw.decode("utf-8", "replace").strip()
            if not line:
                continue
            try:
                lines = cinema.execute(line)
            except CommandError as e:
                lines = [f"ОШИБКА: {e}"]
            out.write(("\n".join(lines) + "\n").encode("utf-8"))
            if interactive:
                out.flush()
        out.flush()
    except BrokenPipeError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
