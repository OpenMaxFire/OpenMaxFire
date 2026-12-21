"""Check independent recurrences and build the 2.06 field and callsite reports.
Run after trace206.py, from the source tree, with PYTHONPATH=src:tests:.
"""
import csv, json, sys
from hashlib import sha256
from pathlib import Path
from trace206 import OUT, SCHEMA, CASES, IMAGE, CPU, replay, details
if not __debug__:raise RuntimeError('Do not disable assertions')

def fp(n, x):
    """0416..0450. Integer model of the PIC rounded halving steps."""
    remainder=0
    partial=0
    for i in range(7,-1,-1):
        mask=1<<i
        if x&mask:
            partial = (partial+n)&65535
        if n&1:
            remainder=(remainder+2*mask)&255
        n>>=1
        if remainder>128:
            n+=1
            remainder-=128
    return partial

def percentage(n,x):
    shifts=0
    while n>2047:
        n>>=1
        shifts+=1
    n=fp(n,x)
    while n>1597:
        n>>=1
        shifts+=1
    return (fp(n,164)<<shifts)&65535

def inverse(n,x):
    return min(65535,n*100//max(1,x))

def convection(low,high,t=123):
    low=min(130,low)
    high=max(high,low+40)
    return 25 if t<=low else 100 if t>=high else 25+75*(t-low)//(high-low)

def model(field,x):
    _,kind,lvl,delta=details(field)
    if kind=='fan':return percentage(24*(60+15*lvl),x)
    if kind=='feed':return inverse((7200,5760,4800,4114,3600,3200,2880,2618)[lvl],x)
    if kind=='ash_increment':return x
    if kind=='startup_fan':return percentage(2400,x)
    if kind=='startup_feed':return inverse(1440,x)
    if kind=='startup_time_percent':return percentage(720,100)
    if kind=='igniter_time_percent':return percentage(720,x)
    if kind=='ash_dump_fan':return percentage(24*135,x)
    if kind=='ash_dump_feed':return inverse(3600,x)
    if kind=='ash_dump_time_percent':return fp(1200,fp(min(x,100),164))
    if kind=='ash_dump_target_percent':return min(100,x)*160
    if kind=='ash_dump_heat_level':return x-1 if 1<=x<=8 else 3
    if kind=='convection_tc_25_percent':return convection(x,170)
    if kind=='convection_tc_100_percent':return convection(90,x)
    if kind=='thermostat_heat_level':return 0
    raise ValueError(field)

if __name__=='__main__' and '--probe' in sys.argv:
    for f in SCHEMA:
        if f.address>0x69:continue
        errors=[]
        for x in [0,1,2,4,8,20,50,75,100,123,127,192,200,250,255]:
            a=replay(f,x)[0]
            b=model(f,x)
            if a!=b:errors.append((x,a,b))
        if errors:print(f.name,errors[:6])
    raise SystemExit()
from collections import deque
from itertools import pairwise
CPU.recent=deque(maxlen=5000)
edges=set()
def track(cpu):
    assert len(cpu.recent)==cpu.steps
    edges.update((x.pc,y.pc) for x,y in pairwise(cpu.recent) if (x.word&0x3000)==0x2000)

def selectors():
    # Page bits are *not* encoded in CALL. These low-11 matches are
    # candidate sites. Each is checked for execution inside our paths.
    paths={
       0x03ff: (0x0458,0x0b3c,0x1441), 0x0451: (0x04be,0x154b,0x1a55),
       0x04a6: (0x05ae,0x14d2,0x1cff), 0x0798: (0x07c2,0x1d36,0x1d9e,0x1dfd),
       0x1417: (0x14b6,0x1597), 0x14ae: (0x1a1c,0x1bed,0x1cde,0x1d79),
       0x15f7: (0x1c39,0x1c43,0x1ced)
    }
    records=[]
    for target,expected in paths.items():
        calls=sorted(i for i,w in CPU.words.items() if i<0x1e80 and w==(0x2000 | (target&0x7ff)))
        assert list(expected)==calls, (target,calls)
        for pc in calls:
            assert (pc,target) in edges, (pc,target)
            records.append(dict(instruction="CALL",at=f"{pc:04X}",target=f"{target:04X}",observed="yes"))
    assert (0x1885,0xc41) in edges
    records.append(dict(instruction="GOTO",at="1885",target="0C41",observed="yes"))
    rd=[i for i,w in sorted(CPU.words.items()) if i<0x1e80 and w==0x140c]
    assert rd==[0x040c,0x070c,0x072c,0x073c,0x074c,0x07a9,0x0c54,0x0c62,0x123e,0x125d,0x160a]
    return records

def rows():
    x=json.loads((OUT/'response.json').read_text())
    # BixCheck 5.0.21 uses one adjustment per address in this release.
    with Path("reverse-engineering/bixcheck/5.0.21/data-elements.csv").open(newline='',encoding='utf-8-sig') as stream:
        editor={int(r['address']):r for r in csv.DictReader(stream) if r["table"]=="adjustments"}
    assert len(editor)==71 and set(editor)=={f.address for f in SCHEMA}
    for f in sorted(SCHEMA,key=lambda field:field.address):
        fuel,kind,level,delta=details(f)
        entry,stop,dest,size,pc,role=CASES[kind]
        expected=[model(f,i) for i in range(256)]
        actual=x[f.name]['outputs']
        assert expected==actual, (f.name,[(i,a,b) for i,(a,b) in enumerate(zip(actual,expected)) if a!=b][:8])
        count=len(set(actual))
        condition={
         'fan':f'RAM 4C low bits = {level}. ROM {60+15*level} × 24.',
         'feed':f'RAM 4C low bits = {level}. ROM {(7200,5760,4800,4114,3600,3200,2880,2618)[level]}.' + (' Also 156B selects this address when RAM 4F & 43h = 43h.' if level==1 else ''),
         'ash_increment':f'RAM 4C low bits = {level}. Initial accumulation 0.',
         'startup_fan':'Startup selector 7D = 0, ROM 100 × 24.',
         'startup_feed':'Startup selector 7E = 0, ROM 1440.',
         'igniter_time_percent':'RAM 2D.2 set. Base 720 counts.',
         'startup_time_percent':'Startup branch with RAM 2D.2 set uses the adjacent igniter field at 100.',
         'ash_dump_fan':'Ash heat override 6, ROM 135 × 24.',
         'ash_dump_feed':'Ash selector 7E = 0, ROM 3600.',
         'ash_dump_time_percent':'Ash interval with 1200 base counts.',
         'ash_dump_target_percent':'Threshold helper, caller 0BA9.',
         'ash_dump_heat_level':'RAM 50.1 override on, low three bits of RAM 4C set to 3.',
         'thermostat_heat_level':'RAM 4C.3 set, 50.1 clear. Forces zero internally (heat level 1).',
         'convection_tc_25_percent':'RAM 57 = 123, upper raw = 170, RAM 51.3 clear.',
         'convection_tc_100_percent':'RAM 57 = 123, lower raw = 90, RAM 51.3 clear.'
        }[kind]
        _,reads,cpu = replay(f,100)
        track(cpu)
        addresses=sorted({a for _,a,_ in reads})
        observed=', '.join(f'A{a:02X}' for a in addresses) or 'no settings'
        description=(f'2.06 PIC from {entry:04X} (stop before {stop:04X}) reads {observed}. '
                     f'{count} distinct result(s) in 256 trials. '+
                     ('Arithmetic cross-check passed.' if pc else 'No target read in this path. Other paths not excluded.'))
        yield dict(version='2.06',field=f.name,address=f'A{f.address:02X}',read_pc=f'{pc:04X}' if pc else '',
              role=role,condition=f'Fuel {fuel[-1].upper()}, RAM 51.2 = {int(not delta)}, A0.0 valid. '+condition,
              evidence=description,observed='yes' if pc else 'no',entry_pc=f'{entry:04X}',stop_pc=f'{stop:04X}',
              result_register=f'RAM {dest:02X}' + (f'–{dest+1:02X}' if size==2 else ''),
              raw_0=actual[0],raw_1=actual[1],raw_50=actual[50],raw_100=actual[100],raw_255=actual[255],
              invalid_fallback=x[f.name]['fallback'],distinct_outputs=count,bixcheck_5021_index=editor[f.address]['index'],
              bixcheck_label=editor[f.address]['label'])

def write_csv(filename,records):
    with (OUT/filename).open('w',newline='',encoding='utf-8') as stream:
        wr=csv.DictWriter(stream, fieldnames=list(records[0]),lineterminator='\n')
        wr.writeheader()
        wr.writerows(records)
def extras():
    by_address={f.address:f for f in SCHEMA}
    cases=[]
    valid_reads=set()
    raw=(0,1,4,8,50,100,127,255)
    def case(a,entry,stop,read,reg,kind,calc,desc,values=raw,ram=None):
        results=[]
        for x in values:
            result,reads,cpu=replay(by_address[a],x,ram=ram,alternate=(entry,stop,*reg))
            track(cpu)
            assert tuple(address for _,address,_ in reads)==read,(a,x,read,reads)
            assert result==calc(x),(hex(entry),a,x,calc(x),result)
            results.append(result)
            valid_reads.update(read)
        cases.append(dict(field=by_address[a].name,altered=f'A{a:02X}',branch=desc,entry=f'{entry:04X}',stop_before=f'{stop:04X}',
                           read=' '.join(f'A{addr:02X}' for addr in read) or 'none',expected=kind,raw_probes=len(values),
                           distinct_outputs=len(set(results)),observed_min=min(results),observed_max=max(results)))
    word=(0x78,2)
    for off in (0,0x30):
        case(off+0x68,0x1884,0x0cef,(off+0x68,off+0x69),(0x29,1),'convection dispatch',
             lambda x:convection(x,170),'normal control dispatcher')
        for selector in (0,1):
            case(off+0x58,0x14c5,0x14d3,(off+0x58,),word,'fan scaling',
                 lambda x:percentage((100,112)[selector]*24,x),f'7D = {selector}',ram={0x7D:selector})
        for selector,start in enumerate((1440,2880,3840,4320)):
            case(off+0x59,0x19fd,0x14b7,(off+0x59,),word,'inverse',lambda x:inverse(start,x),
                 f'7E = {selector}',ram={0x7E:selector})
            case(off+0x59,0x156b,0x1598,(off+0x59,),word,'inverse',lambda x:inverse(start,x),
                 f'4F = 41h, 7E = {selector}',ram={0x7E:selector,0x4F:0x41})
        case(off+0x49,0x156b,0x1598,(off+0x49,),word,'inverse',lambda x:inverse(7200,x),'4F = 43h',ram={0x4F:0x43})
        for selector,start in enumerate((3600,3200,3600)):
            case(off+0x61,0x1d5a,0x14b7,(off+0x61,),word,'inverse',lambda x:inverse(start,x),
                 f'7E = {selector}',ram={0x7E:selector})
        for selector,start in enumerate((360,720)):
            case(off+0x62,0x1d15,0x1d45,(off+0x62,),word,'ash time',lambda x:fp(start,fp(min(100,x),164)),
                 f'7E = {selector}',ram={0x7E:selector})
        case(off+0x62,0x1df7,0x1e0c,(off+0x62,),word,'ash time',lambda x:fp(1320,fp(min(100,x),164)),'ash time 1320')
        case(off+0x64,0x0ba8,0x0baa,(off+0x64,),word,'threshold',lambda x:160*min(100,x),'after ash addition')
        for i in range(8):
            case(off+0x63,0x1c2e,0x1c4b,(off+0x63,off+0x63),(0x7c,1),'indexed fallback',
                 lambda x:i if not x else x-1 if 1<=x<=8 else 3,f'4C = {0x50+i:02X}h, override',ram={0x4c:0x50+i})
        for bit in [0,4]:
            rr={0x2d:bit}
            t=720+(540 if bit==0 else 0)
            case(off+0x5a,0x1a3b,0x1a56,(off+0x5b,),word,'unchanged',
                 lambda x:percentage(t,100),f'2D = {bit}',ram=rr)
            case(off+0x5b,0x1a3b,0x1a56,(off+0x5b,),word,'time scaling',
                 lambda x:percentage(t,x),f'2D = {bit}',ram=rr)
            for thermal in (0,9,10,200):
                r={0x59:thermal,0x2d:bit}
                base=2880+max(0,10-thermal)*45+(540 if bit==0 else 0)
                case(off+0x5a,0x150b,0x155d,(off+0x5b,),word,'unchanged',lambda x:percentage(base,100),
                     f'2D = {bit}, RAM 59 = {thermal}',ram=r)
                case(off+0x5b,0x150b,0x155d,(off+0x5b,),word,'time scaling',lambda x:percentage(base,x),
                     f'2D = {bit}, RAM 59 = {thermal}',ram=r)
        for mode in (0x40,0x20):
            for temp in (0,19,20,90,91,123,169,170,255):
                r={0x4c:mode+3,0x57:temp}
                case(off+0x68,0x0c41,0x0cef,(off+0x68,off+0x69),(0x29,1),'convection limits',
                     lambda x:(0 if mode==0x20 else 37) if temp<20 else convection(x,170,temp),
                     f'4C = {mode+3:02X}h, RAM 57 = {temp}',ram=r)
        for v in (0,100,65530):
            case(off+0x53,0x0b90,0x0ba8,(off+0x53,),(0x39,2),'accumulator wrap',
                 lambda x:(v+x)&65535,f'initial {v}',ram={0x39:v&255,0x3a:v>>8})
    for flag in (0,8):
        for override in (0,2):
            case(0x9a,0x1c2e,0x1c4b,(0x93,0x93) if override else (),(0x7c,1),'thermostat',
                 lambda x:5 if override else 0 if flag else 7,f'4C.3 = {bool(flag)}, 50.1 = {bool(override)}',
                 values=range(256),ram={0x4c:0x43|flag,0x50:override})
    assert not valid_reads.intersection({0x5a,0x8a,0x9a})
    return cases

if __name__=='__main__':
    fields=list(rows())
    assert len(fields)==71 and sum(r['observed']=='yes' for r in fields)==68
    write_csv('fields.csv',fields)
    tests=extras()
    write_csv('branches.csv',tests)
    write_csv('selectors.csv',selectors())
    report=dict(firmware='2.06',source_sha256=sha256(IMAGE).hexdigest(),
                fields=len(fields),observed=68,unique_raw_trials=len(fields)*256,invalid_config_controls=len(fields),
                branch_groups=len(tests),branch_probes=sum(t['raw_probes'] for t in tests),
                stimulus_addresses_unread=[f['address'] for f in fields if f['observed']=='no'])
    print(json.dumps(report,indent=2))
    (OUT/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
