import sys
import time


class ArgError(ValueError):
    """Ошибка в аргументах командной строки (код 2)."""


class CatalogError(ValueError):
    """Ошибка в файле каталога (код 1)."""


def fmt_num(n: int) -> str:
    return f"{n:,}".replace(",", " ")


_DELETED = object()

class HashMap:
    """Собственная хеш-таблица с открытой адресацией (линейное пробирование)."""

    def __init__(self, initial_buckets: int = 16) -> None:
        cap = 16
        while cap < initial_buckets:
            cap *= 2
        self._cap = cap
        self._keys: list[object | None] = [None] * self._cap
        self._vals: list[object | None] = [None] * self._cap
        self._size = 0
        self._used = 0

    def _rehash(self, new_cap: int) -> None:
        old_keys = self._keys
        old_vals = self._vals
        self._cap = new_cap
        self._keys = [None] * new_cap
        self._vals = [None] * new_cap
        self._size = 0
        self._used = 0
        for k, v in zip(old_keys, old_vals):
            if k is not None and k is not _DELETED:
                self.put(k, v)  

    def get(self, key: str) -> object | None:
        mask = self._cap - 1
        idx = hash(key) & mask
        while True:
            k = self._keys[idx]
            if k is None:
                return None
            if k is not _DELETED and k == key:
                return self._vals[idx]
            idx = (idx + 1) & mask

    def put(self, key: str, value: object) -> bool:
        if self._used * 10 >= self._cap * 6:
            self._rehash(self._cap * 2)
        mask = self._cap - 1
        idx = hash(key) & mask
        first_deleted = -1
        while True:
            k = self._keys[idx]
            if k is None:
                target = first_deleted if first_deleted != -1 else idx
                self._keys[target] = key
                self._vals[target] = value
                self._size += 1
                if first_deleted == -1:
                    self._used += 1
                return True
            if k is _DELETED:
                if first_deleted == -1:
                    first_deleted = idx
            elif k == key:
                self._vals[idx] = value
                return False
            idx = (idx + 1) & mask

    def delete(self, key: str) -> bool:
        mask = self._cap - 1
        idx = hash(key) & mask
        while True:
            k = self._keys[idx]
            if k is None:
                return False
            if k is not _DELETED and k == key:
                self._keys[idx] = _DELETED
                self._vals[idx] = None
                self._size -= 1
                return True
            idx = (idx + 1) & mask

    def __len__(self) -> int:
        return self._size



class Node:
    """Узел двусвязного списка для LRU-кэша."""

    __slots__ = ("sku", "name", "prev", "next")

    def __init__(self, sku: str, name: str) -> None:
        self.sku = sku
        self.name = name
        self.prev: Node | None = None
        self.next: Node | None = None


class LRUCache:
    """LRU-кэш на базе двусвязного списка и собственной хеш-таблицы."""

    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self.index = HashMap(max(16, capacity * 2))
        self.head = Node("", "")
        self.tail = Node("", "")
        self.head.next = self.tail
        self.tail.prev = self.head

    def _remove_node(self, node: Node) -> None:
        prev_n = node.prev
        next_n = node.next
        if prev_n is not None:
            prev_n.next = next_n
        if next_n is not None:
            next_n.prev = prev_n

    def _push_front(self, node: Node) -> None:
        first = self.head.next
        node.prev = self.head
        node.next = first
        self.head.next = node
        if first is not None:
            first.prev = node

    def get(self, sku: str) -> str | None:
        node = self.index.get(sku)
        if not isinstance(node, Node):
            return None
        self._remove_node(node)
        self._push_front(node)
        return node.name

    def put(self, sku: str, name: str) -> None:
        existing = self.index.get(sku)
        if isinstance(existing, Node):
            existing.name = name
            self._remove_node(existing)
            self._push_front(existing)
            return

        if len(self.index) >= self.capacity:
            lru = self.tail.prev
            if lru is not None and lru is not self.head:
                self._remove_node(lru)
                self.index.delete(lru.sku)

        new_node = Node(sku, name)
        self._push_front(new_node)
        self.index.put(sku, new_node)

    def delete(self, sku: str) -> bool:
        node = self.index.get(sku)
        if not isinstance(node, Node):
            return False
        self._remove_node(node)
        self.index.delete(sku)
        return True

    def keys_from_newest(self) -> list[str]:
        res: list[str] = []
        curr = self.head.next
        while curr is not None and curr is not self.tail:
            res.append(curr.sku)
            curr = curr.next
        return res


