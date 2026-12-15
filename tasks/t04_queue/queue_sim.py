import argparse
from collections import deque
import heapq
import math
import random
import sys

def fmt(n):
    return f"{n:,}".replace(",", " ")

def word(n, f):
    m = abs(n)
    w = f[2] if 11 <= m % 100 <= 14 else (f[0] if m % 10 == 1 else (f[1] if 2 <= m % 10 <= 4 else f[2]))
    return f"{fmt(n)} {w}"

def fail(msg, code=1):
    print(f"Ошибка: {msg}", file=sys.stderr)
    sys.exit(code)

def p_int(v):
    if "_" in v:
        raise ValueError
    n = int(v)
    if n < 0:
        raise ValueError
    return n

def p_seed(v):
    if "_" in v:
        raise ValueError
    return int(v)

def p_maxq(v):
    return None if v.lower() == "none" else p_int(v)

def p_flt(v, pos=False):
    if "_" in v:
        raise ValueError
    x = float(v)
    if not math.isfinite(x) or (x <= 0 if pos else x < 0):
        raise ValueError
    return x

def p_srv(v):
    p = v.split("-")
    if len(p) != 2:
        raise ValueError
    a, b = p_flt(p[0], True), p_flt(p[1], True)
    if b < a:
        raise ValueError
    return a, b

def read_in(t_end):
    rows = []
    for i, raw in enumerate(sys.stdin, 1):
        s = raw.lstrip("\ufeff").strip()
        if not s or s.startswith("#"):
            continue
        p = s.split()
        if len(p) != 2:
            fail(f"строка {i}: ожидаются два числа")
        try:
            a, b = p_flt(p[0], False), p_flt(p[1], True)
        except ValueError:
            fail(f"строка {i}: некорректные числа")
        rows.append((a, i, b))
    rows.sort(key=lambda x: (x[0], x[1]))
    return [(a, b) for a, _, b in rows if t_end is None or a < t_end]

def gen_rnd(s, mins, dt, rng_s):
    rng = random.Random(s)
    t = 0.0
    res = []
    while True:
        t += rng.expovariate(1.0 / dt)
        if t >= mins:
            break
        res.append((t, rng.uniform(*rng_s)))
    return res

def sim(cust, nc, mq, t_end):
    if nc == 0:
        return {
            "arr": len(cust),
            "srv": 0,
            "left": len(cust),
            "wa": 0.0,
            "wx": 0.0,
            "wn": 0.0,
            "qm": 0,
            "sa": 0.0,
            "cs": [],
            "cb": [],
            "dur": t_end or 0.0,
        }

    free = list(range(nc))
    busy = []
    q = deque()
    srv = left = qmax = 0
    ws = wmax = ss = tend = 0.0
    wmin = math.inf
    cs = [0] * nc
    cb = [0.0] * nc

    def rel(lim):
        nonlocal srv, ws, wmax, wmin, ss, tend
        while busy and busy[0][0] <= lim:
            t, c = heapq.heappop(busy)
            tend = max(tend, t)
            if q:
                aq, sq = q.popleft()
                w = t - aq
                srv += 1
                ws += w
                wmax = max(wmax, w)
                wmin = min(wmin, w)
                ss += sq
                cs[c] += 1
                cb[c] += sq
                heapq.heappush(busy, (t + sq, c))
            else:
                heapq.heappush(free, c)

    for a, s in cust:
        rel(a)
        if free:
            c = heapq.heappop(free)
            srv += 1
            wmin = min(wmin, 0.0)
            ss += s
            cs[c] += 1
            cb[c] += s
            heapq.heappush(busy, (a + s, c))
        elif mq is None or len(q) < mq:
            q.append((a, s))
            qmax = max(qmax, len(q))
        else:
            left += 1

    rel(math.inf)
    dur = max(t_end or 0.0, tend)
    return {
        "arr": len(cust),
        "srv": srv,
        "left": left,
        "wa": (ws / srv + 0.0) if srv else 0.0,
        "wx": (wmax + 0.0) if srv else 0.0,
        "wn": (wmin + 0.0) if srv else 0.0,
        "qm": qmax,
        "sa": (ss / srv + 0.0) if srv else 0.0,
        "cs": cs,
        "cb": cb,
        "dur": dur,
    }

def main():
    seen = set()
    for tok in sys.argv[1:]:
        if tok.startswith("--"):
            opt = tok.split("=", 1)[0]
            if opt in seen:
                fail(f"дублирующийся параметр {opt}", 2)
            seen.add(opt)

    p = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    p.add_argument("--cashiers", type=p_int, default=3)
    p.add_argument("--max-queue", type=p_maxq, default=10)
    p.add_argument("--close", type=lambda x: p_flt(x, False), default=None)
    p.add_argument("--seed", type=p_seed, default=None)
    p.add_argument("--minutes", type=lambda x: p_flt(x, False), default=None)
    p.add_argument("--interval", type=lambda x: p_flt(x, True), default=None)
    p.add_argument("--service", type=p_srv, default=None)

    try:
        a, ext = p.parse_known_args()
    except (SystemExit, ValueError, TypeError):
        fail("неверные аргументы командной строки", 2)
    if ext:
        fail("лишние аргументы командной строки", 2)

    if a.seed is None:
        if any(x is not None for x in (a.minutes, a.interval, a.service)):
            fail("параметры генератора недопустимы без --seed", 2)
        cust = read_in(a.close)
        tend = a.close
        head = "Результаты симуляции:"
    else:
        if a.close is not None:
            fail("неверные параметры режима --seed", 2)
        mins = 720.0 if a.minutes is None else a.minutes
        dt = 0.5 if a.interval is None else a.interval
        rng_s = (2.0, 5.0) if a.service is None else a.service
        cust = gen_rnd(a.seed, mins, dt, rng_s)
        tend = mins
        head = f"Результаты симуляции (семя: {a.seed}):"

    r = sim(cust, a.cashiers, a.max_queue, tend)

    print(f"{head}\n")
    print("Общая статистика:")
    print(f"  Всего пришло покупателей: {fmt(r['arr'])}")
    print(f"  Обслужено покупателей: {fmt(r['srv'])}")
    print(f"  Ушло из-за длинной очереди: {fmt(r['left'])}\n")
    print("Время ожидания:")
    print(f"  Среднее время ожидания: {r['wa']:.1f} мин")
    print(f"  Максимальное время ожидания: {r['wx']:.1f} мин")
    print(f"  Минимальное время ожидания: {r['wn']:.1f} мин\n")
    print("Очередь:")
    print(f"  Максимальная длина очереди: {word(r['qm'], ('человек', 'человека', 'человек'))}")
    print(f"  Среднее время обслуживания: {r['sa']:.1f} мин на покупателя\n")
    print("Загрузка кассиров:")
    if a.cashiers == 0:
        print("  кассиров нет")
    else:
        for i in range(a.cashiers):
            pct = (r["cb"][i] / r["dur"] * 100.0 + 0.0) if r["dur"] > 0 else 0.0
            cnt = word(r["cs"][i], ("покупателя", "покупателей", "покупателей"))
            print(f"  Кассир {i + 1}: обслужил {cnt}, загрузка {pct:.0f}%")

if __name__ == "__main__":
    main()
