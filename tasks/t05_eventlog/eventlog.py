import os
import re
import sys
from datetime import date, datetime, timedelta

LINE = re.compile(
    r"(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})[ T]"
    r"(?P<hour>\d{2}):(?P<minute>\d{2}):(?P<second>\d{2})"
    r"(?P<zone>Z|[+-]\d{2}:?\d{2})?"
    r"[ \t]*(?P<sep>[|;\t])[ \t]*"
    r"(?P<kind>[A-Za-z][A-Za-z0-9_]*)"
    r"[ \t]*(?:(?P=sep)(?P<text>.*))?"
)
CODE = re.compile(r'(?:^|,)\s*code\s*=\s*(?:"([^"]*)"|([^,]*))')


def parse_args(args):
    path = None
    bucket = 60
    gap = 30
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ("--bucket", "--gap"):
            if i + 1 >= len(args):
                raise ValueError(f"у параметра {arg} нет значения")
            value = args[i + 1]
            if not re.fullmatch(r"[0-9]+", value):
                raise ValueError(f"{arg}: «{value}» - нужно целое число минут")
            if arg == "--bucket":
                bucket = int(value)
                if bucket < 1 or 1440 % bucket != 0:
                    raise ValueError(f"--bucket: «{value}» - сутки должны делиться на него без остатка")
            else:
                gap = int(value)
            i += 2
        elif arg.startswith("--"):
            raise ValueError(f"неизвестный параметр «{arg}»")
        else:
            if path is not None:
                raise ValueError(f"лишний аргумент «{arg}»: файл уже указан ({path})")
            path = arg
            i += 1
    if path is None:
        raise ValueError("не указан файл журнала")
    return path, bucket, gap


def parse_line(text):
    match = LINE.fullmatch(text)
    if not match:
        return None
    zone = match.group("zone")
    shift = timedelta(0)
    if zone and zone != "Z":
        digits = zone[1:].replace(":", "")
        hours, minutes = int(digits[:2]), int(digits[2:])
        if hours > 14 or minutes > 59:
            return None
        shift = timedelta(hours=hours, minutes=minutes)
        if zone[0] == "-":
            shift = -shift
    try:
        moment = datetime(int(match.group("year")), int(match.group("month")), int(match.group("day")),
                          int(match.group("hour")), int(match.group("minute")), int(match.group("second")))
        moment = moment - shift
    except (ValueError, OverflowError):
        return None
    kind = match.group("kind").upper()
    code = None
    if kind == "ERROR" and match.group("text"):
        found = CODE.search(match.group("text"))
        if found:
            code = found.group(1) if found.group(1) is not None else found.group(2).strip()
    return moment, kind, code


def whole(n):
    return f"{n:,}".replace(",", " ")


def plural(n, one, few, many):
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def size_text(size):
    if size < 1024:
        return f"{size} Б"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} КБ"
    return f"{size / 1024 / 1024:.1f} МБ"


def minute_number(moment):
    return moment.toordinal() * 1440 + moment.hour * 60 + moment.minute


def finish_run(stats, run):
    if run is not None and run[0] >= 3:
        codes = ""
        if run[3]:
            codes = " (code=" + ", ".join(sorted(run[3])) + ")"
        stats["series"].append((run[1], run[2], run[0], codes))


