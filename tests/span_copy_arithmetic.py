#!/usr/bin/env python3
"""Count overflow-checked additions in the release record-copy loop."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ROW = 'span-copy-arithmetic'


def cyclic_blocks(body):
    blocks = dict(re.findall(r'^([-A-Za-z0-9_.]+):[^\n]*\n(.*?)(?=^[-A-Za-z0-9_.]+:|\Z)', body, re.M | re.S))
    if not blocks:
        raise ValueError('no LLVM block labels in archive.fill_span')
    edges = {name: set(re.findall(r'\blabel %([-A-Za-z0-9_.]+)', text)) for name, text in blocks.items()}
    for name in blocks:
        seen = set()
        pending = list(edges[name])
        while pending:
            target = pending.pop()
            if target == name:
                yield blocks[name]
                break
            if target not in seen:
                seen.add(target)
                pending.extend(edges[target])


def main():
    root = ROOT / 'target/tests'
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='span-copy-', dir=root) as temporary:
        output = Path(temporary) / 'span.ll'
        env = dict(os.environ, HOME=temporary, TMPDIR=temporary, SHELL='/bin/sh', WOLF_STD=str(ROOT / '.wolf-bin/std'),
                   CARGO_BUILD_JOBS='2', RAYON_NUM_THREADS='2')
        subprocess.run([ROOT / '.wolf-bin/wolf', 'build', '--release', '--emit=llvm-ir', '--deny-warnings',
                        ROOT / 'src/hoard.lu', '-o', output], cwd=ROOT, env=env, check=True, timeout=120)
        bodies = re.findall(r'^define [^\n]*@"?_Warchive\.fill_span\$[^\n]*\n(.*?)^\}',
                            output.read_text(), re.M | re.S)
        if len(bodies) != 1:
            raise ValueError('expected one release archive.fill_span definition')
        loop = '\n'.join(cyclic_blocks(bodies[0]))
        if not re.search(r'\bstore i8\b', loop):
            raise ValueError('no byte store in a cyclic record-copy block')
        count = len(re.findall(r'\bcall\b[^\n]*@llvm\.[su]add\.with\.overflow\.', loop))
        if count:
            print(f'FAIL {ROW}: {count} checked additions in cyclic blocks; expected 0', flush=True)
            return 1
        print(f'PASS {ROW}', flush=True)
        return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (KeyError, ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f'FAIL span-copy-observation: {exc}', file=sys.stderr, flush=True)
        raise SystemExit(1)
