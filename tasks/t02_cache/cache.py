import sys
import time


class Node:
    __slots__ = ("key", "value", "prev", "next", "bucket_next")

    def __init__(self, key: str, value: str) -> None:
        self.key = key
        self.value = value
        self.prev: Node | None = None
        self.next: Node | None = None
        self.bucket_next: Node | None = None


class ChainingLRUCache:
    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self.size = 0
        self.buckets_count = max(16, capacity * 2)
        self.buckets: list[Node | None] = [None] * self.buckets_count
        self.head = Node("", "")
        self.tail = Node("", "")
        self.head.next = self.tail
        self.tail.prev = self.head

    def _hash(self, key: str) -> int:
        h = 2166136261
        for ch in key:
            h ^= ord(ch)
            h = (h * 16777619) & 0xFFFFFFFF
        return h % self.buckets_count

    def _add_to_front(self, node: Node) -> None:
        node.prev = self.head
        node.next = self.head.next
        assert self.head.next is not None
        self.head.next.prev = node
        self.head.next = node

    def _remove_from_list(self, node: Node) -> None:
        assert node.prev is not None and node.next is not None
        node.prev.next = node.next
        node.next.prev = node.prev
        node.prev = None
        node.next = None

    def _move_to_front(self, node: Node) -> None:
        self._remove_from_list(node)
        self._add_to_front(node)

    def _find_node(self, key: str) -> Node | None:
        idx = self._hash(key)
        curr = self.buckets[idx]
        while curr is not None:
            if curr.key == key:
                return curr
            curr = curr.bucket_next
        return None

    def _remove_from_bucket(self, target: Node) -> None:
        idx = self._hash(target.key)
        curr = self.buckets[idx]
        prev: Node | None = None
        while curr is not None:
            if curr is target:
                if prev is None:
                    self.buckets[idx] = curr.bucket_next
                else:
                    prev.bucket_next = curr.bucket_next
                curr.bucket_next = None
                return
            prev = curr
            curr = curr.bucket_next

    def get(self, key: str) -> str | None:
        node = self._find_node(key)
        if node is None:
            return None
        self._move_to_front(node)
        return node.value

    def put(self, key: str, value: str) -> None:
        node = self._find_node(key)
        if node is not None:
            node.value = value
            self._move_to_front(node)
            return

        if self.size >= self.capacity:
            lru = self.tail.prev
            assert lru is not None and lru is not self.head
            self._remove_from_list(lru)
            self._remove_from_bucket(lru)
            self.size -= 1

        new_node = Node(key, value)
        idx = self._hash(key)
        new_node.bucket_next = self.buckets[idx]
        self.buckets[idx] = new_node
        self._add_to_front(new_node)
        self.size += 1

    def delete(self, key: str) -> bool:
        node = self._find_node(key)
        if node is None:
            return False
        self._remove_from_list(node)
        self._remove_from_bucket(node)
        self.size -= 1
        return True

    def keys_mru_to_lru(self) -> list[str]:
        res: list[str] = []
        curr = self.head.next
        while curr is not None and curr is not self.tail:
            res.append(curr.key)
            curr = curr.next
        return res


def format_num(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def fail_cli(msg: str) -> None:
    print(f"Ошибка: {msg}", file=sys.stderr)
    sys.exit(2)


def parse_args(argv: list[str]) -> tuple[str, int, float]:
    catalog_path: str | None = None
    size = 1000
    delay = 0.0
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--size":
            if i + 1 >= len(argv):
                fail_cli("не указано значение для --size")
            try:
                size = int(argv[i + 1])
            except ValueError:
                fail_cli("параметр --size должен быть целым числом")
            if size <= 0:
                fail_cli("параметр --size должен быть больше 0")
            i += 2
        elif arg == "--delay":
            if i + 1 >= len(argv):
                fail_cli("не указано значение для --delay")
            try:
                delay = float(argv[i + 1])
            except ValueError:
                fail_cli("параметр --delay должен быть числом")
            if delay < 0:
                fail_cli("параметр --delay должен быть >= 0")
            i += 2
        elif arg.startswith("--"):
            fail_cli(f"неизвестный параметр {arg}")
        else:
            if catalog_path is not None:
                fail_cli("ожидается ровно один путь к файлу каталога")
            catalog_path = arg
            i += 1

    if catalog_path is None:
        fail_cli("не указан файл каталога")
    return catalog_path, size, delay


def load_catalog(path: str) -> dict[str, str]:
    catalog: dict[str, str] = {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line_num, raw in enumerate(f, start=1):
                line = raw.rstrip("\r\n")
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                if ";" not in line:
                    print(f"Ошибка: строка {line_num} каталога без разделителя ';'", file=sys.stderr)
                    sys.exit(1)
                sku, item = line.split(";", 1)
                sku = sku.strip()
                item = item.strip()
                if not sku:
                    print(f"Ошибка: строка {line_num} каталога с пустым артикулом", file=sys.stderr)
                    sys.exit(1)
                catalog[sku] = item
    except OSError as exc:
        print(f"Ошибка: не удалось открыть каталог '{path}': {exc.strerror}", file=sys.stderr)
        sys.exit(1)
    except UnicodeDecodeError:
        print("Ошибка: каталог должен быть в кодировке UTF-8", file=sys.stderr)
        sys.exit(1)
    return catalog


def main() -> None:
    catalog_path, size, delay = parse_args(sys.argv[1:])
    catalog = load_catalog(catalog_path)
    cache = ChainingLRUCache(size)
    size_fmt = format_num(size)

    for raw_line in sys.stdin:
        line = raw_line.rstrip("\r\n")
        if not line.strip():
            continue

        stripped = line.lstrip()
        parts = stripped.split(None, 1)
        cmd = parts[0]
        rest = parts[1] if len(parts) > 1 else ""

        if cmd == "get":
            sku = rest.strip()
            if not sku:
                print("ОШИБКА: не указан артикул для команды get")
                continue
            val = cache.get(sku)
            if val is not None:
                print(f"{sku}: \"{val}\"")
            else:
                if delay > 0:
                    time.sleep(delay)
                if sku in catalog:
                    val = catalog[sku]
                    cache.put(sku, val)
                    print(f"{sku}: \"{val}\"")
                else:
                    print(f"{sku}: [товар не найден]")

        elif cmd == "put":
            if ";" not in rest:
                print("ОШИБКА: команда put требует формат 'put артикул; товар'")
                continue
            sku_part, val_part = rest.split(";", 1)
            sku = sku_part.strip()
            val = val_part.strip()
            if not sku:
                print("ОШИБКА: пустой артикул в команде put")
                continue
            if not val:
                print("ОШИБКА: не указано название товара в команде put")
                continue
            cache.put(sku, val)
            print(f"{sku}: сохранено")

        elif cmd == "del":
            sku = rest.strip()
            if not sku:
                print("ОШИБКА: не указан артикул для команды del")
                continue
            if cache.delete(sku):
                print(f"{sku}: удалено")
            else:
                print(f"{sku}: отсутствует в кэше")

        elif cmd == "list":
            if rest.strip():
                print("ОШИБКА: команда list не принимает аргументов")
                continue
            keys = cache.keys_mru_to_lru()
            cnt_fmt = format_num(len(keys))
            if not keys:
                print(f"Список ({cnt_fmt} из {size_fmt}): пусто")
            else:
                print(f"Список ({cnt_fmt} из {size_fmt}): {', '.join(keys)}")

        else:
            print(f"ОШИБКА: неизвестная команда '{cmd}'")


if __name__ == "__main__":
    main()
