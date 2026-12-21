"""Задача 7. Калькулятор в командной строке."""

import re
import sys

import calc_convert
import calc_logic
import calc_math
import calc_matrix

WHERE_RE = re.compile(r",\s*где\b", re.IGNORECASE)
NUMBER_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
VARIABLE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
LOGIC_WORD_RE = re.compile(r"(?<![A-Za-z0-9_])(AND|OR|NOT|TRUE|FALSE)(?![A-Za-z0-9_])", re.IGNORECASE)
LOGIC_OP_RE = re.compile(r"<=|>=|==|!=|<|>")

HELP_LINES = [
    "Команды:",
    "  <выражение> - вычислить выражение (можно указать значения после «где»)",
    "  convert <значение> <единица> to <единица> - конвертер величин",
    "  matrix <выражение> - сложение, вычитание, умножение, определитель, транспонирование",
    "  precision [N] - установить или показать точность (0-15 знаков)",
    "  history - показать историю вычислений",
    "  save <файл> - сохранить историю в файл",
    "  clear - очистить историю вычислений",
    "  help - показать эту справку",
    "  exit, quit - выйти из калькулятора",
]


class CalcError(Exception):
    pass


def precision_word(number):
    if number % 10 == 1 and number % 100 != 11:
        return "знак"
    if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        return "знака"
    return "знаков"


def parse_number_value(text):
    if not NUMBER_RE.match(text):
        raise CalcError(f"неверное число {text}")
    if any(ch in text for ch in ".eE"):
        value = float(text)
        if value != value or value in (float("inf"), float("-inf")):
            raise CalcError(f"неверное число {text}")
    else:
        value = int(text)
    return value


def split_where(text):
    """Делит строку на выражение и словарь переменных после «где»."""
    match = WHERE_RE.search(text)
    if not match:
        return text.strip(), {}
    expression = text[:match.start()].strip()
    values_text = text[match.end():].strip()
    if not expression:
        raise CalcError("не указано выражение перед «где»")
    if not values_text:
        raise CalcError("после «где» не указаны значения переменных")
    variables = {}
    for item in values_text.split(","):
        item = item.strip()
        if "=" not in item:
            raise CalcError("значения переменных задаются в виде имя=значение")
        name, value_text = item.split("=", 1)
        name = name.strip()
        value_text = value_text.strip()
        if not VARIABLE_RE.match(name):
            raise CalcError(f"неверное имя переменной {name!r}")
        if not value_text:
            raise CalcError(f"не указано значение переменной {name}")
        lowered = value_text.lower()
        if lowered in ("true", "false"):
            value = lowered == "true"
        else:
            value = parse_number_value(value_text)
        if name in variables:
            raise CalcError(f"переменная {name} указана несколько раз")
        variables[name] = value
    return expression, variables


