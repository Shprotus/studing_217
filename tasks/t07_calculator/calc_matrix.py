"""Матричные операции для калькулятора."""

import math
import re
from fractions import Fraction

NUMBER_RE = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")


class MatrixError(Exception):
    """Ошибка матричной операции."""


def parse_scalar_at(text, pos):
    match = NUMBER_RE.match(text, pos)
    if not match:
        raise MatrixError("ожидалось число")
    end = match.end()
    if end < len(text) and (text[end].isalnum() or text[end] in "._"):
        raise MatrixError("неверная запись числа")
    raw = match.group(0)
    if any(ch in raw for ch in ".eE"):
        value = float(raw)
        if not math.isfinite(value):
            raise MatrixError(f"неверное число {raw}")
    else:
        value = int(raw)
    return value, end


def parse_matrix_at(text, pos):
    """Разбирает матрицу [[...], [...]] с позиции pos."""
    if pos >= len(text) or text[pos] != "[":
        raise MatrixError("ожидалась матрица в квадратных скобках")
    pos += 1
    rows = []
    pos = skip_spaces(text, pos)
    if pos < len(text) and text[pos] == "]":
        raise MatrixError("пустая матрица недопустима")
    while True:
        pos = skip_spaces(text, pos)
        if pos >= len(text) or text[pos] != "[":
            raise MatrixError("строка матрицы должна быть в квадратных скобках")
        pos += 1
        row = []
        pos = skip_spaces(text, pos)
        if pos < len(text) and text[pos] == "]":
            raise MatrixError("пустая строка матрицы недопустима")
        while True:
            pos = skip_spaces(text, pos)
            value, pos = parse_scalar_at(text, pos)
            row.append(value)
            pos = skip_spaces(text, pos)
            if pos >= len(text):
                raise MatrixError("не закрыта квадратная скобка")
            if text[pos] == ",":
                pos += 1
                continue
            if text[pos] == "]":
                pos += 1
                break
            raise MatrixError("ожидалась запятая или закрывающая скобка")
        rows.append(row)
        pos = skip_spaces(text, pos)
        if pos >= len(text):
            raise MatrixError("не закрыта внешняя квадратная скобка")
        if text[pos] == ",":
            pos += 1
            pos = skip_spaces(text, pos)
            if pos < len(text) and text[pos] == "]":
                raise MatrixError("лишняя запятая в матрице")
            continue
        if text[pos] == "]":
            pos += 1
            break
        raise MatrixError("ожидалась запятая или закрывающая скобка")
    width = len(rows[0])
    for row in rows:
        if len(row) != width:
            raise MatrixError("матрица должна быть прямоугольной")
    return rows, pos


def skip_spaces(text, pos):
    while pos < len(text) and text[pos].isspace():
        pos += 1
    return pos


def parse_operand(text, pos):
    pos = skip_spaces(text, pos)
    if pos >= len(text):
        raise MatrixError("не хватает операнда")
    if text[pos] == "[":
        return parse_matrix_at(text, pos)
    if text[pos].isdigit() or text[pos] == "." or text[pos] in "+-":
        value, end = parse_scalar_at(text, pos)
        return value, end
    raise MatrixError("не удалось разобрать операнд")


def is_matrix(value):
    return isinstance(value, list)


def dimensions(rows):
    return f"{len(rows)}×{len(rows[0])}"


def matrix_add(a, b, sign):
    if len(a) != len(b) or len(a[0]) != len(b[0]):
        raise MatrixError(
            f"несовместимые размеры матриц ({dimensions(a)} и {dimensions(b)})"
        )
    result = []
    for row_a, row_b in zip(a, b):
        result.append([x + sign * y for x, y in zip(row_a, row_b)])
    return result


def matrix_mul(a, b):
    if len(a[0]) != len(b):
        raise MatrixError(
            f"несовместимые размеры матриц ({dimensions(a)} и {dimensions(b)})"
        )
    result = []
    for i in range(len(a)):
        row = []
        for j in range(len(b[0])):
            total = 0
            for k in range(len(b)):
                total += a[i][k] * b[k][j]
            row.append(total)
        result.append(row)
    return result


def matrix_scalar(a, scalar):
    return [[element * scalar for element in row] for row in a]


def determinant(rows):
    n = len(rows)
    if n != len(rows[0]):
        raise MatrixError("определитель определён только для квадратной матрицы")
    all_int = all(isinstance(x, int) for row in rows for x in row)
    work = []
    for row in rows:
        work.append([Fraction(x) if isinstance(x, int) else Fraction(str(x)) for x in row])
    det = Fraction(1)
    for col in range(n):
        pivot = None
        for row in range(col, n):
            if work[row][col] != 0:
                pivot = row
                break
        if pivot is None:
            return 0
        if pivot != col:
            work[col], work[pivot] = work[pivot], work[col]
            det = -det
        pivot_value = work[col][col]
        det *= pivot_value
        for row in range(col + 1, n):
            factor = work[row][col] / pivot_value
            if factor == 0:
                continue
            for k in range(col, n):
                work[row][k] -= factor * work[col][k]
    if all_int and det.denominator == 1:
        return int(det)
    return float(det)


def transpose(rows):
    return [[rows[i][j] for i in range(len(rows))] for j in range(len(rows[0]))]


def evaluate(text):
    """Выполняет команду matrix (без слова matrix).

    Возвращает ("matrix", строки) или ("scalar", число).
    """
    stripped = text.strip()
    lowered = stripped.lower()
    if not stripped:
        raise MatrixError("команда matrix требует выражение")
    if lowered.startswith("det ") or lowered == "det":
        operand, end = parse_operand(stripped, 3)
        if skip_spaces(stripped, end) != len(stripped) or not is_matrix(operand):
            raise MatrixError("после det ожидается матрица")
        return "scalar", determinant(operand)
    for word in ("transpose", "t"):
        if lowered == word or (lowered.startswith(word) and len(stripped) > len(word)
                               and stripped[len(word)].isspace()):
            operand, end = parse_operand(stripped, len(word))
            if skip_spaces(stripped, end) != len(stripped) or not is_matrix(operand):
                raise MatrixError(f"после {word} ожидается матрица")
            return "matrix", transpose(operand)

    first, pos = parse_operand(stripped, 0)
    pos = skip_spaces(stripped, pos)
    if pos == len(stripped):
        if not is_matrix(first):
            raise MatrixError("ожидается матрица")
        return "matrix", first
    operator = stripped[pos]
    if operator not in "+-*":
        raise MatrixError(f"неизвестная операция {operator}")
    second, pos = parse_operand(stripped, pos + 1)
    if skip_spaces(stripped, pos) != len(stripped):
        raise MatrixError("лишние символы в матричном выражении")
    if is_matrix(first) and is_matrix(second):
        if operator == "+":
            return "matrix", matrix_add(first, second, 1)
        if operator == "-":
            return "matrix", matrix_add(first, second, -1)
        return "matrix", matrix_mul(first, second)
    if is_matrix(first) and not is_matrix(second):
        if operator != "*":
            raise MatrixError("матрицу можно только умножить на число")
        return "matrix", matrix_scalar(first, second)
    if not is_matrix(first) and is_matrix(second):
        if operator != "*":
            raise MatrixError("число можно только умножить на матрицу")
        return "matrix", matrix_scalar(second, first)
    raise MatrixError("в выражении должна быть хотя бы одна матрица")
