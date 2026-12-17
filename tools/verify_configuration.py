"""Feed offline settings plans into four archived PIC programs. No serial transport."""

from pathlib import Path

from openmaxfire import (
    PROFILES, ConfigurationImage, configuration_schema, load_eeprom_backup, plan_checksum_repair,
    plan_configuration_restore, plan_configuration_update, preview_quickcal, quickcal_settings,
)
from openmaxfire.protocol import encode_read_register, encode_write_register, parse_response_line
from openmaxfire.simulator import default_eeprom
from tools.firmware_pipeline import CW_EXIT_PC, CW_HANDLER_MATRIX, STATE_DISPATCH_PC, parse_ihex
from tools.pic14_emulator import APPLICATION_SPECS, PIC16F877A, execute_request, execute_silent_write


ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "research/live"
BACKUPS = {
    "2.02": LIVE / "2026-08-30-fw202-compatibility/fw202-format04-baseline-backup.json",
    "2.06": LIVE / "2026-09-09-isolated-cable/eeprom-01.json",
}
PRE_REPAIR = LIVE / "2026-08-30-fw206-compatibility/checksum-repair/prewrite-eeprom.json"


def _start(version, path, baseline):
    firmware = parse_ihex((ROOT / "reverse-engineering/firmware" / path).read_bytes())
    cpu = PIC16F877A(firmware, data_eeprom=dict(enumerate(baseline.raw)))
    if version == "2.02":
        # Same cold/off seed as the deep emulator. CCP1 startup is unmodeled.
        cpu.run(250_000, until=lambda c: c.pc == STATE_DISPATCH_PC[version])
        if cpu.pc != STATE_DISPATCH_PC[version]:
            raise RuntimeError("2.02 startup did not reach state dispatch")
        cpu.ram[0x4C] = 0x20
    else:
        cpu.run(250_000)
    if bytes(cpu.eeprom[i] for i in range(256)) != baseline.raw:
        raise RuntimeError("unexpected EEPROM change during emulated startup")
    return cpu


def _request(cpu, address, value=None):
    request = (encode_read_register(address, unit="A") if value is None
               else encode_write_register(address, value, unit="A"))
    result = execute_request(cpu, request, step_limit=30_000)
    if result.error:
        raise RuntimeError(f"{request!r} failed on the emulated PIC, {result.error}")
    frame = parse_response_line(result.response)
    if (frame.unit, frame.opcode, frame.address) != ("A", "R" if value is None else "W", address):
        raise RuntimeError(f"unexpected response to {request!r}, {frame.raw!r}")
    if value is not None and frame.value != value:
        raise RuntimeError(f"wrong write echo at A{address:02X}")
    return frame.value


def _exercise(cpu, version, plan):
    """Apply an entire plan through the emulated UART, including fresh readbacks."""
    if bytes(cpu.eeprom[i] for i in range(256)) != plan.current.raw:
        raise RuntimeError("unexpected starting state")
    start = len(cpu.events)
    writes = []
    for op in plan.operations:
        if op.unit == "A":
            _request(cpu, op.address, op.value)
            if _request(cpu, op.address) != op.value:
                raise RuntimeError(f"wrong readback at A{op.address:02X}")
            writes.append(op.address)
        elif (op.unit, op.address, op.value) == ("C", 1, 0):
            result = execute_silent_write(
                cpu, encode_write_register(op.address, op.value, unit="C"), step_limit=60_000,
                handler_pc=CW_HANDLER_MATRIX[version][1], exit_pc=CW_EXIT_PC[version],
            )
            if result.error or result.response or not result.exit_seen:
                raise RuntimeError(f"checksum handler failed on {version}, {result.error}")
        else:
            raise RuntimeError("unrecognized settings operation")
    if version == "2.02":
        # A long stream stalls in the unmodeled actuator wait at 0C3E.
        # Sample batches from the *same* post-checksum snapshot. This
        # tests every AR response without claiming a continuous session.
        reads = bytearray()
        for first in range(0, 256, 32):
            snapshot = cpu.clone()
            reads.extend(_request(snapshot, i) for i in range(first, first + 32))
            if snapshot.eeprom != cpu.eeprom:
                raise RuntimeError("2.02 readback altered EEPROM")
        raw = bytes(reads)
    else:
        raw = bytes(_request(cpu, i) for i in range(256))
    observed = ConfigurationImage(raw, plan.profile_key)
    actual = [event.detail.split()[0] for event in cpu.events[start:] if event.kind == "eeprom_write"]
    if actual != [f"EEPROM[0x{i:02X}]" for i in writes + [0, 1]]:
        raise RuntimeError(f"unexpected EEPROM writes on {version}, {actual}")
    if observed != plan.target or not observed.checksum_valid or any(
        raw[i] != cpu.eeprom[i] for i in range(256)
    ):
        raise RuntimeError(f"{version} EEPROM, expected target or checksum mismatch")
    return observed


def verify(version, path, fmt):
    profile = next(p for p in PROFILES if p.firmware_version == version)
    if version in BACKUPS:
        original = load_eeprom_backup(BACKUPS[version]).image
    else:
        seed = ConfigurationImage(default_eeprom(profile), profile.key)
        forms = preview_quickcal(seed, profile, quickcal_settings(model=0))
        original = seed.with_edits({**forms.fuel_a.values, **forms.fuel_b.values})
    cpu = _start(version, path, original)
    # Perturb every editable value. This exercises encoding, never stove operation.
    adjustments = {}
    for field in configuration_schema(fmt).fields:
        if field.writable:
            value = field.decode(original.raw)
            adjustments[field.name] = (not value if field.mask else
                                       value + 1 if value == field.minimum else value - 1)
    edit = plan_configuration_update(original, adjustments, profile)
    changed = _exercise(cpu, version, edit)
    restore = plan_configuration_restore(changed, original, profile)
    if version == "2.02":
        cpu = _start(version, path, changed)
    restored = _exercise(cpu, version, restore)
    if original != restored:
        raise RuntimeError("restore did not reproduce the source")
    count = len(edit.operations) - 1
    return (len(adjustments), count, original.sha256)


def verify_repair():
    version, path, _ = next(spec for spec in APPLICATION_SPECS if spec[0] == "2.06")
    backup = load_eeprom_backup(PRE_REPAIR)
    plan = plan_checksum_repair(backup.image, backup.identity.profile)
    cpu = _start(version, path, backup.image)
    if _exercise(cpu, version, plan) != load_eeprom_backup(BACKUPS[version]).image:
        raise RuntimeError("emulated checksum repair differs from the archived 2.06 capture")


if __name__ == "__main__":
    print("2.02 uses 32-read batches from each post-checksum snapshot and a fresh emulator for restore.")
    print("2.06, 2.70 and 2.71 use a continuous emulated session for edit and restore.")
    for spec in APPLICATION_SPECS:
        fields, count, digest = verify(*spec)
        print(f"{spec[0]} verified {fields} settings in {count} bytes, two full 256-byte reads, "
              f"restored SHA-256 {digest}", flush=True)
    verify_repair()
    print("2.06 checksum-only repair verified against all 256 archived bytes.")
