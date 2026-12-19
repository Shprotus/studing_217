import heapq
import math
import random
import re
import sys
from collections import deque

OPTIONS = ["--cashiers", "--max-queue", "--close", "--seed", "--minutes", "--interval", "--service"]
NUMBER = r"(\d+\.?\d*|\.\d+)"


def to_number(text):
    if "_" in text:
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    if math.isnan(value) or math.isinf(value):
        return None
    return value


def parse_args(args):
    options = {}
    i = 0
    while i < len(args):
        name = args[i]
        if name not in OPTIONS:
            raise ValueError(f"неизвестный аргумент «{name}»")
        if i + 1 >= len(args):
            raise ValueError(f"у параметра {name} нет значения")
        if name in options:
            raise ValueError(f"параметр {name} указан дважды")
        options[name] = args[i + 1]
        i += 2

    cashiers = 3
    if "--cashiers" in options:
        text = options["--cashiers"]
        if not re.fullmatch(r"[0-9]+", text):
            raise ValueError(f"--cashiers: «{text}» - нужно целое число не меньше 0")
        cashiers = int(text)

    max_queue = 10
    if "--max-queue" in options:
        text = options["--max-queue"]
        if text == "none":
            max_queue = None
        elif re.fullmatch(r"[0-9]+", text):
            max_queue = int(text)
        else:
            raise ValueError(f"--max-queue: «{text}» - нужно целое число не меньше 0 или none")

    settings = {"cashiers": cashiers, "max_queue": max_queue, "seed": None, "close": None}

    if "--seed" in options:
        if "--close" in options:
            raise ValueError("--close нельзя использовать вместе с --seed")
        text = options["--seed"]
        if not re.fullmatch(r"-?[0-9]+", text):
            raise ValueError(f"--seed: «{text}» - нужно целое число")
        settings["seed"] = int(text)

        minutes = 720.0
        if "--minutes" in options:
            minutes = to_number(options["--minutes"])
            if minutes is None or minutes < 0:
                raise ValueError(f"--minutes: «{options['--minutes']}» - нужно число не меньше 0")
        interval = 0.5
        if "--interval" in options:
            interval = to_number(options["--interval"])
            if interval is None or interval <= 0:
                raise ValueError(f"--interval: «{options['--interval']}» - нужно число больше 0")
        low, high = 2.0, 5.0
        if "--service" in options:
            match = re.fullmatch(NUMBER + "-" + NUMBER, options["--service"])
            if not match:
                raise ValueError(f"--service: «{options['--service']}» - нужен вид МИН-МАКС, например 2-5")
            low, high = float(match.group(1)), float(match.group(2))
            if low <= 0 or high < low:
                raise ValueError(f"--service: «{options['--service']}» - нужно 0 < МИН <= МАКС")
        settings["minutes"] = minutes
        settings["interval"] = interval
        settings["low"] = low
        settings["high"] = high
        settings["close"] = minutes
    else:
        for name in ["--minutes", "--interval", "--service"]:
            if name in options:
                raise ValueError(f"{name} можно использовать только вместе с --seed")
        if "--close" in options:
            close = to_number(options["--close"])
            if close is None or close < 0:
                raise ValueError(f"--close: «{options['--close']}» - нужно число не меньше 0")
            settings["close"] = close
    return settings


def read_customers(text):
    customers = []
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2:
            raise ValueError(f"строка {number}: нужно два числа «приход обслуживание», а не «{line}»")
        arrival = to_number(parts[0])
        service = to_number(parts[1])
        if arrival is None:
            raise ValueError(f"строка {number}: «{parts[0]}» - не число")
        if service is None:
            raise ValueError(f"строка {number}: «{parts[1]}» - не число")
        if arrival < 0:
            raise ValueError(f"строка {number}: время прихода {parts[0]} меньше 0")
        if service <= 0:
            raise ValueError(f"строка {number}: время обслуживания {parts[1]} должно быть больше 0")
        customers.append((arrival, service))
    return customers


def make_customers(seed, minutes, interval, low, high):
    rng = random.Random(seed)
    customers = []
    moment = rng.expovariate(1 / interval)
    while moment < minutes:
        customers.append((moment, rng.uniform(low, high)))
        moment += rng.expovariate(1 / interval)
    return customers


