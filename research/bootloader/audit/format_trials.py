"""Do the new loader and stock application agree on data format after cold boot?
No EEPROM intervention. In-memory tests with preserved pre-calibration settings.
"""
from pathlib import Path
import json
from hashlib import sha256
from concurrent.futures import ProcessPoolExecutor
from tools import verify_omf_loader as lab
from tools.pic14_emulator import parse_ihex,execute_request

def trial(item):
    ref=item['output']
    data=Path(ref['path']).read_bytes()
    assert sha256(data).hexdigest()==ref['sha256']
    base=item['base']['firmware_version']
    version=ref['firmware_version']
    app=lab.application(('5215' if base=='2.02' else 'factory',version))
    words=parse_ihex(data).words
    assert tuple(words[i+0x1e84 if i<4 else i] for i in range(len(app)))==app
    original=bytes(words[0x2100+a]&255 for a in range(256))
    cpu=lab.new_cpu(lab.expected_flash(app),original)
    lab.check_handoff(cpu,version,original)
    identity=lab.check_application(cpu,version)
    resp=execute_request(cpu,b'AR02',step_limit=50000)
    assert not resp.error and bytes(cpu.eeprom[i] for i in range(256))==original
    return dict(base=base, target=version, version_reply=identity[-1], expected_format=identity[1],
        stored_format=resp.response.decode().strip(),eeprom_changed=False)
if __name__=='__main__':
    entries=json.loads(Path('reverse-engineering/firmware/derived-pickit/manifest.json').read_bytes())['images']
    with ProcessPoolExecutor(2) as pool:
        print(json.dumps(list(pool.map(trial,entries)),indent=2))
