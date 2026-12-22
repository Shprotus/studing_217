"""Задача 2. Справочник товаров с LRU-кэшем.

Для хранения пар «артикул - товар» используются собственные структуры данных:
хэш-таблица с цепочками и двусвязный список для порядка использования записей.
"""

import math
import sys
import time

MISSING = object()


class HashTable:
    """Хэш-таблица с открытой адресацией и линейным пробированием."""

    def __init__(self, capacity=16):
        self.capacity = capacity
        self.keys = [None] * capacity
        self.values = [None] * capacity
        self.used = [False] * capacity
        self.deleted = [False] * capacity
        self.size = 0
        self.occupied = 0

    def find(self, key):
        """Возвращает значение по ключу или MISSING."""
        index = hash(key) % self.capacity
        start = index
        while self.used[index] or self.deleted[index]:
            if self.used[index] and self.keys[index] == key:
                return self.values[index]
            index = (index + 1) % self.capacity
            if index == start:
                break
        return MISSING

    def store(self, key, value):
        index = hash(key) % self.capacity
        first_deleted = None
        while self.used[index] or self.deleted[index]:
            if self.used[index] and self.keys[index] == key:
                self.values[index] = value
                return
            if self.deleted[index] and first_deleted is None:
                first_deleted = index
            index = (index + 1) % self.capacity
        if first_deleted is not None:
            target = first_deleted
        else:
            target = index
            self.occupied += 1
        self.keys[target] = key
        self.values[target] = value
        self.used[target] = True
        self.deleted[target] = False
        self.size += 1
        if self.occupied * 4 >= self.capacity * 3:
            self._resize()

    def delete(self, key):
        index = hash(key) % self.capacity
        start = index
        while self.used[index] or self.deleted[index]:
            if self.used[index] and self.keys[index] == key:
                self.used[index] = False
                self.deleted[index] = True
                self.values[index] = None
                self.size -= 1
                return True
            index = (index + 1) % self.capacity
            if index == start:
                break
        return False

    def _resize(self):
        old_keys = self.keys
        old_values = self.values
        old_used = self.used
        if self.size * 4 >= self.capacity * 3:
            self.capacity *= 2
        self.keys = [None] * self.capacity
        self.values = [None] * self.capacity
        self.used = [False] * self.capacity
        self.deleted = [False] * self.capacity
        self.occupied = 0
        for i in range(len(old_keys)):
            if old_used[i]:
                index = hash(old_keys[i]) % self.capacity
                while self.used[index]:
                    index = (index + 1) % self.capacity
                self.keys[index] = old_keys[i]
                self.values[index] = old_values[i]
                self.used[index] = True
                self.occupied += 1


class Node:
    """Узел двусвязного списка записей кэша."""

    def __init__(self, key, value):
        self.key = key
        self.value = value
        self.prev = None
        self.next = None


class LRUCache:
    """Кэш с ограничением размера и вытеснением давно не использованных записей."""

    def __init__(self, limit):
        self.limit = limit
        self.table = HashTable()
        self.head = None        # самая свежая запись
        self.tail = None        # самая давняя запись
        self.count = 0

    def _unlink(self, node):
        if node.prev is not None:
            node.prev.next = node.next
        else:
            self.head = node.next
        if node.next is not None:
            node.next.prev = node.prev
        else:
            self.tail = node.prev
        node.prev = None
        node.next = None

    def _push_front(self, node):
        node.next = self.head
        node.prev = None
        if self.head is not None:
            self.head.prev = node
        else:
            self.tail = node
        self.head = node

    def _move_to_front(self, node):
        if node is self.head:
            return
        self._unlink(node)
        self._push_front(node)

    def get(self, key):
        node = self.table.find(key)
        if node is MISSING:
            return MISSING
        self._move_to_front(node)
        return node.value

    def put(self, key, value):
        node = self.table.find(key)
        if node is not MISSING:
            node.value = value
            self._move_to_front(node)
            return
        new_node = Node(key, value)
        self.table.store(key, new_node)
        self._push_front(new_node)
        self.count += 1
        if self.count > self.limit:
            old = self.tail
            self._unlink(old)
            self.table.delete(old.key)
            self.count -= 1

    def delete(self, key):
        node = self.table.find(key)
        if node is MISSING:
            return False
        self._unlink(node)
        self.table.delete(key)
        self.count -= 1
        return True

    def keys(self):
        """Артикулы от самого свежего к самому давнему."""
        result = []
        node = self.head
        while node is not None:
            result.append(node.key)
            node = node.next
        return result


