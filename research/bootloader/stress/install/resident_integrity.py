"""Single missing resident row during external programming. Offline cases only.
No update request touches that memory. Run from the OpenMaxFire checkout.
"""
from install_interruptions import (Path, Counter, TemporaryDirectory, lab, variant,
    subprocess, Interpreter, stock, compose, ENTRY, END, ROWS, ERASED, VALID, transfer)
from tools.omf_protocol import check_reply
import json

def model_run(sim,*args,**kwargs):
    try:
        code,data=sim.run(*args,**kwargs)
        return (str(code),data)
    except RuntimeError:
        return ('model_limit',b'')

def experiment(sim,build):
    oldcase,old,app=next(stock())
    source,_,_=compose(old,app)
    dst=('5215','2.71')
    target=lab.application(dst)
    stream=list(transfer(target))
    desired=lab.expected_flash(target)
    outcomes=[]
    discrepancies=[]
    for n in range(ROWS):
        at=ENTRY+4*n
        damaged=source.copy()
        damaged[at:at+4]=[ERASED]*4
        assert damaged!=source
        sim.reset(damaged)
        rc,data=model_run(sim,steps=4_000_000)
        launch={'6144':'entry_2_02','0':'no_handoff','model_limit':'model_limit'}.get(rc,'other')
        sim.reset(damaged)
        rc,data=model_run(sim,stream[0],4,steps=4_000_000)
        if rc=='1' and data==VALID:
            hello='normal_identification'
        elif rc=='model_limit':
            hello='model_limit'
        else:
            hello='no_normal_identification'
        outcome='not_attempted'
        if hello=='normal_identification':
            rc,data=model_run(sim,b''.join(stream[1:]),4*(len(stream)-1),steps=12_000_000)
            if rc=='model_limit':
                outcome='model_limit'
            elif rc=='1' and data[-4:]==bytes.fromhex('b143ffff'):
                actual=sim.snapshot()[:]
                try:
                    for pos,pkt in enumerate(stream[1:]):
                        check_reply(int.from_bytes(pkt[2:4],'little'),data[pos*4:pos*4+4])
                except ValueError:
                    outcomes.append([launch,hello,'final_success_but_earlier_reply_failed'])
                    continue
                if actual==desired:
                    outcome='unexpected_resident_repair'
                elif actual[:ENTRY]==desired[:ENTRY] and actual[ENTRY:]==damaged[ENTRY:]:
                    sim.reset(actual)
                    rc,_=model_run(sim,steps=4_000_000)
                    outcome='commit_app_correct_loader_still_damaged_'+{'6181':'entry_2_71','model_limit':'model_limit'}.get(rc,'no_expected_entry')
                else:
                    sim.reset(actual)
                    rc,_=model_run(sim,steps=4_000_000)
                    diffs=lambda lo,hi:sum(a!=b for a,b in zip(actual[lo:hi],desired[lo:hi]))
                    discrepancies.append(dict(reset=diffs(0,4),application_body=diffs(4,ENTRY-8),validity=diffs(ENTRY-8,ENTRY-4),
                        startup=diffs(ENTRY-4,ENTRY),new_loader_changes=actual[ENTRY:]!=damaged[ENTRY:],
                        cold_reset_outcome={'6181':'entry_2_71','6144':'entry_2_02','model_limit':'model_limit'}.get(rc,'no_expected_entry')))
                    outcome='commit_different_memory' 
            else:
                outcome='no_final_success'
        outcomes.append([launch,hello,outcome])
    counts=Counter(tuple(r) for r in outcomes)
    return dict(case="2.02 to 2.71, original lineage", erased_rows=len(outcomes),
        unexpected_commit_details=discrepancies,
        groups=[dict(no_host=key[0],hello=key[1],transfer=key[2],count=count) for key,count in sorted(counts.items())])

def main():
    results={}
    with TemporaryDirectory() as t:
        lib=Path(t)/'cpu.so'
        subprocess.run(['cc','-std=c99','-O3','-fPIC','-shared','tools/omf_fast.c','-o',str(lib)],check=True)
        sim=Interpreter(lib)
        for b in ('v1','study'):
            with variant(b,t):
                results[b]=experiment(sim,b)
    print(json.dumps(results,indent=2))

if __name__=='__main__':
    main()
