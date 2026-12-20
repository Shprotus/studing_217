import heapq
import json
import re
import sys
from datetime import date

TASK_LINE = re.compile(
    r'задача\s+(?P<name>[^\s,]+)\s*:\s*"(?P<title>.*)"\s*-\s*зависит\s+от\s*:(?P<deps>.*)',
    re.IGNORECASE,
)
DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
STATUSES = ("waiting", "done", "failed")
STATUS_WORDS = {"waiting": "ожидает", "done": "выполнена", "failed": "провалена"}


def valid_date(text):
    match = DATE.fullmatch(text)
    if not match:
        return False
    try:
        date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return False
    return True


class Planner:
    def __init__(self):
        self.deps = {}
        self.titles = {}
        self.status = {}
        self.deadlines = {}

    def users(self):
        result = {name: [] for name in self.deps}
        for name, items in self.deps.items():
            for item in items:
                result[item].append(name)
        return result

    def add(self, name, title, deps):
        self.deps[name] = set(deps)
        self.titles[name] = title
        self.status[name] = "waiting"

    def order(self):
        users = self.users()
        left = {name: len(items) for name, items in self.deps.items()}
        heap = [name for name, count in left.items() if count == 0]
        heapq.heapify(heap)
        result = []
        while heap:
            name = heapq.heappop(heap)
            result.append(name)
            for user in users[name]:
                left[user] -= 1
                if left[user] == 0:
                    heapq.heappush(heap, user)
        return result

    def stages(self):
        level = {}
        groups = []
        for name in self.order():
            value = 1
            for item in self.deps[name]:
                value = max(value, level[item] + 1)
            level[name] = value
            while len(groups) < value:
                groups.append([])
            groups[value - 1].append(name)
        return [sorted(group) for group in groups]

    def find_cycle(self):
        done = set(self.order())
        left = set(self.deps) - done
        if not left:
            return None
        node = min(left)
        path = [node]
        index = {node: 0}
        while True:
            following = min(item for item in self.deps[node] if item in left)
            if following in index:
                return path[index[following]:] + [following]
            index[following] = len(path)
            path.append(following)
            node = following

    def path(self, start, goal):
        parents = {start: None}
        stack = [start]
        while stack:
            node = stack.pop()
            if node == goal:
                result = []
                while node is not None:
                    result.append(node)
                    node = parents[node]
                return result[::-1]
            for item in sorted(self.deps[node]):
                if item not in parents:
                    parents[item] = node
                    stack.append(item)
        return None

    def blocked(self):
        users = self.users()
        seen = set()
        stack = [name for name, value in self.status.items() if value == "failed"]
        while stack:
            node = stack.pop()
            for user in users[node]:
                if user not in seen:
                    seen.add(user)
                    stack.append(user)
        return {name for name in seen if self.status[name] == "waiting"}

    def ready(self):
        return sorted(name for name, value in self.status.items()
                      if value == "waiting" and all(self.status[item] == "done" for item in self.deps[name]))

    def label(self, name):
        if self.titles[name]:
            return f'{name}: "{self.titles[name]}"'
        return name


def plan_lines(planner):
    lines = ["Проверка зависимостей: циклов не обнаружено.", "", "Задачи, готовые к выполнению прямо сейчас:"]
    ready = planner.ready()
    if not ready:
        lines.append("  нет")
    for name in ready:
        lines.append(f"  ✓ {planner.label(name)}")
    lines += ["", "Порядок выполнения всех задач (топологическая сортировка):"]
    order = planner.order()
    if not order:
        lines.append("  нет задач")
    for number, name in enumerate(order, 1):
        lines.append(f"  {number}. {planner.label(name)}")
    lines += ["", "Параллельные потоки (что можно делать одновременно):"]
    stages = planner.stages()
    if not stages:
        lines.append("  нет задач")
    for number, group in enumerate(stages, 1):
        lines.append(f"  Этап {number}: [{', '.join(group)}]")
    return lines


