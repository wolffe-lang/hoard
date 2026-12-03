#!/usr/bin/env python3
"""Pinned read-filter concatenation observations and approved safe equivalents."""
import argparse
import hashlib
import importlib.util
from importlib.machinery import SourceFileLoader
import json
import os
import pathlib
import platform
import resource
import subprocess
import tempfile
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
FORMS = (
    ('brace', 'probe-filter pre${HOARD_FILTER_ARG}post', "probe-filter 'prefixture valuepost'"),
    ('quote', 'probe-filter "$HOARD_FILTER_ARG"x', "probe-filter 'fixture valuex'"),
)


def stable(samples):
    if len(samples) != 20 or any(sample != samples[0] for sample in samples):
        raise ValueError('twenty identical complete observations required')
    return samples[0]


def digest(observation):
    data = json.dumps(observation, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(data).hexdigest()


def load(name):
    spec = importlib.util.spec_from_loader(name, SourceFileLoader(name, str(ROOT / 'tools' / name)))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(binary, program, work, env):
    def pre():
        os.umask(0o022)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    result = subprocess.run(['tar', '-I', program, '-tf', 'input.tar'], executable=str(binary),
                            cwd=work, env=env, capture_output=True, preexec_fn=pre, timeout=30)
    return dict(status=result.returncode, stdout_hex=result.stdout.hex(), stderr_hex=result.stderr.hex())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record', type=pathlib.Path)
    parser.add_argument('--control', action='store_true')
    parser.add_argument('--bin', type=pathlib.Path, default=ROOT / 'target/release/hoard')
    parser.add_argument('--label', choices=('native', 'release', 'static'), default='release')
    args = parser.parse_args()
    if platform.system() != 'Linux':
        raise ValueError('GNU observations require the pinned Linux image')
    runtime = load('compression-runtime')
    environment = load('compression-env')
    pins = tomllib.loads((ROOT / 'hoard-oracle.toml').read_text())
    packages = pathlib.Path('/opt/oracle-packages.tsv').read_bytes()
    if hashlib.sha256(packages).hexdigest() != pins['environment']['packages_sha256']:
        raise ValueError('package closure differs from pin')
    env = environment.compression_environment(ROOT)
    programs = environment.verify_program_identities(ROOT, env, pins)
    if not args.record and not args.control:
        candidate = args.bin.resolve()
        first = hashlib.sha256(candidate.read_bytes()).hexdigest()
        if first != hashlib.sha256(candidate.read_bytes()).hexdigest():
            raise ValueError('candidate changed during identification')
        programs['candidate'] = dict(path=str(candidate), sha256=first)
    output = ROOT / 'target/tests/filter-read-concat' / args.label
    output.mkdir(parents=True, exist_ok=True)
    samples = {}
    observed = {}
    failed = False
    with tempfile.TemporaryDirectory(prefix='concat-', dir=env['TMPDIR']) as folder:
        work = pathlib.Path(folder)
        (work / 'bin').mkdir()
        helper = work / 'bin/probe-filter'
        helper.write_bytes(runtime.FILTER)
        helper.chmod(0o755)
        programs['probe-filter'] = dict(sha256=hashlib.sha256(runtime.FILTER).hexdigest(), mode='0755')
        env['PATH'] = str(work / 'bin') + ':' + env['PATH']
        env['HOARD_FILTER_ARG'] = 'fixture value'
        (work / 'one').write_bytes(b'1')
        os.utime(work / 'one', (1700000000, 1700000000))
        plain = runtime.run(ROOT / '.oracle/tar', ['--owner=0', '--group=0', '--numeric-owner',
                            '--mtime=@1700000000', '-cf', '-', 'one'], work, env)
        if plain['status'] != 0 or plain['stderr']:
            raise ValueError('plain fixture creation failed')
        (work / 'input.tar').write_bytes(plain['stdout'])
        (output / 'programs.json').write_text(json.dumps(programs, sort_keys=True, indent=2) + '\n')
        control = run(ROOT / '.oracle/tar', FORMS[0][2], work, env)
        if control != dict(status=0, stdout_hex=b'one\n'.hex(),
                           stderr_hex=b'ARGS ["prefixture valuepost", "-d"]\n'.hex()):
            raise ValueError('safe equivalent control differs: ' + repr(control))
        print('PASS filter-read-concat-control', flush=True)
        if args.control:
            return 0
        for label, written, equivalent in FORMS:
            samples[label] = [run(ROOT / '.oracle/tar', written, work, env) for _ in range(20)]
            (output / 'samples.json').write_text(json.dumps(samples, sort_keys=True, indent=2) + '\n')
            observed[label] = stable(samples[label])
            if args.record:
                print('MEASURE oracle-filter-read-concat-%s repeats=20 sha256=%s' %
                      (label, digest(observed[label])), flush=True)
                continue
            expected = json.loads((ROOT / 'tests/filter-read-concat-oracle.json').read_text())
            if observed[label] != expected['observations'][label]:
                print('FAIL oracle-filter-read-concat-' + label, flush=True)
                failed = True
            else:
                print('PASS oracle-filter-read-concat-' + label, flush=True)
            want = run(ROOT / '.oracle/tar', equivalent, work, env)
            got = run(args.bin.resolve(), written, work, env)
            (output / ('hoard-' + label + '.json')).write_text(json.dumps(dict(want=want, got=got), sort_keys=True, indent=2) + '\n')
            if want['status'] != 0 or got != want:
                print('FAIL hoard-filter-read-concat-' + label, flush=True)
                failed = True
            else:
                print('PASS hoard-filter-read-concat-' + label, flush=True)
    if args.record:
        payload = dict(schema=1, repeats=20, observations=observed,
                       digests={label: digest(value) for label, value in observed.items()})
        args.record.write_text(json.dumps(payload, sort_keys=True, indent=2) + '\n')
        print('MEASUREMENT GNU observations only; no hoard acceptance claim', flush=True)
    return int(failed)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print('FAIL filter-read-concat: ' + str(error), flush=True)
        raise SystemExit(1)
