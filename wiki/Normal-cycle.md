# What does a normal cycle look like?

**Expect a delay before the flame settles and another after you press Off.** In a normal shutdown, leave power connected so the fans can finish cooling the heater.

## Model 115 timeline

| Stage | What you may see or hear |
| --- | --- |
| Power connected | The exhaust fan can start before you press On. It clears residual combustion gases. |
| On and startup | The pot clears and fuel begins feeding. Ignition usually takes **3–7 minutes**. |
| Flame settling | Full stability can take **up to 20 minutes**. Stop if raw fuel piles up or [smoke enters the room](Troubleshooting.md#smoke-or-overheating). |
| Running | Heat changes gradually. [Thermostat demand](Using-the-panel.md) can lower output. The stove periodically moves ash into the drawer. |
| Off | Allow **3–10 minutes** for the flame to go out. Keep the doors closed. |
| Cooldown | The convection blower and exhaust fan can run for **about 30 minutes** after shutdown. Wait for complete cooling before maintenance. |

## My fan stopped sooner

The Rev. A manual also quotes about 30 minutes for the exhaust fan at plug-in. OpenMaxFire recorded about **14 minutes 38 seconds** for a **power-up** cooldown on firmware 2.06. That measurement applies to that controller and starting condition. It gives no guarantee of how long a hot stove will take to cool.

## After a power interruption

Rev. A says a brief outage under about ten seconds can return the stove to its previous heat level. A longer outage requires a restart and can leave [light 1 flashing](Fault-lights.md#light-1). Stay clear of moving parts when power returns. If the fire went out or fuel accumulated, check [starting problems](Starting-problems.md) before trying again.

For a stop around twelve minutes with light 2, see [unexpected shutdown](Unexpected-shutdown.md). For the controller’s interpretation of these stages, see [operating states](Operating-states.md).

## Sources

[Model 115 manual, Rev. A, printed pp. 22–23](../preservation/original/manuals/7346103.pdf#page=24) · [Firmware 2.06 timing and recorded observations](../docs/reverse-engineering/operating-state-machine.md)

---

[All guides](Home.md)  /  **The MaxFire**  /  Previous • [Panel controls](Using-the-panel.md)  /  Next • [Cleaning schedule](Maintenance.md)
