#!/usr/bin/env python3
"""Compare proved create-output failures with GNU tar 1.35 on disposable paths."""
import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys

STAMP=1700000000
TAIL=b'tar: Error is not recoverable: exiting now\n'


def need(ok, why):
    if not ok: raise ValueError(why)


def limits(cap=None, pipe_default=None):
    def configure():
        if cap is not None:
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE,(cap,cap))
        if pipe_default is not None:
            signal.signal(signal.SIGPIPE, signal.SIG_DFL if pipe_default else signal.SIG_IGN)
    return configure


def kernel_positive(base):
    probe=('import errno,os,sys; fd=os.open(sys.argv[1],os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600); '
           'assert os.write(fd,b"x"*2048)==1024; '
           'exec("try:\\n os.write(fd,b\'y\')\\nexcept OSError as e:\\n assert e.errno==errno.EFBIG\\nelse:\\n raise AssertionError(\'missing EFBIG\')")')
    env=dict(PATH='/usr/bin:/bin', HOME=str(base), TMPDIR=str(base), SHELL='/bin/sh', LC_ALL='C', TZ='UTC')
    subprocess.run([sys.executable,'-I','-B','-c',probe,base/'kernel.cap'],preexec_fn=limits(1024),env=env,check=True,timeout=10)
    need((base/'kernel.cap').stat().st_size==1024,'failed root-safe EFBIG proof')
    rd,wr=os.pipe(); os.close(rd)
    try:
        subprocess.run([sys.executable,'-I','-B','-c',
                        'import errno,os\ntry: os.write(1,b"x")\nexcept BrokenPipeError as e: assert e.errno==errno.EPIPE\nelse: raise AssertionError("missing EPIPE")'],
                       preexec_fn=limits(pipe_default=False),stdout=wr,env=env,check=True,timeout=10)
    finally:
        os.close(wr)
    print('PASS create-write-kernel-positive EFBIG and EPIPE',flush=True)


def make(out):
    for name,body in [('tiny',b'x'),('large',bytes(range(256))*128)]:
        p=out/name;p.write_bytes(body); p.chmod(0o644);os.utime(p,(STAMP,STAMP))
    for i in range(24):
        p=out/f'item-{i:02}';p.write_bytes(b'z');p.chmod(0o644);os.utime(p,(STAMP,STAMP))


def args(fmt='ustar',record=4,members=('tiny',),sink='archive.tar',filtered=False):
    a=['tar','-cf',sink,f'-b{record}',f'--format={fmt}','--numeric-owner','--owner=0','--group=0']
    if fmt=='pax': a+=['--pax-option=delete=atime,delete=ctime,exthdr.name=PaxHeaders/entry']
    if filtered: a+=['-I','/bin/cat']
    return [*a,*members]


def file_case(tool,work,env,fmt,record,member,route,cap,filtered=False):
    cwd=work; path=cwd/'archive.tar'; sink='-' if route=='stdout' else 'archive.tar'
    cmd=args(fmt,record,(member,),sink,filtered)
    with path.open('wb') if route=='stdout' else open(os.devnull,'wb') as stdout:
        p=subprocess.run(cmd,executable=tool,stdout=stdout,stderr=subprocess.PIPE,cwd=cwd,env=env,
                         preexec_fn=limits(cap),timeout=30)
    return p.returncode,p.stderr,path.read_bytes()


def pipe_case(tool,work,env,read_bytes,default):
    rd,wr=os.pipe()
    if read_bytes==0: os.close(rd)
    cmd=args(members=tuple(f'item-{i:02}' for i in range(24)),sink='-')
    with subprocess.Popen(cmd,executable=tool,stdout=wr,stderr=subprocess.PIPE,cwd=work,env=env,
                          preexec_fn=limits(pipe_default=default)) as p:
        os.close(wr)
        seen=b''
        if read_bytes:
            with os.fdopen(rd,'rb',buffering=0) as reader:
                while len(seen)<read_bytes:
                    block=reader.read(read_bytes-len(seen))
                    if not block: break
                    seen+=block
        _,err=p.communicate(timeout=30)
        return p.returncode,err,seen


def expected_error(sink, partial, record, reason=b'File too large'):
    msg=(b'Wrote only '+str(partial).encode()+b' of '+str(record*512).encode()+b' bytes'
         if partial else b'Cannot write: '+reason)
    return b'tar: '+sink.encode()+b': '+msg+b'\n'+TAIL


