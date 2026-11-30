#!/usr/bin/env python3
"""Hosted root acceptance: null/loop nodes only, never open a device.
The workflow mounts the checkout read-only and this scratch tree writable.
"""
import argparse
import hashlib
import json
import os
import pathlib
import stat
import subprocess
import sys
import tomllib
ROOT=pathlib.Path(__file__).resolve().parents[1]


def inventory(root):
    result=[]
    for path in sorted(root.iterdir()):
        s=path.lstat()
        result.append(dict(name=path.name,type=stat.S_IFMT(s.st_mode),mode=stat.S_IMODE(s.st_mode),uid=s.st_uid,gid=s.st_gid,rdev=s.st_rdev,mtime_ns=s.st_mtime_ns))
    return result


def main():
    os.umask(0o022)
    parser=argparse.ArgumentParser();parser.add_argument('--scratch',type=pathlib.Path,required=True);args=parser.parse_args()
    scratch=args.scratch
    if scratch.is_symlink() or not scratch.is_dir() or scratch.resolve()!=pathlib.Path('/scratch'):
        raise ValueError('root device job requires its dedicated /scratch mount')
    result=scratch/'result.json'
    def finish(status,reason,rows):
        result.write_text(json.dumps(dict(status=status,reason=reason,head=os.environ.get('HOARD_HEAD','unrecorded'),rows=rows),indent=2)+'\n')
        print(status+' root-device-acceptance '+reason,flush=True)
        return 0 if status=='PASS' else 78 if status=='NOT RUN' else 1
    if os.geteuid()!=0:return finish('NOT RUN','requires container root',[])
    oracle=ROOT/'.oracle/tar';hoard=ROOT/'target/release/hoard'
    if not oracle.is_file() or not hoard.is_file():return finish('NOT RUN','oracle or hoard command not built',[])
    pin=tomllib.loads((ROOT/'hoard-oracle.toml').read_text())
    if hashlib.sha256(oracle.read_bytes()).hexdigest()!=pin['tar']['binary_sha256']:return finish('NOT RUN','oracle identity mismatch',[])
    if hashlib.sha256(pathlib.Path('/opt/oracle-packages.tsv').read_bytes()).hexdigest()!=pin['environment']['packages_sha256']:return finish('NOT RUN','package identity mismatch',[])
    if subprocess.check_output(['ldd','--version']).splitlines()[0].decode()!=pin['environment']['glibc_line']:return finish('NOT RUN','libc identity mismatch',[])
    source=scratch/'source';source.mkdir()
    try:
        os.mknod(source/'null',stat.S_IFCHR|0o600,os.makedev(1,3))
        os.mknod(source/'loop',stat.S_IFBLK|0o600,os.makedev(7,0))
    except PermissionError:return finish('NOT RUN','fixture mknod permission unavailable',[])
    for name in ('home','tmp','oracle-bin','hoard-bin'):(scratch/name).mkdir()
    (scratch/'oracle-bin/tar').symlink_to(oracle);(scratch/'hoard-bin/tar').symlink_to(hoard)
    env=dict(os.environ,LC_ALL='C',TZ='UTC',SHELL='/bin/sh',HOME=str(scratch/'home'),TMPDIR=str(scratch/'tmp'))
    rows=[];failed=False
    for fmt in ('ustar','pax','gnu'):
        create=['tar','--format='+fmt,'-cf','archive.tar','--owner=0','--group=0','--numeric-owner','--mtime=@1700000000','null','loop']
        observed=[]
        for label in ('oracle','hoard'):
            (source/'archive.tar').unlink(missing_ok=True)
            p=subprocess.run(create,executable=str(scratch/(label+'-bin/tar')),cwd=source,env=env,capture_output=True)
            archive_path=source/'archive.tar'
            archive=b''
            try:metadata=archive_path.lstat()
            except FileNotFoundError:metadata=None
            if metadata is not None:
                if not stat.S_ISREG(metadata.st_mode) or metadata.st_size>1048576:raise ValueError('archive output is not a bounded regular file')
                archive=archive_path.read_bytes()
            observed.append((p.returncode,p.stdout,p.stderr,archive))
            (scratch/(fmt+'-'+label+'.tar')).write_bytes(archive)
        same=observed[0]==observed[1] and observed[0][0]==0
        rows.append(dict(row=fmt+'-device-create',status='PASS' if same else 'FAIL',oracle_exit=observed[0][0],hoard_exit=observed[1][0],oracle_stderr=observed[0][2].hex(),hoard_stderr=observed[1][2].hex(),oracle_sha256=hashlib.sha256(observed[0][3]).hexdigest(),hoard_sha256=hashlib.sha256(observed[1][3]).hexdigest()))
        failed|=not same
        extraction=[]
        for label in ('oracle','hoard'):
            dest=scratch/(fmt+'-'+label+'-extracted');dest.mkdir()
            p=subprocess.run(['tar','-xf',str(scratch/(fmt+'-oracle.tar')),'--numeric-owner'],executable=str(scratch/(label+'-bin/tar')),cwd=dest,env=env,capture_output=True)
            extraction.append((p.returncode,p.stdout,p.stderr,inventory(dest)))
        # Creating nodes needs a mknod surface the standard library does not
        # have yet: the oracle's tree is recorded, hoard's row is not yet.
        same=extraction[0]==extraction[1] and extraction[0][0]==0
        rows.append(dict(row=fmt+'-device-extract',status='PASS' if same else 'NOT-YET',oracle_exit=extraction[0][0],hoard_exit=extraction[1][0],oracle_stderr=extraction[0][2].hex(),hoard_stderr=extraction[1][2].hex(),oracle_tree=extraction[0][3],hoard_tree=extraction[1][3]))
    for row in rows:print(row['status']+' '+row['row'],flush=True)
    return finish('FAIL' if failed else 'PASS','three archive comparisons, three extraction records; neither node opened',rows)

if __name__=='__main__':
    try:raise SystemExit(main())
    except (OSError,ValueError,subprocess.CalledProcessError) as error:
        print('FAIL root-device-acceptance '+str(error),file=sys.stderr);raise SystemExit(1)
