import math
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext

CONSTANTS = {"pi": math.pi, "e": math.e, "tau": 2 * math.pi}

FUNCTIONS = {"sqrt", "ln", "log", "abs", "sin", "cos", "tan", "exp"}

NUMBER_RE = re.compile(r"^(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*")

MAX_INT_LIMIT = 10**1000


class MathError(Exception):
    pass


def format_number(val, precision: int = 10, force_plain: bool = False) -> str:
    if isinstance(val, int) and not isinstance(val, bool):
        if abs(val) >= MAX_INT_LIMIT:
            raise MathError("слишком большое число")
        return str(val)

    fval = float(val)
    if math.isnan(fval) or math.isinf(fval):
        raise MathError("числовое переполнение или неопределённость")
    if abs(fval) >= 1e308:
        raise MathError("слишком большое число")

    if fval == 0.0:
        return "0.0"

    abs_v = abs(fval)
    use_exp = (not force_plain) and (abs_v >= 1e15 or (0 < abs_v < 1e-6))

    with localcontext() as ctx:
        ctx.prec = 60
        d = Decimal(str(fval))

        if use_exp:
            exp = d.adjusted()
            mantissa = d.scaleb(-exp)
            q = Decimal(10) ** (-precision) if precision > 0 else Decimal(1)
            mantissa_q = mantissa.quantize(q, rounding=ROUND_HALF_UP)
            if abs(mantissa_q) >= Decimal(10):
                mantissa_q = (mantissa_q / Decimal(10)).quantize(
                    q, rounding=ROUND_HALF_UP
                )
                exp += 1
            if mantissa_q == 0:
                return "0.0"

            m_str = format(mantissa_q, "f")
            if "." in m_str:
                m_str = m_str.rstrip("0").rstrip(".")
            if m_str == "-0":
                m_str = "0"
            sign_exp = "+" if exp >= 0 else "-"
            return f"{m_str}e{sign_exp}{abs(exp)}"
        else:
            q = Decimal(10) ** (-precision) if precision > 0 else Decimal(1)
            dq = d.quantize(q, rounding=ROUND_HALF_UP)
            if dq == 0:
                return "0.0"
            s = format(dq, "f")
            if "." in s:
                s = s.rstrip("0")
                if s.endswith("."):
                    s += "0"
            else:
                s += ".0"
            if s == "-0.0":
                s = "0.0"
            return s


def parse_where_clause(text: str) -> tuple[str, dict[str, int | float]]:
    parts = re.split(
        r"(?<![A-Za-zА-Яа-я0-9_])где(?![A-Za-zА-Яа-я0-9_])", text, flags=re.IGNORECASE
    )
    if len(parts) == 1:
        return text.strip(), {}
    if len(parts) > 2:
        raise MathError("некорректное использование «где»")

    # Убираем возможную запятую перед «где» (например: "x * 2, где x=5")
    expr_part = parts[0].strip().rstrip(",").strip()
    vars_part = parts[1].strip()
    if not vars_part:
        raise MathError("не указаны значения переменных после «где»")

    env: dict[str, int | float] = {}
    for item in vars_part.split(","):
        item = item.strip()
        if "=" not in item:
            raise MathError(f"некорректное присваивание: {item}")
        k, v_str = item.split("=", 1)
        k = k.strip()
        v_str = v_str.strip()
        if not IDENT_RE.match(k):
            raise MathError(f"некорректное имя переменной: {k}")
        if k in FUNCTIONS:
            raise MathError(f"нельзя переопределить функцию: {k}")
        val = parse_literal_number(v_str)
        env[k] = val

    return expr_part, env


def parse_literal_number(s: str) -> int | float:
    s = s.strip()
    sign = 1
    if s.startswith("-"):
        sign = -1
        s = s[1:].strip()
    elif s.startswith("+"):
        s = s[1:].strip()

    m = NUMBER_RE.match(s)
    if not m or m.end() != len(s):
        raise MathError(f"ожидалось число, получено: {s}")

    raw = m.group(0)
    if "." not in raw and "e" not in raw.lower():
        iv = sign * int(raw)
        if abs(iv) >= MAX_INT_LIMIT:
            raise MathError("слишком большое число")
        return iv
    fv = sign * float(raw)
    if math.isinf(fv) or math.isnan(fv):
        raise MathError("числовое переполнение")
    return fv