def read_task_file(text):
    planner = Planner()
    where = {}
    wanted = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = TASK_LINE.fullmatch(line)
        if not match:
            raise ValueError(f"строка {number}: неверный формат, ожидается "
                             f"Задача ИМЯ: \"Название\" - зависит от: ЗАВ1, ЗАВ2")
        name = match.group("name")
        if name in where:
            raise ValueError(f"строка {number}: задача {name} уже описана в строке {where[name]}")
        text_deps = match.group("deps").strip()
        deps = []
        if text_deps not in ("", "-"):
            for item in text_deps.split(","):
                item = item.strip()
                if not item or re.search(r"\s", item):
                    raise ValueError(f"строка {number}: неверный список зависимостей «{text_deps}»")
                deps.append(item)
        where[name] = number
        wanted.append((name, number, deps))
        planner.add(name, match.group("title"), deps)
    for name, number, deps in wanted:
        for item in deps:
            if item not in planner.deps:
                raise ValueError(f"строка {number}: задача {name} зависит от неизвестной задачи {item}")
    return planner


def cycle_lines(chain):
    return [
        "ОШИБКА: обнаружена циклическая зависимость!",
        "Цепочка: " + " → ".join(chain),
        "Невозможно определить порядок выполнения.",
    ]


class Dialog:
    def __init__(self):
        self.planner = Planner()

    def run(self, line):
        words = line.split()
        command = words[0]
        args = words[1:]
        handlers = {
            "add": self.add, "dep": self.dep, "undep": self.undep, "remove": self.remove,
            "done": self.done, "fail": self.fail, "reset": self.reset, "status": self.status,
            "ready": self.ready, "order": self.order, "stages": self.stages, "plan": self.plan,
            "deadline": self.deadline, "overdue": self.overdue, "save": self.save, "load": self.load,
        }
        if command not in handlers:
            raise ValueError(f"неизвестная команда «{command}»")
        if command in ("save", "load"):
            rest = line.split(None, 1)
            args = [rest[1].strip()] if len(rest) > 1 else []
        return handlers[command](args)

    def need(self, name):
        if name not in self.planner.deps:
            raise ValueError(f"задачи {name} нет")

    def count(self, args, number, usage):
        if len(args) != number:
            raise ValueError(f"формат команды: {usage}")

    def add(self, args):
        if not args:
            raise ValueError("формат команды: add ИМЯ [ЗАВ1 ЗАВ2 ...]")
        name = args[0]
        deps = args[1:]
        if name in self.planner.deps:
            raise ValueError(f"задача {name} уже есть")
        if name in deps:
            raise ValueError(f"циклическая зависимость: {name} → {name}")
        for item in deps:
            if item not in self.planner.deps:
                raise ValueError(f"зависимость от несуществующей задачи {item}")
        self.planner.add(name, "", deps)
        return [f"Задача {name} добавлена"]

    def dep(self, args):
        self.count(args, 2, "dep ИМЯ ОТ_ЧЕГО")
        name, item = args
        self.need(name)
        self.need(item)
        if item in self.planner.deps[name]:
            return [f"{name} зависит от {item}"]
        way = self.planner.path(item, name)
        if way is not None:
            raise ValueError("циклическая зависимость: " + " → ".join([name] + way))
        self.planner.deps[name].add(item)
        return [f"{name} зависит от {item}"]

    def undep(self, args):
        self.count(args, 2, "undep ИМЯ ОТ_ЧЕГО")
        name, item = args
        self.need(name)
        self.need(item)
        if item not in self.planner.deps[name]:
            raise ValueError(f"{name} не зависит от {item}")
        self.planner.deps[name].remove(item)
        return [f"{name} больше не зависит от {item}"]

    def remove(self, args):
        if len(args) not in (1, 2) or (len(args) == 2 and args[1] != "--force"):
            raise ValueError("формат команды: remove ИМЯ [--force]")
        name = args[0]
        self.need(name)
        users = sorted(self.planner.users()[name])
        if users and len(args) == 1:
            raise ValueError(f"от задачи {name} зависят: {', '.join(users)}")
        for user in users:
            self.planner.deps[user].discard(name)
        for table in (self.planner.deps, self.planner.titles, self.planner.status, self.planner.deadlines):
            table.pop(name, None)
        return [f"Задача {name} удалена"]

    def done(self, args):
        self.count(args, 1, "done ИМЯ")
        name = args[0]
        self.need(name)
        if self.planner.status[name] != "waiting":
            raise ValueError(f"задача {name} уже {STATUS_WORDS[self.planner.status[name]]}")
        waiting = sorted(item for item in self.planner.deps[name] if self.planner.status[item] != "done")
        if waiting:
            raise ValueError(f"не выполнены зависимости: {', '.join(waiting)}")
        self.planner.status[name] = "done"
        return [f"Задача {name} выполнена"]

    def fail(self, args):
        self.count(args, 1, "fail ИМЯ")
        name = args[0]
        self.need(name)
        if self.planner.status[name] != "waiting":
            raise ValueError(f"задача {name} уже {STATUS_WORDS[self.planner.status[name]]}")
        before = self.planner.blocked()
        if name in before:
            raise ValueError(f"задача {name} заблокирована")
        self.planner.status[name] = "failed"
        news = sorted(self.planner.blocked() - before)
        if news:
            return [f"Задача {name} провалена; заблокированы: {', '.join(news)}"]
        return [f"Задача {name} провалена"]

    def reset(self, args):
        self.count(args, 1, "reset ИМЯ")
        name = args[0]
        self.need(name)
        if self.planner.status[name] != "failed":
            raise ValueError(f"задача {name} не провалена")
        before = self.planner.blocked()
        self.planner.status[name] = "waiting"
        freed = sorted(before - self.planner.blocked())
        if freed:
            return [f"Задача {name} снова ожидает; разблокированы: {', '.join(freed)}"]
        return [f"Задача {name} снова ожидает"]

    def status(self, args):
        self.count(args, 1, "status ИМЯ")
        name = args[0]
        self.need(name)
        if self.planner.status[name] == "waiting" and name in self.planner.blocked():
            return [f"{name}: заблокирована"]
        return [f"{name}: {STATUS_WORDS[self.planner.status[name]]}"]

    def ready(self, args):
        self.count(args, 0, "ready")
        names = self.planner.ready()
        return ["Готовы к выполнению: " + (", ".join(names) if names else "нет")]

    def order(self, args):
        self.count(args, 0, "order")
        names = self.planner.order()
        return ["Порядок: " + (", ".join(names) if names else "нет задач")]

    def stages(self, args):
        self.count(args, 0, "stages")
        groups = self.planner.stages()
        if not groups:
            return ["нет задач"]
        return [f"Этап {number}: [{', '.join(group)}]" for number, group in enumerate(groups, 1)]

    def plan(self, args):
        self.count(args, 0, "plan")
        return plan_lines(self.planner)

    def deadline(self, args):
        self.count(args, 2, "deadline ИМЯ ГГГГ-ММ-ДД")
        name, day = args
        self.need(name)
        if not valid_date(day):
            raise ValueError(f"неверная дата «{day}», нужен формат ГГГГ-ММ-ДД")
        self.planner.deadlines[name] = day
        return [f"Задача {name}: дедлайн {day}"]

    def overdue(self, args):
        self.count(args, 1, "overdue ГГГГ-ММ-ДД")
        day = args[0]
        if not valid_date(day):
            raise ValueError(f"неверная дата «{day}», нужен формат ГГГГ-ММ-ДД")
        names = sorted(name for name, limit in self.planner.deadlines.items()
                       if limit < day and self.planner.status[name] != "done")
        return ["Просрочены: " + (", ".join(names) if names else "нет")]

    def save(self, args):
        self.count(args, 1, "save ФАЙЛ")
        planner = self.planner
        tasks = [{"name": name, "title": planner.titles[name], "deps": sorted(planner.deps[name]),
                  "status": planner.status[name], "deadline": planner.deadlines.get(name)}
                 for name in planner.deps]
        try:
            with open(args[0], "w", encoding="utf-8") as f:
                json.dump({"tasks": tasks}, f, ensure_ascii=False, indent=1)
        except OSError as error:
            raise ValueError(f"не удалось сохранить файл {args[0]}: {error.strerror or error}")
        return [f"Сохранено в {args[0]}"]

    def load(self, args):
        self.count(args, 1, "load ФАЙЛ")
        try:
            with open(args[0], "rb") as f:
                data = json.loads(f.read().decode("utf-8"))
            planner = planner_from_json(data)
        except (OSError, ValueError, RecursionError) as error:
            raise ValueError(f"не удалось загрузить файл {args[0]}: {error}")
        self.planner = planner
        return [f"Загружено задач: {len(planner.deps)}"]