def report(out,label,side,result):
    status,stderr,data=result
    row=dict(row=label,side=side,status=status,stderr=stderr.decode(errors='backslashreplace'),
             accepted=len(data),sha256=hashlib.sha256(data).hexdigest())
    with out.open('a') as f: f.write(json.dumps(row,sort_keys=True)+'\n')


def run(h,oracle,work,out):
    work.mkdir(); kernel_positive(work)
    env=dict(PATH='/usr/bin:/bin', HOME=str(work),TMPDIR=str(work), SHELL='/bin/sh',LC_ALL='C',TZ='UTC')
    version=subprocess.check_output([oracle,'--version'],env=env).splitlines()[0]
    need(version==b'tar (GNU tar) 1.35','wrong GNU reference version')
    scratch=work/'cases';scratch.mkdir();make(scratch)
    cases=(('named-end-short','ustar',4,'tiny','named',1024,False),
           ('named-first-zero','ustar',4,'tiny','named',0,False),
           ('named-aligned-short','ustar',4,'large','named',3072,False),
           ('named-aligned-zero','ustar',4,'large','named',2048,False),
           ('stdout-end-short','ustar',4,'tiny','stdout',1024,False),
           ('stdout-aligned','pax',20,'large','stdout',11264,False),
           ('named-gnu-short','gnu',20,'large','named',1024,False),
           ('filtered-named','ustar',4,'tiny','named',1024,True),
           ('filtered-stdout','ustar',4,'tiny','stdout',1024,True))
    valid=True
    for label,fmt,record,member,route,cap,filtered in cases:
        # Uncapped oracle captures the exact byte prefix expected at the cap.
        full=file_case(oracle,scratch,env,fmt,record,member,route,None,filtered)
        o=file_case(oracle,scratch,env,fmt,record,member,route,cap,filtered)
        c=file_case(h,scratch,env,fmt,record,member,route,cap,filtered)
        report(out,label,'gnu',o);report(out,label,'hoard',c)
        diagnostic=o[1]
        need(full[0:2]==(0,b'') and len(full[2])>cap and o[0]==2 and len(o[2])==cap and o[2]==full[2][:cap],
             f'GNU failed file-size control {label}: {o[:2]!r}')
        if filtered:
            need(b'File too large' in diagnostic and b'Child returned status 1' in diagnostic and diagnostic.endswith(TAIL), 'bad oracle filter error')
        else:
            sink='-' if route=='stdout' else 'archive.tar'
            need(diagnostic==expected_error(sink,cap%(512*record),record),f'unexpected GNU diagnostic {label}: {diagnostic!r}')
        good=c==o
        print(f'{"PASS" if good else "FAIL"} create-write-{label} observed={c[0]} expected={o[0]}',flush=True)
        valid &= good
    full=subprocess.run(args(members=tuple(f'item-{i:02}' for i in range(24)),sink='-'),executable=oracle,
                        cwd=scratch,env=env,capture_output=True,check=True,timeout=10).stdout
    for label,amount,default in [('pipe-ignored-zero',0,False),('pipe-ignored-prefix',4096,False),('pipe-default',0,True)]:
        o=pipe_case(oracle,scratch,env,amount,default); c=pipe_case(h,scratch,env,amount,default)
        report(out,label,'gnu',o); report(out,label,'hoard',c)
        require=(-signal.SIGPIPE,b'',full[:0]) if default else (2,expected_error('-',0,4,b'Broken pipe'),full[:amount])
        need(o==require,f'unexpected GNU pipe witness {label}: {o[:2]!r}/{len(o[2])}')
        same=c==o
        valid &= same
        print(f'{"PASS" if same else "FAIL"} create-write-{label} observed={c[0]} expected={o[0]}',flush=True)
    for mutation in ('-r','-u','-A','--delete'):
        path=scratch/'archive.tar';path.write_bytes(b'sentinel')
        result=subprocess.run(['tar',mutation,'-f','archive.tar','tiny'],executable=h,cwd=scratch,env=env,capture_output=True,timeout=10)
        need(result.returncode==2 and not result.stdout and path.read_bytes()==b'sentinel',f'mutation {mutation} wrote or failed to refuse')
    print('PASS create-write-mutation-refusal',flush=True)
    return 0 if valid else 1


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('hoard',type=Path);parser.add_argument('oracle',type=Path)
    parser.add_argument('work',type=Path);parser.add_argument('receipt',type=Path)
    a=parser.parse_args()
    try:
        sys.exit(run(a.hoard.resolve(),a.oracle.resolve(),a.work.resolve(),a.receipt.resolve()))
    except (OSError,ValueError,subprocess.SubprocessError) as error:
        sys.exit(f'REFUSED create-write-witness: {error}')
