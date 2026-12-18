"""Discrete write fault injection and instruction-boundary checks, no hardware."""
from lablib import *
from collections import Counter
from struct import pack

def instrument():
    c=Path('tools/omf_fast.c').read_text()
    assert c.count('memcpy(flash + cpu.row_base, cpu.row, sizeof cpu.row);')==1
    c=c.replace("static uint16_t flash[WORDS];","""
static uint16_t flash[WORDS];
static int inject_at=-1,inject_mode=0,slot=0;
static int transition_at[3],transition_row[3],observed_steps,first_reply=-1;
API void inject(int k,int m,int i){ inject_at=k; inject_mode=m; slot=i; }
API void watch(void){ observed_steps=0; first_reply=-1; memset(transition_at,0,sizeof transition_at);}
API int changed(int k){return transition_at[k];}
API int changed_row(int k){return transition_row[k];}
API int instruction_count(void){return observed_steps;}
API int reply_starts(void){return first_reply;}
""")
    c=c.replace('memcpy(flash + cpu.row_base, cpu.row, sizeof cpu.row);', '''
                if (!transition_at[0] || !transition_at[1] || !transition_at[2]) {
                    int i=transition_at[0]? (transition_at[1]?2:1):0;
                    transition_at[i]=observed_steps;
                    transition_row[i]=cpu.row_base;
                }
                if((int)cpu.rows+1==inject_at){
                    if(inject_mode==1)cpu.row[slot]^=0x100;
                    if(inject_mode==2)memcpy(cpu.row,flash+cpu.row_base,sizeof cpu.row);
                    if(inject_mode==3)for(int j=slot;j<4;j++)cpu.row[j]=0x3fff;
                }
                memcpy(flash + cpu.row_base, cpu.row, sizeof cpu.row);''')
    c=c.replace('int error = step(flash[at] & 0x3fff, tx, tx_limit);','''observed_steps++;
        int error = step(flash[at] & 0x3fff, tx, tx_limit);
        if (cpu.sent && first_reply<0) first_reply=observed_steps;''')
    return c

