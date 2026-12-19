import heapq
import math
import random
import sys
from collections import deque
from dataclasses import dataclass

class SimError(ValueError):
    """Ошибка во входных данных или параметрах (код 1)."""

class ArgError(ValueError):
    """Ошибка в аргументах командной строки (код 2)."""

@dataclass(frozen=True)
class Customer:
    arrival: float
    service: float
    order: int

def fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", " ")

def plural_people(n: int) -> str:
    rem100 = n % 100
    rem10 = n % 10
    if 11 <= rem100 <= 14:
        word = "человек"
    elif rem10 in (2, 3, 4):
        word = "человека"
    else:
        word = "человек"
    return f"{fmt_int(n)} {word}"

def plural_customers(n: int) -> str:
    rem100 = n % 100
    rem10 = n % 10
    if 11 <= rem100 <= 14:
        word = "покупателей"
    elif rem10 == 1:
        word = "покупателя"
    elif rem10 in (2, 3, 4):
        word = "покупателей"
    else:
        word = "покупателей"
    return f"{fmt_int(n)} {word}"

def parse_float(val: str, name: str) -> float:
    try:
        res = float(val)
    except ValueError as exc:
        raise ArgError(f"некорректное число для {name}: '{val}'") from exc
    if not math.isfinite(res):
        raise ArgError(f"некорректное число для {name}: '{val}'")
    return res

def parse_int(val: str, name: str) -> int:
    try:
        return int(val)
    except ValueError as exc:
        raise ArgError(f"некорректное целое число для {name}: '{val}'") from exc
def parse_args(argv: list[str]) -> dict[str, object]:
    cashiers = 3
    max_queue: int | None = 10
    close_time: float | None = None
    seed: int | None = None
    minutes = 720.0
    interval = 0.5
    srv_min = 2.0
    srv_max = 5.0
    seen_flags: set[str] = set()

    def mark_flag(name: str) -> None:
        if name in seen_flags:
            raise ArgError(f"повторный параметр {name}")
        seen_flags.add(name)

    i = 1
    while i < len(argv):
        arg = argv[i]

        def take_val() -> str:
            nonlocal i
            if "=" in arg:
                return arg.split("=", 1)[1]
            if i + 1 >= len(argv):
                raise ArgError(f"после {arg} ожидается значение")
            i += 1
            return argv[i]

        if arg == "--cashiers" or arg.startswith("--cashiers="):
            mark_flag("--cashiers")
            cashiers = parse_int(take_val(), "--cashiers")
            if cashiers < 0:
                raise ArgError("--cashiers должен быть >= 0")
        elif arg == "--max-queue" or arg.startswith("--max-queue="):
            mark_flag("--max-queue")
            raw = take_val()
            if raw.lower() == "none":
                max_queue = None
            else:
                max_queue = parse_int(raw, "--max-queue")
                if max_queue < 0:
                    raise ArgError("--max-queue должен быть >= 0 или none")
        elif arg == "--close" or arg.startswith("--close="):
            mark_flag("--close")
            close_time = parse_float(take_val(), "--close")
            if close_time < 0:
                raise ArgError("--close должен быть >= 0")
        elif arg == "--seed" or arg.startswith("--seed="):
            mark_flag("--seed")
            seed = parse_int(take_val(), "--seed")
        elif arg == "--minutes" or arg.startswith("--minutes="):
            mark_flag("--minutes")
            minutes = parse_float(take_val(), "--minutes")
            if minutes < 0:
                raise ArgError("--minutes должен быть >= 0")
        elif arg == "--interval" or arg.startswith("--interval="):
            mark_flag("--interval")
            interval = parse_float(take_val(), "--interval")
            if interval <= 0:
                raise ArgError("--interval должен быть > 0")
        elif arg == "--service" or arg.startswith("--service="):
            mark_flag("--service")
            raw = take_val()
            if "-" not in raw:
                raise ArgError("для --service ожидается диапазон МИН-МАКС")
            a, b = raw.split("-", 1)
            if not a or not b:
                raise ArgError("для --service ожидается диапазон МИН-МАКС")
            srv_min = parse_float(a, "--service")
            srv_max = parse_float(b, "--service")
            if srv_min <= 0 or srv_max < srv_min:
                raise ArgError("некорректный диапазон --service")
        else:
            raise ArgError(f"неизвестный параметр '{arg}'")
        i += 1

    if "--seed" not in seen_flags and (seen_flags & {"--minutes", "--interval", "--service"}):
        raise ArgError("параметры --minutes, --interval и --service допустимы только вместе с --seed")
    if "--seed" in seen_flags and "--close" in seen_flags:
        raise ArgError("параметр --close не используется вместе с --seed")

    return {
        "cashiers": cashiers,
        "max_queue": max_queue,
        "close_time": minutes if seed is not None else close_time,
        "seed": seed,
        "interval": interval,
        "srv_min": srv_min,
        "srv_max": srv_max,
    }


