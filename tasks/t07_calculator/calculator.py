import os
import re
import sys

from calc_convert import ConvertErr, convert_line
from calc_logic import LogicErr, eval_logic, is_logic_expr
from calc_math import MathCalcError, evaluate_expression, format_number
from calc_matrix import MatrixErr, eval_matrix


def _plural_signs(count: int) -> str:
    if 11 <= count % 100 <= 19:
        return f"{count} знаков"
    if count % 10 == 1:
        return f"{count} знак"
    if 2 <= count % 10 <= 4:
        return f"{count} знака"
    return f"{count} знаков"


def _split_where(line: str):
    """Разделяет выражение и блок 'где x=1, y=2'."""
    parts = re.split(r"(?:,\s*|\s+)где\b", line, flags=re.I)
    if len(parts) == 1:
        return line, {}, {}
    if len(parts) > 2:
        raise ValueError("лишнее слово 'где'")

    main_part = parts[0].strip()
    assign_part = parts[1].strip()
    if not assign_part:
        raise ValueError("не указаны значения после 'где'")

    math_env = {}
    logic_env = {}
    for item in assign_part.split(","):
        s = item.strip()
        if "=" not in s:
            raise ValueError(f"некорректное присваивание '{s}'")
        name, value_text = [x.strip() for x in s.split("=", 1)]
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name):
            raise ValueError(f"некорректное имя переменной '{name}'")

        if value_text.lower() in ("true", "false"):
            logic_env[name] = value_text.lower() == "true"
        else:
            value = evaluate_expression(value_text, math_env)
            math_env[name] = value
            logic_env[name] = value

    return main_part, math_env, logic_env


class CalculatorSession:
    def __init__(self):
        self.precision = 10
        self.history: list[str] = []

    def handle(self, raw_line: str) -> tuple[list[str], bool]:
        line = raw_line.strip()
        low = line.lower()

        if low == "help":
            return [
                "Команды:",
                "  <выражение> [где x=1, y=2] — вычислить выражение",
                "  convert <число> <ед1> to <ед2> — конвертер величин",
                "  matrix <операция> — операции с матрицами (+, -, *, det, transpose)",
                "  precision [0..15] — показать или задать точность",
                "  history — показать историю вычислений",
                "  save <файл> — сохранить историю в файл",
                "  help — эта справка",
                "  exit / quit — выход",
            ], False

        if low == "precision" or low.startswith("precision "):
            rest = line[9:].strip()
            if not rest:
                return [
                    f"Текущая точность: {_plural_signs(self.precision)} после запятой"
                ], False
            if not re.match(r"^\d+$", rest) or not (0 <= int(rest) <= 15):
                return ["ОШИБКА: точность должна быть целым числом от 0 до 15"], True
            self.precision = int(rest)
            return [
                f"Точность установлена: {_plural_signs(self.precision)} после запятой"
            ], False

        if low == "history":
            if not self.history:
                return ["История пуста"], False
            return [
                f"  {i}. {item}"
                for i, item in enumerate(self.history, 1)
            ], False

        if low == "save" or low.startswith("save "):
            path = line[4:].strip()
            if not path:
                return ["ОШИБКА: не указано имя файла"], True
            try:
                with open(path, "w", encoding="utf-8") as f:
                    for i, item in enumerate(self.history, 1):
                        f.write(f"{i}. {item}\n")
            except OSError:
                return [f"ОШИБКА: не удалось сохранить файл '{path}'"], True
            return [f"История сохранена: {path}"], False

        try:
            if low == "convert" or low.startswith("convert "):
                answer = convert_line(line)
                self.history.append(f"{line} = {answer}")
                return [f"= {answer}"], False

            if low == "matrix" or low.startswith("matrix "):
                rows_out = eval_matrix(line[6:].strip(), self.precision)
                single_line = " ".join(r.strip() for r in rows_out)
                self.history.append(f"{line} = {single_line}")
                out = [f"= {rows_out[0]}"] + [f"  {r}" for r in rows_out[1:]]
                return out, False

            expr_part, math_env, logic_env = _split_where(line)
            if is_logic_expr(expr_part):
                b_res = eval_logic(expr_part, logic_env)
                answer = "true" if b_res else "false"
                self.history.append(f"{line} = {answer}")
                return [f"= {answer}"], False

            value = evaluate_expression(expr_part, math_env)
            answer = format_number(value, self.precision)
            self.history.append(f"{line} = {answer}")
            return [f"= {answer}"], False

        except (MathCalcError, ConvertErr, MatrixErr, LogicErr, ValueError) as exc:
            message = f"ОШИБКА: {exc}"
            self.history.append(f"{line} → ОШИБКА")
            return [message], True


def main() -> int:
    session = CalculatorSession()

    if len(sys.argv) > 1:
        expression = " ".join(sys.argv[1:])
        if not expression.strip():
            print("ОШИБКА: пустое выражение")
            return 1
        output_lines, is_error = session.handle(expression)
        for text in output_lines:
            print(text)
        return 1 if is_error else 0

    for raw in sys.stdin:
        s = raw.strip()
        if not s:
            continue
        if s.lower() in ("exit", "quit"):
            break
        output_lines, _ = session.handle(s)
        for text in output_lines:
            print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
# hotfix 1.0.1