#!/usr/bin/env python3
"""Exercise create ordering and the first link chosen for equal inode keys."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EPOCH = 1_700_000_000


def run(binary, work):
    tree = work / 'tree'
    tree.mkdir()
    (tree / 'item-z').write_bytes(b'shared\n')
    (tree / 'item0').write_bytes(b'zero\n')
    (tree / 'é').write_bytes(b'other\n')
    os.link(tree / 'item-z', tree / 'item')
    (tree / 'A').write_bytes(b'upper\n')
    os.link(tree / 'item-z', tree / 'item-a')
    observed = [Path(p) for p in os.listdir(tree)]
    for path in observed:
        os.utime(tree / path, (EPOCH, EPOCH))
    os.utime(tree, (EPOCH, EPOCH))
    ino = {path: (tree / path).stat().st_ino for path in observed}
    shared = ino[Path('item')]
    env = dict(PATH='/usr/bin:/bin', LC_ALL='C', TZ='UTC', SHELL='/bin/sh', HOME=str(work), TMPDIR=str(work))
    for mode, want in [('none', observed), ('name', sorted(observed, key=os.fsencode)),
                       ('inode', sorted(observed, key=ino.__getitem__))]:
        archive = work / f'{mode}.tar'
        p = subprocess.run([binary, '-cf', archive, f'--sort={mode}', '--numeric-owner', 'tree'], cwd=work, env=env,
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        if p.returncode != 0 or p.stdout or p.stderr:
            raise ValueError(f'{mode}: exit={p.returncode}, stdout={p.stdout!r}, stderr={p.stderr!r}')
        names = ['tree', *(f'tree/{path}' for path in want)]
        first = None
        with tarfile.open(archive, 'r:') as f:
            members = f.getmembers()
            if [m.name for m in members] != names:
                raise ValueError(f'{mode}: wrong order, wanted {names!r}, got {[m.name for m in members]!r}')
            for member, path in zip(members[1:], want, strict=True):
                if ino[path] != shared:
                    if not member.isfile() or f.extractfile(member).read() != (tree / path).read_bytes():
                        raise ValueError(f'{mode}: bad regular member {member.name!r}')
                elif first is None:
                    if not member.isfile() or f.extractfile(member).read() != b'shared\n':
                        raise ValueError(f'{mode}: first inode occurrence lacks its payload')
                    first = member.name
                elif not member.islnk() or member.linkname != first:
                    raise ValueError(f'{mode}: wrong hard-link target for {member.name!r}')
        print(f'PASS create-sort-{mode}', flush=True)


def stat_errors(binary, work):
    """An ENOENT after enumeration is distinct from an absent operand."""
    (work / 'absent-link').symlink_to('nowhere')
    (work / 'body').write_bytes(b'hello')
    (work / 'live-link').symlink_to('body')
    (work / 'walk').mkdir()
    (work / 'walk/dangling').symlink_to('nowhere')
    env = dict(PATH='/usr/bin:/bin', LC_ALL='C', TZ='UTC', SHELL='/bin/sh', HOME=str(work), TMPDIR=str(work))
    failure = b'tar: Exiting with failure status due to previous errors\n'
    missing = b': Cannot stat: No such file or directory\n'
    cases = (
        ('absent', ['absent'], 2, b'tar: absent' + missing + failure, []),
        ('dangling-link', ['absent-link'], 0, b'', [('absent-link', tarfile.SYMTYPE, 'nowhere')]),
        ('dangling-follow', ['-h', 'absent-link'], 2, b'tar: absent-link' + missing + failure, []),
        ('live-follow', ['-h', 'live-link'], 0, b'', [('live-link', tarfile.REGTYPE, '')]),
        ('vanished-child', ['-h', 'walk'], 1, b'tar: walk/dangling: File removed before we read it\n',
         [('walk', tarfile.DIRTYPE, '')]),
    )
    for label, argv, status, stderr, members in cases:
        output = work / f'{label}.tar'
        p = subprocess.run(['tar', '-cf', output, '--numeric-owner', '--sort=name', *argv], executable=binary,
                           cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        if (p.returncode, p.stdout, p.stderr) != (status, b'', stderr):
            raise ValueError(f'{label}: exit={p.returncode}, stdout={p.stdout!r}, stderr={p.stderr!r}')
        with tarfile.open(output, 'r:') as f:
            if [(m.name, m.type, m.linkname) for m in f] != members:
                raise ValueError(f'{label}: wrong archive membership')
            if label == 'live-follow' and f.extractfile('live-link').read() != b'hello':
                raise ValueError(f'{label}: followed member lost its payload')
        print(f'PASS create-stat-{label}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bin', type=Path, default=ROOT / 'target/release/hoard')
    args = parser.parse_args()
    evidence = ROOT / 'target/tests'
    evidence.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='create-order-', dir=evidence) as path:
        run(args.bin.resolve(), Path(path))
        stat_errors(args.bin.resolve(), Path(path))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, tarfile.TarError, subprocess.SubprocessError) as exc:
        print(f'FAIL create-sort: {exc}', file=sys.stderr, flush=True)
        raise SystemExit(1)
