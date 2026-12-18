# Did the button request work?

**Look for a new reading after the request.** A reply can echo a button press even if the stove’s state stays the same. The OpenMaxFire app allows button presses in **Simulation**. Its connected mode supports reads only.

## Try one step up

Start a fresh 2.06 simulator. No cable or stove is needed.

- **Desktop.** Open [OpenMaxFire](OpenMaxFire.md), confirm **Simulator**, then choose **Overview**. Read **Current heat** and **Heat level**. Both start at 4. Press **+** once.
- **[Command line](Command-line.md).** Start `python -m openmaxfire --profile 2.06 shell`. Enter the lines below in the same shell so the simulator keeps its state.

```text
read CR02
heat
up
heat
exit
```

The first read returns `0x10` in this app demo. The heat display moves from 4 selected to 5 selected. The demo also updates current heat to 5 on the next poll while the thermostat calls for heat.

### What went across the simulated connection?

| Message | Meaning |
| --- | --- |
| PC `CR02` → controller `CR0210` | Read the switch inputs. The feeder sensor bit is set. |
| Controller `T0943` and `T1403` | Running at 4, selected 4 |
| PC `CW0E14` → controller `CW0e14` | Simulated Up request and echo |
| Controller `T1404` | New selection 5 confirms one step up |
| Next app poll `T0944` | The app simulator now reports operating level 5 |

These are selected messages from a simulator audit. A physical controller can respond on a different schedule. [Serial protocol](Serial-protocol.md) explains how to separate the replies.

### Same request in Python

The basic [Python simulator](Python-API.md) changes the selection and leaves operating heat where it was. This lets you test software that must distinguish requested heat from current heat.

```python
from openmaxfire import ControllerSession, execute_control

with ControllerSession.simulated("fw206-format05", allow_writes=True) as stove:
    print(f"{stove.read_register(0x02):02X}")  # CR02, basic simulator returns 00
    result = execute_control(stove, "up", authorize=True)
    print(result.outcome.value, result.before.target_heat_level,
          result.after.target_heat_level, result.after.current_heat_level)
    # verified 4 5 4
```

## Match each button to its evidence

These encodings are for reading [saved traffic](Logging.md). The app uses the same four panel actions across the preserved 2.x profiles.

| App action | Shell | Request seen in a log | Evidence used by the simulation |
| --- | --- | --- | --- |
| Start stove | `start` | `CW0E12` | Two successive startup, operating or ramp observations. Actual ignition still needs evidence. |
| Stop stove | `stop` | `CW0E11` | Two shutdown observations show acceptance. Two consecutive Off observations confirm Off. |
| + | `up` | `CW0E14` | Selected level rises by exactly one |
| − | `down` | `CW0E18` | Selected level falls by exactly one |
| Choose level 6 | `heat 6` | Zero or more Up or Down requests | Confirm each step and recalculate from the new selection |

Use `T0B` for selection and `T0C` for state on 2.02. Use `T14` and `T09` respectively on later versions. If heat is 4 and selection is already 6, choosing 6 sends zero presses. `CR01` reads local buttons. `CR0E` reads part of the controller identity.

**Replay evidence.** In a 2.06 recording the first Stop request was followed by repeated Prefill readings. A later request was followed by Cooldown. Only a separate recording confirmed Off. Missing or contradictory readings leave the result uncertain. The executor does not automatically resend the request.

Saved settings use [EEPROM data formats](Data-formats.md). Direct tests of fans, igniters and motors belong to [Checkout](Checkout.md). Firmware transfers use a separate [bootloader protocol](Bootloaders.md).

## Sources

- [Command outcomes and observation rules](../docs/api/control.md)
- [Recorded control attempts](../docs/reverse-engineering/control-replay.md)
- [App walkthrough](../docs/app/README.md), [app simulator](../src/openmaxfire/app/demo.py) and [basic simulator](../src/openmaxfire/simulator.py)
- [BixCheck controller commands](../docs/protocol/controller-writes.md)

---

[All guides](Home.md)  /  **Signals and diagnostics**  /  Previous • [Serial messages](Serial-protocol.md)  /  Next • [Factory Checkout](Checkout.md)
