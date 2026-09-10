# Minimal J3 service/loader cable checkpoint

Snapshot: 2026-09-09
Status: **selected optocoupler-based prototype remains a design; a separate
owner-built isolator/plain-diode cable passed UART checks but failed the
unintended-reset test; neither reset nor flashing is qualified**

## September 9 bench update

The [preserved session report](../../research/live/2026-09-09-isolated-cable/README.md)
records successful 2.06/05/21 communication with the owner's reported isolator
installed and J5-1 disconnected. The connected green-RTS#/plain-diode reset
branch caused restarts during serial/USB activity; J5-1 removal restored
communication. The exact built isolator model, position, supplies, and diode
orientation were not established. **This was not the VOL618A circuit below.**

Software now requests RTS/DTR inactive before open, but no scoped release or
partial-power qualification was performed. The owner subsequently disconnected
the stove. Physical flashing remains disabled; the completed rehearsal and
481-block transfer tests were simulations only. The design-specific open
items below are not resolved by those software tests.

## Product decision

The first OpenMaxFire hardware experiment is now the minimal J3 service/loader
cable, not the combined UART/PICkit adapter and not the full replacement
controller.

The selected circuit has exactly two active devices:

- `ADuM1201` for one isolated UART channel in each direction; and
- `VOL618A-3X001T` for isolated FTDI RTS# to MCLR pull-down.

The cable provides J3 UART service and deterministic reset only. It uses
main-board J5 pin 2 as target power and J5 pin 1 as the MCLR tap, but it has no
PICkit or ICSP function.

## Decisions already made

- Keep the existing genuine FTDI `TTL-232R-5V-WE` external.
- Use the ordered ADuM1201-class module for the first bench prototype.
- Use bare chips, not breakout modules, on the eventual tiny PCB.
- Keep FTDI and target grounds isolated.
- Power ADuM side 1 from FTDI red/black.
- Power ADuM side 2 from main-board J5-2 and target ground from J3-4.
- J3-3 was owner-confirmed +5 V on September 7. Leave it disconnected for this
  candidate until its available-current and protected-load behavior are qualified.
- Route FTDI green RTS# through the optocoupler LED circuit.
- Let the optocoupler transistor pull J5-1/MCLR low through `100 ohm` only.
- Include a normally removed physical `RESET ARM` jumper.
- Do not connect J5-3, J5-4, or J5-5 in the minimum baseline.
- Preserve the combined J3/J5 adapter and full controller as separate later
  options.

## Current parts state

- The owner reports that small ADuM1201-class breakout modules were ordered.
- The exact IC suffix, module maker, module schematic, and pinout have not been
  preserved in the repository.
- `ADuM1201ARZ` is the current bare-chip Rev A candidate, not a frozen purchase
  authorization.
- `VOL618A-3X001T` is the selected reset optocoupler; possession/purchase has not
  been confirmed.
- The exact J3 and main-board J5 mating connector families remain unidentified.

## Open electrical facts

- Main-board J5-1=MCLR/VPP and J5-2=VDD have one documented continuity pass;
  repeat measurement is still required.
- J5-2 powered voltage and available current have not been recorded.
- The actual controller MCLR pull-up, RC network, reset-low current, and release
  timing have not been measured at J5-1.
- ADuM1201 asymmetric-power backfeed and output behavior have not been measured
  in this circuit.
- With ADuM side 1 at 5 V, its guaranteed 3.5 V input-high threshold does not
  overlap the FTDI cable's documented 3.2 V minimum high output. The exact pair
  may work at its actual near-zero load, but production DC margin is unresolved.
- FTDI RTS# voltage, polarity, plug-in state, and port-open/close transitions
  have not been scoped with the exact cable.
- The ordered breakout's decoupling and isolation layout are unknown.

## Exact next session

1. Photograph both sides of the received ADuM1201 module, including every
   marking and pin label, and preserve the purchase link if available.
2. With the controller fully unpowered, repeat J5-1/J5-2/J5-3 continuity and
   verify the square-pad pin-1 orientation.
3. On an electrically safe, unloaded spare-controller bench, measure J5-2 VDD
   and J3-4/J5-3 ground relationship.
4. Power the module on two independent 5 V bench domains and confirm the exact
   TX/RX direction before attaching J3.
5. Build the optocoupler reset branch off-target and verify that RTS# low turns
   the transistor on while host and target grounds remain open-circuit.
6. Attach the spare controller, scope MCLR, and verify reset thresholds and
   release behavior with no UART traffic.
7. Prove ordinary `CR00` communication, then begin the staged zero-write
   `EA/EB -> ED/E4` qualification.

Do not design the production PCB until steps 1-6 have produced preserved
measurements. Do not send `E3` during this phase.

## Branch point after testing

- **If partial-power and reset tests pass:** capture the two-chip bare-component
  schematic and lay out the tiny Rev A cable PCB.
- **If UART works but partial-power tests fail:** keep the optocoupler reset
  result and move to the combined service adapter's buffer/supervisor design.
- **If the exact UART pair works but worst-case logic margin cannot be proven:**
  treat P0 as evidence only and select a lower host-side supply or a different
  isolator for a released schematic.
- **If MCLR reset works but loader entry remains unreliable:** retain the cable
  as an isolated J3 monitor/control adapter and investigate reset-to-`EA` timing.
- **If the module pinout or isolation construction is uncertain:** do not attach
  it; replace it with a traceable bare-device prototype.

The controlling design is [README.md](README.md), with pin-level wiring in
[docs/ELECTRICAL_DESIGN.md](docs/ELECTRICAL_DESIGN.md).