def planner_from_json(data):
    if not isinstance(data, dict) or not isinstance(data.get("tasks"), list):
        raise ValueError("нет списка tasks")
    planner = Planner()
    wanted = []
    for item in data["tasks"]:
        if not isinstance(item, dict):
            raise ValueError("задача должна быть объектом")
        name, title, deps = item.get("name"), item.get("title"), item.get("deps")
        status, limit = item.get("status"), item.get("deadline")
        if not isinstance(name, str) or not name or re.search(r"\s", name):
            raise ValueError("неверное имя задачи")
        if name in planner.deps:
            raise ValueError(f"задача {name} повторяется")
        if not isinstance(title, str):
            raise ValueError(f"у задачи {name} нет названия")
        if not isinstance(deps, list) or not all(isinstance(d, str) for d in deps):
            raise ValueError(f"у задачи {name} неверный список зависимостей")
        if status not in STATUSES:
            raise ValueError(f"у задачи {name} неверный статус")
        if limit is not None and not (isinstance(limit, str) and valid_date(limit)):
            raise ValueError(f"у задачи {name} неверный дедлайн")
        planner.add(name, title, deps)
        planner.status[name] = status
        if limit is not None:
            planner.deadlines[name] = limit
        wanted.append((name, deps))
    for name, deps in wanted:
        for item in deps:
            if item not in planner.deps:
                raise ValueError(f"задача {name} зависит от неизвестной задачи {item}")
    if planner.find_cycle() is not None:
        raise ValueError("в файле есть циклическая зависимость")
    return planner


