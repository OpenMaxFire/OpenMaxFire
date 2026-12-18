"""Synthetic external first-install cuts. Only program memory changes in the model.
A torn PICkit job can also lose EEPROM or configuration. The simulator cannot
restore those via the serial protocol. No full chip image or device output.
"""
import sys, json
from tempfile import TemporaryDirectory
from pathlib import Path
from collections import Counter
from install import lab, stock, variant, compose, FIRST, ENTRY, START, END, subprocess
from tools.omf_sweep import Interpreter, HELLO_FRAME
from tools.omf_protocol import transfer, check_reply

VALID=bytes.fromhex('b149ffff')
RECOVERY=bytes.fromhex('b152ffff')
ERASED=0x3fff
ROWS=(END-ENTRY)//4

def serial_repair(sim,flash,desired,case,app,build):
    sim.reset(flash)
    assert sim.run(steps=4_000_000)==(0,b'')
    assert sim.lib.get_rows_written()==0
    reply=sim.exchange(HELLO_FRAME)
    assert reply==(VALID if build=='v1' else RECOVERY)
    stream=list(transfer(app))
    status,tx=sim.run(b''.join(stream[1:]),4*(len(stream)-1))
    assert status==1 and not sim.lib.get_rx_pending()
    assert len(tx)==4*(len(stream)-1)
    for offset,packet in enumerate(stream[1:]):
        check_reply(int.from_bytes(packet[2:4],'little'),tx[4*offset:4*offset+4])
    assert sim.snapshot()[:]==desired and sim.lib.get_rows_written()==1954
    sim.launches(case)
    sim.reset(desired)
    sim.launches(case)
    return reply.hex()

def first_response(sim,flash):
    sim.reset(flash)
    try:
        status,raw=sim.run(HELLO_FRAME,4,steps=4_000_000)
        if status==1 and raw in (VALID,RECOVERY):
            return "reply_"+raw.hex()
        if status==0:
            return "no_complete_reply_in_budget"
        if status in lab.HANDOFF:
            return "app_entry"
        return "other"
    except RuntimeError as err:
        return "C_model_limit_"+str(err).split(" at ")[0].replace(" ","_")

def prefix_cuts(sim,desired,marker):
    # Program, reset and startup preserved in this hypothetical sequence.
    # Enumerate all 94 strict prefixes of the resident code area, by rows.
    state=desired.copy()
    if not marker:state[FIRST:START]=[ERASED]*4
    state[ENTRY:]=[ERASED]*(END-ENTRY)
    result=[]
    for row in range(ROWS):
        result.append(first_response(sim,state))
        i=ENTRY+4*row
        state[i:i+4]=desired[i:i+4]
    return dict(counts=dict(Counter(result)),ordered_prefix_results=result)

def inspect(sim,case,old,app,build):
    flash,_,_=compose(old,app)
    # A cut after erasing the resident area. Physical reset vector, application,
    # startup and the correct checksum are deliberately left intact.
    image=flash.copy()
    image[ENTRY:]=[ERASED]*(END-ENTRY)
    sim.reset(image)
    # Four reset instructions jump over the entire app. Then 376 erased
    # instruction slots lead right back to reset. No path to the UART.
    for turn in range(3):
        rc,reply=sim.run(HELLO_FRAME if not turn else b'',4,steps=4)
        assert rc==0 and not reply and sim.lib.get_pc()==ENTRY
        rc,reply=sim.run(size=4,steps=END-ENTRY)
        assert rc==0 and not reply and sim.lib.get_pc()==0
    rc,reply=sim.run(size=4,steps=4_000_000)
    assert rc==0 and not reply and sim.lib.get_rx_pending()==len(HELLO_FRAME)
    assert sim.lib.get_rows_written()==0 and sim.snapshot()[:]==image

    # Simulate complete external replacement of that same program area, then
    # independently test a clean start and the serial identification window.
    restored=image.copy()
    restored[ENTRY:]=flash[ENTRY:]
    assert restored==flash
    sim.reset(restored)
    sim.launches(case)
    sim.reset(restored)
    assert sim.exchange(HELLO_FRAME)==VALID

    # Additional interrupted-install states with the loader intact.
    missing={
        'partial_hex_only':lab.blank_flash(),
        'lost_validity':flash[:FIRST]+[ERASED]*4+flash[START:],
        'lost_startup':flash[:START]+[ERASED]*4+flash[ENTRY:],
        'missing_mid_app_row':flash[:0x1000]+[ERASED]*4+flash[0x1004:],
        'missing_half_app':flash[:4]+[ERASED]*(FIRST//2-4)+flash[FIRST//2:],
        'no_app_body':flash[:4]+[ERASED]*(FIRST-4)+flash[FIRST:],
    }
    checks={}
    for k,d in missing.items():
        assert flash!=d,(case,k)
        checks[k]=serial_repair(sim,d,flash,case,app,build)
    print(build,case,'external recovery plus',len(checks),'application recoveries passed',file=sys.stderr,flush=True)
    return dict(source=case[0],version=case[1],resident_erased_only=dict(
        loop_steps=4+END-ENTRY,verified_loops=3,additional_steps=4_000_000,hello_consumed=False,
        external_restore_compared_8192_and_booted=True,valid_hello_after_external_restore=True),
        intact_loader_full_replays_and_cold_starts=checks),flash

def main():
    results={}
    with TemporaryDirectory() as t:
        lib=Path(t)/'cpu.so'
        subprocess.run(['cc','-std=c99','-O3','-fPIC','-shared','tools/omf_fast.c','-o',str(lib)],check=True)
        sim=Interpreter(lib)
        for b in ['v1','study']:
            with variant(b,t) as meta:
                cases=[]
                for case,old,app in stock():
                    item,flash=inspect(sim,case,old,app,b)
                    cases.append(item)
                    if case==('5215','2.02'):sample=flash
                cuts={name:prefix_cuts(sim,sample,flag) for name,flag in [('validity_present',True),('validity_erased',False)]}
                results[b]=dict(build=meta,results=cases,
                    additional_synthetic_prefix_cuts_5215_202=cuts)
    return results

if __name__=='__main__':
    print(json.dumps(main(),indent=2))
