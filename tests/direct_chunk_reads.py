#!/usr/bin/env python3
"""Check the pinned lowering avoids read_into's second byte-list copy."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ROWS = (('copy_in', 'chunk-create-direct'), ('read_block', 'chunk-header-direct'),
        ('write_data', 'chunk-extract-direct'))


def calls_by_function(text):
    functions = {}
    for name, body in re.findall(r'^fn @([^ (]+)\([^\n]*\n(.*?)^\}', text, re.M | re.S):
        if name in functions:
            raise ValueError(f'duplicate WIR function {name}')
        functions[name] = re.findall(r'\bcall @([^ (]+)\(', body)
    return functions


def main():
    root = ROOT / 'target/tests'
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='direct-chunks-', dir=root) as folder:
        env = dict(os.environ, HOME=folder, TMPDIR=folder, SHELL='/bin/sh', WOLF_STD=str(ROOT / '.wolf-bin/std'),
                   CARGO_BUILD_JOBS='2', RAYON_NUM_THREADS='2')
        output = Path(folder) / 'reads.wir'
        subprocess.run([ROOT / '.wolf-bin/wolf', 'build', '--deny-warnings', '--emit=wir',
                        ROOT / 'src/hoard.lu', '-o', output], cwd=ROOT, env=env, check=True, timeout=120)
        functions = calls_by_function(output.read_text())
        passed = True
        for function, row in ROWS:
            calls = functions['archive.' + function]
            direct = any(re.search(r'(?:^|\.)fs\.read_chunk$', call) for call in calls)
            indirect = any(re.search(r'(?:^|\.)fs\.read_into$', call) for call in calls)
            ok = direct and not indirect
            print(f'PASS {row}' if ok else f'FAIL {row}: direct={direct} copying={indirect}', flush=True)
            passed &= ok
    return int(not passed)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (KeyError, ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f'FAIL chunk-read-observation: {exc}', file=sys.stderr, flush=True)
        raise SystemExit(1)
