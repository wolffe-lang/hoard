#!/usr/bin/env python3
"""Count per-member reads and PID queries without a CPU timer."""
import argparse
import os
from pathlib import Path
import platform
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DATA_SIZE = 4096
MTIME = 1700000000
RECORD = 10240


def row(name, got, want):
    ok = got == want
    print(f'PASS {name}' if ok else f'FAIL {name}: got {got!r}; expected {want!r}', flush=True)
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bin', required=True, type=Path)
    binary = parser.parse_args().bin.resolve(strict=True)
    top = ROOT / 'target/tests'
    top.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='small-create-', dir=top) as temporary:
        work = Path(temporary)
        env = dict(os.environ, HOME=temporary, TMPDIR=temporary, SHELL='/bin/sh', LC_ALL='C', TZ='UTC')
        for key in ('LD_PRELOAD', 'DYLD_INSERT_LIBRARIES', 'TAR_OPTIONS', 'TAPE'):
            env.pop(key, None)
        if platform.system() == 'Darwin':
            flags, preload = ['-dynamiclib'], 'DYLD_INSERT_LIBRARIES'
        elif platform.system() == 'Linux':
            flags, preload = ['-shared', '-fPIC', '-ldl'], 'LD_PRELOAD'
        else:
            raise ValueError('create counter requires Darwin or Linux')
        library = work / 'create-count.so'
        subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', str(ROOT / 'tests/small_create_count.c'),
                        *flags, '-o', str(library)], cwd=work, env=env, check=True, timeout=30)
        data = {f'file-{i}': bytes((j + i) % 256 for j in range(DATA_SIZE)) for i in range(4)}
        for name, contents in data.items():
            (work / name).write_bytes(contents)
            (work / name).chmod(0o640)
            os.utime(work / name, (MTIME, MTIME))
        receipt = work / 'counts'
        archive = work / 'output.tar'
        instrumented = dict(env, **{preload: str(library), 'HOARD_SMALL_CREATE_COUNTS': str(receipt)})

        def create(fmt, count):
            receipt.unlink(missing_ok=True)
            archive.unlink(missing_ok=True)
            names = list(data)[:count]
            options = ['--pax-option=delete=atime,delete=ctime'] if fmt == 'pax' else []
            result = subprocess.run(['tar', '-cf', archive.name, f'--format={fmt}', *options,
                                     '--numeric-owner', '--owner=0', '--group=0', *names],
                                    executable=binary, cwd=work, env=instrumented,
                                    capture_output=True, timeout=30)
            if (result.returncode, result.stdout, result.stderr) != (0, b'', b''):
                raise ValueError(f'{fmt}/{count} create failed: {result}')
            reads, size, writes, pids = map(int, receipt.read_text().split())
            offsets = []
            got = []
            with tarfile.open(archive, mode='r:') as image:
                for m in image:
                    got.append((m.name, m.mode, m.mtime, m.uid, m.gid, image.extractfile(m).read()))
                    offsets.append(m.offset_data - 512)
            # The fourth header lands in a reused record with old
            # payload bytes. These twelve bytes aren't tarfile fields.
            raw = archive.read_bytes()
            clean = all(raw[at + 500:at + 512] == bytes(12) for at in offsets)
            expected = [(name, 0o640, MTIME, 0, 0, data[name]) for name in names]
            return (reads, size, writes, pids, got == expected, len(raw), clean)

        def odd_spans(fmt):
            # Odd source lengths leave scalar tails, and the nondefault
            # record splits both a small member and a multi-record member.
            sizes = (1025, 1, 1023, 4097)
            names = [f'odd-{i}' for i in range(len(sizes))]
            expected = [(name, bytes((j + 17 * i) % 256 for j in range(size)))
                        for i, (name, size) in enumerate(zip(names, sizes))]
            for name, value in expected:
                path = work / name
                path.write_bytes(value)
                os.utime(path, (MTIME, MTIME))
            archive.unlink(missing_ok=True)
            options = ['--pax-option=delete=atime,delete=ctime'] if fmt == 'pax' else []
            result = subprocess.run(['tar', '-cf', archive.name, '--blocking-factor=3', f'--format={fmt}',
                                     *options, '--numeric-owner', '--owner=0', '--group=0', *names],
                                    executable=binary, cwd=work, env=env, capture_output=True, timeout=30)
            if (result.returncode, result.stdout, result.stderr) != (0, b'', b''):
                raise ValueError(f'{fmt} odd span create failed: {result}')
            position = 0
            header_offsets = []
            for size in sizes:
                header_offsets.append(position)
                position += 512 + (size + 511) // 512 * 512
            expected_size = (position + 1024 + 1535) // 1536 * 1536
            with tarfile.open(archive, mode='r:') as image:
                members = [(m.name, image.extractfile(m).read(), m.offset_data - 512) for m in image]
            wanted = [(name, contents, at) for (name, contents), at in zip(expected, header_offsets)]
            return members == wanted and archive.stat().st_size == expected_size

        checks = []
        for fmt in ('ustar', 'pax'):
            single = create(fmt, 1)
            many = create(fmt, 4)
            print(f'CREATE-COUNTS format={fmt} one={single[:4]} four={many[:4]}', flush=True)
            name = f'create-{fmt}'
            # Member 3 starts its data just 512 bytes before a record edge.
            checks.extend((row(name + '-reads', many[0], 4),
                           row(name + '-pid', many[3] - single[3], 0),
                           row(name + '-control', single[:3], (1, DATA_SIZE, 1)),
                           row(name + '-records', (many[2], many[5]), (2, 2 * RECORD)),
                           row(name + '-contents', (single[4], many[4], many[1]), (True, True, 4 * DATA_SIZE)),
                           row(name + '-odd-span', odd_spans(fmt), True),
                           row(name + '-clean-block', (single[6], many[6]), (True, True))))
        return int(not all(checks))


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as exc:
        print(f'FAIL small-create-observation: {exc}', file=sys.stderr, flush=True)
        raise SystemExit(1)