EMPTY=bytes.fromhex('b118ffff')
def run(build):
    with devices(build,2,instrument()) as (cpu,probe):
        src=CASES[0]; target=CASES[3]
        begin=Words(*lab.expected_flash(lab.application(src)))
        desired=Words(*lab.expected_flash(lab.application(target)))
        packets=list(wire.transfer(lab.application(target)))
        def flashprefix(index):
            cpu.reset(begin)
            code,tx=cpu.run(b''.join(packets[:index]),4*index)
            assert code==1 and not cpu.lib.get_rx_pending()
            assert tx[:4]==VALID
            for i in range(index):
                wire.check_reply(int.from_bytes(packets[i][2:4],'little'),tx[i*4:i*4+4])
        out=[]
        # Count every instruction from first RX until final byte, record every change
        # to durable memory. Reset at each distinct durable state in each phase.
        for name,index in [('first',2),('middle',2+N//2),('last',N+1),('commit',N+2)]:
            flashprefix(index)
            before=cpu.snapshot()
            cpu.lib.watch()
            wire.check_reply(int.from_bytes(packets[index][2:4],'little'),cpu.exchange(packets[index]))
            count=cpu.lib.instruction_count()
            first=cpu.lib.reply_starts()
            writes=[(cpu.lib.changed(i),cpu.lib.changed_row(i)) for i in range(3) if cpu.lib.changed(i)]
            assert [a for _,a in writes]=={'first':[A,A+4],'middle':[4*(N//2)],'last':[A-4],'commit':[A]}[name]
            assert first>max(i for i,_ in writes) and first<count
            state=Words.from_buffer_copy(before)
            def outcome(words):
                if bytes(words) in (bytes(begin),bytes(desired)):
                    probe.reset(words)
                    which=src if bytes(words)==bytes(begin) else target
                    boot(probe,which)
                    return 'old' if which==src else 'target'
                recovery(probe,words,build)
                return 'recovery'
            trace=[{'after_instruction':0,'reset_result':outcome(state)}]
            for i,a in writes:
                if a==A and name=='first':state[A:A+4]=[0]*4
                else:state[a:a+4]=desired[a:a+4]
                trace.append({'after_instruction':i,'program_row':a,'reset_result':outcome(state)})
            assert bytes(state)==bytes(cpu.snapshot())
            # Verify the post-write pre-ack snapshot directly by rerunning up to the change.
            for entry in trace[1:]:
                flashprefix(index)
                assert cpu.run(packets[index],4,entry['after_instruction'])==(0,b'')
                assert outcome(cpu.snapshot())==entry['reset_result']
            out.append(dict(phase=name,instructions=count,first_reply=first,reset_trace=trace))
        # Drop final programming reply entirely and then reconnect by cold reset.
        flashprefix(N+2)
        code,reply=cpu.run(packets[-1],4)
        assert code==1 and reply==bytes.fromhex('b143ffff')
        assert bytes(cpu.snapshot())==bytes(desired)
        cpu.reset(cpu.snapshot())
        assert cpu.exchange(HELLO)==VALID
        boot(cpu,target)
        # Jam a readback bit at each offset, drop the write, or leave an erased suffix.
        faults=[]
        for phase,k,a in [('invalidate',1,A),('startup',2,A+4),('first_body',3,4),('mid_body',N//2+2,4*(N//2)),
              ('last_body',N+1,A-4),('commit',N+2,A)]:
            pindex=max(k,2)
            for inject_mode,slot in [(1,i) for i in range(4)]+[(2,0)]+[(3,i) for i in range(4)]:
                cpu.lib.inject(k,inject_mode,slot)
                flashprefix(pindex)
                pre=cpu.snapshot()
                response=cpu.exchange(packets[pindex])
                state=cpu.snapshot()
                actual_equal=(state[a:a+4]==([0]*4 if phase=='invalidate' else desired[a:a+4]))
                if actual_equal:
                    assert inject_mode!=1
                    wire.check_reply(int.from_bytes(packets[pindex][2:4],'little'),response)
                    status='already matched'
                else:
                    assert response==EMPTY and cpu.lib.get_rows_written()==k
                    assert cpu.exchange(packets[pindex])==bytes.fromhex('b115ffff')
                    assert bytes(cpu.snapshot())==bytes(state)
                    status='detected and disarmed'
                assert state[:4]==begin[:4] and state[A+8:]==begin[A+8:]
                cpu.lib.inject(-1,0,0)
                after=outcome(state)
                probe.reset(state)
                if after=='recovery':resend(probe,desired,packets,build,target)
                else:
                    stream(probe,packets,VALID)
                    assert bytes(probe.snapshot())==bytes(desired)
                    boot(probe,target)
                    probe.reset(probe.snapshot())
                    boot(probe,target)
                faults.append(dict(phase=phase,model=['','one changed bit','write lost','erased suffix'][inject_mode],
                    offset=slot,result=status,reboot=after,replay_ok=True))
        # Repeat a *persistent* fault in a target application row across four resets.
        cpu.lib.inject(3,1,0)
        cpu.reset(begin)
        for trial in range(4):
            assert cpu.exchange(packets[0])==(VALID if not trial else RV[build])
            for i in (1,2):wire.check_reply(int.from_bytes(packets[i][2:4],'little'),cpu.exchange(packets[i]))
            reply=cpu.exchange(packets[3])
            assert reply==EMPTY,(trial,reply.hex(),cpu.lib.get_rows_written(),cpu.snapshot()[4],desired[4])
            state=cpu.snapshot()
            recovery(cpu,state,build)
            assert state[4]!=desired[4] and state[:4]==begin[:4] and state[A+8:]==begin[A+8:]
        cpu.lib.inject(-1,0,0)
        resend(cpu,desired,packets,build,target)
        return dict(build=build,source=label(0),target=label(3),instruction_probes=out,lost_final_reply='target after reset',
            injection_outcomes=dict(Counter(f['result'] for f in faults)),cold_reset_outcomes=dict(Counter(f['reboot'] for f in faults)),
            transient=faults,persistent=dict(repeated_failures=4,recovery_answered_after_each=True,full_replay_after_fault_removed=True))
if __name__=='__main__':
    data=[]
    for b in RV:
        r=run(b)
        print(b,r['injection_outcomes'],r['cold_reset_outcomes'],r['persistent'],flush=True)
        data.append(r)
    Path(__file__).with_name('write-results.json').write_text(json.dumps(data,indent=2)+'\n')