def read_customers(close_time: float | None) -> list[Customer]:
    customers: list[Customer] = []
    for line_num, raw in enumerate(sys.stdin, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2:
            raise SimError(f"строка {line_num}: ожидаются два числа (приход обслуживание)")
        try:
            arr = float(parts[0])
            srv = float(parts[1])
        except ValueError as exc:
            raise SimError(f"строка {line_num}: некорректные числа '{line}'") from exc
        if not math.isfinite(arr) or not math.isfinite(srv) or arr < 0 or srv <= 0:
            raise SimError(f"строка {line_num}: некорректное время прихода или обслуживания")
        if close_time is not None and arr >= close_time:
            continue
        customers.append(Customer(arr, srv, len(customers)))

    customers.sort(key=lambda c: (c.arrival, c.order))
    return customers


def generate_customers(
    seed: int,
    minutes: float,
    interval: float,
    srv_min: float,
    srv_max: float,
) -> list[Customer]:
    rng = random.Random(seed)
    customers: list[Customer] = []
    t = 0.0
    while True:
        t += rng.expovariate(1.0 / interval)
        if t >= minutes:
            break
        srv = rng.uniform(srv_min, srv_max)
        customers.append(Customer(t, srv, len(customers)))
    return customers

def simulate(
    customers: list[Customer],
    num_cashiers: int,
    max_queue: int | None,
    close_time: float | None,
) -> dict[str, object]:
    free_cashiers = list(range(num_cashiers))
    heapq.heapify(free_cashiers)
    busy_heap: list[tuple[float, int]] = []
    queue: deque[Customer] = deque()

    cashier_busy_time = [0.0] * num_cashiers
    cashier_served = [0] * num_cashiers

    arrived = len(customers)
    served = 0
    left_due_to_queue = 0
    wait_sum = 0.0
    wait_max = 0.0
    wait_min = math.inf
    service_sum = 0.0
    max_q_len = 0
    last_finish = 0.0

    def release_until(limit_time: float) -> None:
        nonlocal served, last_finish
        while busy_heap and busy_heap[0][0] <= limit_time:
            finish_t, c_idx = heapq.heappop(busy_heap)
            if finish_t > last_finish:
                last_finish = finish_t
            if queue:
                nxt = queue.popleft()
                wait = finish_t - nxt.arrival
                nonlocal wait_sum, wait_max, wait_min, service_sum
                wait_sum += wait
                if wait > wait_max:
                    wait_max = wait
                if wait < wait_min:
                    wait_min = wait
                service_sum += nxt.service
                served += 1
                cashier_busy_time[c_idx] += nxt.service
                cashier_served[c_idx] += 1
                heapq.heappush(busy_heap, (finish_t + nxt.service, c_idx))
            else:
                heapq.heappush(free_cashiers, c_idx)

    for cust in customers:
        release_until(cust.arrival)
        if free_cashiers:
            c_idx = heapq.heappop(free_cashiers)
            if 0.0 > wait_max:
                wait_max = 0.0
            if 0.0 < wait_min:
                wait_min = 0.0
            service_sum += cust.service
            served += 1
            cashier_busy_time[c_idx] += cust.service
            cashier_served[c_idx] += 1
            heapq.heappush(busy_heap, (cust.arrival + cust.service, c_idx))
        else:
            if num_cashiers == 0 or (max_queue is not None and len(queue) >= max_queue):
                left_due_to_queue += 1
            else:
                queue.append(cust)
                if len(queue) > max_q_len:
                    max_q_len = len(queue)

    release_until(math.inf)

    if served == 0:
        avg_wait = 0.0
        max_wait = 0.0
        min_wait = 0.0
        avg_service = 0.0
    else:
        avg_wait = wait_sum / served
        max_wait = wait_max
        min_wait = 0.0 if math.isinf(wait_min) else wait_min
        avg_service = service_sum / served

    duration = max(close_time or 0.0, last_finish)
    loads: list[int] = []
    for b_time in cashier_busy_time:
        if duration <= 0:
            loads.append(0)
        else:
            loads.append(int(f"{(b_time / duration) * 100:.0f}"))

    return {
        "arrived": arrived,
        "served": served,
        "left": left_due_to_queue,
        "avg_wait": avg_wait,
        "max_wait": max_wait,
        "min_wait": min_wait,
        "max_q_len": max_q_len,
        "avg_service": avg_service,
        "cashier_served": cashier_served,
        "loads": loads,
    }

def format_report(stats: dict[str, object], seed: int | None) -> str:
    header = (
        f"Результаты симуляции (семя: {seed}):"
        if seed is not None
        else "Результаты симуляции:"
    )
    lines = [
        header,
        "",
        "Общая статистика:",
        f"  Всего пришло покупателей: {fmt_int(stats['arrived'])}",  
        f"  Обслужено покупателей: {fmt_int(stats['served'])}",  
        f"  Ушло из-за длинной очереди: {fmt_int(stats['left'])}",  
        "",
        "Время ожидания:",
        f"  Среднее время ожидания: {stats['avg_wait']:.1f} мин",
        f"  Максимальное время ожидания: {stats['max_wait']:.1f} мин",
        f"  Минимальное время ожидания: {stats['min_wait']:.1f} мин",
        "",
        "Очередь:",
        f"  Максимальная длина очереди: {plural_people(stats['max_q_len'])}",  
        f"  Среднее время обслуживания: {stats['avg_service']:.1f} мин на покупателя",
        "",
        "Загрузка кассиров:",
    ]

    c_served: list[int] = stats["cashier_served"]  
    loads: list[int] = stats["loads"]  
    if not c_served:
        lines.append("  кассиров нет")
    else:
        for idx, (cnt, load) in enumerate(zip(c_served, loads), start=1):
            lines.append(f"  Кассир {idx}: обслужил {plural_customers(cnt)}, загрузка {load}%")

    return "\n".join(lines)

def main(argv: list[str]) -> int:
    try:
        cfg = parse_args(argv)
    except ArgError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 2

    try:
        seed = cfg["seed"]
        close_time = cfg["close_time"]
        if seed is not None:
            customers = generate_customers(
                seed,  
                close_time,  
                cfg["interval"],  
                cfg["srv_min"],  
                cfg["srv_max"],  
            )
        else:
            customers = read_customers(close_time)  
    except SimError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1

    stats = simulate(
        customers,
        cfg["cashiers"],  
        cfg["max_queue"],  
        close_time,  
    )
    print(format_report(stats, seed))  
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
# Проверка расчёта загрузки кассиров
