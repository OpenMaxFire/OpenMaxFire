# How the stove decides what to do next

The firmware keeps track of **what the stove is doing now** separately from **what heat level you asked for**. It can remember level 6 while starting, moving between levels or cooling down.

## Follow one cycle

```text
Power returns → initialization → cooldown → Off
                                              ↓ start request
                 Prefill → Started → Starting → Ignited
                                                  ↓
             Ash dump ← Operating level ↔ Ramping
                 └───────────────────────────┘
Active stage → shutdown or fault → cooldown → Off
```

This is a simplified route through the code. A ramp can also lead into an ash dump. The firmware can return from the dump to ramping. A startup attempt can end in cooldown before reaching a running level.

| Stage | What changes | What to look at |
| --- | --- | --- |
| Initialization and cooldown | The application sets up its inputs, timing and outputs. A fan can run before normal operation. | [Normal cycle](Normal-cycle.md) and fan feedback |
| Startup | The program sequences fuel delivery and ignition. | Prefill followed by ignition status and an exhaust temperature trend |
| Operating | The selected fuel bank and level determine which fan, feed and ash settings the firmware reads. | Current level, requested level, thermostat and [fuel tables](Settings-map.md) |
| Ramping | The controller transitions between conditions. | A requested level alone cannot confirm that heat output has reached it. |
| Ash dump | The burn drive cycles. | Drive movement and the limit switch are different observations. See [light 7](Fault-lights.md). |
| Shutdown | The program reduces output and cools the stove. | Wait for shutdown to finish. A displayed Off can precede zero fan feedback. |

## A fan runs at power-up. Is that a fault?

On one 2.06 controller, the power-up cooldown timer explained **about 14 minutes 38 seconds** before Off. That is a measured example with specific inputs. The Model 115 manual describes roughly **30 minutes** of fan operation after a normal shutdown. The starting conditions differ. Neither figure is a universal timeout or proof the stove is cold.

## Decode a recording

Read T0C on 2.02, T09 on 2.06 and later 2.x. The table uses hexadecimal after ignoring bit 7.

| Value | Meaning |
| --- | --- |
| 10–1F / 20–2F | Cooldown / Off families |
| 30 / 31 / 32 / 33 | Prefill / Started / Starting / Ignited |
| 34–37 | Startup error in the BixCheck decoder |
| 40–47 / 48–4F | Running levels 1–8 / thermostat indication at levels 1–8 |
| 50–5F / 60–6F | Ramping / ash dump |

For example, `T0943` means level 4 on 2.06. `T0953` means ramping. Reading the last digit alone would give a misleading level. Keep unclassified states raw. [Read both heat levels](Signals.md).

## Sources

[State transitions and timing](../docs/reverse-engineering/operating-state-machine.md) · [Recorded control windows](../docs/reverse-engineering/control-replay.md) · [Owner manual notes](../docs/manuals/maxfire-owner-manual-2020866-rev-a.md)

---

[All guides](Home.md)  /  **Bixby software**  /  Previous • [Memory and startup](Memory-and-startup.md)  /  Next • [BixCheck versions](BixCheck.md)
