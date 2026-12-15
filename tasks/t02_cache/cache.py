#!/usr/bin/env python3
"""Задача 2. Справочник товаров: кэш LRU на собственной хэш-таблице (открытая адресация).

Запуск:  python cache.py КАТАЛОГ [--size N] [--delay СЕК]
Команды (стандартный ввод):  get АРТИКУЛ | put АРТИКУЛ; ТОВАР | del АРТИКУЛ | list

Устройство: хэш-таблица ищет запись по артикулу за O(1), а двусвязный список
хранит записи в порядке использования (от самой свежей к самой давней), поэтому
вытеснение самой давней записи тоже выполняется за O(1).
"""
import math
import re
import sys
import time

DEFAULT_SIZE = 1000
USAGE = "Использование: python cache.py КАТАЛОГ [--size N] [--delay СЕК]"


# ---------------------------------------------------------------------------
# Хэш-таблица: открытая адресация (линейное зондирование)
# ---------------------------------------------------------------------------
_DELETED = object()   # «надгробие» на месте удалённой записи


class Node:
    """Запись кэша: одновременно ячейка таблицы и элемент списка LRU."""
    __slots__ = ("key", "value", "hash", "prev", "next")

    def __init__(self, key, value, h):
        self.key = key
        self.value = value
        self.hash = h
        self.prev = None    # соседи по списку использования
        self.next = None


class HashTable:
    """Записи лежат прямо в массиве; при коллизии берётся следующая ячейка."""
    MIN_CAPACITY = 16

    def __init__(self):
        self.slots = [None] * self.MIN_CAPACITY
        self.live = 0   # живых записей
        self.used = 0   # живые записи + надгробия

    def find(self, key):
        h = hash(key)
        slots = self.slots
        mask = len(slots) - 1
        i = h & mask
        while True:
            node = slots[i]
            if node is None:
                return None
            if node is not _DELETED and node.hash == h and node.key == key:
                return node
            i = (i + 1) & mask

    def add(self, node):
        """Добавляет запись; такого ключа в таблице ещё нет."""
        if (self.used + 1) * 5 > len(self.slots) * 3:   # заполнено больше 60 %
            self._rebuild()
        slots = self.slots
        mask = len(slots) - 1
        i = node.hash & mask
        while True:
            cell = slots[i]
            if cell is None:
                self.used += 1
                break
            if cell is _DELETED:   # надгробие можно занять: оно уже учтено в used
                break
            i = (i + 1) & mask
        slots[i] = node
        self.live += 1

    def remove(self, node):
        slots = self.slots
        mask = len(slots) - 1
        i = node.hash & mask
        while slots[i] is not node:
            i = (i + 1) & mask
        slots[i] = _DELETED
        self.live -= 1

    def _rebuild(self):
        """Перекладывает живые записи в новый массив и избавляется от надгробий."""
        capacity = self.MIN_CAPACITY
        while capacity < self.live * 2 + 2:   # после перестройки заполнено < 50 %
            capacity *= 2
        mask = capacity - 1
        slots = [None] * capacity
        for node in self.slots:
            if node is None or node is _DELETED:
                continue
            i = node.hash & mask
            while slots[i] is not None:
                i = (i + 1) & mask
            slots[i] = node
        self.slots = slots
        self.used = self.live


# ---------------------------------------------------------------------------
# Кэш LRU: хэш-таблица + двусвязный список использования
# ---------------------------------------------------------------------------
class LruCache:
    def __init__(self, limit):
        self.limit = limit
        self.table = HashTable()
        self.size = 0
        # сторожевые узлы: head.next - самая свежая запись, tail.prev - самая давняя
        self.head = Node(None, None, 0)
        self.tail = Node(None, None, 0)
        self.head.next = self.tail
        self.tail.prev = self.head

    def _unlink(self, node):
        node.prev.next = node.next
        node.next.prev = node.prev

    def _push_front(self, node):
        first = self.head.next
        node.prev = self.head
        node.next = first
        self.head.next = node
        first.prev = node

    def get(self, key):
        """Значение из кэша (запись становится самой свежей) или None."""
        node = self.table.find(key)
        if node is None:
            return None
        self._unlink(node)
        self._push_front(node)
        return node.value

    def put(self, key, value):
        node = self.table.find(key)
        if node is not None:
            node.value = value
            self._unlink(node)
            self._push_front(node)
            return
        if self.size >= self.limit:   # переполнение: вытесняем самую давнюю
            oldest = self.tail.prev
            self._unlink(oldest)
            self.table.remove(oldest)
            self.size -= 1
        node = Node(key, value, hash(key))
        self.table.add(node)
        self._push_front(node)
        self.size += 1

    def delete(self, key):
        node = self.table.find(key)
        if node is None:
            return False
        self._unlink(node)
        self.table.remove(node)
        self.size -= 1
        return True

    def keys(self):
        """Артикулы от самого свежего к самому давнему."""
        result = []
        node = self.head.next
        while node is not self.tail:
            result.append(node.key)
            node = node.next
        return result


# ---------------------------------------------------------------------------
# Источник (каталог), аргументы командной строки, команды
# ---------------------------------------------------------------------------
class UsageError(Exception):
    pass


