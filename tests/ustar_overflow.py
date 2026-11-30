#!/usr/bin/env python3
"""Pin the oracle's partial entry and require a repaired CLI archive separately."""
import argparse
import hashlib
import os
import pathlib
import subprocess
import sys
import tempfile
import tomllib
ROOT=pathlib.Path(__file__).resolve().parents[1]


def expected_partial():
    h=bytearray(512)
    for offset,value in [(0,b'link101'),(100,b'0000777\0'),(108,b'0000000\0'),(116,b'0000000\0'),(124,b'00000000000\0'),(136,b'14524770400\0'),(148,b' '*8),(156,b'2'),(157,b's'*100),(257,b'ustar\x0000')]:h[offset:offset+len(value)]=value
    h[148:156]=b'%06o\0 '%sum(h)
    return bytes(h)+b'\0'*(10240-512)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--oracle-only',action='store_true');parser.add_argument('--bin',type=pathlib.Path,default=ROOT/'target/release/hoard');args=parser.parse_args()
    oracle=ROOT/'.oracle/tar';pin=tomllib.loads((ROOT/'hoard-oracle.toml').read_text())['tar']
    if hashlib.sha256(oracle.read_bytes()).hexdigest()!=pin['binary_sha256']:raise ValueError('oracle binary identity mismatch')
    base=ROOT/'target/overflow-cases';base.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base,prefix='case-') as name:
        root=pathlib.Path(name);source=root/'source';source.mkdir();os.symlink('s'*101,source/'link101')
        for folder in ('home','tmp','oracle-bin','hoard-bin'):(root/folder).mkdir()
        (root/'oracle-bin/tar').symlink_to(oracle)
        env=dict(os.environ,LC_ALL='C',TZ='UTC',SHELL='/bin/sh',HOME=str(root/'home'),TMPDIR=str(root/'tmp'))
        command=['tar','--format=ustar','-cf','-','--owner=0','--group=0','--numeric-owner','--mtime=@1700000000','link101']
        error=b'tar: '+b's'*101+b': link name is too long; not dumped\ntar: Exiting with failure status due to previous errors\n'
        observed=subprocess.run(command,executable=str(root/'oracle-bin/tar'),cwd=source,env=env,capture_output=True)
        if (observed.returncode,observed.stdout,observed.stderr)!=(2,expected_partial(),error):raise ValueError('oracle partial-entry witness changed; review the divergence')
        destination=ROOT/'target/overflow-evidence';destination.mkdir(parents=True,exist_ok=True)
        (destination/'oracle.tar').write_bytes(observed.stdout);(destination/'oracle.stderr').write_bytes(observed.stderr)
        print('PASS oracle-ustar-overlong-link-partial-entry',flush=True)
        if args.oracle_only:return
        if not args.bin.is_file():raise ValueError('hoard-ustar-overlong-link-no-entry: command not built')
        (root/'hoard-bin/tar').symlink_to(args.bin.resolve())
        repaired=subprocess.run(command,executable=str(root/'hoard-bin/tar'),cwd=source,env=env,capture_output=True)
        (destination/'hoard.tar').write_bytes(repaired.stdout);(destination/'hoard.stderr').write_bytes(repaired.stderr)
        if (repaired.returncode,repaired.stdout,repaired.stderr)!=(2,b'\0'*10240,error):raise ValueError('hoard-ustar-overlong-link-no-entry: repaired tuple differs')
        print('PASS hoard-ustar-overlong-link-no-entry',flush=True)

if __name__=='__main__':
    try:main()
    except (OSError,ValueError) as error:
        print('FAIL ustar-overlong-link: '+str(error),file=sys.stderr);raise SystemExit(1)
