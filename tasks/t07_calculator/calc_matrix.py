import re
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation, localcontext

class MatrixErr(Exception): pass

NUM_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")

def _parse_num(s: str):
    s = s.strip()
    if not NUM_RE.match(s): raise MatrixErr(f"некорректное число '{s}'")
    if "." not in s and "e" not in s.lower():
        v = int(s)
        if abs(v) >= 10**1000: raise MatrixErr("число слишком велико")
        return v
    try: d = Decimal(s)
    except InvalidOperation as exc: raise MatrixErr(f"некорректное число '{s}'") from exc
    if not d.is_finite() or abs(d) > Decimal("1.7976931348623157e+308"): raise MatrixErr("число слишком велико")
    return d

def parse_matrix(text: str) -> list[list]:
    s = text.strip()
    if not (s.startswith("[[") and s.endswith("]]")):
        raise MatrixErr("матрица должна быть в формате [[...], [...]]")
    inner = s[1:-1].strip()
    rows, depth, start = [], 0, None
    for i, ch in enumerate(inner):
        if ch == "[":
            if depth != 0: raise MatrixErr("лишняя вложенность в матрице")
            depth, start = 1, i + 1
        elif ch == "]":
            if depth != 1: raise MatrixErr("несогласованные скобки в матрице")
            row_s = inner[start:i].strip()
            if not row_s: raise MatrixErr("пустая строка матрицы")
            rows.append([_parse_num(x) for x in row_s.split(",")])
            depth = 0
        elif depth == 0 and ch not in " ,":
            raise MatrixErr("некорректный разделитель строк матрицы")
    if depth != 0 or not rows: raise MatrixErr("некорректный формат матрицы")
    cols = len(rows[0])
    if any(len(r) != cols for r in rows): raise MatrixErr("строки матрицы разной длины")
    return rows

def _fmt_elem(val, precision: int) -> str:
    if isinstance(val, int): return str(val)
    if val == 0: return "0.0"
    q = Decimal("1") if precision == 0 else Decimal("1." + "0" * precision)
    try:
        r = val.quantize(q, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise MatrixErr("число слишком велико") from exc
    if r == 0: return "0.0"
    s = f"{r:f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
        if "." not in s: s += ".0"
    else:
        s += ".0"
    return s

def format_matrix(mat: list[list], precision: int = 10) -> list[str]:
    n = len(mat)
    lines = []
    for i, row in enumerate(mat):
        r_str = "[" + ", ".join(_fmt_elem(x, precision) for x in row) + "]"
        if n == 1: lines.append(f"[{r_str}]")
        elif i == 0: lines.append(f"[{r_str},")
        elif i == n - 1: lines.append(f" {r_str}]")
        else: lines.append(f" {r_str},")
    return lines

def _add_val(a, b):
    if isinstance(a, int) and isinstance(b, int): return a + b
    with localcontext() as ctx:
        ctx.prec = 80
        return Decimal(a) + Decimal(b)

def _sub_val(a, b):
    if isinstance(a, int) and isinstance(b, int): return a - b
    with localcontext() as ctx:
        ctx.prec = 80
        return Decimal(a) - Decimal(b)

def _mul_val(a, b):
    if isinstance(a, int) and isinstance(b, int): return a * b
    with localcontext() as ctx:
        ctx.prec = 80
        return Decimal(a) * Decimal(b)

def _div_val(a, b):
    with localcontext() as ctx:
        ctx.prec = 80
        return Decimal(a) / Decimal(b)

def det_matrix(mat: list[list]):
    r, c = len(mat), len(mat[0])
    if r != c: raise MatrixErr(f"определитель только для квадратной матрицы (получена {r}×{c})")
    if r == 1: return mat[0][0]
    a = [[x for x in row] for row in mat]
    sign = 1
    for i in range(r):
        piv = next((k for k in range(i, r) if a[k][i] != 0), None)
        if piv is None: return 0 if all(isinstance(x, int) for row in mat for x in row) else Decimal("0")
        if piv != i:
            a[i], a[piv] = a[piv], a[i]
            sign = -sign
        for k in range(i + 1, r):
            if a[k][i] == 0: continue
            factor = _div_val(a[k][i], a[i][i])
            for j in range(i, r):
                a[k][j] = _sub_val(a[k][j], _mul_val(factor, a[i][j]))
    prod = sign
    for i in range(r): prod = _mul_val(prod, a[i][i])
    if all(isinstance(x, int) for row in mat for x in row):
        return prod if isinstance(prod, int) else int(prod.to_integral_value(rounding=ROUND_HALF_UP))
    return prod

def eval_matrix(expr: str, precision: int = 10) -> list[str]:
    s = expr.strip()
    m_un = re.match(r"^(det|transpose|t)\s+(.+)$", s, re.I)
    if m_un:
        op, arg = m_un.group(1).lower(), m_un.group(2)
        mat = parse_matrix(arg)
        if op == "det":
            return [_fmt_elem(det_matrix(mat), precision)]
        tr = [[mat[i][j] for i in range(len(mat))] for j in range(len(mat[0]))]
        return format_matrix(tr, precision)

    depth, op_pos, op_ch = 0, -1, ""
    for i, ch in enumerate(s):
        if ch == "[": depth += 1
        elif ch == "]": depth -= 1
        elif depth == 0 and ch in "+-*":
            if ch in "+-" and i == 0: continue
            op_pos, op_ch = i, ch
            break
    if op_pos == -1:
        return format_matrix(parse_matrix(s), precision)
    left_s, right_s = s[:op_pos].strip(), s[op_pos + 1:].strip()

    if op_ch == "*":
        if left_s.startswith("[") and not right_s.startswith("["):
            mat, k = parse_matrix(left_s), _parse_num(right_s)
            return format_matrix([[_mul_val(x, k) for x in row] for row in mat], precision)
        if not left_s.startswith("[") and right_s.startswith("["):
            k, mat = _parse_num(left_s), parse_matrix(right_s)
            return format_matrix([[_mul_val(k, x) for x in row] for row in mat], precision)

    a, b = parse_matrix(left_s), parse_matrix(right_s)
    ra, ca, rb, cb = len(a), len(a[0]), len(b), len(b[0])
    if op_ch in "+-":
        if (ra, ca) != (rb, cb): raise MatrixErr(f"несовместимые размеры матриц ({ra}×{ca} и {rb}×{cb})")
        fn = _add_val if op_ch == "+" else _sub_val
        return format_matrix([[fn(a[i][j], b[i][j]) for j in range(ca)] for i in range(ra)], precision)
    if op_ch == "*":
        if ca != rb: raise MatrixErr(f"несовместимые размеры матриц ({ra}×{ca} и {rb}×{cb})")
        res = []
        for i in range(ra):
            row = []
            for j in range(cb):
                acc = 0
                for k in range(ca): acc = _add_val(acc, _mul_val(a[i][k], b[k][j]))
                row.append(acc)
            res.append(row)
        return format_matrix(res, precision)
    raise MatrixErr("неизвестная операция")
