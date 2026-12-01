#!/usr/bin/env python3
"""Truncated archives: rows that hold hoard's behaviour and rows that pin the
oracle's bytes (docs/DIVERGENCES.md, entries 2 and 3).

Each source archive is made here by the pinned oracle from generated files,
cut at a named point, and read from a file and from a pipe with -t, -tv, -x
and -xv (some sources also with member names, the gnu ones also under the
read controls: -R, -i, -B, -n, --no-seek, -b1 and a warning switched off).
Every case gives:

- oracle-truncated-CASE: the oracle's exit status, standard error, standard
  output and extracted tree equal the pins in tests/truncated-archive.json,
  so a later oracle that changes any of them is noticed;
- truncated-CASE, where hoard follows the oracle: hoard equals the oracle in
  all four;
- hoard-truncated-CASE, where the archive ends inside member data, inside a
  header block that holds a nonzero byte, or inside a long-name record:
  hoard's standard output and extracted tree equal the oracle's, and hoard
  prints "Unexpected EOF in archive" then "Error is not recoverable: exiting
  now" with status 2, whatever the oracle prints.

Cases where the archive ends cleanly after an extended or long-name header,
before the member it describes, have only the oracle's pin.

    tests/truncated_archive.py [--bin PATH] [--only TEXT] [--record]
"""
import argparse
import hashlib
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import time
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
PINS = ROOT / 'tests/truncated-archive.json'
T = 1700000000
EOF_LINES = b'tar: Unexpected EOF in archive\ntar: Error is not recoverable: exiting now\n'
OWNERS = ['--owner=0', '--group=0', '--numeric-owner']
TIMES = '--pax-option=exthdr.name=%d/PaxHeaders/%f,delete=atime,delete=ctime'
FORMS = [('file', ['-tf', '../a.tar']), ('file', ['-tvf', '../a.tar']), ('file', ['-xf', '../a.tar']),
         ('file', ['-xvf', '../a.tar']), ('pipe', ['-tf', '-']), ('pipe', ['-tvf', '-']), ('pipe', ['-xf', '-']),
         ('pipe', ['-xvf', '-'])]
# Read controls over the gnu cuts: block numbers, zero blocks ignored, whole
# records, seeking or not, one-block records and a warning switched off.
CONTROLS = [('file', ['-tf', '../a.tar', '-R']), ('pipe', ['-tf', '-', '-R']), ('file', ['-tf', '../a.tar', '-i']),
            ('pipe', ['-xf', '-', '-i']), ('file', ['-tf', '../a.tar', '-B']), ('file', ['-tf', '../a.tar', '--no-seek']),
            ('file', ['-xf', '../a.tar', '-n']), ('file', ['-tf', '../a.tar', '-b1']), ('pipe', ['-xf', '-', '-b1']),
            ('file', ['-tf', '../a.tar', '--warning=no-alone-zero-block'])]
NAMED = [('file', ['-xf', '../a.tar', 'd/f']), ('pipe', ['-xf', '-', 'd/f']), ('file', ['-tf', '../a.tar', 'g']),
         ('file', ['-xf', '../a.tar', 'g']), ('file', ['-xf', '../a.tar', 'd']), ('pipe', ['-xf', '-', 'd'])]


def touch(path):
    os.utime(path, ns=(T * 10**9, T * 10**9), follow_symlinks=False)


def make_files(work):
    (work / 'd').mkdir()
    (work / 'f').write_bytes(b'abc\n')
    (work / 'big').write_bytes(bytes((i * 7) % 251 for i in range(123456)))
    (work / ('L' * 120)).write_bytes(b'long')
    (work / 'd/f').write_bytes(b'abc\n')
    (work / 'd/big').write_bytes(bytes((i * 11) % 251 for i in range(123456)))
    os.symlink('/abs/target', work / 'd/abs')
    (work / 'g').write_bytes(b'tail\n')
    os.chmod(work / 'd', 0o750)
    for p in sorted(work.rglob('*'), key=lambda p: -len(p.parts)):
        touch(p)


