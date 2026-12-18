"""Emulate preserved stock loader using the project's corrected encoder.
Run from the OpenMaxFire checkout with PYTHONPATH=src:. Only RAM is modified.
Checks nominal program memory, not real UART behavior or appliance operation.
"""
from pathlib import Path
from hashlib import sha256
from struct import pack
import json
from tools.pic14_emulator import PIC16F877A,parse_ihex
from tools.omf_images import stock_application, factory_application
from openmaxfire.firmware import build_program_blocks, FirmwareImage

root=Path('reverse-engineering/firmware')
sources={i['image']:i for i in json.loads((root/'image-index.json').read_text())}
def get_file(ver, pickit):
    matches=[i for i,d in sources.items() if d['firmware_version']==ver and ('PICkit' in i)==pickit]
    assert len(matches)==1
    path=root/ver/'extracted'/matches[0]
    assert sha256(path.read_bytes()).hexdigest()==sources[path.name]['sha256']
    return path
def run(base,target,previous):
    lineage=stock_application if base=='2.02' else factory_application
    start=get_file(base,True)
    cpu=PIC16F877A(parse_ihex(start.read_bytes()),fast_forward_delays=False)
    current=lineage(previous)
    cpu.words.update(enumerate(current[4:],4))
    cpu.words.update(enumerate(current[:4],0x1e84))
    old_words=cpu.words.copy()
    old_ee=cpu.eeprom.copy()
    def command(frame,expected):
        offset=len(cpu.tx_bytes)
        cpu.queue_uart(frame)
        cpu.run(20000,until=lambda c: len(c.tx_bytes)-offset >=len(expected))
        actual=cpu.tx_bytes[offset:]
        assert actual==expected and not cpu.rx_queue, (base,target,frame[:5].hex(),actual.hex(),hex(cpu.pc), cpu.flash_writes[-3:])
    command(b'\xea',b'\xeb')
    payload=FirmwareImage.load(get_file(target,False))
    blocks=build_program_blocks(payload)
    for b in blocks:
        command(b.frame,b'\xe7\xe4')
    command(b'\xed',b'\xe4')
    cpu.run(600000,until=lambda c:c.pc in (0x1800,0x1825))
    assert cpu.pc==(0x1825 if target=='2.71' else 0x1800),hex(cpu.pc)
    app=lineage(target)
    desired=old_words.copy()
    desired.update(enumerate(app[4:],4))
    desired.update(enumerate(app[:4],0x1e84))
    different=[hex(i) for i,v in desired.items() if cpu.words[i]!=v]
    assert not different,(target,len(different),different[:10])
    assert cpu.eeprom==old_ee
    assert all(4<=a<0x1e80 or a==0x1e84 for a in cpu.flash_writes)
    return {'base':base, 'from':previous,'to':target,'program_blocks':len(blocks),
            'physical_row_writes':len(cpu.flash_writes),'program_words_matched':len(cpu.words),
            'unchanged_eeprom_bytes':len(cpu.eeprom),'app_entry':f'{cpu.pc:04X}',
            'transfer_bytes_including_acks':sum(len(b.frame)+2 for b in blocks)+4,
            'app_sha256':sha256(pack('<7808H',*app)).hexdigest()}
if __name__=='__main__':
    versions=['2.02','2.06','2.70','2.71']
    print(json.dumps([run(base,versions[i],versions[i-1])
            for base in versions[:2] for i in range(versions.index(base)+1,len(versions))],indent=2))
