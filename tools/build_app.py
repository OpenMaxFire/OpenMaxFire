"""Bundle a built OpenMaxFire wheel and installed pyserial 3.5 as an offline Python application."""

from __future__ import annotations

import argparse
from email.parser import BytesParser
from importlib.metadata import distribution
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
START = """import sys

if sys.version_info < (3, 11):
    sys.exit('OpenMaxFire requires Python 3.11 or newer.')
from openmaxfire.app.cli import main
raise SystemExit(main(sys.argv[1:] or ['gui']))
"""
DESKTOP = '''#!/usr/bin/env python3
"""Start the native app from the extracted OpenMaxFire folder."""

from pathlib import Path
import runpy
import sys

# Double-clicking a .pyw on Windows runs without a console. Keep any
# startup error visible even when Tk itself is missing or fails to open.
windowed = sys.platform == "win32" and sys.stderr is None
if windowed:
    from io import StringIO
    sys.stderr = StringIO()

try:
    bundle = Path(__file__).resolve().with_name("OpenMaxFire.pyz")
    if not bundle.is_file():
        sys.exit("Extract the whole ZIP and keep OpenMaxFire.pyz beside the desktop launcher.")
    sys.argv.append("desktop")
    runpy.run_path(str(bundle), run_name="__main__")
except (Exception, SystemExit) as exc:
    if not windowed or (isinstance(exc, SystemExit) and not exc.code):
        raise
    from ctypes import windll
    message = sys.stderr.getvalue().strip() or str(exc)
    windll.user32.MessageBoxW(None, message, "OpenMaxFire Desktop", 16)
    sys.exit(1)
'''
WINDOWS = r"""@echo off
setlocal
where py >nul 2>nul
if errorlevel 1 goto python
py -3 "%~dp0{launcher}" %*
goto done
:python
python "%~dp0{launcher}" %*
:done
set "result=%errorlevel%"
if not "%result%"=="0" if "%~1"=="" pause
exit /b %result%
"""
UNIX = """#!/bin/sh
exec python3 "$(dirname "$0")/{launcher}" "$@"
"""
HELP = """OpenMaxFire {version}    |    Bixby MaxFire 110 and 115

Extract the whole ZIP into a new folder. Use Python 3.11 or newer.
pySerial is included. Startup leaves hardware discovery off.

Build an image offline
    python3 OpenMaxFire.pyz image desktop
    python3 OpenMaxFire.pyz image --help
    Or open the browser and choose Image builder. See IMAGE-CLI.md.
    Open a full backup, preview, export to a new file, then compare a
    separate readback. Do not program a fixture or partial bootloader HEX.

Optional PICkit support
    Integrated PICkit 3 operations need Microchip MPLAB X IPE 6.20 with
    PIC16 device support. File actions, simulation and J3 work without it.
    To save a custom location from the terminal, replace this Debian path
    with your installation folder or launcher file.
    python3 OpenMaxFire.pyz service setup-pickit --directory-path "/opt/microchip/mplabx/v6.20"

Open the desktop app
    Windows          Double-click OpenMaxFire Desktop.pyw
    macOS            Open OpenMaxFire Desktop.command
    Linux            Run python3 OpenMaxFire.pyz desktop in this folder

Use Connection for explicit serial access. Opening a port can toggle
control lines. Read SERVICE.md first. Use an isolated low-voltage fixture
with no mains or loads. Disconnect all power and USB before rewiring.
To practice offline without opening any port, use
    python3 OpenMaxFire.pyz --simulate desktop
    python3 OpenMaxFire.pyz --profile 2.02 gui

The desktop uses Tk 8.6 or newer. To check it, run python3 -m tkinter.
On Windows, use py instead of python3. OpenMaxFire Desktop.cmd shows
startup errors in a console. If Python lacks Tk, you can use the browser.

Open the browser dashboard
    Windows          Double-click OpenMaxFire.cmd or run py OpenMaxFire.pyz
    macOS / Linux    Run python3 OpenMaxFire.pyz from this folder

Your browser opens a local dashboard. Keep the terminal open. If a tab
doesn't appear, copy the private link printed in the terminal into a current
browser on the same computer. Keep that link private. Ctrl+C ends the session.

In simulation, tap 1–8 to change the heat. Try the thermostat and fuel switch
under Stove status. For a real recorded session, choose Replay and
open MaxFire-2.06-cooldown.jsonl. This copy omits host and adapter identifiers.
The archived traffic events are unchanged. The active controller stays separate.

Command line
    python3 OpenMaxFire.pyz --help
    python3 OpenMaxFire.pyz --simulate status
    python3 OpenMaxFire.pyz --profile 2.71 diagnostics
    python3 OpenMaxFire.pyz --simulate check-patch
    python3 OpenMaxFire.pyz --simulate watch --count 5 -o readings.csv
    python3 OpenMaxFire.pyz shell

On Windows, use py in place of python3. Start the shell to keep a session
between commands. Type help for a list or help checkout for details.

Try these lines inside the shell
    simulator 2.06
    overview
    heat 6
    stop
    start
    status --brief
    checkout simulate --apply
    backup -o baseline.json
    edit fuel_a.fan.level_1=71 --apply
    restore baseline.json --apply
    exit

Check firmware patch in Diagnostics or run check-patch to read the application
marker. It cannot identify the bootloader or start an update. Simulated
profiles have no marker by default.

The optional simulator uses 2.06. Other profiles are 2.02, 2.70 and 2.71.
Availability varies by firmware. For example, 2.02 has no paired QuickCal.
Sensor motion and simulated passes are illustrative. Ordinary monitoring
is read-only. Opening a port may reset attached equipment.

Service preview for isolated bench controllers
    Read SERVICE.md first. The "Choose IPECMD" button in the desktop
    Service dialog changes the launcher for this session only.
    Choose firmware only, bootloader only, a combined image or restore.
    Only J5 changes loaders or restores a full backup. Take a fresh full
    backup for J5, stock J3 or OMF-BL v1.0. Only a fixture qualified for
    both cables permits joint attachment. Stop J3 traffic for PICkit
    operations. The PICkit can hold the PIC in reset. Confirm it is idle
    and reset is released before using J3. Leave PICkit power off on boards.
    With OMF-BL v1.1, back up firmware and bootloader directly through J3.
    For format conversion save settings from the running application first.
    Service logs go in the workspace under logs and backups.
    Patch v1 software entry is simulated. No physical format 07 calibration
    is on file. A verified transfer cannot establish safe stove operation.
    Programming is experimental. Read validation-20261218.md for bench results.
    Read SERVICE.md before considering hardware. The bundled catalog contains
    application and loader program words. It has no bench EEPROM backups.
    Bixby firmware belongs to its respective owners.

Modify your stove at your own risk. To the extent permitted by law,
OpenMaxFire is not responsible or liable for stove damage, malfunctions,
a bricked controller, fire, injury or property damage caused by tampering
or modifications.

Some Bixby firmware releases are missing from the archive. To request
support, email contact@openmaxfire.com or open a GitHub issue with your
model and version. Leave out serial numbers and personal details.
https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml

Export before switching sources or quitting. The desktop asks where to
save files. Web downloads use the browser's save location.
Automatic pre-change backups go in .openmaxfire in your
home directory unless you set --directory. Audit files can contain IDs.
The .pyz is a ZIP archive with Python sources and the local user interface.
"""


