#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Решение задачи 1: жадное распределение поездов по платформам (полуинтервал [arr, dep)).

import sys
import re

LINE_RE = re.compile(
    r'^\s*(?P<name>[^:]+?)\s*:\s*'
    r'прибытие\s+(?P<arr>\S+)\s*,\s*'
    r'отправление\s+(?P<dep>\S+)\s*$',
    re.IGNORECASE
)


def norm_time_str(s: str) -> str:
    h_str, m_str = s.split(':')
    if len(h_str) == 1:
        h_str = '0' + h_str
    return f"{h_str}:{m_str}"


def parse_time(s: str, is_arrival: bool) -> int:
    if ':' not in s:
        raise ValueError(f"неверное время {'прибытия' if is_arrival else 'отправления'} {s}")
    h_str, m_str = s.split(':', 1)
    if not h_str.isdigit() or not m_str.isdigit():
        raise ValueError(f"неверное время {'прибытия' if is_arrival else 'отправления'} {s}")
    if len(h_str) < 1 or len(h_str) > 2:
        raise ValueError(f"неверное время {'прибытия' if is_arrival else 'отправления'} {s}")
    if len(m_str) != 2:
        raise ValueError(f"неверное время {'прибытия' if is_arrival else 'отправления'} {s}")
    h = int(h_str)
    m = int(m_str)
    if m < 0 or m > 59:
        raise ValueError(f"неверное время {'прибытия' if is_arrival else 'отправления'} {s}")
    if is_arrival:
        if h < 0 or h > 23:
            raise ValueError(f"неверное время прибытия {s}")
    else:
        if h < 0 or h > 24:
            raise ValueError(f"неверное время отправления {s}")
        if h == 24 and m != 0:
            raise ValueError(f"неверное время отправления {s}")
    return h * 60 + m


def read_schedule(stream) -> list:
    trains = []
    order = 0
    seen_names = set()
    for lineno, raw in enumerate(stream, start=1):
        line = raw.rstrip('\n').rstrip('\r')
        stripped = line.strip()
        if stripped == '' or stripped.startswith('#'):
            continue
        m = LINE_RE.match(line)
        if not m:
            raise ValueError(f"строка {lineno}: неверный формат строки")
        name = m.group('name').strip()
        if not name:
            raise ValueError(f"строка {lineno}: пустое название поезда")
        if name in seen_names:
            raise ValueError(f"строка {lineno}: поезд {name} уже встречался")
        seen_names.add(name)
        arr_s = m.group('arr')
        dep_s = m.group('dep')
        try:
            arr = parse_time(arr_s, is_arrival=True)
        except ValueError as e:
            raise ValueError(f"строка {lineno}: {e}")
        try:
            dep = parse_time(dep_s, is_arrival=False)
        except ValueError as e:
            raise ValueError(f"строка {lineno}: {e}")
        if dep < arr:
            dep += 24 * 60
        if dep <= arr:
            raise ValueError(
                f"строка {lineno}: поезд {name} имеет нулевую стоянку"
            )
        if dep - arr > 120:
            raise ValueError(
                f"строка {lineno}: поезд {name} стоит на платформе больше 2 часов"
            )
        trains.append({
            'name': name,
            'arr': arr,
            'dep': dep,
            'arr_s': norm_time_str(arr_s),
            'dep_s': norm_time_str(dep_s),
            'order': order,
        })
        order += 1
    return trains


def solve(trains: list) -> list:
    sorted_trains = sorted(trains, key=lambda x: (x['arr'], x['order']))
    platforms = []
    free_at = []
    for tr in sorted_trains:
        chosen = -1
        for i in range(len(platforms)):
            if free_at[i] <= tr['arr']:
                chosen = i
                break
        if chosen == -1:
            platforms.append([tr])
            free_at.append(tr['dep'])
        else:
            platforms[chosen].append(tr)
            free_at[chosen] = tr['dep']
    return platforms


def main(argv: list) -> int:
    args = argv[1:]
    if len(args) > 1:
        print("Ошибка: слишком много аргументов командной строки", file=sys.stderr)
        return 2

    if len(args) == 1:
        filename = args[0]
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                trains = read_schedule(f)
        except FileNotFoundError:
            print(f"Ошибка: файл {filename} не найден", file=sys.stderr)
            return 1
        except IsADirectoryError:
            print(f"Ошибка: {filename} — это каталог", file=sys.stderr)
            return 1
        except PermissionError:
            print(f"Ошибка: нет доступа к файлу {filename}", file=sys.stderr)
            return 1
        except ValueError as e:
            print(f"Ошибка: {e}", file=sys.stderr)
            return 1
    else:
        try:
            trains = read_schedule(sys.stdin)
        except ValueError as e:
            print(f"Ошибка: {e}", file=sys.stderr)
            return 1

    platforms = solve(trains)
    print(f"Минимальное количество платформ: {len(platforms)}")
    if not platforms:
        return 0
    print()
    print("Распределение по платформам:")
    for i, pl in enumerate(platforms, start=1):
        parts = []
        for tr in pl:
            parts.append(f"{tr['name']} ({tr['arr_s']}–{tr['dep_s']})")
        print(f"  Платформа {i}: " + ", ".join(parts))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))