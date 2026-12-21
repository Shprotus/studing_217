"""Конвертер величин для калькулятора."""

import math
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext

NUMBER_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")

LENGTH = {
    "m": 1.0,
    "km": 1000.0,
    "cm": 0.01,
    "mm": 0.001,
    "mi": 1609.344, "mile": 1609.344, "miles": 1609.344,
    "ft": 0.3048, "foot": 0.3048, "feet": 0.3048,
    "in": 0.0254, "inch": 0.0254, "inches": 0.0254,
    "yd": 0.9144, "yard": 0.9144, "yards": 0.9144,
}
MASS = {
    "kg": 1.0,
    "g": 0.001,
    "mg": 1e-6,
    "t": 1000.0, "ton": 1000.0, "tonne": 1000.0, "tonnes": 1000.0,
    "lb": 0.45359237, "lbs": 0.45359237, "pound": 0.45359237, "pounds": 0.45359237,
    "oz": 0.028349523125, "ounce": 0.028349523125, "ounces": 0.028349523125,
}
TIME = {
    "s": 1.0, "sec": 1.0,
    "min": 60.0,
    "h": 3600.0, "hr": 3600.0, "hour": 3600.0, "hours": 3600.0,
    "day": 86400.0, "days": 86400.0,
}
TEMPERATURE = {
    "c": "C", "°c": "C", "celsius": "C",
    "f": "F", "°f": "F", "fahrenheit": "F",
    "k": "K", "kelvin": "K",
}


class ConvertError(Exception):
    """Ошибка конвертации."""


def parse_number(text):
    if not NUMBER_RE.match(text):
        raise ConvertError(f"неверное число {text}")
    value = float(text)
    if not math.isfinite(value):
        raise ConvertError(f"неверное число {text}")
    return value


def convert_temperature(value, source, target):
    if source == "C":
        kelvin = value + 273.15
    elif source == "F":
        kelvin = (value - 32.0) * 5.0 / 9.0 + 273.15
    else:
        kelvin = value
    if kelvin < 0:
        raise ConvertError("температура ниже абсолютного нуля")
    if target == "C":
        return kelvin - 273.15
    if target == "F":
        return kelvin * 9.0 / 5.0 - 459.67
    return kelvin


def format_result(value):
    """Не больше 6 значащих цифр, половина - от нуля."""
    if value == 0:
        return "0"
    negative = value < 0
    absolute = abs(value)
    with localcontext() as context:
        context.prec = 80
        number = Decimal(str(absolute))
        exponent = number.adjusted()
        if absolute >= 1e15 or absolute < 1e-6:
            mantissa = number.scaleb(-exponent)
            rounded = mantissa.quantize(Decimal(1).scaleb(-5), rounding=ROUND_HALF_UP)
            if rounded >= 10:
                rounded = rounded.scaleb(-1)
                exponent += 1
            text = format(rounded, "f").rstrip("0").rstrip(".")
            if not text:
                text = "0"
            return f"{'-' if negative else ''}{text}e{exponent:+d}"
        quantum = Decimal(1).scaleb(exponent - 5)
        rounded = number.quantize(quantum, rounding=ROUND_HALF_UP)
        if rounded == 0:
            return "0"
        text = format(rounded, "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return ("-" if negative else "") + text


def convert(text):
    """Выполняет команду convert (без слова convert)."""
    tokens = text.split()
    if len(tokens) != 4:
        raise ConvertError("ожидается формат: convert число единица to единица")
    number_text, source_text, word, target_text = tokens
    if word.lower() not in ("to", "in"):
        raise ConvertError("между единицами должно быть слово to или in")
    value = parse_number(number_text)
    source_lower = source_text.lower()
    target_lower = target_text.lower()

    for table in (LENGTH, MASS, TIME):
        if source_lower in table or target_lower in table:
            if source_lower not in table:
                raise ConvertError(f"неизвестная единица {source_text}")
            if target_lower not in table:
                raise ConvertError(f"неизвестная единица {target_text}")
            if source_lower not in table or target_lower not in table:
                raise ConvertError("единицы относятся к разным величинам")
            # Проверяем, что обе единицы из одной таблицы.
            same = any(source_lower in t and target_lower in t for t in (LENGTH, MASS, TIME))
            if not same:
                raise ConvertError("единицы относятся к разным величинам")
            result = value * table[source_lower] / table[target_lower]
            return f"{format_result(result)} {target_text}"

    if source_lower in TEMPERATURE or target_lower in TEMPERATURE:
        if source_lower not in TEMPERATURE:
            raise ConvertError(f"неизвестная единица {source_text}")
        if target_lower not in TEMPERATURE:
            raise ConvertError(f"неизвестная единица {target_text}")
        source = TEMPERATURE[source_lower]
        target = TEMPERATURE[target_lower]
        result = convert_temperature(value, source, target)
        return f"{format_result(result)} {target_text}"

    raise ConvertError(f"неизвестная единица {source_text}")
