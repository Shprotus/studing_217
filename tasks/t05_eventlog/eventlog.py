from datetime import datetime, timedelta, timezone
import os
import re
import sys

TIMESTAMP_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2}):(\d{2})(Z|[+-]\d{2}:\d{2}|[+-]\d{4})?$"
)
TYPE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
KV_RE = re.compile(r'([A-Za-z0-9_.-]+)\s*=\s*(?:"((?:[^"\\]|\\.)*)"|([^,\s]+))')
LINE_RE = re.compile(
    r"^[ \t]*"
    r"(?P<ts>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2}|[+-]\d{4})?)"
    r"[ \t]*(?P<sep>[|;\t])[ \t]*"
    r"(?P<type>[A-Za-z][A-Za-z0-9_]*)"
    r"(?:[ \t]*(?P=sep)[ \t]*(?P<desc>.*))?[ \t]*$"
)


def parse_args(argv):
    file_path = None
    bucket = 60
    gap = 30
    seen = set()

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg.startswith("-"):
            if "=" in arg:
                flag, val_str = arg.split("=", 1)
                has_val = True
            else:
                flag = arg
                val_str = None
                has_val = False

            if flag in seen:
                raise ValueError(f"параметр {flag} указан дважды")
            seen.add(flag)

            if flag not in ("--bucket", "--gap"):
                raise ValueError(f"неизвестный параметр '{flag}'")

            if not has_val:
                if i + 1 >= len(argv):
                    raise ValueError(f"не указано значение для параметра {flag}")
                i += 1
                val_str = argv[i]

            if not (val_str.isascii() and val_str.isdigit()):
                raise ValueError(
                    f"параметр {flag} должен быть положительным целым числом"
                )
            val = int(val_str)

            if flag == "--bucket":
                if val <= 0 or 1440 % val != 0:
                    raise ValueError(
                        "параметр --bucket должен быть делителем 1440 (1, 15, 30, 60, ...)"
                    )
                bucket = val
            else:
                if val < 0:
                    raise ValueError("параметр --gap не может быть отрицательным")
                gap = val
        else:
            if file_path is not None:
                raise ValueError("указано слишком много входных файлов")
            file_path = arg
        i += 1

    if file_path is None:
        raise ValueError("не указан входной файл журнала")
    return file_path, bucket, gap


def parse_timestamp(ts_str):
    match = TIMESTAMP_RE.match(ts_str)
    if not match:
        return None
    year, month, day, hour, minute, second = (int(match.group(k)) for k in range(1, 7))
    tz_str = match.group(7)

    if tz_str is None or tz_str == "Z":
        tz = timezone.utc
    else:
        sign = 1 if tz_str[0] == "+" else -1
        rest = tz_str[1:].replace(":", "")
        tz_h = int(rest[:2])
        tz_m = int(rest[2:4])
        if tz_h > 14 or tz_m > 59:
            return None
        tz = timezone(timedelta(hours=sign * tz_h, minutes=sign * tz_m))

    try:
        dt = datetime(year, month, day, hour, minute, second, tzinfo=tz)
    except ValueError:
        return None
    return dt.astimezone(timezone.utc)


def extract_codes(desc):
    codes = []
    for m in KV_RE.finditer(desc):
        if m.group(1) == "code":
            val = m.group(2) if m.group(2) is not None else m.group(3)
            if val is not None:
                codes.append(val)
    return codes


def parse_log_line(raw_line):
    line = raw_line.rstrip("\r\n")
    m = LINE_RE.match(line)
    if not m:
        return None

    dt_utc = parse_timestamp(m.group("ts"))
    if dt_utc is None:
        return None

    ev_type = m.group("type").upper()
    desc = (m.group("desc") or "").strip(" \t")
    return dt_utc, ev_type, desc


def analyze_file(file_path, bucket_min, gap_min):
    file_size = os.path.getsize(file_path)
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)

    total_non_empty = 0
    parsed_count = 0
    broken_count = 0
    broken_samples = []
    out_of_order = 0

    type_counts = {}
    bucket_counts = {}

    min_dt = None
    max_dt = None
    gaps = []

    err_streak_count = 0
    err_first_dt = None
    err_last_dt = None
    err_codes = set()
    streaks = []

    def flush_streak():
        nonlocal err_streak_count, err_first_dt, err_last_dt, err_codes
        if err_streak_count >= 3:
            streaks.append(
                (err_first_dt, err_last_dt, err_streak_count, sorted(err_codes))
            )
        err_streak_count = 0
        err_first_dt = None
        err_last_dt = None
        err_codes = set()

    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        for line_no, raw in enumerate(f, 1):
            if line_no == 1:
                raw = raw.lstrip("\ufeff")
            line_no_nl = raw.rstrip("\r\n")
            if not line_no_nl.strip():
                continue
            total_non_empty += 1

            parsed = parse_log_line(line_no_nl)
            if parsed is None:
                broken_count += 1
                if len(broken_samples) < 10:
                    broken_samples.append((line_no, line_no_nl))
                continue

            dt_utc, ev_type, desc = parsed
            parsed_count += 1
            type_counts[ev_type] = type_counts.get(ev_type, 0) + 1

            minutes_since_epoch = int((dt_utc - epoch).total_seconds() // 60)
            b_idx = minutes_since_epoch // bucket_min
            bucket_counts[b_idx] = bucket_counts.get(b_idx, 0) + 1

            if min_dt is None or dt_utc < min_dt:
                min_dt = dt_utc

            if max_dt is None:
                max_dt = dt_utc
            elif dt_utc < max_dt:
                out_of_order += 1
            else:
                diff_sec = (dt_utc - max_dt).total_seconds()
                if diff_sec > gap_min * 60:
                    gaps.append((max_dt, dt_utc, int(diff_sec // 60)))
                max_dt = dt_utc

            if ev_type == "ERROR":
                if err_streak_count == 0:
                    err_first_dt = dt_utc
                err_last_dt = dt_utc
                err_streak_count += 1
                for code in extract_codes(desc):
                    err_codes.add(code)
            else:
                flush_streak()

    flush_streak()

    return {
        "file_name": os.path.basename(file_path),
        "file_size": file_size,
        "total_non_empty": total_non_empty,
        "parsed_count": parsed_count,
        "broken_count": broken_count,
        "broken_samples": broken_samples,
        "out_of_order": out_of_order,
        "type_counts": type_counts,
        "bucket_counts": bucket_counts,
        "min_dt": min_dt,
        "max_dt": max_dt,
        "gaps": gaps,
        "streaks": streaks,
    }