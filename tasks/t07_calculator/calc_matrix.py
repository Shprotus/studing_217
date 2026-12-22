import re
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation, localcontext


class MatrixErr(Exception):
    """Ошибка операций над матрицами."""
    pass


_NUMBER_RE = re.compile(
    r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$"
)
_MAX_INT_DIGITS = 1000
_MAX_DECIMAL = Decimal("1.7976931348623157e+308")


def _parse_scalar(text: str):
    s = text.strip()
    if not _NUMBER_RE.match(s):
        raise MatrixErr(f"некорректное число '{s}'")
    if "." not in s and "e" not in s.lower():
        value = int(s)
        if abs(value) >= 10 ** _MAX_INT_DIGITS:
            raise MatrixErr("число слишком велико")
        return value
    try:
        d = Decimal(s)
    except InvalidOperation as exc:
        raise MatrixErr(f"некорректное число '{s}'") from exc
    if not d.is_finite() or abs(d) > _MAX_DECIMAL:
        raise MatrixErr("число слишком велико")
    return d


def parse_matrix(text: str) -> list[list]:
    """Разбирает строку вида '[[1, 2], [3, 4]]' в список строк."""
    s = text.strip()
    if not (s.startswith("[[") and s.endswith("]]")):
        raise MatrixErr("матрица должна быть в формате [[...], [...]]")

    inner = s[1:-1].strip()
    rows = []
    depth = 0
    row_start = None

    for i, ch in enumerate(inner):
        if ch == "[":
            if depth != 0:
                raise MatrixErr("лишняя вложенность в матрице")
            depth = 1
            row_start = i + 1
        elif ch == "]":
            if depth != 1:
                raise MatrixErr("несогласованные скобки в матрице")
            row_text = inner[row_start:i].strip()
            if not row_text:
                raise MatrixErr("пустая строка матрицы")
            rows.append([_parse_scalar(x) for x in row_text.split(",")])
            depth = 0
        elif depth == 0 and ch not in " ,":
            raise MatrixErr("некорректный разделитель строк матрицы")

    if depth != 0 or not rows:
        raise MatrixErr("некорректный формат матрицы")

    width = len(rows[0])
    if any(len(row) != width for row in rows):
        raise MatrixErr("строки матрицы разной длины")
    return rows


