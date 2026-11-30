#!/usr/bin/env python3
"""Compare the library's metadata bytes against complete GNU single-member archives.
This is codec coverage, not command-line create/list/extract acceptance.
"""
import argparse
import hashlib
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import time
import tomllib
from decimal import Decimal
ROOT=pathlib.Path(__file__).resolve().parents[1]


def checked_binary(path,pin):
    with path.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
    if actual!=pin['binary_sha256']:raise ValueError('oracle binary identity mismatch')
    if subprocess.check_output([str(path),'--version']).splitlines()[0].decode()!=pin['version_line']:raise ValueError('oracle version mismatch')


def padded(data):return data+b'\0'*((-len(data))%512)


def frame(parts):
    data=b''.join(parts)+b'\0'*1024
    return data+b'\0'*((-len(data))%10240)


def invoke_probe(probe,fmt,name,metadata,owner,group,stamp,kind,link=b'',times=False):
    total=int(Decimal(stamp)*1000000000);seconds,nanos=divmod(total,1000000000)
    argv=[str(fmt),os.fsencode(name).hex(),str(metadata.st_mode&0o7777),str(owner),str(group),str(metadata.st_size if kind==48 else 0),str(seconds),str(nanos),str(kind),link.hex(),'0','0',str(int(times)),str(metadata.st_atime_ns//1000000000),str(metadata.st_atime_ns%1000000000),str(metadata.st_ctime_ns//1000000000),str(metadata.st_ctime_ns%1000000000),'','']
    p=subprocess.run([str(probe)]+argv,capture_output=True)
    if p.returncode!=0 or p.stderr:raise ValueError('header probe failed: '+repr((p.returncode,p.stderr)))
    return p.stdout


def run():
    args=argparse.ArgumentParser();args.add_argument('--only');args.add_argument('--probe',type=pathlib.Path,default=ROOT/'target/tests/header-probe');options=args.parse_args()
    if not options.probe.is_file():
        print('FAIL header-oracle-integration: header probe not built');return 1
    pin=tomllib.loads((ROOT/'hoard-oracle.toml').read_text());oracle=ROOT/'.oracle/tar';checked_binary(oracle,pin['tar'])
    env=dict(os.environ,LC_ALL='C',TZ='UTC',SHELL='/bin/sh',HOME=str(ROOT/'target/header-home'),TMPDIR=str(ROOT/'target/tmp'))
    pathlib.Path(env['HOME']).mkdir(parents=True,exist_ok=True)
    work=ROOT/'target/header-cases';work.mkdir(parents=True,exist_ok=True)
    records=[];failed=[]
    for fmt,format_name in enumerate(('ustar','pax','gnu')):
        for i in range(120):
            case=f'{format_name}-{i:03d}'
            if options.only and options.only!=case:continue
            with tempfile.TemporaryDirectory(prefix='case-',dir=work) as tmp:
                cwd=pathlib.Path(tmp)
                category='file' if i<80 else 'link' if i<100 else 'dir' if i<110 else 'hard'
                names=['f','a'*99,'a'*100,'parent/'+'q'*80,'p'*155+'/'+'q'*100,'café']
                if fmt!=0:names[3]='a'*101
                name=names[i%len(names)] if category=='file' else ('link'+str(i) if category=='link' else 'directory' if category=='dir' else 'h')
                path=cwd/name;path.parent.mkdir(parents=True,exist_ok=True)
                data=(b'abcdef'*86)[:(0,1,4,511,512,513)[(i//6)%6]]
                mode=(0o600,0o644,0o755,0o6777)[(i//3)%4]
                if category=='file':path.write_bytes(data);path.chmod(mode)
                elif category=='link':os.symlink('s'*((1,99,100)[i%3] if fmt==0 else (1,100,101,255)[i%4]),path)
                elif category=='dir':path.mkdir();path.chmod(mode)
                else:(cwd/'f').write_bytes(data);(cwd/'f').chmod(mode);os.link(cwd/'f',path)
                owner=(0,42,2097151)[i%3] if fmt==0 else (0,42,2097152,4294967294)[i%4]
                group=(0,8,2097151)[(i//4)%3] if fmt==0 else (0,8,2097152)[(i//4)%3]
                stamp='1700000000.123456789' if i%7==0 else '-1' if fmt!=0 and i%11==0 else '1700000000'
                os.utime(path,ns=(1700000000000000000,1700000000000000000),follow_symlinks=False)
                if category=='hard':os.utime(cwd/'f',ns=(1700000000000000000,1700000000000000000))
                operands=['f','h'] if category=='hard' else [name]
                command=['tar','--format='+format_name,'-cf','-','--numeric-owner','--owner='+str(owner),'--group='+str(group),'--mtime=@'+stamp]+operands
                # Warm actual read/readlink/dir atimes; capture the shared immutable inputs
                # before each observed run. No archive output is rewritten or normalized.
                # Under relatime a read updates atime again while it is not later
                # than ctime; wait out the clock tick the fixture's changes used.
                time.sleep(0.02)
                warm=subprocess.run(command,executable=str(oracle),cwd=cwd,env=env,capture_output=True)
                if warm.returncode!=0:raise ValueError('oracle fixture failed: '+repr((case,warm.stderr)))
                before=[(cwd/operand).lstat() for operand in operands]
                link=os.fsencode(os.readlink(path)) if category=='link' else b'f' if category=='hard' else b''
                before=[(cwd/operand).lstat() for operand in operands]
                observed=subprocess.run(command,executable=str(oracle),cwd=cwd,env=env,capture_output=True)
                again=subprocess.run(command,executable=str(oracle),cwd=cwd,env=env,capture_output=True)
                if (observed.returncode,observed.stdout,observed.stderr)!=(again.returncode,again.stdout,again.stderr):raise ValueError('oracle A/A inputs unstable: '+case)
                if observed.returncode!=0 or observed.stderr:raise ValueError('oracle rejected case: '+case)
                parts=[]
                if category=='hard':
                    parts += [invoke_probe(options.probe,fmt,'f',before[0],owner,group,stamp,48,times=fmt==1),padded(data)]
                    parts += [invoke_probe(options.probe,fmt,'h',before[1],owner,group,stamp,49,b'f',fmt==1)]
                else:
                    kind=50 if category=='link' else 53 if category=='dir' else 48
                    stored=name+'/' if category=='dir' else name
                    parts += [invoke_probe(options.probe,fmt,stored,before[0],owner,group,stamp,kind,link,fmt==1)]
                    if category=='file':parts.append(padded(data))
                actual=frame(parts)
                rec=dict(case=case,format=format_name,category=category,argv=command,stat=[dict(mode=s.st_mode,uid=s.st_uid,gid=s.st_gid,size=s.st_size,atime_ns=s.st_atime_ns,mtime_ns=s.st_mtime_ns,ctime_ns=s.st_ctime_ns) for s in before],oracle_sha256=hashlib.sha256(observed.stdout).hexdigest(),codec_sha256=hashlib.sha256(actual).hexdigest(),bytes=len(actual))
                records.append(rec)
                if actual!=observed.stdout:
                    failure=ROOT/'target/header-mismatch'/case;failure.mkdir(parents=True,exist_ok=True)
                    (failure/'oracle.tar').write_bytes(observed.stdout);(failure/'codec.tar').write_bytes(actual);(failure/'case.json').write_text(json.dumps(rec,indent=2)+'\n')
                    offset=next((n for n,(a,b) in enumerate(zip(actual,observed.stdout)) if a!=b),min(len(actual),len(observed.stdout)))
                    print(f'FAIL header-codec {case} first-difference={offset}',flush=True);failed.append(case);continue
                print('PASS header-codec '+case,flush=True)
    if not records:raise ValueError('selector matched no header case')
    (ROOT/'target/header-capture.json').write_text(json.dumps(records,indent=2)+'\n')
    if failed:
        print(f'FAIL header-oracle-integration {len(records)-len(failed)}/{len(records)} codec archives')
        return 1
    print(f'PASS header-oracle-integration {len(records)}/{len(records)} codec archives')
    return 0

if __name__=='__main__':
    try:raise SystemExit(run())
    except (OSError,ValueError,subprocess.CalledProcessError) as error:
        print('FAIL header-oracle-integration: '+str(error),file=sys.stderr);raise SystemExit(1)
