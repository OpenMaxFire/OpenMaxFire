"""Loss, noise, duplicate and stale control traffic against the PIC instructions."""
from lablib import *
from collections import Counter
from random import Random

def damaged(pkt):
    for i in range(len(pkt)*8):
        v=bytearray(pkt)
        v[i//8]^=1<<(i%8)
        yield "single_bit",bytes(v)
    for i in range(len(pkt)):
        yield "truncated",pkt[:i]
        yield "deleted",pkt[:i]+pkt[i+1:]
    for i in range(0,len(pkt)-1):
        if pkt[i]!=pkt[i+1]:
            yield "adjacent_swap",pkt[:i]+pkt[i:i+2][::-1]+pkt[i+2:]

SOURCE='#include "omf_fast.c"\n'+r"""
static unsigned char saved_cpu[sizeof cpu];
static uint16_t saved_flash[WORDS];
API void save_state(void) {
    memcpy(saved_cpu,&cpu,sizeof cpu);
    memcpy(saved_flash,flash,sizeof flash);
}
API void restore_state(void) {
    memcpy(&cpu,saved_cpu,sizeof cpu);
    memcpy(flash,saved_flash,sizeof flash);
}
API void randomize(unsigned seed) {
    for(int a=0x20;a<0x80;a++) {
        seed=seed*1664525u+1013904223u;
        cpu.ram[a]=seed>>24;
    }
}
API int scratch2c(void){return cpu.ram[0x2c];}
"""
def reply(cpu,packet):
    return wire.check_reply(int.from_bytes(packet[2:4],'little'),cpu.exchange(packet))
def run(build):
    with devices(build,2,SOURCE) as (cpu,probe):
        rng=Random(77237)
        images=[Words(*lab.expected_flash(lab.application(case))) for case in CASES]
        targets=[list(wire.transfer(lab.application(case))) for case in CASES]
        packets=targets[3]
        phases={0:"hello",1:"begin",2:"first",3:"second",2+N//2:"middle",N+1:"last",N+2:"commit"}
        cpu.reset(images[0])
        assert cpu.run(steps=1_850_000)==(0,b"")  # allow normal startup scan before mutating HELLO
        faults=[]
        dupes=[]
        for pos,p in enumerate(packets):
            if pos in phases:
                cpu.lib.save_state()
                before=bytes(cpu.snapshot())
                rows=cpu.lib.get_rows_written()
                rejected=Counter()
                for kind,packet in damaged(p):
                    cpu.lib.restore_state()
                    code,tx=cpu.run(packet,4,95_000)
                    assert code in [0,1] and not cpu.lib.get_rx_pending(),(pos,kind,code,tx.hex(),cpu.lib.get_rx_pending())
                    if code==1:assert wire.parse_reply(tx)[0]==wire.NAK
                    if code==0:assert not tx
                    assert cpu.lib.get_rows_written()==rows and bytes(cpu.snapshot())==before
                    # Same-session retransmission after silence.
                    reply(cpu,p)
                    rejected[kind]+=1
                faults.append(dict(phase=phases[pos],mutations=dict(rejected),valid_retry_after_each=True))
                cpu.lib.restore_state()
            reply(cpu,p)
            # Treat the ACK as lost. Retry the identical row, including commit.
            if pos>=2:
                expect=4*(pos-1) if pos<len(packets)-1 else wire.IDLE
                prev=bytes(cpu.snapshot())
                count=cpu.lib.get_rows_written()
                nack=wire.parse_reply(cpu.exchange(p))
                assert nack==(wire.NAK,expect),(pos,nack)
                assert bytes(cpu.snapshot())==prev and count==cpu.lib.get_rows_written()
                dupes.append(nack[1])
        assert bytes(cpu.snapshot())==bytes(images[3])
        boot(cpu,CASES[3])
        print(build,'mutations',sum(sum(i['mutations'].values()) for i in faults),'duplicates',len(dupes),flush=True)
        # Drop the serial stream after 33 rows. Restart the session via BEGIN
        # with the same valid image, reject the stale next packet and recover.
        cpu.reset(images[0])
        assert cpu.run(steps=1_850_000)==(0,b"")  # allow normal startup scan before mutating HELLO
        for p in packets[:35]:reply(cpu,p)
        state=bytes(cpu.snapshot())
        reply(cpu,packets[1])
        assert wire.parse_reply(cpu.exchange(packets[35]))==(wire.NAK,0)
        assert bytes(cpu.snapshot())==state
        for p in packets[2:]:reply(cpu,p)
        assert bytes(cpu.snapshot())==bytes(images[3])
        boot(cpu,CASES[3])
        # Random RAM, vendor-style traffic and passive serial noise on cold starts.
        boot_noise=[]
        for i,case in enumerate(CASES):
            flags=[]
            for x in (b'',b'\xea'*512, b'\x00'*128,b'\xff'*256,rng.randbytes(1024),packets[2][:11]):
                cpu.reset(images[i])
                cpu.lib.randomize(rng.randrange(1<<30))
                pc,data=cpu.run(x,64,4_000_000)
                assert pc==(0x1825 if case[1]=='2.71' else 0x1800) and data==b''
                assert cpu.lib.get_rows_written()==0
                assert bytes(cpu.snapshot())==bytes(images[i])
                flags.append(cpu.lib.scratch2c())
            if build=='study':assert not any(flags)
            boot_noise.append(dict(image=label(i),ram_2c_observed=flags))
        # HELLO repeatedly extends the valid boot window, silence releases it.
        cpu.reset(images[3])
        for n in range(16):
            assert cpu.exchange(HELLO)==VALID
            assert cpu.run(steps=400_000)==(0,b'')
        boot(cpu,CASES[3])
        # Retain a single physical memory image through repeated failures.
        saved=images[3]
        restarts=[]
        for i in range(64):
            t=rng.randrange(7)
            cut=rng.randrange(1,N+1)
            cpu.reset(saved)
            assert cpu.exchange(HELLO)==(RV[build] if i else VALID)
            for p in targets[t][1:cut+2]: reply(cpu,p)
            saved=cpu.snapshot()
            assert saved[A:A+4]==[0]*4 and saved[:4]==images[3][:4] and saved[A+8:]==images[3][A+8:]
            recovery(probe,saved,build)
            restarts.append([label(t),cut])
        resend(probe,images[5],targets[5],build,CASES[5])
        return dict(build=build,mutated_requests=faults,duplicates=len(dupes),
            duplicated_begin='progress reset, stale row rejected, full restart successful',
            repeated_hello='held for 16 polls, launched after silence',cold_boot_ram_and_serial_noise=boot_noise,
            chained_interruptions=restarts,full_recovery_after_chain=label(5))
if __name__=='__main__':
    out=[run(b) for b in RV]
    Path(__file__).with_name('link-results.json').write_text(json.dumps(out,indent=2)+'\n')
