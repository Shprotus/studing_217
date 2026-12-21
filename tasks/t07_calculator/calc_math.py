"""Математические выражения и числа для калькулятора."""

import math
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext

NUMBER_RE = re.compile(r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
MAX_DIGITS = 1000
FUNCTIONS = {"sqrt", "ln", "log", "abs", "sin", "cos", "tan", "exp"}
CONSTANTS = {"pi": math.pi, "e": math.e}


class MathError(Exception):
    """Ошибка вычисления выражения."""


def _check_number(value):
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            raise MathError("результат слишком большой или не определён")
    elif isinstance(value, int) and abs(value) >= 10 ** MAX_DIGITS:
        raise MathError("слишком большое целое число")
    return value


def _to_float(value):
    try:
        result = float(value)
    except OverflowError:
        raise MathError("число слишком большое для дробной операции")
    return result


def _add(a, b):
    if isinstance(a, int) and isinstance(b, int):
        return _check_number(a + b)
    return _check_number(_to_float(a) + _to_float(b))


def _sub(a, b):
    if isinstance(a, int) and isinstance(b, int):
        return _check_number(a - b)
    return _check_number(_to_float(a) - _to_float(b))


def _mul(a, b):
    if isinstance(a, int) and isinstance(b, int):
        return _check_number(a * b)
    return _check_number(_to_float(a) * _to_float(b))


def _div(a, b):
    if b == 0:
        raise MathError("деление на ноль")
    return _check_number(_to_float(a) / _to_float(b))


def _power(a, b):
    if a == 0:
        if b <= 0:
            raise MathError("ноль нельзя возводить в неположительную степень")
        if isinstance(a, int) and isinstance(b, int):
            return 0
        return 0.0
    if isinstance(a, int) and isinstance(b, int) and b >= 0:
        if abs(a) > 1 and b * math.log10(abs(a)) > MAX_DIGITS + 1:
            raise MathError("слишком большое целое число")
        return _check_number(a ** b)
    if a < 0 and _to_float(b) != int(_to_float(b)):
        raise MathError("отрицательное число нельзя возвести в дробную степень")
    try:
        result = _to_float(a) ** _to_float(b)
    except OverflowError:
        raise MathError("результат слишком большой")
    except ZeroDivisionError:
        raise MathError("деление на ноль")
    if isinstance(result, complex):
        raise MathError("недопустимая степень")
    return _check_number(result)


def _one_argument(args, name):
    if len(args) != 1:
        raise MathError(f"функция {name} принимает один аргумент")
    return _to_float(args[0])


def _call_function(name, args):
    if name == "sqrt":
        value = _one_argument(args, name)
        if value < 0:
            raise MathError("корень определён только для неотрицательных чисел")
        return _check_number(math.sqrt(value))
    if name == "ln":
        value = _one_argument(args, name)
        if value <= 0:
            raise MathError("логарифм определён только для положительных чисел")
        return _check_number(math.log(value))
    if name == "log":
        if len(args) == 1:
            value = _to_float(args[0])
            if value <= 0:
                raise MathError("логарифм определён только для положительных чисел")
            return _check_number(math.log10(value))
        if len(args) == 2:
            value = _to_float(args[0])
            base = _to_float(args[1])
            if value <= 0:
                raise MathError("логарифм определён только для положительных чисел")
            if base <= 0 or base == 1:
                raise MathError("основание логарифма должно быть положительным и не равным 1")
            return _check_number(math.log(value) / math.log(base))
        raise MathError("функция log принимает один или два аргумента")
    if name == "abs":
        if len(args) != 1:
            raise MathError("функция abs принимает один аргумент")
        if isinstance(args[0], bool) or not isinstance(args[0], (int, float)):
            raise MathError("функция abs принимает число")
        return _check_number(abs(args[0]))
    if name == "sin":
        value = _one_argument(args, name)
        result = math.sin(value)
        if abs(result) < 1e-12:
            return 0.0
        return _check_number(result)
    if name == "cos":
        value = _one_argument(args, name)
        result = math.cos(value)
        if abs(result) < 1e-12:
            return 0.0
        return _check_number(result)
    if name == "tan":
        value = _one_argument(args, name)
        if abs(math.cos(value)) < 1e-12:
            raise MathError("тангенс не определён")
        result = math.tan(value)
        if abs(result) < 1e-12:
            return 0.0
        return _check_number(result)
    if name == "exp":
        value = _one_argument(args, name)
        try:
            result = math.exp(value)
        except OverflowError:
            raise MathError("результат слишком большой")
        return _check_number(result)
    raise MathError(f"неизвестная функция {name}")


def tokenize(text):
    tokens = []
    i = 0
    length = len(text)
    while i < length:
        ch = text[i]
        if ch.isspace():
            i += 1
            continue
        if ("0" <= ch <= "9") or (ch == "." and i + 1 < length and "0" <= text[i + 1] <= "9"):
            match = NUMBER_RE.match(text, i)
            if not match:
                raise MathError("неверная запись числа")
            raw = match.group(0)
            i = match.end()
            if any(c in raw for c in ".eE"):
                try:
                    value = float(raw)
                except ValueError:
                    raise MathError(f"неверное число {raw}")
            else:
                value = int(raw)
            _check_number(value)
            tokens.append(("number", value))
            continue
        if ch.isascii() and (ch.isalpha() or ch == "_"):
            match = NAME_RE.match(text, i)
            raw = match.group(0)
            i = match.end()
            tokens.append(("name", raw))
            continue
        if text.startswith("**", i):
            tokens.append(("op", "^"))
            i += 2
            continue
        if ch in "+-*/^(),":
            tokens.append(("op", ch))
            i += 1
            continue
        raise MathError(f"недопустимый символ {ch!r}")
    tokens.append(("end", None))
    return tokens


class Parser:
    def __init__(self, tokens, variables):
        self.tokens = tokens
        self.pos = 0
        self.variables = variables

    def peek(self):
        return self.tokens[self.pos]

    def take(self):
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def expect_op(self, op):
        token = self.take()
        if token[0] != "op" or token[1] != op:
            raise MathError(f"ожидался символ {op}")

    def parse(self):
        value = self.parse_expr()
        token = self.peek()
        if token[0] != "end":
            raise MathError("лишние символы в выражении")
        return value

    def parse_expr(self):
        value = self.parse_term()
        while True:
            token = self.peek()
            if token[0] == "op" and token[1] in "+-":
                self.take()
                right = self.parse_term()
                value = _add(value, right) if token[1] == "+" else _sub(value, right)
            else:
                return value

    def parse_term(self):
        value = self.parse_unary()
        while True:
            token = self.peek()
            if token[0] == "op" and token[1] in "*/":
                self.take()
                right = self.parse_unary()
                value = _mul(value, right) if token[1] == "*" else _div(value, right)
            else:
                return value

    def parse_unary(self):
        token = self.peek()
        if token[0] == "op" and token[1] in "+-":
            self.take()
            value = self.parse_unary()
            if token[1] == "-":
                return _check_number(-value)
            return value
        return self.parse_power()

    def parse_power(self):
        base = self.parse_atom()
        token = self.peek()
        if token[0] == "op" and token[1] == "^":
            self.take()
            exponent = self.parse_unary()
            return _power(base, exponent)
        return base

    def parse_atom(self):
        token = self.take()
        if token[0] == "number":
            return token[1]
        if token[0] == "name":
            name = token[1]
            if self.peek() == ("op", "("):
                self.take()
                args = []
                if self.peek() == ("op", ")"):
                    self.take()
                else:
                    while True:
                        args.append(self.parse_expr())
                        nxt = self.take()
                        if nxt == ("op", ")"):
                            break
                        if nxt != ("op", ","):
                            raise MathError("ожидалась запятая или закрывающая скобка")
                if name not in FUNCTIONS:
                    raise MathError(f"неизвестная функция {name}")
                return _call_function(name, args)
            if name in self.variables:
                return self.variables[name]
            if name in CONSTANTS:
                return CONSTANTS[name]
            raise MathError(f"неизвестная переменная {name}")
        if token == ("op", "("):
            value = self.parse_expr()
            self.expect_op(")")
            return value
        raise MathError("неожиданный символ в выражении")


def evaluate(expression, variables=None):
    variables = variables or {}
    tokens = tokenize(expression)
    return Parser(tokens, variables).parse()


def format_number(value, precision=10, plain=False):
    """Форматирует число по правилам калькулятора."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if math.isnan(value) or math.isinf(value):
        raise MathError("результат не является конечным числом")
    if value == 0:
        return "0.0"
    negative = value < 0
    absolute = abs(value)
    with localcontext() as context:
        context.prec = 80
        if not plain and (absolute >= 1e15 or absolute < 1e-6):
            number = Decimal(str(absolute))
            exponent = number.adjusted()
            mantissa = number.scaleb(-exponent)
            quantum = Decimal(1).scaleb(-precision)
            rounded = mantissa.quantize(quantum, rounding=ROUND_HALF_UP)
            if rounded >= 10:
                rounded = rounded.scaleb(-1)
                exponent += 1
            text = format(rounded, "f").rstrip("0").rstrip(".")
            if not text:
                text = "0"
            return f"{'-' if negative else ''}{text}e{exponent:+d}"
        number = Decimal(str(absolute))
        quantum = Decimal(1).scaleb(-precision)
        rounded = number.quantize(quantum, rounding=ROUND_HALF_UP)
        if rounded == 0:
            return "0.0"
        text = format(rounded, "f")
        if "." in text:
            text = text.rstrip("0")
            if text.endswith("."):
                text += "0"
        else:
            text += ".0"
        return ("-" if negative else "") + text
