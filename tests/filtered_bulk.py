#!/usr/bin/env python3
"""Pin the native filtered bulk path after exact positive gzip parity."""
import argparse
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import tempfile
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
NAME = 'cz-runtime-filtered-bulk-path'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bin', type=pathlib.Path, required=True)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location('short_write', ROOT/'tests/filter_short_write.py')
    short = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(short)
    runtime = short.load('compression-runtime')
    oracle = short.load('compression-oracle')
    environment = short.load('compression-env')
    env = environment.compression_environment(ROOT)
    pins = tomllib.loads((ROOT/'hoard-oracle.toml').read_text())
    if runtime.sha(pathlib.Path('/opt/oracle-packages.tsv').read_bytes()) != pins['environment']['packages_sha256']:
        raise ValueError('package closure differs')
    programs = environment.verify_program_identities(ROOT, env, pins)
    candidate = args.bin.resolve()
    candidate_sha = runtime.sha(candidate.read_bytes())
    programs['candidate'] = dict(path=str(candidate), sha256=candidate_sha)
    output = ROOT/'target/tests/filtered-bulk'
    output.mkdir(parents=True, exist_ok=True)
    library = output/'trace.so'
    cc = pathlib.Path('/usr/bin/cc')
    built = subprocess.run([str(cc), '-shared', '-fPIC', '-Wall', '-Wextra', '-Werror',
                            str(ROOT/'tests/filter_trace.c'), '-ldl', '-o', str(library)],
                           env=env, capture_output=True)
    (output/'build.stdout').write_bytes(built.stdout)
    (output/'build.stderr').write_bytes(built.stderr)
    if built.returncode:
        raise ValueError('bulk observer build failed')
    programs['diagnostic-cc'] = dict(sha256=runtime.sha(cc.read_bytes()))
    programs['diagnostic-library'] = dict(sha256=runtime.sha(library.read_bytes()))
    os.umask(0o022)
    with tempfile.TemporaryDirectory(prefix='bulk-', dir=env['TMPDIR']) as folder:
        work = pathlib.Path(folder)
        source, members = runtime.fixture(work, oracle)
        runtime.plain_pair('gnu', work, source, members, env, candidate, [], output/'plain')
        archive = work/'archive'
        argv = [*runtime.recipe('gnu'), '-z', '-cf', str(archive), *members]
        expected = runtime.run(ROOT/'.oracle/tar', argv, source, env)
        expected['archive'] = archive.read_bytes()
        archive.unlink()
        trace_path = work/'calls.trace'
        traced = dict(env, LD_PRELOAD=str(library), HOARD_TRACE_LOG=str(trace_path))
        actual = runtime.run(candidate, argv, source, traced)
        actual['archive'] = archive.read_bytes()
        for side, result in (('oracle', expected), ('candidate', actual)):
            for stream in ('stdout', 'stderr', 'archive'):
                (output/(side+'.'+stream)).write_bytes(result[stream])
        runtime.require_equal('positive gzip bytes/status/streams', actual, expected)
        if expected['status'] != 0 or expected['stdout'] or expected['stderr']:
            raise ValueError('positive gzip precondition failed')
        trace_bytes = trace_path.read_bytes()
        (output/'calls.trace').write_bytes(trace_bytes)
        lines = trace_bytes.decode().splitlines()
        pipe = next(line for line in lines if 'op=pipe2 ' in line or 'op=pipe ' in line)
        pid = re.search(r' pid=(\d+) ', pipe).group(1)
        fd = re.search(r' write=(\d+) ', pipe).group(1)
        requests = [int(re.search(r' n=(\d+) ', line).group(1)) for line in lines
                    if (' pid='+pid+' ') in line and ('op=write-before fd='+fd+' ') in line]
        if not requests:
            raise ValueError('observer did not see parent pipe writes')
    if runtime.sha(candidate.read_bytes()) != candidate_sha:
        raise ValueError('candidate changed')
    environment.verify_program_identities(ROOT, env, pins)
    (output/'programs.json').write_text(json.dumps(programs, sort_keys=True, indent=2)+'\n')
    (output/'requests.json').write_text(json.dumps(requests)+'\n')
    bulk = any(n > 10240 and n % 10240 == 0 and n <= 65536 for n in requests)
    print(('PASS ' if bulk else 'FAIL ')+NAME, flush=True)
    return int(not bulk)


if __name__ == '__main__':
    raise SystemExit(main())
