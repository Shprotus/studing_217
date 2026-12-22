"""Симулятор очереди в магазине.

Режим 1: python queue_sim.py [--cashiers N] [--max-queue N|none] [--close T] < покупатели.txt
Режим 2: python queue_sim.py [--cashiers N] [--max-queue N|none] --seed S
         [--minutes M] [--interval I] [--service МИН-МАКС]
"""
import heapq
import math
import random
import re
import sys
from collections import deque

DEBUG = True  # TODO: убрать перед переносом в main
DEFAULT_CASHIERS = 3
DEFAULT_MAX_QUEUE = 10
DEFAULT_MINUTES = 720.0
DEFAULT_INTERVAL = 0.5
DEFAULT_SERVICE = (2.0, 5.0)

NUMBER = r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
NUMBER_RE = re.compile(rf"^[+-]?{NUMBER}$")
SERVICE_RE = re.compile(rf"^({NUMBER})-({NUMBER})$")
UINT_RE = re.compile(r"^[0-9]+$")
INT_RE = re.compile(r"^[+-]?[0-9]+$")


class UsageError(ValueError):
    """Неверные аргументы командной строки (код 2)."""


class InputError(ValueError):
    """Ошибка во входных данных (код 1)."""


def parse_number(text, what):
    if NUMBER_RE.match(text) is None:
        raise ValueError(f"{what}: нужно число, получено '{text}'")
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"{what}: число слишком велико '{text}'")
    return value


