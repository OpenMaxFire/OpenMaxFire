"""Replay decoded EEPROM consumers against stock 2.06 with synthetic RAM and EEPROM.
Run from an OpenMaxFire source tree with PYTHONPATH=src:tests:. python3 -B /path/to/trace206.py
This file uses the project's pure software PIC simulator only.
"""
import csv
import json
import sys
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tools.firmware_pipeline import parse_ihex
from tools.pic14_emulator import PIC16F877A
from openmaxfire.configuration import configuration_schema

OUT = Path(__file__).resolve().parent
IMAGE = Path("reverse-engineering/firmware/2.06/extracted/Bixby_02060021_PICkit.hex").read_bytes()
CPU = PIC16F877A(parse_ihex(IMAGE), fast_forward_delays=False, data_eeprom=bytes(range(256)))
SCHEMA = [f for f in configuration_schema(5).fields if f.name.startswith('fuel_')]
assert len(SCHEMA)==71
CASES = {
    # entry, stop before PC, observed result (RAM address, size), read instruction, meaning
    "fan": (0x059D, 0x05AF, 0x78, 2, 0x040C, "Level fan scale before trim"),
    "feed": (0x1BC3, 0x14B7, 0x78, 2, 0x040C, "Level inverse feed interval before trim"),
    "ash_increment": (0x0B90, 0x0BA8, 0x39, 2, 0x040C, "Ash increment added to 16-bit accumulator"),
    "startup_fan": (0x14C5, 0x14D3, 0x78, 2, 0x040C, "Startup fan scale before trim"),
    "startup_feed": (0x19FD, 0x14B7, 0x78, 2, 0x040C, "Inverse startup feed interval"),
    "startup_time_percent": (0x1A3B, 0x1A56, 0x78, 2, None, "Editor startup-time field, no separate application consumer located"),
    "igniter_time_percent": (0x1A3B, 0x1A56, 0x78, 2, 0x040C, "Igniter interval scale"),
    "ash_dump_fan": (0x1CE9, 0x1D00, 0x78, 2, 0x040C, "Ash-dump fan scale after selecting heat level"),
    "ash_dump_feed": (0x1CBF, 0x14B7, 0x78, 2, 0x040C, "Inverse ash-dump feed interval"),
    "ash_dump_time_percent": (0x1D98, 0x1DAD, 0x78, 2, 0x07A9, "Ash-dump interval scale"),
    "ash_dump_target_percent": (0x07BE, 0x07D8, 0x78, 2, 0x07A9, "Ash accumulator threshold"),
    "ash_dump_heat_level": (0x1C2E, 0x1C4B, 0x7C, 1, 0x160A, "Ash-dump heat override, internal zero-based target"),
    "convection_tc_25_percent": (0x0C41, 0x0CEF, 0x29, 1, 0x0C54, "Convection lower interpolation breakpoint"),
    "convection_tc_100_percent": (0x0C41, 0x0CEF, 0x29, 1, 0x0C62, "Convection upper interpolation breakpoint"),
    "thermostat_heat_level": (0x1C2E, 0x1C4B, 0x7C, 1, None, "Named in the BixCheck data table, no control read in the thermostat tests")
}
def details(f):
    fuel,group,*level=f.name.split('.')
    return fuel,group,int(level[0][-1])-1 if level else 3,0 if fuel=='fuel_a' else 0x30

def replay(f,value,*,valid=1,ram=None,ee=None,alternate=None,bank=0):
    fuel,group,level,delta=details(f)
    entry,stop,address,n,_,_=CASES[group]
    if alternate:entry,stop,address,n = alternate
    cpu = deepcopy(CPU,{id(CPU.words): CPU.words})   # unchanged program memory
    cpu.pc=entry
    cpu.status=0x18 | bank<<5
    regs={0x0A:(entry>>8)&0x18, 0xA0:valid,0x51:0 if delta else 4,0x4C:0x40|level,0x57:123,
          0x5D:7,0x2D:4}
    if group=='ash_dump_heat_level':
        regs.update({0x50:2,0x4C:0x53})
    if group=='thermostat_heat_level':
        regs.update({0x4C:0x4B})
    for k,v in {**regs,**(ram or {})}.items():cpu.ram[k]=v
    cpu.eeprom.update({0x63+delta:6,0x68+delta:90,0x69+delta:170,0x5B+delta:100})
    cpu.eeprom.update(ee or {})
    cpu.eeprom[f.address]=value
    cpu.run(5000, until=lambda c:c.pc==stop)
    assert cpu.pc==stop,(f.name,hex(cpu.pc),value,cpu.stack)
    assert not cpu.flash_writes and not any("write" in e.kind for e in cpu.events)
    # TraceEvent.pc is post-fetch. Check the preceding instruction is BSF EECON1,RD.
    reads = [(e.pc-1, int(e.detail[9:11],16),e.value) for e in cpu.events if e.kind=='eeprom_read']
    for pc,a,x in reads:
        assert cpu.words[pc]==0x140C and cpu.eeprom[a]==x,(pc,a,x)
    return int.from_bytes(cpu.ram[address:address+n],"little"),reads,cpu
def sweep():
    outputs={}
    for f in SCHEMA:
        fuel,group,level,delta=details(f)
        read_pc=CASES[group][4]
        data=[]
        instructions=0
        for v in range(256):
            x,reads,cpu=replay(f,v)
            actual=[(pc,val) for pc,a,val in reads if a==f.address]
            if read_pc is None:
                assert not actual
            else:
                assert actual and all(p==read_pc and val==v for p,val in actual)
            data.append(x)
            instructions+=cpu.steps
        fallback,reads,cpu=replay(f,255,valid=0)
        assert not reads,(f.name,reads)
        assert bool(len(set(data))>1)==bool(read_pc)
        outputs[f.name]=dict(outputs=data,fallback=fallback,instructions=instructions)
        print(f.name,len(set(data)),instructions,flush=True)
    (OUT/'response.json').write_text(json.dumps(outputs,indent=None,sort_keys=True)+'\n')
if __name__=='__main__':
    sweep()
