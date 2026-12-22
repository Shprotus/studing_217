import re
from decimal import Decimal, InvalidOperation


class LogicErr(Exception):
    """Ошибка в логическом выражении."""
    pass


_TOKEN_RE = re.compile(
    r'\s*(?:'
    r'(==|!=|<=|>=|<|>|\(|\)|[+-])'
    r'|((?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)'
    r'|([A-Za-z_][A-Za-z0-9_]*)'
    r'|(\S)'
    r')'
)

_COMPARE_OPS = ("==", "!=", "<=", ">=", "<", ">")
_KEYWORDS = ("AND", "OR", "NOT")


def is_logic_expr(line: str) -> bool:
    """Определяет, является ли строка логическим выражением."""
    for op, _, ident, _ in _TOKEN_RE.findall(line):
        if op in _COMPARE_OPS:
            return True
        if ident and ident.upper() in ("AND", "OR", "NOT", "TRUE", "FALSE"):
            return True
    return False


def _parse_number(text: str):
    if "." not in text and "e" not in text.lower():
        return int(text)
    try:
        d = Decimal(text)
    except InvalidOperation as exc:
        raise LogicErr(f"некорректное число '{text}'") from exc
    if not d.is_finite():
        raise LogicErr("некорректное число")
    return d


def eval_logic(expr: str, env: dict | None = None) -> bool:
    """Вычисляет логическое выражение (AND/OR/NOT, сравнения, true/false)."""
    env = env or {}

    tokens = []
    for op, num, ident, bad in _TOKEN_RE.findall(expr):
        if bad:
            raise LogicErr(f"недопустимый символ '{bad}'")
        if op:
            tokens.append(("OP", op))
        elif num:
            tokens.append(("NUM", _parse_number(num)))
        elif ident:
            upper = ident.upper()
            if upper in _KEYWORDS:
                tokens.append(("KW", upper))
            elif upper == "TRUE":
                tokens.append(("BOOL", True))
            elif upper == "FALSE":
                tokens.append(("BOOL", False))
            else:
                if ident not in env:
                    raise LogicErr(f"неизвестная переменная '{ident}'")
                value = env[ident]
                tokens.append(("BOOL" if isinstance(value, bool) else "NUM", value))

    if not tokens:
        raise LogicErr("пустое логическое выражение")

    pos = 0

    def current():
        return tokens[pos] if pos < len(tokens) else None

    def advance():
        nonlocal pos
        token = tokens[pos]
        pos += 1
        return token

    def parse_or():
        left = parse_and()
        while current() == ("KW", "OR"):
            advance()
            right = parse_and()
            if not isinstance(left, bool) or not isinstance(right, bool):
                raise LogicErr("OR требует логические значения")
            left = left or right
        return left

    def parse_and():
        left = parse_not()
        while current() == ("KW", "AND"):
            advance()
            right = parse_not()
            if not isinstance(left, bool) or not isinstance(right, bool):
                raise LogicErr("AND требует логические значения")
            left = left and right
        return left

    def parse_not():
        if current() == ("KW", "NOT"):
            advance()
            value = parse_not()
            if not isinstance(value, bool):
                raise LogicErr("NOT требует логическое значение")
            return not value
        return parse_comparison()

    def parse_comparison():
        left = parse_atom()
        if current() and current()[0] == "OP" and current()[1] in _COMPARE_OPS:
            op = advance()[1]
            right = parse_atom()
            if type(left) is bool or type(right) is bool:
                if not (
                    type(left) is bool
                    and type(right) is bool
                    and op in ("==", "!=")
                ):
                    raise LogicErr("некорректное сравнение логических значений")
                return (left == right) if op == "==" else (left != right)
            a, b = Decimal(left), Decimal(right)
            return {
                "==": a == b,
                "!=": a != b,
                "<": a < b,
                "<=": a <= b,
                ">": a > b,
                ">=": a >= b,
            }[op]
        return left

    def parse_atom():
        if current() and current()[0] == "OP" and current()[1] in ("+", "-"):
            op = advance()[1]
            value = parse_atom()
            if type(value) is bool:
                raise LogicErr("унарный знак неприменим к логическому значению")
            return -value if op == "-" else value
        token = current()
        if not token:
            raise LogicErr("неожиданный конец выражения")
        if token == ("OP", "("):
            advance()
            value = parse_or()
            if current() != ("OP", ")"):
                raise LogicErr("не закрыта скобка")
            advance()
            return value
        if token[0] in ("BOOL", "NUM"):
            advance()
            return token[1]
        raise LogicErr(f"неожиданный токен '{token[1]}'")

    result = parse_or()
    if pos < len(tokens):
        raise LogicErr(f"лишний токен '{tokens[pos][1]}'")
    if not isinstance(result, bool):
        raise LogicErr("выражение не является логическим")
    return result