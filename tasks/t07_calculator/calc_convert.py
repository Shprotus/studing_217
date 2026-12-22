import re
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation, localcontext


class ConvertErr(Exception):
    """Ошибка конвертации единиц."""
    pass


# Коэффициенты перевода в базовую единицу (метры / килограммы / секунды)
_LENGTH_FACTORS = {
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

_MASS_FACTORS = {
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

_TIME_FACTORS = {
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

_TEMPERATURE_UNITS = {
    "c": "C",
    "°c": "C",
    "celsius": "C",
    "f": "F",
    "°f": "F",
    "fahrenheit": "F",
    "k": "K",
    "kelvin": "K",
}

_CONVERT_RE = re.compile(
    r"^\s*convert\s+"
    r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s+"
    r"(\S+)\s+(?:to|in)\s+(\S+)\s*$",
    re.I,
)


def _format_significant6(value: Decimal) -> str:
    """Округление до 6 значащих цифр, без лишних нулей и точек."""
    if value == 0:
        return "0"
    with localcontext() as ctx:
        ctx.prec = 6
        ctx.rounding = ROUND_HALF_UP
        rounded = +value
    if rounded == 0:
        return "0"
    if abs(rounded) >= Decimal("1e15") or abs(rounded) < Decimal("1e-6"):
        s = f"{rounded:e}"
        mantissa, exponent = s.split("e")
        if "." in mantissa:
            mantissa = mantissa.rstrip("0").rstrip(".")
        return f"{mantissa}e{int(exponent):+d}"
    s = f"{rounded:f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def convert_line(line: str) -> str:
    """Обрабатывает строку вида 'convert 5 km to miles'."""
    m = _CONVERT_RE.match(line)
    if not m:
        raise ConvertErr("ожидается формат: convert ЧИСЛО ЕД1 to ЕД2")

    number_text, unit_from_original, unit_to_original = m.groups()

    try:
        value = Decimal(number_text)
    except InvalidOperation as exc:
        raise ConvertErr(f"некорректное число '{number_text}'") from exc
    if not value.is_finite():
        raise ConvertErr("некорректное число")

    unit_from = unit_from_original.lower()
    unit_to = unit_to_original.lower()

    with localcontext() as ctx:
        ctx.prec = 50

        if unit_from in _LENGTH_FACTORS and unit_to in _LENGTH_FACTORS:
            result = value * _LENGTH_FACTORS[unit_from] / _LENGTH_FACTORS[unit_to]
        elif unit_from in _MASS_FACTORS and unit_to in _MASS_FACTORS:
            result = value * _MASS_FACTORS[unit_from] / _MASS_FACTORS[unit_to]
        elif unit_from in _TIME_FACTORS and unit_to in _TIME_FACTORS:
            result = value * _TIME_FACTORS[unit_from] / _TIME_FACTORS[unit_to]
        elif unit_from in _TEMPERATURE_UNITS and unit_to in _TEMPERATURE_UNITS:
            src = _TEMPERATURE_UNITS[unit_from]
            dst = _TEMPERATURE_UNITS[unit_to]
            celsius = _to_celsius(value, src)
            if celsius < Decimal("-273.15"):
                raise ConvertErr("температура ниже абсолютного нуля")
            result = _from_celsius(celsius, dst)
        else:
            known = (
                set(_LENGTH_FACTORS)
                | set(_MASS_FACTORS)
                | set(_TIME_FACTORS)
                | set(_TEMPERATURE_UNITS)
            )
            if unit_from not in known:
                raise ConvertErr(f"неизвестная единица '{unit_from_original}'")
            if unit_to not in known:
                raise ConvertErr(f"неизвестная единица '{unit_to_original}'")
            raise ConvertErr(
                f"несовместимые единицы '{unit_from_original}' и '{unit_to_original}'"
            )

    return f"{_format_significant6(result)} {unit_to_original}"


def _to_celsius(value: Decimal, scale: str) -> Decimal:
    if scale == "C":
        return value
    if scale == "F":
        return (value - Decimal("32")) * Decimal("5") / Decimal("9")
    # K
    return value - Decimal("273.15")


def _from_celsius(celsius: Decimal, scale: str) -> Decimal:
    if scale == "C":
        return celsius
    if scale == "F":
        return celsius * Decimal("9") / Decimal("5") + Decimal("32")
    # K
    return celsius + Decimal("273.15")