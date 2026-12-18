"""Offline first installation study. Run from project root, never emits a chip image."""
from pathlib import Path
from hashlib import sha256
from struct import pack
import json, sys, subprocess
from tempfile import TemporaryDirectory

from tools import verify_omf_loader as lab
from tools.pic14_emulator import parse_ihex, execute_request
from recovery_trials import study_source
from zlib import crc32
from contextlib import contextmanager

ROOT=Path("reverse-engineering/firmware/derived-pickit/manifest.json")
FIRST=lab.COMMIT
START=FIRST+4
ENTRY=lab.ENTRY
END=lab.END

def stock():
    data=json.loads(ROOT.read_text())
    sources={(base,ver):data["authenticated_inputs"][ver+"-pickit"] for base,ver in [('5215','2.02'),('factory','2.06')]}
    for img in data['images']:
        fw=img['output']['firmware_version']
        who='5215' if img['base']['firmware_version']=='2.02' else 'factory'
        assert (who,fw) not in sources
        sources[who,fw]=img['output']
    assert set(sources)==set(lab.CASES)
    for case in lab.CASES:
        ref=sources[case]
        raw=Path(ref['path']).read_bytes()
        assert sha256(raw).hexdigest()==ref['sha256']
        old=dict(parse_ihex(raw).words)
        assert len(old)==8453
        assert all(k in old for k in [*range(END+4),0x2007,*range(0x2100,0x2200)])
        app=tuple(old[a+START if a<4 else a] for a in range(FIRST))
        assert app==lab.application(case)
        yield case,old,app

@contextmanager
def variant(build, where):
    old=lab.ASM,lab.HEX
    try:
        if build=="study":
            src=study_source()
            lab.ASM=Path(where)/"study.asm"
            lab.HEX=Path(where)/"study.hex"
            lab.ASM.write_text(src)
            subprocess.run(["gpasm","-q",str(lab.ASM)],check=True,cwd=where)
        meta=lab.check_build()
        assert meta["resident_code_words"]=={"study":375,"v1":376}[build]
        yield meta
    finally:
        lab.ASM,lab.HEX=old

def compose(old,app):
    new=old.copy()
    resident=lab.blank_flash()
    assert resident[:4]==[old[i] for i in range(4)]
    for i in range(ENTRY,END):
        new[i]=resident[i]
    tag=crc32(pack('<7808H',*app)).to_bytes(4,'little')
    for i,b in enumerate(tag):
        new[FIRST+i]=0x2a00|b
    diff=[i for i in old if old[i]!=new[i]]
    assert all(FIRST<=i<START or ENTRY<=i<END for i in diff)
    flash=[new[a] for a in range(END)]
    assert flash==lab.expected_flash(app)
    settings=bytes(new[a]&255 for a in range(0x2100,0x2200))
    return flash,settings,len(diff)

def report():
    result={}
    with TemporaryDirectory() as where:
        for build in ["v1","study"]:
            with variant(build,where) as meta:
                cases=[]
                for case,old,app in stock():
                    base,version=case
                    flash,settings,changes=compose(old,app)
                    cpu=lab.new_cpu(flash,settings)
                    lab.check_handoff(cpu,version,settings)
                    handoff=cpu.pc
                    reads=lab.check_application(cpu,version)
                    r=execute_request(cpu,b'AR02',step_limit=50_000)
                    assert not r.error and r.response.decode().strip().upper()==f'AR02{settings[2]:02X}'
                    assert not cpu.flash_writes and all(cpu.words[i]==v for i,v in enumerate(flash))
                    assert bytes(cpu.eeprom[i] for i in range(256))==settings
                    cases.append(dict(source=base,version=version,derived_precalibration=(case not in [('5215','2.02'),('factory','2.06')]),
                        difference_in_loader_words=changes,application_words_unchanged=len(app),other_sections_preserved_in_composition=True,
                        application_entry=f'{handoff:04X}',reads=reads,fixture_Off_after_handoff=version=='2.02',eeprom_read=r.response.decode().strip(),
                        stored_format=settings[2],required_format=lab.FORMATS[version],format_match=settings[2]==lab.FORMATS[version],
                        changes_to_eeprom_or_program_during_test=0))
                    print(build,case,'passed',file=sys.stderr,flush=True)
                result[build]=dict(build=meta,applications=cases)
    return result

if __name__=='__main__':
    print(json.dumps(report(),indent=2))
