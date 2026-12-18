"""Справочник товаров: быстрый кэш (LRU) перед медленным каталогом.

Запуск: python cache.py КАТАЛОГ [--size N] [--delay СЕК]
Команды читаются из стандартного ввода: get, put, del, list.

Встроенные словари и множества не используются: кэш построен на собственной
хэш-таблице (артикул -> запись) и двусвязном списке (порядок использования).
"""
import sys
import time

DEFAULT_SIZE = 1000
FNV_OFFSET = 2166136261
FNV_PRIME = 16777619
HASH_MASK = 0xFFFFFFFF


class CatalogError(ValueError):
    """Ошибка в файле каталога."""


def hash_key(key):
    """32-битный хэш строки (FNV-1a по кодам символов)."""
    h = FNV_OFFSET
    for ch in key:
        h = ((h ^ ord(ch)) * FNV_PRIME) & HASH_MASK
    return h


class Entry:
    """Занятая ячейка: артикул, его хэш и значение."""
    __slots__ = ("key", "hash", "value")

    def __init__(self, key, key_hash, value):
        self.key = key
        self.hash = key_hash
        self.value = value


DELETED = Entry(None, -1, None)  # «надгробие» на месте удалённой записи


class Table:
    """Хэш-таблица с открытой адресацией: линейный пробинг и надгробия."""

    START_SLOTS = 16

    def __init__(self):
        self.slots = [None] * self.START_SLOTS
        self.count = 0      # живые записи
        self.used = 0       # живые записи и надгробия

    def __len__(self):
        return self.count

    def find(self, key):
        """Значение по артикулу или None."""
        key_hash = hash_key(key)
        mask = len(self.slots) - 1
        index = key_hash & mask
        slot = self.slots[index]
        while slot is not None:
            if slot.hash == key_hash and slot.key == key:
                return slot.value
            index = (index + 1) & mask
            slot = self.slots[index]
        return None

    def store(self, key, value):
        """Записать значение; существующий артикул обновляется."""
        key_hash = hash_key(key)
        mask = len(self.slots) - 1
        index = key_hash & mask
        free = -1
        slot = self.slots[index]
        while slot is not None:
            if slot is DELETED:
                if free < 0:
                    free = index
            elif slot.hash == key_hash and slot.key == key:
                slot.value = value
                return
            index = (index + 1) & mask
            slot = self.slots[index]
        if free < 0:
            free = index
            self.used += 1
        self.slots[free] = Entry(key, key_hash, value)
        self.count += 1
        if 2 * self.used > len(self.slots):
            self._rebuild()

    def erase(self, key):
        """Удалить артикул; True, если он был."""
        key_hash = hash_key(key)
        mask = len(self.slots) - 1
        index = key_hash & mask
        slot = self.slots[index]
        while slot is not None:
            if slot is not DELETED and slot.hash == key_hash and slot.key == key:
                self.slots[index] = DELETED
                self.count -= 1
                return True
            index = (index + 1) & mask
            slot = self.slots[index]
        return False

    def _rebuild(self):
        """Перестроить таблицу без надгробий; при нехватке места - вдвое больше."""
        old = self.slots
        size = len(old)
        if 4 * self.count > size:
            size *= 2
        self.slots = [None] * size
        mask = size - 1
        for slot in old:
            if slot is not None and slot is not DELETED:
                index = slot.hash & mask
                while self.slots[index] is not None:
                    index = (index + 1) & mask
                self.slots[index] = slot
        self.used = self.count


class Node:
    """Запись кэша: элемент двусвязного списка «от свежих к давним»."""
    __slots__ = ("key", "value", "prev", "next")

    def __init__(self, key, value):
        self.key = key
        self.value = value
        self.prev = None
        self.next = None


class LRUCache:
    """Кэш ограниченного размера, вытесняющий давно не использованную запись."""

    def __init__(self, capacity):
        self.capacity = capacity
        self.table = Table()
        self.head = Node(None, None)  # барьер: за ним самая свежая запись
        self.tail = Node(None, None)  # барьер: перед ним самая давняя запись
        self.head.next = self.tail
        self.tail.prev = self.head

    def __len__(self):
        return len(self.table)

    def _unlink(self, node):
        node.prev.next = node.next
        node.next.prev = node.prev

    def _push_front(self, node):
        node.prev = self.head
        node.next = self.head.next
        self.head.next.prev = node
        self.head.next = node

    def get(self, key):
        """Значение из кэша (запись становится самой свежей) или None."""
        node = self.table.find(key)
        if node is None:
            return None
        self._unlink(node)
        self._push_front(node)
        return node.value

    def put(self, key, value):
        """Записать или обновить значение; при переполнении вытеснить давнюю."""
        node = self.table.find(key)
        if node is not None:
            node.value = value
            self._unlink(node)
            self._push_front(node)
            return
        if len(self.table) >= self.capacity:
            oldest = self.tail.prev
            self._unlink(oldest)
            self.table.erase(oldest.key)
        node = Node(key, value)
        self.table.store(key, node)
        self._push_front(node)

    def delete(self, key):
        """Удалить запись; True, если она была в кэше."""
        node = self.table.find(key)
        if node is None:
            return False
        self._unlink(node)
        self.table.erase(key)
        return True

    def keys(self):
        """Артикулы от самого свежего к самому давнему."""
        result = []
        node = self.head.next
        while node is not self.tail:
            result.append(node.key)
            node = node.next
        return result


class Item:
    """Товар каталога и номер строки файла, где он описан."""
    __slots__ = ("product", "line")

    def __init__(self, product, line):
        self.product = product
        self.line = line


