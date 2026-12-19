#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
# Черновик: расчёт статистики будет исправлен в следующем коммите.
Задача 4. Симулятор очереди в магазине.
"""

import sys
import random
import argparse
from collections import deque


def parse_service(text):
    s = str(text).strip()
    if '-' in s and not s.startswith('-'):
        a, b = s.split('-', 1)
        return float(a), float(b)
    raise ValueError("неверный формат --service")


def parse_args(argv):
    seen = set()
    for a in argv:
        if a.startswith('--'):
            key = a.split('=')[0]
            if key in seen:
                raise ValueError(f"повтор аргумента {key}")
            seen.add(key)

    p = argparse.ArgumentParser(add_help=False)
    p.add_argument('--cashiers', type=int, default=3)
    p.add_argument('--max-queue', default='10')
    p.add_argument('--close', type=float, default=None)
    p.add_argument('--seed', type=int, default=None)
    p.add_argument('--minutes', type=float, default=None)
    p.add_argument('--interval', type=float, default=None)
    p.add_argument('--service', nargs='+', default=None)

    try:
        ns = p.parse_args(argv)
    except SystemExit:
        raise ValueError("неверные аргументы")

    mode2 = ns.seed is not None

    if mode2:
        if ns.close is not None:
            raise ValueError("--close недопустим в режиме 2")
        if ns.minutes is None:
            ns.minutes = 720.0
        if ns.interval is None:
            ns.interval = 0.5
        if ns.service is None:
            ns.service_min, ns.service_max = 2.0, 5.0
        else:
            if len(ns.service) == 1:
                try:
                    ns.service_min, ns.service_max = parse_service(ns.service[0])
                except ValueError:
                    raise ValueError("неверный формат --service")
            elif len(ns.service) == 2:
                try:
                    ns.service_min = float(ns.service[0])
                    ns.service_max = float(ns.service[1])
                except ValueError:
                    raise ValueError("неверный формат --service")
            else:
                raise ValueError("неверный формат --service")
        if ns.minutes < 0:
            raise ValueError("время работы не может быть отрицательным")
        if ns.interval <= 0:
            raise ValueError("интервал должен быть положительным")
        if ns.service_min <= 0 or ns.service_max < ns.service_min:
            raise ValueError("неверный диапазон обслуживания")
    else:
        if ns.minutes is not None:
            raise ValueError("--minutes недопустим в режиме 1")
        if ns.interval is not None:
            raise ValueError("--interval недопустим в режиме 1")
        if ns.service is not None:
            raise ValueError("--service недопустим в режиме 1")

    if ns.cashiers < 0:
        raise ValueError("число кассиров не может быть отрицательным")

    if ns.max_queue == 'none':
        ns.max_queue = None
    else:
        try:
            ns.max_queue = int(ns.max_queue)
        except (ValueError, TypeError):
            raise ValueError("неверное значение --max-queue")
        if ns.max_queue < 0:
            raise ValueError("размер очереди не может быть отрицательным")

    if ns.close is not None and ns.close < 0:
        raise ValueError("время закрытия не может быть отрицательным")

    return ns


def fmt_num(x):
    neg = x < 0
    n = abs(int(x))
    s = str(n)
    out = []
    while len(s) > 3:
        out.append(s[-3:])
        s = s[:-3]
    out.append(s)
    res = ' '.join(reversed(out))
    return ('-' + res) if neg else res


def plural(n, one, few, many):
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not (12 <= n % 100 <= 14):
        return few
    return many


def simulate(customers, cashiers, max_queue, close_time):
    free_time = [None] * cashiers
    served_by = [0] * cashiers
    total_service = [0.0] * cashiers

    queue = deque()
    served = 0
    left = 0
    waits = []
    max_q = 0
    last_finish = 0.0
    total_arrived = 0

    customers = sorted(customers, key=lambda x: x[0])

    for arrival, service in customers:
        if close_time is not None and arrival >= close_time:
            continue

        total_arrived += 1

        if cashiers > 0:
            while True:
                best_i = -1
                best_t = None
                for i in range(cashiers):
                    ft = free_time[i]
                    if ft is not None and ft <= arrival:
                        if best_t is None or ft < best_t or (ft == best_t and i < best_i):
                            best_t = ft
                            best_i = i
                if best_i == -1:
                    break
                free_time[best_i] = None
                if queue:
                    q_arr, q_srv = queue.popleft()
                    wait = best_t - q_arr
                    waits.append(wait)
                    finish = best_t + q_srv
                    free_time[best_i] = finish
                    served += 1
                    served_by[best_i] += 1
                    total_service[best_i] += q_srv
                    if finish > last_finish:
                        last_finish = finish

        chosen = -1
        for i in range(cashiers):
            if free_time[i] is None:
                chosen = i
                break

        if chosen != -1:
            finish = arrival + service
            free_time[chosen] = finish
            served += 1
            served_by[chosen] += 1
            total_service[chosen] += service
            waits.append(0.0)
            if finish > last_finish:
                last_finish = finish
        else:
            if cashiers == 0:
                left += 1
            elif max_queue is None or len(queue) < max_queue:
                queue.append((arrival, service))
                if len(queue) > max_q:
                    max_q = len(queue)
            else:
                left += 1

    while queue:
        best_i = -1
        best_t = None
        for i in range(cashiers):
            ft = free_time[i]
            if ft is None:
                ft = 0.0
            if best_t is None or ft < best_t or (ft == best_t and i < best_i):
                best_t = ft
                best_i = i
        if best_i == -1:
            break
        q_arr, q_srv = queue.popleft()
        wait = max(0.0, best_t - q_arr)
        waits.append(wait)
        start = max(best_t, q_arr)
        finish = start + q_srv
        free_time[best_i] = finish
        served += 1
        served_by[best_i] += 1
        total_service[best_i] += q_srv
        if finish > last_finish:
            last_finish = finish

    avg_wait = sum(waits) / len(waits) if waits else 0.0
    max_wait = max(waits) if waits else 0.0
    min_wait = min(waits) if waits else 0.0
    avg_service = (sum(total_service) / served) if served else 0.0

    duration = last_finish if last_finish > 0 else 0.0
    if close_time is not None and close_time > duration:
        duration = close_time
    loads = []
    for i in range(cashiers):
        if duration > 0 and served > 0:
            loads.append(total_service[i] / duration)
        else:
            loads.append(0.0)

    return {
        'total': total_arrived,
        'served': served,
        'left': left,
        'avg_wait': avg_wait,
        'max_wait': max_wait,
        'min_wait': min_wait,
        'max_queue': max_q,
        'avg_service': avg_service,
        'served_by': served_by,
        'loads': loads,
        'duration': duration,
    }


def print_report(stats, cashiers, seed=None):
    if seed is not None:
        print(f"Результаты симуляции (семя: {seed}):")
    else:
        print("Результаты симуляции:")
    print()
    print("Общая статистика:")
    print(f"  Всего пришло покупателей: {fmt_num(stats['total'])}")
    print(f"  Обслужено покупателей: {fmt_num(stats['served'])}")
    print(f"  Ушло из-за длинной очереди: {fmt_num(stats['left'])}")
    print()
    print("Время ожидания:")
    print(f"  Среднее время ожидания: {stats['avg_wait']:.1f} мин")
    print(f"  Максимальное время ожидания: {stats['max_wait']:.1f} мин")
    print(f"  Минимальное время ожидания: {stats['min_wait']:.1f} мин")
    print()
    print("Очередь:")
    q_word = plural(stats['max_queue'], 'человек', 'человека', 'человек')
    print(f"  Максимальная длина очереди: {fmt_num(stats['max_queue'])} {q_word}")
    print(f"  Среднее время обслуживания: {stats['avg_service']:.1f} мин на покупателя")
    print()
    print("Загрузка кассиров:")
    if cashiers == 0:
        print("  кассиров нет")
    else:
        for i in range(cashiers):
            served = stats['served_by'][i]
            word = plural(served, 'покупателя', 'покупателей', 'покупателей')
            # исправлено: банковское округление как в f-строке
            load = f"{stats['loads'][i] * 100:.0f}"
            print(f"  Кассир {i+1}: обслужил {fmt_num(served)} {word}, загрузка {load}%")


def main(argv):
    try:
        args = parse_args(argv)
    except ValueError as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        return 2

    if args.seed is not None:
        rng = random.Random(args.seed)
        customers = []
        t = 0.0
        end = args.minutes
        if args.interval > 0 and end > 0:
            while True:
                t += rng.expovariate(1.0 / args.interval)
                if t >= end:
                    break
                service = rng.uniform(args.service_min, args.service_max)
                customers.append((t, service))
        stats = simulate(customers, args.cashiers, args.max_queue, end)
        print_report(stats, args.cashiers, seed=args.seed)
        return 0
    else:
        customers = []
        for lineno, raw in enumerate(sys.stdin, start=1):
            line = raw.rstrip('\r\n')
            stripped = line.strip()
            if not stripped or stripped.startswith('#'):
                continue
            parts = stripped.split()
            if len(parts) != 2:
                print(f"Ошибка: строка {lineno}: неверный формат", file=sys.stderr)
                return 1
            try:
                arr = float(parts[0])
                srv = float(parts[1])
            except ValueError:
                print(f"Ошибка: строка {lineno}: неверное число", file=sys.stderr)
                return 1
            if arr != arr or srv != srv or arr == float('inf') or arr == float('-inf') or srv == float('inf') or srv == float('-inf'):
                print(f"Ошибка: строка {lineno}: недопустимое значение", file=sys.stderr)
                return 1
            if arr < 0 or srv <= 0:
                print(f"Ошибка: строка {lineno}: недопустимое значение", file=sys.stderr)
                return 1
            customers.append((arr, srv))
        close_time = args.close
        stats = simulate(customers, args.cashiers, args.max_queue, close_time)
        print_report(stats, args.cashiers)
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))