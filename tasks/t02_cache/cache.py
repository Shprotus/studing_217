#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Задача 2. Справочник товаров (LRU-кэш) — стратегия открытой адресации.
"""

import sys
import time


class OpenAddressingTable:
    def __init__(self, initial_capacity=16):
        self.capacity = initial_capacity
        self.size = 0
        self.keys = [None] * self.capacity
        self.values = [None] * self.capacity

    @staticmethod
    def _hash(key, capacity):
        h = 0
        for ch in key:
            h = (h * 31 + ord(ch)) % 1000000007
        return h % capacity

    def _find_slot(self, key):
        idx = self._hash(key, self.capacity)
        for _ in range(self.capacity):
            k = self.keys[idx]
            if k is None or k == key:
                return idx
            idx = (idx + 1) % self.capacity
        return -1

    def _rehash(self):
        old_keys = self.keys
        old_values = self.values
        new_capacity = self.capacity * 2
        self.capacity = new_capacity
        self.keys = [None] * new_capacity
        self.values = [None] * new_capacity
        self.size = 0
        for k, v in zip(old_keys, old_values):
            if k is not None:
                self.put(k, v)

    def get(self, key, default=None):
        idx = self._find_slot(key)
        if idx == -1 or self.keys[idx] is None:
            return default
        return self.values[idx]

    def put(self, key, value):
        idx = self._find_slot(key)
        if idx == -1:
            self._rehash()
            idx = self._find_slot(key)
        if self.keys[idx] is None:
            self.size += 1
        self.keys[idx] = key
        self.values[idx] = value
        if self.size > self.capacity * 0.75:
            self._rehash()

    def delete(self, key):
        idx = self._find_slot(key)
        if idx == -1 or self.keys[idx] is None:
            return False
        self.keys[idx] = None
        self.values[idx] = None
        self.size -= 1
        return True


class Node:
    __slots__ = ('key', 'value', 'prev', 'next')

    def __init__(self, key, value):
        self.key = key
        self.value = value
        self.prev = None
        self.next = None


class LRUCache:
    def __init__(self, limit):
        self.limit = limit
        self.count = 0
        self.index = OpenAddressingTable()
        self.head = Node(None, None)
        self.tail = Node(None, None)
        self.head.next = self.tail
        self.tail.prev = self.head

    def _remove(self, node):
        node.prev.next = node.next
        node.next.prev = node.prev

    def _add_to_front(self, node):
        node.prev = self.head
        node.next = self.head.next
        self.head.next.prev = node
        self.head.next = node

    def get(self, key):
        node = self.index.get(key)
        if node is None:
            return None
        self._remove(node)
        self._add_to_front(node)
        return node.value

    def put(self, key, value):
        node = self.index.get(key)
        if node is not None:
            node.value = value
            self._remove(node)
            self._add_to_front(node)
            return
        new_node = Node(key, value)
        self.index.put(key, new_node)
        self._add_to_front(new_node)
        self.count += 1
        if self.count > self.limit:
            victim = self.tail.prev
            self._remove(victim)
            self.index.delete(victim.key)
            self.count -= 1

    def delete(self, key):
        node = self.index.get(key)
        if node is None:
            return False
        self._remove(node)
        self.index.delete(key)
        self.count -= 1
        return True

    def list_keys(self):
        result = []
        cur = self.head.next
        while cur is not self.tail:
            result.append(cur.key)
            cur = cur.next
        return result


def fmt_number(n):
    s = str(n)
    out = []
    while len(s) > 3:
        out.append(s[-3:])
        s = s[:-3]
    out.append(s)
    return ' '.join(reversed(out))


def parse_args(argv):
    catalog = None
    size = 1000
    delay = 0.0
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == '--size':
            i += 1
            if i >= len(argv):
                raise ValueError("--size без значения")
            try:
                size = int(argv[i])
            except ValueError:
                raise ValueError("неверное значение --size")
            if size <= 0:
                raise ValueError("размер кэша должен быть больше 0")
        elif arg == '--delay':
            i += 1
            if i >= len(argv):
                raise ValueError("--delay без значения")
            try:
                delay = float(argv[i])
            except ValueError:
                raise ValueError("неверное значение --delay")
            if delay < 0:
                raise ValueError("задержка не может быть отрицательной")
        elif arg.startswith('--'):
            raise ValueError(f"неизвестный параметр {arg}")
        else:
            if catalog is not None:
                raise ValueError("слишком много аргументов")
            catalog = arg
        i += 1
    if catalog is None:
        raise ValueError("не указан файл каталога")
    return catalog, size, delay


def load_catalog(filename):
    catalog = OpenAddressingTable()
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            for lineno, raw in enumerate(f, start=1):
                line = raw.rstrip('\n').rstrip('\r')
                if line.strip() == '':
                    continue
                if ';' not in line:
                    raise ValueError(f"строка {lineno}: нет разделителя ;")
                art, goods = line.split(';', 1)
                art = art.strip()
                goods = goods.strip()
                if not art:
                    raise ValueError(f"строка {lineno}: пустой артикул")
                catalog.put(art, goods)
    except FileNotFoundError:
        raise ValueError(f"файл {filename} не найден")
    except IsADirectoryError:
        raise ValueError(f"{filename} — это каталог")
    return catalog


def main(argv):
    try:
        catalog_file, size, delay = parse_args(argv)
    except ValueError as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        return 2

    try:
        catalog = load_catalog(catalog_file)
    except ValueError as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        return 1

    cache = LRUCache(size)

    for raw in sys.stdin:
        line = raw.rstrip('\n').rstrip('\r')
        stripped = line.strip()
        if stripped == '':
            continue

        if stripped == 'list':
            keys = cache.list_keys()
            limit_str = fmt_number(cache.limit)
            if keys:
                print(f"Список ({fmt_number(len(keys))} из {limit_str}): " + ", ".join(keys))
            else:
                print(f"Список (0 из {limit_str}): пусто")
            continue

        if stripped.startswith('get '):
            art = stripped[4:].strip()
            if not art:
                print("ОШИБКА: пустой артикул")
                continue
            val = cache.get(art)
            if val is not None:
                print(f'{art}: "{val}"')
            else:
                if delay > 0:
                    time.sleep(delay)
                val = catalog.get(art)
                if val is not None:
                    cache.put(art, val)
                    print(f'{art}: "{val}"')
                else:
                    print(f"{art}: [товар не найден]")
            continue

        if stripped.startswith('put '):
            rest = stripped[4:]
            if ';' not in rest:
                print("ОШИБКА: put без значения")
                continue
            art, goods = rest.split(';', 1)
            art = art.strip()
            goods = goods.strip()
            if not art:
                print("ОШИБКА: пустой артикул")
                continue
            cache.put(art, goods)
            print(f"{art}: сохранено")
            continue

        if stripped.startswith('del '):
            art = stripped[4:].strip()
            if not art:
                print("ОШИБКА: пустой артикул")
                continue
            if cache.delete(art):
                print(f"{art}: удалено")
            else:
                print(f"{art}: ...")
            continue

        print(f"ОШИБКА: неизвестная команда {stripped}")

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))