class CatalogError(Exception):
    pass


class Source:
    """«Внешний источник»: каждое обращение занимает delay секунд."""

    def __init__(self, items, delay):
        self.items = items
        self.delay = delay

    def lookup(self, key):
        if self.delay > 0:
            time.sleep(self.delay)
        return self.items.get(key)


def load_catalog(path):
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise CatalogError(f"не удалось прочитать каталог «{path}»: {e.strerror or e}") from None
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise CatalogError(f"каталог «{path}» не в кодировке UTF-8") from None

    items = {}
    seen_at = {}
    for n, raw in enumerate(text.split("\n"), 1):
        line = raw.strip()
        if not line:
            continue
        key, sep, value = line.partition(";")
        where = f"каталог «{path}», строка {n}"
        if not sep:
            raise CatalogError(f"{where}: нет разделителя «;» (ожидается «артикул; товар»)")
        key, value = key.strip(), value.strip()
        if not key:
            raise CatalogError(f"{where}: пустой артикул")
        if not value:
            raise CatalogError(f"{where}: пустое название товара у артикула «{key}»")
        if key in items:
            raise CatalogError(f"{where}: артикул «{key}» уже был в строке {seen_at[key]}")
        items[key] = value
        seen_at[key] = n
    return items


def parse_size(value):
    if not re.fullmatch(r"[0-9]+", value):
        raise UsageError(f"--size: «{value}» - нужно целое число больше 0")
    size = int(value)
    if size < 1:
        raise UsageError(f"--size: «{value}» - нужно целое число больше 0")
    return size


def parse_delay(value):
    if not re.fullmatch(r"(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", value, re.ASCII):
        raise UsageError(f"--delay: «{value}» - нужно неотрицательное число секунд")
    delay = float(value)
    if not math.isfinite(delay):
        raise UsageError(f"--delay: «{value}» - слишком большое число")
    return delay


def parse_args(args):
    """Возвращает (каталог, лимит, задержка) или бросает UsageError."""
    catalog = None
    options = {}
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg.startswith("-") and len(arg) > 1:
            name, eq, value = arg.partition("=")
            if name not in ("--size", "--delay"):
                raise UsageError(f"неизвестный параметр «{arg}»")
            if name in options:
                raise UsageError(f"параметр {name} указан дважды")
            if not eq:
                if i >= len(args):
                    raise UsageError(f"у параметра {name} нет значения")
                value = args[i]
                i += 1
            options[name] = parse_size(value) if name == "--size" else parse_delay(value)
        elif catalog is None:
            catalog = arg
        else:
            raise UsageError(f"лишний аргумент «{arg}»: каталог уже указан ({catalog})")
    if catalog is None:
        raise UsageError("не указан файл каталога")
    return catalog, options.get("--size", DEFAULT_SIZE), options.get("--delay", 0.0)


def number(n):
    """12345 -> «12 345»."""
    return f"{n:,}".replace(",", " ")


def execute(line, cache, source):
    """Выполняет одну команду и возвращает строку ответа (None - пустая строка)."""
    line = line.strip()
    if not line:
        return None
    parts = line.split(None, 1)
    command = parts[0]
    arg = parts[1].strip() if len(parts) > 1 else ""

    if command == "list":
        if arg:
            return "ОШИБКА: команда list не принимает аргументов"
        keys = cache.keys()
        head = f"Список ({number(len(keys))} из {number(cache.limit)}): "
        return head + (", ".join(keys) if keys else "пусто")

    if command == "get":
        if not arg:
            return "ОШИБКА: get: не указан артикул"
        value = cache.get(arg)
        if value is None:                      # в кэше нет - идём в источник
            value = source.lookup(arg)
            if value is None:
                return f"{arg}: [товар не найден]"   # ненайденное не кэшируем
            cache.put(arg, value)
        return f'{arg}: "{value}"'

    if command == "del":
        if not arg:
            return "ОШИБКА: del: не указан артикул"
        if cache.delete(arg):
            return f"{arg}: удалено"
        return f"{arg}: в кэше такого артикула нет"

    if command == "put":
        if not arg:
            return "ОШИБКА: put: не указаны артикул и товар (put артикул; товар)"
        key, sep, value = arg.partition(";")
        if not sep:
            return "ОШИБКА: put: нет значения (ожидается put артикул; товар)"
        key, value = key.strip(), value.strip()
        if not key:
            return "ОШИБКА: put: пустой артикул"
        if not value:
            return f"ОШИБКА: put: пустой товар у артикула «{key}»"
        cache.put(key, value)
        return f"{key}: сохранено"

    return f"ОШИБКА: неизвестная команда «{command}»"


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    try:
        path, size, delay = parse_args(argv[1:])
    except UsageError as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    try:
        items = load_catalog(path)
    except CatalogError as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        return 1

    cache = LruCache(size)
    source = Source(items, delay)
    out = sys.stdout.buffer
    interactive = sys.stdin.isatty()
    try:
        for raw in sys.stdin.buffer:
            reply = execute(raw.decode("utf-8", "replace"), cache, source)
            if reply is not None:
                out.write(reply.encode("utf-8") + b"\n")
                if interactive:
                    out.flush()
        out.flush()
    except BrokenPipeError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
