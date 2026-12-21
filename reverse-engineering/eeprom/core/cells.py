"""Verify addressed reads in four synthetic PICs and toggle each stored bit once."""
import copy
import json
from pathlib import Path

from openmaxfire.protocol import calculate_configuration_checksum
from tools.firmware_pipeline import STATE_DISPATCH_PC, parse_ihex
from tools.pic14_emulator import (APPLICATION_SPECS, PIC16F877A, execute_request,
                                  response_value, synthetic_controller_eeprom)


def inspect(version, relative, fmt):
    data = synthetic_controller_eeprom(fmt)
    image = parse_ihex((Path("reverse-engineering/firmware") / relative).read_bytes())
    cpu = PIC16F877A(image, data_eeprom=data)
    if version == "2.02":
        cpu.run(250_000, until=lambda c: c.pc == STATE_DISPATCH_PC[version])
        assert cpu.pc == STATE_DISPATCH_PC[version]
        cpu.ram[0x4C] = 0x20
    else:
        cpu.run(250_000)
    cpu.events.clear()
    cpu.recent.clear()
    cpu.pc_hits.clear()
    load_pcs = set()
    for offset in range(256):
        trial = copy.deepcopy(cpu, {id(cpu.words): cpu.words})
        req = f"AR{offset:02X}".encode("ascii")
        result = execute_request(trial, req, step_limit=25000)
        assert not result.error and result.response.strip().upper().startswith(req)
        assert response_value(result.response) == data[offset]
        assert not trial.flash_writes and bytes(trial.eeprom.values()) == data
        events = [e for e in result.events if e.kind == "eeprom_read"]
        assert not any(e.kind == "eeprom_write" for e in result.events)
        assert len(events) == 1 and events[0].detail == f"EEPROM[0x{offset:02X}]"
        load_pcs.add(events[0].pc - 1)
    assert len(load_pcs) == 1 and all(cpu.words[i] == 0x140C for i in load_pcs)
    # Independent bit sweep on the host. Lock the layout to the running firmware.
    # Changing A02 must not silently switch the checksum algorithm.
    original = int.from_bytes(data[:2], "big")
    assert original == calculate_configuration_checksum(fmt, data[2:])
    affected = 0
    last = {4: 0x69, 5: 0x9A, 7: 0xFF}[fmt]
    for offset in range(256):
        for bit in range(8):
            case = bytearray(data)
            case[offset] ^= 1 << bit
            calculated = calculate_configuration_checksum(fmt, case[2:])
            assert (original != calculated) == (2 <= offset <= last)
            assert (int.from_bytes(case[:2], "big") != calculated) == (offset <= last)
            affected += original != calculated
    return dict(version=version, format=f"{fmt:02X}", independent_pic_reads=256,
                read_pc=f"{next(iter(load_pcs)):04X}", host_single_bit_trials=2048,
                input_bits=affected, stored_bits=16, outside_bits=2032-affected)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions.")
    results = [inspect(*spec) for spec in APPLICATION_SPECS]
    Path(__file__).with_name("cells.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf8")
