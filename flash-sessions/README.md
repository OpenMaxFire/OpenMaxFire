# Preserved J3 loader sessions

This directory contains the immutable-on-purpose evidence from the August 2026
firmware-2.02 loader investigation. It is a forensic corpus, not a set of
instructions and not a supported flashing workflow. For current software, see the
[disposable spare test](../docs/guides/disposable-spare-write-test.md) or
[stock bench update](../docs/guides/manual-reset-j3-flashing.md).

## What the sessions establish

| Evidence | Result |
| --- | --- |
| Non-writing loader entry | `rehearsal-202-013` completed `EA/EB` and `ED/E4` with zero `E3` frames; application identity and EEPROM were unchanged. |
| First physical program frames | Three session chains transmitted 12 low-byte-first `E3` attempts for block 0. The controller returned `E7` but never the required `E4`. |
| Root cause in host model | The first physical frames used the wrong PIC word byte order. The corrected high-byte-first frames pass the emulator but have never been sent to hardware. |
| Recovery | `pickit-recovery-006` records the external PICkit restoration of the original 2.02 image and the matching post-recovery identity/EEPROM evidence. A whole-chip post-program read was not retained. |
| Historical boundary | The old bare-FTDI method was retired. These logs describe that investigation and do not establish a required rehearsal count. |

The `state.json` and `RECOVERY_REQUIRED.txt` files describe the state at the
end of their individual historical attempts. They do not override the later
PICkit recovery evidence.

## Corpus organization

- `rehearsal-202-001` through `rehearsal-202-013` retain the successive
  zero-write entry experiments.
- `fw202-to-fw206-*` retain the attempted 2.02-to-2.06 session and recovery
  chain, including the failed block-0 program traffic.
- `pickit-recovery-006` retains the external recovery comparison.
- Each session is intentionally self-contained. Repeated preparations,
  authenticated rescue images, and EEPROM backups are therefore not deduplicated.

Generate the machine-readable cross-session summary without touching hardware:

```bash
python3 tools/analyze_flash_sessions.py
```

## Publication hygiene

Evidence values, byte traffic, timestamps, and relative session relationships
are preserved. Repository-publication cleanup may normalize workstation-local
absolute paths to repository-relative paths; it must not alter protocol bytes,
checksums, controller identity, EEPROM content, or outcome records.

See [the loader failure analysis](../docs/reverse-engineering/physical-flash-session-forensics.md),
[the safe-flashing guide](../docs/guides/safe-j3-firmware-flashing.md), and
[SAFETY.md](../SAFETY.md) before interpreting this corpus.
