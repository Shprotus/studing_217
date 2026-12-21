import math
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
}

NUMBER_RE = re.compile(r"^(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?$")
INT_LITERAL_RE = re.compile(r"^\d+$")
ASCII_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def round_half_away_from_zero(val: Decimal, ndigits: int) -> Decimal:
    if ndigits < 0:
        ndigits = 0
    q = Decimal("1") if ndigits == 0 else Decimal("1." + "0" * ndigits)
    if val >= 0:
        return val.quantize(q, rounding=ROUND_HALF_UP)
    return -(-val).quantize(q, rounding=ROUND_HALF_UP)


def format_number(value: float | int, precision: int = 10, exact_int: bool = False) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        if abs(value) >= 10**1000:
            raise ValueError("переполнение целого числа")
        return str(value)

    if math.isnan(value) or math.isinf(value):
        raise ValueError("некорректное числовое значение")

    if abs(value) < 1e-12 and value != 0.0:
        value = 0.0

    if value == 0.0:
        return "0.0"

    if exact_int and float(value).is_integer() and abs(value) < 1e15:
        return str(int(value))

    abs_v = abs(value)
    if abs_v >= 1e15 or (0 < abs_v < 1e-6):
        fmt = f"{value:.{precision}e}"
        mant, exp = fmt.split("e")
        mant = mant.rstrip("0").rstrip(".")
        exp_int = int(exp)
        sign = "+" if exp_int >= 0 else "-"
        return f"{mant}e{sign}{abs(exp_int)}"

    try:
        d = Decimal(str(value))
    except InvalidOperation:
        d = Decimal(f"{value:.{precision}g}")

    rounded = round_half_away_from_zero(d, precision)
    if rounded == 0:
        return "0.0"

    s = format(rounded, "f")
    if "." in s:
        s = s.rstrip("0")
        if s.endswith("."):
            s = s + "0"
    else:
        s = s + ".0"
    return s


def tokenize_expr(expr: str) -> list[tuple[str, object]]:
    tokens: list[tuple[str, object]] = []
    i = 0
    n = len(expr)
    while i < n:
        ch = expr[i]
        if ch.isspace():
            i += 1
            continue
        if ch == "(":
            tokens.append(("LPAREN", ch))
            i += 1
        elif ch == ")":
            tokens.append(("RPAREN", ch))
            i += 1
        elif ch == ",":
            tokens.append(("COMMA", ch))
            i += 1
        elif ch == "+":
            tokens.append(("PLUS", ch))
            i += 1
        elif ch == "-":
            tokens.append(("MINUS", ch))
            i += 1
        elif ch == "*":
            if i + 1 < n and expr[i + 1] == "*":
                tokens.append(("POW", "**"))
                i += 2
            else:
                tokens.append(("MUL", "*"))
                i += 1
        elif ch == "/":
            tokens.append(("DIV", "/"))
            i += 1
        elif ch == "^":
            tokens.append(("POW", "^"))
            i += 1
        elif ch in "0123456789" or ch == ".":
            j = i
            while j < n and (expr[j] in "0123456789" or expr[j] == "."):
                j += 1
            if j < n and expr[j] in ("e", "E"):
                k = j + 1
                if k < n and expr[k] in ("+", "-"):
                    k += 1
                if k < n and expr[k] in "0123456789":
                    j = k
                    while j < n and expr[j] in "0123456789":
                        j += 1
            num_str = expr[i:j]
            if not NUMBER_RE.match(num_str):
                raise ValueError(f"некорректное число: {num_str}")
            if INT_LITERAL_RE.match(num_str):
                tokens.append(("INT", int(num_str)))
            else:
                tokens.append(("FLOAT", float(num_str)))
            i = j
        elif ("A" <= ch <= "Z") or ("a" <= ch <= "z") or ch == "_":
            j = i
            while j < n and (
                ("A" <= expr[j] <= "Z")
                or ("a" <= expr[j] <= "z")
                or expr[j] in "0123456789_"
            ):
                j += 1
            ident = expr[i:j]
            if not ASCII_IDENT_RE.match(ident):
                raise ValueError(f"некорректный идентификатор: {ident}")
            tokens.append(("IDENT", ident))
            i = j
        else:
            raise ValueError(f"недопустимый символ в выражении: {ch}")
    return tokens


