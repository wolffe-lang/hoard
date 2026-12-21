#!/usr/bin/env python3
"""Gate create's retained sort, stat and header charges independently of host RSS."""
import argparse
from dataclasses import dataclass
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
EPOCH = 1_700_000_000
PAX = '--pax-option=delete=atime,delete=ctime,exthdr.name=PaxHeaders/entry'
LEDGER = re.compile(rb'CREATE-LEDGER' + rb' (\d+)' * 10 + rb'\n')
SORT_FIXED = 4096
SORT_PER_ENTRY = 384
STAT_FIXED = 4096
STAT_PER_MEMBER = 64
HEADER_FIXED = 4096
HEADER_PER_MEMBER = 64


@dataclass(frozen=True)
class Shape:
    name: str
    files: int
    dirs: int
    populated: int
    size: int
    blocking: int = 20
    historical: bool = False
    fixed_payload: bool = False


SHAPES = (
    Shape('fanout-16', 2048, 128, 128, 512),
    Shape('fanout-256', 2048, 128, 8, 512),
    Shape('historical-b20', 10240, 128, 128, 4096, historical=True),
    Shape('historical-b128', 10240, 128, 128, 4096, blocking=128, historical=True),
    Shape('fixed-40960', 40960, 128, 128, 512, fixed_payload=True),
)


