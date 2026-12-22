import math
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext


class ConvertError(Exception):
    pass


# Таблица коэффициентов к базовой единице категории (м, кг, с)
UNIT_TABLE: dict[str, tuple[str, float]] = {
    # Длина -> метры (m)
    "m": ("length", 1.0),
    "km": ("length", 1000.0),
    "cm": ("length", 0.01),
    "mm": ("length", 0.001),
    "mi": ("length", 1609.344),
    "mile": ("length", 1609.344),
    "miles": ("length", 1609.344),
    "ft": ("length", 0.3048),
    "foot": ("length", 0.3048),
    "feet": ("length", 0.3048),
    "in": ("length", 0.0254),
    "inch": ("length", 0.0254),
    "inches": ("length", 0.0254),
    "yd": ("length", 0.9144),
    "yard": ("length", 0.9144),
    "yards": ("length", 0.9144),
    # Масса -> килограммы (kg)
    "kg": ("mass", 1.0),
    "g": ("mass", 0.001),
    "mg": ("mass", 1e-6),
    "t": ("mass", 1000.0),
    "ton": ("mass", 1000.0),
    "tonne": ("mass", 1000.0),
    "tonnes": ("mass", 1000.0),
    "lb": ("mass", 0.45359237),
    "lbs": ("mass", 0.45359237),
    "pound": ("mass", 0.45359237),
    "pounds": ("mass", 0.45359237),
    "oz": ("mass", 0.028349523125),
    "ounce": ("mass", 0.028349523125),
    "ounces": ("mass", 0.028349523125),
    # Время -> секунды (s)
    "s": ("time", 1.0),
    "sec": ("time", 1.0),
    "min": ("time", 60.0),
    "h": ("time", 3600.0),
    "hr": ("time", 3600.0),
    "hour": ("time", 3600.0),
    "hours": ("time", 3600.0),
    "day": ("time", 86400.0),
    "days": ("time", 86400.0),
    # Температура
    "c": ("temp", 0.0),
    "°c": ("temp", 0.0),
    "celsius": ("temp", 0.0),
    "f": ("temp", 0.0),
    "°f": ("temp", 0.0),
    "fahrenheit": ("temp", 0.0),
    "k": ("temp", 0.0),
    "kelvin": ("temp", 0.0),
}

TEMP_CANONICAL = {
    "c": "C",
    "°c": "C",
    "celsius": "C",
    "f": "F",
    "°f": "F",
    "fahrenheit": "F",
    "k": "K",
    "kelvin": "K",
}

CONVERT_RE = re.compile(
    r"^\s*convert\s+([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s+(\S+)\s+(?:to|in)\s+(\S+)\s*$",
    re.IGNORECASE,
)


def format_sig6(val: float) -> str:
    if math.isnan(val) or math.isinf(val):
        raise ConvertError("переполнение при конвертации")
    if val == 0.0:
        return "0"

    abs_v = abs(val)
    use_exp = abs_v >= 1e15 or (0 < abs_v < 1e-6)

    with localcontext() as ctx:
        ctx.prec = 50
        d = Decimal(str(val))
        exp = d.adjusted()
        # Округление до 6 значащих цифр (половина от нуля)
        shift = 5 - exp
        scaled = d.scaleb(shift).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        if scaled == 0:
            return "0"

        if abs(scaled) >= Decimal(10**6):
            scaled = (scaled / Decimal(10)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
            exp += 1
            shift -= 1

        res_d = scaled.scaleb(-shift)
        if res_d == 0:
            return "0"

        # Перепроверяем порог экспоненты после округления
        final_abs = abs(float(res_d))
        if final_abs >= 1e15 or (0 < final_abs < 1e-6):
            use_exp = True

        if use_exp:
            mantissa = res_d.scaleb(-exp)
            m_str = format(mantissa, "f")
            if "." in m_str:
                m_str = m_str.rstrip("0").rstrip(".")
            if m_str == "-0":
                m_str = "0"
            sign_e = "+" if exp >= 0 else "-"
            return f"{m_str}e{sign_e}{abs(exp)}"
        else:
            s = format(res_d, "f")
            if "." in s:
                s = s.rstrip("0").rstrip(".")
            if s == "-0":
                s = "0"
            return s


def _convert_temp(val: float, src: str, dst: str) -> float:
    s_u = TEMP_CANONICAL[src]
    d_u = TEMP_CANONICAL[dst]
    # Перевод в Цельсий с проверкой физического предела (абсолютный ноль -273.15 °C)
    if s_u == "C":
        c_val = val
    elif s_u == "F":
        c_val = (val - 32.0) * 5.0 / 9.0
    else:
        c_val = val - 273.15

    if c_val < -273.15 - 1e-9:
        raise ConvertError("температура ниже абсолютного нуля")

    if d_u == "C":
        return c_val
    elif d_u == "F":
        return c_val * 9.0 / 5.0 + 32.0
    else:
        return c_val + 273.15


def evaluate_convert(text: str) -> str:
    m = CONVERT_RE.match(text)
    if not m:
        raise ConvertError("неверный синтаксис команды convert")

    val_str, src_raw, dst_raw = m.group(1), m.group(2), m.group(3)
    try:
        val = float(val_str)
    except ValueError:
        raise ConvertError(f"некорректное число: {val_str}")

    if math.isnan(val) or math.isinf(val):
        raise ConvertError("некорректное числовое значение")

    src_key = src_raw.lower()
    dst_key = dst_raw.lower()

    if src_key not in UNIT_TABLE:
        raise ConvertError(f"неизвестная единица измерения: {src_raw}")
    if dst_key not in UNIT_TABLE:
        raise ConvertError(f"неизвестная единица измерения: {dst_raw}")

    src_cat, src_factor = UNIT_TABLE[src_key]
    dst_cat, dst_factor = UNIT_TABLE[dst_key]

    if src_cat != dst_cat:
        raise ConvertError(f"несовместимые единицы измерения: {src_raw} и {dst_raw}")

    if src_cat == "temp":
        res = _convert_temp(val, src_key, dst_key)
    else:
        res = val * src_factor / dst_factor

    formatted = format_sig6(res)
    return f"{formatted} {dst_raw}"
