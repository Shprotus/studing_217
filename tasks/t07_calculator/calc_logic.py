import re

TOKEN = re.compile(
    r"\s*(?:(?P<number>(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)"
    r"|(?P<name>[^\W\d]\w*)"
    r"|(?P<op><=|>=|==|!=|[<>()\-]))"
)
INTEGER = re.compile(r"[0-9]+")
COMPARE = ("<", "<=", ">", ">=", "==", "!=")


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def tokenize(text):
    tokens = []
    pos = 0
    while pos < len(text):
        match = TOKEN.match(text, pos)
        if match is None:
            if text[pos:].strip() == "":
                break
            raise ValueError(f"недопустимый символ «{text[pos:].strip()[0]}»")
        kind = match.lastgroup
        tokens.append((kind, match.group(kind)))
        pos = match.end()
    return tokens


class Parser:
    def __init__(self, text, variables):
        self.tokens = tokenize(text)
        self.pos = 0
        self.variables = variables

    def peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return ("end", "")

    def take(self):
        token = self.peek()
        self.pos += 1
        return token

    def is_word(self, word):
        kind, text = self.peek()
        return kind == "name" and text.lower() == word

    def is_op(self, *names):
        kind, text = self.peek()
        return kind == "op" and text in names

    def run(self):
        if not self.tokens:
            raise ValueError("пустое выражение")
        value = self.or_part()
        if self.pos != len(self.tokens):
            raise ValueError(f"неожиданный элемент «{self.peek()[1]}»")
        if not isinstance(value, bool):
            raise ValueError("результат не логический: нужно true или false")
        return value

    def need_bool(self, value):
        if not isinstance(value, bool):
            raise ValueError("AND, OR и NOT применяются только к true и false")
        return value

    def or_part(self):
        value = self.and_part()
        while self.is_word("or"):
            self.take()
            right = self.and_part()
            value = self.need_bool(value) or self.need_bool(right)
        return value

    def and_part(self):
        value = self.not_part()
        while self.is_word("and"):
            self.take()
            right = self.not_part()
            value = self.need_bool(value) and self.need_bool(right)
        return value

    def not_part(self):
        if self.is_word("not"):
            self.take()
            return not self.need_bool(self.not_part())
        return self.comparison()

    def comparison(self):
        left = self.operand()
        if self.is_op(*COMPARE):
            op = self.take()[1]
            right = self.operand()
            return compare(left, op, right)
        return left

    def operand(self):
        kind, text = self.take()
        if kind == "op" and text == "-":
            value = self.operand()
            if not is_number(value):
                raise ValueError("минус применяется только к числам")
            return -value
        if kind == "op" and text == "(":
            value = self.or_part()
            if not self.is_op(")"):
                raise ValueError("не хватает закрывающей скобки")
            self.take()
            return value
        if kind == "number":
            if INTEGER.fullmatch(text):
                return int(text)
            return float(text)
        if kind == "name":
            word = text.lower()
            if word == "true":
                return True
            if word == "false":
                return False
            if word in ("and", "or", "not"):
                raise ValueError(f"неожиданное слово «{text}»")
            if text not in self.variables:
                raise ValueError(f"неизвестная переменная «{text}»")
            return self.variables[text]
        if kind == "end":
            raise ValueError("выражение оборвано")
        raise ValueError(f"неожиданный элемент «{text}»")


def compare(left, op, right):
    both_numbers = is_number(left) and is_number(right)
    both_bools = isinstance(left, bool) and isinstance(right, bool)
    if both_bools and op in ("==", "!="):
        return (left == right) == (op == "==")
    if not both_numbers:
        raise ValueError("сравнивать можно числа с числами, а true/false - только через == и !=")
    if op == "<":
        return left < right
    if op == "<=":
        return left <= right
    if op == ">":
        return left > right
    if op == ">=":
        return left >= right
    if op == "==":
        return left == right
    return left != right


def calculate(text, variables=None):
    try:
        return Parser(text, variables or {}).run()
    except RecursionError:
        raise ValueError("выражение слишком вложенное")
