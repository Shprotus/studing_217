from collections import deque
import heapq
import math
import random
import sys


def fmt_int(n):
    return f"{n:,}".replace(",", " ")


def plural_people(n):
    rem100 = n % 100
    rem10 = n % 10
    if 11 <= rem100 <= 14:
        return "человек"
    if rem10 == 1:
        return "человек"
    if 2 <= rem10 <= 4:
        return "человека"
    return "человек"


def plural_customers(n):
    rem100 = n % 100
    rem10 = n % 10
    if 11 <= rem100 <= 14:
        return "покупателей"
    if rem10 == 1:
        return "покупателя"
    return "покупателей"


def parse_number(s, name, allow_zero=True, is_int=False):
    try:
        if is_int:
            val = int(s)
        else:
            val = float(s)
    except ValueError:
        raise ValueError(f"параметр {name} должен быть числом")
    if not is_int and not math.isfinite(val):
        raise ValueError(f"параметр {name} должен быть конечным числом")
    if allow_zero:
        if val < 0:
            raise ValueError(f"параметр {name} не может быть отрицательным")
    else:
        if val <= 0:
            raise ValueError(f"параметр {name} должен быть больше 0")
    return val


def parse_args(argv):
    cashiers = 3
    max_queue = 10
    close_time = None
    has_close = False

    seed = None
    has_seed = False
    minutes = 720.0
    has_minutes = False
    interval = 0.5
    has_interval = False
    service_min = 2.0
    service_max = 5.0
    has_service = False

    seen_flags = set()

    i = 0
    while i < len(argv):
        arg = argv[i]
        if "=" in arg:
            flag, val_str = arg.split("=", 1)
            has_val = True
        else:
            flag = arg
            val_str = None
            has_val = False

        if flag in seen_flags:
            raise ValueError(f"параметр {flag} указан дважды")
        seen_flags.add(flag)

        def next_val():
            nonlocal i
            if has_val:
                return val_str
            if i + 1 >= len(argv):
                raise ValueError(f"не указано значение для параметра {flag}")
            i += 1
            return argv[i]

        if flag == "--cashiers":
            cashiers = parse_number(
                next_val(), "--cashiers", allow_zero=True, is_int=True
            )
        elif flag == "--max-queue":
            raw_mq = next_val()
            if raw_mq.lower() == "none":
                max_queue = None
            else:
                max_queue = parse_number(
                    raw_mq, "--max-queue", allow_zero=True, is_int=True
                )
        elif flag == "--close":
            has_close = True
            close_time = parse_number(
                next_val(), "--close", allow_zero=True, is_int=False
            )
        elif flag == "--seed":
            has_seed = True
            raw_seed = next_val()
            try:
                seed = int(raw_seed)
            except ValueError:
                raise ValueError("параметр --seed дожен быть целым числом")
        elif flag == "--minutes":
            has_minutes = True
            minutes = parse_number(
                next_val(), "--minutes", allow_zero=True, is_int=False
            )
        elif flag == "--interval":
            has_interval = True
            interval = parse_number(
                next_val(), "--interval", allow_zero=False, is_int=False
            )
        elif flag == "--service":
            has_service = True
            raw_srv = next_val()
            parts = raw_srv.split("-")
            if len(parts) != 2 or not parts[0] or not parts[1]:
                raise ValueError("параметр --service должен иметь формат МИН-МАКС")
            service_min = parse_number(
                parts[0], "--service (МИН)", allow_zero=False, is_int=False
            )
            service_max = parse_number(
                parts[1], "--service (МАКС)", allow_zero=False, is_int=False
            )
            if service_min > service_max:
                raise ValueError("в параметре --service МИН не может превышать МАКС")
        else:
            raise ValueError(f"неизвестный параметр '{arg}'")
        i += 1

    if has_seed:
        if has_close:
            raise ValueError("параметр --close нельзя использовать вместе с --seed")
        close_time = minutes
    else:
        if has_minutes or has_interval or has_service:
            raise ValueError(
                "параметры --minutes, --interval и --service доступны только с --seed"
            )

    return {
        "cashiers": cashiers,
        "max_queue": max_queue,
        "close_time": close_time,
        "has_seed": has_seed,
        "seed": seed,
        "minutes": minutes,
        "interval": interval,
        "service_min": service_min,
        "service_max": service_max,
    }