def analyze(path, bucket, gap):
    stats = {
        "total": 0, "events": 0, "broken": 0, "examples": [], "unordered": 0,
        "kinds": {}, "buckets": {}, "gaps": [], "series": [],
        "first": None, "last": None, "top": None,
    }
    run = None
    with open(path, "rb") as f:
        for number, raw in enumerate(f, 1):
            text = raw.decode("utf-8", "replace")
            if number == 1 and text.startswith("\ufeff"):
                text = text[1:]
            shown = text.rstrip("\r\n")
            text = text.strip()
            if not text:
                continue
            stats["total"] += 1
            event = parse_line(text)
            if event is None:
                stats["broken"] += 1
                if len(stats["examples"]) < 10:
                    stats["examples"].append((number, shown))
                continue
            moment, kind, code = event
            stats["events"] += 1
            stats["kinds"][kind] = stats["kinds"].get(kind, 0) + 1
            index = minute_number(moment) // bucket
            stats["buckets"][index] = stats["buckets"].get(index, 0) + 1
            if stats["first"] is None or moment < stats["first"]:
                stats["first"] = moment
            if stats["last"] is None or moment > stats["last"]:
                stats["last"] = moment
            top = stats["top"]
            if top is not None and moment < top:
                stats["unordered"] += 1
            elif top is not None and (moment - top).total_seconds() > gap * 60:
                stats["gaps"].append((top, moment, int((moment - top).total_seconds() // 60)))
            if top is None or moment > top:
                stats["top"] = moment
            if kind == "ERROR":
                if run is None:
                    run = [0, moment, moment, None]
                run[0] += 1
                run[2] = moment
                if code:
                    if run[3] is None:
                        run[3] = set()
                    run[3].add(code)
            else:
                finish_run(stats, run)
                run = None
    finish_run(stats, run)
    stats["size"] = os.path.getsize(path)
    return stats


def build_report(name, stats, bucket, gap):
    many_days = stats["first"] is not None and stats["first"].date() != stats["last"].date()

    def clock(moment):
        if many_days:
            return f"{moment:%Y-%m-%d %H:%M:%S}"
        return f"{moment:%H:%M:%S}"

    def interval(index):
        start = index * bucket
        end = start + bucket
        day = date.fromordinal(start // 1440)
        text = f"{start % 1440 // 60:02d}:{start % 1440 % 60:02d}–{end % 1440 // 60:02d}:{end % 1440 % 60:02d}"
        if many_days:
            return f"{day:%Y-%m-%d} {text}"
        return text

    events = stats["events"]
    lines = [
        f"Отчёт по файлу {name}:",
        f"  Размер файла: {size_text(stats['size'])}",
        f"  Всего строк: {whole(stats['total'])}",
        f"  Успешно разобрано: {whole(events)}",
    ]
    if stats["broken"]:
        lines.append(f"  Битых строк: {whole(stats['broken'])} (пропущены)")
    else:
        lines.append("  Битых строк: 0")
    if stats["unordered"]:
        lines.append(f"  Записано не по порядку времени: {whole(stats['unordered'])}")

    if stats["examples"]:
        lines += ["", "Примеры битых строк:"]
        for number, text in stats["examples"]:
            lines.append(f"  строка {number}: {text}")

    lines += ["", "Статистика по типам событий:"]
    if not stats["kinds"]:
        lines.append("  нет событий")
    else:
        width = max(len(kind) for kind in stats["kinds"]) + 2
        digits = max(len(whole(count)) for count in stats["kinds"].values())
        for kind, count in stats["kinds"].items():
            lines.append(f"  {kind.ljust(width)}: {whole(count).rjust(digits)} ({count / events * 100:.1f}%)")

    lines += ["", "Пики активности:"]
    if not stats["buckets"]:
        lines.append("  нет данных")
    else:
        counts = stats["buckets"]
        low, high = min(counts), max(counts)
        best = max(counts.values())
        best_index = min(i for i, c in counts.items() if c == best)
        worst_index = None
        for i in range(low, high + 1):
            if i not in counts:
                worst_index = i
                break
        if worst_index is None:
            worst = min(counts.values())
            worst_index = min(i for i, c in counts.items() if c == worst)
        else:
            worst = 0
        total = high - low + 1
        lines.append(f"  Максимальная нагрузка: {interval(best_index)} "
                     f"({whole(best)} {plural(best, 'событие', 'события', 'событий')})")
        lines.append(f"  Минимальная нагрузка: {interval(worst_index)} "
                     f"({whole(worst)} {plural(worst, 'событие', 'события', 'событий')})")
        lines.append(f"  Среднее за {bucket} мин: {events / total:.1f}")

    lines += ["", f"Подозрительные промежутки (более {gap} мин без событий):"]
    if not stats["gaps"]:
        lines.append("  не обнаружено")
    for start, end, minutes in stats["gaps"]:
        lines.append(f"  {clock(start)} – {clock(end)} ({whole(minutes)} мин)")

    lines += ["", "Серии ошибок:"]
    if not stats["series"]:
        lines.append("  не обнаружено")
    for first, last, count, codes in stats["series"]:
        lines.append(f"  {clock(first)}–{clock(last)}: {whole(count)} "
                     f"{plural(count, 'ошибка', 'ошибки', 'ошибок')} подряд{codes} - ВОЗМОЖНЫЙ СБОЙ")
    return lines


def write(stream, text):
    stream.buffer.write(text.encode("utf-8"))


def main():
    try:
        path, bucket, gap = parse_args(sys.argv[1:])
    except ValueError as error:
        write(sys.stderr, f"Ошибка: {error}\n")
        sys.stderr.buffer.flush()
        return 2
    try:
        stats = analyze(path, bucket, gap)
    except OSError as error:
        write(sys.stderr, f"Ошибка: не удалось прочитать файл «{path}»: {error.strerror or error}\n")
        sys.stderr.buffer.flush()
        return 1
    lines = build_report(os.path.basename(path), stats, bucket, gap)
    for line in lines:
        write(sys.stdout, line + "\n")
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
