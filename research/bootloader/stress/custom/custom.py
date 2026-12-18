"""Offline tests only. Run with assertions enabled, no device or port access."""
from pathlib import Path
import hashlib, json, subprocess, tempfile
from struct import pack, unpack
from zlib import crc32
from tools import omf_images as images, omf_protocol as wire, verify_omf_loader as lab
from tools.omf_sweep import Interpreter
from openmaxfire.firmware import FirmwareImage
from openmaxfire.firmware_catalog import FIRMWARE_CORPUS, validate_firmware_corpus
from recovery_trials import study_source

N=wire.APPLICATION_WORDS
def digest(data):
    return hashlib.sha256(data).hexdigest()

# The normal C interpreter stops at an application entry address. In a private
# build add one extra stop location, and permit exactly 64 steps of the harmless
# RAM-only test snippets after reaching a recognized entry address.
def interpreter(tmp):
    raw=Path("tools/omf_fast.c").read_text()
    stop="if (cpu.pc == 0x1800 || cpu.pc == 0x1825)"
    assert raw.count(stop)==1
    raw=raw.replace(stop,"if (cpu.pc == 0x1800 || cpu.pc == 0x1825 || cpu.pc == 0x1810)")
    raw+="""
API int observe_test_snippet(void) {
    int n;
    cpu.sent=0;
    for(n=0;n<64;n++){
        unsigned instr=flash[cpu.pc];
        cpu.pc=(cpu.pc+1)&PC_MASK;
        if (step(instr, 0, 0)) return -1;
    }
    return cpu.ram[0x50];
}
"""
    src=tmp/"observe.c"
    src.write_text(raw)
    subprocess.run(["cc","-O3","-std=c99","-shared","-fPIC",str(src),"-o",str(tmp/"test.so")],check=True)
    return Interpreter(tmp/"test.so")

def record(offset,data,typ=0):
    b=bytes([len(data),offset>>8,offset&255,typ])+data
    return b":"+ (b+bytes([(-sum(b))&255])).hex().encode()+b"\n"

def files(tmp):
    eof=record(0,b"",1)
    good=record(0,b"\x01\x00")
    cases={
        "empty":b"",
        "non_ascii":b"\xff"+good+eof,
        "bad_checksum":good[:-3]+b"00\n"+eof,
        "non_hex_digits":b":7Z\n"+eof,
        "truncated_record":good[:-4]+b"\n"+eof,
        "missing_eof":good,
        "data_after_eof":good+eof+good,
        "conflicting_duplicate":good+record(0,b"\x02\x00")+eof,
        "word_out_of_range":record(0,b"\x00\x40")+eof,
        "even_orphan":record(0,b"\x01")+eof,
        "odd_orphan":record(1,b"\x01")+eof,
        "lost_record_colon":good[1:]+eof,
        "only_eof":eof,
        "identical_duplicate":good+good+eof,
        "single_word":good+eof,
    }
    entry=next(x for x in FIRMWARE_CORPUS if x.firmware_version=="2.71")
    actual=Path(entry.relative_path).read_bytes()
    changed=actual.splitlines(keepends=True)
    # Preserve the exact number and length of records and recalculate the line
    # checksum, so the only failure in the catalog is the reference file hash.
    for n,row in enumerate(changed):
        if not row.startswith(b":"):continue
        rec=bytes.fromhex(row[1:].decode())
        if rec[3]==0 and rec[0]>=4:
            adjusted=bytearray(rec)
            adjusted[4]^=1
            adjusted[-1]=(-sum(adjusted[:-1]))&255
            changed[n]=b":"+adjusted.hex().upper().encode()+row[len(row.rstrip()):]
            break
    cases["altered_stock_fresh_line_checksum"]=b"".join(changed)
    cases["unaltered_stock_control"]=actual
    out={}
    fake=tmp/entry.relative_path
    fake.parent.mkdir(parents=True)
    for label,blob in cases.items():
        try:
            img=FirmwareImage.parse(blob,filename=entry.filename)
            result={"parsed":True,"words":len(img.program_words)}
        except ValueError as e:
            result={"parsed":False,"error":str(e)}
        fake.write_bytes(blob)
        verify,=validate_firmware_corpus(tmp,catalog=(entry,)).results
        assert verify.valid==(label=="unaltered_stock_control")
        if label=="altered_stock_fresh_line_checksum":
            assert verify.errors==("SHA-256 mismatch",)
        result["accepted_as_stock_271"]=verify.valid
        out[label]=result
    return out

