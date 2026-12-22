import math
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext


class MatrixError(Exception):
    pass


NUM_TOKEN_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")


def _format_elem(val: int | float, precision: int = 10) -> str:
    if isinstance(val, int) and not isinstance(val, bool):
        return str(val)
    fval = float(val)
    if math.isnan(fval) or math.isinf(fval):
        raise MatrixError("числовое переполнение в матрице")
    if fval == 0.0:
        return "0.0"

    with localcontext() as ctx:
        ctx.prec = 60
        d = Decimal(str(fval))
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


def _parse_number(tok: str) -> int | float:
    tok = tok.strip()
    if not NUM_TOKEN_RE.match(tok):
        raise MatrixError(f"некорректное число: {tok}")
    if "." not in tok and "e" not in tok.lower():
        return int(tok)
    fv = float(tok)
    if math.isnan(fv) or math.isinf(fv):
        raise MatrixError("числовое переполнение")
    return fv


def parse_matrix(text: str) -> list[list[int | float]]:
    s = text.strip()
    if not (s.startswith("[[") and s.endswith("]]")):
        raise MatrixError("матрица должна быть в формате [[...], [...]]")

    inner = s[1:-1].strip()
    if not inner:
        raise MatrixError("пустая матрица")

    rows: list[list[int | float]] = []
    i = 0
    n = len(inner)

    while i < n:
        while i < n and inner[i].isspace():
            i += 1
        if i >= n:
            break
        if inner[i] != "[":
            raise MatrixError("ожидалась '[' в описании строки матрицы")
        end_bracket = inner.find("]", i + 1)
        if end_bracket == -1:
            raise MatrixError("незакрытая скобка '[' в строке матрицы")

        row_content = inner[i + 1 : end_bracket].strip()
        if not row_content:
            raise MatrixError("пустая строка матрицы")

        raw_items = [x.strip() for x in row_content.split(",")]
        if any(x == "" for x in raw_items):
            raise MatrixError("пустой элемент в строке матрицы")

        row = [_parse_number(x) for x in raw_items]
        rows.append(row)

        i = end_bracket + 1
        while i < n and inner[i].isspace():
            i += 1
        if i < n:
            if inner[i] != ",":
                raise MatrixError("ожидалась ',' между строками матрицы")
            i += 1
            while i < n and inner[i].isspace():
                i += 1
            if i >= n:
                raise MatrixError("лишняя запятая после последней строки матрицы")

    if not rows:
        raise MatrixError("пустая матрица")

    cols = len(rows[0])
    for r in rows:
        if len(r) != cols:
            raise MatrixError("строки матрицы имеют разную длину")

    return rows


def format_matrix(mat: list[list[int | float]], precision: int = 10) -> str:
    formatted_rows = []
    for row in mat:
        elems = [_format_elem(x, precision=precision) for x in row]
        formatted_rows.append("[" + ", ".join(elems) + "]")

    if len(formatted_rows) == 1:
        return "[" + formatted_rows[0] + "]"

    lines = ["[" + formatted_rows[0] + ","]
    for r_str in formatted_rows[1:-1]:
        lines.append("   " + r_str + ",")
    lines.append("   " + formatted_rows[-1] + "]")
    return "\n".join(lines)


def _split_top_level_op(expr: str) -> tuple[str, str, str] | None:
    depth = 0
    op_pos = -1
    op_char = ""
    for i, ch in enumerate(expr):
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth < 0:
                raise MatrixError("несбалансированные скобки в матричном выражении")
        elif depth == 0 and ch in "+-*":
            # Знак числа в самом начале выражения (например: -2 * [[1, 2]])
            if ch in "+-" and i == 0:
                continue
            # Знак числа сразу после '*' (например: [[1, 2]] * -1)
            if (
                ch in "+-"
                and op_pos != -1
                and op_char == "*"
                and expr[op_pos + 1 : i].strip() == ""
            ):
                continue
            if op_pos != -1:
                raise MatrixError(
                    "поддерживается только одна матричная операция за раз"
                )
            op_pos = i
            op_char = ch

    if depth != 0:
        raise MatrixError("несбалансированные скобки в матричном выражении")
    if op_pos == -1:
        return None
    return expr[:op_pos].strip(), op_char, expr[op_pos + 1 :].strip()


def _mat_add_sub(
    a: list[list[int | float]], b: list[list[int | float]], is_add: bool
) -> list[list[int | float]]:
    ra, ca = len(a), len(a[0])
    rb, cb = len(b), len(b[0])
    if (ra, ca) != (rb, cb):
        raise MatrixError(f"несовместимые размеры матриц ({ra}×{ca} и {rb}×{cb})")
    res = []
    for i in range(ra):
        row = []
        for j in range(ca):
            val = a[i][j] + b[i][j] if is_add else a[i][j] - b[i][j]
            row.append(val)
        res.append(row)
    return res


