#!/usr/bin/env python3
"""Count the writer's calls to the allocate-then-copy main-header encoder."""
import argparse
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ROW = 'create-header-block-copy'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT)
    source = parser.parse_args().source.resolve(strict=True)
    root = source / 'target/tests'
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='header-copy-', dir=root) as folder:
        output = Path(folder) / 'create.wir'
        env = dict(os.environ, HOME=folder, TMPDIR=folder, SHELL='/bin/sh',
                   WOLF_STD=str(source / '.wolf-bin/std'), CARGO_BUILD_JOBS='2', RAYON_NUM_THREADS='2')
        subprocess.run([source / '.wolf-bin/wolf', 'build', '--deny-warnings', '--emit=wir',
                        source / 'src/hoard.lu', '-o', output], cwd=source, env=env, check=True, timeout=120)
        parse = runpy.run_path(str(ROOT / 'tests/direct_chunk_reads.py'))['calls_by_function']
        calls = parse(output.read_text())['archive.write_header']
        buffered = sum(bool(re.search(r'(?:^|\.)header\.member_pax$', c)) for c in calls)
        direct = sum(bool(re.search(r'(?:^|\.)header\.member_in_record$', c)) for c in calls)
        if (buffered, direct) != (0, 1):
            print(f'FAIL {ROW}: buffered={buffered}, direct={direct}; expected buffered=0, direct=1', flush=True)
            return 1
        print(f'PASS {ROW}', flush=True)
        return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (KeyError, ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f'FAIL create-header-block-observation: {exc}', file=sys.stderr, flush=True)
        raise SystemExit(1)
