import heapq
import json
import os
import re
import sys
from collections import deque
from datetime import date

LINE_RE = re.compile(
    r'^\s*задача\s+([^\s,]+)\s*:\s*"([^"]*)"\s*-\s*зависит\s+от\s*:\s*(.*?)\s*$',
    re.IGNORECASE,
)


def parse_file_content(text: str) -> tuple[dict[str, str], dict[str, set[str]]] | str:
    titles: dict[str, str] = {}
    deps: dict[str, set[str]] = {}
    order_seen: list[str] = []

    for line_no, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = LINE_RE.match(stripped)
        if not m:
            return f"Ошибка: строка {line_no}: некорректный формат"
        name, title, raw_deps = m.group(1), m.group(2), m.group(3).strip()
        if name in titles:
            return f"Ошибка: дублирующаяся задача {name}"
        titles[name] = title
        order_seen.append(name)
        if not raw_deps or raw_deps == "-":
            deps[name] = set()
        else:
            parsed_d: set[str] = set()
            for part in raw_deps.split(","):
                d_name = part.strip()
                if not d_name or " " in d_name or "\t" in d_name:
                    return f"Ошибка: строка {line_no}: некорректное имя зависимости"
                parsed_d.add(d_name)
            deps[name] = parsed_d

    for name in order_seen:
        for d in deps[name]:
            if d not in titles:
                return f"Ошибка: неизвестная зависимость '{d}' для задачи '{name}'"

    return titles, deps


def find_cycle(nodes: list[str], deps: dict[str, set[str]]) -> list[str] | None:
    state: dict[str, int] = {u: 0 for u in nodes}
    parent: dict[str, str] = {}

    for start in nodes:
        if state[start] != 0:
            continue
        state[start] = 1
        stack: list[tuple[str, list[str], int]] = [(start, sorted(deps[start]), 0)]
        while stack:
            u, neighbors, idx = stack[-1]
            if idx < len(neighbors):
                stack[-1] = (u, neighbors, idx + 1)
                v = neighbors[idx]
                if v == u:
                    return [u, u]
                st = state[v]
                if st == 1:
                    cycle = [v, u]
                    cur = u
                    while cur != v and cur in parent:
                        cur = parent[cur]
                        cycle.append(cur)
                    cycle.reverse()
                    return cycle
                if st == 0:
                    parent[v] = u
                    state[v] = 1
                    stack.append((v, sorted(deps[v]), 0))
            else:
                state[u] = 2
                stack.pop()
    return None
def compute_plan(
    nodes: list[str],
    deps: dict[str, set[str]],
    statuses: dict[str, str] | None = None,
) -> tuple[list[str], list[str], list[list[str]]] | list[str]:
    cycle = find_cycle(sorted(nodes), deps)
    if cycle is not None:
        return cycle

    if not nodes:
        return [], [], []

    rev_adj: dict[str, list[str]] = {u: [] for u in nodes}
    in_deg: dict[str, int] = {u: len(deps[u]) for u in nodes}
    for u in nodes:
        for d in deps[u]:
            rev_adj[d].append(u)

    heap = [u for u in nodes if in_deg[u] == 0]
    heapq.heapify(heap)

    topo_order: list[str] = []
    stage_num: dict[str, int] = {u: 1 for u in nodes}

    while heap:
        u = heapq.heappop(heap)
        topo_order.append(u)
        cur_stage = stage_num[u]
        for nxt in rev_adj[u]:
            if cur_stage + 1 > stage_num[nxt]:
                stage_num[nxt] = cur_stage + 1
            in_deg[nxt] -= 1
            if in_deg[nxt] == 0:
                heapq.heappush(heap, nxt)

    if statuses is None:
        ready = sorted(u for u in nodes if len(deps[u]) == 0)
    else:
        ready = sorted(
            u
            for u in nodes
            if statuses.get(u, "waiting") == "waiting"
            and all(statuses.get(d, "waiting") == "done" for d in deps[u])
        )

    max_stage = max(stage_num.values())
    stages: list[list[str]] = [[] for _ in range(max_stage)]
    for u in sorted(nodes):
        stages[stage_num[u] - 1].append(u)

    return ready, topo_order, stages


def format_task_label(name: str, title: str) -> str:
    if title:
        return f'{name}: "{title}"'
    return name


