"""Задача 6. Планировщик задач с зависимостями."""

import datetime
import heapq
import json
import os
import re
import sys

TASK_LINE_RE = re.compile(
    r'^\s*задача\s+(?P<name>[^\s,]+)\s*:\s*"(?P<title>[^"]*)"\s*-\s*'
    r'зависит\s+от\s*:\s*(?P<deps>.*)$',
    re.IGNORECASE,
)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NAME_RE = re.compile(r"^[^\s,]+$")


class ArgError(Exception):
    pass


class DataError(Exception):
    pass


def valid_date(text):
    if not isinstance(text, str) or not DATE_RE.match(text):
        return False
    try:
        datetime.date(int(text[0:4]), int(text[5:7]), int(text[8:10]))
    except ValueError:
        return False
    return True


class Task:
    def __init__(self, name, title="", deps=None, status="pending", deadline=None):
        self.name = name
        self.title = title
        self.deps = list(deps or [])
        self.status = status
        self.deadline = deadline


class Scheduler:
    def __init__(self):
        self.tasks = {}

    # ---------- вспомогательные операции над графом ----------

    def reverse_graph(self):
        reverse = {}
        for name in self.tasks:
            reverse[name] = []
        for name, task in self.tasks.items():
            for dep in task.deps:
                reverse[dep].append(name)
        return reverse

    def topo_order(self):
        """Топологический порядок с выбором наименьшего имени из доступных."""
        indegree = {}
        reverse = {}
        for name in self.tasks:
            reverse[name] = []
        for name, task in self.tasks.items():
            indegree[name] = len(task.deps)
            for dep in task.deps:
                reverse[dep].append(name)
        heap = []
        for name, degree in indegree.items():
            if degree == 0:
                heapq.heappush(heap, name)
        order = []
        while heap:
            name = heapq.heappop(heap)
            order.append(name)
            for dependent in reverse[name]:
                indegree[dependent] -= 1
                if indegree[dependent] == 0:
                    heapq.heappush(heap, dependent)
        return order

    def find_cycle(self):
        """Возвращает список задач цикла в виде A → B → ... → A или None."""
        state = {}
        for start in self.tasks:
            if state.get(start, 0) != 0:
                continue
            stack = [(start, 0)]
            path = [start]
            state[start] = 1
            while stack:
                node, index = stack[-1]
                deps = self.tasks[node].deps
                if index < len(deps):
                    stack[-1] = (node, index + 1)
                    nxt = deps[index]
                    if state.get(nxt, 0) == 1:
                        position = path.index(nxt)
                        return path[position:] + [nxt]
                    if state.get(nxt, 0) == 0:
                        state[nxt] = 1
                        stack.append((nxt, 0))
                        path.append(nxt)
                else:
                    stack.pop()
                    path.pop()
                    state[node] = 2
        return None

    def stages_list(self):
        """Список пар (номер этапа, отсортированные имена задач)."""
        if not self.tasks:
            return []
        order = self.topo_order()
        stage_of = {}
        for name in order:
            deps = self.tasks[name].deps
            if deps:
                stage_of[name] = 1 + max(stage_of[dep] for dep in deps)
            else:
                stage_of[name] = 1
        groups = {}
        for name, stage in stage_of.items():
            groups.setdefault(stage, []).append(name)
        result = []
        for stage in sorted(groups):
            result.append((stage, sorted(groups[stage])))
        return result

    def blocked_set(self):
        """Ожидающие задачи, у которых есть проваленная зависимость (прямая или косвенная)."""
        reverse = self.reverse_graph()
        stack = [name for name, task in self.tasks.items() if task.status == "failed"]
        blocked = set()
        while stack:
            current = stack.pop()
            for dependent in reverse.get(current, []):
                if dependent in blocked:
                    continue
                task = self.tasks[dependent]
                if task.status == "pending":
                    blocked.add(dependent)
                    stack.append(dependent)
        return blocked

    def ready_names(self):
        result = []
        for name, task in self.tasks.items():
            if task.status != "pending":
                continue
            if all(self.tasks[dep].status == "done" for dep in task.deps):
                result.append(name)
        return sorted(result)

    def find_path(self, start, goal):
        """Путь от start до goal по зависимостям (список имён) или None."""
        if start == goal:
            return [start]
        parent = {start: None}
        stack = [start]
        while stack:
            node = stack.pop()
            for dep in self.tasks[node].deps:
                if dep in parent:
                    continue
                parent[dep] = node
                if dep == goal:
                    path = [dep]
                    while parent[path[-1]] is not None:
                        path.append(parent[path[-1]])
                    path.reverse()
                    return path
                stack.append(dep)
        return None

    def format_task(self, name):
        task = self.tasks[name]
        if task.title:
            return f'{name}: "{task.title}"'
        return name

    def plan_text(self):
        lines = ["Проверка зависимостей: циклов не обнаружено.", ""]
        lines.append("Задачи, готовые к выполнению прямо сейчас:")
        ready = self.ready_names()
        if ready:
            for name in ready:
                lines.append(f"  ✓ {self.format_task(name)}")
        else:
            lines.append("  нет")
        lines.append("")
        lines.append("Порядок выполнения всех задач (топологическая сортировка):")
        order = self.topo_order()
        if order:
            for number, name in enumerate(order, 1):
                lines.append(f"  {number}. {self.format_task(name)}")
        else:
            lines.append("  нет задач")
        lines.append("")
        lines.append("Параллельные потоки (что можно делать одновременно):")
        stages = self.stages_list()
        if stages:
            for stage, names in stages:
                lines.append(f"  Этап {stage}: [{', '.join(names)}]")
        else:
            lines.append("  нет задач")
        return "\n".join(lines)

    # ---------- команды диалога ----------

    def handle(self, line):
        parts = line.split()
        command = parts[0]
        if command == "add":
            return self.cmd_add(parts)
        if command == "dep":
            return self.cmd_dep(parts)
        if command == "undep":
            return self.cmd_undep(parts)
        if command == "remove":
            return self.cmd_remove(parts)
        if command == "done":
            return self.cmd_done(parts)
        if command == "fail":
            return self.cmd_fail(parts)
        if command == "reset":
            return self.cmd_reset(parts)
        if command == "status":
            return self.cmd_status(parts)
        if command == "ready":
            if len(parts) != 1:
                return "ОШИБКА: команда ready не принимает аргументов"
            ready = self.ready_names()
            return "Готовы к выполнению: " + (", ".join(ready) if ready else "нет")
        if command == "order":
            if len(parts) != 1:
                return "ОШИБКА: команда order не принимает аргументов"
            order = self.topo_order()
            return "Порядок: " + (", ".join(order) if order else "нет задач")
        if command == "stages":
            if len(parts) != 1:
                return "ОШИБКА: команда stages не принимает аргументов"
            stages = self.stages_list()
            if not stages:
                return "нет задач"
            return "\n".join(f"Этап {stage}: [{', '.join(names)}]" for stage, names in stages)
        if command == "plan":
            if len(parts) != 1:
                return "ОШИБКА: команда plan не принимает аргументов"
            return self.plan_text()
        if command == "deadline":
            return self.cmd_deadline(line)
        if command == "overdue":
            return self.cmd_overdue(parts)
        if command == "save":
            return self.cmd_save(line)
        if command == "load":
            return self.cmd_load(line)
        return f"ОШИБКА: неизвестная команда {command}"

    def cmd_add(self, parts):
        if len(parts) < 2:
            return "ОШИБКА: команда add требует имя задачи"
        name = parts[1]
        if not NAME_RE.match(name):
            return f"ОШИБКА: неверное имя задачи {name}"
        if name in self.tasks:
            return f"ОШИБКА: задача {name} уже существует"
        deps = []
        for dep in parts[2:]:
            if dep == name:
                return f"ОШИБКА: циклическая зависимость: {name} → {name}"
            if dep not in self.tasks:
                return f"ОШИБКА: задача {dep} не найдена"
            if dep not in deps:
                deps.append(dep)
        self.tasks[name] = Task(name, "", deps)
        return f"Задача {name} добавлена"

    def cmd_dep(self, parts):
        if len(parts) != 3:
            return "ОШИБКА: команда dep требует имя задачи и имя зависимости"
        name, dep = parts[1], parts[2]
        if name not in self.tasks:
            return f"ОШИБКА: задача {name} не найдена"
        if dep not in self.tasks:
            return f"ОШИБКА: задача {dep} не найдена"
        if dep in self.tasks[name].deps:
            return f"{name} зависит от {dep}"
        path = self.find_path(dep, name)
        if path is not None:
            chain = " → ".join([name] + path)
            return f"ОШИБКА: циклическая зависимость: {chain}"
        self.tasks[name].deps.append(dep)
        return f"{name} зависит от {dep}"

    def cmd_undep(self, parts):
        if len(parts) != 3:
            return "ОШИБКА: команда undep требует имя задачи и имя зависимости"
        name, dep = parts[1], parts[2]
        if name not in self.tasks:
            return f"ОШИБКА: задача {name} не найдена"
        if dep not in self.tasks:
            return f"ОШИБКА: задача {dep} не найдена"
        if dep not in self.tasks[name].deps:
            return f"ОШИБКА: задача {name} не зависит от {dep}"
        self.tasks[name].deps.remove(dep)
        return f"{name} больше не зависит от {dep}"

    def cmd_remove(self, parts):
        if len(parts) < 2 or len(parts) > 3:
            return "ОШИБКА: команда remove требует имя задачи"
        name = parts[1]
        force = False
        if len(parts) == 3:
            if parts[2] != "--force":
                return f"ОШИБКА: неизвестный параметр {parts[2]}"
            force = True
        if name not in self.tasks:
            return f"ОШИБКА: задача {name} не найдена"
        users = sorted(other for other, task in self.tasks.items() if name in task.deps)
        if users and not force:
            return f"ОШИБКА: от задачи {name} зависят другие задачи: {', '.join(users)}"
        del self.tasks[name]
        for task in self.tasks.values():
            if name in task.deps:
                task.deps.remove(name)
        return f"Задача {name} удалена"

    def cmd_done(self, parts):
        if len(parts) != 2:
            return "ОШИБКА: команда done требует имя задачи"
        name = parts[1]
        if name not in self.tasks:
            return f"ОШИБКА: задача {name} не найдена"
        task = self.tasks[name]
        if task.status != "pending":
            return f"ОШИБКА: задачу {name} нельзя выполнить в текущем состоянии"
        unmet = sorted(dep for dep in task.deps if self.tasks[dep].status != "done")
        if unmet:
            return f"ОШИБКА: сначала должны быть выполнены зависимости: {', '.join(unmet)}"
        task.status = "done"
        return f"Задача {name} выполнена"

    def cmd_fail(self, parts):
        if len(parts) != 2:
            return "ОШИБКА: команда fail требует имя задачи"
        name = parts[1]
        if name not in self.tasks:
            return f"ОШИБКА: задача {name} не найдена"
        task = self.tasks[name]
        if task.status != "pending":
            return f"ОШИБКА: задачу {name} нельзя провалить в текущем состоянии"
        before = self.blocked_set()
        if name in before:
            return f"ОШИБКА: задача {name} уже заблокирована проваленной зависимостью"
        task.status = "failed"
        after = self.blocked_set()
        newly = sorted(after - before)
        text = f"Задача {name} провалена"
        if newly:
            text += f"; заблокированы: {', '.join(newly)}"
        return text

    def cmd_reset(self, parts):
        if len(parts) != 2:
            return "ОШИБКА: команда reset требует имя задачи"
        name = parts[1]
        if name not in self.tasks:
            return f"ОШИБКА: задача {name} не найдена"
        task = self.tasks[name]
        if task.status != "failed":
            return f"ОШИБКА: сбросить можно только проваленную задачу"
        before = self.blocked_set()
        task.status = "pending"
        after = self.blocked_set()
        unblocked = sorted(before - after)
        text = f"Задача {name} снова ожидает"
        if unblocked:
            text += f"; разблокированы: {', '.join(unblocked)}"
        return text

    def cmd_status(self, parts):
        if len(parts) != 2:
            return "ОШИБКА: команда status требует имя задачи"
        name = parts[1]
        if name not in self.tasks:
            return f"ОШИБКА: задача {name} не найдена"
        task = self.tasks[name]
        if task.status == "done":
            status = "выполнена"
        elif task.status == "failed":
            status = "провалена"
        elif name in self.blocked_set():
            status = "заблокирована"
        else:
            status = "ожидает"
        return f"{name}: {status}"

    def cmd_deadline(self, line):
        parts = line.split()
        if len(parts) != 3:
            return "ОШИБКА: команда deadline требует имя задачи и дату ГГГГ-ММ-ДД"
        name, date_text = parts[1], parts[2]
        if name not in self.tasks:
            return f"ОШИБКА: задача {name} не найдена"
        if not valid_date(date_text):
            return f"ОШИБКА: неверная дата {date_text}"
        self.tasks[name].deadline = date_text
        return f"Задача {name}: дедлайн {date_text}"

    def cmd_overdue(self, parts):
        if len(parts) != 2:
            return "ОШИБКА: команда overdue требует дату ГГГГ-ММ-ДД"
        date_text = parts[1]
        if not valid_date(date_text):
            return f"ОШИБКА: неверная дата {date_text}"
        names = []
        for name, task in self.tasks.items():
            if task.status != "done" and task.deadline is not None and task.deadline < date_text:
                names.append(name)
        names.sort()
        return "Просрочены: " + (", ".join(names) if names else "нет")

    def cmd_save(self, line):
        rest = line[len("save"):].strip()
        if not rest:
            return "ОШИБКА: команда save требует имя файла"
        data = []
        for name, task in self.tasks.items():
            data.append({
                "name": name,
                "title": task.title,
                "deps": list(task.deps),
                "status": task.status,
                "deadline": task.deadline,
            })
        try:
            with open(rest, "w", encoding="utf-8") as file:
                json.dump({"tasks": data}, file, ensure_ascii=False, indent=2)
        except OSError as error:
            return f"ОШИБКА: не удалось сохранить файл {rest}: {error}"
        return f"Сохранено в {rest}"

    def cmd_load(self, line):
        rest = line[len("load"):].strip()
        if not rest:
            return "ОШИБКА: команда load требует имя файла"
        try:
            with open(rest, "r", encoding="utf-8") as file:
                payload = json.load(file)
        except FileNotFoundError:
            return f"ОШИБКА: файл {rest} не найден"
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            return f"ОШИБКА: не удалось прочитать файл {rest}: {error}"
        if not isinstance(payload, dict) or not isinstance(payload.get("tasks"), list):
            return "ОШИБКА: неверный формат файла состояния"
        new_tasks = {}
        for item in payload["tasks"]:
            if not isinstance(item, dict):
                return "ОШИБКА: неверный формат задачи в файле"
            name = item.get("name")
            title = item.get("title", "")
            deps = item.get("deps", [])
            status = item.get("status", "pending")
            deadline = item.get("deadline")
            if not isinstance(name, str) or not name or not NAME_RE.match(name):
                return "ОШИБКА: неверное имя задачи в файле"
            if name in new_tasks:
                return f"ОШИБКА: задача {name} встречается в файле дважды"
            if not isinstance(title, str):
                return "ОШИБКА: неверное название задачи в файле"
            if not isinstance(deps, list) or not all(isinstance(d, str) for d in deps):
                return "ОШИБКА: неверный список зависимостей в файле"
            if len(deps) != len(set(deps)):
                return "ОШИБКА: повтор зависимости в файле"
            if status not in ("pending", "done", "failed"):
                return "ОШИБКА: неверный статус задачи в файле"
            if deadline is not None and not valid_date(deadline):
                return "ОШИБКА: неверный дедлайн в файле"
            new_tasks[name] = Task(name, title, deps, status, deadline)
        for task in new_tasks.values():
            for dep in task.deps:
                if dep not in new_tasks:
                    return f"ОШИБКА: задача {task.name} зависит от неизвестной задачи {dep}"
        old_tasks = self.tasks
        self.tasks = new_tasks
        if self.find_cycle() is not None:
            self.tasks = old_tasks
            return "ОШИБКА: в файле обнаружена циклическая зависимость"
        return f"Загружено задач: {len(self.tasks)}"


