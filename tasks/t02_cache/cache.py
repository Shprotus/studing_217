import sys
import time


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


class BucketHashMap:
    def __init__(self, initial_cap: int = 32) -> None:
        self.buckets: list[list[tuple[str, object]]] = [[] for _ in range(max(32, initial_cap))]
        self.count = 0

    def _expand(self) -> None:
        old = self.buckets
        self.buckets = [[] for _ in range(len(old) * 2)]
        for chain in old:
            for k, val in chain:
                self.buckets[hash(k) % len(self.buckets)].append((k, val))

    def get(self, key: str) -> object | None:
        chain = self.buckets[hash(key) % len(self.buckets)]
        for k, val in chain:
            if k == key:
                return val
        return None

    def put(self, key: str, val: object) -> None:
        if self.count >= len(self.buckets) * 0.75:
            self._expand()
        chain = self.buckets[hash(key) % len(self.buckets)]
        for i, (k, _) in enumerate(chain):
            if k == key:
                chain[i] = (key, val)
                return
        chain.append((key, val))
        self.count += 1

    def remove(self, key: str) -> bool:
        chain = self.buckets[hash(key) % len(self.buckets)]
        for i, (k, _) in enumerate(chain):
            if k == key:
                chain.pop(i)
                self.count -= 1
                return True
        return False


class ItemLRUCache:
    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self.index = BucketHashMap(min(capacity * 2, 2048))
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


def read_catalog_table(filepath: str) -> BucketHashMap:
    try:
        with open(filepath, "rb") as f:
            raw = f.read()
    except OSError as exc:
        report_fail(f"не удалось открыть каталог «{filepath}»: {exc.strerror or exc}")

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        report_fail("файл каталога должен быть в кодировке UTF-8")

    catalog_map = BucketHashMap(128)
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
            if len(tokens) < 2 or ";" not in tokens[1]:
                print("ОШИБКА: требуется «артикул; товар»")
                continue
            k_raw, v_raw = tokens[1].split(";", 1)
            sku = k_raw.strip()
            title = v_raw.strip()
            if not sku or not title:
                print("ОШИБКА: требуется «артикул; товар»")
                continue
            cache.put(sku, title)
            print(f"{sku}: сохранено")

        elif op == "del":
            if len(tokens) < 2 or not tokens[1].strip():
                print("ОШИБКА: пустой артикул")
                continue
            sku = tokens[1].strip()
            if cache.delete(sku):
                print(f"{sku}: удалено")
            else:
                print(f"{sku}: не найден в кэше")

        else:
            print(f"ОШИБКА: неизвестная команда «{op}»")


if __name__ == "__main__":
    main()
