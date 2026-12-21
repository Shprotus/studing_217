import ast
import math
import re


def parse_matrix(text: str) -> list[list[int | float]]:
    cleaned = text.strip()
    if re.search(r"\b(?:inf|nan)\b", cleaned, flags=re.IGNORECASE):
        raise ValueError("некорректное числовое значение в матрице")
    data = ast.literal_eval(cleaned)
    if not isinstance(data, list) or not data or not all(isinstance(r, list) and r for r in data):
        raise ValueError("некорректный формат матрицы")
    cols = len(data[0])
    mat: list[list[int | float]] = []
    for row in data:
        if len(row) != cols:
            raise ValueError("строки матрицы имеют разную длину")
        parsed_row: list[int | float] = []
        for elem in row:
            if isinstance(elem, bool) or not isinstance(elem, (int, float)):
                raise ValueError("элемент матрицы должен быть числом")
            if isinstance(elem, float) and (math.isnan(elem) or math.isinf(elem)):
                raise ValueError("переполнение или некорректное число в матрице")
            parsed_row.append(elem)
        mat.append(parsed_row)
    return mat


def fmt_elem(x: int | float, precision: int) -> str:
    if isinstance(x, int):
        return str(x)
    if math.isnan(x) or math.isinf(x):
        raise ValueError("переполнение при форматировании матрицы")
    s = f"{x:.{precision}f}".rstrip("0")
    if s.endswith("."):
        s = s + "0"
    if s == "-0.0":
        return "0.0"
    return s


def format_matrix(mat: list[list[int | float]], precision: int = 10) -> str:
    rows_str = [
        "[" + ", ".join(fmt_elem(x, precision) for x in row) + "]"
        for row in mat
    ]
    if len(rows_str) == 1:
        return f"= [{rows_str[0]}]"
    lines = [f"= [{rows_str[0]},"]
    for r in rows_str[1:-1]:
        lines.append(f"   {r},")
    lines.append(f"   {rows_str[-1]}]")
    return "\n".join(lines)


def calc_det(mat: list[list[float]]) -> float:
    n = len(mat)
    if n == 1:
        return mat[0][0]
    if n == 2:
        return mat[0][0] * mat[1][1] - mat[0][1] * mat[1][0]
    total = 0.0
    for c in range(n):
        minor = [[mat[r][col] for col in range(n) if col != c] for r in range(1, n)]
        sign = 1.0 if c % 2 == 0 else -1.0
        total += sign * mat[0][c] * calc_det(minor)
    return total


def evaluate_matrix(raw_cmd: str, precision: int = 10) -> str:
    body = re.sub(r"^\s*matrix\s+", "", raw_cmd, flags=re.IGNORECASE).strip()

    if re.match(r"^det\s+", body, re.IGNORECASE):
        m_txt = re.sub(r"^det\s+", "", body, flags=re.IGNORECASE).strip()
        mat = parse_matrix(m_txt)
        n = len(mat)
        if any(len(r) != n for r in mat):
            raise ValueError("определитель определён только для квадратных матриц")
        d = calc_det([[float(x) for x in r] for r in mat])
        if math.isnan(d) or math.isinf(d):
            raise ValueError("переполнение при вычислении определителя")
        if all(isinstance(x, int) for r in mat for x in r) and abs(d - round(d)) < 1e-9:
            return f"= {int(round(d))}"
        return f"= {fmt_elem(d, precision)}"

    if re.match(r"^(?:transpose|t)\s+", body, re.IGNORECASE):
        m_txt = re.sub(r"^(?:transpose|t)\s+", "", body, flags=re.IGNORECASE).strip()
        mat = parse_matrix(m_txt)
        rows, cols = len(mat), len(mat[0])
        tr = [[mat[r][c] for r in range(rows)] for c in range(cols)]
        return format_matrix(tr, precision)

    num_pat = r"[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?"
    m_bin = re.match(r"^(\[[\s\S]*?\])\s*([+\-\*])\s*(\[[\s\S]*?\])$", body)
    if m_bin:
        a = parse_matrix(m_bin.group(1))
        op = m_bin.group(2)
        b = parse_matrix(m_bin.group(3))
        ra, ca = len(a), len(a[0])
        rb, cb = len(b), len(b[0])
        if op in ("+", "-"):
            if ra != rb or ca != cb:
                raise ValueError(f"несовместимые размеры матриц ({ra}×{ca} и {rb}×{cb})")
            sign = 1 if op == "+" else -1
            res = [[a[r][c] + sign * b[r][c] for c in range(ca)] for r in range(ra)]
            return format_matrix(res, precision)
        if ca != rb:
            raise ValueError(f"несовместимые размеры матриц ({ra}×{ca} и {rb}×{cb})")
        res = [
            [sum(a[r][k] * b[k][c] for k in range(ca)) for c in range(cb)]
            for r in range(ra)
        ]
        return format_matrix(res, precision)

    m_sc_r = re.match(rf"^(\[[\s\S]*?\])\s*\*\s*({num_pat})$", body)
    if m_sc_r:
        a = parse_matrix(m_sc_r.group(1))
        k_raw = m_sc_r.group(2)
        k = int(k_raw) if re.fullmatch(r"[+-]?\d+", k_raw) else float(k_raw)
        res = [[x * k for x in r] for r in a]
        return format_matrix(res, precision)

    m_sc_l = re.match(rf"^({num_pat})\s*\*\s*(\[[\s\S]*?\])$", body)
    if m_sc_l:
        k_raw = m_sc_l.group(1)
        k = int(k_raw) if re.fullmatch(r"[+-]?\d+", k_raw) else float(k_raw)
        a = parse_matrix(m_sc_l.group(2))
        res = [[k * x for x in r] for r in a]
        return format_matrix(res, precision)

    if re.fullmatch(r"\[[\s\S]*\]", body):
        mat = parse_matrix(body)
        return format_matrix(mat, precision)

    raise ValueError("некорректная матричная операция")
