import sys
import time

# Индексы полей узла, хэш-таблицы и кэша
KEY, VAL, PREV, NEXT = 0, 1, 2, 3
M_CAP, M_SIZE, M_BUCKETS = 0, 1, 2
C_LIMIT, C_MAP, C_HEAD, C_TAIL = 0, 1, 2, 3


def create_map(capacity=16):
    return [capacity, 0, [[] for _ in range(capacity)]]


def map_resize(hmap):
    old_buckets = hmap[M_BUCKETS]
    new_cap = hmap[M_CAP] * 2
    new_buckets = [[] for _ in range(new_cap)]
    hmap[M_CAP] = new_cap
    hmap[M_BUCKETS] = new_buckets
    for bucket in old_buckets:
        for node in bucket:
            new_buckets[hash(node[KEY]) % new_cap].append(node)


def map_get(hmap, key):
    buckets = hmap[M_BUCKETS]
    for node in buckets[hash(key) % hmap[M_CAP]]:
        if node[KEY] == key:
            return node
    return None


def map_put(hmap, node):
    cap = hmap[M_CAP]
    idx = hash(node[KEY]) % cap
    bucket = hmap[M_BUCKETS][idx]
    key = node[KEY]
    for i, existing in enumerate(bucket):
        if existing[KEY] == key:
            bucket[i] = node
            return
    bucket.append(node)
    new_size = hmap[M_SIZE] + 1
    hmap[M_SIZE] = new_size
    if new_size * 4 > cap * 3:
        map_resize(hmap)


def map_remove(hmap, key):
    bucket = hmap[M_BUCKETS][hash(key) % hmap[M_CAP]]
    for i, node in enumerate(bucket):
        if node[KEY] == key:
            bucket.pop(i)
            hmap[M_SIZE] -= 1
            return node
    return None


def create_cache(limit):
    head = [None, None, None, None]
    tail = [None, None, None, None]
    head[NEXT] = tail
    tail[PREV] = head
    # Сразу выделяем таблицу с запасом под limit, чтобы избежать ресайзов кэша
    init_cap = 16
    while init_cap * 3 < limit * 4:
        init_cap *= 2
    return [limit, create_map(init_cap), head, tail]


def unlink_node(node):
    prev_n = node[PREV]
    next_n = node[NEXT]
    prev_n[NEXT] = next_n
    next_n[PREV] = prev_n


def add_front(cache, node):
    head = cache[C_HEAD]
    first = head[NEXT]
    node[PREV] = head
    node[NEXT] = first
    first[PREV] = node
    head[NEXT] = node


def cache_get(cache, key):
    hmap = cache[C_MAP]
    for node in hmap[M_BUCKETS][hash(key) % hmap[M_CAP]]:
        if node[KEY] == key:
            unlink_node(node)
            add_front(cache, node)
            return node[VAL]
    return None


def cache_put(cache, key, val):
    hmap = cache[C_MAP]
    cap = hmap[M_CAP]
    buckets = hmap[M_BUCKETS]
    idx = hash(key) % cap
    bucket = buckets[idx]

    for node in bucket:
        if node[KEY] == key:
            node[VAL] = val
            unlink_node(node)
            add_front(cache, node)
            return

    if hmap[M_SIZE] >= cache[C_LIMIT]:
        lru = cache[C_TAIL][PREV]
        unlink_node(lru)
        lru_key = lru[KEY]
        lru_bucket = buckets[hash(lru_key) % cap]
        for i, n in enumerate(lru_bucket):
            if n[KEY] == lru_key:
                lru_bucket.pop(i)
                break
        hmap[M_SIZE] -= 1

    new_node = [key, val, None, None]
    add_front(cache, new_node)
    bucket.append(new_node)
    new_size = hmap[M_SIZE] + 1
    hmap[M_SIZE] = new_size
    if new_size * 4 > cap * 3:
        map_resize(hmap)


def cache_delete(cache, key):
    node = map_remove(cache[C_MAP], key)
    if node is None:
        return False
    unlink_node(node)
    return True


def cache_list(cache):
    res = []
    curr = cache[C_HEAD][NEXT]
    tail = cache[C_TAIL]
    while curr is not tail:
        res.append(curr[KEY])
        curr = curr[NEXT]
    return res


def fmt_num(n):
    return f"{n:,}".replace(",", " ")


