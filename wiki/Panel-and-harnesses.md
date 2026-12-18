# Front panel, ribbons and switches

**The eight lights and four buttons use main J7.** The ribbon between the two boards uses **main J2 and auxiliary J3**. The two knobs marked Exhaust Fan and Feed Rate use **main J8**.

![MaxFire front panel with On and Off on the left, eight indicator lights below the Bixby name and two arrows on the right.](../preservation/original/photos/front-control-panel.jpg)

For the buttons and heat levels, see [using the panel](Using-the-panel.md). If lights are blinking, start with [fault patterns](Fault-lights.md).

## Which flat cable is which?

![Installed boards in serial 5215. At the top left a wide light ribbon enters main J7. At right a dark ribbon enters auxiliary J3. Main J11 is the large plug in between.](../preservation/original/photos/serial-5215-installed-controller/1000000399.jpg)

| Cable on serial 5215 | Main 9067-0604 end | Other end |
| --- | --- | --- |
| Wide light ribbon rising out of the picture | **J7**, long white row across the top | Control panel with On, Off, Up, Down and eight lights |
| Dark ribbon with a red edge, visible on the small board | **J2**, double row at left of the PIC, hidden here. See [bare board](../preservation/original/photos/serial-5215-bare-controller/component-side-full.jpg) | **J3** on the [auxiliary board](Auxiliary-board.md) |
| Narrow light cable from the adjuster plate | **J8**, right of the red indicator | [Two trim knobs](../preservation/original/photos/serial-5215-installed-controller/1000000400.jpg) |

**Why do some notes say J2 for the panel?** An earlier project summary mixed up the two ribbons. Trace the line labeled “Control Panel” in Model 115 Figure 37 to J7, then follow J2 to the smaller board’s J3. The original 9067-0404 drawing also labels J7 at the buttons and lights. [Photo 0396](../preservation/original/photos/serial-5215-installed-controller/1000000396.jpg) shows the J7 ribbon installed. Cable colors describe this photo only.

## What does the switch harness carry?

Main **J11** is the large white 15-position plug in the upper right of the [main board](Main-board.md). Figure 37 shows four switch pairs. The table gives their meanings in [software readings](Signals.md). A bit such as `CR02.5` means bit 5 of reading `CR02`.

| Switch on J11 | What software sees | Evidence |
| --- | --- | --- |
| Fuel selector | `CR02.2` · 1 = A, corn · 0 = B, wood | Observed on 5215. Manual shows open = A, closed = B |
| Fire door | `CR02.5` · 1 = open · 0 = closed | Observed on 5215 |
| Ash drawer | `CR02.6` · 1 = open · 0 = closed | Observed on 5215 |
| Burner limit, also called the burn drive switch | `CR02.0` · plate position feedback | Firmware and drawing agree on the role. Physical open/closed interpretation still uncertain |

The hopper temperature safety switch is on **J15** with the feed and burn drive circuits. It is separate from the drawer and burner limit switches. Never bypass a switch to clear a warning.

## Other readings you may recognize

| Control or sensor | What the reading means |
| --- | --- |
| Thermostat, main J6 | `CR06.2` is 1 for open, 0 for closed. This reports the contact state. |
| Panel, main J7 | `CR01` reports a button press. Off, Up, Down and idle were observed. On comes from the firmware analysis. |
| Trim knobs, main J8 | `CR09` is exhaust trim and `CR0A` is feed trim. These are knob positions. |
| Exhaust fan speed sensor, main J10 in the manual | `CR05` counts pulses. The [later display](Telemetry-fields.md) multiplies the count by 24 for rpm. Independent speed measurement is still needed. |
| Feeder wheel sensor, main J9 on the 0404 drawing | `CR02.4` is the instantaneous signal. `CR07` records a cycle measurement. The physical 0604 connector still needs confirmation. |

An open-door reading with the door closed is a symptom to investigate. It does not locate the fault in the latch, switch, harness or controller. See [troubleshooting](Troubleshooting.md). Let shutdown finish, cool and unplug before access. Do not test live wiring.

## Sources

[Model 115 manual, Figure 37, printed p. 31](../preservation/original/manuals/7346103.pdf#page=33) · [Original 9067-0404 drawing](../preservation/original/diagrams/maxfire-mother-board-pinout.jpg) · [Installed photo record](../docs/hardware/installed-controller-photographs.md) · [Signal analysis and earlier ribbon summary](../docs/hardware/maxfire-motherboard-pinout.md) · [Firmware 2.02 observations](../docs/reverse-engineering/live-fw202-format04.md)

---

[All guides](Home.md)  /  **Hardware**  /  Previous • [Auxiliary board](Auxiliary-board.md)  /  Next • [J3 and J5](J3-and-J5.md)
