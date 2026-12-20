# What happens when a setting changes?

A single byte edit leaves the two stored checksum bytes alone unless one of those two bytes was itself the edit. All four stock applications have a **separate save operation** for the checksum. They also have a **read-only recheck** that can detect a mismatch while the application is running. That recheck does not repair it.

The distinction matters for diagnostics. In all 1,024 isolated single-byte edits, the previously valid status still looked valid when the application returned its reply. In 773 of those trials, an independent calculation already showed a mismatch. A settings backup should include all 256 bytes. A valid checksum cannot establish correct calibration, provenance, field use or complete agreement with a backup.

## What each version checks

A00 is the high byte of the stored checksum and A01 the low byte. The calculated value starts at zero. For each byte in ascending order, add the byte modulo 65,536, then rotate the 16-bit result left one position. The last address is included. The running firmware selects the span. Even after a simulated edit to the format tag, the original program's span remained in effect.

| Stock program | Expected tag at A02 | Inputs | Input bytes | Outside the check after the last input |
| --- | --- | --- | ---: | --- |
| 2.02 | 04 | A02–A69 | 104 | A6A–AFF, 150 bytes |
| 2.06 | 05 | A02–A9A | 153 | A9B–AFF, 101 bytes |
| 2.70 | 07 | A02–AFF | 254 | None |
| 2.71 | 07 | A02–AFF | 254 | None |

Across the four maps, 765 positions feed the arithmetic, eight hold its result and 251 are outside those spans. The 773 mismatch cases consist of changes to an input or a stored checksum byte. Every out-of-span edit left the checksum valid. A9A is included in 2.06 even though use by its thermostat routine remains unresolved.

All versions cover the serial field A03–A0A, production date A0B–A12, model A13–A22 and BixCheck spare area A23–A2F. A simulated serial-field change followed by a matching checksum passed the internal comparison. A changed layout tag still failed after recomputing the checksum. Model, serial, layout and calibration need their own checks.

## How to interpret a reply

In a held-cell control the emulator accepts the write and signals completion while the cell retains its old value. In nine such controls per version, the 2.02 application echoed the requested value every time. The three later versions returned the old stored value every time. This is a model of an unsuccessful change, with no claim that a real component failed.

| Firmware | Single byte write | Immediate cell read for reply | Save A00 | Save A01 | Calculate | Compare |
| --- | --- | --- | --- | --- | --- | --- |
| 2.02 | 124D | None | 10BD | 10DD | 08B0 | 08D3 |
| 2.06 | 122F | 123E | 104F | 106E | 06FD | 0722 |
| 2.70 | 131C | 132B | 1159 | 1178 | 06F6 | 071E |
| 2.71 | 12F9 | 1308 | 112F | 114E | 06F6 | 071E |

These are hexadecimal PIC program word addresses. The first four columns identify the actual read or write instruction. The final two identify routine entries. The contiguous write sequence scan also finds 1274 in the alternative 2.02 parser branch at 1205–120C and 122C–122F. That branch is classified statically, outside the ordinary settings tests. No additional automatic checksum save site appeared in this scan. It cannot rule out every indirect or differently encoded path.

The factory bootloader has a separate data routine. Copies at 1F50–1FBD in the archived 2.02 and 2.06 programmer images match. It writes at 1F93 and reads at 1FA4. In 256 independent one-cell successes the routine compared each byte once. In 256 held-cell cases it made two internal attempts at the same cell before returning failure. These tests start inside the resident routine and stop at its return. They never transmit on a port, test a full transfer or establish a host retry policy.

## When validity changes

The following paths exist in each program. The tests enter the counter comparison directly with the previous validity bits set. They do not estimate elapsed time.

| Firmware | RAM counter | Compare counter | Call if above F0 | Validity bits in RAM |
| --- | --- | --- | --- | --- |
| 2.02 | 70 | 18B6 | 18BD | 7E |
| 2.06 | 71 | 18B7 | 18BE | A0 |
| 2.70 | 70 | 18B0 | 18B7 | 7E |
| 2.71 | 70 | 18D5 | 18DC | 7E |

At F0 the routine skipped the scan. At F1 it cleared the counter and checked the entire span. A valid result took one pass. A mismatch took two. Neither path wrote EEPROM. The internal low nibble uses bit 1 for a matching high byte, bit 2 for a matching low byte, bit 3 for a matching format tag and bit 0 for all three passing. For example, 0F means all matched, 0C means only the high byte failed, 0A means only the low byte failed and 06 means only the layout failed. These are internal states sampled at routine exit. A telemetry frame may report a different instant.

## Reproduce offline

Run from the source root with Python 3.11 or newer. Set `study` to the directory containing this page. The scripts use the repository's PIC emulator and standard library. Only deterministic synthetic EEPROM values enter the tests. Use a regular Python build with assertions enabled.

```sh
export PYTHONPATH=src:tests:.
python3 -B "$study/audit.py" --jobs 2 --check
python3 -B "$study/recheck.py" --check
python3 -B "$study/reply.py" --check
```

- [Service sweep](audit.py) and [counts](results.json). Each version uses 256 fresh copies of one boot state. Toggle the low bit of each address in turn and check the returned value, exact EEPROM events, unchanged program and the full resulting settings image. Separately take that changed byte into a fresh parser state and execute the application's checksum save. All 1,024 saves read the expected ordered span, wrote A00 then A01 and checked A00, A01 and A02. The reset of parser state separates the two tests. This is not a serial timing test.
- [Recheck cases](recheck.py) and [results](recheck.json). Twelve conditions at two counter values across four applications give 96 comparisons. Every case checks the read sequence, exact status bits and absence of writes.
- [Reply tests](reply.py) and [results](reply.json). The held-cell control distinguishes a reply copied from the request from one derived from actual storage. Resident and running application evidence are separate.

Primary inputs are `tools/pic14_emulator.py`, `tools/firmware_pipeline.py`, the four application images named by `APPLICATION_SPECS`, and the two PICkit images under `reverse-engineering/firmware`. The BixCheck identity fields are described in `docs/bixcheck/configuration.md`. For 2.02 the service tests use the project's first-dispatch fixture with RAM 4C set to 20 because the simple timer model cannot complete the later startup sequence. Other builds run 250,000 modeled instructions before the isolated requests. None of these experiments validates timing on a physical board or with appliance loads.
