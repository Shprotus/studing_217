import sys
import time

MAX_LOAD = 0.7
_STATE_EMPTY = 0
_STATE_USED = 1
_STATE_DELETED = 2


def report_fail(msg: str, code: int = 1) -> None:
    print(f"Ошибка: {msg}", file=sys.stderr)
    sys.exit(code)


def format_space_int(num: int) -> str:
    return f"{num:,}".replace(",", " ")


class CacheEntry:
    __slots__ = ("sku", "title", "prev", "next")

    def __init__(self, sku: str = "", title: str = "") -> None:
        self.sku = sku
        self.title = title
        self.prev: CacheEntry | None = None
        self.next: CacheEntry | None = None


class LinearProbeMap:
    def __init__(self, initial_cap: int = 32) -> None:
        self.capacity = max(32, initial_cap)
        self.states = [_STATE_EMPTY] * self.capacity
        self.keys: list[str] = [""] * self.capacity
        self.values: list[object] = [None] * self.capacity
        self.count = 0
        self.occupied = 0

    def _expand(self) -> None:
        old_states = self.states
        old_keys = self.keys
        old_values = self.values

        self.capacity *= 2
        self.states = [_STATE_EMPTY] * self.capacity
        self.keys = [""] * self.capacity
        self.values = [None] * self.capacity
        self.count = 0
        self.occupied = 0

        for i in range(len(old_states)):
            if old_states[i] == _STATE_USED:
                self.put(old_keys[i], old_values[i])

    def get(self, key: str) -> object | None:
        idx = hash(key) % self.capacity
        for _ in range(self.capacity):
            st = self.states[idx]
            if st == _STATE_EMPTY:
                return None
            if st == _STATE_USED and self.keys[idx] == key:
                return self.values[idx]
            idx = (idx + 1) % self.capacity
        return None

    def put(self, key: str, val: object) -> None:
        if self.occupied >= self.capacity * MAX_LOAD:
            self._expand()

        idx = hash(key) % self.capacity
        tombstone = -1

        for _ in range(self.capacity):
            st = self.states[idx]
            if st == _STATE_EMPTY:
                target = tombstone if tombstone != -1 else idx
                self.states[target] = _STATE_USED
                self.keys[target] = key
                self.values[target] = val
                self.count += 1
                if tombstone == -1:
                    self.occupied += 1
                return
            if st == _STATE_DELETED:
                if tombstone == -1:
                    tombstone = idx
            elif self.keys[idx] == key:
                self.values[idx] = val
                return
            idx = (idx + 1) % self.capacity

    def remove(self, key: str) -> bool:
        idx = hash(key) % self.capacity
        for _ in range(self.capacity):
            st = self.states[idx]
            if st == _STATE_EMPTY:
                return False
            if st == _STATE_USED and self.keys[idx] == key:
                self.states[idx] = _STATE_DELETED
                self.values[idx] = None
                self.count -= 1
                return True
            idx = (idx + 1) % self.capacity
        return False


class ItemLRUCache:
    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self.index = LinearProbeMap(min(capacity * 2, 2048))
        self.head = CacheEntry()
        self.tail = CacheEntry()
        self.head.next = self.tail
        self.tail.prev = self.head

    def _unlink(self, node: CacheEntry) -> None:
        if node.prev:
            node.prev.next = node.next
        if node.next:
            node.next.prev = node.prev

    def _push_head(self, node: CacheEntry) -> None:
        node.prev = self.head
        node.next = self.head.next
        if self.head.next:
            self.head.next.prev = node
        self.head.next = node

    def get(self, sku: str) -> str | None:
        node = self.index.get(sku)
        if not isinstance(node, CacheEntry):
            return None
        self._unlink(node)
        self._push_head(node)
        return node.title

    def put(self, sku: str, title: str) -> None:
        node = self.index.get(sku)
        if isinstance(node, CacheEntry):
            node.title = title
            self._unlink(node)
            self._push_head(node)
            return

        if self.index.count >= self.capacity:
            victim = self.tail.prev
            if victim and victim is not self.head:
                self._unlink(victim)
                self.index.remove(victim.sku)

        fresh = CacheEntry(sku, title)
        self._push_head(fresh)
        self.index.put(sku, fresh)

    def delete(self, sku: str) -> bool:
        node = self.index.get(sku)
        if not isinstance(node, CacheEntry):
            return False
        self._unlink(node)
        self.index.remove(sku)
        return True

    def list_recent(self) -> list[str]:
        items: list[str] = []
        cur = self.head.next
        while cur and cur is not self.tail:
            items.append(cur.sku)
            cur = cur.next
        return items


