"""Full program replays in C, then boot the recovered memory in Python.
The separate EEPROM is provided from the starting PICkit read at reboot.
"""
from lablib import *
from concurrent.futures import ProcessPoolExecutor
from stock_trials import get_file
from tools.pic14_emulator import parse_ihex, execute_request
def test(job):
    build,t=job
    # Alternate between the two authentic sources. Include both a downgrade and
    # an identical-image replay using the factory installation.
    s=[4,0,0,0,4,4,4][t]
    case=CASES[t]
    archived=parse_ihex(get_file(CASES[s][1],True).read_bytes()).words
    eeprom=bytes(archived[x+0x2100]&255 for x in range(256))
    with devices(build,1) as (c,):
        c.reset(lab.expected_flash(lab.application(CASES[s])))
        app=lab.application(case)
        packets=list(wire.transfer(app))
        cut=1+(t*311)%N
        for p in packets[:cut+2]:
            wire.check_reply(int.from_bytes(p[2:4],'little'),c.exchange(p))
        saved=c.snapshot()
        recovery(c,saved,build)
        stream(c,packets,RV[build])
        flashed=c.snapshot()[:]
        assert flashed==lab.expected_flash(app)
        boot(c,case)
        pic=lab.new_cpu(flashed,eeprom)
        version=case[1]
        lab.check_handoff(pic,version,eeprom)
        read=lab.check_application(pic,version)
        reply=execute_request(pic,b'AR02',step_limit=50000)
        stored=reply.response.decode().strip()
        unchanged=bytes(pic.eeprom[i] for i in range(256))==eeprom
        result=dict(build=build,source=label(s),target=label(t),cut_after_rows=cut,exact_recovery=True,application_reads=read,
                  previous_format=eeprom[2],required_format=lab.FORMATS[version],stored_response=stored,read_error=str(reply.error) if reply.error else None,
                  application_test_eeprom_unchanged=unchanged,off_seed_after_entry=version=='2.02')
        print(build,label(t),read,stored,unchanged,flush=True)
        return result
if __name__=='__main__':
    with ProcessPoolExecutor(3) as pool:
        data=list(pool.map(test,[(b,t) for t in range(7) for b in RV]))
    Path(__file__).with_name('handoff-results.json').write_text(json.dumps(data,indent=2)+'\n')