class Calculator:
    def __init__(self):
        self.precision = 10
        self.history = []

    def format_number(self, value, plain=False):
        return calc_math.format_number(value, self.precision, plain)

    def format_matrix(self, rows, single_line=False):
        row_strings = []
        for row in rows:
            row_strings.append("[" + ", ".join(self.format_number(v, True) for v in row) + "]")
        if single_line:
            return "[" + ", ".join(row_strings) + "]"
        return "[" + ",\n   ".join(row_strings) + "]"

    def add_history(self, expression, result):
        self.history.append((expression, result))

    def history_lines(self):
        lines = []
        for index, (expression, result) in enumerate(self.history, 1):
            if result is None:
                lines.append(f"  {index}. {expression} → ОШИБКА")
            else:
                lines.append(f"  {index}. {expression} = {result}")
        return lines

    def process(self, raw_line):
        line = raw_line.strip()
        if not line:
            return [], False
        first_word = line.split(None, 1)[0]
        command = first_word.lower()
        rest = line[len(first_word):].strip()

        if command == "precision":
            return self.cmd_precision(line)
        if command == "history":
            if rest:
                return ["ОШИБКА: команда history не принимает аргументов"], True
            if not self.history:
                return ["История пуста"], False
            return self.history_lines(), False
        if command == "help":
            if rest:
                return ["ОШИБКА: команда help не принимает аргументов"], True
            return list(HELP_LINES), False
        if command == "save":
            return self.cmd_save(rest)
        if command == "clear":
            if rest:
                return ["ОШИБКА: команда clear не принимает аргументов"], True
            self.history = []
            return ["История очищена"], False
        if command == "convert":
            return self.calculate(line, lambda: self.run_convert(rest))
        if command == "matrix":
            return self.calculate(line, lambda: self.run_matrix(rest))
        return self.calculate(line, lambda: self.run_expression(line))

    def cmd_precision(self, line):
        tokens = line.split()
        if len(tokens) == 1:
            return [f"Текущая точность: {self.precision} {precision_word(self.precision)} после запятой"], False
        if len(tokens) != 2 or not (tokens[1].isascii() and tokens[1].isdigit()):
            return ["ОШИБКА: точность задаётся целым числом от 0 до 15"], True
        value = int(tokens[1])
        if value < 0 or value > 15:
            return ["ОШИБКА: точность должна быть от 0 до 15"], True
        self.precision = value
        return [f"Точность установлена: {value} {precision_word(value)} после запятой"], False

    def cmd_save(self, path):
        if not path:
            return ["ОШИБКА: команда save требует имя файла"], True
        lines = []
        for index, (expression, result) in enumerate(self.history, 1):
            if result is None:
                lines.append(f"{index}. {expression} → ОШИБКА")
            else:
                lines.append(f"{index}. {expression} = {result}")
        try:
            with open(path, "w", encoding="utf-8") as file:
                if lines:
                    file.write("\n".join(lines) + "\n")
        except OSError as error:
            return [f"ОШИБКА: не удалось сохранить историю в {path}: {error}"], True
        return [f"История сохранена: {path}"], False

    def run_convert(self, rest):
        result = calc_convert.convert(rest)
        return result, result

    def run_matrix(self, rest):
        kind, payload = calc_matrix.evaluate(rest)
        if kind == "scalar":
            value = payload
            return self.format_number(value, True), self.format_number(value, True)
        single = self.format_matrix(payload, single_line=True)
        multi = self.format_matrix(payload, single_line=False)
        return multi, single

    def run_expression(self, line):
        expression, variables = split_where(line)
        if not expression:
            raise CalcError("пустое выражение")
        is_logic = bool(LOGIC_WORD_RE.search(expression) or LOGIC_OP_RE.search(expression))
        if is_logic:
            result = calc_logic.evaluate(expression, variables)
            text = "true" if result else "false"
            return text, text
        for name, value in variables.items():
            if isinstance(value, bool):
                raise calc_math.MathError(f"переменная {name} должна быть числом")
        result = calc_math.evaluate(expression, variables)
        if isinstance(result, bool):
            text = "true" if result else "false"
        else:
            text = self.format_number(result)
        return text, text

    def calculate(self, line, action):
        try:
            answer, history_answer = action()
        except (CalcError, calc_math.MathError, calc_logic.LogicError,
                calc_matrix.MatrixError, calc_convert.ConvertError) as error:
            self.add_history(line, None)
            return [f"ОШИБКА: {error}"], True
        except (ValueError, OverflowError, ZeroDivisionError) as error:
            self.add_history(line, None)
            return [f"ОШИБКА: {error}"], True
        self.add_history(line, history_answer)
        lines = answer.split("\n")
        lines[0] = "= " + lines[0]
        return lines, False


def main():
    calculator = Calculator()
    args = sys.argv[1:]
    if args:
        line = " ".join(args)
        lines, failed = calculator.process(line)
        if lines:
            sys.stdout.write("\n".join(lines) + "\n")
        return 1 if failed else 0

    output = []
    for raw in sys.stdin:
        stripped = raw.strip()
        if stripped.lower() in ("exit", "quit"):
            break
        if not stripped:
            continue
        lines, _ = calculator.process(raw)
        output.extend(lines)
    if output:
        sys.stdout.write("\n".join(output) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
