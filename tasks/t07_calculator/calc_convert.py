import re
from decimal import ROUND_HALF_UP, Context, Decimal
from fractions import Fraction

CONTEXT = Context(prec=200)
NUMBER = re.compile(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
ABSOLUTE_ZERO = Fraction("273.15")

LENGTH = {"m": "1", "meter": "1", "meters": "1", "km": "1000", "cm": "0.01", "mm": "0.001", "mi": "1609.344", "mile": "1609.344",
          "miles": "1609.344", "ft": "0.3048", "foot": "0.3048", "feet": "0.3048", "in": "0.0254",
          "inch": "0.0254", "inches": "0.0254", "yd": "0.9144", "yard": "0.9144", "yards": "0.9144"}
MASS = {"kg": "1", "g": "0.001", "mg": "0.000001", "t": "1000", "ton": "1000", "tonne": "1000",
        "tonnes": "1000", "lb": "0.45359237", "lbs": "0.45359237", "pound": "0.45359237",
        "pounds": "0.45359237", "oz": "0.028349523125", "ounce": "0.028349523125",
        "ounces": "0.028349523125"}
TIME = {"s": "1", "sec": "1", "min": "60", "h": "3600", "hr": "3600", "hour": "3600", "hours": "3600",
        "day": "86400", "days": "86400"}
TEMPERATURE = {"c": "C", "°c": "C", "celsius": "C", "f": "F", "°f": "F", "fahrenheit": "F",
               "k": "K", "kelvin": "K"}

UNITS = {}
for group, table in (("length", LENGTH), ("mass", MASS), ("time", TIME)):
    for name, factor in table.items():
        UNITS[name] = (group, Fraction(factor))
for name, kind in TEMPERATURE.items():
    UNITS[name] = ("temperature", kind)


def find_unit(text):
    unit = UNITS.get(text.lower())
    if unit is None:
        raise ValueError(f"неизвестная единица «{text}»")
    return unit


def to_kelvin(value, kind):
    if kind == "C":
        kelvin = value + ABSOLUTE_ZERO
    elif kind == "F":
        kelvin = (value - 32) * 5 / 9 + ABSOLUTE_ZERO
    else:
        kelvin = value
    if kelvin < 0:
        raise ValueError("температура ниже абсолютного нуля")
    return kelvin


def from_kelvin(kelvin, kind):
    if kind == "C":
        return kelvin - ABSOLUTE_ZERO
    if kind == "F":
        return (kelvin - ABSOLUTE_ZERO) * 9 / 5 + 32
    return kelvin


def significant(value, digits=6):
    if value == 0:
        return "0"
    sign = "-" if value < 0 else ""
    value = abs(value)
    number = CONTEXT.divide(Decimal(value.numerator), Decimal(value.denominator))
    step = Decimal(1).scaleb(number.adjusted() - digits + 1)
    rounded = number.quantize(step, rounding=ROUND_HALF_UP, context=CONTEXT)
    if value >= 10 ** 15 or value < Fraction(1, 10 ** 6):
        exponent = rounded.adjusted()
        text = format(rounded.scaleb(-exponent), "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return f"{sign}{text}e{'+' if exponent >= 0 else '-'}{abs(exponent)}"
    text = format(rounded, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return sign + text


def convert(text):
    words = text.split()
    if len(words) != 4 or words[2].lower() not in ("to", "in"):
        raise ValueError("формат команды: convert ЧИСЛО ЕДИНИЦА to ЕДИНИЦА")
    if not NUMBER.fullmatch(words[0]):
        raise ValueError(f"«{words[0]}» - не число")
    number = Decimal(words[0])
    if abs(number.adjusted()) > 400:
        raise ValueError("слишком большое или слишком малое число")
    value = Fraction(number)
    source_group, source = find_unit(words[1])
    target_group, target = find_unit(words[3])
    if source_group != target_group:
        raise ValueError(f"нельзя перевести {words[1]} в {words[3]}: разные величины")
    if source_group == "temperature":
        result = from_kelvin(to_kelvin(value, source), target)
    else:
        result = value * source / target
    return significant(result), words[3]
