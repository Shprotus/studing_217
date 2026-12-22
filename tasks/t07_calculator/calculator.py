import re
import sys

from calc_convert import ConvertError, evaluate_convert
from calc_logic import LogicError, evaluate_logic, has_logic_markers
from calc_math import MathError, evaluate_math
from calc_matrix import MatrixError, evaluate_matrix


def precision_word(n: int) -> str:
    n_abs = abs(n) % 100
    if 11 <= n_abs <= 19:
        return "знаков"
    rem = n_abs % 10
    if rem == 1:
        return "знак"
    if 2 <= rem <= 4:
        return "знака"
    return "знаков"


class CalculatorApp:
    def __init__(self):
        self.precision: int = 10
        self.history: list[str] = []

    def format_help(self) -> str:
        return (
            "Команды:\n"
            "  <выражение>                - вычислить математическое выражение (поддерживается «где x=1, y=2»)\n"
            "  <логическое выражение>     - вычислить логическое выражение (AND, OR, NOT, сравнения)\n"
            "  convert <число> <из> to <в> - конвертировать единицы измерения (длина, масса, время, температура)\n"
            "  matrix <выражение>         - операции над матрицами (+, -, *, det, transpose / t)\n"
            "  precision [N]              - показать или установить точность (0–15 знаков после запятой)\n"
            "  history                    - показать историю вычислений за текущую сессию\n"
            "  save <ФАЙЛ>                - сохранить историю вычислений в файл\n"
            "  help                       - показать эту справку\n"
            "  exit / quit                - выйти из программы"
        )

    def handle_precision(self, parts: list[str]) -> str:
        if len(parts) == 1:
            return f"Текущая точность: {self.precision} {precision_word(self.precision)} после запятой"
        if len(parts) != 2:
            return "ОШИБКА: команда precision принимает один целый аргумент от 0 до 15"
        raw_n = parts[1]
        if not re.match(r"^[+-]?\d+$", raw_n):
            return "ОШИБКА: точность должна быть целым числом от 0 до 15"
        n = int(raw_n)
        if not (0 <= n <= 15):
            return "ОШИБКА: точность должна быть в диапазоне от 0 до 15"
        self.precision = n
        return f"Точность установлена: {self.precision} {precision_word(self.precision)} после запятой"

    def handle_history(self, parts: list[str]) -> str:
        if len(parts) != 1:
            return "ОШИБКА: команда history не принимает аргументов"
        if not self.history:
            return "История пуста"
        return "\n".join(
            f"  {idx}. {entry}" for idx, entry in enumerate(self.history, start=1)
        )

    def handle_save(self, raw_line: str) -> str:
        m = re.match(r"^\s*save\s+(.*)$", raw_line, re.IGNORECASE)
        filepath = m.group(1).strip() if m else ""
        if not filepath:
            return "ОШИБКА: не указано имя файла для сохранения"
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                for idx, entry in enumerate(self.history, start=1):
                    f.write(f"{idx}. {entry}\n")
        except OSError as e:
            return f"ОШИБКА: не удалось сохранить историю в файл {filepath}: {e}"
        return f"История сохранена: {filepath}"

    def process_line(self, raw_line: str) -> tuple[bool, str]:
        """Возвращает (is_error, output_text)."""
        line = raw_line.strip()
        parts = line.split()
        cmd_lower = parts[0].lower()

        if cmd_lower == "help":
            if len(parts) != 1:
                return True, "ОШИБКА: команда help не принимает аргументов"
            return False, self.format_help()

        if cmd_lower == "precision":
            res = self.handle_precision(parts)
            return res.startswith("ОШИБКА:"), res

        if cmd_lower == "history":
            res = self.handle_history(parts)
            return res.startswith("ОШИБКА:"), res

        if cmd_lower == "save":
            res = self.handle_save(line)
            return res.startswith("ОШИБКА:"), res

        # Вычисления (попадают в историю)
        if cmd_lower == "convert":
            try:
                ans = evaluate_convert(line)
                out = f"= {ans}"
                self.history.append(f"{line} = {ans}")
                return False, out
            except ConvertError as e:
                err = f"ОШИБКА: {e}"
                self.history.append(f"{line} → ОШИБКА")
                return True, err

        if cmd_lower == "matrix":
            try:
                ans = evaluate_matrix(line, precision=self.precision)
                out = f"= {ans}"
                ans_one_line = re.sub(r"\s*\n\s*", " ", ans)
                self.history.append(f"{line} = {ans_one_line}")
                return False, out
            except MatrixError as e:
                err = f"ОШИБКА: {e}"
                self.history.append(f"{line} → ОШИБКА")
                return True, err

        if has_logic_markers(line):
            try:
                ans = evaluate_logic(line)
                out = f"= {ans}"
                self.history.append(f"{line} = {ans}")
                return False, out
            except LogicError as e:
                err = f"ОШИБКА: {e}"
                self.history.append(f"{line} → ОШИБКА")
                return True, err

        # Математическое выражение
        try:
            ans = evaluate_math(line, precision=self.precision)
            out = f"= {ans}"
            self.history.append(f"{line} = {ans}")
            return False, out
        except MathError as e:
            err = f"ОШИБКА: {e}"
            self.history.append(f"{line} → ОШИБКА")
            return True, err


def main() -> None:
    app = CalculatorApp()

    # Режим одиночного вычисления через аргументы командной строки
    if len(sys.argv) > 1:
        expr = " ".join(sys.argv[1:]).strip()
        if not expr:
            sys.exit(0)
        if expr.lower() in ("exit", "quit"):
            sys.exit(0)
        is_err, output = app.process_line(expr)
        print(output)
        sys.exit(1 if is_err else 0)

    # Интерактивный режим через stdin
    for raw_line in sys.stdin:
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.lower() in ("exit", "quit"):
            break
        _, output = app.process_line(stripped)
        print(output)


if __name__ == "__main__":
    main()
