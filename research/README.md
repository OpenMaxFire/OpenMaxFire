# Research evidence

[Bootloader simulations](bootloader/README.md) cover the offline audit,
corruption and interruption results, reports and reproduction scripts.
[Live sessions](live/) hold physical controller evidence. Simulation counts
do not establish hardware reliability. Both are separate from preserved
originals and static disassembly.

## Live sessions

| Session | Contents |
| --- | --- |
| [2026-08-22 firmware 2.02 / format 04](live/2026-08-22-fw202-format04/README.md) | Exact J3 JSONL traffic, three EEPROM reads, adapter identity, cold register sweep, input correlations, and per-file checksums |
| [2026-08-23 firmware 2.02 control/faults](live/2026-08-23-fw202-control-faults/README.md) | Exact OFF/ON/UP/DOWN validation traffic and flashing-light-8 evidence |
| [2026-08-30 firmware 2.02 compatibility](live/2026-08-30-fw202-compatibility/README.md) | Baseline backup, T0C state-transition evidence, UART-silent cleanup failure, recovery, and J9/J10 preflight |
| [2026-08-30 firmware 2.06 compatibility](live/2026-08-30-fw206-compatibility/README.md) | Exact identity, EEPROM/checksum provenance and repair, input correlations, control capture, and cooldown timing |

Raw captures must remain byte-identical. New interpretations belong in
`docs/reverse-engineering/` and should link back to the exact capture. Each
session directory should include a README, a checksum inventory, device and
connection identity, safety state, and an explicit list of any transmitted
state-changing bytes.

The [source register](SOURCES.md) distinguishes preserved primary material from
secondary historical and technical references.