def tokenize(expr: str) -> list[tuple[str, str]]:
    tokens = []
    i = 0
    n = len(expr)
    while i < n:
        ch = expr[i]
        if ch.isspace():
            i += 1
            continue
        if expr[i : i + 2] == "**":
            tokens.append(("OP", "^"))
            i += 2
            continue
        if ch in "+-*/^(),":
            tokens.append(("OP", ch))
            i += 1
            continue
        m_num = NUMBER_RE.match(expr[i:])
        if m_num:
            tokens.append(("NUM", m_num.group(0)))
            i += m_num.end()
            continue
        m_id = IDENT_RE.match(expr[i:])
        if m_id:
            tokens.append(("ID", m_id.group(0)))
            i += m_id.end()
            continue
        raise MathError(f"неожиданный символ: {ch}")
    return tokens


def _to_float(val: int | float) -> float:
    try:
        fv = float(val)
    except OverflowError:
        raise MathError("числовое переполнение")
    if math.isinf(fv) or math.isnan(fv):
        raise MathError("числовое переполнение")
    return fv


def _apply_pow(base: int | float, exp: int | float) -> int | float:
    if base == 0 and exp == 0:
        raise MathError("неопределённость 0^0")

    if isinstance(base, int) and isinstance(exp, int):
        if exp >= 0:
            if base == 0:
                return 0
            if abs(base) == 1:
                return base**exp
            if exp * math.log10(abs(base)) >= 1000:
                raise MathError("слишком большое число")
            res = base**exp
            if abs(res) >= MAX_INT_LIMIT:
                raise MathError("слишком большое число")
            return res
        else:
            if base == 0:
                raise MathError(
                    "деление на ноль при возведении в отрицательную степень"
                )
            return _to_float(base) ** exp

    b_f = _to_float(base)
    e_f = _to_float(exp)
    if b_f == 0.0 and e_f == 0.0:
        raise MathError("неопределённость 0^0")
    if b_f == 0.0 and e_f < 0:
        raise MathError("деление на ноль")
    if b_f < 0 and not e_f.is_integer():
        raise MathError("возведение отрицательного числа в дробную степень")
    try:
        res = b_f**e_f
    except OverflowError:
        raise MathError("числовое переполнение")
    if math.isnan(res) or math.isinf(res):
        raise MathError("числовое переполнение")
    return res


