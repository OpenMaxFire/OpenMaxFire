# Experimental PIC16F877A emulation

## Purpose

`tools/pic14_emulator.py` provides a deterministic offline execution harness
for the preserved firmware. It was built because a full PIC simulator was not
available in the analysis environment and static disassembly alone could not
prove that independently reconstructed receive/transmit paths joined into a
complete exchange.

This is not an appliance simulator. It cannot model combustion or prove that a
command is safe on physical hardware.

## Implemented model

The harness implements all 35 baseline/mid-range instructions used by these
PIC14 images, including:

- banked direct and indirect file-register access;
- STATUS flags, PCL/PCLATH paging, computed jumps, and the eight-level stack;
- calls, returns, interrupt entry, and `RETFIE`;
- UART RCREG/PIR1 receive and TXREG transmit behavior;
- program image and internal data-EEPROM loading from validated Intel HEX or a
  caller-supplied 256-byte fixture;
- separate GPIO input levels, output latches, and TRIS direction masks;
- deterministic 10-bit ADC inputs with PIC left/right result justification;
- handler-scoped direct/indirect RAM/SFR access traces and watchpoints; and
- minimal Timer0/Timer1/Timer2, EEPROM-read, and I²C completion behavior needed
  to traverse the firmware.

Tight `DECFSZ`/`GOTO`-self software-delay loops are fast-forwarded while keeping
their terminal register state. I²C reads return a fixed synthetic value so
startup can complete. These choices make protocol exploration practical but
mean timing and hardware-state conclusions are invalid.

## Probe results

| Image | Injected bytes | Actual firmware TX | Result |
| --- | --- | --- | --- |
| 2.02 PICkit/application | ASCII `CR00` | `43 52 30 30 30 30 0A` (`CR0000` + LF) | Completed from the bounded cold/off fixture |
| 2.06 Downloader | ASCII `CR00` | `43 52 30 30 30 30 0A` (`CR0000` + LF) | Completed |
| 2.70 embedded | ASCII `CR00` | `43 52 30 30 30 30 0A` | Completed |
| 2.71 embedded | ASCII `CR00` | `43 52 30 30 30 30 0A` | Completed |
| 2.06 PICkit/service | raw `EA` at reset | `EB` | Completed in 43 modeled instructions |

For all four application generations, the emulator:

1. follows the real reset vector and startup code;
2. executes the firmware's UART interrupt path to consume each request byte;
3. reaches the real `C`/`R` parser and CR00 handler;
4. executes the real ASCII-hex formatter; and
5. captures the real TXREG writes.

That is strong independent support for request length, response structure, the
CR00 constant, and LF termination. Those application-framing findings now also
have live 2.02 and 2.06 evidence. The CPU harness confirms the bootloader's
`EA`/`EB` identify path independently; physical loader evidence remains bounded
by the separately documented failed-session and fixture-safety constraints.

The exhaustive pass now reaches all 58 real CR handlers and all 58 shared
response-formatter paths: CR00-CR0C in 2.02 and CR00-CR0E in each later
application. It also completes every `AR00`-`ARFF` read on every generation:
all 1,024 results match the injected, checksum-valid synthetic internal-EEPROM
fixture. The firmware formatter emits lowercase hexadecimal letters
(`CR0A`→`CR0a00`), which the host parser accepts.

Synthetic GPIO/ADC differentials plus BixCheck's Checkout masks identify RD1
as the firebox-door input (`CR02.5`), RD4 as ash drawer (`CR02.6`), RB4 as
thermostat (`CR06.2`), AN3 as fan potentiometer (`CR09`), and AN4 as feed
potentiometer (`CR0A`). Static scanner reconstruction maps the active-low
front-panel button bank into `CR01`, burn-drive limit switch into `CR02.0`, and
fuel selector into `CR02.2` (`1`=Fuel A/corn, `0`=Fuel B/wood). See the
[exhaustive pass report](emulator-deep-pass.md) for selectors and evidence
levels.

## Reproducing

```bash
python tools/pic14_emulator.py project --repo-root .
```

The command writes per-image JSON summaries, UART/peripheral event CSVs, and
the final 1,024-instruction trace window under
`reverse-engineering/firmware/emulation/`. It also regenerates the exhaustive
CR, handler-access, watchpoint, GPIO, ADC, and EEPROM evidence under the `deep/`
subdirectory.

To probe a standalone image without changing it:

```bash
python tools/pic14_emulator.py probe path/to/image.hex --bytes 43523030
```

## Explicit limitations

- No voltage levels, oscillator tolerance, baud timing, cable polarity, or
  physical pinout is modeled.
- GPIO and ADC inputs are synthetic values; their electrical behavior, external
  RD3 multiplexer, switches, fans, motors, igniters, flame dynamics, and safety
  behavior are not modeled.
- Timer and I²C behavior is synthetic and not cycle-accurate.
- The 2.02 fixture stops at its first state dispatch and seeds the
  live-observed `0x20` Off state because the lightweight model does not yet
  advance its synchronous CCP1 actuator-initialization wait.
- This instruction-level CPU harness does not emulate the bootloader's Flash
  program/erase path. The separate protocol-level loader simulator models the
  recovered row behavior without claiming CPU-cycle or physical validation.
- A passing trace is evidence about software control flow, not permission to
  send writes to a stove.
