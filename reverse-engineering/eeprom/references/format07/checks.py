"""Synthetic, offline experiments for the format 07 option byte."""

import json
from copy import deepcopy

from flow import Flow

from tools.pic14_emulator import (
    TELEMETRY_PATHS,
    calculate_fixture_checksum,
    execute_telemetry_slot,
    requested_telemetry_line,
    synthetic_controller_eeprom,
)


def clone(flow, start=0, a=0x6E, flags=0):
    source = flow.cpu
    cpu = deepcopy(source, {id(source.words): source.words})
    cpu.pc = start
    cpu.ram[0x0A] = (start >> 8) & 0x18
    cpu.ram[0x51] = 4 if a == 0x6E else 0
    cpu.status = 0x18
    cpu.ram[0x60] = 5
    cpu.ram[0x4D] = 1
    cpu.ram[0x2E] = 100
    cpu.ram[0x2F] = 160
    cpu.ram[0x7E] = 1
    cpu.ram[0xD0:0xD2] = (1000).to_bytes(2, "little")
    cpu.eeprom[a - 10] = 100
    cpu.eeprom[a] = flags
    return cpu


def reads(cpu, call, addresses):
    events = [e for e in cpu.events if e.kind == "eeprom_read"]
    assert [e.detail for e in events] == [f"EEPROM[0x{a:02X}]" for a in addresses]
    assert [e.value for e in events] == [cpu.eeprom[a] for a in addresses]
    assert all(e.pc == 0x03DE for e in events)
    assert cpu.pc_hits[call] == 1
    assert not cpu.flash_writes
    assert not any(e.kind == "eeprom_write" for e in cpu.events)


def word(cpu, address):
    return int.from_bytes(cpu.ram[address : address + 2], "little")


def collapse(table):
    """Enumerate differences for every toggle, keeping the other bits fixed."""
    return [
        sum(table[x] != table[x ^ (1 << bit)] for x in range(256) if not x & (1 << bit))
        for bit in range(8)
    ]


def join(flow, cpu, stop, mask):
    """Count PIC instruction cycles from MOVF 78,F to the common state entry."""
    start = mask - 6
    cpu.run(80, until=lambda c: c.pc == start)
    assert cpu.pc == start
    cycles = 0
    for _ in range(16):
        pc = cpu.pc
        op = flow.mn[pc]
        if pc == mask:
            assert cpu.w == int(cpu.ram[0x78] == 0)
        cpu.step()
        cycles += 2 if op == "goto" or cpu.pc == pc + 2 else 1
        if cpu.pc == stop:
            break
    assert cpu.pc == stop and cpu.w == 0 and cpu.status & 4
    assert cpu.pc_hits[mask] == 1
    return cycles