def parse_cli(args: list[str]) -> tuple[str, int, float]:
    cat_file: str | None = None
    limit = 1000
    delay = 0.0
    idx = 0

    while idx < len(args):
        token = args[idx]
        if token == "--size":
            if idx + 1 >= len(args):
                report_fail("не указано значение для --size", code=2)
            try:
                limit = int(args[idx + 1])
            except ValueError:
                report_fail("параметр --size должен быть целым числом", code=2)
            if limit <= 0:
                report_fail("параметр --size должен быть больше 0", code=2)
            idx += 2
        elif token.startswith("--size="):
            try:
                limit = int(token.split("=", 1)[1])
            except ValueError:
                report_fail("параметр --size должен быть целым числом", code=2)
            if limit <= 0:
                report_fail("параметр --size должен быть больше 0", code=2)
            idx += 1
        elif token == "--delay":
            if idx + 1 >= len(args):
                report_fail("не указано значение для --delay", code=2)
            try:
                delay = float(args[idx + 1])
            except ValueError:
                report_fail("параметр --delay должен быть числом", code=2)
            if delay < 0:
                report_fail("параметр --delay не может быть отрицательным", code=2)
            idx += 2
        elif token.startswith("--delay="):
            try:
                delay = float(token.split("=", 1)[1])
            except ValueError:
                report_fail("параметр --delay должен быть числом", code=2)
            if delay < 0:
                report_fail("параметр --delay не может быть отрицательным", code=2)
            idx += 1
        elif token.startswith("-"):
            report_fail(f"неизвестный параметр «{token}»", code=2)
        else:
            if cat_file is not None:
                report_fail("указано слишком много файлов каталога", code=2)
            cat_file = token
            idx += 1

    if cat_file is None:
        report_fail("не указан файл каталога", code=2)
    return cat_file, limit, delay


def read_catalog_table(filepath: str) -> LinearProbeMap:
    try:
        with open(filepath, "rb") as f:
            raw = f.read()
    except OSError as exc:
        report_fail(f"не удалось открыть каталог «{filepath}»: {exc.strerror or exc}")

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        report_fail("файл каталога должен быть в кодировке UTF-8")

    catalog_map = LinearProbeMap(128)
    for row_num, line in enumerate(text.splitlines(), start=1):
        clean = line.strip()
        if not clean or clean.startswith("#"):
            continue
        if ";" not in clean:
            continue
        sku_raw, title_raw = clean.split(";", 1)
        sku = sku_raw.strip()
        title = title_raw.strip()
        if not sku:
            report_fail(f"строка {row_num}: пустой артикул")
        catalog_map.put(sku, title)

    return catalog_map


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    cat_file, limit, delay = parse_cli(sys.argv[1:])
    catalog = read_catalog_table(cat_file)
    cache = ItemLRUCache(limit)

    try:
        commands_text = sys.stdin.buffer.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        report_fail("входной поток должен быть в кодировке UTF-8")

    for line in commands_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue

        tokens = stripped.split(" ", 1)
        op = tokens[0]

        if op == "list":
            if len(tokens) > 1 and tokens[1].strip():
                print("ОШИБКА: команда list не принимает аргументов")
                continue
            keys = cache.list_recent()
            lim_txt = format_space_int(limit)
            if not keys:
                print(f"Список (0 из {lim_txt}): пусто")
            else:
                print(f"Список ({format_space_int(len(keys))} из {lim_txt}): {', '.join(keys)}")

        elif op == "get":
            if len(tokens) < 2 or not tokens[1].strip():
                print("ОШИБКА: пустой артикул")
                continue
            sku = tokens[1].strip()
            found = cache.get(sku)
            if found is not None:
                print(f'{sku}: "{found}"')
            else:
                if delay > 0:
                    time.sleep(delay)
                from_src = catalog.get(sku)
                if isinstance(from_src, str):
                    cache.put(sku, from_src)
                    print(f'{sku}: "{from_src}"')
                else:
                    print(f"{sku}: [товар не найден]")

        elif op == "put":
