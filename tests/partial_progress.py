#!/usr/bin/env python3
"""Known-state pipe tests of production filtered IO, accounting and diagnostics."""
import argparse
import hashlib
import json
import os
import pathlib
import platform
import re
import shlex
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
MODES = ('zero', 'partial', 'complete-partial')
STATE = re.compile(rb'STATE page=(\d+) capacity=(\d+) filled=(\d+) drained=(\d+) queued=(\d+) record=(\d+) request=(\d+)\n')


def validate(mode, status, stdout, stderr):
    match = STATE.match(stdout)
    if match is None or status != 2:
        raise ValueError('known-state probe did not complete its production failure path')
    page, capacity, filled, drained, queued, record, request = map(int, match.groups())
    if page <= 0 or page % 2048 or capacity < 2*page or filled != capacity:
        raise ValueError('pipe capacity/page/fill facts differ')
    wanted_drain = 0 if mode == 'zero' else 2*page
    wanted_record = 5*page//4 if mode == 'complete-partial' else 5*page//2
    if drained != wanted_drain or queued != capacity-drained or record != wanted_record or request != 3*record:
        raise ValueError('pipe occupancy/record facts differ')
    name = 'cz-filter-progress-'+mode
    if stdout[match.end():] != ('PASS '+name+'\n').encode():
        raise ValueError('production progress/content check failed')
    remainder = drained % record
    expected = ('tar: progress: Wrote only %d of %d bytes\ntar: Error is not recoverable: exiting now\n' % (remainder,record)).encode()
    if stderr != expected:
        raise ValueError('reported remainder differs from the real known pipe state')
    return dict(page=page, capacity=capacity, drained=drained, complete=drained-remainder, remainder=remainder, record=record)


def digest(path):
    first = hashlib.sha256(path.read_bytes()).hexdigest()
    if first != hashlib.sha256(path.read_bytes()).hexdigest():
        raise ValueError('executable changed during identification')
    return first


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tier', choices=('native','release','static'), default='native')
    args = parser.parse_args()
    output = ROOT/'target/tests/partial-progress'/args.tier
    output.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, SHELL='/bin/sh', WOLF_STD=str(ROOT/'.wolf-bin/std'), CARGO_BUILD_JOBS='2', RAYON_NUM_THREADS='2')
    for key in ('BASH_ENV','ENV'):
        env.pop(key,None)
    fixture, probe = output/'state', output/'probe'
    cc = pathlib.Path(shutil.which('cc',path=env['PATH'])).resolve()
    wolf = ROOT/'.wolf-bin/wolf'
    checked = subprocess.run([str(ROOT/'tools/fetch-toolchain'),'--verify'],cwd=ROOT,env=env)
    if checked.returncode:
        return checked.returncode
    commands = [('state-build',[str(cc),'-Wall','-Wextra','-Werror',str(ROOT/'tests/partial_progress_state.c'),'-o',str(fixture)])]
    options = ['--no-cache','--deny-warnings']
    if args.tier != 'native':
        options += ['--release']
    if args.tier == 'static':
        if platform.system() != 'Linux':
            print('SKIP cz-filter-progress-static: static fixture requires Linux',flush=True)
            return 77
        shim = output/'bin'
        shim.mkdir(exist_ok=True)
        (shim/'cc').write_text('#!/bin/sh\nexec '+shlex.quote(str(cc))+' -static "$@"\n')
        (shim/'cc').chmod(0o755)
        env['PATH'] = str(shim)+os.pathsep+env['PATH']
    commands += [('probe-build',[str(wolf),'build',*options,str(ROOT/'src/partial_progress_probe.lu'),'-o',str(probe)])]
    for label, command in commands:
        built = subprocess.run(command,cwd=ROOT,env=env,capture_output=True)
        (output/(label+'.stdout')).write_bytes(built.stdout)
        (output/(label+'.stderr')).write_bytes(built.stderr)
        if built.stdout or built.stderr:
            print((built.stdout+built.stderr).decode('utf8','replace'),end='',flush=True)
        print('END %s-%s exit=%d' % (label,args.tier,built.returncode),flush=True)
        if built.returncode:
            return built.returncode
    if args.tier == 'static':
        for flag, filename in (('-hW','elf-header.txt'),('-lW','elf-program-headers.txt')):
            result = subprocess.run(['readelf',flag,str(probe)],capture_output=True,env=env,check=True)
            (output/filename).write_bytes(result.stdout)
        if not re.search(rb'Type:\s+EXEC', (output/'elf-header.txt').read_bytes()) or b'INTERP' in (output/'elf-program-headers.txt').read_bytes():
            raise ValueError('static progress probe is not static EXEC')
    programs = {name:dict(path=str(path),sha256=digest(path)) for name,path in (('cc',cc),('wolf',wolf),('state',fixture),('probe',probe))}
    (output/'programs.json').write_text(json.dumps(programs,sort_keys=True,indent=2)+'\n')
    failed = False
    skipped = False
    observations = {}
    for mode in MODES:
        result = subprocess.run([str(fixture),str(probe),mode],cwd=ROOT,env=env,capture_output=True,timeout=30)
        for stream,data in (('stdout',result.stdout),('stderr',result.stderr)):
            (output/(mode+'.'+stream)).write_bytes(data)
        name = 'cz-filter-progress-'+mode
        if result.returncode == 77 and result.stdout.startswith(('SKIP '+name+':').encode()) and platform.system() != 'Linux':
            print(result.stdout.decode(),end='',flush=True)
            skipped = True
            observations[mode] = dict(skip=result.stdout.decode())
            continue
        try:
            observations[mode] = validate(mode,result.returncode,result.stdout,result.stderr)
            print('PASS '+name,flush=True)
        except ValueError as error:
            failed = True
            observations[mode] = dict(error=str(error),status=result.returncode)
            print('FAIL '+name+': '+str(error),flush=True)
    for name,path in (('cc',cc),('wolf',wolf),('state',fixture),('probe',probe)):
        if digest(path) != programs[name]['sha256']:
            raise ValueError('executable changed during progress test')
    (output/'observations.json').write_text(json.dumps(observations,sort_keys=True,indent=2)+'\n')
    return 1 if failed else 77 if skipped else 0


if __name__ == '__main__':
    raise SystemExit(main())
