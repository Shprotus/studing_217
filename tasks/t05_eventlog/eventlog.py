"""Задача 5. Анализатор дневника событий."""

import os
import re
import sys
from datetime import datetime, timedelta

LINE_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2}):(\d{2})"
    r"(Z|[+-]\d{2}:?\d{2})?"
    r"[ \t]*(?P<sep>[|;\t])[ \t]*(?P<kind>[A-Za-z][A-Za-z0-9_]*)[ \t]*"
    r"(?:(?P=sep)(?P<desc>.*))?$"
)
TZ_RE = re.compile(r"^([+-])(\d{2}):?(\d{2})$")
VALID_BUCKETS = [b for b in range(1, 1441) if 1440 % b == 0]


class ArgError(Exception):
    pass


class FileError(Exception):
    pass


def group_digits(number):
    return f"{number:,}".replace(",", " ")


def plural_events(number):
    if number % 10 == 1 and number % 100 != 11:
        return "событие"
    if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        return "события"
    return "событий"


def plural_errors(number):
    if number % 10 == 1 and number % 100 != 11:
        return "ошибка"
    if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        return "ошибки"
    return "ошибок"


def format_size(size):
    if size < 1024:
        return f"{size} Б"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} КБ"
    return f"{size / (1024 * 1024):.1f} МБ"


def parse_args(argv):
    path = None
    bucket = 60
    gap = 30
    bucket_given = False
    gap_given = False
    i = 0
    while i < len(argv):
        token = argv[i]
        if token in ("--bucket", "--gap"):
            if i + 1 >= len(argv):
                raise ArgError(f"у параметра {token} нет значения")
            value = argv[i + 1]
            if not value.isdigit():
                raise ArgError(f"параметр {token} должен быть целым числом")
            number = int(value)
            if token == "--bucket":
                if bucket_given:
                    raise ArgError("параметр --bucket указан несколько раз")
                if number not in VALID_BUCKETS:
                    raise ArgError("интервал --bucket должен делить сутки без остатка")
                bucket = number
                bucket_given = True
            else:
                if gap_given:
                    raise ArgError("параметр --gap указан несколько раз")
                gap = number
                gap_given = True
            i += 2
        elif token.startswith("--"):
            raise ArgError(f"неизвестный параметр {token}")
        else:
            if path is not None:
                raise ArgError("указано больше одного файла")
            path = token
            i += 1
    if path is None:
        raise ArgError("не указан файл журнала")
    return path, bucket, gap


def parse_line(raw):
    """Разбирает строку журнала. Возвращает (время, тип, описание) или None."""
    match = LINE_RE.match(raw)
    if not match:
        return None
    year, month, day, hour, minute, second = (int(match.group(k)) for k in range(1, 7))
    try:
        moment = datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None
    tz = match.group(7)
    if tz and tz != "Z":
        tzm = TZ_RE.match(tz)
        if not tzm:
            return None
        sign = tzm.group(1)
        tz_hours = int(tzm.group(2))
        tz_minutes = int(tzm.group(3))
        if tz_hours > 14 or tz_minutes > 59:
            return None
        shift = timedelta(hours=tz_hours, minutes=tz_minutes)
        if sign == "+":
            moment -= shift
        else:
            moment += shift
    kind = match.group("kind").upper()
    description = (match.group("desc") or "").strip()
    return moment, kind, description


def extract_codes(description):
    """Достаёт значения поля code из описания."""
    fields = []
    current = []
    quoted = False
    for ch in description:
        if ch == '"':
            quoted = not quoted
            current.append(ch)
        elif ch == "," and not quoted:
            fields.append("".join(current))
            current = []
        else:
            current.append(ch)
    if current:
        fields.append("".join(current))
    codes = []
    for field in fields:
        if "=" not in field:
            continue
        key, value = field.split("=", 1)
        if key.strip().lower() != "code":
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
            value = value[1:-1]
        if value:
            codes.append(value)
    return codes


def format_stamp(moment, with_date):
    if with_date:
        return moment.strftime("%Y-%m-%d %H:%M:%S")
    return moment.strftime("%H:%M:%S")


def format_peak(start, bucket, with_date):
    end = start + timedelta(minutes=bucket)
    if with_date:
        return f"{start:%Y-%m-%d %H:%M}–{end:%H:%M}"
    return f"{start:%H:%M}–{end:%H:%M}"


