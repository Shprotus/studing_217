import os
import re
import sys
from datetime import datetime, timedelta, timezone

class ArgError(ValueError):
    """Ошибка в аргументах командной строки (код 2)."""

class FileAccessError(ValueError):
    """Ошибка доступа к входному файлу (код 1)."""

TYPE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
TS_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2}):(\d{2})(Z|[+-]\d{2}:?\d{2})?$"
)
KV_RE = re.compile(r'([A-Za-z0-9_.-]+)=("[^"]*"|[^,\s]+)')

def fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", " ")

def plural_events(n: int) -> str:
    rem100 = n % 100
    rem10 = n % 10
    if 11 <= rem100 <= 14:
        word = "событий"
    elif rem10 == 1:
        word = "событие"
    elif rem10 in (2, 3, 4):
        word = "события"
    else:
        word = "событий"
    return f"{fmt_int(n)} {word}"

def plural_errors(n: int) -> str:
    rem100 = n % 100
    rem10 = n % 10
    if 11 <= rem100 <= 14:
        word = "ошибок"
    elif rem10 == 1:
        word = "ошибка"
    elif rem10 in (2, 3, 4):
        word = "ошибки"
    else:
        word = "ошибок"
    return f"{fmt_int(n)} {word}"

def fmt_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} Б"
    units = ["Б", "КБ", "МБ", "ГБ", "ТБ"]
    val = float(num_bytes)
    idx = 0
    while val >= 1024.0 and idx < len(units) - 1:
        val /= 1024.0
        idx += 1
    return f"{val:.1f} {units[idx]}"

def parse_args(argv: list[str]) -> tuple[str, int, int]:
    filepath: str | None = None
    bucket = 60
    gap = 30
    seen: set[str] = set()

    i = 1
    while i < len(argv):
        arg = argv[i]
        if arg == "--bucket" or arg.startswith("--bucket="):
            if "--bucket" in seen:
                raise ArgError("повторный параметр --bucket")
            seen.add("--bucket")
            if "=" in arg:
                raw = arg.split("=", 1)[1]
            else:
                if i + 1 >= len(argv):
                    raise ArgError("после --bucket ожидается число минут")
                i += 1
                raw = argv[i]
            try:
                bucket = int(raw)
            except ValueError as exc:
                raise ArgError(f"некорректное значение --bucket: '{raw}'") from exc
            if bucket <= 0 or 1440 % bucket != 0:
                raise ArgError("--bucket должен быть положительным делителем 1440")
        elif arg == "--gap" or arg.startswith("--gap="):
            if "--gap" in seen:
                raise ArgError("повторный параметр --gap")
            seen.add("--gap")
            if "=" in arg:
                raw = arg.split("=", 1)[1]
            else:
                if i + 1 >= len(argv):
                    raise ArgError("после --gap ожидается число минут")
                i += 1
                raw = argv[i]
            try:
                gap = int(raw)
            except ValueError as exc:
                raise ArgError(f"некорректное значение --gap: '{raw}'") from exc
            if gap < 0:
                raise ArgError("--gap должен быть неотрицательным целым числом")
        elif arg.startswith("-"):
            raise ArgError(f"неизвестный параметр '{arg}'")
        else:
            if filepath is not None:
                raise ArgError("указано более одного файла")
            filepath = arg
        i += 1

    if filepath is None:
        raise ArgError("не указан файл журнала")
    return filepath, bucket, gap

def parse_timestamp(raw_ts: str) -> datetime | None:
    m = TS_RE.match(raw_ts)
    if not m:
        return None
    year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
    hour, minute, second = int(m.group(4)), int(m.group(5)), int(m.group(6))
    tz_part = m.group(7)

    try:
        dt = datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None

    if tz_part is None or tz_part == "Z":
        return dt.replace(tzinfo=timezone.utc)

    sign = 1 if tz_part[0] == "+" else -1
    digits = tz_part[1:].replace(":", "")
    if len(digits) != 4:
        return None
    tz_h = int(digits[:2])
    tz_m = int(digits[2:])
    if tz_h > 14 or tz_m > 59 or (tz_h == 14 and tz_m > 0):
        return None
    offset = timezone(timedelta(hours=sign * tz_h, minutes=sign * tz_m))
    return dt.replace(tzinfo=offset).astimezone(timezone.utc)

