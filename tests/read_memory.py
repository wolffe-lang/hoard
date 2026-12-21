#!/usr/bin/env python3
"""Gate Hoard's retained list/extract memory against a paired wait4 record."""
import argparse
import json
import math
from pathlib import Path
import sys

FORMATS = ('ustar', 'pax')
LIMIT_KIB = {'list': 8192, 'extract': 12288}
SIZES = (1024, 10240, 102400)
SLOPE = 64


def need(ok, why):
    if not ok:
        raise ValueError(why)


def judge(rows):
    readings = {}
    for row in rows:
        op, fmt, count = row['op'], row['fmt'], row['files']
        if op == 'create':
            continue
        key = (op, fmt, count)
        need(key not in readings, f'duplicate memory row {key}')
        peaks = row['peaks_kib']
        a, b, used = (peaks[k] for k in ('gnu-a', 'gnu-b', 'hoard'))
        floor = row['floor_max_kib']
        low, high = min(a, b), max(a, b)
        need(row['status'] == 'measured' and all(math.isfinite(v) for v in (a, b, used, floor)) and
             0 <= floor < min(a, b, used) and (high - low <= 1024 or high <= low * 1.25),
             f'unresolved RSS/control {key}')
        readings[key] = used
    need(set(readings) == {(o, f, n) for o in LIMIT_KIB for f in FORMATS for n in SIZES}, 'wrong read-memory matrix')
    results = []
    for op, limit in LIMIT_KIB.items():
        for fmt in FORMATS:
            peak = readings[op, fmt, SIZES[-1]]
            delta = peak - readings[op, fmt, SIZES[-2]]
            slope = delta * 1000 / (SIZES[-1] - SIZES[-2])
            results.append((f'read-memory-{op}-{fmt}', slope <= SLOPE and peak <= limit,
                            f'slope={slope:.2f}KiB/1000 limit={SLOPE} peak={peak:g}KiB limit={limit}'))
    return results


def selftest():
    rows = [dict(fmt=f, op=o, files=n, peaks_kib={'gnu-a': 2000, 'gnu-b': 2001, 'hoard': 4200},
                 floor_max_kib=1000, status='measured') for o in LIMIT_KIB for f in FORMATS for n in SIZES]
    assert all(ok for _, ok, _ in judge(rows))
    rows[2]['peaks_kib']['hoard'] = 11000
    assert [name for name, ok, _ in judge(rows) if not ok] == ['read-memory-list-ustar']
    for invalid in (rows[:-1], [*rows, rows[0]], [{**rows[0], 'floor_max_kib': 2100}, *rows[1:]]):
        try:
            judge(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError('bad matrix accepted')
    print('PASS read-memory-selftest: bounded green, named growth red, invalid rows refused')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('summary', type=Path, nargs='?')
    parser.add_argument('--selftest', action='store_true')
    a = parser.parse_args()
    if a.selftest:
        selftest()
        return 0
    if a.summary is None:
        parser.error('pass a wait4 summary.jsonl')
    rows = judge([json.loads(line) for line in a.summary.read_text().splitlines()])
    for name, ok, detail in rows:
        print(f'{"PASS" if ok else "FAIL"} {name} {detail}')
    return 0 if all(ok for _, ok, _ in rows) else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, KeyError, ValueError) as error:
        print(f'REFUSED read-memory: {error}', file=sys.stderr)
        sys.exit(2)
