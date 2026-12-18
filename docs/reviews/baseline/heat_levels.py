"""Offline cross-check of the heat-level fields. No serial port or vendor process."""
from pathlib import Path
import sys
root=Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve()
sys.path[:0]=[str(root), str(root/'src')]
from tools.pic14_emulator import (PIC16F877A, parse_ihex, execute_telemetry_slot,
                                APPLICATION_SPECS, synthetic_controller_eeprom)
from openmaxfire.profiles import PROFILES
from openmaxfire.monitor import MonitorState
from openmaxfire.protocol import parse_response_line
from openmaxfire.control import plan_control

for ver,path,fmt in APPLICATION_SPECS[1:]:
    pic=PIC16F877A(parse_ihex((root/'reverse-engineering/firmware'/path).read_bytes()),
                   data_eeprom=synthetic_controller_eeprom(fmt))
    pic.run(250000)
    pic.events.clear()
    pic.recent.clear()
    pic.pc_hits.clear()
    p=next(p for p in PROFILES if p.firmware_version==ver)
    # Isolate just the low-three-bit increment/decrement logic. Set bank 0
    # and page 0. This deliberately skips upstream conditions and input handling.
    start=0x107 if ver=='2.06' else 0xed
    assert pic.words[start]==0x1d52 and pic.words[start+14]==0x03dd
    for flags,delta in [(0,0),(4,1),(8,-1)]:
        for level in range(8):
            s=pic.clone()
            s.stack.clear()
            s.ram[11]=0
            s.status=0x18
            s.ram[10]=0
            s.pc=start
            s.ram[0x4c]=0x43
            s.ram[0x52]=flags
            s.ram[0x5d]=level
            s.run(20,until=lambda cpu:cpu.pc==start+15)
            assert s.pc==start+15 and s.ram[0x4c]==0x43
            assert s.ram[0x5d]==max(0,min(level+delta,7))
    # Feed two independent variables through the real firmware senders
    # in isolated clones. These are synthetic states, not physical readings.
    seen=0
    for current in range(8):
        for target in range(8):
            m=MonitorState(profile=p)
            for i,expected in [(9,0x40+current),(0x14,target)]:
                s=pic.clone()
                s.ram[0x4c]=0x40+current
                s.ram[0x5d]=target
                r=execute_telemetry_slot(s,ver,i)
                assert r.sender_seen and r.error is None
                msg=next(line for line in r.response.splitlines() if line.startswith(b'T'))
                f=parse_response_line(msg)
                assert f.index==i and f.values==(expected,)
                m.observe(f,monotonic_ns=1)
            snap=m.typed_snapshot(now_monotonic_ns=2)
            # Expected display from independent BixCheck update-handler analysis.
            if (snap.current_heat_level,snap.target_heat_level)!=(current+1,target+1):
                seen+=1
            if (current,target)==(3,5):
                plan=plan_control('set_level',p,snap,target_level=6)
                print(ver,'T0943 + T1405, BixCheck display 4/6, API',
                      snap.current_heat_level,snap.target_heat_level,
                      'flag_mode',snap.telemetry.flag_mode,'planned presses to request 6',
                      len(plan.operations),'executable',plan.executable)
    print(ver,'24 isolated branch checks passed. Display mismatches',seen,'of 64 synthetic pairs')

# Format 04 has no paired vendor application in the archive. This is a
# separate test of internal variables. Physical level meanings remain open.
ver,path,fmt=APPLICATION_SPECS[0]
pic=PIC16F877A(parse_ihex((root/'reverse-engineering/firmware'/path).read_bytes()),
               data_eeprom=synthetic_controller_eeprom(fmt))
pic.run(250000,until=lambda cpu: cpu.pc==0x191f)
assert pic.pc==0x191f
pic.events.clear()
pic.recent.clear()
pic.pc_hits.clear()
for flags,delta in [(0,0),(4,1),(8,-1)]:
    for level in range(8):
        s=pic.clone()
        s.ram[11]=0
        s.status=0x18
        s.ram[10]=0
        s.pc=0x137
        s.ram[0x4c]=0x43
        s.ram[0x51]=flags
        s.ram[0x5c]=level
        s.run(20,until=lambda cpu:cpu.pc==0x147)
        assert s.pc==0x147 and s.ram[0x4c]==0x43
        assert s.ram[0x5c]==max(0,min(level+delta,7))
for current in range(8):
    for target in range(8):
        for i,expected in [(10,current),(11,target),(12,0x40+current)]:
            s=pic.clone()
            s.ram[0x4c]=0x40+current
            s.ram[0x5c]=target
            r=execute_telemetry_slot(s,ver,i)
            assert r.sender_seen and r.error is None
            msg=next(line for line in r.response.splitlines() if line.startswith(b'T'))
            f=parse_response_line(msg)
            assert f.index==i and f.values==(expected,),(i,expected,f)
print('2.02 synthetic. 24 branch checks and 64 telemetry triples passed. T0A follows low state bits, T0B follows the independent selection, T0C carries full state.')

from collections import Counter
import json
path=root/'research/live/2026-08-23-fw202-control-faults/validation/traffic.jsonl'
print("2.02 historical receive counts between host actions. Arrival order cannot resolve internal event timing.")
partial=bytearray()
counts=Counter()
group='before ON'
for line in path.open():
    row=json.loads(line)
    if row.get('direction')=='rx':
        for b in bytes.fromhex(row['data_hex']):
            if b in (10,13):
                msg=partial.upper().decode(errors='replace')
                if msg.startswith(('T0A','T0B','T0C')): counts[msg]+=1
                partial.clear()
            else: partial.append(b)
    elif row.get('direction')=='tx' and row['data_ascii'].startswith('CW'):
        print(group,dict(counts))
        counts.clear()
        group='after '+{'12':'ON','14':'UP','18':'DOWN','11':'OFF'}[row['data_ascii'][-2:]]
print(group,dict(counts))
