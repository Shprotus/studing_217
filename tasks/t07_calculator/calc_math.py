import math
import re
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation, localcontext


class MathCalcError(Exception):
    """Ошибка вычисления выражения или некорректного числа."""
    pass


# Допустимые функции и константы
_BUILTIN_FUNCS = {
    "sqrt", "ln", "log", "abs", "sin", "cos", "tan", "exp"
}
_BUILTIN_CONSTS = {
    "pi": Decimal(str(math.pi)),
    "e": Decimal(str(math.e)),
}

_MAX_INT_DIGITS = 1000
_MAX_DECIMAL = Decimal("1.7976931348623157e+308")
_MIN_DECIMAL = Decimal("1e-1000")

# Токенайзер: числа (целые, десятичные, экспоненциальные), операторы, идентификаторы
_TOKEN_PATTERN = re.compile(
    r'\s*(?:'
    r'([0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?|\.[0-9]+(?:[eE][+-]?[0-9]+)?)'
    r'|(\*\*|[+\-*/^(),])'
    r'|([A-Za-z_][A-Za-z0-9_]*)'
    r'|(\S)'
    r')'
)


def format_number(value, precision: int = 10, matrix_mode: bool = False) -> str:
    """Форматирует число по правилам задачи."""
    if isinstance(value, int) and not isinstance(value, bool):
        if abs(value) >= 10 ** _MAX_INT_DIGITS:
            raise MathCalcError("число слишком велико")
        return str(value)

    d = value if isinstance(value, Decimal) else Decimal(str(value))
    if not d.is_finite():
        raise MathCalcError("некорректное число")
    if abs(d) > _MAX_DECIMAL:
        raise MathCalcError("число слишком велико")
    if d == 0:
        return "0.0"

    # Экспоненциальная запись для очень больших/малых чисел (кроме режима матрицы)
    if not matrix_mode and (abs(d) >= Decimal("1e15") or abs(d) < Decimal("1e-6")):
        with localcontext() as ctx:
            ctx.prec = precision + 10
            ctx.rounding = ROUND_HALF_UP
            s = f"{d:.{precision}e}"
        mantissa, exp_part = s.split("e")
        if "." in mantissa:
            mantissa = mantissa.rstrip("0").rstrip(".")
        return f"{mantissa}e{int(exp_part):+d}"

    # Обычная запись с округлением до precision знаков после запятой
    quantum = Decimal("1") if precision == 0 else Decimal("1." + "0" * precision)
    rounded = d.quantize(quantum, rounding=ROUND_HALF_UP)
    if rounded == 0:
        return "0.0"

    s = f"{rounded:f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
        if "." not in s:
            s += ".0"
    else:
        s += ".0"
    return s


def _as_float(x) -> float:
    return float(x)


def _float_to_value(x: float):
    if not math.isfinite(x):
        raise MathCalcError("результат не определён")
    if abs(x) < 1e-12:
        return Decimal("0")
    return Decimal(f"{x:.15g}")


def tokenize(expr: str):
    """Разбивает выражение на токены."""
    pos = 0
    tokens = []
    while pos < len(expr):
        m = _TOKEN_PATTERN.match(expr, pos)
        if not m:
            break
        pos = m.end()
        num_s, op_s, ident_s, bad_s = m.groups()
        if bad_s:
            raise MathCalcError(f"недопустимый символ '{bad_s}'")
        if num_s:
            if "." not in num_s and "e" not in num_s.lower():
                if len(num_s) > _MAX_INT_DIGITS:
                    raise MathCalcError("число слишком велико")
                tokens.append(("INT", int(num_s)))
            else:
                try:
                    d = Decimal(num_s)
                except InvalidOperation as exc:
                    raise MathCalcError(f"некорректное число '{num_s}'") from exc
                if not d.is_finite() or abs(d) >= Decimal("1e1000"):
                    raise MathCalcError("число слишком велико")
                tokens.append(("DEC", d))
        elif op_s:
            tokens.append(("OP", "^" if op_s == "**" else op_s))
        elif ident_s:
            tokens.append(("ID", ident_s))
    if not tokens:
        raise MathCalcError("пустое выражение")
    return tokens