def experiments(flow, version):
    shift = 0 if version == "2.70" else 0x25
    result = {}
    for a in (0x6E, 0x9E):
        bank = result[f"A{a:02X}"] = {}
        for start, call, stop, mask in (
            (0x657, 0x669, 0x6A6, None),
            (0x913, 0x930, 0x9D0, None),
            (0x1B5C + shift, 0x1B66 + shift, 0x18FC + shift, 0x1B6F + shift),
            (0x1C2F + shift, 0x1C3D + shift, 0x18FC + shift, 0x1C46 + shift),
        ):
            values, durations, states = [], [], []
            for flags in range(256):
                c = clone(flow, start, a, flags)
                if mask:
                    durations.append(join(flow, c, stop, mask))
                    values.append(c.pc)
                else:
                    c.run(3000, until=lambda cpu, stop=stop: cpu.pc == stop)
                    assert c.pc == stop
                    values.append(word(c, 0x78))
                reads(c, call, [a - 10, a] if call == 0x930 else [a])
                states.append((c.status, c.w, tuple(c.stack), bytes(c.ram)))
            expected = [128 if not mask else 0] + [0] * 7
            assert collapse(values) == expected
            changed = sorted(
                {
                    i
                    for x in range(256)
                    for i, value in enumerate(states[x][3])
                    if value != states[x ^ 2][3][i]
                }
            )
            assert all(states[x][:3] == states[x ^ 2][:3] for x in range(256))
            assert set(changed) <= ({0x78, 0xDB, 0x10C} if mask else {0xDB, 0x10C})
            row = bank[f"{call:04X}"] = {
                "stop_pc": f"{stop:04X}",
                "values_tested": len(values),
                "distinct_outputs": len(set(values)),
                "toggle_effects_by_bit": collapse(values),
                "ram_differences_for_bit1": [f"{i:03X}" for i in changed],
            }
            if mask:
                assert len(set(durations[1:])) == 1 and durations[0] + 1 == durations[1]
                row.update(
                    mask_pc=f"{mask:04X}",
                    cycles_zero=durations[0],
                    cycles_nonzero=durations[1],
                    timing_effects_by_bit=collapse(durations),
                )
            else:
                row.update(output_bit0_clear=values[0], output_bit0_set=values[1])
        # Discover direct and indirect reads from every normal periodic slot.
        lean = 0x17 if version == "2.70" else 0x1E
        for slot in range(TELEMETRY_PATHS[version]["last_index"] + 1):
            expected = slot in (12, 13, 25, lean)
            frames = []
            for flags in range(256 if expected else 4):
                cpu = clone(flow, a=a, flags=flags)
                cpu.ram[0x39:0x3B] = (1700).to_bytes(2, "little")
                cpu.eeprom[a - 3] = 25
                packet = execute_telemetry_slot(cpu, version, slot)
                assert not packet.error and packet.sender_seen
                line = requested_telemetry_line(packet.response, slot)
                assert line and len(line) == 5
                frames.append(int(line[3:], 16))
                if expected:
                    reads(cpu, 0x930, [a - 10, a] + ([a - 3] if slot == lean else []))
                else:
                    assert not any(
                        e.kind == "eeprom_read" and e.detail in ("EEPROM[0x6E]", "EEPROM[0x9E]")
                        for e in cpu.events
                    )
            if not expected:
                assert len(set(frames)) == 1
                continue
            assert collapse(frames) == [128] + [0] * 7
            bank[f"T{slot:02X}"] = {
                "values_tested": len(frames),
                "toggle_effects_by_bit": collapse(frames),
                "output_bit0_clear": frames[0],
                "output_bit0_set": frames[1],
            }
        bank["other_periodic_slots_compared_at_values_0_to_3"] = (
            TELEMETRY_PATHS[version]["last_index"] - 3
        )
        for suffix in ("clear", "set"):
            key = f"output_bit0_{suffix}"
            assert 256 * bank["T0C"][key] + bank["T0D"][key] == bank["0930"][key]
    return result


def service(flow, version):
    # Start after parsing the AR address. No serial port or command dispatch.
    delta = 0 if version == "2.70" else -0x23
    ar = sums = 0
    for a in (0x6E, 0x9E):
        for flags in range(256):
            c = clone(flow, 0x1340 + delta, a, flags)
            c.status |= 0x20
            c.ram[0xC8:0xCB] = bytes((65, 82, a))
            c.run(1200, until=lambda cpu: cpu.pc == 0x1379 + delta)
            assert c.pc == 0x1379 + delta
            assert c.tx_bytes.lower() == f"ar{a:02x}{flags:02x}\n".encode()
            assert c.pc_hits[0x134A + delta] == 1 and not c.pc_hits[0x3DD]
            assert not c.flash_writes and not any(e.kind == "eeprom_write" for e in c.events)
            ar += 1
        for flags in range(4):
            for update_sum in (False, True):
                fixture = bytearray(synthetic_controller_eeprom(7))
                fixture[a] = flags
                expected = calculate_fixture_checksum(7, fixture)
                if update_sum:
                    fixture[:2] = expected.to_bytes(2, "big")
                c = clone(flow, 0x750)
                c.eeprom.update(enumerate(fixture))
                c.run(15000, until=lambda cpu: cpu.pc == 0x752)
                assert c.pc == 0x752 and word(c, 0xC3) == expected
                assert c.pc_hits[0x706] == 254 and (c.ram[0x7E] & 1) == int(update_sum)
                assert not c.flash_writes and not any(e.kind == "eeprom_write" for e in c.events)
                sums += 1
    return {"generic_AR_runs": ar, "checksum_validation_runs": sums}


def multiply(flow):
    count = 0
    for carry in (0, 1):
        for old in range(256):
            c = clone(flow, 0x3B9)
            c.status |= carry
            c.ram[0x78] = old
            c.ram[0x79] = 0xA5
            c.ram[0xD6] = 24
            c.ram[0xD8] = 75
            c.run(500, until=lambda cpu: cpu.pc == 0x3CF)
            assert c.pc == 0x3CF and c.pc_hits[0x3CB] == 16
            assert word(c, 0x78) == 24 * 75
            assert word(c, 0xD6) == (((old | 0xA500) << 1) | carry) & 0xFFFF
            assert c.status & 1
            count += 1
    return count


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions are required. Run without -O.")
    report = {}
    for version in ("2.70", "2.71"):
        flow = Flow(version)
        report[version] = {
            "experiments": experiments(flow, version),
            "multiply_runs": multiply(flow),
            "service_checks": service(flow, version),
            "static": flow.analyse(version),
        }
    print(json.dumps(report, indent=2))
