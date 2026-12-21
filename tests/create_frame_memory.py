#!/usr/bin/env python3
"""Gate the create-frame RSS contract from an interleaved wait4 summary."""
import argparse
import json
import math
from pathlib import Path
import sys

FORMATS = ('ustar', 'pax')
LIMITS = {1024:4608, 10240:5120, 102400:8192}
HIGH_GROWTH = 3072


def need(ok, why):
    if not ok:
        raise ValueError(why)


def judge(rows):
    peaks = {}
    for row in rows:
        if row['op'] != 'create':
            continue
        key = (row['fmt'],row['files'])
        need(key not in peaks, f'duplicate create-memory row {key}')
        p = row['peaks_kib']
        a,b,h = (p[k] for k in ('gnu-a','gnu-b','hoard'))
        high,low = max(a,b),min(a,b)
        floor = row['floor_max_kib']
        need(row['status']=='measured' and all(math.isfinite(v) for v in (a,b,h,floor)) and
             0 <= floor < min(a,b,h) and (high-low <= 1024 or high <= low*1.25),
             f'unresolved RSS/control {key}')
        peaks[key] = h
    need(set(peaks)=={(f,n) for f in FORMATS for n in LIMITS},'wrong create-memory matrix')
    results=[]
    for fmt in FORMATS:
        h=[peaks[fmt,n] for n in LIMITS]
        rise=h[2]-h[1]
        good=all(p<=limit for p,limit in zip(h,LIMITS.values())) and rise<=HIGH_GROWTH
        results.append((f'create-frame-memory-{fmt}',good,
                        f'peaks_kib={h} limits_kib={list(LIMITS.values())} high_rise={rise:g}KiB limit={HIGH_GROWTH}KiB'))
    return results


def selftest():
    green=[dict(op='create',fmt=f,files=n,peaks_kib={'gnu-a':2000,'gnu-b':2000,'hoard':4000},
                status='measured',floor_max_kib=1200) for f in FORMATS for n in LIMITS]
    assert all(g for _,g,_ in judge(green))
    green[2]['peaks_kib']['hoard']=8000
    assert [k for k,g,_ in judge(green) if not g]==['create-frame-memory-ustar']
    bad=[*green,green[0]]
    try:
        judge(bad)
    except ValueError:
        pass
    else:
        raise AssertionError('duplicate create matrix accepted')
    print('PASS create-frame-selftest: slope-only red, bounded green, duplicate matrix refused')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('summary',type=Path,nargs='?')
    parser.add_argument('--selftest',action='store_true')
    a=parser.parse_args()
    if a.selftest:
        selftest()
        return 0
    if a.summary is None:
        parser.error('pass a wait4 summary.jsonl')
    results=judge([json.loads(line) for line in a.summary.read_text().splitlines()])
    for name,ok,detail in results:
        print(f'{"PASS" if ok else "FAIL"} {name} {detail}')
    return 0 if all(ok for _,ok,_ in results) else 1


if __name__=='__main__':
    try:
        sys.exit(main())
    except (ValueError,OSError,KeyError) as error:
        print(f'REFUSED create-frame-memory: {error}',file=sys.stderr)
        sys.exit(2)