def simulate(customers, cashiers, max_queue, close):
    customers = sorted(customers, key=lambda c: c[0])
    busy = []
    free = list(range(cashiers))
    queue = deque()
    served = [0] * cashiers
    work = [0.0] * cashiers
    waits = []
    services = []
    arrived = 0
    balked = 0
    longest = 0
    last_end = 0.0

    def start(cashier, begin, arrival, service):
        nonlocal last_end
        waits.append(begin - arrival)
        print(f"старт: кассир {cashier + 1}, время {begin}", file=sys.stderr)
        services.append(service)
        served[cashier] += 1
        work[cashier] += service
        end = begin + service
        last_end = max(last_end, end)
        heapq.heappush(busy, (end, cashier))

    def release(until):
        while busy and busy[0][0] <= until:
            end, cashier = heapq.heappop(busy)
            if queue:
                arrival, service = queue.popleft()
                start(cashier, end, arrival, service)
            else:
                heapq.heappush(free, cashier)

    for arrival, service in customers:
        if close is not None and arrival >= close:
            continue
        arrived += 1
        release(arrival)
        if free:
            start(heapq.heappop(free), arrival, arrival, service)
        elif cashiers > 0 and (max_queue is None or len(queue) < max_queue):
            queue.append((arrival, service))
            longest = max(longest, len(queue))
        else:
            balked += 1
            print(f"ушёл: время {arrival}", file=sys.stderr)
    release(math.inf)

    duration = last_end
    if close is not None:
        duration = max(duration, close)
    loads = []
    for i in range(cashiers):
        load = work[i] / duration if duration > 0 else 0
        loads.append([served[i], load])

    count = len(waits)
    return {
        "arrived": arrived,
        "served": count,
        "balked": balked,
        "avg_wait": sum(waits) / count if count else 0.0,
        "max_wait": max(waits) if count else 0.0,
        "min_wait": min(waits) if count else 0.0,
        "max_queue": longest,
        "avg_service": sum(services) / count if count else 0.0,
        "cashiers": loads,
    }


def whole(n):
    return f"{n:,}".replace(",", " ")


def minutes(x):
    return f"{x:,.1f}".replace(",", " ")


def people_word(n):
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return "человека"
    return "человек"


def customers_word(n):
    if n % 10 == 1 and n % 100 != 11:
        return "покупателя"
    return "покупателей"


def report(stats, seed=None):
    if seed is None:
        lines = ["Результаты симуляции:"]
    else:
        lines = [f"Результаты симуляции (семя: {seed}):"]
    lines += [
        "",
        "Общая статистика:",
        f"  Всего пришло покупателей: {whole(stats['arrived'])}",
        f"  Обслужено покупателей: {whole(stats['served'])}",
        f"  Ушло из-за длинной очереди: {whole(stats['balked'])}",
        "",
        "Время ожидания:",
        f"  Среднее время ожидания: {minutes(stats['avg_wait'])} мин",
        f"  Максимальное время ожидания: {minutes(stats['max_wait'])} мин",
        f"  Минимальное время ожидания: {minutes(stats['min_wait'])} мин",
        "",
        "Очередь:",
        f"  Максимальная длина очереди: {whole(stats['max_queue'])} {people_word(stats['max_queue'])}",
        f"  Среднее время обслуживания: {minutes(stats['avg_service'])} мин на покупателя",
        "",
        "Загрузка кассиров:",
    ]
    if not stats["cashiers"]:
        lines.append("  кассиров нет")
    for number, (served, load) in enumerate(stats["cashiers"], 1):
        percent = f"{load * 100:.0f}"
        lines.append(f"  Кассир {number}: обслужил {whole(served)} {customers_word(served)}, загрузка {percent}%")
    return lines


def write(stream, text):
    stream.buffer.write(text.encode("utf-8"))
    stream.buffer.flush()


def main():
    try:
        settings = parse_args(sys.argv[1:])
    except ValueError as error:
        write(sys.stderr, f"Ошибка: {error}\n")
        return 2

    if settings["seed"] is None:
        try:
            text = sys.stdin.buffer.read().decode("utf-8-sig")
            customers = read_customers(text)
        except UnicodeDecodeError:
            write(sys.stderr, "Ошибка: ввод не в кодировке UTF-8\n")
            return 1
        except ValueError as error:
            write(sys.stderr, f"Ошибка: {error}\n")
            return 1
    else:
        customers = make_customers(settings["seed"], settings["minutes"], settings["interval"],
                                   settings["low"], settings["high"])

    stats = simulate(customers, settings["cashiers"], settings["max_queue"], settings["close"])
    write(sys.stdout, "\n".join(report(stats, settings["seed"])) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
