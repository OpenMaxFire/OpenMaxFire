# Which lights are flashing?

**Match the complete flashing pattern.** Count the eight lamps from left to right on the [front panel](../preservation/original/photos/front-control-panel.jpg). Record which ones flash together before resetting. If smoke or overheating is present, [address that first](Troubleshooting.md#smoke-or-overheating).

**One light** · [1](#light-1) · [2](#light-2) · [3](#light-3) · [4](#light-4) · [5](#light-5) · [6](#light-6) · [7](#light-7) · [8](#light-8)

**Several lights** · [2 + 3](#lights-2-and-3) · [7 + 1](#lights-7-and-1) · [7 + 2](#lights-7-and-2) · [7 + 1 + 2](#lights-7-1-and-2) · [7 + 1 + 2 + 3](#lights-7-1-2-and-3)

The meanings below come from the **Model 115 manual, Rev. A**. When the selected heat lights slowly blink together and the stove maintains a low flame, check [thermostat demand](Using-the-panel.md). If the pattern is unclear, save a video and seek service.

## One light

### Light 1

**Power interruption during operation.** Record any outage. Check for [a safe restart](Starting-problems.md) after power is stable. Frequent interruptions need investigation.

### Light 2

**Operating temperature was not reached.** Check whether fuel arrived and a flame appeared. A flame that goes out after [about twelve minutes](Unexpected-shutdown.md#about-twelve-minutes-after-startup) also points to heat sensing.

### Light 3

**Exhaust or hopper area overheating.** Stop use. Have the exhaust path, airflow and fuel delivery checked before returning the stove to service.

### Light 4

**Firebox door open.** Check that the door is latched. More than about a minute open causes shutdown. A persistent warning with the door closed needs a [latch and switch check](Unexpected-shutdown.md#door-or-drawer-warning).

### Light 5

**Ash drawer open.** Fully seat and latch it. An open drawer prevents startup and ash dumping. More than about twenty minutes open causes shutdown.

### Light 6

**Exhaust fan failure.** Stop use and arrange service, even if the fan spins. The controller also watches [speed feedback at J10](Unexpected-shutdown.md#airflow-and-the-exhaust-fan).

### Light 7

**Fire-pot mechanical fault.** A hard ash deposit can jam the [paddle or drive](Unexpected-shutdown.md#the-ash-dump-stops). Never force it. Let the stove cool fully and unplug it before inspection.

### Light 8

**Feeder-wheel failure.** A jam or missing [wheel feedback](Starting-problems.md#the-pot-stays-empty) can interrupt feeding. Keep hands and tools away from the powered feeder.

## Several lights

### Lights 2 and 3

**Empty hopper or possibly blocked flue.** Check the fuel supply once cold. If fuel remains, treat [exhaust obstruction](Unexpected-shutdown.md#airflow-and-the-exhaust-fan) as a possibility. Keep the stove off until the cause is resolved.

### Lights 7 and 1

**Left igniter failure.** Cold starts may take longer. Have the [ignition system](Auxiliary-board.md) serviced.

### Lights 7 and 2

**Right igniter failure.** Cold starts may take longer. Arrange [igniter service](Auxiliary-board.md).

### Lights 7, 1 and 2

**Both igniters failed.** Automatic starting is unavailable. Stop start attempts and arrange service.

### Lights 7, 1, 2 and 3

**Internal fault, possibly electrical in the ignition system.** This is the manual’s “7 & 1–3” entry. Disconnect power if safe and contact a qualified technician. Do not restart.

## When software shows something different

The physical chart describes the panel. Firmware 2.02 uses a flashing indicator field that can briefly read zero between flashes. Later versions use different [signals](Signals.md). Keep the original pattern with your service notes.

## Sources

[Factory chart, printed p. 23](../preservation/original/manuals/7346103.pdf#page=25) · [OpenMaxFire owner checks](../docs/guides/fault-lights.md) · [Recorded and inferred indicator meanings](../docs/protocol/faults.md)

---

[All guides](Home.md)  /  **Troubleshooting**  /  Previous • [Start with a symptom](Troubleshooting.md)  /  Next • [No power, fuel or flame](Starting-problems.md)
