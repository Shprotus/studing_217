import re
from decimal import Decimal, ROUND_HALF_UP

LENGTH_TO_M: dict[str, Decimal] = {
    "m": Decimal("1"),
    "km": Decimal("1000"),
    "cm": Decimal("0.01"),
    "mm": Decimal("0.001"),
    "mi": Decimal("1609.344"),
    "mile": Decimal("1609.344"),
    "miles": Decimal("1609.344"),
    "ft": Decimal("0.3048"),
    "foot": Decimal("0.3048"),
    "feet": Decimal("0.3048"),
    "in": Decimal("0.0254"),
    "inch": Decimal("0.0254"),
    "inches": Decimal("0.0254"),
    "yd": Decimal("0.9144"),
    "yard": Decimal("0.9144"),
    "yards": Decimal("0.9144"),
}

MASS_TO_KG: dict[str, Decimal] = {
    "kg": Decimal("1"),
    "g": Decimal("0.001"),
    "mg": Decimal("0.000001"),
    "t": Decimal("1000"),
    "ton": Decimal("1000"),
    "tonne": Decimal("1000"),
    "tonnes": Decimal("1000"),
    "lb": Decimal("0.45359237"),
    "lbs": Decimal("0.45359237"),
    "pound": Decimal("0.45359237"),
    "pounds": Decimal("0.45359237"),
    "oz": Decimal("0.028349523125"),
    "ounce": Decimal("0.028349523125"),
    "ounces": Decimal("0.028349523125"),
}

TIME_TO_S: dict[str, Decimal] = {
    "s": Decimal("1"),
    "sec": Decimal("1"),
    "min": Decimal("60"),
    "h": Decimal("3600"),
    "hr": Decimal("3600"),
    "hour": Decimal("3600"),
    "hours": Decimal("3600"),
    "day": Decimal("86400"),
    "days": Decimal("86400"),
}

TEMP_UNITS = {"c", "°c", "celsius", "f", "°f", "fahrenheit", "k", "kelvin"}

CONVERT_RE = re.compile(
    r"^\s*convert\s+([+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?)\s+([^\s]+)\s+(?:to|in)\s+([^\s]+)\s*$",
    re.IGNORECASE,
)


def format_sig6(val: Decimal) -> str:
    if val == 0:
        return "0"
    abs_v = abs(val)
    if abs_v >= Decimal("1e15") or (Decimal("0") < abs_v < Decimal("1e-6")):
        s = f"{val:.5e}"
        mant, exp = s.split("e")
        mant = mant.rstrip("0").rstrip(".")
        exp_i = int(exp)
        sign = "+" if exp_i >= 0 else "-"
        return f"{mant}e{sign}{abs(exp_i)}"
    digits = val.adjusted() + 1
    scale = 6 - digits
    if scale >= 0:
        q = Decimal("1" if scale == 0 else "0." + "0" * (scale - 1) + "1")
        if val >= 0:
            rounded = val.quantize(q, rounding=ROUND_HALF_UP)
        else:
            rounded = -(-val).quantize(q, rounding=ROUND_HALF_UP)
    else:
        step = Decimal(10) ** (-scale)
        rounded = (val / step).to_integral_value(rounding=ROUND_HALF_UP) * step
    s = format(rounded.normalize(), "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s if s else "0"


def convert_value(raw_cmd: str) -> str:
    m = CONVERT_RE.match(raw_cmd)
    if not m:
        raise ValueError("некорректный формат команды convert")
    val_str, src_raw, dst_raw = m.group(1), m.group(2), m.group(3)
    src = src_raw.lower()
    dst = dst_raw.lower()
    val = Decimal(val_str)

    if src in TEMP_UNITS and dst in TEMP_UNITS:
        if src in ("c", "°c", "celsius"):
            kelvin = val + Decimal("273.15")
        elif src in ("f", "°f", "fahrenheit"):
            kelvin = (val - Decimal("32")) * Decimal("5") / Decimal("9") + Decimal("273.15")
        else:
            kelvin = val
        if kelvin < Decimal("-1e-9"):
            raise ValueError("температура ниже абсолютного нуля")
        if kelvin < 0:
            kelvin = Decimal("0")
        if dst in ("c", "°c", "celsius"):
            res = kelvin - Decimal("273.15")
        elif dst in ("f", "°f", "fahrenheit"):
            res = (kelvin - Decimal("273.15")) * Decimal("9") / Decimal("5") + Decimal("32")
        else:
            res = kelvin
        return f"= {format_sig6(res)} {dst_raw}"

    for table in (LENGTH_TO_M, MASS_TO_KG, TIME_TO_S):
        if src in table and dst in table:
            base_val = val * table[src]
            res = base_val / table[dst]
            return f"= {format_sig6(res)} {dst_raw}"

    raise ValueError(f"несовместимые или неизвестные единицы: {src_raw} и {dst_raw}")
