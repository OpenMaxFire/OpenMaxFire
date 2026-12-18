"""Offline check of the temporary study, using the project's two interpreters.
Run in a separate Python process on Linux. Does not edit any checkout files.
"""
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess, json
from recovery_trials import study_source
from tools import omf_protocol as protocol, verify_omf_loader as lab, omf_sweep as sweep

# Python starts on blank flash. C checks recovery with the dedicated probe.
# All C transfers in this suite start on a valid image except the seven
# explicit bad-image retries, which start in recovery.
def recovery_reply(address,reply):
    if address==protocol.HELLO:
        lab.require(reply==bytes.fromhex("b152ffff"),"invalid recovery response")
        return 0x52,protocol.IDLE
    return protocol.check_reply(address,reply)

def recovery_retry(replies):
    replies=iter(replies)
    recovery_reply(protocol.HELLO,next(replies))
    addresses=(protocol.BEGIN,*range(0,protocol.COMMIT,4),protocol.COMMIT)
    for a,r in zip(addresses,replies,strict=True):
        protocol.check_reply(a,r)

def test():
    with TemporaryDirectory() as tmp:
        src=study_source()
        lab.ASM=Path(tmp)/"study.asm"
        lab.HEX=Path(tmp)/"study.hex"
        lab.ASM.write_text(src)
        subprocess.run(["gpasm","-q",str(lab.ASM)],check=True,cwd=tmp)
        build=lab.check_build(True)
        lab.require(build["resident_code_words"]==375,"unexpected build")
        # Copy two test functions with locally scoped reply decoders only.
        # Matrix transfers, fault injections, memory comparisons, and every
        # other assertion retain the checkout's original verifiers.
        from types import FunctionType
        def adjust(f,**hooks):
            return FunctionType(f.__code__,dict(f.__globals__,**hooks),f.__name__,f.__defaults__,f.__closure__)
        sweep.Interpreter.stays_in_recovery=adjust(sweep.Interpreter.stays_in_recovery,check_reply=recovery_reply)
        sweep.faults=adjust(sweep.faults,verify_replies=recovery_retry)
        lab.check_reply=recovery_reply
        with ProcessPoolExecutor(3,mp_context=get_context("fork")) as pool:
            checks=list(pool.map(lab.python_case,lab.CASES))
        return {"scope":"Isolated temporary study. Test-only recovery response 0x52. No device I/O.",
            "build":build,"python":checks,"independent":sweep.sweep(lab.CASES)}
if __name__=="__main__":
    print(json.dumps(test(),indent=2))
