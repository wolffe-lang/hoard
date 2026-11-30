#!/usr/bin/env python3
"""Which access and change times a create leaves moved, with and without
--atime-preserve.

Each form runs once under the pinned oracle and once under hoard, each on
a fresh tree of its own whose times are set in the past. A row agrees when
both exit alike and, for every path in the tree, both leave its access
time and its change time moved or kept alike. Before the rows, a preflight
reads a file on this file system and checks its access time moves; where
it does not (a `noatime` mount), the rows are reported as not measured.

    tests/atime_preserve.py [--bin PATH]
"""
import argparse
import hashlib
import os
import pathlib
import shutil
import subprocess
import sys
import time
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
OLD = 1600000000 * 10**9
PATHS = ['one', 'empty', 'd', 'd/x', 'ln', 'h', 'h2']
OPERANDS = ['one', 'empty', 'd', 'ln', 'h', 'h2']
FORMS = [
    ('none', [], 'file'), ('none-null', [], 'null'), ('none-h', ['-h'], 'file'),
    ('none-norec', ['--no-recursion'], 'file'), ('preserve', ['--atime-preserve'], 'file'),
    ('preserve-null', ['--atime-preserve'], 'null'), ('preserve-h', ['--atime-preserve', '-h'], 'file'),
    ('preserve-norec', ['--atime-preserve', '--no-recursion'], 'file'),
    ('replace', ['--atime-preserve=replace'], 'file'), ('replace-r', ['--atime-preserve=r'], 'file'),
]


def make_tree(w):
    w.mkdir(parents=True)
    (w / 'one').write_bytes(b'1')
    (w / 'empty').write_bytes(b'')
    (w / 'd').mkdir()
    (w / 'd/x').write_bytes(b'x')
    os.symlink('one', w / 'ln')
    (w / 'h').write_bytes(b'h')
    os.link(w / 'h', w / 'h2')
    for p in ('one', 'empty', 'd/x', 'd', 'h'):
        os.utime(w / p, ns=(OLD, OLD))
    os.utime(w / 'ln', ns=(OLD, OLD), follow_symlinks=False)


def moved(binary, args, dest, w, out):
    make_tree(w)
    before = {p: os.lstat(w / p) for p in PATHS}
    # Past the coarse clock tick, so a change time set now differs.
    time.sleep(0.05)
    target = str(out) if dest == 'file' else '/dev/null'
    env = dict(PATH='/usr/bin:/bin', LC_ALL='C', TZ='UTC', SHELL='/bin/sh', HOME=str(w.parent), TMPDIR=str(w.parent))
    p = subprocess.run(['tar'] + args + ['-cf', target] + OPERANDS, executable=str(binary), cwd=w, env=env,
                       capture_output=True, preexec_fn=lambda: os.umask(0o022), timeout=60)
    after = {p: os.lstat(w / p) for p in PATHS}
    marks = {}
    for path in PATHS:
        marks[path] = ('A' if after[path].st_atime_ns != before[path].st_atime_ns else 'a') + \
                      ('C' if after[path].st_ctime_ns != before[path].st_ctime_ns else 'c')
    return p.returncode, p.stderr, marks


def atime_moves(base):
    probe = base / 'probe'
    probe.write_bytes(b'p')
    os.utime(probe, ns=(OLD, OLD))
    before = os.stat(probe).st_atime_ns
    probe.read_bytes()
    return os.stat(probe).st_atime_ns != before


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--bin', type=pathlib.Path, default=ROOT / 'target/release/hoard')
    args = parser.parse_args()
    oracle = ROOT / '.oracle/tar'
    pin = tomllib.loads((ROOT / 'hoard-oracle.toml').read_text())['tar']
    if hashlib.sha256(oracle.read_bytes()).hexdigest() != pin['binary_sha256']:
        raise ValueError('oracle binary identity mismatch')
    hoard = args.bin.resolve()
    if not hoard.is_file():
        raise ValueError('hoard binary not built: %s' % hoard)
    base = ROOT / 'target/atime-cases'
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    if not atime_moves(base):
        for name, _, _ in FORMS:
            print('NOT-MEASURED atime-%s: reading does not move access times here' % name, flush=True)
        print('NOT-MEASURED atime-preserve %d rows' % len(FORMS))
        return 0
    failed = []
    for name, extra, dest in FORMS:
        results = []
        for label, binary in (('oracle', oracle), ('hoard', hoard)):
            results.append(moved(binary, extra, dest, base / name / label / 'w', base / name / label / 'out.tar'))
        (oc, oe, om), (hc, he, hm) = results
        if (oc, om) == (hc, hm):
            print('PASS atime-%s %s' % (name, ' '.join('%s=%s' % (p, om[p]) for p in PATHS)), flush=True)
        else:
            failed.append('atime-' + name)
            print('FAIL atime-%s (oracle %r %s; hoard %r %s %r)' % (
                name, oc, ' '.join('%s=%s' % (p, om[p]) for p in PATHS), hc,
                ' '.join('%s=%s' % (p, hm[p]) for p in PATHS), he[:160]), flush=True)
    shutil.rmtree(base, ignore_errors=True)
    if failed:
        print('FAIL atime-preserve %d of %d rows' % (len(failed), len(FORMS)))
        return 1
    print('PASS atime-preserve %d rows' % len(FORMS))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print('FAIL atime-preserve: ' + str(error), flush=True)
        raise SystemExit(1)
