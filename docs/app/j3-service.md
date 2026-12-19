# J3 firmware service

**Hardware status.** See [the local bench results](validation-20261218.md) for the tested OMF-BL version. The stock transfer and fault cases remain simulation results. Power interruption during a stock update can leave a mixed program capable of starting. An acknowledged update still needs independent readback.

> **Modifications are at your own risk.** To the extent permitted by law, OpenMaxFire is not responsible or liable for malfunctions, a bricked controller, stove damage, fire, injury or property damage caused by tampering with or modifying a stove, its wiring or its firmware. Read the [safety guidance](../../SAFETY.md).

Use J3 only on a cold, electrically isolated low-voltage fixture with no
mains or loads. Disconnect all power and USB before changing connections.
Keep PICkit target power off on a board. J3 serial data on PIC16F877A DIP
pins 25 and 26 is separate from J5 programming data and clock on pins 40
and 39. Neither pin separation nor a closed port proves isolation. Both
cables may stay attached if the fixture is qualified for both. Stop J3
traffic before PICkit operations. The PICkit can hold the PIC in reset.
Finish programmer operations and confirm reset is released before using J3.

## What can J3 do?

J3 can identify an idle bootloader during its startup window and send an application to it. All three loaders use 9,600 baud and 8N1 even when the running application uses a different speed. The application patch marker is a separate read available while the main program is running.

Identification cannot prove which individual stove is connected or confirm that the board is cool and stopped.
A full PICkit backup includes configuration and user IDs. A settings export alone contains no firmware.

| J3 operation | Stock | OMF-BL v1.0 | OMF-BL v1.1 |
| --- | --- | --- | --- |
| Identify | EA → EB | HELLO → B1 49 FF FF | HELLO → B1 4A FF FF |
| Application | 489 blocks, high byte first | 1,952 rows, low byte first | Same as v1.0 |
| Program readback | Unavailable | Unavailable | FFFD returns 16,384 bytes, low byte first |
| Confirmation | E7 and E4 per block, E4 on exit | Next address per row and whole-application CRC-32 | Same checks plus host comparison of all 8,192 words |
| Interrupted transfer | A partial program may start | Invalidated program stays in recovery | Same recovery and readback of damaged memory |

A v1.1 program backup requires two matching reads. The service checks a fresh read
against this backup before BEGIN and reads the entire program again after commit.
With a separate paired settings capture and a stock target that preserves the
settings, the service then verifies application identity and all 256 EEPROM
bytes with read commands only. This includes same-layout updates without
settings changes. A silent application leaves settings unverified. A program
read alone contains no settings. See the [service guide](service.md) for
settings pairing and restore modes.

**Stock J3 accepts verified stock applications only.** The service checks the complete application against the catalog before sending a probe. A version label or correct reset sequence alone is insufficient. OMF-BL can accept a complete custom program with a supported startup sequence. Neither transfer path accepts the emulator-only patch v1 as a stock or custom image. A successful CRC check cannot establish that a custom program operates a stove safely.

The service sends 7,808 logical program words. Both loaders relocate
the first four words into the startup slot. J3 cannot replace the resident
loader, configuration or device IDs.

**Update settings format** is on by default. For a [supported conversion](service.md#settings-and-supplied-files),
the stock loader receives additional E3 blocks at 2100–21FF, with one byte
per word, high byte zero. The service sends changed settings, format and checksum
in that order before ED. OMF-BL keeps EEPROM intact. After its startup
window, the service identifies the new application at its own baud, checks all
source settings, writes and reads back the changed fields and format,
requests checksum calculation and compares all 256 bytes. If the session began with a full PICkit backup,
a separate PICkit readback is required. Neither procedure is atomic.

## Startup after a full J5 backup

On a qualified fixture the PICkit can still hold the target in reset.
The integrated programmer does not request reset release. End PICkit
activity and use a separately qualified reset release or startup window.

A J3 update from a full J5 backup of **v1.1** starts with a separate
read-only check. Two 80 ms reads allow startup input to arrive before
sending anything. Only silence or a single `00 0A` fragment followed by
silence is accepted at this stage. The next HELLO must return exactly
`B1 4A FF FF`. The service closes that port, then opens the dedicated
transfer, checks the loader again and verifies the full source program
before BEGIN. Any unexpected byte during a reply stops the operation.
No transfer step searches for a valid response inside a longer sequence.
Files `j3-startup.jsonl` and `j3-loader.jsonl` record the two exchanges.

When an application check is required after an OMF commit, initial
CR00 readiness polling allows at most 16 requests with a 48-second
startup budget. This is a bound on starting another probe. A pending
serial request can still take time to finish. After readiness the host
checks the profile and reads all old settings before any migration.
The separate application trace is in `j3-application.jsonl`.

One read-only case has an additional allowance. For a paired J3 backup
and unchanged 2.71 settings, one missing AR reply can be requested a
second time. The limit is one extra request across the 256-byte scan.
Each request allows up to 24 frames. Both identities and every byte must
still match. A recovered address appears in the message and the result
journal as `settings_recovered_read`. Any further timeout stops verification.
This allowance never applies to migration or writes.

## What if identification fails?

The loader window is short. A booted application, a busy loader, a wrong port and a missed window can all prevent a match. Identification sends only probes, can leave stock waiting for a transfer and does not reset a running application. After an empty reply the adapter may repeat identification for about ten seconds. Only standalone detection tries both protocols. Programming probes exclusively for the loader selected by the verified backup. Buffered data, a partial response or a different loader stops the transfer before programming. A previous detection is never sufficient to authorize a write.

If programming has started, a missing reply can mean a completed write. The adapter stops on an ambiguous reply. It never replays program blocks, skips forward or sends a final exit after a failed block. Keep the backup and the transfer report. Treat the result as unverified until an independent full read has been compared. Additional firmware versions exist. Please [report an unsupported version](../../SUPPORT.md#report-unsupported-firmware) before sharing any identifying data.

## Reproduce the offline tests

From the repository root on Linux or macOS, run the following command with Python 3.11 or later.

```sh
PYTHONPATH=src:.:tests OPENMAXFIRE_J3_PIC_TESTS=1 python3 -m unittest -v test_j3_service test_omf_protocol
```

The packet tests exercise all four firmware versions and reject malformed replies. The optional PIC test starts with 2.02 and sends 2.71 to stock and v1.1. A third case sends a custom idle program through OMF-BL v1.1. Each case stops at application entry and compares all 8,192 program words and all 256 EEPROM bytes. The test uses queued serial bytes and a modeled flash operation. It cannot validate real cable timing, physical power loss, settings compatibility or combustion safety. The separate stock migration test transfers 2.02 to 2.06 with EEPROM blocks and checks the entire result.

[Stock protocol](../reverse-engineering/bixcheck-downloader-protocol.md) · [OMF-BL protocol](../../firmware/openmaxfire/README.md#omf1-wire-format) · [Adapter](../../src/openmaxfire/j3_service.py) · [Frame codec](../../src/openmaxfire/omf_protocol.py)