def members(data):
    """(offset, typeflag, name, size) of every header block, our own reader."""
    out, at = [], 0
    while at + 512 <= len(data):
        h = data[at:at + 512]
        if h == bytes(512):
            at += 512
            continue
        size = int(h[124:136].split(b'\0')[0].strip() or b'0', 8)
        kind = h[156:157]
        out.append((at, kind, h[0:100].split(b'\0')[0].decode(), size))
        at += 512 + (0 if kind in b'123456' else (size + 511) // 512 * 512)
    return out


def header_of(data, name):
    return [m[0] for m in members(data) if m[2] == name and m[1] not in (b'x', b'g', b'L', b'K')][-1]


def sources(oracle, work, tmp):
    env = dict(LC_ALL='C', TZ='UTC', SHELL='/bin/sh', HOME=str(tmp), TMPDIR=str(tmp))

    def make(*args):
        p = subprocess.run(['tar'] + list(args), executable=str(oracle), cwd=work, env=env, capture_output=True,
                           preexec_fn=lambda: os.umask(0o022))
        if p.returncode != 0:
            raise ValueError('oracle could not make a source archive: %r' % p.stderr)
        return p.stdout
    stamp = OWNERS + ['--mtime=@1700000000']
    out = {
        'gnu': make('--format=gnu', '-cf', '-', *stamp, 'f', 'big'),
        'ustar': make('--format=ustar', '-cf', '-', *stamp, 'f', 'big'),
        'pax': make('--format=pax', '-cf', '-', *stamp, TIMES, 'f', 'big'),
        'paxx': make('--format=pax', '-cf', '-', *OWNERS, '--mtime=@1700000000.5', TIMES, 'f', 'big'),
        'gnulong': make('--format=gnu', '-cf', '-', *stamp, 'f', 'L' * 120),
        'paxlong': make('--format=pax', '-cf', '-', *stamp, TIMES, 'f', 'L' * 120),
        'dirs': make('--format=gnu', '-cf', '-', *stamp, '--no-recursion', 'd', 'd/f', 'd/abs', 'd/big', 'g'),
        'glob': make('--format=pax', '-cf', '-', *stamp, '--pax-option=comment=x,' + TIMES[13:], 'g'),
    }
    return out


def cuts(src):
    """Every case: (source, cut, class, archive bytes, forms)."""
    out = []
    for fmt in ('gnu', 'ustar', 'pax'):
        a = src[fmt]
        hdr = header_of(a, 'big')
        data = hdr + 512
        end = data + 123904
        for name, cls, cut in [
                ('data-start', 'report', a[:data]), ('data-mid', 'report', a[:data + 1000]),
                ('data-edge', 'report', a[:data + 5120]), ('data-last-byte', 'report', a[:data + 123455]),
                ('padding', 'report', a[:data + 123456]), ('padding-30', 'report', a[:data + 123486]),
                ('header-1', 'report', a[:hdr + 1]), ('header-300', 'report', a[:hdr + 300]),
                ('header-500', 'report', a[:hdr + 500]), ('header-511', 'report', a[:hdr + 511]),
                ('partial-nonzero', 'report', a[:end] + bytes(100) + b'x'),
                ('partial-nonzero-last', 'report', a[:end] + bytes(510) + b'x'),
                ('garbage-after', 'report', a[:end] + b'garbage'),
                ('first-1', 'match', a[:1]), ('first-300', 'match', a[:300]), ('first-511', 'match', a[:511]),
                ('no-end', 'match', a[:end]), ('one-zero', 'match', a[:end + 512]),
                ('partial-zero', 'match', a[:end + 100]), ('zero-then-partial-zero', 'match', a[:end + 612]),
                ('zero-then-partial-nonzero', 'match', a[:end + 512] + b'garbage')]:
            out.append((fmt, name, cls, cut, FORMS + (CONTROLS if fmt == 'gnu' else [])))
    out.append(('gnu', 'first-zero-300', 'match', bytes(300), FORMS))
    a = src['paxx']
    xh = [m[0] for m in members(a) if m[1] == b'x'][-1]
    out += [('paxx', 'x-header-200', 'report', a[:xh + 200], FORMS),
            ('paxx', 'x-data-10', 'match', a[:xh + 522], FORMS),
            ('paxx', 'after-x', 'report', a[:xh + 1024], FORMS),
            ('paxx', 'main-after-x-100', 'report', a[:xh + 1124], FORMS)]
    for fmt, kind, payload_cls in (('gnulong', b'L', 'report'), ('paxlong', b'x', 'match')):
        a = src[fmt]
        lh = [m[0] for m in members(a) if m[1] == kind][-1]
        out += [(fmt, 'long-header-100', 'report', a[:lh + 100], FORMS),
                (fmt, 'long-data-50', payload_cls, a[:lh + 562], FORMS),
                (fmt, 'after-long', 'report', a[:lh + 1024], FORMS),
                (fmt, 'main-after-long-20', 'report', a[:lh + 1044], FORMS)]
    a = src['dirs']
    hdr = header_of(a, 'd/big')
    data = hdr + 512
    out += [('dirs', 'data-mid', 'report', a[:data + 1000], FORMS + NAMED),
            ('dirs', 'data-edge', 'report', a[:data + 5120], FORMS + NAMED),
            ('dirs', 'padding', 'report', a[:data + 123456], FORMS + NAMED),
            ('dirs', 'header-300', 'report', a[:hdr + 300], FORMS + NAMED),
            ('dirs', 'end-before-g', 'match', a[:data + 123904], FORMS + NAMED)]
    a = src['glob']
    gh = [m[0] for m in members(a) if m[1] == b'g'][0]
    out += [('glob', 'g-data-5', 'match', a[:gh + 517], FORMS + NAMED[2:4]),
            ('glob', 'g-header-100', 'match', a[:gh + 100], FORMS + NAMED[2:4]),
            ('glob', 'after-g', 'match', a[:gh + 1024], FORMS + NAMED[2:4])]
    # The end marker right after an extension record: the member it
    # describes is still lost.
    for fmt, kind in (('paxx', b'x'), ('gnulong', b'L'), ('paxlong', b'x')):
        a = src[fmt]
        at = [m[0] for m in members(a) if m[1] == kind][-1] + 1024
        out += [(fmt, 'ext-two-zero', 'report', a[:at] + bytes(1024), FORMS + CONTROLS[2:4]),
                (fmt, 'ext-one-zero', 'report', a[:at] + bytes(512), FORMS + CONTROLS[2:4]),
                (fmt, 'ext-partial-zero', 'report', a[:at] + bytes(100), FORMS + CONTROLS[2:4]),
                (fmt, 'ext-zero-to-record', 'report', a[:at] + bytes(10240 - at % 10240), FORMS + CONTROLS[2:4])]
    cases = []
    for fmt, name, cls, data, forms in out:
        for how, argv in forms:
            label = '%s-%s-%s-%s' % (fmt, name, how, ''.join(a.strip('-').replace('../a.tar', '').replace('/', '')
                                                                 for a in argv[:1] + argv[2:]))
            cases.append((label, cls, data, how, argv))
    return cases


def snapshot(top, since):
    rows = []
    for dirpath, dirnames, filenames in os.walk(top):
        dirnames.sort()
        for name in sorted(dirnames + filenames):
            p = pathlib.Path(dirpath) / name
            s = p.lstat()
            row = [str(p.relative_to(top)), stat.S_IFMT(s.st_mode), oct(stat.S_IMODE(s.st_mode)), s.st_uid, s.st_gid,
                   'recent' if s.st_mtime_ns >= since else s.st_mtime_ns]
            if stat.S_ISREG(s.st_mode):
                row += [s.st_size, hashlib.sha256(p.read_bytes()).hexdigest()]
            elif stat.S_ISLNK(s.st_mode):
                row.append(os.readlink(p))
            rows.append(row)
    return rows


def run(binary, case, base):
    label, cls, data, how, argv = case
    side = base / hashlib.sha256(str(binary).encode()).hexdigest()[:8] / label
    for sub in ('bin', 'home', 'work'):
        (side / sub).mkdir(parents=True, exist_ok=True)
    (side / 'bin/tar').symlink_to(binary)
    (side / 'a.tar').write_bytes(data)
    env = dict(PATH=str(side / 'bin') + ':/usr/bin:/bin', LC_ALL='C', TZ='UTC', SHELL='/bin/sh',
               HOME=str(side / 'home'), TMPDIR=str(side / 'home'))
    since = time.time_ns() - 2 * 10**9
    p = subprocess.run(['tar'] + argv, executable=str(side / 'bin/tar'), cwd=side / 'work', env=env,
                       input=data if how == 'pipe' else b'', capture_output=True,
                       preexec_fn=lambda: os.umask(0o022), timeout=120)
    return p.returncode, p.stdout, p.stderr, snapshot(side / 'work', since)


def digest(value):
    return hashlib.sha256(value if isinstance(value, bytes) else json.dumps(value).encode()).hexdigest()[:16]


def pin_of(result, texts):
    code, out, err, tree = result
    err = err.decode('latin-1')
    if err not in texts:
        texts.append(err)
    return [code, texts.index(err), digest(out), digest(tree)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--bin', type=pathlib.Path, default=ROOT / 'target/release/hoard')
    parser.add_argument('--only')
    parser.add_argument('--record', action='store_true')
    args = parser.parse_args()
    if args.record and args.only:
        raise ValueError('--record rewrites every pin; it takes no --only')
    oracle = ROOT / '.oracle/tar'
    pin = tomllib.loads((ROOT / 'hoard-oracle.toml').read_text())['tar']
    if hashlib.sha256(oracle.read_bytes()).hexdigest() != pin['binary_sha256']:
        raise ValueError('oracle binary identity mismatch')
    if os.geteuid() != 0:
        raise ValueError('the truncation rows run as container root')
    hoard = None if args.record else args.bin.resolve()
    if hoard is not None and not hoard.is_file():
        raise ValueError('hoard binary not built: %s' % hoard)
    base = ROOT / 'target/truncated-cases'
    subprocess.run(['rm', '-rf', str(base)], check=True)
    base.mkdir(parents=True)
    os.umask(0o022)
    with tempfile.TemporaryDirectory(dir=base, prefix='source-') as name:
        tmp = pathlib.Path(name)
        (tmp / 'work').mkdir()
        make_files(tmp / 'work')
        cases = cuts(sources(oracle, tmp / 'work', tmp))
    names = [c[0] for c in cases]
    if len(names) != len(set(names)):
        raise ValueError('duplicate case names')
    if args.only:
        cases = [c for c in cases if args.only in c[0]]
    pins = {'texts': [], 'cases': {}} if args.record else json.loads(PINS.read_text())
    failed = []
    rows = 0
    for case in cases:
        label, cls = case[0], case[1]
        oracle_result = run(oracle, case, base)
        if args.record:
            pins['cases'][label] = pin_of(oracle_result, pins['texts'])
            continue
        texts = list(pins['texts'])
        rows += 1
        if pin_of(oracle_result, texts) != pins['cases'].get(label):
            failed.append('oracle-truncated-' + label)
        else:
            print('PASS oracle-truncated-' + label, flush=True)
        row = ('hoard-truncated-' if cls == 'report' else 'truncated-') + label
        rows += 1
        code, out, err, tree = run(hoard, case, base)
        want = (2, oracle_result[1], EOF_LINES, oracle_result[3]) if cls == 'report' else oracle_result
        if (code, out, err, tree) != want:
            failed.append(row)
            why = [k for k, x, y in zip(('exit', 'stdout', 'stderr', 'tree'), (code, out, err, tree), want) if x != y]
            print('FAIL %s (%s; hoard %r %r)' % (row, ' '.join(why), code, err[:160]), flush=True)
        else:
            print('PASS ' + row, flush=True)
    for row in failed:
        if row.startswith('oracle-'):
            print('FAIL %s (the oracle changed: review the divergence)' % row, flush=True)
    subprocess.run(['rm', '-rf', str(base)])
    if args.record:
        PINS.write_text(json.dumps(pins, indent=0, sort_keys=True) + '\n')
        print('recorded %d oracle pins' % len(pins['cases']))
        return 0
    if failed:
        print('FAIL truncated-archive %d of %d rows' % (len(failed), rows), flush=True)
        return 1
    print('PASS truncated-archive %d rows over %d cases' % (rows, len(cases)))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print('FAIL truncated-archive: ' + str(error), flush=True)
        raise SystemExit(1)
