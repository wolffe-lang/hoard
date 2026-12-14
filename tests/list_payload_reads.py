#!/usr/bin/env python3
"""Observe actual bytes read, not CPU time, during an uncompressed listing."""
import argparse
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BLOCK = 512
PAYLOAD = bytes(range(256)) * 4096 + b'!'
PADDED = (len(PAYLOAD) + BLOCK - 1) // BLOCK * BLOCK
HEADERS = 4 * BLOCK  # Two ordinary headers and two end blocks.


def header(name, size):
    member = tarfile.TarInfo(name)
    member.size = size
    return member.tobuf(tarfile.USTAR_FORMAT)


def row(name, actual, expected):
    ok = actual == expected
    print(f'PASS {name}' if ok else f'FAIL {name}: got {actual!r}; expected {expected!r}', flush=True)
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bin', type=Path, required=True)
    args = parser.parse_args()
    binary = args.bin.resolve(strict=True)
    top = ROOT / 'target/tests'
    top.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='list-payload-', dir=top) as temporary:
        work = Path(temporary)
        env = dict(os.environ, HOME=temporary, TMPDIR=temporary, SHELL='/bin/sh', LC_ALL='C', TZ='UTC')
        library = work / 'count.so'
        if platform.system() == 'Darwin':
            link, preload = ['-dynamiclib'], 'DYLD_INSERT_LIBRARIES'
        elif platform.system() == 'Linux':
            link, preload = ['-shared', '-fPIC', '-ldl'], 'LD_PRELOAD'
        else:
            raise ValueError('read counter requires Darwin or Linux')
        subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', str(ROOT / 'tests/list_read_count.c'),
                        *link, '-o', str(library)], cwd=work, env=env, check=True, timeout=30)
        payload = header('data', len(PAYLOAD)) + PAYLOAD + bytes(PADDED - len(PAYLOAD))
        image = payload + header('next', 0) + bytes(2 * BLOCK)
        archive = work / 'archive.tar'
        archive.write_bytes(image)
        fifo = work / 'archive.fifo'
        os.mkfifo(fifo)

        def invoke(path, data=None, stdin=None, trace=False, options=('-tRf',), tail=(),
                   *, observed_path=None, pass_fds=()):
            child_env = env.copy()
            result = work / 'bytes-read'
            if trace:
                result.unlink(missing_ok=True)
                child_env.update({preload: str(library), 'HOARD_COUNT_RESULT': str(result),
                                  'HOARD_COUNT_INPUT': '' if path == '-' else str(observed_path or path)})
            done = subprocess.run(['tar', *options, str(path), *tail], executable=binary, cwd=work,
                                  env=child_env, input=data, stdin=stdin, pass_fds=pass_fds,
                                  capture_output=True, timeout=30)
            captured = (done.returncode, done.stdout, done.stderr)
            return (captured, int(result.read_text()) if result.is_file() else None) if trace else captured

        named, named_bytes = invoke(archive, trace=True)
        pipe, pipe_bytes = invoke('-', image, trace=True)
        drain, drain_bytes = invoke(archive, trace=True, tail=('--no-seek',))
        seek, seek_bytes = invoke(archive, trace=True, tail=('--no-seek', '--seek'))
        redirected = work / 'redirected.tar'
        redirect_prefix = b'nonzero initial input offset\n'
        redirected.write_bytes(redirect_prefix + image)
        with redirected.open('rb') as stream:
            stream.seek(len(redirect_prefix))
            redirected_result, redirected_bytes = invoke('-', stdin=stream, trace=True)
        # /dev/fd/N may open a fresh description or duplicate the current
        # description. In either case make block zero begin at its real
        # offset and observe reads from the underlying file's identity.
        with redirected.open('rb') as stream:
            stream.seek(len(redirect_prefix))
            fd_path = Path(f'/dev/fd/{stream.fileno()}')
            fd = os.open(fd_path, os.O_RDONLY)
            try:
                position = os.lseek(fd, 0, os.SEEK_CUR)
            finally:
                os.close(fd)
            if position == 0:
                redirected.write_bytes(image)
            elif position != len(redirect_prefix):
                raise ValueError(f'unexpected descriptor alias position {position}')
            descriptor_result, descriptor_bytes = invoke(fd_path, trace=True, observed_path=redirected,
                                                         pass_fds=(stream.fileno(),))
        with subprocess.Popen([sys.executable, '-I', '-c',
                               'import sys; open(sys.argv[1], "wb").write(open(sys.argv[2], "rb").read())',
                               str(fifo), str(archive)], cwd=work, env=env) as writer:
            try:
                named_pipe, fifo_bytes = invoke(fifo, trace=True, tail=('--seek',))
                fifo_status = writer.wait(timeout=30)
            finally:
                if writer.poll() is None:
                    writer.kill()
        next_block = 1 + PADDED // BLOCK
        expected = (0, f'block 0: data\nblock {next_block}: next\n'
                       f'block {next_block + 1}: ** Block of NULs **\n'.encode(), b'')
        checks = [row('list-seekable-output', named, expected), row('list-pipe-output', pipe, expected),
                  row('list-named-pipe-output', (fifo_status, named_pipe), (0, expected)),
                  row('list-redirected-output', redirected_result, expected),
                  row('list-fd-path-output', descriptor_result, expected),
                  row('list-seek-option-output', (drain, seek), (expected, expected)),
                  row('list-seekable-payload', None if named_bytes is None else named_bytes - HEADERS, 0),
                  row('list-pipe-payload', None if pipe_bytes is None else pipe_bytes - HEADERS, PADDED),
                  row('list-named-pipe-payload', None if fifo_bytes is None else fifo_bytes - HEADERS, PADDED),
                  row('list-redirected-payload', None if redirected_bytes is None else redirected_bytes - HEADERS, 0),
                  row('list-fd-path-payload', None if descriptor_bytes is None else descriptor_bytes - HEADERS, 0),
                  row('list-no-seek-payload', None if drain_bytes is None else drain_bytes - HEADERS, PADDED),
                  # Match the default path so restoring that path's drain in
                  # a plant does not create a second red for the same file.
                  row('list-seek-reenabled', seek_bytes, named_bytes)]

        for kind, data in (('short-data', payload[:BLOCK + len(PAYLOAD) - 1]),
                           ('short-padding', payload[:-1]), ('exact-boundary', payload)):
            archive.write_bytes(data)
            if kind == 'exact-boundary':
                want = (0, b'data\n', b'')
            else:
                want = (2, b'data\n', b'tar: Unexpected EOF in archive\n'
                        b'tar: Error is not recoverable: exiting now\n')
            got = (invoke(archive, options=('-tf',)), invoke('-', data, options=('-tf',)))
            checks.append(row('list-' + kind, got, (want, want)))
        archive.write_bytes(image)
        # The archive contains 1,051,136 bytes; account for rounding to the
        # default 10,240-byte record even though the payload was not read.
        got = [invoke(archive, options=('--totals', '-tf')), invoke('-', image, options=('--totals', '-tf'))]
        checks.append(row('list-seekable-totals', [
            (code, out, bool(re.fullmatch(rb'Total bytes read: 1054720 \([^\n]+\)\n', err)))
            for code, out, err in got], [(0, b'data\nnext\n', True)] * 2))
        return 0 if all(checks) else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f'FAIL list-payload-observation: {exc}', file=sys.stderr)
        raise SystemExit(1)