def _mat_mul(
    a: list[list[int | float]], b: list[list[int | float]]
) -> list[list[int | float]]:
    ra, ca = len(a), len(a[0])
    rb, cb = len(b), len(b[0])
    if ca != rb:
        raise MatrixError(f"несовместимые размеры матриц ({ra}×{ca} и {rb}×{cb})")
    res = []
    for i in range(ra):
        row = []
        for j in range(cb):
            s: int | float = 0
            for k in range(ca):
                s = s + a[i][k] * b[k][j]
            row.append(s)
        res.append(row)
    return res


def _mat_scalar_mul(
    mat: list[list[int | float]], k: int | float
) -> list[list[int | float]]:
    return [[x * k for x in row] for row in mat]


def _determinant(mat: list[list[int | float]]) -> int | float:
    n = len(mat)
    m = len(mat[0])
    if n != m:
        raise MatrixError(
            f"определитель определён только для квадратных матриц (получена {n}×{m})"
        )

    all_ints = all(
        isinstance(x, int) and not isinstance(x, bool) for row in mat for x in row
    )
    if all_ints:
        # Точный метод Барейса (целочисленное исключение без потерь точности)
        a = [list(row) for row in mat]
        sign = 1
        prev_pivot = 1
        for k in range(n - 1):
            if a[k][k] == 0:
                swap_row = -1
                for r in range(k + 1, n):
                    if a[r][k] != 0:
                        swap_row = r
                        break
                if swap_row == -1:
                    return 0
                a[k], a[swap_row] = a[swap_row], a[k]
                sign = -sign
            pivot = a[k][k]
            for i in range(k + 1, n):
                for j in range(k + 1, n):
                    a[i][j] = (a[i][j] * pivot - a[i][k] * a[k][j]) // prev_pivot
            prev_pivot = pivot
        return sign * a[n - 1][n - 1]
    else:
        # Метод Гаусса с выбором главного элемента для вещественных матриц
        a = [[float(x) for x in row] for row in mat]
        det = 1.0
        for k in range(n):
            max_r = max(range(k, n), key=lambda r: abs(a[r][k]))
            if abs(a[max_r][k]) < 1e-15:
                return 0.0
            if max_r != k:
                a[k], a[max_r] = a[max_r], a[k]
                det = -det
            pivot = a[k][k]
            det *= pivot
            for i in range(k + 1, n):
                factor = a[i][k] / pivot
                for j in range(k + 1, n):
                    a[i][j] -= factor * a[k][j]
        return det


def _transpose(mat: list[list[int | float]]) -> list[list[int | float]]:
    rows, cols = len(mat), len(mat[0])
    return [[mat[i][j] for i in range(rows)] for j in range(cols)]


def evaluate_matrix(text: str, precision: int = 10) -> str:
    m_cmd = re.match(r"^\s*matrix\s+(.*)$", text, re.IGNORECASE)
    if not m_cmd:
        raise MatrixError("неверный синтаксис команды matrix")
    body = m_cmd.group(1).strip()
    if not body:
        raise MatrixError("не указано матричное выражение")

    # Проверяем унарные команды det и transpose / t
    m_unary = re.match(r"^(det|transpose|t)\s+(.*)$", body, re.IGNORECASE)
    if m_unary:
        op_name = m_unary.group(1).lower()
        mat = parse_matrix(m_unary.group(2))
        if op_name == "det":
            det_val = _determinant(mat)
            return _format_elem(det_val, precision=precision)
        else:
            tr_mat = _transpose(mat)
            return format_matrix(tr_mat, precision=precision)

    split_res = _split_top_level_op(body)
    if split_res is None:
        mat = parse_matrix(body)
        return format_matrix(mat, precision=precision)

    left_s, op, right_s = split_res
    if not left_s or not right_s:
        raise MatrixError("неполное матричное выражение")

    left_is_mat = left_s.startswith("[")
    right_is_mat = right_s.startswith("[")

    if left_is_mat and right_is_mat:
        mat_a = parse_matrix(left_s)
        mat_b = parse_matrix(right_s)
        if op == "+":
            res_mat = _mat_add_sub(mat_a, mat_b, True)
        elif op == "-":
            res_mat = _mat_add_sub(mat_a, mat_b, False)
        else:
            res_mat = _mat_mul(mat_a, mat_b)
        return format_matrix(res_mat, precision=precision)

    if op != "*":
        raise MatrixError("сложение и вычитание возможны только между матрицами")

    if left_is_mat and not right_is_mat:
        mat_a = parse_matrix(left_s)
        scalar = _parse_number(right_s)
        return format_matrix(_mat_scalar_mul(mat_a, scalar), precision=precision)

    if not left_is_mat and right_is_mat:
        scalar = _parse_number(left_s)
        mat_b = parse_matrix(right_s)
        return format_matrix(_mat_scalar_mul(mat_b, scalar), precision=precision)

    raise MatrixError("в выражении должна присутствовать хотя бы одна матрица")
