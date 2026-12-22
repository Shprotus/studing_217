import math
import re


class LogicError(Exception):
    pass


IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*")
NUMBER_RE = re.compile(r"^(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")


def has_logic_markers(text: str) -> bool:
    # Убираем часть после «где», чтобы не реагировать на '=' в присваиваниях переменных
    main_part = re.split(
        r"(?<![A-Za-zА-Яа-я0-9_])где(?![A-Za-zА-Яа-я0-9_])",
        text,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    if any(op in main_part for op in ("==", "!=", "<=", ">=", "<", ">")):
        return True
    if re.search(
        r"(?<![A-Za-z0-9_])(?:AND|OR|NOT|true|false)(?![A-Za-z0-9_])",
        main_part,
        re.IGNORECASE,
    ):
        return True
    return False


def _parse_var_value(raw: str) -> bool | int | float:
    s = raw.strip()
    low = s.lower()
    if low == "true":
        return True
    if low == "false":
        return False

    sign = 1
    if s.startswith("-"):
        sign = -1
        s = s[1:].strip()
    elif s.startswith("+"):
        s = s[1:].strip()

    m = NUMBER_RE.match(s)
    if not m or m.end() != len(s):
        raise LogicError(f"некорректное значение переменной: {raw.strip()}")
    num_s = m.group(0)
    if "." not in num_s and "e" not in num_s.lower():
        return sign * int(num_s)
    return sign * float(num_s)


def _split_where(text: str) -> tuple[str, dict[str, bool | int | float]]:
    parts = re.split(
        r"(?<![A-Za-zА-Яа-я0-9_])где(?![A-Za-zА-Яа-я0-9_])", text, flags=re.IGNORECASE
    )
    if len(parts) == 1:
        return text.strip(), {}
    if len(parts) > 2:
        raise LogicError("некорректное использование «где»")

    # Убираем возможную запятую перед «где»
    expr_part = parts[0].strip().rstrip(",").strip()
    vars_part = parts[1].strip()
    if not vars_part:
        raise LogicError("не указаны значения переменных после «где»")

    env: dict[str, bool | int | float] = {}
    for item in vars_part.split(","):
        item = item.strip()
        if "=" not in item:
            raise LogicError(f"некорректное присваивание: {item}")
        k, v_str = item.split("=", 1)
        k = k.strip()
        if not IDENT_RE.match(k):
            raise LogicError(f"некорректное имя переменной: {k}")
        if k.lower() in ("and", "or", "not", "true", "false"):
            raise LogicError(f"зарезервированное имя: {k}")
        env[k] = _parse_var_value(v_str)
    return expr_part, env


def _tokenize_logic(expr: str) -> list[tuple[str, str]]:
    tokens = []
    i = 0
    n = len(expr)
    while i < n:
        ch = expr[i]
        if ch.isspace():
            i += 1
            continue
        two = expr[i : i + 2]
        if two in ("==", "!=", "<=", ">="):
            tokens.append(("CMP", two))
            i += 2
            continue
        if ch in "<>":
            tokens.append(("CMP", ch))
            i += 1
            continue
        if ch in "+-*/()":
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
            word = m_id.group(0)
            low = word.lower()
            if low == "and":
                tokens.append(("LOGIC", "AND"))
            elif low == "or":
                tokens.append(("LOGIC", "OR"))
            elif low == "not":
                tokens.append(("LOGIC", "NOT"))
            elif low == "true":
                tokens.append(("BOOL", "true"))
            elif low == "false":
                tokens.append(("BOOL", "false"))
            else:
                tokens.append(("ID", word))
            i += m_id.end()
            continue
        raise LogicError(f"неожиданный символ в логическом выражении: {ch}")
    return tokens


class _LogicParser:
    def __init__(
        self, tokens: list[tuple[str, str]], env: dict[str, bool | int | float]
    ):
        self.tokens = tokens
        self.pos = 0
        self.env = env

    def peek(self) -> tuple[str, str] | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def consume(self) -> tuple[str, str]:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse(self) -> bool:
        if not self.tokens:
            raise LogicError("пустое логическое выражение")
        val = self.parse_or()
        if self.peek() is not None:
            raise LogicError(f"неожиданный токен: {self.peek()[1]}")
        if not isinstance(val, bool):
            raise LogicError("результат выражения не является логическим значением")
        return val

    def parse_or(self):
        left = self.parse_and()
        while self.peek() == ("LOGIC", "OR"):
            self.consume()
            right = self.parse_and()
            if not isinstance(left, bool) or not isinstance(right, bool):
                raise LogicError("оператор OR применим только к логическим значениям")
            left = left or right
        return left

    def parse_and(self):
        left = self.parse_not()
        while self.peek() == ("LOGIC", "AND"):
            self.consume()
            right = self.parse_not()
            if not isinstance(left, bool) or not isinstance(right, bool):
                raise LogicError("оператор AND применим только к логическим значениям")
            left = left and right
        return left

    def parse_not(self):
        if self.peek() == ("LOGIC", "NOT"):
            self.consume()
            val = self.parse_not()
            if not isinstance(val, bool):
                raise LogicError("оператор NOT применим только к логическому значению")
            return not val
        return self.parse_comparison()

    def parse_comparison(self):
        left = self.parse_arith_expr()
        tok = self.peek()
        if tok is not None and tok[0] == "CMP":
            op = self.consume()[1]
            right = self.parse_arith_expr()
            if self.peek() is not None and self.peek()[0] == "CMP":
                raise LogicError("цепочки сравнений не поддерживаются")
            return self._compare(left, op, right)
        return left

    def _compare(self, a, op: str, b) -> bool:
        a_is_bool = isinstance(a, bool)
        b_is_bool = isinstance(b, bool)
        if a_is_bool or b_is_bool:
            if not (a_is_bool and b_is_bool):
                raise LogicError("нельзя сравнивать логическое значение с числом")
            if op == "==":
                return a == b
            if op == "!=":
                return a != b
            raise LogicError(f"оператор {op} не применим к логическим значениям")

        if op == "==":
            return a == b
        if op == "!=":
            return a != b
        if op == "<":
            return a < b
        if op == "<=":
            return a <= b
        if op == ">":
            return a > b
        if op == ">=":
            return a >= b
        raise LogicError(f"неизвестный оператор сравнения: {op}")

    def parse_arith_expr(self):
        left = self.parse_arith_term()
        while (tok := self.peek()) in (("OP", "+"), ("OP", "-")):
            op = self.consume()[1]
            right = self.parse_arith_term()
            if isinstance(left, bool) or isinstance(right, bool):
                raise LogicError("арифметика не применима к логическим значениям")
            left = left + right if op == "+" else left - right
        return left

    def parse_arith_term(self):
        left = self.parse_arith_unary()
        while (tok := self.peek()) in (("OP", "*"), ("OP", "/")):
            op = self.consume()[1]
            right = self.parse_arith_unary()
            if isinstance(left, bool) or isinstance(right, bool):
                raise LogicError("арифметика не применима к логическим значениям")
            if op == "*":
                left = left * right
            else:
                if right == 0:
                    raise LogicError("деление на ноль")
                left = left / right
        return left

    def parse_arith_unary(self):
        if self.peek() == ("OP", "+"):
            self.consume()
            v = self.parse_arith_unary()
            if isinstance(v, bool):
                raise LogicError("унарный '+' не применим к логическому значению")
            return +v
        if self.peek() == ("OP", "-"):
            self.consume()
            v = self.parse_arith_unary()
            if isinstance(v, bool):
                raise LogicError("унарный '-' не применим к логическому значению")
            return -v
        return self.parse_atom()

    def parse_atom(self):
        tok = self.peek()
        if tok is None:
            raise LogicError("неожиданный конец выражения")
        ttype, tval = tok

        if ttype == "BOOL":
            self.consume()
            return tval == "true"

        if ttype == "NUM":
            self.consume()
            if "." not in tval and "e" not in tval.lower():
                return int(tval)
            return float(tval)

        if ttype == "ID":
            self.consume()
            if tval == "pi":
                return self.env.get("pi", math.pi)
            if tval == "e":
                return self.env.get("e", math.e)
            if tval not in self.env:
                raise LogicError(f"неизвестная переменная: {tval}")
            return self.env[tval]

        if tok == ("OP", "("):
            self.consume()
            val = self.parse_or()
            if self.peek() != ("OP", ")"):
                raise LogicError("ожидалась закрывающая скобка ')'")
            self.consume()
            return val

        raise LogicError(f"неожиданный токен: {tval}")


def evaluate_logic(text: str) -> str:
    expr_part, env = _split_where(text)
    tokens = _tokenize_logic(expr_part)
    res = _LogicParser(tokens, env).parse()
    return "true" if res else "false"
