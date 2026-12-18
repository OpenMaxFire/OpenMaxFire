# How a J3 session works

The running MaxFire 110/115 application exchanges short text messages on [main-board J3](J3-and-J5.md). A valid `CR0000` reply shows it answered the probe. Use the other identity bytes to choose a decoder before interpreting any readings.

## Identify the application

**Replay · PIC16F877A.** The serial format is 8N1, meaning eight data bits, no parity and one stop bit, with flow control off. The last six columns show reply values in hexadecimal. Compare every column with the same session.

| [Firmware](Firmware.md) | Host baud | CR00 | CR08 | CR0B | CR0C | CR0D | CR0E |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| 2.02 | 9,600 | 00 | 04 | 02 | 02 | 00 | 00 |
| 2.06 | 9,600 | 00 | 05 | 02 | 06 | 00 | 21 |
| 2.70 | 19,200 | 00 | 07 | 02 | 70 | 00 | 02 |
| 2.71 | 19,200 | 00 | 07 | 02 | 71 | 00 | 00 |

`CR0B` and `CR0C` give the version. Read `70` as the printed digits in 2.70. `CR0D` and `CR0E` help match the profile. On 2.02 both use the generic zero reply. `CR08` gives the expected [data format](Data-formats.md). Compare it with the saved byte at `AR02`. Format 07 alone leaves two possible versions.

The 2.02 and 2.06 identities appear in hardware recordings. The later pair comes from firmware analysis and emulation. Keep unmatched identities unknown.

## Follow a read through other traffic

These consecutive messages come from the [2.06 cooldown recording](Signals.md). The direction labels are added here.

```text
PC      CR08
Stove   DW0816
Stove   T0807
Stove   T0910
Stove   CR0805
```

1. The computer asks for controller byte `08`.
2. `DW0816` updates [flue monitor](Flue-monitor.md) address `08` with `16`, or 22 decimal.
3. `T0807` and `T0910` report igniter status and Cooldown on 2.06.
4. `CR0805` answers the original read. The expected format is `05`.

The three `08` addresses belong to separate sets of readings. Match the unit, operation and address. Other messages can arrive while a read is pending. The stream has no transaction number.

## Read the letters and numbers

| Prefix | Meaning | Example |
| --- | --- | --- |
| A | Saved EEPROM bytes, addresses `00` through `FF` | `AR0205` reports stored format 05 |
| C | Controller registers and [button requests](Commands.md) | `CR0a65` gives feed trim input `65` |
| D | Auxiliary data from the controller | `DW0816` updates the D table |
| T | One periodic or event-driven [telemetry byte](Telemetry-fields.md) | `T0015` gives board temperature 21 °C on 2.06 |
| M, I | Other status messages | Preserve the payload. Its general meaning is unresolved. |

Requests use uppercase ASCII with no line ending. Reads have four characters, such as `CR08`. Writes have six, including a value. Firmware sends line feeds after responses and can use lowercase hex digits. The parser also accepts carriage returns. A physical T line carries a two-digit index and one two-digit byte. Older logs may combine two bytes into one seven-character T line.

Direction matters. An `AW` request from the computer asks to change saved data. An incoming `DW` line can appear spontaneously. The meaning of requests sent **to** D addresses remains unresolved.

## Look up a switch or sensor

| Read | How to interpret it |
| --- | --- |
| `CR01` | Local buttons. `00` none, `01` Off, `02` On, `04` Up, `08` Down |
| `CR02` | Set bits indicate `20` door open, `40` drawer open, `04` Fuel A. A clear fuel bit means Fuel B. `10` samples the feeder sensor and `01` samples the plate limit switch. |
| `CR03` | Output flags include the plate drive at `02` and pump command at `04`. Mechanical action needs separate evidence. |
| `CR04`, `CR05` | Board temperature byte and exhaust feedback count |
| `CR06` | Mask `04` set means thermostat contacts open. A jumper also reads closed. |
| `CR07` | Feeder interval code. Keep the raw byte. |
| `CR09`, `CR0A` | Fan and feed adjustment inputs, 0 to 255 |

For example, the 2.06 input recording went from `CR02=12` to `32` when the door opened. Only the `20` bit changed. A full-byte comparison to `20` would miss it.

## Recognize a bootloader recording

Both [bootloaders](Bootloaders.md) use binary messages at 9,600 baud. Stock identification shows a single reply byte `EB` after `EA`. When idle, OMF-BL v1.0 replies to identification requests with `B1 49 FF FF`. These are hexadecimal byte values. Two printed letters `EB` have a different encoding. Silence alone cannot identify a loader. See [connection problems](Connection-problems.md).

## Sources

- [J3 framing and serial rates](../docs/protocol/j3-protocol.md)
- [Command families and direction](../docs/protocol/serial-command-cheat-sheet.md)
- [Register map and hardware observations](../docs/protocol/register-map.md)
- [2.06 input and cooldown session](../research/live/2026-08-30-fw206-compatibility/live-qualification/README.md)
- [Response parser](../src/openmaxfire/protocol.py) and [profile matching](../src/openmaxfire/profiles.py)
- [Stock identification](../docs/reverse-engineering/bixcheck-downloader-protocol.md) and [OMF-BL v1.0 replies](../firmware/openmaxfire/README.md)

---

[All guides](Home.md)  /  **Signals and diagnostics**  /  Previous • [Telemetry fields](Telemetry-fields.md)  /  Next • [Control examples](Commands.md)