def evaluate_expression(expr: str, variables: dict | None = None):
    """Вычисляет математическое выражение с приоритетами операций."""
    env = variables or {}
    tokens = tokenize(expr)
    index = 0

    def look():
        return tokens[index] if index < len(tokens) else None

    def take():
        nonlocal index
        t = tokens[index]
        index += 1
        return t

    def parse_sum():
        left = parse_product()
        while look() and look()[1] in ("+", "-"):
            op = take()[1]
            right = parse_product()
            if isinstance(left, int) and isinstance(right, int):
                left = left + right if op == "+" else left - right
            else:
                with localcontext() as ctx:
                    ctx.prec = 80
                    left = (
                        Decimal(left) + Decimal(right)
                        if op == "+"
                        else Decimal(left) - Decimal(right)
                    )
            limit = 10 ** _MAX_INT_DIGITS if isinstance(left, int) else _MAX_DECIMAL
            if abs(left) >= limit:
                raise MathCalcError("переполнение")
        return left

    def parse_product():
        left = parse_prefix()
        while look() and look()[1] in ("*", "/"):
            op = take()[1]
            right = parse_prefix()
            if op == "*":
                if isinstance(left, int) and isinstance(right, int):
                    left = left * right
                else:
                    with localcontext() as ctx:
                        ctx.prec = 80
                        left = Decimal(left) * Decimal(right)
            else:
                if right == 0:
                    raise MathCalcError("деление на ноль")
                with localcontext() as ctx:
                    ctx.prec = 80
                    left = Decimal(left) / Decimal(right)
            limit = 10 ** _MAX_INT_DIGITS if isinstance(left, int) else _MAX_DECIMAL
            if abs(left) >= limit:
                raise MathCalcError("переполнение")
        return left

    def parse_prefix():
        if look() and look()[1] in ("+", "-"):
            op = take()[1]
            val = parse_prefix()
            return -val if op == "-" else val
        return parse_power()

    def parse_power():
        base = parse_primary()
        if look() and look()[1] == "^":
            take()
            exponent = parse_prefix()
            if base == 0 and exponent == 0:
                raise MathCalcError("неопределённость 0^0")
            if isinstance(base, int) and isinstance(exponent, int):
                if exponent >= 0:
                    if base not in (-1, 0, 1):
                        if exponent * math.log10(abs(base)) >= _MAX_INT_DIGITS:
                            raise MathCalcError("переполнение степени")
                    return base ** exponent
                if base == 0:
                    raise MathCalcError("деление на ноль при отрицательной степени")
                with localcontext() as ctx:
                    ctx.prec = 80
                    return Decimal(1) / (Decimal(base) ** (-exponent))
            b, e = _as_float(base), _as_float(exponent)
            if b == 0 and e < 0:
                raise MathCalcError("деление на ноль")
            if b < 0 and not float(e).is_integer():
                raise MathCalcError("дробная степень отрицательного числа")
            try:
                result = math.pow(b, e)
            except OverflowError as exc:
                raise MathCalcError("переполнение степени") from exc
            return _float_to_value(result)
        return base

    def parse_primary():
        t = look()
        if not t:
            raise MathCalcError("неожиданный конец выражения")
        kind, val = t
        if kind in ("INT", "DEC"):
            take()
            return val
        if kind == "OP" and val == "(":
            take()
            inner = parse_sum()
            if not look() or look()[1] != ")":
                raise MathCalcError("не закрыта скобка")
            take()
            return inner
        if kind == "ID":
            take()
            if look() and look()[1] == "(":
                if val not in _BUILTIN_FUNCS:
                    raise MathCalcError(f"неизвестная функция '{val}'")
                take()
                args = []
                if not look() or look()[1] != ")":
                    args.append(parse_sum())
                    while look() and look()[1] == ",":
                        take()
                        args.append(parse_sum())
                if not look() or look()[1] != ")":
                    raise MathCalcError("ожидалась закрывающая скобка функции")
                take()
                return _call_function(val, args)
            if val in env:
                return env[val]
            if val in _BUILTIN_CONSTS:
                return _BUILTIN_CONSTS[val]
            raise MathCalcError(f"неизвестная переменная '{val}'")
        raise MathCalcError(f"неожиданный токен '{val}'")

    def _call_function(name: str, args: list):
        if name == "log":
            if len(args) not in (1, 2):
                raise MathCalcError("log принимает 1 или 2 аргумента")
            x = _as_float(args[0])
            if x <= 0:
                raise MathCalcError("логарифм определён только для положительных чисел")
            if len(args) == 1:
                return _float_to_value(math.log10(x))
            b = _as_float(args[1])
            if b <= 0 or b == 1:
                raise MathCalcError("некорректное основание логарифма")
            return _float_to_value(math.log(x, b))
        if len(args) != 1:
            raise MathCalcError(f"функция {name} принимает 1 аргумент")
        a = args[0]
        if name == "abs":
            return abs(a)
        x = _as_float(a)
        if name == "sqrt":
            if x < 0:
                raise MathCalcError("корень из отрицательного числа")
            return _float_to_value(math.sqrt(x))
        if name == "ln":
            if x <= 0:
                raise MathCalcError("логарифм определён только для положительных чисел")
            return _float_to_value(math.log(x))
        if name == "sin":
            r = math.sin(x)
            return Decimal("0") if abs(r) < 1e-12 else _float_to_value(r)
        if name == "cos":
            r = math.cos(x)
            return Decimal("0") if abs(r) < 1e-12 else _float_to_value(r)
        if name == "tan":
            if abs(math.cos(x)) < 1e-12:
                raise MathCalcError("тангенс не определён")
            r = math.tan(x)
            return Decimal("0") if abs(r) < 1e-12 else _float_to_value(r)
        if name == "exp":
            try:
                return _float_to_value(math.exp(x))
            except OverflowError as exc:
                raise MathCalcError("переполнение exp") from exc
        raise MathCalcError(f"неизвестная функция '{name}'")

    result = parse_sum()
    if index < len(tokens):
        raise MathCalcError(f"лишний текст '{tokens[index][1]}'")
    return result


# Совместимые псевдонимы под старые имена
MathErr = MathCalcError
eval_expr = evaluate_expression