def extract_codes(desc: str) -> list[str]:
    codes: list[str] = []
    for k, v in KV_RE.findall(desc):
        if k == "code":
            clean_v = v[1:-1] if len(v) >= 2 and v[0] == '"' and v[-1] == '"' else v
            codes.append(clean_v)
    return codes

SEP_RE = re.compile(
    r"^[ \t]*\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:?\d{2})?(?:[ \t]*(?P<s1>[|;])| *(?P<s2>\t))"
)

def parse_line(raw_line: str) -> tuple[datetime, str, str] | None:
    line = raw_line.rstrip("\r\n")
    m = SEP_RE.match(line)
    if not m:
        return None
    sep = m.group("s1") or m.group("s2")
    if sep == "\t":
        line = re.sub(r"\t+", "\t", line.strip())
    else:
        line = line.strip()
    parts = [p.strip() for p in line.split(sep, 2)]
    if len(parts) < 2:
        return None
    dt = parse_timestamp(parts[0])
    if dt is None:
        return None
    ev_type = parts[1]
    if not TYPE_RE.match(ev_type):
        return None
    desc = parts[2] if len(parts) == 3 else ""
    return dt, ev_type.upper(), desc

def fmt_dt(dt: datetime, multi_day: bool) -> str:
    if multi_day:
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    return dt.strftime("%H:%M:%S")

def fmt_bucket(b_start: datetime, bucket_min: int, multi_day: bool) -> str:
    b_end = b_start + timedelta(minutes=bucket_min)
    if multi_day:
        return f"{b_start.strftime('%Y-%m-%d %H:%M')}\u2013{b_end.strftime('%H:%M')}"
    return f"{b_start.strftime('%H:%M')}\u2013{b_end.strftime('%H:%M')}"