def parse_task_file(text):
    scheduler = Scheduler()
    line_numbers = {}
    for line_no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = TASK_LINE_RE.match(raw)
        if not match:
            raise DataError(f"строка {line_no}: не удалось разобрать описание задачи")
        name = match.group("name").strip()
        if not name or not NAME_RE.match(name):
            raise DataError(f"строка {line_no}: неверное имя задачи")
        if name in scheduler.tasks:
            raise DataError(f"строка {line_no}: задача {name} уже описана")
        title = match.group("title")
        deps_text = match.group("deps").strip()
        deps = []
        if deps_text and deps_text != "-":
            for token in deps_text.split(","):
                dep = token.strip()
                if not dep or not NAME_RE.match(dep):
                    raise DataError(f"строка {line_no}: неверный список зависимостей")
                if dep not in deps:
                    deps.append(dep)
        scheduler.tasks[name] = Task(name, title, deps)
        line_numbers[name] = line_no
    for name, task in scheduler.tasks.items():
        for dep in task.deps:
            if dep not in scheduler.tasks:
                raise DataError(
                    f"строка {line_numbers[name]}: задача {name} зависит от несуществующей задачи {dep}"
                )
    return scheduler


def main():
    args = sys.argv[1:]
    if len(args) > 1:
        print("Ошибка: ожидается не больше одного файла с задачами", file=sys.stderr)
        return 2
    if args:
        path = args[0]
        try:
            with open(path, encoding="utf-8-sig") as file:
                text = file.read()
        except FileNotFoundError:
            print(f"Ошибка: файл {path} не найден", file=sys.stderr)
            return 1
        except OSError as error:
            print(f"Ошибка: не удалось прочитать файл {path}: {error}", file=sys.stderr)
            return 1
        except UnicodeDecodeError:
            print(f"Ошибка: файл {path} не в кодировке UTF-8", file=sys.stderr)
            return 1
        try:
            scheduler = parse_task_file(text)
        except DataError as error:
            print(f"Ошибка: {error}", file=sys.stderr)
            return 1
        cycle = scheduler.find_cycle()
        if cycle is not None:
            print("ОШИБКА: обнаружена циклическая зависимость!")
            print("Цепочка: " + " → ".join(cycle))
            print("Невозможно определить порядок выполнения.")
            return 1
        print(scheduler.plan_text())
        return 0

    scheduler = Scheduler()
    output = []
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        output.append(scheduler.handle(line))
    if output:
        sys.stdout.write("\n".join(output) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
