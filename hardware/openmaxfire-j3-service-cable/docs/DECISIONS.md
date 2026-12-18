# Minimal J3 service/loader cable decision record

Status: P0 decisions through 2026-09-10

## D-001 — keep the minimum cable as the first hardware proof

**Decision:** test the smallest J3-only cable before the combined J3/J5 adapter
or full controller.

**Reason:** the immediate questions are isolated UART integrity and repeatable
manual-reset loader entry. PICkit pass-through, ESP32, thermostat, and permanent
power do not answer them.

## D-002 — preserve multiple hardware options

**Decision:** P0 is an additional prototype, not a replacement for the combined
adapter or full controller.

**Reason:** minimum component count trades away target power supervision,
automatic reset, installed-service safety, and onboard ICSP recovery.

## D-003 — retain the genuine external FTDI

**Decision:** use the existing `TTL-232R-5V-WE` instead of adding a USB/UART
bridge.

**Reason:** its TX/RX path already worked directly at 9,600 baud. P0 changes
only the electrical isolation between that known adapter and J3.

## D-004 — use the received ADuM1201 breakout for P0

**Decision:** wire the one-channel-each-direction breakout by its `VDD1`,
`VOA`, `VIB`, `GND1` and `VDD2`, `VIA`, `VOB`, `GND2` labels.

**Reason:** its channel directions match the bidirectional J3 UART and the part
supports independently powered domains.

**Limit:** the exact suffix, module source, asymmetric-power behavior, barrier
layout, and worst-case 5 V logic margin remain unresolved. A later bare-chip
board is conditional on P0 evidence.

## D-005 — power the target side from J3-3

**Decision:** connect J3-3 to `VDD2` and J3-4 to `GND2` for the assembled P0
cable.

**Evidence:** the owner measured **4.95 VDC from J3-3 to J3-4** on 2026-09-10.

**Limit:** this supersedes the earlier provisional J5-2 supply plan only for the
present bench prototype. The spot voltage does not prove source impedance,
available current, ramp behavior, or appliance-safety classification.

## D-006 — reject direct RTS/diode reset

**Decision:** remove the FTDI green RTS#-through-diode connection to
J5-1/MCLR and do not retry it with a different software polarity.

**Evidence:** the target reset when the serial port opened, closed, or changed
state, producing more problems rather than deterministic loader entry.

**Reason:** modem-control outputs can transition outside the intended loader
sequence. A diode cannot distinguish an intentional reset from enumeration or
driver state changes and does not preserve the system isolation boundary.

## D-007 — use manual reset for P0

**Decision:** reset is a physical operator action while one exclusive serial
handle stays open. The software never asserts DTR, RTS, BREAK, or `CW0FC4`.

**Reason:** this removes the observed control-line failure mode while retaining
the new target-powered UART isolation. It also keeps the zero-write experiment
focused on whether the loader can be caught reliably after a genuine reset.

An isolated, open-collector optocoupler with a physical arm link remains a
future option. It is not required for P0 and cannot be added without a separate
failure-state qualification.

## D-008 — make P0 truly J3-only

**Decision:** the active cable has no J5 contacts, PICkit connector, MCLR/VPP,
PGD, or PGC connection.

**Reason:** every additional service branch adds a misconnection and transient
path. External PICkit recovery remains a separate, disconnected bench setup.

## D-009 — physically park FTDI control wires

**Decision:** green RTS# and brown CTS# are individually disconnected and
insulated.

**Reason:** the serial layer configures DTR/RTS inactive before open, but USB
drivers can still glitch outputs during enumeration, open, close, or removal.
Physical disconnection is the safety boundary.

## D-010 — qualify without programming first

**Decision:** the initial test sends only `EA`, requires `EB`, sends `ED`, and
requires `E4`. The rehearsal executor has no `E3` call site.

The prototype writer verifies one fresh rehearsal in its own session.
It requires the expected loader traffic, passive application return, unchanged
identity and unchanged EEPROM. Repeated entries measure reliability but do
not test programming or eliminate the need for independent recovery.

## D-011 — make full flashing a separate prototype command

**Decision:** generic `flash` remains planning-only. `bench-flash` is the only
manual-reset physical writer and is intentionally difficult to arm.

It requires:

- exact image authentication and a legal one-version forward transition;
- stable identity and two equal full-EEPROM reads;
- one verified zero-write rehearsal in the new session;
- validation of earlier evidence against the same cable, target and image if
  the operator supplies `--qualification`;
- tested external PICkit recovery;
- an active host sleep inhibitor;
- exact version/hash, target-held, and final E3 release phrases; and
- a durable recovery marker, journal, byte audit, and preserved rescue image
  before the first possible `E3`.

This is expendable-hardware research, not consumer release qualification.

## D-012 — accept P0 application UART and advance only to rehearsal

**Decision:** accept the preserved 2.06/05/21 identity, ten monitor cycles, and
two matching checksum-valid EEPROM backups as the P0 application-communication
gate. Advance next to exactly one manual-reset zero-write rehearsal.

**Limit:** this result does not qualify target-off behavior, loader entry,
programming, or installed-appliance use. The current sequential image is the
2.70 Downloader (481 blocks), not the earlier 2.06 image.
