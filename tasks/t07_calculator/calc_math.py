import math
import re
from decimal import ROUND_HALF_UP, Context, Decimal

LIMIT = 10 ** 1000
CONTEXT = Context(prec=600)
TOKEN = re.compile(
    r"\s*(?:(?P<number>(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)"
    r"|(?P<name>[^\W\d]\w*)"
    r"|(?P<op>\*\*|[-+*/^(),]))"
)
NUMBER = re.compile(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
INTEGER = re.compile(r"[+-]?[0-9]+")


def check_number(value):
    if isinstance(value, int):
        if value.bit_length() >= 3322 and abs(value) >= LIMIT:
            raise ValueError("число слишком велико: целые должны быть меньше 10^1000")
    elif math.isinf(value) or math.isnan(value):
        raise ValueError("результат слишком велик")
    return value


def number_value(text):
    if INTEGER.fullmatch(text):
        return check_number(int(text))
    return check_number(float(text))


def parse_number(text):
    if not NUMBER.fullmatch(text):
        raise ValueError(f"«{text}» - не число")
    return number_value(text)


def tokenize(text):
    tokens = []
    pos = 0
    while pos < len(text):
        match = TOKEN.match(text, pos)
        if match is None:
            if text[pos:].strip() == "":
                break
            bad = text[pos:].strip()[0]
            raise ValueError(f"недопустимый символ «{bad}»")
        kind = match.lastgroup
        tokens.append((kind, match.group(kind)))
        pos = match.end()
    return tokens


def power_of(base, exponent):
    if base == 0 and exponent == 0:
        raise ValueError("0 в степени 0 не определено")
    if base == 0 and exponent < 0:
        raise ValueError("деление на ноль")
    if isinstance(base, int) and isinstance(exponent, int):
        if exponent >= 0:
            if abs(base) > 1 and exponent * math.log2(abs(base)) > 3400:
                raise ValueError("число слишком велико: целые должны быть меньше 10^1000")
            return base ** exponent
        return base ** exponent
    try:
        return math.pow(base, exponent)
    except ValueError:
        raise ValueError("возведение в степень не определено для этих чисел")


def small(value):
    if abs(value) < 1e-12:
        return 0.0
    return value


def f_sqrt(x):
    if x < 0:
        raise ValueError("корень из отрицательного числа не определён")
    return math.sqrt(x)


def f_ln(x):
    if x <= 0:
        raise ValueError("логарифм определён только для положительных чисел")
    return math.log(x)


def f_log(x, base=None):
    if x <= 0:
        raise ValueError("логарифм определён только для положительных чисел")
    if base is None:
        return math.log10(x)
    if base <= 0 or base == 1:
        raise ValueError("основание логарифма должно быть положительным и не равным 1")
    return math.log(x) / math.log(base)


def f_tan(x):
    if abs(math.cos(x)) < 1e-12:
        raise ValueError("тангенс в этой точке не определён")
    return small(math.tan(x))


FUNCTIONS = {
    "sqrt": (f_sqrt, 1, 1),
    "ln": (f_ln, 1, 1),
    "log": (f_log, 1, 2),
    "abs": (abs, 1, 1),
    "sin": (lambda x: small(math.sin(x)), 1, 1),
    "cos": (lambda x: small(math.cos(x)), 1, 1),
    "tan": (f_tan, 1, 1),
    "exp": (math.exp, 1, 1),
}


def call(name, args):
    if name not in FUNCTIONS:
        raise ValueError(f"неизвестная функция «{name}»")
    function, low, high = FUNCTIONS[name]
    if not low <= len(args) <= high:
        raise ValueError(f"у функции {name} неверное число аргументов: {len(args)}")
    return function(*args)


class Parser:
    def __init__(self, text, variables):
        self.tokens = tokenize(text)
        self.pos = 0
        self.variables = variables

    def peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return ("end", "")

    def is_op(self, *names):
        kind, text = self.peek()
        return kind == "op" and text in names

    def take(self):
        token = self.peek()
        self.pos += 1
        return token

    def run(self):
        if not self.tokens:
            raise ValueError("пустое выражение")
        value = self.expression()
        if self.pos != len(self.tokens):
            raise ValueError(f"неожиданный элемент «{self.peek()[1]}»")
        return value

    def expression(self):
        value = self.term()
        while self.is_op("+", "-"):
            op = self.take()[1]
            right = self.term()
            value = check_number(value + right if op == "+" else value - right)
        return value

    def term(self):
        value = self.unary()
        while self.is_op("*", "/"):
            op = self.take()[1]
            right = self.unary()
            if op == "*":
                value = check_number(value * right)
            else:
                if right == 0:
                    raise ValueError("деление на ноль")
                value = check_number(value / right)
        return value

    def unary(self):
        if self.is_op("-"):
            self.take()
            return -self.unary()
        if self.is_op("+"):
            self.take()
            return self.unary()
        return self.power()

    def power(self):
        base = self.atom()
        if self.is_op("^", "**"):
            self.take()
            return check_number(power_of(base, self.exponent()))
        return base

    def exponent(self):
        if self.is_op("-"):
            self.take()
            return -self.exponent()
        if self.is_op("+"):
            self.take()
            return self.exponent()
        return self.power()

    def atom(self):
        kind, text = self.take()
        if kind == "number":
            return number_value(text)
        if kind == "name":
            if self.is_op("("):
                self.take()
                return check_number(call(text, self.arguments()))
            if text in self.variables:
                return self.variables[text]
            if text == "pi":
                return math.pi
            if text == "e":
                return math.e
            if text in FUNCTIONS:
                raise ValueError(f"после функции {text} нужны скобки")
            raise ValueError(f"неизвестная переменная «{text}»")
        if kind == "op" and text == "(":
            value = self.expression()
            if not self.is_op(")"):
                raise ValueError("не хватает закрывающей скобки")
            self.take()
            return value
        if kind == "end":
            raise ValueError("выражение оборвано")
        raise ValueError(f"неожиданный элемент «{text}»")

    def arguments(self):
        args = []
        if self.is_op(")"):
            self.take()
            return args
        while True:
            args.append(self.expression())
            if self.is_op(","):
                self.take()
            elif self.is_op(")"):
                self.take()
                return args
            else:
                raise ValueError("в вызове функции нужна запятая или закрывающая скобка")


def calculate(text, variables=None):
    try:
        return Parser(text, variables or {}).run()
    except OverflowError:
        raise ValueError("число слишком велико")
    except RecursionError:
        raise ValueError("выражение слишком вложенное")


def exponent_text(number, precision):
    sign = "-" if number < 0 else ""
    number = abs(number)
    exponent = number.adjusted()
    mantissa = number.scaleb(-exponent)
    step = Decimal(1).scaleb(-precision)
    mantissa = mantissa.quantize(step, rounding=ROUND_HALF_UP, context=CONTEXT)
    if mantissa >= 10:
        mantissa = mantissa.scaleb(-1)
        exponent += 1
    text = format(mantissa, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return f"{sign}{text}e{'+' if exponent >= 0 else '-'}{abs(exponent)}"


def format_float(value, precision, plain):
    if value == 0:
        return "0.0"
    number = Decimal(repr(value))
    if not plain and (abs(value) >= 1e15 or abs(value) < 1e-6):
        return exponent_text(number, precision)
    step = Decimal(1).scaleb(-precision)
    rounded = number.quantize(step, rounding=ROUND_HALF_UP, context=CONTEXT)
    if rounded == 0:
        return "0.0"
    text = format(rounded, "f")
    if "." in text:
        text = text.rstrip("0")
        if text.endswith("."):
            text += "0"
    else:
        text += ".0"
    return text


def format_number(value, precision, plain=False):
    if isinstance(value, int):
        return str(value)
    return format_float(value, precision, plain)
