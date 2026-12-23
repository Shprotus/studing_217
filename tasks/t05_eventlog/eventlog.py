from datetime import datetime, timedelta, timezone
import re
import sys

TIMESTAMP_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2}):(\d{2})(Z|[+-]\d{2}:\d{2}|[+-]\d{4})?$"
)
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