def format_full_plan(
    titles: dict[str, str],
    ready: list[str],
    topo_order: list[str],
    stages: list[list[str]],
) -> str:
    lines: list[str] = [
        "Проверка зависимостей: циклов не обнаружено.",
        "",
        "Задачи, готовые к выполнению прямо сейчас:",
    ]
    if not ready:
        lines.append("  нет")
    else:
        for u in ready:
            lines.append(f"  ✓ {format_task_label(u, titles.get(u, ''))}")

    lines.append("")
    lines.append("Порядок выполнения всех задач (топологическая сортировка):")
    if not topo_order:
        lines.append("  нет задач")
    else:
        for idx, u in enumerate(topo_order, start=1):
            lines.append(f"  {idx}. {format_task_label(u, titles.get(u, ''))}")

    lines.append("")
    lines.append("Параллельные потоки (что можно делать одновременно):")
    if not stages:
        lines.append("  нет задач")
    else:
        for idx, group in enumerate(stages, start=1):
            lines.append(f"  Этап {idx}: [{', '.join(group)}]")

    return "\n".join(lines)


def run_file_mode(filepath: str) -> int:
    try:
        with open(filepath, encoding="utf-8-sig") as f:
            content = f.read()
    except OSError as exc:
        print(f"Ошибка: не удалось открыть файл '{filepath}': {exc}", file=sys.stderr)
        return 1

    parsed = parse_file_content(content)
    if isinstance(parsed, str):
        print(parsed, file=sys.stderr)
        return 1

    titles, deps = parsed
    res = compute_plan(list(titles.keys()), deps)
    if isinstance(res, list):
        print("ОШИБКА: обнаружена циклическая зависимость!")
        print(f"Цепочка: {' \u2192 '.join(res)}")
        print("Невозможно определить порядок выполнения.")
        return 1

    ready, topo_order, stages = res
    print(format_full_plan(titles, ready, topo_order, stages))
    return 0
def is_valid_date(raw: str) -> bool:
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", raw):
        return False
    try:
        date.fromisoformat(raw)
        return True
    except ValueError:
        return False


def compute_blocked(
    nodes: list[str],
    deps: dict[str, set[str]],
    statuses: dict[str, str],
) -> set[str]:
    rev_adj: dict[str, list[str]] = {u: [] for u in nodes}
    for u in nodes:
        for d in deps[u]:
            rev_adj[d].append(u)

    blocked: set[str] = set()
    q: deque[str] = deque(u for u in nodes if statuses[u] == "failed")
    visited_failed: set[str] = set(q)

    while q:
        cur = q.popleft()
        for nxt in rev_adj[cur]:
            if statuses[nxt] == "waiting" and nxt not in blocked:
                blocked.add(nxt)
            if nxt not in visited_failed:
                visited_failed.add(nxt)
                q.append(nxt)

    return blocked


def find_path(start: str, target: str, deps: dict[str, set[str]]) -> list[str] | None:
    if start == target:
        return [start, target]
    visited: set[str] = {start}
    parent: dict[str, str] = {}
    q: deque[str] = deque([start])

    while q:
        u = q.popleft()
        for v in sorted(deps[u]):
            if v == target:
                path = [target, u]
                cur = u
                while cur != start:
                    cur = parent[cur]
                    path.append(cur)
                path.reverse()
                return path
            if v not in visited:
                visited.add(v)
                parent[v] = u
                q.append(v)
    return None