def write(stream, text):
    stream.buffer.write(text.encode("utf-8"))


def finish(code):
    sys.stdout.buffer.flush()
    sys.stderr.buffer.flush()
    return code


def run_file(path):
    try:
        with open(path, "rb") as f:
            text = f.read().decode("utf-8-sig")
        planner = read_task_file(text)
    except OSError as error:
        write(sys.stderr, f"Ошибка: не удалось прочитать файл «{path}»: {error.strerror or error}\n")
        return finish(1)
    except UnicodeDecodeError:
        write(sys.stderr, f"Ошибка: файл «{path}» не в кодировке UTF-8\n")
        return finish(1)
    except ValueError as error:
        write(sys.stderr, f"Ошибка: {error}\n")
        return finish(1)
    chain = planner.find_cycle()
    if chain is not None:
        write(sys.stdout, "\n".join(cycle_lines(chain)) + "\n")
        return finish(1)
    write(sys.stdout, "\n".join(plan_lines(planner)) + "\n")
    return finish(0)


def run_dialog():
    dialog = Dialog()
    interactive = sys.stdin.isatty()
    for raw in sys.stdin.buffer:
        line = raw.decode("utf-8", "replace").strip()
        if not line:
            continue
        try:
            lines = dialog.run(line)
        except ValueError as error:
            lines = [f"ОШИБКА: {error}"]
        write(sys.stdout, "\n".join(lines) + "\n")
        if interactive:
            sys.stdout.buffer.flush()
    return finish(0)


def main():
    if len(sys.argv) > 2:
        write(sys.stderr, "Ошибка: ожидается не больше одного аргумента - файл с задачами\n")
        return finish(2)
    if len(sys.argv) == 2:
        return run_file(sys.argv[1])
    return run_dialog()


if __name__ == "__main__":
    sys.exit(main())
