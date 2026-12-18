"""Construct synthetic nonvolatile damage in memory, never touch a device."""
from lablib import *
from itertools import product
from random import Random
def test(build):
    with devices(build,1) as (cpu,):
        items=[]
        all_images=[Words(*lab.expected_flash(lab.application(c))) for c in CASES]
        for i,case in enumerate(CASES):
            rng=Random(101+i)
            perfect=all_images[i]
            n_repaired=0
            # Every validity word may be correct, erased, or zero in this model.
            # A cold boot only sees the resulting words, irrespective of order.
            torn=0
            for m in product(range(3),repeat=4):
                alt=Words.from_buffer_copy(perfect)
                for j,which in enumerate(m):
                    a=A+j
                    alt[a]=(perfect[a],0x3fff,0)[which]
                if not any(m):
                    cpu.reset(alt);boot(cpu,case)
                    continue
                recovery(cpu,alt,build)
                torn+=1
            assert torn==80
            # Every marker belonging to one of the other six images.
            stale=0
            for j,other in enumerate(all_images):
                if j==i:continue
                alt=Words.from_buffer_copy(perfect)
                alt[A:A+4]=other[A:A+4]
                assert bytes(alt)!=bytes(perfect)
                recovery(cpu,alt,build,4_000_000)
                stale+=1
            # One changed bit at each startup or marker location, at each end
            # and at 12 random physical application addresses, without re-signing.
            locations=list(range(A,A+8))+[4,A-1]+rng.sample(range(5,A-1),12)
            for pos,a in enumerate(locations):
                alt=Words.from_buffer_copy(perfect)
                alt[a]^=(1<<rng.randrange(14))
                recovery(cpu,alt,build,4_000_000)
                if pos in [0,4,8,9,20]:
                    resend(cpu,perfect,list(wire.transfer(lab.application(case))),build,case)
                    n_repaired+=1
            # Sample incomplete application writes with a deliberately cleared marker.
            torn_body=0
            for a in (4,0x1000,A-4,A+4):
                for changed in range(1,4):
                    alt=Words.from_buffer_copy(perfect)
                    alt[A:A+4]=[0]*4
                    alt[a:a+changed]=[rng.randrange(16384) for _ in range(changed)]
                    recovery(cpu,alt,build)
                    torn_body+=1
            items.append(dict(image=label(i),torn_markers=torn,stale_markers=stale,
                physical_single_bit_sites_checked=locations,full_replays=n_repaired,
                interrupted_rows_with_partial_data=torn_body,all_damage_waited_for_recovery=True))
            print(build,label(i),'ok',flush=True)
        return items
if __name__=='__main__':
    out={b:test(b) for b in RV}
    Path(__file__).with_name('damage-results.json').write_text(json.dumps(out,indent=2)+'\n')
