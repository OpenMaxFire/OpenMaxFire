"""Compare stock and OMF-BL v1.1 startup using only catalog simulation fixtures.

PYTHONPATH=src:. python3 -m tools.compare_loader_startup --clear-2c --hello

Print observations as JSON. A completed comparison can include mismatches.
No hardware, input files, firmware exports or application state seeding.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json

from openmaxfire import service_images
from tools.firmware_pipeline import STATE_DISPATCH_PC, parse_ihex
from tools.omf_protocol import HELLO, IDENT_11, IDLE, check_reply, frame
from tools.pic14_emulator import PIC16F877A, SFR_ADCON0, SFR_RCSTA
from tools.verify_omf_loader import FORMATS, HANDOFF, check_handoff, require


def trace(cpu, version):
    cpu.fast_forward_delays = True
    cpu.begin_memory_trace()
    cpu.run(100_000)
    accesses, _ = cpu.end_memory_trace()
    writes = [f"{a.pc:04X}:{a.value:02X}" for a in accesses
              if a.action == "write" and a.address == SFR_ADCON0]
    require(writes, "No ADCON0 writes observed")
    require(not cpu.flash_writes and not any(e.kind == "eeprom_write" for e in cpu.events),
            "Unexpected simulated nonvolatile write")
    return {"adcon0": writes, "dispatches": cpu.pc_hits[STATE_DISPATCH_PC[version]]}


def compare(version, *, hello=False, clear=False):
    stock = service_images.demo_image(version)
    omf = service_images.compose_loader(stock, "omf11", simulated=True)
    require(service_images.logical_application(stock) == service_images.logical_application(omf),
            "Logical applications differ")
    runs = {}
    cases = [("stock", stock), ("v11", omf)]
    if hello:
        cases.append(("v11_hello", omf))
    for name, fixture in cases:
        cpu = PIC16F877A(parse_ihex(fixture), fast_forward_delays=False)
        original = bytes(cpu.eeprom[i] for i in range(256))
        if name == "v11_hello":
            cpu.run(4_000_000, until=lambda c: c.ram[SFR_RCSTA] == 0x90 and c.ram[0x10] == 0x31)
            cpu.queue_uart(frame(HELLO))
            cpu.run(15_000, until=lambda c: len(c.tx_bytes) >= 4)
            require(check_reply(HELLO, bytes(cpu.tx_bytes)) == (IDENT_11, IDLE), "Unexpected HELLO reply")
        if name == "stock":
            cpu.run(4_000_000, until=lambda c: c.pc in HANDOFF)
            require(cpu.pc == (0x1825 if version == "2.71" else 0x1800), "Missing stock handoff")
        else:
            check_handoff(cpu, version, original)
        row = {"fixture_sha256": sha256(fixture).hexdigest(), "entry": f"{cpu.pc:04X}",
               "entry_2c": f"{cpu.ram[0x2C]:02X}", "loader_tx": cpu.tx_bytes.hex()}
        if name == "v11" and clear:
            # A single RAM intervention in the model, with no instruction or timing changes.
            altered = cpu.clone()
            altered.ram[0x2C] = 0
            runs["v11_clear_2c"] = trace(altered, version)
        runs[name] = {**row, **trace(cpu, version)}
    for name, row in runs.items():
        if name != "stock":
            row["matches_stock_adc"] = row["adcon0"] == runs["stock"]["adcon0"]
    return runs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", choices=FORMATS, help="Default is all four versions")
    parser.add_argument("--hello", action="store_true", help="Also probe v1.1 before startup")
    parser.add_argument("--clear-2c", action="store_true", help="Also clear RAM 2C in a cold v1.1 model clone")
    args = parser.parse_args()
    versions = [args.version] if args.version else list(FORMATS)
    with ProcessPoolExecutor(max_workers=len(versions)) as pool:
        jobs = {v: pool.submit(compare, v, hello=args.hello, clear=args.clear_2c) for v in versions}
        results = {v: job.result() for v, job in jobs.items()}
    print(json.dumps({
        "scope": "PIC14 model only. Zero initial GPRs, synthetic ADC and EEPROM, no 2.02 CCP1 workaround.",
        "window": "First 100000 application instructions, accelerated delays only after handoff. PC:value in hex.",
        "versions": results,
    }, indent=2))


if __name__ == "__main__":
    main()
