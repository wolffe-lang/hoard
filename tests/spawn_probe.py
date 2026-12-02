#!/usr/bin/env python3
"""Check an already-built native/static spawn probe; never an interpreter run."""
import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAYLOAD = bytes([0, 255, 10, 1, 127, 128, 0, 42])
PIPE_ROWS = ('cz-spawn-pipe-map', 'cz-spawn-binary-bytes', 'cz-spawn-env-inherited', 'cz-spawn-exit-status')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bin', type=pathlib.Path, required=True)
    parser.add_argument('--label', choices=('native', 'static'), required=True)
    args = parser.parse_args()
    binary = args.bin.resolve()
    output = ROOT / 'target/tests/spawn' / args.label
    output.mkdir(parents=True, exist_ok=True)
    for path in (output / 'home', output / 'tmp'):
        path.mkdir(exist_ok=True)
    env = dict(PATH='/usr/bin:/bin', SHELL='/bin/sh', LC_ALL='C', TZ='UTC',
               HOME=str(output / 'home'), TMPDIR=str(output / 'tmp'),
               HOARD_PROBE_SELF=str(binary), HOARD_PROBE_ENV='inherited')
    pins = tomllib.loads((ROOT / 'hoard-oracle.toml').read_text())
    programs = {}
    for name, path in [('probe', binary), ('python3', pathlib.Path(sys.executable)), ('sh', pathlib.Path('/bin/sh'))]:
        first, second = digest(path), digest(path)
        if first != second:
            raise ValueError('probe executable changed: ' + name)
        if sys.platform.startswith('linux') and name in ('python3', 'sh'):
            if first != pins['compression_programs'][name]:
                raise ValueError('probe executable identity differs: ' + name)
        programs[name] = dict(path=str(path), sha256=first, mode=format(path.stat().st_mode & 0o7777, '04o'))
    (output / 'programs.json').write_text(json.dumps(programs, sort_keys=True, indent=2) + '\n')
    observations = {}
    failed = False
    cases = (
        ('pipes', None, b''.join(('PASS ' + name + '\n').encode() for name in PIPE_ROWS), b'', 'cz-spawn-pipe-map'),
        ('stdio', PAYLOAD, PAYLOAD + b'PASS cz-spawn-standard-handles\n', b'ERR', 'cz-spawn-standard-handles'),
        ('shell', None, b'PASS cz-spawn-shell-status\n', b'', 'cz-spawn-shell-status'),
    )
    for mode, data, stdout, stderr, row in cases:
        result = subprocess.run([str(binary), mode], cwd=ROOT, env=env, input=data,
                                capture_output=True, timeout=30)
        observations[mode] = dict(status=result.returncode, stdout=result.stdout.hex(), stderr=result.stderr.hex())
        if result.returncode != 0 or result.stdout != stdout or result.stderr != stderr:
            print('FAIL ' + row, flush=True)
            failed = True
        elif mode == 'pipes':
            for name in PIPE_ROWS:
                print('PASS ' + name, flush=True)
        else:
            print('PASS ' + row, flush=True)
    (output / 'observations.json').write_text(json.dumps(observations, sort_keys=True, indent=2) + '\n')
    print(('FAIL ' if failed else 'PASS ') + 'cz-spawn-' + args.label + '-adequacy', flush=True)
    return int(failed)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print('FAIL cz-spawn-adequacy: ' + str(error), flush=True)
        raise SystemExit(1)