def group_digits(number):
    return f"{number:,}".replace(",", " ")


class ArgError(Exception):
    pass


class DataError(Exception):
    pass


def parse_args(argv):
    catalog_path = None
    size = 1000
    delay = 0.0
    size_given = False
    delay_given = False
    i = 0
    while i < len(argv):
        token = argv[i]
        if token == "--size":
            if size_given or i + 1 >= len(argv):
                raise ArgError("неверное использование параметра --size")
            text = argv[i + 1]
            if not text.isdigit() or int(text) <= 0:
                raise ArgError("параметр --size должен быть целым числом больше нуля")
            size = int(text)
            size_given = True
            i += 2
        elif token == "--delay":
            if delay_given or i + 1 >= len(argv):
                raise ArgError("неверное использование параметра --delay")
            try:
                delay = float(argv[i + 1])
            except ValueError:
                raise ArgError("параметр --delay должен быть числом")
            if not math.isfinite(delay) or delay < 0:
                raise ArgError("параметр --delay должен быть неотрицательным числом")
            delay_given = True
            i += 2
        elif token.startswith("--"):
            raise ArgError(f"неизвестный параметр {token}")
        else:
            if catalog_path is not None:
                raise ArgError("указано больше одного файла каталога")
            catalog_path = token
            i += 1
    if catalog_path is None:
        raise ArgError("не указан файл каталога")
    return catalog_path, size, delay


def load_catalog(path):
    """Читает каталог во внешнюю хэш-таблицу."""
    table = HashTable()
    try:
        with open(path, encoding="utf-8-sig") as file:
            for line_no, raw in enumerate(file, 1):
                line = raw.strip()
                if not line:
                    continue
                if ";" not in line:
                    raise DataError(f"строка {line_no}: ожидается формат «артикул; товар»")
                key, value = line.split(";", 1)
                key = key.strip()
                value = value.strip()
                if not key:
                    raise DataError(f"строка {line_no}: пустой артикул")
                table.store(key, value)
    except FileNotFoundError:
        raise DataError(f"файл {path} не найден")
    except OSError as error:
        raise DataError(f"не удалось прочитать файл {path}: {error}")
    except UnicodeDecodeError:
        raise DataError(f"файл {path} не в кодировке UTF-8")
    return table


def process_commands(cache, catalog, delay, stream):
    output = []
    for raw in stream:
        line = raw.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        command = parts[0]
        rest = parts[1].strip() if len(parts) > 1 else ""
        if command == "get":
            key = rest
            if not key:
                output.append("ОШИБКА: не указан артикул")
                continue
            value = cache.get(key)
            if value is MISSING:
                if delay:
                    time.sleep(delay)
                value = catalog.find(key)
                if value is not MISSING:
                    cache.put(key, value)
            if value is MISSING:
                output.append(f"{key}: [товар не найден]")
            else:
                output.append(f'{key}: "{value}"')
        elif command == "put":
            if ";" not in rest:
                output.append("ОШИБКА: команда put требует формат «артикул; товар»")
                continue
            key, value = rest.split(";", 1)
            key = key.strip()
            value = value.strip()
            if not key:
                output.append("ОШИБКА: не указан артикул")
                continue
            if not value:
                output.append("ОШИБКА: не указано значение товара")
                continue
            cache.put(key, value)
            output.append(f"{key}: сохранено")
        elif command == "del":
            key = rest
            if not key:
                output.append("ОШИБКА: не указан артикул")
                continue
            if cache.delete(key):
                output.append(f"{key}: удалено")
            else:
                output.append(f"{key}: в кэше нет")
        elif command == "list":
            if rest:
                output.append("ОШИБКА: команда list не принимает аргументов")
                continue
            keys = cache.keys()
            head = f"Список ({group_digits(len(keys))} из {group_digits(cache.limit)}): "
            output.append(head + (", ".join(keys) if keys else "пусто"))
        else:
            output.append(f"ОШИБКА: неизвестная команда {command}")
    return output


def main():
    try:
        catalog_path, size, delay = parse_args(sys.argv[1:])
    except ArgError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 2
    try:
        catalog = load_catalog(catalog_path)
    except DataError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    cache = LRUCache(size)
    output = process_commands(cache, catalog, delay, sys.stdin)
    if output:
        sys.stdout.write("\n".join(output) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
