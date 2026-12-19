"""Справочник товаров с LRU-кэшем: python cache.py КАТАЛОГ [--size N] [--delay СЕК]."""
import io
import sys
import time
from collections import OrderedDict


def fail(message, code):
    print(f"Ошибка: {message}", file=sys.stderr)
    sys.exit(code)


def parse_args(argv):
    catalog = None
    size = 1000
    delay = 0.0
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("--size", "--delay"):
            if i + 1 >= len(argv):
                fail(f"у параметра {arg} нет значения", 2)
            value = argv[i + 1]
            i += 2
            if arg == "--size":
                try:
                    size = int(value)
                except ValueError:
                    fail(f"--size: неверное значение «{value}», нужно целое число больше 0", 2)
                if size <= 0:
                    fail(f"--size: значение должно быть больше 0, получено {size}", 2)
            else:
                try:
                    delay = float(value)
                except ValueError:
                    fail(f"--delay: неверное значение «{value}», нужно число не меньше 0", 2)
                if not delay >= 0 or delay == float("inf"):
                    fail(f"--delay: значение должно быть числом не меньше 0, получено «{value}»", 2)
        elif arg.startswith("--") and len(arg) > 2:
            fail(f"неизвестный параметр {arg}", 2)
        else:
            if catalog is not None:
                fail(f"лишний аргумент «{arg}»: каталог уже указан ({catalog})", 2)
            catalog = arg
            i += 1
    if catalog is None:
        fail("не указан файл каталога. Использование: cache.py КАТАЛОГ [--size N] [--delay СЕК]", 2)
    return catalog, size, delay


def load_catalog(path):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        fail(f"файл каталога не найден: {path}", 1)
    except UnicodeDecodeError:
        fail(f"файл каталога {path} не в кодировке UTF-8", 1)
    except OSError as e:
        fail(f"не удалось прочитать файл каталога {path}: {e.strerror or e}", 1)
    catalog = {}
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        if ";" not in line:
            fail(f"строка {number}: нет разделителя «;» (нужно «артикул; товар»)", 1)
        key, value = line.split(";", 1)
        key, value = key.strip(), value.strip()
        if not key:
            fail(f"строка {number}: пустой артикул", 1)
        if not value:
            fail(f"строка {number}: пустое название товара у артикула {key}", 1)
        if key in catalog:
            fail(f"строка {number}: артикул {key} уже встречался в каталоге", 1)
        catalog[key] = value
    return catalog


def fmt(n):
    return f"{n:,}".replace(",", " ")


def main():
    catalog_path, size, delay = parse_args(sys.argv[1:])
    catalog = load_catalog(catalog_path)

    stdin = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8", errors="replace", newline="\n")
    stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", newline="\n")
    out = stdout.write

    cache = OrderedDict()  # последний элемент - самый свежий

    def store(key, value):
        if key in cache:
            cache.move_to_end(key)
        elif len(cache) >= size:
            cache.popitem(last=False)
        cache[key] = value

    def error(text):
        out(f"ОШИБКА: {text}\n")

    for raw in stdin:
        line = raw.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        cmd = parts[0]
        rest = parts[1].strip() if len(parts) > 1 else ""

        if cmd == "get":
            if not rest:
                error("команда get требует артикул")
            elif rest in cache:
                cache.move_to_end(rest)
                out(f'{rest}: "{cache[rest]}"\n')
            else:
                if delay:
                    time.sleep(delay)
                if rest in catalog:
                    store(rest, catalog[rest])
                    out(f'{rest}: "{catalog[rest]}"\n')
                else:
                    out(f"{rest}: [товар не найден]\n")
        elif cmd == "put":
            if ";" not in rest:
                error("команда put: нужен формат «put артикул; товар»")
            else:
                key, value = rest.split(";", 1)
                key, value = key.strip(), value.strip()
                if not key:
                    error("команда put: пустой артикул")
                elif not value:
                    error("команда put: не указан товар")
                else:
                    store(key, value)
                    out(f"{key}: сохранено\n")
        elif cmd == "del":
            if not rest:
                error("команда del требует артикул")
            elif rest in cache:
                del cache[rest]
                out(f"{rest}: удалено\n")
            else:
                out(f"{rest}: в кэше нет\n")
        elif cmd == "list":
            if rest:
                error("команда list не принимает аргументов")
            elif cache:
                out(f"Список ({fmt(len(cache))} из {fmt(size)}): " + ", ".join(reversed(cache)) + "\n")
            else:
                out(f"Список (0 из {fmt(size)}): пусто\n")
        else:
            error(f"неизвестная команда «{cmd}»")
    stdout.flush()


if __name__ == "__main__":
    main()