def _format_element(value, precision: int) -> str:
    if isinstance(value, int):
        return str(value)
    if value == 0:
        return "0.0"

    quantum = Decimal("1") if precision == 0 else Decimal("1." + "0" * precision)
    try:
        rounded = value.quantize(quantum, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise MatrixErr("число слишком велико") from exc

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


def format_matrix(mat: list[list], precision: int = 10) -> list[str]:
    """Форматирует матрицу в строки вывода (с выравниванием по столбцу)."""
    rows_count = len(mat)
    lines = []
    for i, row in enumerate(mat):
        row_text = "[" + ", ".join(_format_element(x, precision) for x in row) + "]"
        if rows_count == 1:
            lines.append(f"[{row_text}]")
        elif i == 0:
            lines.append(f"[{row_text},")
        elif i == rows_count - 1:
            lines.append(f" {row_text}]")
        else:
            lines.append(f" {row_text},")
    return lines


def _add(a, b):
    if isinstance(a, int) and isinstance(b, int):
        return a + b
    with localcontext() as ctx:
        ctx.prec = 80
        return Decimal(a) + Decimal(b)


def _sub(a, b):
    if isinstance(a, int) and isinstance(b, int):
        return a - b
    with localcontext() as ctx:
        ctx.prec = 80
        return Decimal(a) - Decimal(b)


def _mul(a, b):
    if isinstance(a, int) and isinstance(b, int):
        return a * b
    with localcontext() as ctx:
        ctx.prec = 80
        return Decimal(a) * Decimal(b)


def _div(a, b):
    with localcontext() as ctx:
        ctx.prec = 80
        return Decimal(a) / Decimal(b)


def det_matrix(mat: list[list]):
    """Определитель квадратной матрицы (метод Гаусса)."""
    rows_count, cols_count = len(mat), len(mat[0])
    if rows_count != cols_count:
        raise MatrixErr(
            f"определитель только для квадратной матрицы "
            f"(получена {rows_count}×{cols_count})"
        )
    if rows_count == 1:
        return mat[0][0]

    work = [[x for x in row] for row in mat]
    sign = 1

    for i in range(rows_count):
        pivot = next((k for k in range(i, rows_count) if work[k][i] != 0), None)
        if pivot is None:
            all_int = all(
                isinstance(x, int) for row in mat for x in row
            )
            return 0 if all_int else Decimal("0")
        if pivot != i:
            work[i], work[pivot] = work[pivot], work[i]
            sign = -sign

        for k in range(i + 1, rows_count):
            if work[k][i] == 0:
                continue
            factor = _div(work[k][i], work[i][i])
            for j in range(i, rows_count):
                work[k][j] = _sub(work[k][j], _mul(factor, work[i][j]))

    product = sign
    for i in range(rows_count):
        product = _mul(product, work[i][i])

    if all(isinstance(x, int) for row in mat for x in row):
        if isinstance(product, int):
            return product
        return int(product.to_integral_value(rounding=ROUND_HALF_UP))
    return product


def eval_matrix(expr: str, precision: int = 10) -> list[str]:
    """Вычисляет матричное выражение и возвращает строки для вывода."""
    s = expr.strip()

    unary = re.match(r"^(det|transpose|t)\s+(.+)$", s, re.I)
    if unary:
        op = unary.group(1).lower()
        mat = parse_matrix(unary.group(2))
        if op == "det":
            return [_format_element(det_matrix(mat), precision)]
        transposed = [
            [mat[i][j] for i in range(len(mat))]
            for j in range(len(mat[0]))
        ]
        return format_matrix(transposed, precision)

    depth = 0
    op_pos = -1
    op_char = ""
    for i, ch in enumerate(s):
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
        elif depth == 0 and ch in "+-*":
            if ch in "+-" and i == 0:
                continue
            op_pos = i
            op_char = ch
            break

    if op_pos == -1:
        return format_matrix(parse_matrix(s), precision)

    left_s = s[:op_pos].strip()
    right_s = s[op_pos + 1:].strip()

    if op_char == "*":
        if left_s.startswith("[") and not right_s.startswith("["):
            mat = parse_matrix(left_s)
            k = _parse_scalar(right_s)
            return format_matrix(
                [[_mul(x, k) for x in row] for row in mat],
                precision,
            )
        if not left_s.startswith("[") and right_s.startswith("["):
            k = _parse_scalar(left_s)
            mat = parse_matrix(right_s)
            return format_matrix(
                [[_mul(k, x) for x in row] for row in mat],
                precision,
            )

    a = parse_matrix(left_s)
    b = parse_matrix(right_s)
    ra, ca = len(a), len(a[0])
    rb, cb = len(b), len(b[0])

    if op_char in "+-":
        if (ra, ca) != (rb, cb):
            raise MatrixErr(
                f"несовместимые размеры матриц ({ra}×{ca} и {rb}×{cb})"
            )
        fn = _add if op_char == "+" else _sub
        return format_matrix(
            [[fn(a[i][j], b[i][j]) for j in range(ca)] for i in range(ra)],
            precision,
        )

    if op_char == "*":
        if ca != rb:
            raise MatrixErr(
                f"несовместимые размеры матриц ({ra}×{ca} и {rb}×{cb})"
            )
        result = []
        for i in range(ra):
            row = []
            for j in range(cb):
                acc = 0
                for k in range(ca):
                    acc = _add(acc, _mul(a[i][k], b[k][j]))
                row.append(acc)
            result.append(row)
        return format_matrix(result, precision)

    raise MatrixErr("неизвестная операция")