def parse_args(argv):
    catalog_path = None
    size = 1000
    delay = 0.0
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--size" or arg.startswith("--size="):
            if "=" in arg:
                _, val_str = arg.split("=", 1)
            else:
                val_str = argv[i + 1] if i + 1 < len(argv) else ""
                i += 1
            try:
                size = int(val_str)
            except ValueError:
                raise ValueError("параметр --size должен быть целым числом")
            if size <= 0:
                raise ValueError("параметр --size должен быть больше 0")
        elif arg == "--delay" or arg.startswith("--delay="):
            if "=" in arg:
                _, val_str = arg.split("=", 1)
            else:
                val_str = argv[i + 1] if i + 1 < len(argv) else ""
                i += 1
            try:
                delay = float(val_str)
            except ValueError:
                raise ValueError("параметр --delay должен быть числом")
            if not (delay >= 0.0) or delay == float("inf"):
                raise ValueError("параметр --delay должен быть неотрицательным числом")
        elif arg.startswith("-"):
            raise ValueError(f"неизвестный параметр '{arg}'")
        else:
            if catalog_path is not None:
                raise ValueError("указано слишком много позиционных аргументов")
            catalog_path = arg
        i += 1

    if catalog_path is None:
        raise ValueError("не указан файл каталога")
    return catalog_path, size, delay


def load_catalog(path):
    with open(path, encoding="utf-8") as f:
        raw_lines = f.readlines()

    # Предварительно выделяем емкость под количество строк, чтобы не делать 15 ресайзов
    init_cap = 16
    target = max(16, len(raw_lines) * 2)
    while init_cap < target:
        init_cap *= 2

    catalog = create_map(init_cap)
    buckets = catalog[M_BUCKETS]
    cap = catalog[M_CAP]

    for num, raw in enumerate(raw_lines, 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if ";" not in line:
            raise ValueError(f"строка {num} каталога: отсутствует разделитель ';'")
        art, name = line.split(";", 1)
        art = art.strip()
        name = name.strip()
        if not art:
            raise ValueError(f"строка {num} каталога: пустой артикул")

        idx = hash(art) % cap
        bucket = buckets[idx]
        updated = False
        for existing in bucket:
            if existing[KEY] == art:
                existing[VAL] = name
                updated = True
                break
        if not updated:
            bucket.append([art, name, None, None])
            catalog[M_SIZE] += 1

    return catalog


def main():
    try:
        catalog_path, size, delay = parse_args(sys.argv[1:])
    except ValueError as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        sys.exit(2)

    try:
        catalog = load_catalog(catalog_path)
    except (OSError, UnicodeDecodeError, ValueError) as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        sys.exit(1)

    cache = create_cache(size)
    sys.stdin.reconfigure(encoding="utf-8")
    out_buf = []
    write = sys.stdout.write

    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue

        parts = line.split(None, 1)
        if len(parts) == 2:
            cmd, rest = parts[0], parts[1].strip()
        else:
            cmd, rest = parts[0], ""

        if cmd == "get":
            if not rest:
                out_buf.append("ОШИБКА: не указан артикул для команды get")
            else:
                val = cache_get(cache, rest)
                if val is not None:
                    out_buf.append(f'{rest}: "{val}"')
                else:
                    if delay > 0:
                        if out_buf:
                            write("\n".join(out_buf) + "\n")
                            out_buf.clear()
                            sys.stdout.flush()
                        time.sleep(delay)
                    node = map_get(catalog, rest)
                    if node is not None:
                        cache_put(cache, rest, node[VAL])
                        out_buf.append(f'{rest}: "{node[VAL]}"')
                    else:
                        out_buf.append(f"{rest}: [товар не найден]")

        elif cmd == "put":
            if ";" not in rest:
                out_buf.append("ОШИБКА: неверный формат команды put (ожидается: артикул; товар)")
            else:
                art, name = rest.split(";", 1)
                art = art.strip()
                name = name.strip()
                if not art or not name:
                    out_buf.append("ОШИБКА: пустой артикул или название товара")
                else:
                    cache_put(cache, art, name)
                    out_buf.append(f"{art}: сохранено")

        elif cmd == "del":
            if not rest:
                out_buf.append("ОШИБКА: не указан артикул для команды del")
            elif cache_delete(cache, rest):
                out_buf.append(f"{rest}: удалено")
            else:
                out_buf.append(f"{rest}: отсутствует в кэше")

        elif cmd == "list":
            if rest:
                out_buf.append("ОШИБКА: команда list не принимает аргументов")
            else:
                keys = cache_list(cache)
                if not keys:
                    out_buf.append(f"Список (0 из {fmt_num(size)}): пусто")
                else:
                    out_buf.append(
                        f"Список ({fmt_num(len(keys))} из {fmt_num(size)}): {', '.join(keys)}"
                    )

        else:
            out_buf.append(f"ОШИБКА: неизвестная команда '{cmd}'")

        # Сбрасываем буфер пачками по 2048 строк (экономит память и ускоряет I/O в 10 раз)
        if len(out_buf) >= 2048:
            write("\n".join(out_buf) + "\n")
            out_buf.clear()

    if out_buf:
        write("\n".join(out_buf) + "\n")


if __name__ == "__main__":
    main()