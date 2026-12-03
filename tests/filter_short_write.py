#!/usr/bin/env python3
"""Record 20 calls per original create row and binary; never waive conformance."""
import argparse
import collections
import hashlib
import importlib.util
from importlib.machinery import SourceFileLoader
import json
import os
import pathlib
import platform
import re
import tempfile
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
NAMES = ('cz-runtime-create-gzip-wholeword', 'cz-runtime-create-empty-filter',
         'cz-runtime-create-missing-filter')
REPEATS = 20


def write_count(stderr):
    matches = re.findall(rb'Wrote only ([0-9]+) of ([0-9]+) bytes\n', stderr)
    if len(matches) != 1:
        raise ValueError('exactly one actual-write diagnostic is required')
    count, size = map(int, matches[0])
    if size != 10240 or not 0 <= count < size:
        raise ValueError('unexpected write count or record size')
    return count


def load(name):
    spec = importlib.util.spec_from_loader(name, SourceFileLoader(name, str(ROOT / 'tools' / name)))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bin', type=pathlib.Path, required=True)
    parser.add_argument('--bin-sha256', required=True)
    parser.add_argument('--candidate-head', required=True)
    parser.add_argument('--measurement-head', required=True)
    parser.add_argument('--check-contract', action='store_true', help='apply the published count-only exception; retain all raw results')
    args = parser.parse_args()
    if platform.system() != 'Linux':
        raise ValueError('requires the pinned Linux image')
    for head in (args.candidate_head, args.measurement_head):
        if not re.fullmatch('[0-9a-f]{40}', head):
            raise ValueError('full source heads are required')
    candidate = args.bin.resolve()
    digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
    if digest != args.bin_sha256:
        raise ValueError('candidate differs from the measured native binary')
    runtime = load('compression-runtime')
    oracle = load('compression-oracle')
    environment = load('compression-env')
    pins = tomllib.loads((ROOT / 'hoard-oracle.toml').read_text())
    if runtime.sha(pathlib.Path('/opt/oracle-packages.tsv').read_bytes()) != pins['environment']['packages_sha256']:
        raise ValueError('package closure differs')
    env = environment.compression_environment(ROOT)
    programs = environment.verify_program_identities(ROOT, env, pins)
    programs['candidate'] = dict(sha256=digest, source_head=args.candidate_head)
    output = ROOT / 'target/tests/filter-short-write'
    output.mkdir(parents=True, exist_ok=True)
    (output / 'programs.json').write_text(json.dumps(programs, sort_keys=True, indent=2) + '\n')
    samples = {}
    failed = False
    os.umask(0o022)
    with tempfile.TemporaryDirectory(prefix='short-write-', dir=env['TMPDIR']) as folder:
        base = pathlib.Path(folder)
        cases = {case.name: case for case in runtime.cases()}
        for name in NAMES:
            case = cases[name]
            work = base / name
            work.mkdir()
            source, members = runtime.fixture(work, oracle)
            runtime.plain_pair(case.fmt, work, source, members, env, candidate, [], output / name / 'plain')
            archive = work / 'archive'
            argv = [*runtime.recipe(case.fmt), *case.flags, *case.extra, '-cf', str(archive), *members]
            rows = []
            samples[name] = rows
            for repeat in range(REPEATS):
                pair = {}
                raw = {}
                for side, binary in (('oracle', ROOT / '.oracle/tar'), ('candidate', candidate)):
                    if archive.exists():
                        archive.unlink()
                    result = runtime.run(binary, argv, source, env)
                    log = output / name / str(repeat) / side
                    log.mkdir(parents=True)
                    for stream in ('stdout', 'stderr'):
                        (log / stream).write_bytes(result[stream])
                    archive_bytes = archive.read_bytes() if archive.exists() else None
                    if archive_bytes is not None:
                        (log / 'archive').write_bytes(archive_bytes)
                    result['archive'] = archive_bytes
                    raw[side] = result
                    count = write_count(result['stderr'])
                    if result['status'] != 2 or result['stdout']:
                        raise ValueError('original failing-create outcome changed')
                    pair[side] = dict(status=result['status'], stdout_hex=result['stdout'].hex(),
                                      stderr_hex=result['stderr'].hex(), write_count=count, record_bytes=10240,
                                      archive_sha256=None if archive_bytes is None else runtime.sha(archive_bytes))
                    print('OBSERVE %s repeat=%d side=%s wrote=%d/10240 status=%d' %
                          (name, repeat, side, count, result['status']), flush=True)
                if args.check_contract:
                    try:
                        pair['comparison'] = runtime.compare_case(case, raw['candidate'], raw['oracle'])
                        print('EXCEPTION %s repeat=%d (N only)' % (name, repeat), flush=True)
                    except ValueError as error:
                        failed = True
                        pair['comparison'] = 'failure'
                        pair['error'] = str(error)
                        print('FAIL %s repeat=%d: %s' % (name, repeat, error), flush=True)
                rows.append(pair)
                (output / 'samples.json').write_text(json.dumps(samples, sort_keys=True, indent=2) + '\n')
    if hashlib.sha256(candidate.read_bytes()).hexdigest() != digest:
        raise ValueError('candidate changed during the take')
    environment.verify_program_identities(ROOT, env, pins)
    histogram = {name: {side: dict(collections.Counter(str(pair[side]['write_count']) for pair in rows))
                        for side in ('oracle', 'candidate')} for name, rows in samples.items()}
    if set(samples) != set(NAMES) or any(len(rows) != REPEATS for rows in samples.values()):
        raise ValueError('incomplete observation set')
    record = dict(schema=1, repeats=REPEATS, candidate_head=args.candidate_head,
                  measurement_head=args.measurement_head, histograms=histogram)
    (output / 'capture.json').write_text(json.dumps(record, sort_keys=True, indent=2) + '\n')
    print(json.dumps(histogram, sort_keys=True), flush=True)
    print('PASS filter-short-write-observation-complete (120 calls; raw observations retained)', flush=True)
    if args.check_contract:
        exceptions = sum(pair.get('comparison') == 'exception' for rows in samples.values() for pair in rows)
        print(('FAIL' if failed else 'PASS') + ' filter-short-write-reviewed-contract exact=0 exceptions=%d' % exceptions, flush=True)
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