def parse_args(argv: list[str]) -> tuple[str, int, float]:
    catalog_path: str | None = None
    size = 1000
    delay = 0.0

    i = 1
    while i < len(argv):
        arg = argv[i]
        if arg == "--size":
            if i + 1 >= len(argv):
                raise ArgError("после --size ожидается целое число")
            try:
                size = int(argv[i + 1])
            except ValueError as exc:
                raise ArgError(f"некорректный размер кэша '{argv[i + 1]}'") from exc
            if size <= 0:
                raise ArgError("размер кэша должен быть больше 0")
            i += 2
        elif arg.startswith("--size="):
            val = arg.split("=", 1)[1]
            try:
                size = int(val)
            except ValueError as exc:
                raise ArgError(f"некорректный размер кэша '{val}'") from exc
            if size <= 0:
                raise ArgError("размер кэша должен быть больше 0")
            i += 1
        elif arg == "--delay":
            if i + 1 >= len(argv):
                raise ArgError("после --delay ожидается число секунд")
            try:
                delay = float(argv[i + 1])
            except ValueError as exc:
                raise ArgError(f"некорректная задержка '{argv[i + 1]}'") from exc
            if delay < 0 or delay != delay:
                raise ArgError("задержка должна быть неотрицательным числом")
            i += 2
        elif arg.startswith("--delay="):
            val = arg.split("=", 1)[1]
            try:
                delay = float(val)
            except ValueError as exc:
                raise ArgError(f"некорректная задержка '{val}'") from exc
            if delay < 0 or delay != delay:
                raise ArgError("задержка должна быть неотрицательным числом")
            i += 1
        elif arg.startswith("-"):
            raise ArgError(f"неизвестный параметр '{arg}'")
        else:
            if catalog_path is not None:
                raise ArgError("указано более одного файла каталога")
            catalog_path = arg
            i += 1

    if catalog_path is None:
        raise ArgError("не указан файл каталога")

    return catalog_path, size, delay


def load_catalog(path: str) -> HashMap:
    try:
        with open(path, encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    except OSError as exc:
        raise CatalogError(f"файл '{path}' не найден") from exc

    catalog = HashMap(max(16, len(lines) * 2))
    for line_num, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if ";" not in line:
            raise CatalogError(f"строка {line_num}: отсутствует разделитель ';'")
        sku_raw, name_raw = line.split(";", 1)
        sku = sku_raw.strip()
        name = name_raw.strip()
        if not sku:
            raise CatalogError(f"строка {line_num}: пустой артикул")
        if not name:
            raise CatalogError(f"строка {line_num}: пустое название товара для '{sku}'")
        if catalog.get(sku) is not None:
            raise CatalogError(f"строка {line_num}: дублирующийся артикул '{sku}'")
        catalog.put(sku, name)

    return catalog


def process_commands(catalog: HashMap, cache: LRUCache, delay: float) -> None:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue

        parts = line.split(None, 1)
        cmd = parts[0]
        rest = parts[1].strip() if len(parts) > 1 else ""

        if cmd == "get":
            if not rest:
                print("ОШИБКА: не указан артикул для команды get")
                continue
            sku = rest
            cached = cache.get(sku)
            if cached is not None:
                print(f'{sku}: "{cached}"')
                continue

            if delay > 0:
                time.sleep(delay)
            found = catalog.get(sku)
            if isinstance(found, str):
                cache.put(sku, found)
                print(f'{sku}: "{found}"')
            else:
                print(f"{sku}: [товар не найден]")

        elif cmd == "put":
            if not rest or ";" not in rest:
                print("ОШИБКА: неверный формат команды put (ожидается артикул; товар)")
                continue
            sku_raw, item_raw = rest.split(";", 1)
            sku = sku_raw.strip()
            item = item_raw.strip()
            if not sku:
                print("ОШИБКА: пустой артикул в команде put")
                continue
            if not item:
                print("ОШИБКА: не указано название товара в команде put")
                continue
            cache.put(sku, item)
            print(f"{sku}: сохранено")

        elif cmd == "del":
            if not rest:
                print("ОШИБКА: не указан артикул для команды del")
                continue
            sku = rest
            cache.delete(sku)
            print(f"{sku}: удалено")

        elif cmd == "list":
            if rest:
                print("ОШИБКА: команда list не принимает аргументов")
                continue
            count_str = fmt_num(len(cache.index))
            cap_str = fmt_num(cache.capacity)
            if len(cache.index) == 0:
                print(f"Список ({count_str} из {cap_str}): пусто")
            else:
                items = ", ".join(cache.keys_from_newest())
                print(f"Список ({count_str} из {cap_str}): {items}")

        else:
            print(f"ОШИБКА: неизвестная команда '{cmd}'")

def main(argv: list[str]) -> int:
    try:
        catalog_path, size, delay = parse_args(argv)
    except ArgError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 2

    try:
        catalog = load_catalog(catalog_path)
    except CatalogError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1

    cache = LRUCache(size)
    process_commands(catalog, cache, delay)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
