"""Задача 4. Симулятор очереди в магазине."""

import heapq
import math
import re
import sys
import random

SERVICE_RE = re.compile(r"^([0-9]+(?:\.[0-9]+)?)-([0-9]+(?:\.[0-9]+)?)$")


class ArgError(Exception):
    """Неверные аргументы командной строки."""


class DataError(Exception):
    """Ошибка в исходных данных."""


def group_digits(number):
    """Целое число с пробелами между разрядами."""
    return f"{number:,}".replace(",", " ")


def plural_people(number):
    """Слово «человек» в нужной форме."""
    if number % 10 == 1 and number % 100 != 11:
        return "человек"
    if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        return "человека"
    return "человек"


def plural_buyers(number):
    """Слово «покупатель» после глагола «обслужил»."""
    if number % 10 == 1 and number % 100 != 11:
        return "покупателя"
    return "покупателей"


def parse_non_negative_int(text, option):
    if not text or not text.isdigit():
        raise ArgError(f"параметр {option} должен быть целым числом не меньше нуля")
    return int(text)


def parse_number(text, option, positive=False, non_negative=True):
    try:
        value = float(text)
    except ValueError:
        raise ArgError(f"параметр {option} должен быть числом")
    if not math.isfinite(value):
        raise ArgError(f"параметр {option} должен быть конечным числом")
    if positive and value <= 0:
        raise ArgError(f"параметр {option} должен быть больше нуля")
    if non_negative and value < 0:
        raise ArgError(f"параметр {option} не может быть отрицательным")
    return value


def parse_args(argv):
    """Разбирает аргументы командной строки."""
    options = {}
    i = 0
    positional = []
    known = {"--cashiers", "--max-queue", "--close", "--seed", "--minutes", "--interval", "--service"}
    while i < len(argv):
        token = argv[i]
        if not token.startswith("--"):
            positional.append(token)
            i += 1
            continue
        if token not in known:
            raise ArgError(f"неизвестный параметр {token}")
        if token in options:
            raise ArgError(f"параметр {token} указан несколько раз")
        if i + 1 >= len(argv):
            raise ArgError(f"у параметра {token} нет значения")
        value = argv[i + 1]
        if value.startswith("--") and value not in ("--",):
            raise ArgError(f"у параметра {token} нет значения")
        options[token] = value
        i += 2
    if positional:
        raise ArgError("лишние аргументы командной строки")

    result = {
        "cashiers": 3,
        "max_queue": 10,
        "close": None,
        "seed": None,
        "minutes": 720.0,
        "interval": 0.5,
        "service": (2.0, 5.0),
    }
    if "--cashiers" in options:
        result["cashiers"] = parse_non_negative_int(options["--cashiers"], "--cashiers")
    if "--max-queue" in options:
        text = options["--max-queue"]
        if text.lower() == "none":
            result["max_queue"] = None
        else:
            result["max_queue"] = parse_non_negative_int(text, "--max-queue")
    if "--seed" in options:
        text = options["--seed"]
        try:
            result["seed"] = int(text)
        except ValueError:
            raise ArgError("параметр --seed должен быть целым числом")
    if result["seed"] is not None:
        if "--close" in options:
            raise ArgError("параметр --close используется только при чтении покупателей из ввода")
        if "--minutes" in options:
            result["minutes"] = parse_number(options["--minutes"], "--minutes")
        if "--interval" in options:
            result["interval"] = parse_number(options["--interval"], "--interval", positive=True)
        if "--service" in options:
            text = options["--service"]
            match = SERVICE_RE.match(text)
            if not match:
                raise ArgError("параметр --service должен иметь вид МИН-МАКС")
            low, high = float(match.group(1)), float(match.group(2))
            if low <= 0 or low > high:
                raise ArgError("в параметре --service минимальное время должно быть больше нуля и не больше максимального")
            result["service"] = (low, high)
    else:
        if "--minutes" in options or "--interval" in options or "--service" in options:
            raise ArgError("параметры --minutes, --interval и --service используются только в режиме случайного потока")
        if "--close" in options:
            result["close"] = parse_number(options["--close"], "--close")
    return result