def parse_customers(text):
    """Покупатели из текста: строка «приход обслуживание»; пустые строки и # пропускаются."""
    people = []
    for number, raw in enumerate(text.split("\n"), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        if len(fields) != 2:
            raise InputError(f"строка {number}: нужно два числа «приход обслуживание», получено {len(fields)}")
        try:
            arrival = parse_number(fields[0], "приход")
            service = parse_number(fields[1], "обслуживание")
        except ValueError as error:
            raise InputError(f"строка {number}: {error}") from None
        if arrival < 0:
            raise InputError(f"строка {number}: время прихода не может быть отрицательным")
        if service <= 0:
            raise InputError(f"строка {number}: время обслуживания должно быть больше 0")
        people.append((arrival, service))
    return people


def generate_customers(seed, minutes, interval, service):
    """Случайный поток: интервалы между приходами экспоненциальные, обслуживание равномерное."""
    rng = random.Random(seed)
    rate = 1.0 / interval
    people = []
    moment = 0.0
    while True:
        moment += rng.expovariate(rate)
        if moment >= minutes:
            return people
        people.append((moment, rng.uniform(service[0], service[1])))


class Simulation:
    """Событийная симуляция: кассиры, общая очередь и накопленная статистика."""

    def __init__(self, cashiers, max_queue):
        self.cashiers = cashiers
        self.max_queue = max_queue
        self.free = list(range(cashiers))   # номера свободных кассиров (куча)
        self.busy = []                      # (конец обслуживания, номер кассира)
        self.queue = deque()
        self.served_by = [0] * cashiers
        self.busy_time = [0.0] * cashiers
        self.wait_total = 0.0
        self.max_wait = 0.0
        self.min_wait = None
        self.service_total = 0.0
        self.balked = 0
        self.max_length = 0
        self.last_end = 0.0

    def start(self, number, begin, arrival, service):
        wait = begin - arrival
        self.wait_total += wait
        self.max_wait = max(self.max_wait, wait)
        self.min_wait = wait if self.min_wait is None else min(self.min_wait, wait)
        self.service_total += service
        self.served_by[number] += 1
        self.busy_time[number] += service
        end = begin + service
        self.last_end = max(self.last_end, end)
        heapq.heappush(self.busy, (end, number))

    def finish_until(self, moment):
        """Освобождает кассы, закончившие не позже момента; освободившаяся берёт первого из очереди."""
        while self.busy and self.busy[0][0] <= moment:
            end, number = heapq.heappop(self.busy)
            if self.queue:
                arrival, service = self.queue.popleft()
                self.start(number, end, arrival, service)
            else:
                heapq.heappush(self.free, number)

    def arrive(self, arrival, service):
        self.finish_until(arrival)
        if DEBUG:
            debug_trace(self, arrival, 'приход')
        if self.free:
            self.start(heapq.heappop(self.free), arrival, arrival, service)
        elif self.cashiers > 0 and (self.max_queue is None or len(self.queue) < self.max_queue):
            self.queue.append((arrival, service))
            self.max_length = max(self.max_length, len(self.queue))
        else:
            self.balked += 1


def build_stats(sim, arrived, close):
    served = sum(sim.served_by)
    # продолжительность работы: не меньше времени закрытия
    duration = max(close or 0.0, sim.last_end)
    loads = [busy / duration if duration > 0 else 0.0 for busy in sim.busy_time]
    return {
        "arrived": arrived,
        "served": served,
        "balked": sim.balked,
        "avg_wait": sim.wait_total / served if served else 0.0,
        "max_wait": sim.max_wait,
        "min_wait": sim.min_wait or 0.0,
        "max_queue": sim.max_length,
        "avg_service": sim.service_total / served if served else 0.0,
        "cashiers": list(zip(sim.served_by, loads)),
    }


def simulate(people, cashiers, max_queue, close):
    """people - список (приход, обслуживание); после закрытия никого не впускают."""
    people = sorted(people, key=lambda person: person[0])
    if close is not None:
        people = [person for person in people if person[0] < close]
    sim = Simulation(cashiers, max_queue)
    for arrival, service in people:
        sim.arrive(arrival, service)
    sim.finish_until(math.inf)
    return build_stats(sim, len(people), close)


def spaced(text):
    """Пробел между разрядами: 1442 -> '1 442'."""
    return text.replace(",", " ")


def count(number):
    return spaced(f"{number:,}")


def minutes(value):
    return spaced(f"{value:,.1f}")


def people_word(number):
    if number % 10 == 1 and number % 100 != 11:
        return "человек"
    if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        return "человека"
    return "человек"


def customers_word(number):
    return "покупателя" if number % 10 == 1 and number % 100 != 11 else "покупателей"


def build_report(stats, seed=None):
    title = "Результаты симуляции" + ("" if seed is None else f" (семя: {seed})") + ":"
    lines = [
        title, "",
        "Общая статистика:",
        f"  Всего пришло покупателей: {count(stats['arrived'])}",
        f"  Обслужено покупателей: {count(stats['served'])}",
        f"  Ушло из-за длинной очереди: {count(stats['balked'])}", "",
        "Время ожидания:",
        f"  Среднее время ожидания: {minutes(stats['avg_wait'])} мин",
        f"  Максимальное время ожидания: {minutes(stats['max_wait'])} мин",
        f"  Минимальное время ожидания: {minutes(stats['min_wait'])} мин", "",
        "Очередь:",
        f"  Максимальная длина очереди: {count(stats['max_queue'])} {people_word(stats['max_queue'])}",
        f"  Среднее время обслуживания: {minutes(stats['avg_service'])} мин на покупателя", "",
        "Загрузка кассиров:",
    ]
    if not stats["cashiers"]:
        lines.append("  кассиров нет")
    for number, (served, load) in enumerate(stats["cashiers"], 1):
        lines.append(f"  Кассир {number}: обслужил {count(served)} {customers_word(served)}, "
                     f"загрузка {spaced(f'{load * 100:,.0f}')}%")
    return "\n".join(lines)


def debug_trace(sim, moment, note):
    """ЧЕРНОВИК: печать состояния очереди для отладки."""
    print(f"[{moment:.2f}] очередь={len(sim.queue)} занято={len(sim.busy)} {note}", file=sys.stderr)


OPTIONS = ("--cashiers", "--max-queue", "--close", "--seed", "--minutes", "--interval", "--service")
RANDOM_ONLY = ("--minutes", "--interval", "--service")


def parse_cashiers(text):
    if UINT_RE.match(text) is None:
        raise UsageError(f"--cashiers: нужно целое число не меньше 0, получено '{text}'")
    return int(text)


def parse_max_queue(text):
    if text == "none":
        return None
    if UINT_RE.match(text) is None:
        raise UsageError(f"--max-queue: нужно целое число не меньше 0 или none, получено '{text}'")
    return int(text)


def parse_non_negative(text, option):
    try:
        value = parse_number(text, option)
    except ValueError as error:
        raise UsageError(str(error)) from None
    if value < 0:
        raise UsageError(f"{option}: число не может быть отрицательным, получено '{text}'")
    return value


def parse_seed(text):
    if INT_RE.match(text) is None:
        raise UsageError(f"--seed: нужно целое число, получено '{text}'")
    return int(text)


def parse_interval(text):
    value = parse_non_negative(text, "--interval")
    if value == 0:
        raise UsageError("--interval: интервал должен быть больше 0")
    return value


def parse_service(text):
    match = SERVICE_RE.match(text)
    if match is None:
        raise UsageError(f"--service: нужен диапазон МИН-МАКС, например 2-5, получено '{text}'")
    low, high = float(match.group(1)), float(match.group(2))
    if not (math.isfinite(low) and math.isfinite(high)) or low <= 0 or high < low:
        raise UsageError(f"--service: нужно 0 < МИН <= МАКС, получено '{text}'")
    return low, high


def parse_args(argv):
    """Возвращает словарь параметров; ошибки - UsageError."""
    given = []
    values = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg not in OPTIONS:
            raise UsageError(f"неизвестный параметр или лишний аргумент '{arg}'")
        if i + 1 >= len(argv):
            raise UsageError(f"после {arg} нужно указать значение")
        if arg in given:
            raise UsageError(f"{arg} указан дважды")
        given.append(arg)
        values.append(argv[i + 1])
        i += 2
    raw = dict(zip(given, values))
    seed_mode = "--seed" in raw
    if not seed_mode:
        for option in RANDOM_ONLY:
            if option in raw:
                raise UsageError(f"{option} работает только вместе с --seed")
    elif "--close" in raw:
        raise UsageError("--close работает только в режиме со стандартным вводом (без --seed)")
    config = {
        "cashiers": parse_cashiers(raw["--cashiers"]) if "--cashiers" in raw else DEFAULT_CASHIERS,
        "max_queue": parse_max_queue(raw["--max-queue"]) if "--max-queue" in raw else DEFAULT_MAX_QUEUE,
        "seed": parse_seed(raw["--seed"]) if seed_mode else None,
        "close": parse_non_negative(raw["--close"], "--close") if "--close" in raw else None,
        "minutes": parse_non_negative(raw["--minutes"], "--minutes") if "--minutes" in raw else DEFAULT_MINUTES,
        "interval": parse_interval(raw["--interval"]) if "--interval" in raw else DEFAULT_INTERVAL,
        "service": parse_service(raw["--service"]) if "--service" in raw else DEFAULT_SERVICE,
    }
    return config


def run(config):
    if config["seed"] is None:
        text = sys.stdin.buffer.read().decode("utf-8-sig", errors="replace").replace("\r", "")
        people = parse_customers(text)
        close = config["close"]
    else:
        people = generate_customers(config["seed"], config["minutes"], config["interval"], config["service"])
        close = config["minutes"]
    stats = simulate(people, config["cashiers"], config["max_queue"], close)
    return build_report(stats, config["seed"])


def main(argv):
    try:
        config = parse_args(argv)
    except UsageError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 2
    try:
        report = run(config)
    except InputError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    sys.stdout.write(report + "\n")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
