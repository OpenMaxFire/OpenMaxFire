# Remote buttons and selection arithmetic

All four preserved 2.x applications change the selected level by one when
their arithmetic routine runs with a single direction bit. UP at level 8
leaves the selection at 8. DOWN at level 1 leaves it at 1.

The [offline tests](../../tests/test_control_firmware.py) cover 16 serial
dispatch cases and 64 independent selection calculations. From the repository
root with OpenMaxFire installed, run

```sh
python -m unittest discover -s tests -p "test_control_firmware.py"
```

## Serial dispatch

The [PIC14 emulator](../../tools/pic14_emulator.py) boots each application with
synthetic EEPROM until its first state dispatch. Firmware 2.02 uses the
existing cold/off fixture at that point (`4C=20`) because the emulator cannot
advance its timed startup loop. Each request starts from an independent clone.
The test calls `encode_remote_button` and queues the six bytes through the
emulated UART. The application parses OFF `CW0E11`, ON `CW0E12`, UP `CW0E14`
and DOWN `CW0E18`.

| Firmware | CW0E handler | Common exit | Button RAM | Selection RAM |
| --- | --- | --- | --- | --- |
| [2.02](../../reverse-engineering/firmware/2.02/disassembly/Bixby_0202_260827_PICkit_portable_disassembly.asm#L4447-L4453) | 1155 | 115D | 51 | 5C |
| [2.06](../../reverse-engineering/firmware/2.06/disassembly/Bixby_02060021_Downloader_portable_disassembly.asm#L4360-L4366) | 1104 | 113D | 52 | 5D |
| [2.70](../../reverse-engineering/firmware/2.70/disassembly/Bixby_0270_070206_portable_disassembly.asm#L4610-L4616) | 11FE | 1232 | 52 | 5D |
| [2.71](../../reverse-engineering/firmware/2.71/disassembly/Bixby_0271_080315_portable_disassembly.asm#L4573-L4579) | 11D8 | 120C | 52 | 5D |

All 16 requests reach the handler and exit silently. The handler stores the
button byte and sets bit 7 of the selection byte. The three selection bits
still encode level 1 at exit. EEPROM stays unchanged.

The test then tries two independent continuations from each UP handler exit.
In one, `CR01` returns `CR0100` while button RAM still holds `14`. In the
other, an immediate DOWN replaces `14` with `18` before a level change is
visible. A panel read cannot confirm remote acceptance. Check fresh selection
telemetry before sending another step. These traces establish no physical
timing bound.

## Reproducing the calculation

For both directions and all eight starting levels, each case starts a fresh
emulator clone with bank and page zero. The test supplies the button byte
directly in RAM, holds the operating state at `4C=43` (level 4), and sets
selection bit 7 as a marker. The three low bits encode the selected level
minus one.

The table gives hexadecimal program word addresses. Each range includes
its first and last instructions. The last column gives the instruction
that reads the selected byte for the periodic sender.

| Image and listing | Button RAM | Selection RAM | Arithmetic | Following counter and comparison | Sender |
| --- | --- | --- | --- | --- | --- |
| [2.02](../../reverse-engineering/firmware/2.02/disassembly/Bixby_0202_260827_PICkit_portable_disassembly.asm#L321-L352) | 51 | 5C | 0137–0146 | 0147–0156 | 0E23 → T0B |
| [2.06](../../reverse-engineering/firmware/2.06/disassembly/Bixby_02060021_Downloader_portable_disassembly.asm#L273-L302) | 52 | 5D | 0107–0115 | 0116–0124 | 0DD9 → T14 |
| [2.70](../../reverse-engineering/firmware/2.70/disassembly/Bixby_0270_070206_portable_disassembly.asm#L247-L276) | 52 | 5D | 00ED–00FB | 00FC–010A | 0E9D → T14 |
| [2.71](../../reverse-engineering/firmware/2.71/disassembly/Bixby_0271_080315_portable_disassembly.asm#L247-L276) | 52 | 5D | 00ED–00FB | 00FC–010A | 0E83 → T14 |

The test checks the entire selection byte immediately after arithmetic.
The following comparison sets bit 4 when the selected and operating codes
differ. The fixture starts with bit 4 clear. A match skips the set instruction.
The test then forces the selection sender and passes its output through
`MonitorState`. Firmware 2.02 masks out the flags in T0B. Later T14 senders
retain them. For example, with the marker set, UP from 3 yields `T1483`
and UP from 4 yields `T1494`. The decoded selections are 4 and 5.

## Evidence limits

The serial test establishes that the parser stored a request. Entry at the
arithmetic instruction bypasses serial reception, dispatch and button
timing. Forcing a telemetry slot also bypasses scheduling.
These cases cannot establish that a controller accepted a command, emitted
a timely update or reached the selected operating level. The [2.02 physical
recording](live-fw202-format04.md#normal-control) covers a separate startup
sequence with limited observations.
