# OpenMaxFire Bootloader v1.1

**[Why change the bootloader?](../../wiki/OMF1.md#why-change-the-bootloader)** ·
[Compare it with stock](../../wiki/Bootloaders.md) ·
[Run the offline demo](#reproduce-offline)

OMF1 gives the computer more time to connect at startup and checks
the entire stove program before it runs.
If an update is incomplete and the loader is intact, it waits for the
computer to send the program again from the beginning.

**Bench prototype for the PIC16F877A in the MaxFire 110/115.**
The [December bench results](../../docs/app/validation-20261218.md) cover
one spare on a MaxFire 115. The [earlier v1.0 code](v1.0/bootloader.asm)
and [report](v1.0/verification.json) remain available separately.
The [assembly](bootloader.asm) builds to a [partial Intel HEX](bootloader.hex).
It contains only the reset stub and loader instructions. **Do not program
this file into a controller.** It omits the application, its startup row,
the validity record, configuration, IDs and EEPROM. Installing this code
alone over a stock controller would leave it in recovery.

> **Stove modifications are at your own risk.** To the extent permitted by law,
> OpenMaxFire is not responsible or liable for malfunctions, a bricked controller,
> stove damage, fire, injury or property damage caused by tampering or
> modifications. [Safety guidance](../../SAFETY.md).
>
> **Unsupported firmware?** Some Bixby releases are missing from the archive. Email
> [contact@openmaxfire.com](mailto:contact@openmaxfire.com) or
> [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml)
> to [request support](../../SUPPORT.md#report-unsupported-firmware).

For the archived [stock loader](../../docs/reverse-engineering/bootloader.md)
and the later [two-build stress tests](../../research/bootloader/README.md),
see the separate evidence pages. The optimized study is a temporary experiment.
The original [v1.0 assembly](v1.0/bootloader.asm), [HEX](v1.0/bootloader.hex)
and [results](v1.0/verification.json) are retained separately.

## OMF-BL v1.1 program readback

With the new loader installed through J5, the app can read firmware and
bootloader over J3. It compares two complete reads for backup, checks the
source again immediately before programming, then reads back the entire program
after commit. See the [service guide](../../docs/app/service.md) for the
separate settings capture. Chip configuration and user IDs still require J5.

The [v1.1 report](verification.json) records a focused PIC instruction test of
2.02 → 2.06 and back. Both backups matched the installed program without
writes. Each transfer matched all 8,192 words and reached application entry.
A read during an active transfer was rejected. After a simulated interruption
at two rows, a read of the damaged image and a full resend succeeded.
These results cover program memory in the simulator. Real serial timing,
power loss during erase and controller operation remain untested.

Run `PYTHONPATH=src:. python -m tools.verify_omf_readback --rebuild` on Linux
or macOS with gpasm and a C99 compiler. Omit `--rebuild` to use the bundled HEX.

The separate [disposable spare test](../../docs/guides/disposable-spare-write-test.md)
can send a fixed idle image to an already installed v1 loader. This
destructive diagnostic has only been tested in software.

## Historical v1.0 test results

The [v1.0 verification report](v1.0/verification.json) records the build digests,
actual program word counts, firmware identities and update matrix. Both
interpreters execute the assembled PIC instructions. Tests compare all
8,192 words, including the physical reset vector and resident code.

| Stock version | Application entry | EEPROM fixture format | Application histories checked |
| --- | --- | --- | --- |
| 2.02 | 1800 | 04 | Original 5215 |
| 2.06 | 1800 | 05 | 5215 upgrade, factory |
| 2.70 | 1800 | 07 | 5215 upgrade, factory upgrade |
| 2.71 | 1825 | 07 | 5215 upgrade, factory upgrade |

The factory 2.06 and original 2.02 PICkit images supply the two bases.
The five additional layouts predict the words left behind by successive
sparse factory updates. Each full logical image matches its preserved
reference. These tests cover all 49 source and target combinations, including
downgrades and same-image transfers. They establish program memory compatibility
only. EEPROM format and calibration still need separate qualification. The
loader never migrates or writes EEPROM.

The Python emulator reads CR00, CR08, CR0B and CR0C immediately after update
handoff and again after a cold reset. For 2.02 the existing CCP1 limitation
requires the test fixture to seed Off at the first state dispatch after
handoff. There is no such substitution in the loader or its CRC checks.
The independent C interpreter stops at the application entry address.

## Reproduce offline

From the checkout root or extracted source kit, Python 3.11+ can run a short
interrupted-update demo with the standard library.

```sh
python -m tools.verify_omf_loader --demo
```

The full sweep needs the OpenMaxFire checkout, its preserved firmware corpus,
the project package on the Python path, gpasm for rebuilding and a C99 compiler
for the independent interpreter. The recorded build used gpasm 1.5.2 on Linux.
Run from the checkout root.

```sh
export PYTHONPATH=src:.
python -m tools.verify_omf_loader --rebuild --engine both --jobs 4 --report verification.json
python -m unittest discover -s tests -p 'test_omf*.py'
python -m unittest discover -s tests -p 'test_pic14_flash.py'
```

The Python path also works without a C compiler or assembler by omitting
`--rebuild` and using `--engine python`. The checked-in HEX is the input.
The verification tools never open serial ports or emit a complete chip image.

## Layout and recovery

All addresses are hexadecimal PIC word addresses. Four instructions at
0000–0003 retain the stock physical reset stub. The application owns the
interrupt vector at 0004. The complete 384-word reservation consists of
four validity words at 1E80–1E83, four relocated application startup words
at 1E84–1E87, 374 executable words at 1E88–1FFD and two erased words at 1FFE–1FFF. No application gaps are
used. The serial protocol cannot replace the loader. Loader installation
and revision remain external-programmer work.

At reset the loader checks four tags and the CRC-32 of the logical application.
A valid image gets a recovery window before launch. With a nominal 10 MHz
clock it lasts about 1.68 seconds after the scan, based on eight Timer1
overflows at 1:8. Invalid images stay in recovery. Complete replies restart
the window. A partial packet expires after roughly 16–20 ms of silence.
Timing is an estimate. The paced test models 9,600 baud, a two-byte receive
FIFO, a transmit holding register, an extra 10 ms gap and a 5 ms stall per
programmed row. It covers initial exchanges through the first body row.

A transfer starts by invalidating and reading back the validity row before
the first application write. Every row is written in order and read back
before acceptance. Flash verification failure disarms the session. The
sender must restart at row zero. A commit rereads the entire application and
verifies the supplied digest before writing and checking the validity row
last. No rollback copy is available. Power loss during an update therefore
requires another complete transfer. A lost reply must never count as success.

The historical v1.0 C sweep reboots at all 1,952 application row boundaries for each of the
seven layouts and checks that each still answers identification after the
normal window. It also enumerates the instruction boundaries during the first
row of a 2.02 to 2.71 transfer, checks damaged images and torn markers, and
tests rejection of all 128 single-bit frame mutations and 393 illegal or
out-of-order addresses. The Python fault tests inject failed physical row
readbacks, serial errors and duplicate requests. A separate regression replays
the old failed vendor exchange and matches the saved pre-recovery PICkit
readback, including all program words and EEPROM bytes.

## OMF1 wire format

OMF1 uses a custom stop-and-wait protocol at 9,600 baud, 8N1. Stock BixCheck
and the existing vendor flashing tools do not speak OMF1. The app uses a dedicated serial adapter for this protocol. Every request is 16 bytes.

| Bytes | Content |
| --- | --- |
| 0–1 | A5 5A |
| 2–3 | Logical word address or control code, little-endian |
| 4–11 | Eight payload bytes, four 14-bit words in little-endian containers for data |
| 12–15 | CRC-32/ISO-HDLC of bytes 0–11, little-endian |

FFFF identifies the loader. An idle reply of `B1 4A FF FF` selects v1.1.
An idle v1.1 loader accepts FFFD with a normal request CRC. The host sends
eight zero payload bytes. The reply is an unframed stream of exactly 16,384
bytes, two little-endian bytes per physical word from 0000 through 1FFF.
There is no address parameter, extra acknowledgement or wire checksum on the
stream. The host checks length, word width, resident code and both reads.
Application validity is reported separately so a failed update can still be
archived. An idle read restarts the normal window and never arms programming.
A v1.0 loader has no readback command.

FFFE arms the transfer using the fixed BEGIN
frame CRC for the payload `OMF1BOOT`. Only the next expected aligned row is
accepted. Logical zero maps to 1E84 and the subsequent addresses run from
0004 through 1E7C. Commit at 1E80 supplies four 2Axx words. Their low bytes
hold the little-endian CRC-32 of all 7,808 logical words including the
application startup row. Each four-byte reply contains B1, a status and the next
logical address in little-endian order. FFFF indicates an idle session.
Statuses are 49 for v1.0 identification, 4A for v1.1, 06 for accepted, 15 for rejected, 18 for
verification failure and 43 for committed. Only request packets carry a
CRC. The host checks the entire expected response at each step.

## Application patch experiment

The separate [v1 application patch](patch/README.md) adds a read-only
version marker and tests guarded warm entry to this loader in the PIC
emulator. It leaves the 384-word reservation intact. Only a virtual test
instrument can supply the final cold indication. No patch installer or
physical recovery request is available.

## Remaining limits

- This prototype implements reset-time recovery. Entering from a running
  application still requires a separately validated firmware change. A
  software reset request in the unmodified later applications reaches a
  self-loop in emulation. The 2.02 image lacks that command.
- A cold-stove safety interlock is outside this loader. The recorded 2.06
  Off indication preceded zero fan feedback. Raw thermocouple points have
  no validated cold threshold. Never interrupt stove operation or cooling.
- CRC detects accidental damage. It gives no sender authentication, firmware
  signature or compatibility guarantee. The offline corpus tool verifies
  exact hashes and startup vectors. The chip itself checks integrity, word
  width, ordering and address limits. Protection is software-enforced.
- Tests use synthetic EEPROM and model discrete flash commits. Brownouts
  during erase or programming, actual reset and watchdog behavior, UART
  electrical timing, isolation, output states, boot latency and chip wear
  still need isolated, load-free spare-controller qualification. See the
  repository safety policy. All existing physical flashing restrictions remain.