def need(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def fix(path, mode):
    path.chmod(mode)
    os.utime(path, (EPOCH, EPOCH))


def fixture(shape, work):
    """The two historical rows use the original names, contents and metadata."""
    root = work / 'tree'
    root.mkdir()
    expected = ['tree']
    width = shape.files // shape.populated
    tile = bytes(range(256)) * 16
    for d in range(shape.dirs):
        directory = root / f'd{d:03d}'
        directory.mkdir()
        expected.append(str(directory.relative_to(work)))
        if d < shape.populated:
            paths = []
            order = range(width) if shape.historical or shape.fixed_payload else reversed(range(width))
            for j in order:
                i = d * width + j
                if shape.historical:
                    name = 'file-' + 'n' * 100 if i % 80 == 79 else f'f{j:03d}'
                elif shape.fixed_payload:
                    name = f'file-{"n" * 96}{j:04d}' if i % 80 == 79 else f'f{j:03d}'
                else:
                    name = f'f{i:05d}'
                rot = i % 256
                path = directory / name
                path.write_bytes((tile[rot:] + tile[:rot])[:shape.size])
                fix(path, (0o640, 0o644)[i % 2])
                paths.append(str(path.relative_to(work)))
            expected.extend(sorted(paths))
        fix(directory, 0o755)
    fix(root, 0o755)
    return expected


def invoke(binary, argv, work):
    scratch = work / 'scratch'
    scratch.mkdir(exist_ok=True)
    env = dict(PATH='/usr/bin:/bin', LC_ALL='C', TZ='UTC', SHELL='/bin/sh',
               HOME=str(scratch), TMPDIR=str(scratch))
    return subprocess.run([binary, *argv], cwd=work, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)


def create(binary, shape, work, name, *, instrumented=False):
    output = work / name
    p = invoke(binary, ['-cf', name, f'-b{shape.blocking}', '--format=pax', '--sort=name',
                        '--owner=0', '--group=0', '--numeric-owner', PAX, 'tree'], work)
    need(p.returncode == 0 and not p.stdout, f'{shape.name} {name}: exit {p.returncode}: {p.stderr!r}')
    if instrumented:
        match = LEDGER.fullmatch(p.stderr)
        need(match is not None, f'{shape.name}: missing or malformed ledger: {p.stderr!r}')
        return output, tuple(map(int, match.groups()))
    need(not p.stderr, f'{shape.name} {name}: unexpected diagnostic {p.stderr!r}')
    return output


def row(probe, hoard, oracle, shape, work):
    expected = fixture(shape, work)
    output, ledger = create(probe, shape, work, 'probe.tar', instrumented=True)
    with tarfile.open(output, 'r:') as archive:
        need([m.name for m in archive] == expected, f'{shape.name}: wrong member order or membership')
    digest = sha(output)
    for binary, name in ((hoard, 'hoard.tar'), (oracle, 'gnu.tar')):
        if binary:
            need(sha(create(binary, shape, work, name)) == digest, f'{shape.name}: {name} byte mismatch')
    entries, dirs, enumeration, sort, joins, stats, stat_bytes, headers, header_bytes, total = ledger
    need(entries == len(expected) - 1 and dirs == shape.dirs + 1 and stats == headers == len(expected),
         f'{shape.name}: incomplete ledger')
    need(min(enumeration, sort, joins, stat_bytes, header_bytes) >= 0 and
         total >= enumeration + sort + joins + stat_bytes + header_bytes,
         f'{shape.name}: invalid exclusive ledger {ledger}')
    sort_limit = SORT_FIXED + SORT_PER_ENTRY * entries
    stat_limit = STAT_FIXED + STAT_PER_MEMBER * stats
    header_limit = HEADER_FIXED + HEADER_PER_MEMBER * headers
    result = dict(row=shape.name, entries=entries, directories=dirs, enumeration_bytes=enumeration,
                  sort_bytes=sort, child_join_bytes=joins, total_bytes=total, sort_limit=sort_limit,
                  stats=stats, stat_bytes=stat_bytes, stat_limit=stat_limit,
                  headers=headers, header_bytes=header_bytes, header_limit=header_limit,
                  archive_sha256=digest, archive_bytes=output.stat().st_size, oracle=bool(oracle))
    print('CREATE-MEMORY ' + json.dumps(result, sort_keys=True), flush=True)
    sort_ok = sort <= sort_limit
    stat_ok = stat_bytes <= stat_limit
    print(f'{"PASS" if sort_ok else "FAIL"} many-create-{shape.name} sort {sort} limit {sort_limit}', flush=True)
    print(f'{"PASS" if stat_ok else "FAIL"} create-stat-{shape.name} stat {stat_bytes} limit {stat_limit}', flush=True)
    header_ok = header_bytes <= header_limit
    print(f'{"PASS" if header_ok else "FAIL"} create-header-retained-{shape.name} header {header_bytes} limit {header_limit}',
          flush=True)
    return result, sort_ok and stat_ok and header_ok


def header_scope_parity(hoard, oracle, work):
    """Exercise run-owned text and link state across many header scopes."""
    source = work / 'tree'
    source.mkdir(parents=True)
    long = 'a' * 110
    (source / long).write_bytes(b'one')
    (source / 'z-symlink').symlink_to(long)
    os.link(source / long, source / 'z-hardlink')
    for index in range(768):
        (source / f'b{index:04d}-{long[:80]}').touch()
    for item in (*source.iterdir(), source):
        os.utime(item, (EPOCH, EPOCH), follow_symlinks=False)
    rows = (
        ('gnu-index', '-cvvf', 'gnu', 1, ['--owner=wolf:1234', '--group=pack:4321'], True),
        ('pax-stdout', '-cvvf', 'pax', 128, ['--owner=0', '--group=0', PAX], False),
    )
    all_ok = True
    for row, cli, fmt, blocking, owners, index_file in rows:
        sides = []
        for n, binary in enumerate((oracle, hoard)):
            archive = work / f'{row}-{n}.tar'
            index = work / f'{row}-{n}.txt'
            opts = [f'--index-file={index}'] if index_file else []
            result = invoke(binary, [cli, str(archive), f'-b{blocking}', f'--format={fmt}',
                                     '--sort=name', *owners, *opts, 'tree'], work)
            need(result.returncode == 0, f'{row}: {binary.name} failed: {result.stderr!r}')
            text = index.read_bytes() if index_file else result.stdout
            need(len(text) > 65536 and long.encode() in text and b'z-hardlink' in text and b'z-symlink' in text,
                 f'{row}: did not exercise a text flush and both link kinds')
            sides.append((sha(archive), result.stdout, result.stderr, text))
        ok = sides[0] == sides[1]
        print(f'{"PASS" if ok else "FAIL"} create-header-scope-{row}', flush=True)
        all_ok &= ok
    return all_ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bin', type=Path, default=ROOT / 'target/release/hoard')
    parser.add_argument('--oracle', type=Path, default=ROOT / '.oracle/tar')
    parser.add_argument('--probe', type=Path, help='use an already built ledger probe')
    parser.add_argument('--ledger-only', action='store_true', help='local diagnosis without the Linux oracle')
    parser.add_argument('--parity-only', action='store_true', help='only run the header scope command rows')
    parser.add_argument('--only', choices=[s.name for s in SHAPES], action='append')
    args = parser.parse_args()
    oracle = None if args.ledger_only else args.oracle.resolve()
    hoard = None if args.ledger_only else args.bin.resolve()
    need(not args.parity_only or oracle, 'parity requires the pinned oracle')
    if oracle:
        cfg = tomllib.loads((ROOT / 'hoard-oracle.toml').read_text())['tar']
        need(sha(oracle) == cfg['binary_sha256'], 'oracle binary identity mismatch')
    evidence = ROOT / 'target/tests'
    evidence.mkdir(parents=True, exist_ok=True)
    all_ok = True
    with tempfile.TemporaryDirectory(prefix='create-ledger-', dir=evidence) as path:
        work = Path(path)
        if args.parity_only:
            return 0 if header_scope_parity(hoard, oracle, work / 'parity') else 1
        if args.probe:
            probe = args.probe.resolve()
        else:
            # Do not import through the ambient Python path (gate uses -I).
            spec = importlib.util.spec_from_file_location('create_ledger', ROOT / 'tests/create_ledger.py')
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            probe = module.build(work)
        results = []
        for shape in SHAPES:
            if not args.only or shape.name in args.only:
                case = work / shape.name
                case.mkdir()
                result, ok = row(probe, hoard, oracle, shape, case)
                results.append(result)
                all_ok &= ok
        if oracle and not args.only:
            all_ok &= header_scope_parity(hoard, oracle, work / 'parity')
        (evidence / 'many-create.json').write_text(json.dumps(results, indent=2) + '\n')
    return 0 if all_ok else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, OSError, tarfile.TarError, subprocess.SubprocessError) as exc:
        print(f'FAIL many-create-observation: {exc}', file=sys.stderr, flush=True)
        raise SystemExit(2)