def blocked(fn,*args):
    try:
        fn(*args)
    except ValueError as e:
        return str(e)
    raise AssertionError("input unexpectedly accepted")

def rejected_host(a):
    bad={"empty":(),"short_one_word":a[:-1],"short_one_row":a[:-4],
         "whole_chip":tuple(lab.expected_flash(a)),"extra_word":a+(0,),
         "zero_vector":(0,)*4+a[4:],"negative":a[:4]+(-1,)+a[5:],
         "bit14":a[:4]+(0x4000,)+a[5:],"non_integer":a[:-1]+(0.0,),
         "boolean":a[:-1]+(True,)}
    out={k:blocked(wire.transfer,v) for k,v in bad.items()}
    out["unsupported_stock_version"]=blocked(images.stock_application,"9.99")
    out["unsupported_factory_2.02"]=blocked(images.factory_application,"2.02")
    return out

def tiny(start,value):
    words=[0]*N
    words[:4]=[0x3018,0x008a,0x2800+(start&0x7ff),0]
    # A two-instruction assignment to general-purpose RAM and a fixed idle loop.
    words[start:start+3]=[0x3000+value,0x00d0,0x2800+((start+2)&0x7ff)]
    return tuple(words)

def stimulate(cpu,frames,recovery=False,study=False,terminal=True):
    status,raw=cpu.run(b"".join(frames),len(frames)*4)
    assert status==1 and cpu.lib.get_rx_pending()==0
    reply=0x52 if recovery and study else wire.IDENT
    assert raw[:4]==bytes([0xb1,reply,0xff,0xff])
    for pos,f in enumerate(frames[1:],1):
        ack=raw[pos*4:pos*4+4]
        a=int.from_bytes(f[2:4],"little")
        if a==wire.COMMIT and not terminal:
            assert wire.parse_reply(ack)==(wire.ERROR,wire.IDLE)
        else:wire.check_reply(a,ack)
    return raw[-4:].hex()

