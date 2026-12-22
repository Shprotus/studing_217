import heapq, json, os, re, sys
from collections import deque
from datetime import date

LINE_RE = re.compile(
    r'^\s*задача\s+([^\s:,"]+)\s*:\s*"([^"]*)"\s*-\s*зависит\s+от\s*:\s*(.*)$',
    re.I
)

class Err(Exception):
    pass

def check_name(name: str) -> str:
    if not name or any(c.isspace() or c == "," for c in name):
        raise Err(f"некорректное имя '{name}'")
    return name

def check_date(val: str) -> str:
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", val):
        raise Err(f"некорректная дата '{val}'")
    try:
        date.fromisoformat(val)
    except ValueError as e:
        raise Err(f"некорректная дата '{val}'") from e
    return val

class Scheduler:
    def __init__(self):
        self.tasks = {}

    def need(self, name: str) -> dict:
        if name not in self.tasks:
            raise Err(f"задача '{name}' не найдена")
        return self.tasks[name]

    def find_path(self, start: str, goal: str):
        if start == goal:
            return [start]
        prev, q = {start: None}, deque([start])
        while q:
            u = q.popleft()
            for v in sorted(self.tasks[u]["deps"]):
                if v == goal:
                    path = [goal, u]
                    while prev[u] is not None:
                        u = prev[u]
                        path.append(u)
                    return path[::-1]
                if v not in prev:
                    prev[v] = u
                    q.append(v)
        return None

    def find_cycle(self):
        state = {u: 0 for u in self.tasks}
        for root in sorted(self.tasks):
            if state[root]:
                continue
            stack = [(root, sorted(self.tasks[root]["deps"]))]
            path, pos, state[root] = [root], {root: 0}, 1
            while stack:
                u, nbrs = stack[-1]
                if nbrs:
                    v = nbrs.pop(0)
                    if state.get(v) == 1:
                        return path[pos[v]:] + [v]
                    if state.get(v) == 0:
                        state[v], pos[v] = 1, len(path)
                        path.append(v)
                        stack.append((v, sorted(self.tasks[v]["deps"])))
                else:
                    stack.pop()
                    state[u] = 2
                    del pos[u]
                    path.pop()
        return None

    def graph_info(self):
        in_deg = {u: len(t["deps"]) for u, t in self.tasks.items()}
        rev = {u: [] for u in self.tasks}
        for u, t in self.tasks.items():
            for d in t["deps"]:
                rev[d].append(u)
        heap = [u for u, deg in in_deg.items() if deg == 0]
        heapq.heapify(heap)
        order = []
        stage = {u: 1 for u in self.tasks}
        bad_dep = {u: False for u in self.tasks}
        while heap:
            u = heapq.heappop(heap)
            order.append(u)
            is_bad = (self.tasks[u]["status"] == "failed") or bad_dep[u]
            for v in rev[u]:
                if stage[u] + 1 > stage[v]:
                    stage[v] = stage[u] + 1
                if is_bad:
                    bad_dep[v] = True
                in_deg[v] -= 1
                if in_deg[v] == 0:
                    heapq.heappush(heap, v)
        stages = [[] for _ in range(max(stage.values()))] if stage else []
        for u, st in stage.items():
            stages[st - 1].append(u)
        for s in stages:
            s.sort()
        statuses = {
            u: ("blocked" if t["status"] == "pending" and bad_dep[u] else t["status"])
            for u, t in self.tasks.items()
        }
        return order, stages, statuses

    def ready_list(self):
        _, _, st = self.graph_info()
        return sorted(
            u for u, s in st.items()
            if s == "pending" and all(st[d] == "done" for d in self.tasks[u]["deps"])
        )

    def load_file_lines(self, lines):
        raw_items, seen = [], set()
        for line_no, raw in enumerate(lines, 1):
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            m = LINE_RE.match(s)
            if not m:
                raise Err(f"строка {line_no}: некорректный формат")
            name, title, deps_s = m.group(1), m.group(2), m.group(3).strip()
            if name in seen:
                raise Err(f"строка {line_no}: дубликат задачи '{name}'")
            seen.add(name)
            deps = []
            if deps_s and deps_s != "-":
                for part in deps_s.split(","):
                    try:
                        d = check_name(part.strip())
                    except Err as e:
                        raise Err(f"строка {line_no}: {e}") from e
                    if d not in deps:
                        deps.append(d)
            raw_items.append((line_no, name, title, deps))
        for line_no, _, _, deps in raw_items:
            for d in deps:
                if d not in seen:
                    raise Err(f"строка {line_no}: неизвестная зависимость '{d}'")
        self.tasks = {
            name: {"title": title, "deps": set(deps), "status": "pending", "deadline": None}
            for _, name, title, deps in raw_items
        }

    def build_plan(self):
        cycle = self.find_cycle()
        if cycle:
            return [
                "ОШИБКА: обнаружена циклическая зависимость!",
                f"Цепочка: {' → '.join(cycle)}",
                "Невозможно определить порядок выполнения.",
            ], 1
        order, stages, _ = self.graph_info()
        ready = self.ready_list()
        fmt = lambda u: f'{u}: "{self.tasks[u]["title"]}"' if self.tasks[u]["title"] else u
        out = [
            "Проверка зависимостей: циклов не обнаружено.",
            "",
            "Задачи, готовые к выполнению прямо сейчас:",
        ]
        if ready:
            out.extend(f"  ✓ {fmt(u)}" for u in ready)
        else:
            out.append("  нет")
        out.extend(["", "Порядок выполнения всех задач (топологическая сортировка):"])
        if order:
            out.extend(f"  {i}. {fmt(u)}" for i, u in enumerate(order, 1))
        else:
            out.append("  нет задач")
        out.extend(["", "Параллельные потоки (что можно делать одновременно):"])
        if stages:
            out.extend(f"  Этап {i}: [{', '.join(s)}]" for i, s in enumerate(stages, 1))
        else:
            out.append("  нет задач")
        return out, 0

    def run_cmd(self, line: str):
        parts = line.split()
        cmd, args = parts[0], parts[1:]
        if cmd == "add":
            if not args:
                raise Err("не указано имя задачи")
            name = check_name(args[0])
            if name in self.tasks:
                raise Err(f"задача '{name}' уже существует")
            deps = set()
            for d in args[1:]:
                check_name(d)
                if d == name:
                    raise Err(f"циклическая зависимость: {name} → {name}")
                self.need(d)
                deps.add(d)
            self.tasks[name] = {"title": "", "deps": deps, "status": "pending", "deadline": None}
            return [f"Задача {name} добавлена"]
        if cmd == "dep":
            if len(args) != 2:
                raise Err("ожидается: dep ИМЯ ОТ_ЧЕГО")
            u, v = args
            self.need(u)
            self.need(v)
            if v not in self.tasks[u]["deps"]:
                path = self.find_path(v, u)
                if path:
                    raise Err(f"циклическая зависимость: {' → '.join([u] + path)}")
                self.tasks[u]["deps"].add(v)
            return [f"{u} зависит от {v}"]
        if cmd == "undep":
            if len(args) != 2:
                raise Err("ожидается: undep ИМЯ ОТ_ЧЕГО")
            u, v = args
            self.need(u)
            self.need(v)
            if v not in self.tasks[u]["deps"]:
                raise Err(f"задача '{u}' не зависит от '{v}'")
            self.tasks[u]["deps"].remove(v)
            return [f"{u} больше не зависит от {v}"]
        if cmd == "remove":
            if len(args) not in (1, 2) or (len(args) == 2 and args[1] != "--force"):
                raise Err("ожидается: remove ИМЯ [--force]")
            name = args[0]
            self.need(name)
            deps_on_me = sorted(u for u, t in self.tasks.items() if name in t["deps"])
            if deps_on_me and len(args) == 1:
                raise Err(f"от задачи {name} зависят: {', '.join(deps_on_me)}")
            for u in deps_on_me:
                self.tasks[u]["deps"].remove(name)
            del self.tasks[name]
            return [f"Задача {name} удалена"]
        if cmd == "done":
            if len(args) != 1:
                raise Err("ожидается: done ИМЯ")
            name = args[0]
            self.need(name)
            _, _, st = self.graph_info()
            unmet = sorted(d for d in self.tasks[name]["deps"] if st[d] != "done")
            if st[name] != "pending" or unmet:
                raise Err(f"задача '{name}' не готова (не выполнены: {', '.join(unmet)})")
            self.tasks[name]["status"] = "done"
            return [f"Задача {name} выполнена"]
        if cmd == "fail":
            if len(args) != 1:
                raise Err("ожидается: fail ИМЯ")
            name = args[0]
            self.need(name)
            _, _, before = self.graph_info()
            if before[name] != "pending":
                raise Err(f"нельзя провалить задачу '{name}'")
            self.tasks[name]["status"] = "failed"
            _, _, after = self.graph_info()
            blk = sorted(
                u for u in self.tasks
                if u != name and before[u] == "pending" and after[u] == "blocked"
            )
            return [
                f"Задача {name} провалена"
                + (f"; заблокированы: {', '.join(blk)}" if blk else "")
            ]
        if cmd == "reset":
            if len(args) != 1:
                raise Err("ожидается: reset ИМЯ")
            name = args[0]
            t = self.need(name)
            if t["status"] != "failed":
                raise Err(f"задача '{name}' не провалена")
            _, _, before = self.graph_info()
            t["status"] = "pending"
            _, _, after = self.graph_info()
            unblk = sorted(
                u for u in self.tasks
                if u != name and before[u] == "blocked" and after[u] == "pending"
            )
            return [
                f"Задача {name} снова ожидает"
                + (f"; разблокированы: {', '.join(unblk)}" if unblk else "")
            ]
        if cmd == "status":
            if len(args) != 1:
                raise Err("ожидается: status ИМЯ")
            name = args[0]
            self.need(name)
            _, _, st = self.graph_info()
            names = {
                "pending": "ожидает",
                "done": "выполнена",
                "failed": "провалена",
                "blocked": "заблокирована",
            }
            return [f"{name}: {names[st[name]]}"]
        if cmd == "ready" and not args:
            r = self.ready_list()
            return [f"Готовы к выполнению: {', '.join(r)}" if r else "Готовы к выполнению: нет"]
        if cmd == "order" and not args:
            o, _, _ = self.graph_info()
            return [f"Порядок: {', '.join(o)}" if o else "Порядок: нет задач"]
        if cmd == "stages" and not args:
            _, stages, _ = self.graph_info()
            return [f"Этап {i}: [{', '.join(s)}]" for i, s in enumerate(stages, 1)] or ["нет задач"]
        if cmd == "plan" and not args:
            lines, _ = self.build_plan()
            return lines
        if cmd == "deadline":
            if len(args) != 2:
                raise Err("ожидается: deadline ИМЯ ГГГГ-ММ-ДД")
            self.need(args[0])["deadline"] = check_date(args[1])
            return [f"Задача {args[0]}: дедлайн {args[1]}"]
        if cmd == "overdue":
            if len(args) != 1:
                raise Err("ожидается: overdue ГГГГ-ММ-ДД")
            d_lim = check_date(args[0])
            _, _, st = self.graph_info()
            late = sorted(
                u for u, t in self.tasks.items()
                if t["deadline"] and st[u] != "done" and t["deadline"] < d_lim
            )
            return [f"Просрочены: {', '.join(late)}" if late else "Просрочены: нет"]
        if cmd == "save":
            if len(args) != 1:
                raise Err("ожидается: save ФАЙЛ")
            data = {u: {**t, "deps": sorted(t["deps"])} for u, t in self.tasks.items()}
            try:
                with open(args[0], "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
            except OSError as e:
                raise Err(f"ошибка записи в '{args[0]}'") from e
            return [f"Сохранено в {args[0]}"]
        if cmd == "load":
            if len(args) != 1:
                raise Err("ожидается: load ФАЙЛ")
            if not os.path.isfile(args[0]):
                raise Err(f"файл '{args[0]}' не найден")
            try:
                with open(args[0], encoding="utf-8") as f:
                    raw = json.load(f)
                loaded = {
                    check_name(u): {
                        "title": str(t.get("title", "")),
                        "deps": set(t.get("deps", [])),
                        "status": t["status"],
                        "deadline": check_date(t["deadline"]) if t.get("deadline") else None,
                    }
                    for u, t in raw.items()
                }
                for t in loaded.values():
                    if t["status"] not in ("pending", "done", "failed") or any(
                        d not in loaded for d in t["deps"]
                    ):
                        raise Err("повреждённые данные в файле")
            except Err:
                raise
            except Exception as e:
                raise Err(f"ошибка чтения '{args[0]}'") from e
            tmp = Scheduler()
            tmp.tasks = loaded
            if tmp.find_cycle():
                raise Err("в файле обнаружен цикл")
            self.tasks = loaded
            return [f"Загружено задач: {len(self.tasks)}"]
        raise Err(f"неизвестная команда '{cmd}'")

def main() -> int:
    sched = Scheduler()
    if len(sys.argv) > 2:
        print("Ошибка: ожидается не более одного аргумента", file=sys.stderr)
        return 2
    if len(sys.argv) == 2:
        path = sys.argv[1]
        if not os.path.isfile(path):
            print(f"Ошибка: файл '{path}' не найден", file=sys.stderr)
            return 1
        try:
            with open(path, encoding="utf-8-sig") as f:
                sched.load_file_lines(f.readlines())
        except Err as e:
            print(f"Ошибка: {e}", file=sys.stderr)
            return 1
        lines, code = sched.build_plan()
        if lines:
            print("\n".join(lines))
        return code
    for raw in sys.stdin:
        s = raw.strip()
        if not s:
            continue
        try:
            out = sched.run_cmd(s)
            if out:
                print("\n".join(out))
        except Err as e:
            print(f"ОШИБКА: {e}")
    return 0

if __name__ == "__main__":
    sys.exit(main())