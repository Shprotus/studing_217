import re
import sys

import calc_convert
import calc_logic
import calc_math
import calc_matrix

LOGIC_WORDS = re.compile(r"\b(and|or|not|true|false)\b|<|>|==|!=", re.IGNORECASE)
WHERE = re.compile(r",\s*где(?=\s)", re.IGNORECASE)
NAME = re.compile(r"[^\W\d]\w*")
DIGITS = re.compile(r"[0-9]+")

HELP = [
    "Команды:",
    "  2 + 2 * 2                  - выражение (+ - * / ^, скобки, sqrt ln log abs sin cos tan exp, pi, e)",
    "  x * 2, где x=5             - выражение со значениями переменных",
    "  true AND x > 5, где x=7    - логическое выражение (AND OR NOT, сравнения)",
    "  convert 5 km to miles      - конвертер величин",
    "  matrix A + B               - матрицы: + - * число, det A, transpose A",
    "  precision [N]              - показать или задать точность (0-15 знаков)",
    "  history                    - история вычислений",
    "  save ФАЙЛ                  - сохранить историю в файл",
    "  help                       - эта справка",
    "  exit / quit                - выход",
]


def places_word(n):
    if n % 10 == 1 and n % 100 != 11:
        return "знак"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return "знака"
    return "знаков"


def read_variables(text, logic):
    variables = {}
    if text is None:
        return variables
    for item in text.split(","):
        name, sep, value = item.partition("=")
        name = name.strip()
        value = value.strip()
        if not sep or not NAME.fullmatch(name) or not value:
            raise ValueError(f"неверное значение переменной «{item.strip()}», нужно имя=значение")
        if name in variables:
            raise ValueError(f"переменная {name} задана дважды")
        if logic and value.lower() in ("true", "false"):
            variables[name] = value.lower() == "true"
        else:
            variables[name] = calc_math.parse_number(value)
    return variables


class Session:
    def __init__(self):
        self.precision = 10
        self.history = []

    def expression(self, line):
        parts = WHERE.split(line, maxsplit=1)
        logic = LOGIC_WORDS.search(parts[0]) is not None
        variables = read_variables(parts[1] if len(parts) > 1 else None, logic)
        if logic:
            shown = "true" if calc_logic.calculate(parts[0], variables) else "false"
        else:
            shown = calc_math.format_number(calc_math.calculate(parts[0], variables), self.precision)
        return f"= {shown}", shown

    def convert(self, rest):
        number, unit = calc_convert.convert(rest)
        return f"= {number} {unit}", f"{number} {unit}"

    def matrix(self, rest):
        result = calc_matrix.calculate(rest)
        if not isinstance(result, list):
            shown = calc_math.format_number(result, self.precision)
            return f"= {shown}", shown
        rows = ["[" + ", ".join(calc_math.format_number(x, self.precision, True) for x in row) + "]"
                for row in result]
        return "= [" + ",\n   ".join(rows) + "]", "[" + ", ".join(rows) + "]"

    def set_precision(self, rest):
        words = rest.split()
        if not words:
            return f"Текущая точность: {self.precision} {places_word(self.precision)} после запятой"
        if len(words) > 1 or not DIGITS.fullmatch(words[0]) or int(words[0]) > 15:
            raise ValueError("точность - целое число от 0 до 15")
        self.precision = int(words[0])
        return f"Точность установлена: {self.precision} {places_word(self.precision)} после запятой"

    def save(self, rest):
        if not rest:
            raise ValueError("формат команды: save ФАЙЛ")
        try:
            with open(rest, "w", encoding="utf-8") as file:
                for number, item in enumerate(self.history, 1):
                    file.write(f"{number}. {item}\n")
        except OSError as error:
            raise ValueError(f"не удалось сохранить файл {rest}: {error.strerror or error}")
        return f"История сохранена: {rest}"

    def show_history(self):
        if not self.history:
            return "История пуста"
        return "\n".join(f"  {number}. {item}" for number, item in enumerate(self.history, 1))

    def answer(self, line):
        words = line.split(None, 1)
        command = words[0].lower()
        rest = words[1].strip() if len(words) > 1 else ""
        if command == "help" and not rest:
            return "\n".join(HELP)
        if command == "history" and not rest:
            return self.show_history()
        try:
            if command == "precision":
                return self.set_precision(rest)
            if command == "save":
                return self.save(rest)
        except ValueError as error:
            return f"ОШИБКА: {error}"
        try:
            if command == "convert":
                shown, short = self.convert(rest)
            elif command == "matrix":
                shown, short = self.matrix(rest)
            else:
                shown, short = self.expression(line)
        except (ValueError, OverflowError, ZeroDivisionError) as error:
            self.history.append(f"{line} → ОШИБКА")
            return f"ОШИБКА: {error}"
        self.history.append(f"{line} = {short}")
        return shown


def write(text):
    sys.stdout.buffer.write(text.encode("utf-8"))


def main():
    session = Session()
    if len(sys.argv) > 1:
        line = " ".join(sys.argv[1:]).strip()
        if not line or line.lower() in ("exit", "quit"):
            return 0
        result = session.answer(line)
        write(result + "\n")
        sys.stdout.buffer.flush()
        return 1 if result.startswith("ОШИБКА") else 0
    interactive = sys.stdin.isatty()
    for raw in sys.stdin.buffer:
        line = raw.decode("utf-8", "replace").strip()
        if not line:
            continue
        if line.lower() in ("exit", "quit"):
            break
        write(session.answer(line) + "\n")
        if interactive:
            sys.stdout.buffer.flush()
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
