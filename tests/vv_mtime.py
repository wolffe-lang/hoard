#!/usr/bin/env python3
"""`-cvv` with `--mtime` or `--clamp-mtime`, and `--utc`, which implies the
same long listing (docs/DIVERGENCES.md, entry 6).

For each form, two rows:

- oracle-vv-stored-time-NAME: the oracle's verbose listing shows each
  file's own modification time, the same listing it prints for the same
  command without the time options, although the archive it writes holds
  other times. A later oracle that lists the stored time is noticed;
- hoard-vv-stored-time-NAME: hoard writes the oracle's archive byte for
  byte with the oracle's status, and lists what it wrote: its standard
  error is the oracle's `Treating date` note followed by the oracle's own
  `-tvf` listing of that archive.

    tests/vv_mtime.py [--bin PATH]
"""
import argparse
import hashlib
import os
import pathlib
import subprocess
import tempfile
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
T = 1700000000
OWNERS = ['--owner=0', '--group=0', '--numeric-owner']
PAX = ['--format=pax', '--pax-option=exthdr.name=%d/PaxHeaders/%f,delete=atime,delete=ctime']
# (name, the time options, the other options and operands)
FORMS = [
    ('mtime-at-0', ['--mtime=@0'], ['one']),
    ('utc-listing', ['--utc', '--mtime=2024-01-02 20:02'], ['one']),
    ('mtime-pax-fraction', ['--mtime=@0.5'], PAX + ['one']),
    ('clamp-pax', ['--mtime=@1699999999.5', '--clamp-mtime'], PAX + ['old', 'mid', 'new']),
    ('clamp-at', ['--mtime=@1700000000', '--clamp-mtime'], ['old', 'mid', 'new']),
    ('clamp-day', ['--mtime=2023-11-14', '--clamp-mtime'], ['old', 'mid', 'new']),
    ('clamp-first', ['--clamp-mtime', '--mtime=@1699999999'], ['old', 'mid', 'new']),
]


def run(binary, argv, root, stdin=b''):
    env = dict(PATH=str(root / 'bin') + ':/usr/bin:/bin', LC_ALL='C', TZ='UTC', SHELL='/bin/sh',
               HOME=str(root / 'home'), TMPDIR=str(root / 'home'))
    link = root / 'bin/tar'
    link.unlink(missing_ok=True)
    link.symlink_to(binary)
    p = subprocess.run(['tar'] + argv, executable=str(link), cwd=root / 'work', env=env, input=stdin,
                       capture_output=True, preexec_fn=lambda: os.umask(0o022), timeout=60)
    return p.returncode, p.stdout, p.stderr


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--bin', type=pathlib.Path, default=ROOT / 'target/release/hoard')
    args = parser.parse_args()
    oracle = ROOT / '.oracle/tar'
    pin = tomllib.loads((ROOT / 'hoard-oracle.toml').read_text())['tar']
    if hashlib.sha256(oracle.read_bytes()).hexdigest() != pin['binary_sha256']:
        raise ValueError('oracle binary identity mismatch')
    if not args.bin.is_file():
        raise ValueError('hoard binary not built: %s' % args.bin)
    base = ROOT / 'target/vv-mtime-cases'
    base.mkdir(parents=True, exist_ok=True)
    failed = []
    with tempfile.TemporaryDirectory(dir=base, prefix='case-') as name:
        root = pathlib.Path(name)
        for sub in ('bin', 'home', 'work'):
            (root / sub).mkdir()
        for fname, when in (('one', T), ('old', T - 86400), ('mid', T), ('new', T + 86400)):
            (root / 'work' / fname).write_bytes(b'1' if fname == 'one' else b'abc')
            os.utime(root / 'work' / fname, (when, when))
        for label, times, rest in FORMS:
            argv = ['-cvvf', '-'] + OWNERS + times + rest
            code, archive, err = run(oracle, argv, root)
            plain = run(oracle, ['-cvvf', '-'] + OWNERS + rest, root)
            notes = b''.join(line for line in err.splitlines(keepends=True) if line.startswith(b'tar: '))
            listing = err[len(notes):] if err.startswith(notes) else None
            row = 'oracle-vv-stored-time-' + label
            if code != 0 or listing != plain[2] or archive == plain[1]:
                failed.append(row)
                print('FAIL %s (oracle %r %r)' % (row, code, err[:200]), flush=True)
            else:
                print('PASS ' + row, flush=True)
            row = 'hoard-vv-stored-time-' + label
            stored = run(oracle, ['-tvf', '-', '--numeric-owner'], root, stdin=archive)
            want = (code, archive, notes + stored[1])
            got = run(args.bin.resolve(), argv, root)
            if got != want:
                failed.append(row)
                print('FAIL %s (hoard %r %r; want %r %r)' % (row, got[0], got[2][:200], want[0], want[2][:200]),
                      flush=True)
            else:
                print('PASS ' + row, flush=True)
    if failed:
        print('FAIL vv-stored-time %d of %d rows' % (len(failed), 2 * len(FORMS)), flush=True)
        return 1
    print('PASS vv-stored-time %d rows' % (2 * len(FORMS)))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print('FAIL vv-stored-time: ' + str(error), flush=True)
        raise SystemExit(1)
