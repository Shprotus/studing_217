import re
import sys

import calc_convert
import calc_logic
import calc_math
import calc_matrix

DEFAULT_PRECISION = 10
WHERE_RE = re.compile(r",\s*где\s+(.+)$", re.IGNORECASE)
PREC_RE = re.compile(r"^precision\s+(-?\d+)$", re.IGNORECASE)
SAVE_RE = re.compile(r"^save\s+(.+)$", re.IGNORECASE)


def format_precision_msg(p: int) -> str:
    if p == 1:
        word = "знак"
    elif p in (2, 3, 4):
        word = "знака"
    else:
        word = "знаков"
    return f"Точность установлена: {p} {word} после запятой"


def split_where(line: str) -> tuple[str, dict[str, float | bool]]:
    m = WHERE_RE.search(line)
    if not m:
        return line.strip(), {}
    expr = line[: m.start()].strip()
    raw_vars = m.group(1).strip()
    env: dict[str, float | bool] = {}
    for part in re.split(r",\s*", raw_vars):
        if "=" not in part:
            raise ValueError(f"некорректное задание переменной: {part}")
        k, v = part.split("=", 1)
        name = k.strip()
        val_s = v.strip()
        low = val_s.lower()
        if low == "true":
            env[name] = True
        elif low == "false":
            env[name] = False
        else:
            env[name] = float(val_s)
    return expr, env


def _append_history(state: dict, entry: str) -> None:
    idx = len(state["history"]) + 1
    state["history"].append(f"{idx}. {entry}")


def process_line(line: str, state: dict) -> tuple[str | None, bool]:
    stripped = line.strip()
    if not stripped:
        return None, False

    low = stripped.lower()
    if low in ("exit", "quit"):
        return "__EXIT__", False

    if low == "help":
        return (
            "Команды:\n"
            "  <выражение> [, где x=5]  - вычисление математического выражения\n"
            "  <логическое выражение>     - логические операции (AND, OR, NOT, сравнения)\n"
            "  convert <v> <u1> to <u2>   - конвертер величин\n"
            "  matrix <операция>          - матричный калькулятор\n"
            "  precision [0..15]          - установка/просмотр точности\n"
            "  history                    - история вычислений\n"
            "  save <ФАЙЛ>                - сохранение истории в файл\n"
            "  help                       - справка\n"
            "  exit / quit                - выход"
        ), False

    if low == "precision":
        return f"Текущая точность: {state['precision']} знаков после запятой", False

    m_prec = PREC_RE.match(low)
    if m_prec:
        p = int(m_prec.group(1))
        if not (0 <= p <= 15):
            return "ОШИБКА: точность должна быть в диапазоне от 0 до 15", False
        state["precision"] = p
        return format_precision_msg(p), False

    if low == "history":
        if not state["history"]:
            return "История пуста", False
        return "\n".join(f"  {entry}" for entry in state["history"]), False

    m_save = SAVE_RE.match(stripped)
    if m_save:
        path = m_save.group(1).strip()
        try:
            with open(path, "w", encoding="utf-8") as f:
                for entry in state["history"]:
                    f.write(entry + "\n")
            return f"История сохранена: {path}", False
        except OSError as exc:
            return f"ОШИБКА: не удалось сохранить историю: {exc}", False

    try:
        if low.startswith("convert "):
            out = calc_convert.convert_value(stripped)
            _append_history(state, f"{stripped} {out}")
            return out, True

        if low.startswith("matrix "):
            out = calc_matrix.evaluate_matrix(stripped, precision=state["precision"])
            body = out.removeprefix("= ").strip()
            if body.startswith("[["):
                compact = re.sub(r"\s+", " ", body.replace("\n", " "))
                compact = re.sub(r",\s*,", ",", compact)
            else:
                compact = re.sub(r"\s+", " ", body)
            _append_history(state, f"{stripped} = {compact}")
            return out, True

        expr, env = split_where(stripped)
        if calc_logic.is_logic_expression(expr):
            val = calc_logic.evaluate_logic(expr, env)
            out = "= true" if val else "= false"
            _append_history(state, f"{stripped} {out}")
            return out, True

        num_env = {k: float(v) for k, v in env.items() if not isinstance(v, bool)}
        parser = calc_math.ExprParser(calc_math.tokenize_expr(expr), num_env)
        if not parser.tokens:
            raise ValueError("пустое выражение")
        val = parser.parse()
        fmt = calc_math.format_number(
            val,
            precision=state["precision"],
            exact_int=not parser.used_float_op,
        )
        out = f"= {fmt}"
        _append_history(state, f"{stripped} {out}")
        return out, True

    except ZeroDivisionError:
        err = "ОШИБКА: деление на ноль"
        _append_history(state, f"{stripped} → ОШИБКА")
        return err, True
    except Exception as exc:
        err = f"ОШИБКА: {exc}"
        _append_history(state, f"{stripped} → ОШИБКА")
        return err, True


def run_single_mode(args: list[str]) -> int:
    state = {"precision": DEFAULT_PRECISION, "history": []}
    line = " ".join(args)
    out, _ = process_line(line, state)
    if out is not None and out != "__EXIT__":
        print(out)
    return 1 if (out and out.startswith("ОШИБКА:")) else 0


def run_stdin_mode() -> int:
    state = {"precision": DEFAULT_PRECISION, "history": []}
    for raw in sys.stdin:
        out, _ = process_line(raw, state)
        if out == "__EXIT__":
            break
        if out is not None:
            print(out)
    return 0


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        return run_single_mode(argv[1:])
    return run_stdin_mode()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
