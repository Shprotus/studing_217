"""Логические выражения для калькулятора."""

import math
import re

NUMBER_RE = re.compile(r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
KEYWORDS = {"AND", "OR", "NOT", "TRUE", "FALSE"}
COMPARISONS = ("<=", ">=", "==", "!=", "<", ">")


class LogicError(Exception):
    """Ошибка логического выражения."""


def is_bool(value):
    return isinstance(value, bool)


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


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
            raw = match.group(0)
            i = match.end()
            if any(c in raw for c in ".eE"):
                try:
                    value = float(raw)
                except ValueError:
                    raise LogicError(f"неверное число {raw}")
            else:
                value = int(raw)
            if isinstance(value, float) and not math.isfinite(value):
                raise LogicError(f"неверное число {raw}")
            if isinstance(value, int) and abs(value) >= 10 ** 1000:
                raise LogicError("слишком большое число")
            tokens.append(("number", value))
            continue
        if ch.isascii() and (ch.isalpha() or ch == "_"):
            match = NAME_RE.match(text, i)
            raw = match.group(0)
            i = match.end()
            upper = raw.upper()
            if upper in KEYWORDS:
                tokens.append(("keyword", upper))
            else:
                tokens.append(("name", raw))
            continue
        found = False
        for op in COMPARISONS:
            if text.startswith(op, i):
                tokens.append(("cmp", op))
                i += len(op)
                found = True
                break
        if found:
            continue
        if text.startswith("**", i):
            tokens.append(("op", "^"))
            i += 2
            continue
        if ch in "+-*/^()":
            tokens.append(("op", ch))
            i += 1
            continue
        raise LogicError(f"недопустимый символ {ch!r}")
    tokens.append(("end", None))
    return tokens


def check_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise LogicError("ожидалось число")
    if isinstance(value, float) and not math.isfinite(value):
        raise LogicError("число слишком большое")
    if isinstance(value, int) and abs(value) >= 10 ** 1000:
        raise LogicError("слишком большое число")
    return value


def to_float(value):
    try:
        return float(value)
    except OverflowError:
        raise LogicError("число слишком большое для дробной операции")


def add(a, b):
    if isinstance(a, int) and isinstance(b, int):
        return check_number(a + b)
    return check_number(to_float(a) + to_float(b))


def sub(a, b):
    if isinstance(a, int) and isinstance(b, int):
        return check_number(a - b)
    return check_number(to_float(a) - to_float(b))


def mul(a, b):
    if isinstance(a, int) and isinstance(b, int):
        return check_number(a * b)
    return check_number(to_float(a) * to_float(b))


def div(a, b):
    if b == 0:
        raise LogicError("деление на ноль")
    return check_number(to_float(a) / to_float(b))


def power(a, b):
    if a == 0:
        if b <= 0:
            raise LogicError("ноль нельзя возводить в неположительную степень")
        return 0 if isinstance(a, int) and isinstance(b, int) else 0.0
    if isinstance(a, int) and isinstance(b, int) and b >= 0:
        if abs(a) > 1 and b * math.log10(abs(a)) > 1001:
            raise LogicError("слишком большое число")
        return check_number(a ** b)
    if a < 0 and to_float(b) != int(to_float(b)):
        raise LogicError("недопустимая степень")
    try:
        result = to_float(a) ** to_float(b)
    except OverflowError:
        raise LogicError("результат слишком большой")
    except ZeroDivisionError:
        raise LogicError("деление на ноль")
    if isinstance(result, complex):
        raise LogicError("недопустимая степень")
    return check_number(result)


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

    def parse(self):
        value = self.parse_or()
        if self.peek()[0] != "end":
            raise LogicError("лишние символы в логическом выражении")
        if not is_bool(value):
            raise LogicError("выражение должно быть логическим")
        return value

    def parse_or(self):
        value = self.parse_and()
        while self.peek() == ("keyword", "OR"):
            self.take()
            right = self.parse_and()
            if not is_bool(value) or not is_bool(right):
                raise LogicError("операция OR применима только к логическим значениям")
            value = value or right
        return value

    def parse_and(self):
        value = self.parse_not()
        while self.peek() == ("keyword", "AND"):
            self.take()
            right = self.parse_not()
            if not is_bool(value) or not is_bool(right):
                raise LogicError("операция AND применима только к логическим значениям")
            value = value and right
        return value

    def parse_not(self):
        if self.peek() == ("keyword", "NOT"):
            self.take()
            value = self.parse_not()
            if not is_bool(value):
                raise LogicError("операция NOT применима только к логическому значению")
            return not value
        return self.parse_comparison()

    def parse_comparison(self):
        left = self.parse_arith()
        if self.peek()[0] != "cmp":
            return left
        operator = self.take()[1]
        right = self.parse_arith()
        if self.peek()[0] == "cmp":
            raise LogicError("цепочка сравнений не поддерживается")
        if is_bool(left) or is_bool(right):
            if operator in ("==", "!=") and is_bool(left) and is_bool(right):
                return (left == right) if operator == "==" else (left != right)
            raise LogicError("сравнение логического значения с числом недопустимо")
        if not is_number(left) or not is_number(right):
            raise LogicError("сравнивать можно только числа")
        if operator == "<":
            return left < right
        if operator == "<=":
            return left <= right
        if operator == ">":
            return left > right
        if operator == ">=":
            return left >= right
        if operator == "==":
            return left == right
        return left != right

    def parse_arith(self):
        value = self.parse_term()
        while self.peek()[0] == "op" and self.peek()[1] in "+-":
            operator = self.take()[1]
            right = self.parse_term()
            self.require_numbers(value, right)
            value = add(value, right) if operator == "+" else sub(value, right)
        return value

    def parse_term(self):
        value = self.parse_unary()
        while self.peek()[0] == "op" and self.peek()[1] in "*/":
            operator = self.take()[1]
            right = self.parse_unary()
            self.require_numbers(value, right)
            value = mul(value, right) if operator == "*" else div(value, right)
        return value

    def require_numbers(self, left, right):
        if not is_number(left) or not is_number(right):
            raise LogicError("арифметическая операция применима только к числам")

    def parse_unary(self):
        if self.peek()[0] == "op" and self.peek()[1] in "+-":
            operator = self.take()[1]
            value = self.parse_unary()
            if not is_number(value):
                raise LogicError("унарный минус применим только к числу")
            return -value if operator == "-" else value
        return self.parse_power()

    def parse_power(self):
        base = self.parse_atom()
        if self.peek() == ("op", "^"):
            self.take()
            exponent = self.parse_unary()
            if not is_number(base) or not is_number(exponent):
                raise LogicError("степень применима только к числам")
            return power(base, exponent)
        return base

    def parse_atom(self):
        token = self.take()
        if token[0] == "number":
            return token[1]
        if token == ("keyword", "TRUE"):
            return True
        if token == ("keyword", "FALSE"):
            return False
        if token[0] == "name":
            name = token[1]
            if name not in self.variables:
                raise LogicError(f"неизвестная переменная {name}")
            return self.variables[name]
        if token == ("op", "("):
            value = self.parse_or()
            if self.take() != ("op", ")"):
                raise LogicError("не закрыта скобка")
            return value
        raise LogicError("неожиданный символ в выражении")


def evaluate(expression, variables=None):
    variables = variables or {}
    tokens = tokenize(expression)
    return Parser(tokens, variables).parse()
