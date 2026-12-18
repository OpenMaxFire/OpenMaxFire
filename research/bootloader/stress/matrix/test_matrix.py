"""Reset an independent interpreter after every row of every transfer.
Also send a full replacement after a sample of those resets on every pair."""
from lablib import *
from concurrent.futures import ProcessPoolExecutor
import random, time, sys

def batch(job):
    build,ti=job
    with devices(build) as (main,probe):
        target=CASES[ti]
        app=lab.application(target)
        desired=Words(*lab.expected_flash(app))
        packets=list(wire.transfer(app))
        out=[]
        for si,case in enumerate(CASES):
            old=Words(*lab.expected_flash(lab.application(case)))
            main.reset(old)
            check_at={1,2,64,256,488,976,1464,1951,1952}
            rng=random.Random(100*si+ti)
            while len(check_at)<12:check_at.add(rng.randrange(3,N-1))
            assert main.exchange(packets[0])==VALID
            wire.check_reply(wire.BEGIN,main.exchange(packets[1]))
            assert bytes(main.snapshot())==bytes(old)
            probe.reset(old)
            boot(probe,case)
            count=full=0
            digest=hashlib.sha256()
            expected=Words.from_buffer_copy(old)
            expected[A:A+4]=[0]*4
            for row,pkt in enumerate(packets[2:-1],1):
                address=(row-1)*4
                wire.check_reply(address,main.exchange(pkt))
                saved=main.snapshot()
                a=address if address else A+4
                expected[a:a+4]=desired[a:a+4]
                # Exact per-row flash state including resident code and reset stub.
                assert bytes(saved)==bytes(expected)
                assert main.lib.get_rows_written()==row+1
                digest.update(bytes(saved))
                recovery(probe,saved,build)
                count+=1
                if row in check_at:
                    resend(probe,desired,packets,build,target)
                    full+=1
            assert count==N and full==len(check_at)
            wire.check_reply(A,main.exchange(packets[-1]))
            assert bytes(main.snapshot())==bytes(desired) and main.lib.get_rows_written()==N+2
            boot(main,target)
            main.reset(main.snapshot())
            boot(main,target)
            out.append(dict(build=build,source=label(si),target=label(ti),clean_transfer_and_restart=True,
                    reset_after_begin_launches_source=True,independently_reset_rows=count,
                    recovery_hello_after_timeout=count,partial_memory_trace_sha256=digest.hexdigest(),
                    full_resends_compared_and_rebooted=full,full_resend_at_rows=sorted(check_at)))
            print(build,label(si),label(ti),count,full,'OK',flush=True)
        return out

if __name__=='__main__':
    t=time.time()
    results=[]
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv)>1 else 4) as pool:
        for group in pool.map(batch,[(b,i) for i in range(7) for b in RV]):results.extend(group)
    print(json.dumps({'pairs':len(results),'row_restarts':sum(i['independently_reset_rows'] for i in results),
          'complete_replays':sum(i['full_resends_compared_and_rebooted'] for i in results),'elapsed_seconds':time.time()-t}))
    (Path(__file__).parent/'matrix-results.json').write_text(json.dumps(results,indent=2)+'\n')
