import re
from decimal import Decimal, InvalidOperation

class LogicErr(Exception): pass

TOK_RE = re.compile(r'\s*(?:(==|!=|<=|>=|<|>|\(|\)|[+-])|((?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)|([A-Za-z_][A-Za-z0-9_]*)|(\S))')

def is_logic_expr(line: str) -> bool:
    for op, _, ident, _ in TOK_RE.findall(line):
        if op in ("==", "!=", "<=", ">=", "<", ">"): return True
        if ident and ident.upper() in ("AND", "OR", "NOT", "TRUE", "FALSE"): return True
    return False

def _parse_num(s: str):
    if "." not in s and "e" not in s.lower(): return int(s)
    try: d = Decimal(s)
    except InvalidOperation as exc: raise LogicErr(f"некорректное число '{s}'") from exc
    if not d.is_finite(): raise LogicErr("некорректное число")
    return d

def eval_logic(expr: str, env: dict | None = None) -> bool:
    env = env or {}
    tokens = []
    for op, num, ident, bad in TOK_RE.findall(expr):
        if bad: raise LogicErr(f"недопустимый символ '{bad}'")
        if op: tokens.append(("OP", op))
        elif num: tokens.append(("NUM", _parse_num(num)))
        elif ident:
            up = ident.upper()
            if up in ("AND", "OR", "NOT"): tokens.append(("KW", up))
            elif up == "TRUE": tokens.append(("BOOL", True))
            elif up == "FALSE": tokens.append(("BOOL", False))
            else:
                if ident not in env: raise LogicErr(f"неизвестная переменная '{ident}'")
                v = env[ident]
                tokens.append(("BOOL" if isinstance(v, bool) else "NUM", v))
    if not tokens: raise LogicErr("пустое логическое выражение")
    idx = 0
    def peek(): return tokens[idx] if idx < len(tokens) else None
    def pop():
        nonlocal idx
        t = tokens[idx]; idx += 1; return t

    def parse_or():
        left = parse_and()
        while peek() == ("KW", "OR"):
            pop(); right = parse_and()
            if not isinstance(left, bool) or not isinstance(right, bool): raise LogicErr("OR требует логические значения")
            left = left or right
        return left

    def parse_and():
        left = parse_not()
        while peek() == ("KW", "AND"):
            pop(); right = parse_not()
            if not isinstance(left, bool) or not isinstance(right, bool): raise LogicErr("AND требует логические значения")
            left = left and right
        return left

    def parse_not():
        if peek() == ("KW", "NOT"):
            pop(); val = parse_not()
            if not isinstance(val, bool): raise LogicErr("NOT требует логическое значение")
            return not val
        return parse_cmp()

    def parse_cmp():
        left = parse_primary()
        if peek() and peek()[0] == "OP" and peek()[1] in ("==", "!=", "<=", ">=", "<", ">"):
            op = pop()[1]
            right = parse_primary()
            if type(left) is bool or type(right) is bool:
                if not (type(left) is bool and type(right) is bool and op in ("==", "!=")):
                    raise LogicErr("некорректное сравнение логических значений")
                return (left == right) if op == "==" else (left != right)
            a, b = Decimal(left), Decimal(right)
            return {"==": a == b, "!=": a != b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]
        return left

    def parse_primary():
        if peek() and peek()[0] == "OP" and peek()[1] in ("+", "-"):
            op = pop()[1]
            v = parse_primary()
            if type(v) is bool: raise LogicErr("унарный знак неприменим к логическому значению")
            return -v if op == "-" else v
        t = peek()
        if not t: raise LogicErr("неожиданный конец выражения")
        if t == ("OP", "("):
            pop(); v = parse_or()
            if peek() != ("OP", ")"): raise LogicErr("не закрыта скобка")
            pop(); return v
        if t[0] in ("BOOL", "NUM"):
            pop(); return t[1]
        raise LogicErr(f"неожиданный токен '{t[1]}'")

    res = parse_or()
    if idx < len(tokens): raise LogicErr(f"лишний токен '{tokens[idx][1]}'")
    if not isinstance(res, bool): raise LogicErr("выражение не является логическим")
    return res