def run_dialog_mode() -> int:
    titles: dict[str, str] = {}
    deps: dict[str, set[str]] = {}
    statuses: dict[str, str] = {}
    deadlines: dict[str, str] = {}

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split()
        cmd = parts[0]

        if cmd == "add":
            if len(parts) < 2:
                print("ОШИБКА: неверный формат команды add")
                continue
            name = parts[1]
            dep_list = parts[2:]
            if name in titles:
                print(f"ОШИБКА: задача {name} уже существует")
                continue
            if name in dep_list:
                print(f"ОШИБКА: циклическая зависимость: {name} \u2192 {name}")
                continue
            missing = [d for d in dep_list if d not in titles]
            if missing:
                print(f"ОШИБКА: задача {missing[0]} не найдена")
                continue
            titles[name] = ""
            deps[name] = set(dep_list)
            statuses[name] = "waiting"
            print(f"Задача {name} добавлена")

        elif cmd == "dep":
            if len(parts) != 3:
                print("ОШИБКА: неверный формат команды dep")
                continue
            u, v = parts[1], parts[2]
            if u not in titles:
                print(f"ОШИБКА: задача {u} не найдена")
                continue
            if v not in titles:
                print(f"ОШИБКА: задача {v} не найдена")
                continue
            if u == v:
                print(f"ОШИБКА: циклическая зависимость: {u} \u2192 {u}")
                continue
            if v in deps[u]:
                print(f"{u} зависит от {v}")
                continue
            path = find_path(v, u, deps)
            if path is not None:
                chain = [u] + path
                print(f"ОШИБКА: циклическая зависимость: {' \u2192 '.join(chain)}")
                continue
            deps[u].add(v)
            print(f"{u} зависит от {v}")

        elif cmd == "undep":
            if len(parts) != 3:
                print("ОШИБКА: неверный формат команды undep")
                continue
            u, v = parts[1], parts[2]
            if u not in titles:
                print(f"ОШИБКА: задача {u} не найдена")
                continue
            if v not in titles:
                print(f"ОШИБКА: задача {v} не найдена")
                continue
            if v not in deps[u]:
                print(f"ОШИБКА: {u} не зависит от {v}")
                continue
            deps[u].remove(v)
            print(f"{u} больше не зависит от {v}")

        elif cmd == "remove":
            if len(parts) not in (2, 3) or (len(parts) == 3 and parts[2] != "--force"):
                print("ОШИБКА: неверный формат команды remove")
                continue
            name = parts[1]
            force = len(parts) == 3
            if name not in titles:
                print(f"ОШИБКА: задача {name} не найдена")
                continue
            dependents = sorted(u for u in titles if name in deps[u])
            if dependents and not force:
                print(f"ОШИБКА: от {name} зависят: {', '.join(dependents)}")
                continue
            if force:
                for u in dependents:
                    deps[u].discard(name)
            del titles[name]
            del deps[name]
            del statuses[name]
            deadlines.pop(name, None)
            print(f"Задача {name} удалена")
        elif cmd == "done":
            if len(parts) != 2:
                print("ОШИБКА: неверный формат команды done")
                continue
            name = parts[1]
            if name not in titles:
                print(f"ОШИБКА: задача {name} не найдена")
                continue
            if statuses[name] != "waiting":
                print(f"ОШИБКА: задача {name} не в статусе ожидания")
                continue
            blocked = compute_blocked(list(titles.keys()), deps, statuses)
            if name in blocked:
                print(f"ОШИБКА: задача {name} заблокирована")
                continue
            unmet = sorted(d for d in deps[name] if statuses[d] != "done")
            if unmet:
                print(f"ОШИБКА: не выполнены зависимости: {', '.join(unmet)}")
                continue
            statuses[name] = "done"
            print(f"Задача {name} выполнена")

        elif cmd == "fail":
            if len(parts) != 2:
                print("ОШИБКА: неверный формат команды fail")
                continue
            name = parts[1]
            if name not in titles:
                print(f"ОШИБКА: задача {name} не найдена")
                continue
            if statuses[name] != "waiting":
                print(f"ОШИБКА: задача {name} не в статусе ожидания")
                continue
            nodes = list(titles.keys())
            before_blocked = compute_blocked(nodes, deps, statuses)
            if name in before_blocked:
                print(f"ОШИБКА: задача {name} заблокирована")
                continue
            statuses[name] = "failed"
            after_blocked = compute_blocked(nodes, deps, statuses)
            newly_blocked = sorted(after_blocked - before_blocked)
            if newly_blocked:
                print(f"Задача {name} провалена; заблокированы: {', '.join(newly_blocked)}")
            else:
                print(f"Задача {name} провалена")

        elif cmd == "reset":
            if len(parts) != 2:
                print("ОШИБКА: неверный формат команды reset")
                continue
            name = parts[1]
            if name not in titles:
                print(f"ОШИБКА: задача {name} не найдена")
                continue
            if statuses[name] != "failed":
                print(f"ОШИБКА: задача {name} не провалена")
                continue
            nodes = list(titles.keys())
            before_blocked = compute_blocked(nodes, deps, statuses)
            statuses[name] = "waiting"
            after_blocked = compute_blocked(nodes, deps, statuses)
            unblocked = sorted(before_blocked - after_blocked)
            if unblocked:
                print(f"Задача {name} снова ожидает; разблокированы: {', '.join(unblocked)}")
            else:
                print(f"Задача {name} снова ожидает")

        elif cmd == "status":
            if len(parts) != 2:
                print("ОШИБКА: неверный формат команды status")
                continue
            name = parts[1]
            if name not in titles:
                print(f"ОШИБКА: задача {name} не найдена")
                continue
            st = statuses[name]
            if st == "done":
                label = "выполнена"
            elif st == "failed":
                label = "провалена"
            else:
                blocked = compute_blocked(list(titles.keys()), deps, statuses)
                label = "заблокирована" if name in blocked else "ожидает"
            print(f"{name}: {label}")

        elif cmd == "ready":
            if len(parts) != 1:
                print("ОШИБКА: неверный формат команды ready")
                continue
            ready = sorted(
                u
                for u in titles
                if statuses[u] == "waiting"
                and all(statuses[d] == "done" for d in deps[u])
            )
            if ready:
                print(f"Готовы к выполнению: {', '.join(ready)}")
            else:
                print("Готовы к выполнению: нет")

        elif cmd == "order":
            if len(parts) != 1:
                print("ОШИБКА: неверный формат команды order")
                continue
            res = compute_plan(list(titles.keys()), deps, statuses)
            if isinstance(res, list) or not res[1]:
                print("Порядок: нет задач")
            else:
                print(f"Порядок: {', '.join(res[1])}")

        elif cmd == "stages":
            if len(parts) != 1:
                print("ОШИБКА: неверный формат команды stages")
                continue
            res = compute_plan(list(titles.keys()), deps, statuses)
            if isinstance(res, list) or not res[2]:
                print("нет задач")
            else:
                for idx, group in enumerate(res[2], start=1):
                    print(f"Этап {idx}: [{', '.join(group)}]")

        elif cmd == "plan":
            if len(parts) != 1:
                print("ОШИБКА: неверный формат команды plan")
                continue
            res = compute_plan(list(titles.keys()), deps, statuses)
            if isinstance(res, list):
                print("ОШИБКА: обнаружена циклическая зависимость!")
                print(f"Цепочка: {' \u2192 '.join(res)}")
                print("Невозможно определить порядок выполнения.")
            else:
                ready, topo_order, stages = res
                print(format_full_plan(titles, ready, topo_order, stages))

        elif cmd == "deadline":
            if len(parts) != 3:
                print("ОШИБКА: неверный формат команды deadline")
                continue
            name, d_str = parts[1], parts[2]
            if name not in titles:
                print(f"ОШИБКА: задача {name} не найдена")
                continue
            if not is_valid_date(d_str):
                print(f"ОШИБКА: некорректная дата '{d_str}'")
                continue
            deadlines[name] = d_str
            print(f"Задача {name}: дедлайн {d_str}")

        elif cmd == "overdue":
            if len(parts) != 2:
                print("ОШИБКА: неверный формат команды overdue")
                continue
            d_str = parts[1]
            if not is_valid_date(d_str):
                print(f"ОШИБКА: некорректная дата '{d_str}'")
                continue
            overdue = sorted(
                u
                for u, dl in deadlines.items()
                if statuses[u] != "done" and dl < d_str
            )
            if overdue:
                print(f"Просрочены: {', '.join(overdue)}")
            else:
                print("Просрочены: нет")

        elif cmd == "save":
            if len(parts) != 2:
                print("ОШИБКА: неверный формат команды save")
                continue
            out_path = parts[1]
            payload = {
                "titles": titles,
                "deps": {u: sorted(d) for u, d in deps.items()},
                "statuses": statuses,
                "deadlines": deadlines,
            }
            try:
                with open(out_path, "w", encoding="utf-8") as f:
                    json.dump(payload, f, ensure_ascii=False, indent=2)
                print(f"Сохранено в {out_path}")
            except OSError as exc:
                print(f"ОШИБКА: не удалось сохранить файл '{out_path}': {exc}")

        elif cmd == "load":
            if len(parts) != 2:
                print("ОШИБКА: неверный формат команды load")
                continue
            in_path = parts[1]
            if not os.path.exists(in_path):
                print(f"ОШИБКА: файл '{in_path}' не найден")
                continue
            try:
                with open(in_path, encoding="utf-8") as f:
                    payload = json.load(f)
                titles = dict(payload["titles"])
                deps = {u: set(d) for u, d in payload["deps"].items()}
                statuses = dict(payload["statuses"])
                deadlines = dict(payload.get("deadlines", {}))
                print(f"Загружено задач: {len(titles)}")
            except (OSError, KeyError, TypeError, ValueError) as exc:
                print(f"ОШИБКА: не удалось загрузить файл '{in_path}': {exc}")

        else:
            print(f"ОШИБКА: неизвестная команда '{cmd}'")

    return 0


def main(argv: list[str]) -> int:
    if len(argv) == 1:
        return run_dialog_mode()
    if len(argv) == 2:
        return run_file_mode(argv[1])
    print("Ошибка: ожидается не более одного аргумента — пути к файлу задач", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