def analyze(path, bucket, gap):
    try:
        size = os.path.getsize(path)
        file = open(path, "rb")
    except FileNotFoundError:
        raise FileError(f"файл {path} не найден")
    except OSError as error:
        raise FileError(f"не удалось открыть файл {path}: {error}")

    total_lines = 0
    parsed = 0
    broken = 0
    broken_examples = []
    out_of_order = 0
    type_order = []
    type_counts = {}
    bucket_counts = {}
    first_bucket = None
    last_bucket = None
    max_moment = None
    gaps = []
    current_series = None
    series_list = []
    event_dates = set()

    def close_series():
        nonlocal current_series
        if current_series is not None:
            if current_series["count"] >= 3:
                series_list.append(current_series)
            current_series = None

    with file:
        for line_no, raw_bytes in enumerate(file, 1):
            try:
                raw = raw_bytes.decode("utf-8", "replace")
            except Exception:
                raw = raw_bytes.decode("utf-8", "replace")
            raw = raw.rstrip("\r\n")
            if line_no == 1:
                raw = raw.lstrip("\ufeff")
            text = raw.strip()
            if not text:
                continue
            total_lines += 1
            result = parse_line(text)
            if result is None:
                broken += 1
                if len(broken_examples) < 10:
                    broken_examples.append((line_no, raw))
                continue
            moment, kind, description = result
            parsed += 1
            event_dates.add(moment.date())
            if kind not in type_counts:
                type_counts[kind] = 0
                type_order.append(kind)
            type_counts[kind] += 1

            # Интервал для пиков активности.
            midnight = moment.replace(hour=0, minute=0, second=0, microsecond=0)
            minutes_from_midnight = moment.hour * 60 + moment.minute
            bucket_start = midnight + timedelta(minutes=(minutes_from_midnight // bucket) * bucket)
            bucket_counts[bucket_start] = bucket_counts.get(bucket_start, 0) + 1
            if first_bucket is None or bucket_start < first_bucket:
                first_bucket = bucket_start
            if last_bucket is None or bucket_start > last_bucket:
                last_bucket = bucket_start

            # Порядок событий и подозрительные промежутки.
            if max_moment is None:
                max_moment = moment
            elif moment > max_moment:
                difference = moment - max_moment
                if difference > timedelta(minutes=gap):
                    minutes = int(difference.total_seconds() // 60)
                    gaps.append((max_moment, moment, minutes))
                max_moment = moment
            elif moment < max_moment:
                out_of_order += 1

            # Серии ошибок.
            if kind == "ERROR":
                if current_series is None:
                    current_series = {
                        "first": moment,
                        "last": moment,
                        "count": 0,
                        "codes": set(),
                    }
                current_series["last"] = moment
                current_series["count"] += 1
                for code in extract_codes(description):
                    current_series["codes"].add(code)
            else:
                close_series()
    close_series()

    with_date = len(event_dates) > 1
    filename = os.path.basename(path)
    lines = [
        f"Отчёт по файлу {filename}:",
        f"  Размер файла: {format_size(size)}",
        f"  Всего строк: {group_digits(total_lines)}",
        f"  Успешно разобрано: {group_digits(parsed)}",
    ]
    if broken:
        lines.append(f"  Битых строк: {group_digits(broken)} (пропущены)")
    else:
        lines.append("  Битых строк: 0")
    if out_of_order:
        lines.append(f"  Записано не по порядку времени: {group_digits(out_of_order)}")
    lines.append("")
    if broken_examples:
        lines.append("Примеры битых строк:")
        for line_no, text in broken_examples:
            lines.append(f"  строка {line_no}: {text}")
        lines.append("")

    lines.append("Статистика по типам событий:")
    if not type_order:
        lines.append("  нет событий")
    else:
        max_name = max(len(name) for name in type_order)
        count_texts = [group_digits(type_counts[name]) for name in type_order]
        max_count = max(len(text) for text in count_texts)
        for name in type_order:
            count = type_counts[name]
            text = group_digits(count)
            percent = count / parsed * 100
            lines.append(
                f"  {name.ljust(max_name + 2)}: {text.rjust(max_count)} ({percent:.1f}%)"
            )

    lines.append("")
    lines.append("Пики активности:")
    if not bucket_counts:
        lines.append("  нет данных")
    else:
        bucket_count = int((last_bucket - first_bucket).total_seconds() // (bucket * 60)) + 1
        best_start = first_bucket
        best_value = bucket_counts.get(first_bucket, 0)
        worst_start = first_bucket
        worst_value = best_value
        for index in range(bucket_count):
            start = first_bucket + timedelta(minutes=bucket * index)
            value = bucket_counts.get(start, 0)
            if value > best_value:
                best_value = value
                best_start = start
            if value < worst_value:
                worst_value = value
                worst_start = start
        average = parsed / bucket_count
        lines.append(
            f"  Максимальная нагрузка: {format_peak(best_start, bucket, with_date)} "
            f"({group_digits(best_value)} {plural_events(best_value)})"
        )
        lines.append(
            f"  Минимальная нагрузка: {format_peak(worst_start, bucket, with_date)} "
            f"({group_digits(worst_value)} {plural_events(worst_value)})"
        )
        lines.append(f"  Среднее за {bucket} мин: {average:.1f}")

    lines.append("")
    lines.append(f"Подозрительные промежутки (более {gap} мин без событий):")
    if not gaps:
        lines.append("  не обнаружено")
    else:
        for start, end, minutes in gaps:
            lines.append(
                f"  {format_stamp(start, with_date)} – {format_stamp(end, with_date)} "
                f"({minutes} мин)"
            )

    lines.append("")
    lines.append("Серии ошибок:")
    if not series_list:
        lines.append("  не обнаружено")
    else:
        for series in series_list:
            codes = sorted(series["codes"])
            text = (
                f"  {format_stamp(series['first'], with_date)}–"
                f"{format_stamp(series['last'], with_date)}: "
                f"{series['count']} {plural_errors(series['count'])} подряд"
            )
            if codes:
                text += f" (code={', '.join(codes)})"
            text += " - ВОЗМОЖНЫЙ СБОЙ"
            lines.append(text)
    return lines


def main():
    try:
        path, bucket, gap = parse_args(sys.argv[1:])
    except ArgError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 2
    try:
        lines = analyze(path, bucket, gap)
    except FileError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
