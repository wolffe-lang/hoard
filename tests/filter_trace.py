#!/usr/bin/env python3
"""Diagnostic libc-call ordering with uninstrumented controls, not conformance."""
import argparse
import hashlib
import importlib.util
import json
import os
import pathlib
import subprocess
import tempfile
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def owned(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'tests' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bin', type=pathlib.Path, required=True)
    parser.add_argument('--bin-sha256', required=True)
    parser.add_argument('--candidate-head', required=True)
    parser.add_argument('--measurement-head', required=True)
    args = parser.parse_args()
    short = owned('filter_short_write')
    runtime = short.load('compression-runtime')
    oracle = short.load('compression-oracle')
    environment = short.load('compression-env')
    pins = tomllib.loads((ROOT / 'hoard-oracle.toml').read_text())
    if runtime.sha(pathlib.Path('/opt/oracle-packages.tsv').read_bytes()) != pins['environment']['packages_sha256']:
        raise ValueError('package closure differs')
    candidate = args.bin.resolve()
    if digest(candidate) != args.bin_sha256:
        raise ValueError('candidate identity differs')
    env = environment.compression_environment(ROOT)
    programs = environment.verify_program_identities(ROOT, env, pins)
    programs['candidate'] = dict(sha256=digest(candidate), source_head=args.candidate_head)
    output = ROOT / 'target/tests/filter-trace'
    output.mkdir(parents=True, exist_ok=True)
    library = output / 'trace.so'
    control = output / 'control'
    cc = pathlib.Path('/usr/bin/cc')
    for label, command in (
        ('library-build', [str(cc), '-shared', '-fPIC', '-Wall', '-Wextra', '-Werror',
                           str(ROOT/'tests/filter_trace.c'), '-ldl', '-o', str(library)]),
        ('control-build', [str(cc), '-Wall', '-Wextra', '-Werror',
                           str(ROOT/'tests/filter_trace_control.c'), '-o', str(control)])):
        built = subprocess.run(command, env=env, capture_output=True)
        (output/(label+'.stdout')).write_bytes(built.stdout)
        (output/(label+'.stderr')).write_bytes(built.stderr)
        print('END %s exit=%d' % (label, built.returncode), flush=True)
        if built.returncode:
            return built.returncode
    for name, path in (('diagnostic-cc', cc), ('diagnostic-library', library), ('diagnostic-control', control)):
        first, second = digest(path), digest(path)
        if first != second:
            raise ValueError('diagnostic executable changed')
        programs[name] = dict(path=str(path), sha256=first)
    control_log = output / 'control.trace'
    traced = dict(env, LD_PRELOAD=str(library), HOARD_TRACE_LOG=str(control_log))
    for mode, control_env in (('plain', env), ('traced', traced)):
        p = subprocess.run([str(control)], env=control_env, capture_output=True, timeout=30)
        if p.returncode or p.stdout != b'x' or p.stderr:
            raise ValueError('owned trace control failed: ' + mode)
    text = control_log.read_text()
    for required in ('op=pipe ', 'op=fork-before ', 'op=fork-after ', 'op=execve-before ',
                     'op=write-before ', 'op=write-after ', 'op=read-after ', 'op=close '):
        if required not in text:
            raise ValueError('trace control missed ' + required)
    print('PASS filter-trace-owned-control', flush=True)
    (output/'programs.json').write_text(json.dumps(programs, sort_keys=True, indent=2)+'\n')
    samples = []
    os.umask(0o022)
    with tempfile.TemporaryDirectory(prefix='filter-trace-', dir=env['TMPDIR']) as folder:
        base = pathlib.Path(folder)
        cases = {case.name: case for case in runtime.cases()}
        for name in short.NAMES:
            case = cases[name]
            work = base/name
            work.mkdir()
            source, members = runtime.fixture(work, oracle)
            runtime.plain_pair(case.fmt, work, source, members, env, candidate, [], output/name/'plain')
            archive = work/'archive'
            argv = [*runtime.recipe(case.fmt), *case.flags, *case.extra, '-cf', str(archive), *members]
            for repeat in range(3):
                for side, binary in (('oracle', ROOT/'.oracle/tar'), ('candidate', candidate)):
                    for mode in ('before', 'traced', 'after'):
                        log = output/name/str(repeat)/side/mode
                        log.mkdir(parents=True)
                        call_env = dict(env)
                        if mode == 'traced':
                            call_env.update(LD_PRELOAD=str(library), HOARD_TRACE_LOG=str(log/'calls.trace'))
                        if archive.exists():
                            archive.unlink()
                        result = runtime.run(binary, argv, source, call_env)
                        for stream in ('stdout', 'stderr'):
                            (log/stream).write_bytes(result[stream])
                        if archive.exists():
                            (log/'archive').write_bytes(archive.read_bytes())
                        count = short.write_count(result['stderr'])
                        if result['status'] != 2 or result['stdout']:
                            raise ValueError('original create failure changed')
                        if mode == 'traced':
                            trace = (log/'calls.trace').read_text()
                            if not any('op=write-before ' in line and ' n=10240 ' in line for line in trace.splitlines()):
                                raise ValueError('no interposed record write; cannot infer its mechanism')
                        samples.append(dict(case=name, repeat=repeat, side=side, mode=mode, wrote=count,
                                            status=result['status'], stderr_hex=result['stderr'].hex()))
                        (output/'samples.json').write_text(json.dumps(samples, sort_keys=True, indent=2)+'\n')
                        print('OBSERVE %s repeat=%d side=%s mode=%s wrote=%d' % (name,repeat,side,mode,count), flush=True)
    if digest(candidate) != args.bin_sha256:
        raise ValueError('candidate changed during observation')
    environment.verify_program_identities(ROOT, env, pins)
    (output/'heads.json').write_text(json.dumps(dict(candidate=args.candidate_head, measurement=args.measurement_head), sort_keys=True)+'\n')
    print('PASS filter-trace-observation-complete (instrumentation may perturb ordering; no conformance exemption)', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
