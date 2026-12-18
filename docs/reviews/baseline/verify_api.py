"""Run against the project root. No ports, controller writes, or vendor executables."""
import csv, hashlib, json, sys, zipfile
from pathlib import Path
from collections import Counter
R = Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve()
sys.path.insert(0,str(R/'src'))
from openmaxfire.profiles import PROFILES
from openmaxfire.session import ControllerSession
from openmaxfire.client import MaxFireClient
from openmaxfire.simulator import SimulatedTransportFactory
from openmaxfire.monitor import MonitorState
from openmaxfire.protocol import parse_response_line
from openmaxfire.configuration import ConfigurationImage
from openmaxfire.services import ReadOnlyCheckoutRunner
from openmaxfire.checkout import CHECKOUT_TESTS,checkout_test

def digest(data): return hashlib.sha256(data).hexdigest()
def inventory():
    for ver in ('5.0.21','5.5.00','5.5.01'):
        d=R/'reverse-engineering/bixcheck'/ver
        spec=json.loads((d/'summary.json').read_text())['version']
        with zipfile.ZipFile(R/'preservation/original/vendor-packages'/spec['archive']) as z:
            exe=z.read(spec['member'])
        assert digest(exe)==spec['sha256']
        with (d/'data-elements.csv').open() as f: rows=list(csv.DictReader(f))
        counts=Counter(r['table'] for r in rows)
        print(ver,len(exe),digest(exe),'data rows',len(rows),'adjustments',counts['adjustments'],'telemetry',counts['telemetry'])

class Capture:
    """Demand the exact observed read sequence. Feed only its saved responses back."""
    def __init__(self,path):
        self.items=[]
        self.received=bytearray()
        for line in path.open():
            e=json.loads(line)
            if e['event']!='traffic': continue
            buf=bytes.fromhex(e['data_hex'])
            if e['direction']=='tx':
                assert buf[:2] in (b'CR',b'AR') and len(buf)==4
                self.items.append((buf,bytearray()))
            else:
                assert e['direction']=='rx'
                self.items[-1][1].extend(buf)
        self.index=0
    def write(self,payload):
        request,rx=self.items[self.index]
        assert payload==request and not self.received, (payload,request)
        self.received.extend(rx)
        self.index+=1
    def read(self,size=1):
        chunk=bytes(self.received[:size])
        del self.received[:size]
        return chunk
    def close(self):
        assert self.index==len(self.items) and not self.received

def captures():
    d=R/'research/live'
    a=d/'2026-08-30-fw202-compatibility'
    b=d/'2026-09-09-isolated-cable'
    for raw,saved in [(a/'captures/baseline-backup-traffic.jsonl',a/'fw202-format04-baseline-backup.json')]+[(b/(s+'-traffic.jsonl'),b/(s+'.json')) for s in ['eeprom-01','eeprom-02']]:
        capture=Capture(raw)
        with ControllerSession.from_client(MaxFireClient(capture),port='offline',baudrate=9600) as session:
            config=session.read_configuration_image()
            assert config.checksum_valid and config.data_format==session.identity.data_format
            assert config==ConfigurationImage.from_backup_document(json.loads(saved.read_text()))
            print(raw.name,session.profile.key,capture.index,'reads, verified backup',digest(config.raw))
    for path in [a/'captures/cold-off-baseline-traffic.jsonl',b/'initial-monitor-traffic.jsonl']:
        capture=Capture(path)
        client=MaxFireClient(capture)
        monitor=MonitorState()
        assert len(capture.items)%15==0
        for _ in range(len(capture.items)//15):
            for register in range(15):
                client.query_register(register,on_frame=monitor.observe)
        client.close()
        print(path.name,monitor.typed_snapshot().profile_key,capture.index,'matched responses, telemetry frames',monitor.telemetry_frame_count)

def simulations():
    for p in PROFILES:
        factory=SimulatedTransportFactory(p.key)
        with ControllerSession.connect('SIM0',transport_factory=factory,request_delay=0) as s:
            assert s.profile==p
            snap=s.poll_snapshot()
            assert snap.profile_key==p.key
            runner=ReadOnlyCheckoutRunner(s)
            results=runner.run_tests(range(1,46))
            report=runner.report(results)
            print(p.key,'simulation, baud',s.connection.baudrate,'opens',len(factory.transports),
                  'outcomes',dict(Counter(t.outcome.value for t in results)),
                  'report complete',report.complete,'passed',report.passed)
    print('Catalog', dict(Counter(t.kind.value for t in CHECKOUT_TESTS)))
    print('Plate off tests',[(r2,r3,checkout_test(16).evaluate({('C',2):r2,('C',3):r3}).value) for r2 in [0,1] for r3 in [0,2]])
    print('Exhaust off tests',[(x,checkout_test(40).evaluate({('C',5):x}).value) for x in [0,1,3,4]])
    print('Convection plan values',[(p.key,[checkout_test(n).command_for(p)[1] for n in range(20,24)]) for p in PROFILES])

def edge_cases():
    m=MonitorState()
    m.observe(parse_response_line('CR0807'))
    print('Snapshot with only format 07', m.typed_snapshot().firmware_version,m.typed_snapshot().profile_key)
    m.observe(parse_response_line('CR0C70'))
    print('Snapshot with format 07 and minor 70 only',m.typed_snapshot().firmware_version)
    for msg in ['CR0000','CR0B02','CR0D00','CR0E02']: m.observe(parse_response_line(msg))
    print('Complete 2.70 identity',m.typed_snapshot().firmware_version)
    # A read timeout applies to individual silent reads. Stream 512 unrelated
    # lines and then a response. No actual timeouts or device IO are used.
    class Stream:
        def __init__(self): self.buf=bytearray(b'T0900\n'*512+b'CR0805\n')
        def read(self,n):
            b=bytes(self.buf[:n])
            del self.buf[:n]
            return b
        def write(self,request): assert request==b'CR08'
    frames=[]
    print('Unrelated frames before default query returns',end=' ')
    MaxFireClient(Stream()).query_register(8,on_frame=frames.append)
    print(len(frames)-1)
    try: MaxFireClient(Stream()).query_register(8,max_frames=30)
    except TimeoutError: print('Explicit frame limit stops the same stream')
    # Single losing line after a transport timeout, followed by a delayed
    # response to a previous read of the same address.
    class Delayed:
        def __init__(self): self.n=0
        def write(self,data):
            assert data==b'CR08'
            self.n+=1
            self.buf=bytearray(b'' if self.n==1 else b'CR0805\nCR0807\n')
        def read(self,n):
            b=bytes(self.buf[:n])
            del self.buf[:n]
            return b
    late=Delayed()
    client=MaxFireClient(late)
    try: client.query_register(8)
    except TimeoutError: pass
    print('Synthetic late same-address reply after timeout', client.query_register(8).value,'still queued',bytes(late.buf))

if __name__=='__main__':
    inventory()
    captures()
    simulations()
    edge_cases()
