#!/usr/bin/env python3
"""Check retained read-loop allocations without using RSS on shared CI hosts."""
import hashlib
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
START, LARGE = 1024, 16384
LIMIT_KIB_PER_1000 = 64
STAMP = 1700000000
BODY = bytes(range(256)) * 2


def need(condition, message):
    if not condition:
        raise ValueError(message)


def unique(text, a, b):
    need(text.count(a) == 1, f'expected one ledger anchor: {a!r}')
    return text.replace(a, b)


def instrument(src):
    archive = src / 'archive/archive.lu'
    text = archive.read_text()
    for op in ('list', 'extract'):
        sig = f'pub fn {op}(mut r: Run) {{'
        lo = text.index(sig)
        hi = text.index('\n}\n', lo) + 3
        row = text[lo:hi]
        row = unique(row, sig, f'pub fn {op}(ledger: region, mut r: Run) {{')
        row = unique(row, '    if r.fatal { return }\n    loop {',
                     '    if r.fatal { return }\n    let retained_before = region_bytes(ledger)\n    loop {')
        row = unique(row, '    totals(r, "read", read_bytes(r, rd))',
                     '    let retained = region_bytes(ledger) - retained_before\n'
                     f'    eprint("READ-LEDGER {op} {{retained}}")\n    totals(r, "read", read_bytes(r, rd))')
        text = text[:lo] + row + text[hi:]
    archive.write_text(text)
    entry = src / 'hoard.lu'
    text = unique(entry.read_text(), 'fn main() {', 'fn measured_main(ledger: region) {')
    for op in ('list', 'extract'):
        text = unique(text, f'        archive.{op}(mut r)', f'        archive.{op}(ledger, mut r)')
    entry.write_text(text+'\nfn main() {\n    region ledger { measured_main(ledger) }\n}\n')


def fixture(dst, fmt, n):
    expected = []
    with tarfile.open(dst, 'w', format=fmt) as archive:
        def header(name):
            info = tarfile.TarInfo(name)
            info.mtime = STAMP
            return info
        for d in range(32):
            dirname = f'd{d:02}'
            directory = header(dirname)
            directory.type = tarfile.DIRTYPE
            directory.mode = 0o755
            archive.addfile(directory)
            expected.append(dirname + '/')
            for i in range(n // 32):
                name = f'{dirname}/f{i:04}'
                if fmt == tarfile.PAX_FORMAT and i == n // 32 - 1:
                    name += 'x' * 101
                member = header(name)
                member.size = len(BODY)
                member.mode = 0o640
                archive.addfile(member, io.BytesIO(BODY))
                expected.append(name)
    return ('\n'.join(expected)+'\n').encode()


def identity(path):
    with path.open('rb') as data:
        return hashlib.file_digest(data, 'sha256').hexdigest()


def run():
    stage=ROOT/'target/tests'
    stage.mkdir(parents=True, exist_ok=True)
    oracle=ROOT/'.oracle/tar'
    pin=tomllib.loads((ROOT/'hoard-oracle.toml').read_text())['tar']
    need(identity(oracle)==pin['binary_sha256'], 'GNU oracle binary identity mismatch')
    with tempfile.TemporaryDirectory(prefix='read-memory-', dir=stage) as td:
        work=Path(td)
        (work/'home').mkdir()
        env=dict(os.environ, HOME=str(work/'home'),TMPDIR=str(work),SHELL='/bin/sh',LC_ALL='C',TZ='UTC',
                 WOLF_STD=str(ROOT/'.wolf-bin/std'), RAYON_NUM_THREADS='2', CARGO_BUILD_JOBS='2')
        for v in ('TAR_OPTIONS','TAPE'): env.pop(v,None)
        shutil.copytree(ROOT/'src',work/'src')
        instrument(work/'src')
        probe=work/'tar'
        subprocess.run([ROOT/'.wolf-bin/wolf','build','--release','--no-cache','--deny-warnings','src/hoard.lu','-o',probe],
                       cwd=work,env=env,check=True,timeout=180)
        valid=True
        for format_name, fmt in [('ustar',tarfile.USTAR_FORMAT),('pax',tarfile.PAX_FORMAT)]:
            readings = {op: [] for op in ('list','extract')}
            for n in (START,LARGE):
                src=work/f'{format_name}-{n}.tar'
                expected=fixture(src,fmt,n)
                ref=subprocess.run(['tar','-tf',src],executable=oracle,cwd=work,env=env,capture_output=True,check=True,timeout=30)
                need(ref.stdout==expected and not ref.stderr,'GNU fixture list differs')
                for op, cmd in [('list',['-tf',src]),('extract',['-xpf',src,'--no-same-owner'])]:
                    where=work/f'{format_name}-{n}-{op}'
                    where.mkdir()
                    result=subprocess.run(['tar',*cmd],executable=probe,cwd=where,env=env,capture_output=True,timeout=30)
                    match=re.fullmatch(rb'READ-LEDGER '+op.encode()+rb' (\d+)\n',result.stderr)
                    need(result.returncode==0 and match is not None,f'{format_name}/{n}/{op}: exit={result.returncode} {result.stderr!r}')
                    need(result.stdout==(expected if op=='list' else b''),f'wrong {op} stdout')
                    if op=='extract':
                        expected_names=set(expected.decode().splitlines())
                        seen=set()
                        for p in where.rglob('*'):
                            name=p.relative_to(where).as_posix()
                            need(not p.is_symlink(),f'unexpected link {name}')
                            st=p.stat()
                            need(st.st_mtime_ns==STAMP*10**9,f'wrong mtime {name}')
                            if p.is_dir():
                                name += '/'
                                mode=0o755
                            else:
                                need(p.is_file() and p.read_bytes()==BODY,f'wrong contents {name}')
                                mode=0o640
                            need(st.st_mode & 0o7777==mode,f'wrong mode {name}')
                            seen.add(name)
                        need(seen==expected_names,'extracted tree differs')
                    readings[op].append(int(match[1]))
                    shutil.rmtree(where)
            for op,(small,large) in readings.items():
                delta=large-small
                good=delta*1000<=LIMIT_KIB_PER_1000*1024*(LARGE-START)
                print(f'{"PASS" if good else "FAIL"} retained-read-{op}-{format_name} '
                      f'small_bytes={small} large_bytes={large} growth={delta} limit_kib_per_1000={LIMIT_KIB_PER_1000}',flush=True)
                valid &= good
    return 0 if valid else 1


if __name__=='__main__':
    try:
        sys.exit(run())
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        sys.exit(f'FAIL retained-read-fixture: {exc}')