def analyze_file(filepath: str, bucket_min: int, gap_min: int) -> str:
    try:
        file_size = os.path.getsize(filepath)
    except OSError as exc:
        raise FileAccessError(f"файл '{filepath}' не найден") from exc

    total_non_empty = 0
    parsed_count = 0
    bad_count = 0
    bad_examples: list[tuple[int, str]] = []
    out_of_order = 0

    type_counts: dict[str, int] = {}
    bucket_counts: dict[datetime, int] = {}

    first_dt: datetime | None = None
    last_dt: datetime | None = None
    max_dt: datetime | None = None

    gaps: list[tuple[datetime, datetime, int]] = []

    err_streak = 0
    err_start: datetime | None = None
    err_end: datetime | None = None
    err_codes: set[str] = set()
    error_series: list[tuple[datetime, datetime, int, list[str]]] = []

    def close_error_streak() -> None:
        nonlocal err_streak, err_start, err_end, err_codes
        if err_streak >= 3 and err_start is not None and err_end is not None:
            error_series.append((err_start, err_end, err_streak, sorted(err_codes)))
        err_streak = 0
        err_start = None
        err_end = None
        err_codes = set()

    try:
        f = open(filepath, encoding="utf-8", errors="replace")
    except OSError as exc:
        raise FileAccessError(f"не удалось открыть файл '{filepath}'") from exc

    with f:
        for line_no, raw in enumerate(f, start=1):
            stripped = raw.rstrip("\r\n")
            if line_no == 1:
                stripped = stripped.lstrip("\ufeff")
            if not stripped.strip():
                continue
            total_non_empty += 1

            parsed = parse_line(stripped)
            if parsed is None:
                bad_count += 1
                if len(bad_examples) < 10:
                    bad_examples.append((line_no, stripped))
                continue

            dt, ev_type, desc = parsed
            parsed_count += 1

            if first_dt is None or dt < first_dt:
                first_dt = dt
            if last_dt is None or dt > last_dt:
                last_dt = dt

            if max_dt is not None:
                if dt < max_dt:
                    out_of_order += 1
                else:
                    total_sec = (dt - max_dt).total_seconds()
                    if total_sec > gap_min * 60:
                        gaps.append((max_dt, dt, int(total_sec // 60)))
                    max_dt = dt
            else:
                max_dt = dt

            type_counts[ev_type] = type_counts.get(ev_type, 0) + 1

            day_start = dt.replace(hour=0, minute=0, second=0, microsecond=0)
            mins_from_midnight = dt.hour * 60 + dt.minute
            b_index = mins_from_midnight // bucket_min
            b_start = day_start + timedelta(minutes=b_index * bucket_min)
            bucket_counts[b_start] = bucket_counts.get(b_start, 0) + 1

            if ev_type == "ERROR":
                if err_streak == 0:
                    err_start = dt
                err_end = dt
                err_streak += 1
                for c in extract_codes(desc):
                    err_codes.add(c)
            else:
                close_error_streak()

    close_error_streak()

    multi_day = (
        first_dt is not None
        and last_dt is not None
        and first_dt.date() != last_dt.date()
    )

    base_name = os.path.basename(filepath)
    lines: list[str] = [
        f"Отчёт по файлу {base_name}:",
        f"  Размер файла: {fmt_size(file_size)}",
        f"  Всего строк: {fmt_int(total_non_empty)}",
        f"  Успешно разобрано: {fmt_int(parsed_count)}",
    ]

    if bad_count == 0:
        lines.append("  Битых строк: 0")
    else:
        lines.append(f"  Битых строк: {fmt_int(bad_count)} (пропущены)")

    if out_of_order > 0:
        lines.append(f"  Записано не по порядку времени: {fmt_int(out_of_order)}")

    if bad_examples:
        lines.append("")
        lines.append("Примеры битых строк:")
        for l_no, txt in bad_examples:
            lines.append(f"  строка {l_no}: {txt}")

    lines.append("")
    lines.append("Статистика по типам событий:")
    if not type_counts:
        lines.append("  нет событий")
    else:
        name_w = max(len(t) for t in type_counts) + 2
        cnt_w = max(len(fmt_int(c)) for c in type_counts.values())
        for ev_type, cnt in type_counts.items():
            pct = (cnt / parsed_count) * 100.0
            lines.append(f"  {ev_type:<{name_w}}: {fmt_int(cnt):>{cnt_w}} ({pct:.1f}%)")

    lines.append("")
    lines.append("Пики активности:")
    if parsed_count == 0 or first_dt is None or last_dt is None:
        lines.append("  нет данных")
    else:
        first_day = first_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        first_b = first_day + timedelta(
            minutes=((first_dt.hour * 60 + first_dt.minute) // bucket_min) * bucket_min
        )
        last_day = last_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        last_b = last_day + timedelta(
            minutes=((last_dt.hour * 60 + last_dt.minute) // bucket_min) * bucket_min
        )

        all_buckets: list[tuple[datetime, int]] = []
        cur = first_b
        step = timedelta(minutes=bucket_min)
        while cur <= last_b:
            all_buckets.append((cur, bucket_counts.get(cur, 0)))
            cur += step

        max_b, max_cnt = max(all_buckets, key=lambda x: (x[1], -x[0].timestamp()))
        min_b, min_cnt = min(all_buckets, key=lambda x: (x[1], x[0].timestamp()))
        avg_per_bucket = parsed_count / len(all_buckets)

        lines.append(
            f"  Максимальная нагрузка: {fmt_bucket(max_b, bucket_min, multi_day)} ({plural_events(max_cnt)})"
        )
        lines.append(
            f"  Минимальная нагрузка: {fmt_bucket(min_b, bucket_min, multi_day)} ({plural_events(min_cnt)})"
        )
        lines.append(f"  Среднее за {bucket_min} мин: {avg_per_bucket:.1f}")

    lines.append("")
    lines.append(f"Подозрительные промежутки (более {gap_min} мин без событий):")
    if not gaps:
        lines.append("  не обнаружено")
    else:
        for g_start, g_end, g_mins in gaps:
            lines.append(
                f"  {fmt_dt(g_start, multi_day)} \u2013 {fmt_dt(g_end, multi_day)} ({fmt_int(g_mins)} мин)"
            )

    lines.append("")
    lines.append("Серии ошибок:")
    if not error_series:
        lines.append("  не обнаружено")
    else:
        for s_start, s_end, s_cnt, codes in error_series:
            code_part = f" (code={', '.join(codes)})" if codes else ""
            lines.append(
                f"  {fmt_dt(s_start, multi_day)}\u2013{fmt_dt(s_end, multi_day)}: {plural_errors(s_cnt)} подряд{code_part} - ВОЗМОЖНЫЙ СБОЙ"
            )

    return "\n".join(lines)

def main(argv: list[str]) -> int:
    try:
        filepath, bucket, gap = parse_args(argv)
        report = analyze_file(filepath, bucket, gap)
    except ArgError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 2
    except FileAccessError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1

    print(report)
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
