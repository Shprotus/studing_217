import heapq
import re
import sys

RECORD_RE = re.compile(
    r"^(?P<title>.*?)\s*:\s*прибытие\s+(?P<t_in>\S+)\s*,\s*отправление\s+(?P<t_out>\S+)\s*$",
    re.IGNORECASE,
)

def parse_schedule_lines(text: str) -> list[tuple[int, int, str, str, str]]:
    records = []
    for line in text.splitlines():
        clean_line = line.strip()
        if not clean_line or clean_line.startswith("#"):
            continue
        matched = RECORD_RE.match(clean_line)
        title = matched.group("title").strip()
        in_hh, in_mm = map(int, matched.group("t_in").split(":"))
        out_hh, out_mm = map(int, matched.group("t_out").split(":"))
        in_mins = in_hh * 60 + in_mm
        out_mins = out_hh * 60 + out_mm
        if out_mins < in_mins:
            out_mins += 1440
        records.append((in_mins, out_mins, title, f"{in_hh:02d}:{in_mm:02d}", f"{out_hh:02d}:{out_mm:02d}"))
    return records

def assign_platforms(records: list[tuple[int, int, str, str, str]]) -> list[list[str]]:
    if not records:
        return []
    ordered = sorted(records, key=lambda rec: rec[0])
    active_heap: list[tuple[int, int]] = []
    available_heap: list[int] = []
    allocation: list[list[str]] = []

    for in_mins, out_mins, title, in_str, out_str in ordered:
        while active_heap and active_heap[0][0] <= in_mins:
            _, freed_num = heapq.heappop(active_heap)
            heapq.heappush(available_heap, freed_num)
        if available_heap:
            target = heapq.heappop(available_heap)
        else:
            target = len(allocation)
            allocation.append([])
        allocation[target].append(f"{title} ({in_str}\u2013{out_str})")
        heapq.heappush(active_heap, (out_mins, target))
    return allocation

def main() -> None:
    raw_text = open(sys.argv[1], encoding="utf-8").read() if len(sys.argv) == 2 else sys.stdin.read()
    platform_lists = assign_platforms(parse_schedule_lines(raw_text))
    print(f"Минимальное количество платформ: {len(platform_lists)}")
    if platform_lists:
        print()
        print("Распределение по платформам:")
        for number, items in enumerate(platform_lists, start=1):
            print(f"  Платформа {number}: {', '.join(items)}")

if __name__ == "__main__":
    main()
