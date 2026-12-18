# Architecture

I’m working on two parts of OpenMaxFire. The service tool runs on your computer. The planned ESP32 controller would stay with the stove.

## Cross-platform service tool

The [0.14 app](app/README.md) has three interfaces on one Python library.
`openmaxfire desktop` runs a Tk window. `openmaxfire gui` serves bundled
assets on loopback and checks a session token. `openmaxfire shell` keeps
one interactive CLI session. Each client uses the
[workspace](../src/openmaxfire/app/workspace.py) to choose a simulator or
a read-only serial connection. Application controls run in simulation.
The separate [research CLI](cli/cross-platform-service-tool.md) retains its
own explicit policies for low-level experiments.
Its long-term scope includes serial communication, stove identification,
telemetry, remote control, fuel/hardware configuration, calibration,
blocked-flue and lean-burn monitoring, thermostat/auto-restart settings,
trim-pot modes, configuration readback/write/format, logging, factory Checkout,
debug tools, firmware identification, bootloader communication, firmware
flashing, and post-flash calibration.

Dangerous service functions must remain visibly separated from normal monitoring and control.

The portable architecture has five boundaries:

- `protocol`: OS-independent request encoding, response parsing, register
  interpretation, conversions, and checksums;
- `client`: bounded request/response matching, identity, read-only A-space
  acquisition, and verified simulation workflows;
- `transport`: pyserial port enumeration and 8N1 I/O across COM, `/dev/tty*`,
  and `/dev/cu.*` names, plus exact JSONL traffic recording;
- `profiles/models`: firmware-specific register, telemetry, fault, and evidence
  semantics exposed as immutable application-facing state;
- `cli`: user-facing safety gates and durable artifacts.

No protocol or safety decision may depend on a Windows or POSIX device-name
shape. Platform-specific packaging is a thin delivery layer over the same
tested Python library. The Linux/macOS PTY virtual endpoint is an optional lab
adapter, not part of the portable protocol core.

The [portable bundle](../downloads/README.md) requires a Python interpreter
and carries the app resources and serial library. The [bootloader study](../research/bootloader/README.md)
has its own offline frame codec and emulator. It has no route to the service
app's serial transport. The factory update protocol and OMF1 are distinct.

Fault and state decoding follow the same boundary. Firmware-2.02/data-format-04
uses a temporal `T08` flashing-indicator bitmap and T0C operating state, while
later BixCheck layouts expose raw `T13` alarm state plus T09 operating state.
These meanings belong in the profile-aware API; CLI, GUI, and Home Assistant
clients must consume that model instead of maintaining separate tables.

## Permanent ESP32/ESPHome controller

The permanent appliance-adjacent controller gets only the reliable everyday subset:

- read-only telemetry and faults
- current and target heat level
- start, stop, up, and down
- command acknowledgement and state verification
- Home Assistant entities

It does not replace BixCheck's calibration, Checkout, raw-write, memory-format, or firmware-flash functions.

The current two-board hardware candidate and its unresolved validation gates are
documented in [Candidate permanent-controller hardware](hardware/permanent-controller-candidate.md).

## Failure model

The factory stove controller owns combustion and appliance safety. OpenMaxFire observes and requests actions.

- Loss of Home Assistant must not disable the stove.
- Loss of Wi-Fi, MQTT, or Ethernet must not disable the stove.
- Loss or removal of the ESP32 must not disable the front panel and must transfer the thermostat input to the physical backup thermostat path.
- A stale or ambiguous connection must block new remote commands.
- A transmitted command is not successful until the resulting stove state is read back.
- Firmware/configuration writes are never part of ordinary automation.

For whole-house coordination, the pellet stove and backup heat source retain independent thermostat behavior. If automation disappears, both may temporarily call for heat, but neither is made dependent on the other for basic operation.
