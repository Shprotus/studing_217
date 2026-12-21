import os
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

TS_PAT = r"(?P<ts>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})?)"
TYPE_PAT = r"(?P<type>[A-Za-z][A-Za-z0-9_]*)"

LINE_PIPE_SEMI_RE = re.compile(
    rf"^[ \t]*{TS_PAT}[ \t]*(?P<d>[|;])[ \t]*{TYPE_PAT}(?:[ \t]*(?P=d)[ \t]*(?P<desc>.*))?[ \t]*$"
)
LINE_TAB_RE = re.compile(
    rf"^[ \t]*{TS_PAT}[ \t]*\t[ \t]*{TYPE_PAT}(?:[ \t]*\t[ \t]*(?P<desc>.*))?[ \t]*$"
)
TS_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2})(?:(Z)|([+-])(\d{2}):(\d{2}))?$"
)
CODE_RE = re.compile(r'(?:^|,)\s*code\s*=\s*(?:"([^"]*)"|([^,\s]*))')


def fmt_num(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def word_form(n: int, forms: tuple[str, str, str]) -> str:
    n %= 100
    if 11 <= n <= 19:
        return forms[2]
    if n % 10 == 1:
        return forms[0]
    if 2 <= n % 10 <= 4:
        return forms[1]
    return forms[2]


def fmt_size(size: int) -> str:
    if size < 1024:
        return f"{size} Б"
    if size < 1024 ** 2:
        return f"{size / 1024:.1f} КБ"
    return f"{size / (1024 ** 2):.1f} МБ"


def parse_line(line: str) -> tuple[datetime, str, str] | None:
    lm = LINE_PIPE_SEMI_RE.match(line) or LINE_TAB_RE.match(line)
    if not lm:
        return None

    m = TS_RE.match(lm.group("ts"))
    if not m:
        return None

    date_s, time_s, _, sign, off_h, off_m = m.groups()
    if sign:
        h, mins = int(off_h), int(off_m)
        if h > 14 or mins > 59:
            return None
        delta = timedelta(hours=h, minutes=mins)
        tz = timezone(-delta if sign == "-" else delta)
    else:
        tz = timezone.utc

    try:
        dt = datetime.fromisoformat(f"{date_s}T{time_s}").replace(tzinfo=tz)
    except ValueError:
        return None

    desc = (lm.group("desc") or "").strip(" \t")
    return dt.astimezone(timezone.utc), lm.group("type").upper(), desc


def parse_args(argv: list[str]) -> tuple[str, int, int] | int:
    filepath: str | None = None
    bucket = 60
    gap = 30
    i = 0

    def err(msg: str, code: int = 2) -> int:
        print(f"Ошибка: {msg}", file=sys.stderr)
        return code

    while i < len(argv):
        arg = argv[i]
        if arg == "--bucket" or arg.startswith("--bucket="):
            val = arg.split("=", 1)[1] if "=" in arg else (argv[i + 1] if i + 1 < len(argv) else "")
            if "=" not in arg:
                i += 1
            if not val or val.startswith("-"):
                return err("не указано значение для --bucket")
            try:
                bucket = int(val)
            except ValueError:
                return err("--bucket должен быть целым числом")
            if bucket <= 0 or 1440 % bucket != 0:
                return err("--bucket должен быть положительным делителем 1440")
        elif arg == "--gap" or arg.startswith("--gap="):
            val = arg.split("=", 1)[1] if "=" in arg else (argv[i + 1] if i + 1 < len(argv) else "")
            if "=" not in arg:
                i += 1
            if not val or val.startswith("-"):
                return err("не указано значение для --gap")
            try:
                gap = int(val)
            except ValueError:
                return err("--gap должен быть целым числом")
            if gap <= 0:
                return err("--gap должен быть положительным числом")
        elif arg.startswith("-"):
            return err(f"неизвестный параметр {arg}")
        else:
            if filepath is not None:
                return err("указано слишком много файлов")
            filepath = arg
        i += 1

    if not filepath:
        return err("не указан входной файл")
    if not os.path.isfile(filepath):
        return err(f"файл '{filepath}' не найден", code=1)

    return filepath, bucket, gap


def main() -> int:
    parsed_args = parse_args(sys.argv[1:])
    if isinstance(parsed_args, int):
        return parsed_args
    filepath, bucket_min, gap_min = parsed_args

    total_lines = valid = bad = out_of_order = 0
    bad_examples: list[str] = []
    types: Counter[str] = Counter()
    buckets: Counter[datetime] = Counter()

    min_dt: datetime | None = None
    max_dt: datetime | None = None
    gaps: list[tuple[datetime, datetime, int]] = []

    err_streak: list[datetime] = []
    err_codes: set[str] = set()
    err_series: list[tuple[datetime, datetime, int, list[str]]] = []

    def save_streak() -> None:
        if len(err_streak) >= 3:
            err_series.append((err_streak[0], err_streak[-1], len(err_streak), sorted(err_codes)))
        err_streak.clear()
        err_codes.clear()

    with open(filepath, encoding="utf-8", errors="replace") as f:
        for line_no, raw in enumerate(f, 1):
            if line_no == 1 and raw.startswith("\ufeff"):
                raw = raw[1:]
            raw_no_nl = raw.rstrip("\r\n")
            if not raw_no_nl.strip():
                continue
            total_lines += 1

            parsed = parse_line(raw_no_nl)
            if not parsed:
                bad += 1
                if len(bad_examples) < 10:
                    bad_examples.append(f"  строка {line_no}: {raw_no_nl}")
                continue

            dt, ev_type, desc = parsed
            valid += 1
            types[ev_type] += 1

            b_start = dt.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
                minutes=((dt.hour * 60 + dt.minute) // bucket_min) * bucket_min
            )
            buckets[b_start] += 1

            if min_dt is None or dt < min_dt:
                min_dt = dt
            if max_dt is None:
                max_dt = dt
            elif dt < max_dt:
                out_of_order += 1
            else:
                diff_sec = (dt - max_dt).total_seconds()
                if diff_sec > gap_min * 60:
                    gaps.append((max_dt, dt, int(diff_sec // 60)))
                max_dt = dt

            if ev_type == "ERROR":
                err_streak.append(dt)
                m_code = CODE_RE.search(desc)
                if m_code:
                    code = m_code.group(1) if m_code.group(1) is not None else m_code.group(2)
                    if code:
                        err_codes.add(code)
            else:
                save_streak()

    save_streak()

    multi_day = bool(min_dt and max_dt and min_dt.date() != max_dt.date())
    fmt_t = lambda d: d.strftime("%Y-%m-%d %H:%M:%S" if multi_day else "%H:%M:%S")

    def fmt_b(d: datetime) -> str:
        end = d + timedelta(minutes=bucket_min)
        s = f"{d:%H:%M}–{end:%H:%M}"
        return f"{d:%Y-%m-%d} {s}" if multi_day else s

    print(f"Отчёт по файлу {os.path.basename(filepath)}:")
    print(f"  Размер файла: {fmt_size(os.path.getsize(filepath))}")
    print(f"  Всего строк: {fmt_num(total_lines)}")
    print(f"  Успешно разобрано: {fmt_num(valid)}")
    print(f"  Битых строк: {fmt_num(bad)}" + (" (пропущены)" if bad else ""))
    if out_of_order:
        print(f"  Записано не по порядку времени: {fmt_num(out_of_order)}")

    if bad_examples:
        print("\nПримеры битых строк:\n" + "\n".join(bad_examples))

    print("\nСтатистика по типам событий:")
    if not types:
        print("  нет событий")
    else:
        w_name = max(len(t) for t in types) + 2
        w_cnt = max(len(fmt_num(c)) for c in types.values())
        for t, c in types.items():
            print(f"  {t:<{w_name}}: {fmt_num(c):>{w_cnt}} ({c / valid * 100:.1f}%)")

    print("\nПики активности:")
    if not valid or not min_dt or not max_dt:
        print("  нет данных")
    else:
        step = timedelta(minutes=bucket_min)
        cur = min_dt.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
            minutes=((min_dt.hour * 60 + min_dt.minute) // bucket_min) * bucket_min
        )
        end_b = max_dt.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
            minutes=((max_dt.hour * 60 + max_dt.minute) // bucket_min) * bucket_min
        )

        all_buckets: list[tuple[datetime, int]] = []
        while cur <= end_b:
            all_buckets.append((cur, buckets[cur]))
            cur += step

        max_b = max(all_buckets, key=lambda x: x[1])
        min_b = min(all_buckets, key=lambda x: x[1])
        ev_forms = ("событие", "события", "событий")

        print(f"  Максимальная нагрузка: {fmt_b(max_b[0])} ({fmt_num(max_b[1])} {word_form(max_b[1], ev_forms)})")
        print(f"  Минимальная нагрузка: {fmt_b(min_b[0])} ({fmt_num(min_b[1])} {word_form(min_b[1], ev_forms)})")
        print(f"  Среднее за {bucket_min} мин: {valid / len(all_buckets):.1f}")

    print(f"\nПодозрительные промежутки (более {gap_min} мин без событий):")
    if not gaps:
        print("  не обнаружено")
    else:
        for s, e, mins in gaps:
            print(f"  {fmt_t(s)} – {fmt_t(e)} ({fmt_num(mins)} мин)")

    print("\nСерии ошибок:")
    if not err_series:
        print("  не обнаружено")
    else:
        err_forms = ("ошибка", "ошибки", "ошибок")
        for s, e, cnt, codes in err_series:
            c_str = f" (code={', '.join(codes)})" if codes else ""
            print(f"  {fmt_t(s)}–{fmt_t(e)}: {fmt_num(cnt)} {word_form(cnt, err_forms)} подряд{c_str} - ВОЗМОЖНЫЙ СБОЙ")

    return 0


if __name__ == "__main__":
    sys.exit(main())
