import math, re
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation, localcontext

class MathErr(Exception): pass

FUNCS = {"sqrt", "ln", "log", "abs", "sin", "cos", "tan", "exp"}
CONSTS = {"pi": Decimal(str(math.pi)), "e": Decimal(str(math.e))}
TOKEN_RE = re.compile(r'\s*(?:([0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?|\.[0-9]+(?:[eE][+-]?[0-9]+)?)|(\*\*|[+\-*/^(),])|([A-Za-z_][A-Za-z0-9_]*)|(\S))')

def format_number(val, precision: int = 10, matrix_mode: bool = False) -> str:
    if isinstance(val, int) and not isinstance(val, bool):
        if abs(val) >= 10**1000: raise MathErr("число слишком велико")

        return str(val)
    d = val if isinstance(val, Decimal) else Decimal(str(val))
    if not d.is_finite(): raise MathErr("некорректное число")
    if abs(d) > Decimal("1.7976931348623157e+308"): raise MathErr("число слишком велико")
    if d == 0: return "0.0"
    if not matrix_mode and (abs(d) >= Decimal("1e15") or abs(d) < Decimal("1e-6")):
        with localcontext() as ctx:
            ctx.prec = precision + 10
            ctx.rounding = ROUND_HALF_UP
            s = f"{d:.{precision}e}"
        mant, exp_p = s.split("e")
        if "." in mant:
            mant = mant.rstrip("0").rstrip(".")
        return f"{mant}e{int(exp_p):+d}"
    q = Decimal("1") if precision == 0 else Decimal("1." + "0" * precision)
    rounded = d.quantize(q, rounding=ROUND_HALF_UP)
    if rounded == 0: return "0.0"
    s = f"{rounded:f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
        if "." not in s: s += ".0"
    else:
        s += ".0"
    return s

def _to_float(x) -> float:
    return float(x)

def _from_float(x: float):
    if not math.isfinite(x): raise MathErr("результат не определён")
    if abs(x) < 1e-12: return Decimal("0")
    return Decimal(f"{x:.15g}")

def tokenize(expr: str):
    pos, tokens = 0, []
    while pos < len(expr):
        m = TOKEN_RE.match(expr, pos)
        if not m: break
        pos = m.end()
        num, op, ident, bad = m.groups()
        if bad: raise MathErr(f"недопустимый символ '{bad}'")
        if num:
            if "." not in num and "e" not in num.lower():
                if len(num) > 1000: raise MathErr("число слишком велико")
                tokens.append(("INT", int(num)))
            else:
                try: d = Decimal(num)
                except InvalidOperation as exc: raise MathErr(f"некорректное число '{num}'") from exc
                if not d.is_finite() or abs(d) >= Decimal("1e1000"): raise MathErr("число слишком велико")
                tokens.append(("DEC", d))
        elif op:
            tokens.append(("OP", "^" if op == "**" else op))
        elif ident:
            tokens.append(("ID", ident))
    if not tokens: raise MathErr("пустое выражение")
    return tokens

