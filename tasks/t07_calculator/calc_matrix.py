import re
from fractions import Fraction

NUMBER = re.compile(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
INTEGER = re.compile(r"[+-]?[0-9]+")
WORD = re.compile(r"[^\W\d]\w*")


def to_number(text):
    if INTEGER.fullmatch(text):
        return int(text)
    value = float(text)
    if value in (float("inf"), float("-inf")):
        raise ValueError("число слишком велико")
    return value


def parse_row(text):
    row = []
    for item in text.split(","):
        item = item.strip()
        if not NUMBER.fullmatch(item):
            raise ValueError(f"в матрице неверный элемент «{item}»")
        row.append(to_number(item))
    return row


def parse_matrix(text):
    if not (text.startswith("[") and text.endswith("]")):
        raise ValueError("матрица должна иметь вид [[1, 2], [3, 4]]")
    inner = text[1:-1]
    rows = []
    pos = 0
    while True:
        while pos < len(inner) and inner[pos].isspace():
            pos += 1
        if pos >= len(inner) or inner[pos] != "[":
            raise ValueError("матрица должна иметь вид [[1, 2], [3, 4]]")
        close = inner.find("]", pos)
        if close < 0:
            raise ValueError("в матрице не закрыта скобка")
        body = inner[pos + 1:close]
        if "[" in body:
            raise ValueError("матрица должна иметь вид [[1, 2], [3, 4]]")
        rows.append(parse_row(body))
        pos = close + 1
        while pos < len(inner) and inner[pos].isspace():
            pos += 1
        if pos == len(inner):
            break
        if inner[pos] != ",":
            raise ValueError("между строками матрицы нужна запятая")
        pos += 1
    if any(len(row) != len(rows[0]) for row in rows):
        raise ValueError("строки матрицы разной длины")
    return rows


def find_close(text, start):
    depth = 0
    for pos in range(start, len(text)):
        if text[pos] == "[":
            depth += 1
        elif text[pos] == "]":
            depth -= 1
            if depth == 0:
                return pos
    raise ValueError("в матрице не закрыта скобка")


def tokenize(text):
    tokens = []
    pos = 0
    while pos < len(text):
        char = text[pos]
        if char.isspace():
            pos += 1
            continue
        if char == "[":
            end = find_close(text, pos)
            tokens.append(("matrix", parse_matrix(text[pos:end + 1])))
            pos = end + 1
            continue
        after_operator = not tokens or tokens[-1][0] == "op"
        match = NUMBER.match(text, pos)
        if match and (after_operator or char not in "+-"):
            tokens.append(("number", to_number(match.group())))
            pos = match.end()
        elif char in "+-*/":
            tokens.append(("op", char))
            pos += 1
        else:
            word = WORD.match(text, pos)
            if not word:
                raise ValueError(f"недопустимый символ «{char}»")
            name = word.group().lower()
            if name not in ("det", "transpose", "t"):
                raise ValueError(f"неизвестное слово «{word.group()}»")
            tokens.append(("word", name))
            pos = word.end()
    return tokens


def size(matrix):
    return f"{len(matrix)}×{len(matrix[0])}"


def add(a, b, sign):
    if size(a) != size(b):
        raise ValueError(f"несовместимые размеры матриц ({size(a)} и {size(b)})")
    return [[x + sign * y for x, y in zip(row_a, row_b)] for row_a, row_b in zip(a, b)]


def multiply(a, b):
    if len(a[0]) != len(b):
        raise ValueError(f"несовместимые размеры матриц ({size(a)} и {size(b)})")
    return [[sum(a[i][k] * b[k][j] for k in range(len(b))) for j in range(len(b[0]))] for i in range(len(a))]


def scale(matrix, number):
    return [[x * number for x in row] for row in matrix]


def transpose(matrix):
    return [list(row) for row in zip(*matrix)]


def exact(value):
    if isinstance(value, int):
        return Fraction(value)
    return Fraction(repr(value))


def determinant(matrix):
    if len(matrix) != len(matrix[0]):
        raise ValueError(f"определитель есть только у квадратной матрицы, а здесь {size(matrix)}")
    rows = [[exact(x) for x in row] for row in matrix]
    n = len(rows)
    result = Fraction(1)
    for col in range(n):
        pivot = None
        for r in range(col, n):
            if rows[r][col] != 0:
                pivot = r
                break
        if pivot is None:
            result = Fraction(0)
            break
        if pivot != col:
            rows[col], rows[pivot] = rows[pivot], rows[col]
            result = -result
        result *= rows[col][col]
        for r in range(col + 1, n):
            factor = rows[r][col] / rows[col][col]
            for c in range(col, n):
                rows[r][c] -= factor * rows[col][c]
    if all(isinstance(x, int) for row in matrix for x in row):
        return int(result)
    return float(result)


def calculate(text):
    tokens = tokenize(text)
    kinds = [kind for kind, _ in tokens]
    values = [value for _, value in tokens]
    if kinds == ["matrix"]:
        return values[0]
    if kinds == ["word", "matrix"]:
        if values[0] == "det":
            return determinant(values[1])
        return transpose(values[1])
    if kinds == ["matrix", "op", "matrix"]:
        if values[1] == "+":
            return add(values[0], values[2], 1)
        if values[1] == "-":
            return add(values[0], values[2], -1)
        if values[1] == "*":
            return multiply(values[0], values[2])
    if kinds == ["matrix", "op", "number"] and values[1] == "*":
        return scale(values[0], values[2])
    if kinds == ["number", "op", "matrix"] and values[1] == "*":
        return scale(values[2], values[0])
    raise ValueError("неверная команда matrix: нужно A + B, A - B, A * B, A * число, det A или transpose A")
