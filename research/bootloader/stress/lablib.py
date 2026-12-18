"""Shared simulation-only fixtures. No serial or programmer I/O."""
import hashlib, json, os, shutil, subprocess, tempfile, contextlib
from pathlib import Path
from tools import verify_omf_loader as lab, omf_protocol as wire
from tools.omf_sweep import Interpreter, Words
from recovery_trials import study_source

ROOT=Path(__file__).resolve().parent
CASES=lab.CASES
N=wire.ROWS
A=wire.COMMIT
HELLO=wire.frame(wire.HELLO)
VALID=bytes.fromhex("b149ffff")
RV={'v1':VALID,'study':bytes.fromhex("b152ffff")}
ORIG_ASM,ORIG_HEX=lab.ASM,lab.HEX
BUILD_SHA={'v1':'28401c5c06f49fe3df383926455c6e6dc0fa37680d3061432b95289a67137711',
'study':'1916a3458a3285ac173c7562807c9a25e628965a4ea2057d419b76473eccf18f'}
assert __debug__, "run without -O"

@contextlib.contextmanager
def devices(build, copies=2, source=None):
    if not __debug__: raise RuntimeError("Enable Python assertions")
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        try:
            if build=='study':
                src=study_source()
                lab.ASM=tmp/'study.asm'
                lab.HEX=tmp/'study.hex'
                lab.ASM.write_text(src)
                subprocess.run(['gpasm','-q',str(lab.ASM)],cwd=tmp,check=True)
            assert lab.check_build(True)['hex_sha256']==BUILD_SHA[build]
            path=tmp/'cpu.so'
            cfile='tools/omf_fast.c'
            if source is not None:
                cfile=tmp/'instrument.c'
                cfile.write_text(source)
            subprocess.run(['cc','-std=c99','-O3','-fPIC','-shared','-Itools',str(cfile),'-o',str(path)],check=True)
            engines=[Interpreter(path)]
            for i in range(1,copies):
                extra=tmp/f'cpu{i}.so'
                shutil.copyfile(path,extra)
                engines.append(Interpreter(extra))
            yield engines
        finally:
            lab.ASM,lab.HEX=ORIG_ASM,ORIG_HEX

def label(j):return '/'.join(CASES[j])
def boot(cpu,case):
    cpu.launches(case)
    assert cpu.lib.get_rx_pending()==0
def stream(cpu,packets,hello):
    code,resp=cpu.run(b''.join(packets),4*len(packets))
    assert code==1 and cpu.lib.get_rx_pending()==0 and resp[:4]==hello
    wire.verify_replies([VALID]+[resp[i:i+4] for i in range(4,len(resp),4)])

def recovery(cpu,saved,build,delay=600000):
    cpu.reset(saved)
    assert cpu.run(steps=delay)==(0,b'')
    assert cpu.exchange(HELLO)==RV[build]
    assert cpu.lib.get_rows_written()==0 and bytes(cpu.snapshot())==bytes(saved)

def resend(cpu,target,packets,build,case):
    stream(cpu,packets,RV[build])
    assert cpu.lib.get_rows_written()==N+2
    assert bytes(cpu.snapshot())==bytes(target)
    boot(cpu,case)
    cpu.reset(cpu.snapshot())
    boot(cpu,case)
    assert cpu.lib.get_rows_written()==0