def _call_func(name: str, args: list[int | float]) -> float:
    if name == "log":
        if len(args) not in (1, 2):
            raise MathError("функция log принимает 1 или 2 аргумента")
        x = _to_float(args[0])
        if x <= 0:
            raise MathError("логарифм определён только для положительных чисел")
        if len(args) == 1:
            return math.log10(x)
        base = _to_float(args[1])
        if base <= 0 or base == 1:
            raise MathError(
                "основание логарифма должно быть положительным и не равным 1"
            )
        return math.log(x, base)

    if len(args) != 1:
        raise MathError(f"функция {name} принимает ровно 1 аргумент")
    x = _to_float(args[0])

    if name == "sqrt":
        if x < 0:
            raise MathError("корень из отрицательного числа")
        return math.sqrt(x)
    if name == "ln":
        if x <= 0:
            raise MathError("логарифм определён только для положительных чисел")
        return math.log(x)
    if name == "abs":
        return abs(args[0])
    if name == "sin":
        r = math.sin(x)
        return 0.0 if abs(r) < 1e-12 else r
    if name == "cos":
        r = math.cos(x)
        return 0.0 if abs(r) < 1e-12 else r
    if name == "tan":
        c = math.cos(x)
        if abs(c) < 1e-12:
            raise MathError("тангенс не определён")
        r = math.tan(x)
        return 0.0 if abs(r) < 1e-12 else r
    if name == "exp":
        try:
            r = math.exp(x)
        except OverflowError:
            raise MathError("числовое переполнение в exp")
        if math.isinf(r):
            raise MathError("числовое переполнение в exp")
        return r

    raise MathError(f"неизвестная функция: {name}")


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]], env: dict[str, int | float]):
        self.tokens = tokens
        self.pos = 0
        self.env = env

    def peek(self) -> tuple[str, str] | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def consume(self) -> tuple[str, str]:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse(self) -> int | float:
        if not self.tokens:
            raise MathError("пустое выражение")
        val = self.parse_expr()
        if self.peek() is not None:
            raise MathError(f"лишний токен: {self.peek()[1]}")
        return val

    def parse_expr(self) -> int | float:
        left = self.parse_term()
        while (tok := self.peek()) in (("OP", "+"), ("OP", "-")):
            op = self.consume()[1]
            right = self.parse_term()
            try:
                left = left + right if op == "+" else left - right
            except OverflowError:
                raise MathError("числовое переполнение")
            if isinstance(left, int) and abs(left) >= MAX_INT_LIMIT:
                raise MathError("слишком большое число")
            if isinstance(left, float) and (math.isinf(left) or math.isnan(left)):
                raise MathError("числовое переполнение")
        return left

    def parse_term(self) -> int | float:
        left = self.parse_unary()
        while (tok := self.peek()) in (("OP", "*"), ("OP", "/")):
            op = self.consume()[1]
            right = self.parse_unary()
            if op == "*":
                try:
                    left = left * right
                except OverflowError:
                    raise MathError("числовое переполнение")
                if isinstance(left, int) and abs(left) >= MAX_INT_LIMIT:
                    raise MathError("слишком большое число")
                if isinstance(left, float) and (math.isinf(left) or math.isnan(left)):
                    raise MathError("числовое переполнение")
            else:
                if right == 0:
                    raise MathError("деление на ноль")
                left = _to_float(left) / _to_float(right)
                if math.isinf(left) or math.isnan(left):
                    raise MathError("числовое переполнение")
        return left

    def parse_unary(self) -> int | float:
        tok = self.peek()
        if tok == ("OP", "+"):
            self.consume()
            return +self.parse_unary()
        if tok == ("OP", "-"):
            self.consume()
            return -self.parse_unary()
        return self.parse_power()

    def parse_power(self) -> int | float:
        base = self.parse_atom()
        if self.peek() == ("OP", "^"):
            self.consume()
            exp = self.parse_unary()
            return _apply_pow(base, exp)
        return base

    def parse_atom(self) -> int | float:
        tok = self.peek()
        if tok is None:
            raise MathError("неожиданный конец выражения")

        ttype, tval = tok
        if ttype == "NUM":
            self.consume()
            if "." not in tval and "e" not in tval.lower():
                iv = int(tval)
                if abs(iv) >= MAX_INT_LIMIT:
                    raise MathError("слишком большое число")
                return iv
            fv = float(tval)
            if math.isinf(fv):
                raise MathError("числовое переполнение")
            return fv

        if ttype == "ID":
            self.consume()
            if self.peek() == ("OP", "("):
                if tval not in FUNCTIONS:
                    raise MathError(f"неизвестная функция: {tval}")
                self.consume()
                args = []
                if self.peek() == ("OP", ")"):
                    raise MathError(f"функция {tval} вызвана без аргументов")
                args.append(self.parse_expr())
                while self.peek() == ("OP", ","):
                    self.consume()
                    args.append(self.parse_expr())
                if self.peek() != ("OP", ")"):
                    raise MathError("ожидалась закрывающая скобка ')'")
                self.consume()
                return _call_func(tval, args)

            if tval in self.env:
                return self.env[tval]
            if tval in CONSTANTS:
                return CONSTANTS[tval]
            raise MathError(f"неизвестная переменная: {tval}")

        if tok == ("OP", "("):
            self.consume()
            val = self.parse_expr()
            if self.peek() != ("OP", ")"):
                raise MathError("ожидалась закрывающая скобка ')'")
            self.consume()
            return val

        raise MathError(f"неожиданный токен: {tval}")


def eval_math_value(
    text: str, extra_env: dict[str, int | float] | None = None
) -> int | float:
    expr_part, where_env = parse_where_clause(text)
    env = dict(extra_env) if extra_env else {}
    env.update(where_env)
    tokens = tokenize(expr_part)
    return _Parser(tokens, env).parse()


def evaluate_math(text: str, precision: int = 10) -> str:
    val = eval_math_value(text)
    return format_number(val, precision=precision)