class ExprParser:
    def __init__(self, tokens: list[tuple[str, object]], vars_map: dict[str, float]):
        self.tokens = tokens
        self.pos = 0
        self.vars = vars_map
        self.used_float_op = False

    def _peek(self) -> tuple[str, object] | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _consume(self, expected_type: str | None = None) -> tuple[str, object]:
        tok = self._peek()
        if tok is None:
            raise ValueError("неожиданный конец выражения")
        if expected_type and tok[0] != expected_type:
            raise ValueError(f"ожидалось {expected_type}, получено {tok[1]}")
        self.pos += 1
        return tok

    def parse(self) -> int | float:
        val = self._parse_add_sub()
        if self._peek() is not None:
            raise ValueError(f"лишний токен: {self._peek()[1]}")
        return val

    def _parse_add_sub(self) -> int | float:
        val = self._parse_mul_div()
        while True:
            tok = self._peek()
            if tok and tok[0] in ("PLUS", "MINUS"):
                self._consume()
                rhs = self._parse_mul_div()
                val = (val + rhs) if tok[0] == "PLUS" else (val - rhs)
            else:
                break
        return val

    def _parse_mul_div(self) -> int | float:
        val = self._parse_unary()
        while True:
            tok = self._peek()
            if tok and tok[0] in ("MUL", "DIV"):
                self._consume()
                rhs = self._parse_unary()
                if tok[0] == "MUL":
                    val = val * rhs
                else:
                    if rhs == 0:
                        raise ZeroDivisionError("деление на ноль")
                    self.used_float_op = True
                    val = val / rhs
            else:
                break
        return val

    def _parse_unary(self) -> int | float:
        tok = self._peek()
        if tok and tok[0] == "PLUS":
            self._consume()
            return self._parse_unary()
        if tok and tok[0] == "MINUS":
            self._consume()
            return -self._parse_unary()
        return self._parse_power()

    def _parse_power(self) -> int | float:
        base = self._parse_primary()
        tok = self._peek()
        if tok and tok[0] == "POW":
            self._consume()
            sign = 1
            while self._peek() and self._peek()[0] in ("PLUS", "MINUS"):
                op_tok = self._consume()
                if op_tok[0] == "MINUS":
                    sign = -sign
            exp = self._parse_power()
            if sign == -1:
                exp = -exp
            if base == 0 and exp == 0:
                raise ValueError("0^0 не определено")
            if isinstance(base, int) and isinstance(exp, int) and exp >= 0:
                if exp > 0 and base != 0 and exp * math.log10(abs(base)) >= 1000:
                    raise ValueError("переполнение при возведении в степень")
                res = base ** exp
                if abs(res) >= 10**1000:
                    raise ValueError("переполнение при возведении в степень")
                return res
            self.used_float_op = True
            try:
                res_f = math.pow(float(base), float(exp))
            except ValueError as exc:
                raise ValueError("некорректная операция возведения в степень") from exc
            if math.isnan(res_f) or math.isinf(res_f):
                raise ValueError("переполнение при возведении в степень")
            return res_f
        return base

    def _parse_primary(self) -> int | float:
        tok = self._peek()
        if tok is None:
            raise ValueError("ожидалось число или выражение")
        kind, val = tok
        if kind == "INT":
            self._consume()
            return int(val)
        if kind == "FLOAT":
            self._consume()
            self.used_float_op = True
            return float(val)
        if kind == "LPAREN":
            self._consume("LPAREN")
            inner = self._parse_add_sub()
            self._consume("RPAREN")
            return inner
        if kind == "IDENT":
            self._consume("IDENT")
            name = str(val)
            nxt = self._peek()
            if nxt and nxt[0] == "LPAREN":
                self._consume("LPAREN")
                args: list[int | float] = []
                if self._peek() and self._peek()[0] != "RPAREN":
                    args.append(self._parse_add_sub())
                    while self._peek() and self._peek()[0] == "COMMA":
                        self._consume("COMMA")
                        args.append(self._parse_add_sub())
                self._consume("RPAREN")
                res, is_flt = self._call_func(name, args)
                if is_flt:
                    self.used_float_op = True
                return res
            if name in self.vars:
                v = self.vars[name]
                if not float(v).is_integer():
                    self.used_float_op = True
                return v
            if name in CONSTANTS:
                self.used_float_op = True
                return CONSTANTS[name]
            raise ValueError(f"неизвестная переменная или константа: {name}")
        raise ValueError(f"неожиданный токен: {val}")

    @staticmethod
    def _call_func(name: str, args: list[int | float]) -> tuple[int | float, bool]:
        if name == "sqrt":
            if len(args) != 1:
                raise ValueError("sqrt принимает 1 аргумент")
            x = float(args[0])
            if x < 0:
                raise ValueError("корень из отрицательного числа")
            return math.sqrt(x), True
        if name == "abs":
            if len(args) != 1:
                raise ValueError("abs принимает 1 аргумент")
            arg = args[0]
            if isinstance(arg, int):
                return abs(arg), False
            r = abs(float(arg))
            return r, not float(r).is_integer()
        if name == "ln":
            if len(args) != 1:
                raise ValueError("ln принимает 1 аргумент")
            x = float(args[0])
            if x <= 0:
                raise ValueError("логарифм определён только для положительных чисел")
            return math.log(x), True
        if name == "log":
            if len(args) == 1:
                x = float(args[0])
                if x <= 0:
                    raise ValueError("логарифм определён только для положительных чисел")
                return math.log10(x), True
            if len(args) == 2:
                x, base = float(args[0]), float(args[1])
                if x <= 0 or base <= 0 or base == 1:
                    raise ValueError("некорректные аргументы log(x, основание)")
                return math.log(x, base), True
            raise ValueError("log принимает 1 или 2 аргумента")
        if name == "sin":
            if len(args) != 1:
                raise ValueError("sin принимает 1 аргумент")
            r = math.sin(float(args[0]))
            return (0.0 if abs(r) < 1e-12 else r), True
        if name == "cos":
            if len(args) != 1:
                raise ValueError("cos принимает 1 аргумент")
            r = math.cos(float(args[0]))
            return (0.0 if abs(r) < 1e-12 else r), True
        if name == "tan":
            if len(args) != 1:
                raise ValueError("tan принимает 1 аргумент")
            x = float(args[0])
            if abs(math.cos(x)) < 1e-12:
                raise ValueError("тангенс не определён в этой точке")
            r = math.tan(x)
            if abs(r) > 1e12:
                raise ValueError("переполнение при вычислении tan")
            return (0.0 if abs(r) < 1e-12 else r), True
        if name == "exp":
            if len(args) != 1:
                raise ValueError("exp принимает 1 аргумент")
            r = math.exp(float(args[0]))
            if math.isinf(r):
                raise ValueError("переполнение при вычислении exp")
            return r, True
        raise ValueError(f"неизвестная функция: {name}")


def evaluate_math(expr: str, vars_map: dict[str, float] | None = None) -> int | float:
    tokens = tokenize_expr(expr)
    if not tokens:
        raise ValueError("пустое выражение")
    parser = ExprParser(tokens, vars_map or {})
    return parser.parse()