def eval_expr(expr: str, env: dict | None = None):
    env = env or {}
    tokens = tokenize(expr)
    idx = 0

    def peek(): return tokens[idx] if idx < len(tokens) else None
    def pop():
        nonlocal idx
        t = tokens[idx]; idx += 1; return t

    def parse_add():
        left = parse_mul()
        while peek() and peek()[1] in ("+", "-"):
            op = pop()[1]
            right = parse_mul()
            if isinstance(left, int) and isinstance(right, int):
                left = left + right if op == "+" else left - right
            else:
                with localcontext() as ctx:
                    ctx.prec = 80
                    left = Decimal(left) + Decimal(right) if op == "+" else Decimal(left) - Decimal(right)
            if abs(left) >= (10**1000 if isinstance(left, int) else Decimal("1.7976931348623157e+308")): raise MathErr("переполнение")
        return left

    def parse_mul():
        left = parse_unary()
        while peek() and peek()[1] in ("*", "/"):
            op = pop()[1]
            right = parse_unary()
            if op == "*":
                if isinstance(left, int) and isinstance(right, int):
                    left = left * right
                else:
                    with localcontext() as ctx:
                        ctx.prec = 80
                        left = Decimal(left) * Decimal(right)
            else:
                if right == 0: raise MathErr("деление на ноль")
                with localcontext() as ctx:
                    ctx.prec = 80
                    left = Decimal(left) / Decimal(right)
            if abs(left) >= (10**1000 if isinstance(left, int) else Decimal("1.7976931348623157e+308")): raise MathErr("переполнение")
        return left

    def parse_unary():
        if peek() and peek()[1] in ("+", "-"):
            op = pop()[1]
            val = parse_unary()
            return -val if op == "-" else val
        return parse_pow()

    def parse_pow():
        base = parse_atom()
        if peek() and peek()[1] == "^":
            pop()
            exp_val = parse_unary()
            if base == 0 and exp_val == 0:
                raise MathErr("неопределённость 0^0")
            if isinstance(base, int) and isinstance(exp_val, int):
                if exp_val >= 0:
                    if base not in (-1, 0, 1) and exp_val * math.log10(abs(base)) >= 1000:
                        raise MathErr("переполнение степени")
                    return base ** exp_val
                if base == 0: raise MathErr("деление на ноль при отрицательной степени")
                with localcontext() as ctx:
                    ctx.prec = 80
                    return Decimal(1) / (Decimal(base) ** (-exp_val))
            b_f, e_f = _to_float(base), _to_float(exp_val)
            if b_f == 0 and e_f < 0: raise MathErr("деление на ноль")
            if b_f < 0 and not float(e_f).is_integer(): raise MathErr("дробная степень отрицательного числа")
            try: res = math.pow(b_f, e_f)
            except OverflowError as exc: raise MathErr("переполнение степени") from exc
            return _from_float(res)
        return base

    def parse_atom():
        t = peek()
        if not t: raise MathErr("неожиданный конец выражения")
        kind, val = t
        if kind in ("INT", "DEC"):
            pop(); return val
        if kind == "OP" and val == "(":
            pop()
            inner = parse_add()
            if not peek() or peek()[1] != ")": raise MathErr("не закрыта скобка")
            pop(); return inner
        if kind == "ID":
            pop()
            if peek() and peek()[1] == "(":
                if val not in FUNCS: raise MathErr(f"неизвестная функция '{val}'")
                pop()
                args = []
                if not peek() or peek()[1] != ")":
                    args.append(parse_add())
                    while peek() and peek()[1] == ",":
                        pop(); args.append(parse_add())
                if not peek() or peek()[1] != ")": raise MathErr("ожидалась закрывающая скобка функции")
                pop()
                return apply_func(val, args)
            if val in env: return env[val]
            if val in CONSTS: return CONSTS[val]
            raise MathErr(f"неизвестная переменная '{val}'")
        raise MathErr(f"неожиданный токен '{val}'")

    def apply_func(fn: str, args: list):
        if fn == "log":
            if len(args) not in (1, 2): raise MathErr("log принимает 1 или 2 аргумента")
            x = _to_float(args[0])
            if x <= 0: raise MathErr("логарифм определён только для положительных чисел")
            if len(args) == 1: return _from_float(math.log10(x))
            b = _to_float(args[1])
            if b <= 0 or b == 1: raise MathErr("некорректное основание логарифма")
            return _from_float(math.log(x, b))
        if len(args) != 1: raise MathErr(f"функция {fn} принимает 1 аргумент")
        a = args[0]
        if fn == "abs": return abs(a)
        x = _to_float(a)
        if fn == "sqrt":
            if x < 0: raise MathErr("корень из отрицательного числа")
            return _from_float(math.sqrt(x))
        if fn == "ln":
            if x <= 0: raise MathErr("логарифм определён только для положительных чисел")
            return _from_float(math.log(x))
        if fn == "sin":
            r = math.sin(x); return Decimal("0") if abs(r) < 1e-12 else _from_float(r)
        if fn == "cos":
            r = math.cos(x); return Decimal("0") if abs(r) < 1e-12 else _from_float(r)
        if fn == "tan":
            if abs(math.cos(x)) < 1e-12: raise MathErr("тангенс не определён")
            r = math.tan(x); return Decimal("0") if abs(r) < 1e-12 else _from_float(r)
        if fn == "exp":
            try: return _from_float(math.exp(x))
            except OverflowError as exc: raise MathErr("переполнение exp") from exc
        raise MathErr(f"неизвестная функция '{fn}'")

    res = parse_add()
    if idx < len(tokens): raise MathErr(f"лишний текст '{tokens[idx][1]}'")
    return res