def run_build(cpu,study):
    a=images.stock_application("2.02")
    b=images.stock_application("2.06")
    c=images.stock_application("2.70")
    d=images.stock_application("2.71")
    other=images.factory_application("2.71")
    damaged=d[:900]+(d[900]^1,)+d[901:]
    mixed=d[:1024]+a[1024:]
    loop=list(tiny(0x1800,0x38));loop[0x1800]=0x2800
    broken=tuple(loop)
    padded=a[:1024]+(0x3fff,)*(N-1024)
    alt=tiny(0x1810,0x72)
    tests=[
        ("custom_A",tiny(0x1800,0x3d),"2.06",0x1800,0x3d,None),
        ("custom_B",tiny(0x1825,0x9e),"2.71",0x1825,0x9e,None),
        ("custom_alternative_entry",alt,"2.06",0x1810,0x72,None),
        ("application_stuck_at_entry",broken,"2.06",0x1800,0,None),
        ("truncated_then_erased_padding",padded,"2.02",0x1800,None,None),
        ("all_body_erased",a[:4]+(0x3fff,)*(N-4),"2.02",0x1800,None,None),
        ("wrong_release_valid_crc",b,"2.70",0x1800,None,None),
        ("wrong_271_history_valid_crc",other,"2.71",0x1825,None,None),
        ("mixed_versions_fresh_crc",mixed,"2.71",0x1825,None,None),
        ("single_changed_word_fresh_crc",damaged,"2.71",0x1825,None,None),
        ("single_changed_word_original_crc",damaged,"2.71",0x1825,None,d),
        ("mixed_versions_original_crc",mixed,"2.71",0x1825,None,d),
        ("wrong_release_intended_crc",b,"2.70",0x1800,None,c),
        ("wrong_271_history_intended_crc",other,"2.71",0x1825,None,d),
        ("truncated_then_padded_original_crc",padded,"2.02",0x1800,None,a),
        ("startup_row_disagrees_with_crc",c[:4]+d[4:],"2.71",0x1800,None,d),
        ("unsupported_but_unchanged_271",d,"2.06",0x1825,None,None),
    ]
    seed=lab.expected_flash(c)
    rescue=list(wire.transfer(c))
    def restore(saved,recovery):
        cpu.reset(saved)
        stimulate(cpu,rescue,recovery,study)
        assert cpu.snapshot()[:]==seed and cpu.lib.get_rows_written()==wire.ROWS+2
        cpu.launches(("5215","2.70"))
        cpu.reset(cpu.snapshot())
        cpu.launches(("5215","2.70"))
        assert cpu.lib.get_rows_written()==0
    results=[]
    for label,words,claimed,pc,cookie,original in tests:
        reason=blocked(images._verify,words,"2.02",claimed)
        raw=pack(f"<{N}H",*words)
        if label=="custom_alternative_entry":
            codec=blocked(wire.transfer,words)
            packets=list(wire._frames(raw)) # Synthetic emulator-only peer with different entry.
        else:
            packets=list(wire.transfer(words));codec="accepted"
        accepted=original is None
        if not accepted:packets[-1]=wire.frame(wire.COMMIT,wire.metadata(original))
        cpu.reset(seed)
        last=stimulate(cpu,packets,terminal=accepted)
        saved=cpu.snapshot()
        marker=[0x2a00+v for v in pack("<I",crc32(raw))] if accepted else [0]*4
        assert saved[:4]==seed[:4] and saved[lab.ENTRY:]==seed[lab.ENTRY:]
        assert saved[4:N]==list(words[4:]) and saved[N+4:N+8]==list(words[:4])
        assert saved[N:N+4]==marker
        assert cpu.lib.get_rows_written()==wire.ROWS+1+int(accepted)
        result={"label":label,"claimed_stock_5215":claimed,"stock_hash_or_startup_check":reason,
                "offline_transfer_codec":codec,"sha256":digest(raw),"terminal_reply":last,
                "commit":accepted,"observed_pc":[]}
        for launch in ("after_request","after_reset"):
            if launch=="after_reset":cpu.reset(saved)
            status,data=cpu.run(steps=4_000_000)
            assert status==(pc if accepted else 0) and not data
            if accepted:
                result["observed_pc"].append(hex(status))
                if cookie is not None:
                    v=cpu.lib.observe_test_snippet()
                    assert v==cookie and cpu.lib.get_pc()==pc+(2 if cookie else 0)
                    result.setdefault("observed_ram_50",[]).append(hex(v))
                    result.setdefault("after_64_steps_pc",[]).append(hex(cpu.lib.get_pc()))
            else:
                assert cpu.exchange(wire.frame(wire.HELLO))==bytes([0xb1,0x52 if study else 0x49,255,255])
            assert cpu.snapshot()[:]==saved[:]
        restore(saved,not accepted)
        result["reset_and_full_270_restore"]=True
        results.append(result)
    cuts=[]
    for name,sample in (("custom_A",tests[0][1]),("application_stuck_at_entry",broken)):
        frames=list(wire.transfer(sample))
        for rows in (1,2,256,976,1951,1952):
            cpu.reset(seed)
            stimulate(cpu,frames[:2+rows])
            partial=cpu.snapshot()
            assert partial[N:N+4]==[0]*4 and partial[:4]==seed[:4] and partial[lab.ENTRY:]==seed[lab.ENTRY:]
            cpu.reset(partial)
            assert cpu.run(steps=650000)==(0,b"")
            assert cpu.exchange(wire.frame(wire.HELLO))==bytes([0xb1,0x52 if study else 0x49,255,255])
            restore(partial,True)
            cuts.append({"app":name,"rows":rows,"recovery_replied":True,"reset_and_full_270_restore":True})
    return {"build":lab.check_build(),"applications":results,"cuts":cuts}

if __name__=="__main__":
    if not __debug__:raise RuntimeError("assertions required")
    with tempfile.TemporaryDirectory() as path:
        tmp=Path(path)
        cpu=interpreter(tmp)
        out={"scope":"Offline only, no serial devices. Full application comparisons and synthetic snippets.",
            "hex_files":files(tmp),"rejected_host_cases":rejected_host(images.stock_application("2.02"))}
        src=study_source()
        out["v1"]=run_build(cpu,False)
        lab.ASM=tmp/"study.asm"
        lab.HEX=tmp/"study.hex"
        lab.ASM.write_text(src)
        subprocess.run(["gpasm","-q",str(lab.ASM)],cwd=tmp,check=True)
        out["study"]=run_build(cpu,True)
        assert out["study"]["applications"]==out["v1"]["applications"]
        assert out["study"]["cuts"]==out["v1"]["cuts"]
        print(json.dumps(out,indent=2))
