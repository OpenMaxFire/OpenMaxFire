# It starts, then stops

**Note the time from On to shutdown and the exact lights.** A small flame with slowly blinking heat lights can mean the [thermostat is satisfied](Using-the-panel.md). A fan running after the flame goes out can be [normal cooldown](Normal-cycle.md).

If the hopper is unusually hot, smoke enters the room or unburned fuel piles up, [stop using the stove](Troubleshooting.md#smoke-or-overheating). Let it cool fully and unplug before inspection.

## About twelve minutes after startup

With **light 2**, the Model 115 manual points to two possibilities. The flame may have lost its fuel supply, or the controller may have missed the expected temperature rise.

| What happened | What to check |
| --- | --- |
| The flame faded as feeding stopped | [Fuel bridging, tube blockage or a feeder stall](Starting-problems.md#the-pot-stays-empty). If feed stops at the same time on every start, arrange service. |
| Fuel kept arriving and a flame was visible | Ask a technician to check the exhaust thermocouple and its two-wire [main-board J18 connection](Main-board.md) before replacing parts. |

## Airflow and the exhaust fan

- **2 and 3 together** warn of an empty hopper or possible blocked flue. If fuel is present, keep the stove off until the exhaust path and vent have been checked for obstruction.
- **3 alone** warns of excess heat in the exhaust system or hopper area. Stop use and have the cause investigated. The [main board](Main-board.md) also monitors a hopper temperature safety switch through J15.
- **6** indicates an exhaust-fan fault. Firmware 2.02, 2.06, 2.70 and 2.71 count speed pulses. The Model 115 manual shows [J10 for feedback and J13 for the motor](Main-board.md). A fan can spin while the signal is missing or too slow. Ask for a fan, sensor, wiring and [feedback](Signals.md) check.

A lazy yellow flame, rapidly darkening glass or excess ash can point to restricted air. Check [burn-pot holes, heat exchanger and vent maintenance](Maintenance.md) before considering any adjustment.

## Door or drawer warning

**4** points to the firebox door and **5** to the ash drawer. Both must latch. If the warning persists with everything shut, the [J11 switch harness](Panel-and-harnesses.md) or the latch alignment may need attention. Never bridge a switch. Keep the hopper lid closed during operation.

## The ash dump stops

An open drawer disables dumping. **7 alone** points to a mechanical fault. Hard fused ash called clinker can jam the paddle. If the mechanism binds or repeatedly stalls, leave it off and have the [drive, linkage and limit switch](Connector-directory.md) inspected. With other lights flashing alongside 7, use the [igniter chart](Fault-lights.md#several-lights).

## Sources

[Model 115 manual, Rev. A, printed pp. 22–23](../preservation/original/manuals/7346103.pdf#page=24) · [Factory symptom chart, pp. 29–30](../preservation/original/manuals/7346103.pdf#page=31) · [Service checks](../docs/guides/common-problems.md) · [Feedback signal evidence](../docs/hardware/maxfire-motherboard-pinout.md)

---

[All guides](Home.md)  /  **Troubleshooting**  /  Previous • [No power, fuel or flame](Starting-problems.md)  /  Next • [Serial problems](Connection-problems.md)