def add(out, name, data, *, executable=False):
    item = ZipInfo(name)
    item.create_system = 3
    item.external_attr = (0o100755 if executable else 0o100644) << 16
    out.writestr(item, data, compress_type=ZIP_DEFLATED)


def sample():
    path = ROOT / 'research/live/2026-09-09-isolated-cable/initial-monitor-traffic.jsonl'
    header, traffic = path.read_bytes().split(b'\n', maxsplit=1)
    record = json.loads(header)
    record['metadata'].pop('port', None)
    record.pop('platform', None)
    record.pop('python', None)
    return json.dumps(record).encode() + b'\n' + traffic


def build(wheel: Path, output: Path):
    serial = distribution('pyserial')
    if serial.version != '3.5':
        raise ValueError('This portable build uses pyserial 3.5')
    licenses = {
        'LICENSE.txt': (ROOT / 'LICENSE').read_bytes(),
        'LICENSE-pyserial.txt': (ROOT / 'tools/LICENSE-pyserial.txt').read_bytes(),
    }
    binary = BytesIO()
    with ZipFile(wheel) as package, ZipFile(binary, 'w') as app:
        metadata, = [n for n in package.namelist() if n.endswith('.dist-info/METADATA')]
        info = BytesParser().parsebytes(package.read(metadata))
        if info['Name'].lower() != 'openmaxfire':
            raise ValueError('Expected an OpenMaxFire wheel')
        version = info['Version']
        licenses['LICENSE-Inter.txt'] = package.read('openmaxfire/app/static/Inter-OFL.txt')
        add(app, '__main__.py', START)
        for name, notice in licenses.items():
            add(app, name, notice)
        # Only the application entry point is exposed. Skip the legacy service CLI.
        for name in sorted(package.namelist()):
            if name.startswith('openmaxfire/') and name != 'openmaxfire/cli.py':
                add(app, name, package.read(name))
        for path in sorted(serial.files):
            if path.parts[0] == 'serial' and path.suffix == '.py':
                add(app, path.as_posix(), path.read_binary())
    output.mkdir(exist_ok=True, parents=True)
    folder = f'OpenMaxFire-{version}'
    (output / 'OpenMaxFire.pyz').write_bytes(binary.getvalue())
    archive = output / (folder + '.zip')
    with ZipFile(archive, 'w') as out:
        for name, launcher in (('OpenMaxFire Desktop', 'OpenMaxFire Desktop.pyw'),
                               ('OpenMaxFire', 'OpenMaxFire.pyz')):
            windows = WINDOWS.format(launcher=launcher).replace('\n', '\r\n')
            add(out, f'{folder}/{name}.cmd', windows)
            add(out, f'{folder}/{name}.command', UNIX.format(launcher=launcher), executable=True)
        for name, data in {
            'START HERE.txt': HELP.format(version=version), 'OpenMaxFire.pyz': binary.getvalue(),
            'SERVICE.md': (ROOT / 'docs/app/service.md').read_text(encoding='utf-8')
                .replace('(image-cli.md)', '(IMAGE-CLI.md)').replace('(programmer.md)', '(PROGRAMMER.md)')
                .replace('(service-cli.md)', '(SERVICE-CLI.md)').replace('(j3-service.md)', '(J3-SERVICE.md)'),
            'IMAGE-CLI.md': (ROOT / 'docs/app/image-cli.md').read_text(encoding='utf-8')
                .replace('(programmer.md)', '(PROGRAMMER.md)'),
            'J3-SERVICE.md': (ROOT / 'docs/app/j3-service.md').read_text(encoding='utf-8')
                .replace('(service.md', '(SERVICE.md').replace('../../SAFETY.md','SAFETY.md'),
            'SERVICE-CLI.md': (ROOT / 'docs/app/service-cli.md').read_text(encoding='utf-8')
                .replace('(service.md)', '(SERVICE.md)').replace('(programmer.md)', '(PROGRAMMER.md)')
                .replace('(image-cli.md)', '(IMAGE-CLI.md)'),
            'PROGRAMMER.md': (ROOT / 'docs/app/programmer.md').read_text(encoding='utf-8')
                .replace('../../SAFETY.md', 'SAFETY.md')
                .replace('../guides/', 'https://github.com/OpenMaxFire/OpenMaxFire/blob/main/docs/guides/')
                .replace('../../SUPPORT.md', 'https://github.com/OpenMaxFire/OpenMaxFire/blob/main/SUPPORT.md')
                .replace('[adapter](../../src/openmaxfire/programmer.py)', 'adapter')
                .replace('[Tests](../../tests/test_programmer.py)', 'Tests'),
            'validation-20261218.md': (ROOT / 'docs/app/validation-20261218.md').read_bytes(),
            'SAFETY.md': (ROOT / 'SAFETY.md').read_bytes(),
            'OMF-BL-v1.1-verification.json': (ROOT / 'firmware/openmaxfire/verification.json').read_bytes(),
            'OpenMaxFire Desktop.pyw': DESKTOP,
            'MaxFire-2.06-cooldown.jsonl': sample(), **licenses,
        }.items():
            add(out, folder + '/' + name, data)
    return archive


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wheel', type=Path, help='Built OpenMaxFire wheel')
    parser.add_argument('--output', type=Path, default=Path('dist'))
    args = parser.parse_args()
    print(build(args.wheel, args.output))