def read_customers_stdin(close_time):
    sys.stdin.reconfigure(encoding="utf-8-sig")
    customers = []
    for line_num, raw in enumerate(sys.stdin, 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2:
            raise ValueError(
                f"строка {line_num}: ожидалось два числа (приход обслуживание)"
            )
        try:
            arr = float(parts[0])
            srv = float(parts[1])
        except ValueError:
            raise ValueError(f"строка {line_num}: некорректное число")
        if not (math.isfinite(arr) and math.isfinite(srv)):
            raise ValueError(f"строка {line_num}: числа должны быть конечными")
        if arr < 0:
            raise ValueError(
                f"строка {line_num}: время прихода не может быть отрицательным"
            )
        if srv <= 0:
            raise ValueError(
                f"строка {line_num}: время обслуживания должно быть больше 0"
            )

        customers.append((arr, len(customers), srv))

    customers.sort(key=lambda x: (x[0], x[1]))
    if close_time is not None:
        customers = [(arr, srv) for arr, _, srv in customers if arr < close_time]
    else:
        customers = [(arr, srv) for arr, _, srv in customers]
    return customers


def generate_customers(seed, minutes, interval, service_min, service_max):
    rng = random.Random(seed)
    customers = []
    t = 0.0
    while True:
        dt = rng.expovariate(1.0 / interval)
        t += dt
        if t >= minutes:
            break
        srv = rng.uniform(service_min, service_max)
        customers.append((t, srv))
    return customers


def simulate(customers, num_cashiers, max_queue, close_time):
    busy_heap = []  # (end_time, cashier_idx)
    free_heap = list(range(num_cashiers))
    heapq.heapify(free_heap)
    queue = deque()

    served_count = [0] * num_cashiers
    busy_time = [0.0] * num_cashiers

    total_arrived = len(customers)
    total_served = 0
    total_left = 0

    wait_sum = 0.0
    wait_max = 0.0
    wait_min = float("inf")
    service_sum = 0.0
    max_q_len = 0
    last_end_time = 0.0

    def release_until(target_time):
        nonlocal total_served, wait_sum, wait_max, wait_min, service_sum, last_end_time
        while busy_heap and busy_heap[0][0] <= target_time:
            t_free = busy_heap[0][0]
            # Освобождаем все кассы, завершающие работу в момент t_free,
            # чтобы распределить ожидающих по кассам с наименьшими номерами
            while busy_heap and busy_heap[0][0] == t_free:
                _, c_idx = heapq.heappop(busy_heap)
                heapq.heappush(free_heap, c_idx)

            while free_heap and queue:
                c_idx = heapq.heappop(free_heap)
                q_arr, q_srv = queue.popleft()
                wait = t_free - q_arr
                if wait < 0.0:
                    wait = 0.0
                wait_sum += wait
                if wait > wait_max:
                    wait_max = wait
                if wait < wait_min:
                    wait_min = wait

                end_t = t_free + q_srv
                if end_t > last_end_time:
                    last_end_time = end_t
                served_count[c_idx] += 1
                busy_time[c_idx] += q_srv
                service_sum += q_srv
                total_served += 1
                heapq.heappush(busy_heap, (end_t, c_idx))

    for arr, srv in customers:
        release_until(arr)

        if free_heap:
            c_idx = heapq.heappop(free_heap)
            if 0.0 > wait_max:
                wait_max = 0.0
            if 0.0 < wait_min:
                wait_min = 0.0

            end_t = arr + srv
            if end_t > last_end_time:
                last_end_time = end_t
            served_count[c_idx] += 1
            busy_time[c_idx] += srv
            service_sum += srv
            total_served += 1
            heapq.heappush(busy_heap, (end_t, c_idx))
        else:
            if num_cashiers == 0 or (max_queue is not None and len(queue) >= max_queue):
                total_left += 1
            else:
                queue.append((arr, srv))
                if len(queue) > max_q_len:
                    max_q_len = len(queue)

    # Дообслуживаем всех оставшихся в очереди и на кассах
    release_until(float("inf"))

    if total_served == 0:
        avg_wait = 0.0
        max_wait = 0.0
        min_wait = 0.0
        avg_service = 0.0
    else:
        avg_wait = wait_sum / total_served # здесь была ошибка с рассчётом статистики: были убраны из расчёта среднего времени ожидания тех покупателей, которые увидели слишком длинную очередь, развернулись и ушли. total_arrived (было изначально на месте знаменателя) — общее число покупателей, пришедших в магазин до закрытия. В это число входят все: и те, кого обслужили, и те, кто ушёл из-за переполненной очереди. total_served (сейчас стало в знаменателе) — количество покупателей, которые реально дождались своей очереди и были обслужены кассирами.
        max_wait = wait_max
        min_wait = wait_min
        avg_service = service_sum / total_served

    work_duration = last_end_time
    if close_time is not None and close_time > work_duration:
        work_duration = close_time

    return {
        "total_arrived": total_arrived,
        "total_served": total_served,
        "total_left": total_left,
        "avg_wait": avg_wait,
        "max_wait": max_wait,
        "min_wait": min_wait,
        "max_q_len": max_q_len,
        "avg_service": avg_service,
        "num_cashiers": num_cashiers,
        "served_count": served_count,
        "busy_time": busy_time,
        "work_duration": work_duration,
    }


def main():
    try:
        cfg = parse_args(sys.argv[1:])
    except ValueError as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        sys.exit(2)

    try:
        if cfg["has_seed"]:
            customers = generate_customers(
                cfg["seed"],
                cfg["minutes"],
                cfg["interval"],
                cfg["service_min"],
                cfg["service_max"],
            )
        else:
            customers = read_customers_stdin(cfg["close_time"])
    except (OSError, UnicodeDecodeError, ValueError) as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        sys.exit(1)

    res = simulate(customers, cfg["cashiers"], cfg["max_queue"], cfg["close_time"])

    if cfg["has_seed"]:
        print(f"Результаты симуляции (семя: {cfg['seed']}):")
    else:
        print("Результаты симуляции:")

    print("\nОбщая статистика:")
    print(f"  Всего пришло покупателей: {fmt_int(res['total_arrived'])}")
    print(f"  Обслужено покупателей: {fmt_int(res['total_served'])}")
    print(f"  Ушло из-за длинной очереди: {fmt_int(res['total_left'])}")

    print("\nВремя ожидания:")
    print(f"  Среднее время ожидания: {res['avg_wait']:.1f} мин")
    print(f"  Максимальное время ожидания: {res['max_wait']:.1f} мин")
    print(f"  Минимальное время ожидания: {res['min_wait']:.1f} мин")

    print("\nОчередь:")
    print(
        f"  Максимальная длина очереди: {fmt_int(res['max_q_len'])} {plural_people(res['max_q_len'])}"
    )
    print(f"  Среднее время обслуживания: {res['avg_service']:.1f} мин на покупателя")

    print("\nЗагрузка кассиров:")
    if res["num_cashiers"] == 0:
        print("  кассиров нет")
    else:
        dur = res["work_duration"]
        for idx in range(res["num_cashiers"]):
            cnt = res["served_count"][idx]
            pct = (res["busy_time"][idx] / dur * 100.0) if dur > 0 else 0.0
            print(
                f"  Кассир {idx + 1}: обслужил {fmt_int(cnt)} {plural_customers(cnt)}, загрузка {pct:.0f}%"
            )


    # TODO: убрать отладочный вывод перед релизом
    print("DEBUG RAW STATS:", res) # ОТЛАДКА НЕОБРАБОТАННОЙ СТАТИСТИКИ
if __name__ == "__main__":
    main()