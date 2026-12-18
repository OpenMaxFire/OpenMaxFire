"""Run from OpenMaxFire root. Compare archived vs OMF cold startup in RAM.

Both baseline runs start with the emulator's zero-filled GPRs, no incoming
serial traffic, an identical synthetic format-07 EEPROM and the same 2.71
application. Real power-on GPRs are unspecified. ADC conversion timing is
synthetic. The comparison concerns the executed code and SFR writes.
"""

from pathlib import Path
import sys

sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "src")]
from tools.firmware_pipeline import parse_ihex
from tools.pic14_emulator import SFR_ADCON0, SFR_ADCON1, synthetic_controller_eeprom
from tools.verify_omf_loader import application, expected_flash, new_cpu


def inspect(label, cpu):
    print(f"{label} handoff PC={cpu.pc:04X}, bank={(cpu.status >> 5) & 3}, "
          f"RAM[2C]={cpu.ram[0x2C]:02X}, RAM[70]={cpu.ram[0x70]:02X}, RAM[71]={cpu.ram[0x71]:02X}")
    cpu.fast_forward_delays = True  # Only accelerate after genuine application entry.
    cpu.begin_memory_trace()
    cpu.run(100_000)
    accesses, _ = cpu.end_memory_trace()
    first = next(a for a in accesses if a.address == 0x2C)
    print(f"  First 2C access: {first.action} {first.value:02X} at PC={first.pc:04X}, {first.via}")
    adc = [a for a in accesses if a.address == SFR_ADCON0 and a.action == "write"]
    print("  ADCON0 writes PC:value", " ".join(f"{a.pc:04X}:{a.value:02X}" for a in adc[:16]))
    print(f"  Final ADCON0={cpu.ram[SFR_ADCON0]:02X} ADCON1={cpu.ram[SFR_ADCON1]:02X}")
    shared = [a for a in accesses if a.address == 0x70]
    print("  First 70 accesses", " ".join(f"{a.pc:04X}:{a.action}/{a.value:02X}" for a in shared[:6]), flush=True)


def main():
    path = Path("reverse-engineering/firmware/derived-pickit/serial-5215-lineage/"
                "Bixby_0271_080315_Derived_PICkit_serial5215_precal.hex")
    words = parse_ihex(path.read_bytes()).words
    stock = [words[a] for a in range(8192)]
    omf = expected_flash(application(("5215", "2.71")))
    assert stock[:0x1E80] == omf[:0x1E80] and stock[0x1E84:0x1E88] == omf[0x1E84:0x1E88]
    for label, image in (("stock", stock), ("OMF", omf)):
        cpu = new_cpu(image, synthetic_controller_eeprom(7))
        cpu.run(4_000_000, until=lambda c: c.pc == 0x1825)
        assert cpu.pc == 0x1825 and not cpu.flash_writes
        inspect(label, cpu.clone())
        if label == "OMF":
            # Isolate the handoff variable with a single in-memory RAM change.
            cpu.ram[0x2C] = 0
            inspect("OMF, clear 2C", cpu)


if __name__ == "__main__":
    main()
