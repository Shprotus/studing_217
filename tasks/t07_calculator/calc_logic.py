import re


def tokenize_logic(expr: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    i = 0
    n = len(expr)
    while i < n:
        ch = expr[i]
        if ch.isspace():
            i += 1
            continue
        if expr[i:i + 2] in ("<=", ">=", "==", "!="):
            tokens.append(("CMP", expr[i:i + 2]))
            i += 2
        elif ch in ("<", ">"):
            tokens.append(("CMP", ch))
            i += 1
        elif ch == "(":
            tokens.append(("LPAREN", ch))
            i += 1
        elif ch == ")":
            tokens.append(("RPAREN", ch))
            i += 1
        elif ch == "-":
            tokens.append(("MINUS", ch))
            i += 1
        elif ch in "0123456789" or ch == ".":
            j = i
            while j < n and (expr[j] in "0123456789" or expr[j] == "."):
                j += 1
            tokens.append(("NUM", expr[i:j]))
            i = j
        elif ("A" <= ch <= "Z") or ("a" <= ch <= "z") or ch == "_":
            j = i
            while j < n and (
                ("A" <= expr[j] <= "Z")
                or ("a" <= expr[j] <= "z")
                or expr[j] in "0123456789_"
            ):
                j += 1
            word = expr[i:j]
            up = word.upper()
            if up == "AND":
                tokens.append(("AND", up))
            elif up == "OR":
                tokens.append(("OR", up))
            elif up == "NOT":
                tokens.append(("NOT", up))
            elif word.lower() == "true":
                tokens.append(("BOOL", "true"))
            elif word.lower() == "false":
                tokens.append(("BOOL", "false"))
            else:
                tokens.append(("IDENT", word))
            i = j
        else:
            raise ValueError(f"недопустимый символ в логическом выражении: {ch}")
    return tokens


class LogicParser:
    def __init__(self, tokens: list[tuple[str, str]], env: dict[str, bool | float]):
        self.tokens = tokens
        self.pos = 0
        self.env = env

    def _peek(self) -> tuple[str, str] | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _consume(self, kind: str | None = None) -> tuple[str, str]:
        tok = self._peek()
        if tok is None or (kind and tok[0] != kind):
            raise ValueError("ошибка синтаксиса логического выражения")
        self.pos += 1
        return tok

    def parse(self) -> bool:
        val = self._parse_or()
        if self._peek() is not None:
            raise ValueError("лишний токен в логическом выражении")
        return val

    def _parse_or(self) -> bool:
        v = self._parse_and()
        while self._peek() and self._peek()[0] == "OR":
            self._consume("OR")
            r = self._parse_and()
            v = v or r
        return v

    def _parse_and(self) -> bool:
        v = self._parse_not()
        while self._peek() and self._peek()[0] == "AND":
            self._consume("AND")
            r = self._parse_not()
            v = v and r
        return v

    def _parse_not(self) -> bool:
        if self._peek() and self._peek()[0] == "NOT":
            self._consume("NOT")
            return not self._parse_not()
        return self._parse_cmp()

    def _parse_cmp(self) -> bool:
        left = self._parse_atom()
        tok = self._peek()
        if tok and tok[0] == "CMP":
            op = self._consume("CMP")[1]
            right = self._parse_atom()
            if isinstance(left, bool) != isinstance(right, bool):
                raise ValueError("некорректное сравнение разных типов")
            if op == "==":
                return left == right
            if op == "!=":
                return left != right
            if isinstance(left, bool) or isinstance(right, bool):
                raise ValueError("некорректное сравнение булева значения")
            if op == "<":
                return left < right
            if op == "<=":
                return left <= right
            if op == ">":
                return left > right
            if op == ">=":
                return left >= right
        if isinstance(left, bool):
            return left
        raise ValueError("ожидалось булево выражение")

    def _parse_atom(self) -> bool | float:
        tok = self._peek()
        if tok is None:
            raise ValueError("ожидался операнд")
        kind, val = tok
        if kind == "MINUS":
            self._consume("MINUS")
            inner = self._parse_atom()
            if isinstance(inner, bool):
                raise ValueError("унарный минус неприменим к булеву значению")
            return -inner
        if kind == "BOOL":
            self._consume("BOOL")
            return val.lower() == "true"
        if kind == "NUM":
            self._consume("NUM")
            return float(val)
        if kind == "IDENT":
            self._consume("IDENT")
            if val not in self.env:
                raise ValueError(f"не задана переменная: {val}")
            return self.env[val]
        if kind == "LPAREN":
            self._consume("LPAREN")
            res = self._parse_or()
            self._consume("RPAREN")
            return res
        raise ValueError(f"неожиданный токен: {val}")


def is_logic_expression(expr: str) -> bool:
    if re.search(r"\b(?:AND|OR|NOT|true|false)\b", expr, re.IGNORECASE):
        return True
    if re.search(r"(?:==|!=|<=|>=|<|>)", expr):
        return True
    return False


def evaluate_logic(expr: str, env: dict[str, bool | float] | None = None) -> bool:
    tokens = tokenize_logic(expr)
    return LogicParser(tokens, env or {}).parse()