class Catalog:
    """«Внешний источник»: медленный поиск товара по артикулу."""

    def __init__(self, delay):
        self.delay = delay
        self.table = Table()

    def add(self, key, product, line):
        old = self.table.find(key)
        if old is not None:
            raise CatalogError(f"строка {line}: артикул '{key}' уже описан в строке {old.line}")
        self.table.store(key, Item(product, line))

    def lookup(self, key):
        """Название товара или None; каждое обращение занимает delay секунд."""
        if self.delay > 0:
            time.sleep(self.delay)
        item = self.table.find(key)
        return None if item is None else item.product


def load_catalog(path, delay):
    """Читает файл «артикул; товар» (UTF-8) и строит каталог."""
    try:
        with open(path, encoding="utf-8-sig", newline=None) as source:
            text = source.read()
    except UnicodeDecodeError:
        raise CatalogError(f"файл {path} не в кодировке UTF-8") from None
    except OSError:
        raise CatalogError(f"не удалось открыть файл {path}") from None
    catalog = Catalog(delay)
    for number, raw in enumerate(text.split("\n"), 1):
        line = raw.strip()
        if not line:
            continue
        key, sep, product = line.partition(";")
        key = key.strip()
        product = product.strip()
        if not sep:
            raise CatalogError(f"строка {number}: нет разделителя ';' между артикулом и товаром")
        if not key:
            raise CatalogError(f"строка {number}: пустой артикул")
        if not product:
            raise CatalogError(f"строка {number}: пустое название товара")
        catalog.add(key, product, number)
    return catalog


def format_number(number):
    """Число с пробелом между разрядами: 12345 -> '12 345'."""
    return f"{number:,}".replace(",", " ")


def command_list(cache):
    keys = cache.keys()
    head = f"Список ({format_number(len(keys))} из {format_number(cache.capacity)}): "
    return head + (", ".join(keys) if keys else "пусто")


def command_get(cache, catalog, key):
    value = cache.get(key)
    if value is None:
        value = catalog.lookup(key)
        if value is None:
            return f"{key}: [товар не найден]"
        cache.put(key, value)
    return f'{key}: "{value}"'


def command_put(cache, argument):
    key, sep, value = argument.partition(";")
    key = key.strip()
    value = value.strip()
    if not sep or not value:
        return "ОШИБКА: put: после артикула нужно написать «; товар»"
    if not key:
        return "ОШИБКА: put: пустой артикул"
    cache.put(key, value)
    return f"{key}: сохранено"


def execute(line, cache, catalog):
    """Выполняет одну команду; возвращает строку ответа или None для пустой строки."""
    parts = line.strip().split(None, 1)
    if not parts:
        return None
    command = parts[0]
    argument = parts[1].strip() if len(parts) > 1 else ""
    if command == "list":
        if argument:
            return "ОШИБКА: list: команда не принимает параметров"
        return command_list(cache)
    if command not in ("get", "put", "del"):
        return f"ОШИБКА: неизвестная команда '{command}' (есть get, put, del, list)"
    if not argument:
        return f"ОШИБКА: {command}: не указан артикул"
    if command == "put":
        return command_put(cache, argument)
    if command == "get":
        return command_get(cache, catalog, argument)
    if cache.delete(argument):
        return f"{argument}: удалено"
    return f"{argument}: в кэше нет такого артикула"


class UsageError(ValueError):
    """Неверные аргументы командной строки."""


def parse_size(text):
    digits = text.isascii() and text.isdigit()
    if not digits or int(text) < 1:
        raise UsageError(f"--size: нужно целое число больше 0, получено '{text}'")
    return int(text)


def parse_delay(text):
    try:
        value = float(text)
    except ValueError:
        raise UsageError(f"--delay: нужно число секунд, получено '{text}'") from None
    if not 0 <= value < float("inf"):
        raise UsageError(f"--delay: нужно неотрицательное число, получено '{text}'")
    return value


def parse_args(argv):
    """Возвращает (файл каталога, размер кэша, задержка) или бросает UsageError."""
    path = None
    size = None
    delay = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("--size", "--delay"):
            if i + 1 >= len(argv):
                raise UsageError(f"после {arg} нужно указать значение")
            if arg == "--size":
                if size is not None:
                    raise UsageError("--size указан дважды")
                size = parse_size(argv[i + 1])
            else:
                if delay is not None:
                    raise UsageError("--delay указан дважды")
                delay = parse_delay(argv[i + 1])
            i += 2
        elif arg.startswith("--"):
            raise UsageError(f"неизвестный параметр {arg}")
        elif path is not None:
            raise UsageError("указано несколько файлов каталога")
        else:
            path = arg
            i += 1
    if path is None:
        raise UsageError("не указан файл каталога. Запуск: python cache.py КАТАЛОГ [--size N] [--delay СЕК]")
    return path, DEFAULT_SIZE if size is None else size, 0.0 if delay is None else delay


def main(argv):
    try:
        path, size, delay = parse_args(argv)
    except UsageError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 2
    try:
        catalog = load_catalog(path, delay)
    except CatalogError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    cache = LRUCache(size)
    interactive = sys.stdin.isatty()
    for line in sys.stdin:
        answer = execute(line, cache, catalog)
        if answer is not None:
            sys.stdout.write(answer + "\n")
            if interactive:
                sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        code = main(sys.argv[1:])
        sys.stdout.flush()
    except BrokenPipeError:
        code = 0
    sys.exit(code)