def read_customers(stream):
    """Читает список покупателей из стандартного ввода."""
    customers = []
    for line_no, raw in enumerate(stream, 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2:
            raise DataError(f"строка {line_no}: ожидается два числа через пробел")
        try:
            arrival = float(parts[0])
            service = float(parts[1])
        except ValueError:
            raise DataError(f"строка {line_no}: не удалось прочитать числа")
        if not math.isfinite(arrival) or not math.isfinite(service):
            raise DataError(f"строка {line_no}: числа должны быть конечными")
        if arrival < 0:
            raise DataError(f"строка {line_no}: время прихода не может быть отрицательным")
        if service <= 0:
            raise DataError(f"строка {line_no}: время обслуживания должно быть больше нуля")
        customers.append((arrival, service))
    return customers


def generate_customers(seed, minutes, interval, service_range):
    """Случайный пуассоновский поток покупателей."""
    rng = random.Random(seed)
    low, high = service_range
    customers = []
    moment = 0.0
    while True:
        moment += rng.expovariate(1.0 / interval)
        if moment >= minutes:
            break
        customers.append((moment, rng.uniform(low, high)))
    return customers


def simulate(customers, cashiers_count, queue_limit, close):
    """Моделирует работу магазина.

    Возвращает словарь со статистикой.
    """
    ordered = sorted(enumerate(customers), key=lambda pair: (pair[1][0], pair[0]))
    people = [item for _, item in ordered]
    if close is not None:
        people = [item for item in people if item[0] < close]

    # Состояние кассиров: (момент освобождения, номер). Свободные кассиры
    # хранятся в куче с моментом освобождения <= текущего времени.
    busy = []               # (finish_time, cashier_number, service_time)
    queue = []              # ожидающие: (arrival, service)
    stats_cashier = [[0, 0.0] for _ in range(cashiers_count)]  # [обслужено, суммарное время]
    arrived = 0
    balked = 0
    served = 0
    waits = []
    service_sum = 0.0
    max_queue_len = 0
    last_finish = 0.0

    # События: приходы покупателей уже упорядочены.
    index = 0
    count = len(people)
    # Очередь свободных кассиров по номеру.
    free_cashiers = list(range(1, cashiers_count + 1))

    # Простейший событийный цикл: обрабатываем ближайшее из двух событий -
    # освобождение кассира или приход покупателя.
    while index < count or busy or queue:
        next_arrival = people[index][0] if index < count else None
        next_finish = busy[0][0] if busy else None
        if next_arrival is not None and (next_finish is None or next_arrival <= next_finish):
            moment = next_arrival
        elif next_finish is not None:
            moment = next_finish
        else:
            break

        # 1. Освобождаем кассиров, у которых истекло время.
        while busy and busy[0][0] <= moment:
            finish, number, service = heapq.heappop(busy)
            stats_cashier[number - 1][1] += service
            served += 1
            print(f"debug: обслужен покупатель, всего {served}")
            last_finish = max(last_finish, finish)
            # Сразу отдаём кассира первому из очереди (если очередь есть).
            if queue:
                arrival, service2 = queue.pop(0)
                stats_cashier[number - 1][0] += 1
                waits.append(finish - arrival)
                service_sum += service2
                heapq.heappush(busy, (finish + service2, number, service2))
            else:
                heapq.heappush(free_cashiers, number)

        if index < count and people[index][0] == moment:
            arrival, service = people[index]
            index += 1
            arrived += 1
            print(f"debug: пришёл покупатель {index}, время {arrival}")
            if free_cashiers:
                number = heapq.heappop(free_cashiers)
                stats_cashier[number - 1][0] += 1
                heapq.heappush(busy, (moment + service, number, service))
                waits.append(0.0)
                service_sum += service
            elif cashiers_count > 0 and (queue_limit is None or len(queue) < queue_limit):
                queue.append((arrival, service))
                if len(queue) > max_queue_len:
                    max_queue_len = len(queue)
            else:
                balked += 1

    # После закрытия очередь и занятые кассиры дорабатывают; цикл выше
    # обрабатывает все оставшиеся события.
    duration = max(last_finish, close if close is not None else 0.0)
    if served == 0:
        average_wait = 0.0
        max_wait = 0.0
        min_wait = 0.0
        average_service = 0.0
    else:
        average_wait = sum(waits) / arrived
        max_wait = max(waits)
        min_wait = min(waits)
        average_service = service_sum / served
    loads = []
    for served_count, busy_time in stats_cashier:
        if duration <= 0:
            load = 0.0
        else:
            load = busy_time / duration * 100
        loads.append((served_count, load))
    return {
        "arrived": arrived,
        "served": served,
        "balked": balked,
        "max_wait": max_wait,
        "min_wait": min_wait,
        "average_wait": average_wait,
        "max_queue": max_queue_len,
        "average_service": average_service,
        "cashiers": loads,
    }


def format_report(stats, seed=None):
    """Формирует текст отчёта."""
    if seed is None:
        lines = ["Результаты симуляции:", ""]
    else:
        lines = [f"Результаты симуляции (семя: {seed}):", ""]
    lines += [
        "Общая статистика:",
        f"  Всего пришло покупателей: {group_digits(stats['arrived'])}",
        f"  Обслужено покупателей: {group_digits(stats['served'])}",
        f"  Ушло из-за длинной очереди: {group_digits(stats['balked'])}",
        "",
        "Время ожидания:",
        f"  Среднее время ожидания: {stats['average_wait']:.1f} мин",
        f"  Максимальное время ожидания: {stats['max_wait']:.1f} мин",
        f"  Минимальное время ожидания: {stats['min_wait']:.1f} мин",
        "",
        "Очередь:",
        f"  Максимальная длина очереди: {group_digits(stats['max_queue'])} {plural_people(stats['max_queue'])}",
        f"  Среднее время обслуживания: {stats['average_service']:.1f} мин на покупателя",
        "",
        "Загрузка кассиров:",
    ]
    if not stats["cashiers"]:
        lines.append("  кассиров нет")
    else:
        for number, (served, load) in enumerate(stats["cashiers"], 1):
            lines.append(
                f"  Кассир {number}: обслужил {group_digits(served)} {plural_buyers(served)}, "
                f"загрузка {load:.0f}%"
            )
    return "\n".join(lines)


def main():
    try:
        params = parse_args(sys.argv[1:])
    except ArgError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 2
    try:
        if params["seed"] is not None:
            customers = generate_customers(params["seed"], params["minutes"], params["interval"], params["service"])
            stats = simulate(customers, params["cashiers"], params["max_queue"], params["minutes"])
            print(format_report(stats, params["seed"]))
        else:
            customers = read_customers(sys.stdin)
            stats = simulate(customers, params["cashiers"], params["max_queue"], params["close"])
            print(format_report(stats))
    except DataError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
