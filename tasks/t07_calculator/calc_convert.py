import re
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation, localcontext

class ConvertErr(Exception): pass

LENGTH = {
    "m": Decimal("1"), "km": Decimal("1000"), "cm": Decimal("0.01"), "mm": Decimal("0.001"),
    "mi": Decimal("1609.344"), "mile": Decimal("1609.344"), "miles": Decimal("1609.344"),
    "ft": Decimal("0.3048"), "foot": Decimal("0.3048"), "feet": Decimal("0.3048"),
    "in": Decimal("0.0254"), "inch": Decimal("0.0254"), "inches": Decimal("0.0254"),
    "yd": Decimal("0.9144"), "yard": Decimal("0.9144"), "yards": Decimal("0.9144"),
}
MASS = {
    "kg": Decimal("1"), "g": Decimal("0.001"), "mg": Decimal("0.000001"),
    "t": Decimal("1000"), "ton": Decimal("1000"), "tonne": Decimal("1000"), "tonnes": Decimal("1000"),
    "lb": Decimal("0.45359237"), "lbs": Decimal("0.45359237"), "pound": Decimal("0.45359237"), "pounds": Decimal("0.45359237"),
    "oz": Decimal("0.028349523125"), "ounce": Decimal("0.028349523125"), "ounces": Decimal("0.028349523125"),
}
TIME = {
    "s": Decimal("1"), "sec": Decimal("1"), "min": Decimal("60"),
    "h": Decimal("3600"), "hr": Decimal("3600"), "hour": Decimal("3600"), "hours": Decimal("3600"),
    "day": Decimal("86400"), "days": Decimal("86400"),
}
TEMP = {"c": "C", "°c": "C", "celsius": "C", "f": "F", "°f": "F", "fahrenheit": "F", "k": "K", "kelvin": "K"}

CONV_RE = re.compile(r"^\s*convert\s+([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s+(\S+)\s+(?:to|in)\s+(\S+)\s*$", re.I)

def _fmt_sig6(d: Decimal) -> str:
    if d == 0: return "0"
    with localcontext() as ctx:
        ctx.prec = 6
        ctx.rounding = ROUND_HALF_UP
        d6 = +d
    if d6 == 0: return "0"
    if abs(d6) >= Decimal("1e15") or abs(d6) < Decimal("1e-6"):
        s = f"{d6:e}"
        mant, exp_p = s.split("e")
        if "." in mant: mant = mant.rstrip("0").rstrip(".")
        return f"{mant}e{int(exp_p):+d}"
    s = f"{d6:f}"
    if "." in s: s = s.rstrip("0").rstrip(".")
    return s

def convert_line(line: str) -> str:
    m = CONV_RE.match(line)
    if not m: raise ConvertErr("ожидается формат: convert ЧИСЛО ЕД1 to ЕД2")
    num_s, u1_orig, u2_orig = m.groups()
    try: val = Decimal(num_s)
    except InvalidOperation as exc: raise ConvertErr(f"некорректное число '{num_s}'") from exc
    if not val.is_finite(): raise ConvertErr("некорректное число")

    u1, u2 = u1_orig.lower(), u2_orig.lower()
    with localcontext() as ctx:
        ctx.prec = 50
        if u1 in LENGTH and u2 in LENGTH:
            res = val * LENGTH[u1] / LENGTH[u2]
        elif u1 in MASS and u2 in MASS:
            res = val * MASS[u1] / MASS[u2]
        elif u1 in TIME and u2 in TIME:
            res = val * TIME[u1] / TIME[u2]
        elif u1 in TEMP and u2 in TEMP:
            t1, t2 = TEMP[u1], TEMP[u2]
            c_val = val if t1 == "C" else ((val - Decimal("32")) * Decimal("5") / Decimal("9") if t1 == "F" else val - Decimal("273.15"))
            if c_val < Decimal("-273.15"): raise ConvertErr("температура ниже абсолютного нуля")
            res = c_val if t2 == "C" else (c_val * Decimal("9") / Decimal("5") + Decimal("32") if t2 == "F" else c_val + Decimal("273.15"))
        else:
            known = set(LENGTH) | set(MASS) | set(TIME) | set(TEMP)
            if u1 not in known: raise ConvertErr(f"неизвестная единица '{u1_orig}'")
            if u2 not in known: raise ConvertErr(f"неизвестная единица '{u2_orig}'")
            raise ConvertErr(f"несовместимые единицы '{u1_orig}' и '{u2_orig}'")
    return f"{_fmt_sig6(res)} {u2_orig}"
