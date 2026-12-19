# OpenMaxFire application patch v1

**Emulator prototype for the MaxFire 110 and 115.** The patch adds a version
marker and a guarded way to enter the existing OMF1 startup window. Only the
PIC emulator can supply the final cold confirmation. **No physical controller
can use this prototype to request recovery.** No installer or flashable
application image is provided.

The [app](../../../docs/app/README.md) can check the marker. The app does
not send recovery requests or install patches. A normal power cycle still
starts the bootloader first.

> **Modify your stove at your own risk.** To the extent permitted by law,
> OpenMaxFire is not responsible or liable for malfunctions, a bricked controller,
> stove damage, fire, injury or property damage caused by tampering with or
> modifying a stove, its wiring or its firmware. Read [SAFETY.md](../../../SAFETY.md).
>
> Some Bixby firmware releases are missing from the archive. To request
> support, [email contact@openmaxfire.com](mailto:contact@openmaxfire.com) or
> [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml)
> with the model and version. Keep serial numbers private.

## Check the patch version

Select **Check firmware patch** under Diagnostics, or run `openmaxfire check-patch`.
Use `openmaxfire --json check-patch` for structured output. In a portable
installation, replace `openmaxfire` with `python3 OpenMaxFire.pyz`.

| CRF0 | CRF1 | Meaning |
| --- | --- | --- |
| 00 | 00 | No marker. The four stock programs and the default app simulator give this result. |
| 4F | A1 | OpenMaxFire application patch v1. |
| 4F | A2–AF | Unrecognized revision. The low nibble is the version number. |
| Other, partial or missing | | Unknown. Check the two replies before drawing conclusions. |

The marker uses two previously generic zero reads. The app reads them only
on request. It keeps the original Bixby version and format identifiers.
A marker is a software label. It cannot identify OMF1, prove image integrity,
show that a controller is safe to interrupt or grant write access.

## How the guard works

1. The [PIC code](guard.asm) handles the reserved write slot. On 2.02 the
   patch adds a branch from the unsupported-write path. On the other versions
   it replaces the [stock reset handler](../../../docs/reverse-engineering/bootloader.md#why-the-software-reset-is-unreliable)
   that looped with interrupts disabled. The old key returns to the dispatcher.
2. The guard briefly masks interrupts for a consistent snapshot. It checks
   the original argument characters, the high address digit in the circular
   receive buffer, the decoded index and the unread byte count. This catches
   tested cases where the stock parser reuses a previous nibble.
3. The PIC requires the exact Off byte (20 hex), zero fan demands and exhaust
   feedback, a refreshed tachometer, feeder inhibit, no pending start or panel
   input, no alarm, no igniter current, and inactive monitored outputs.
   Test ranges are **1–6 raw thermocouple points and 1–21 board counts**.
   Zero, a high reading or an out-of-range byte blocks entry. These narrow
   ranges exercise the logic with synthetic data. They are **not calibrated
   cold thresholds** and the board temperature does not measure the firebox.
4. A [virtual instrument](../../../tools/omf_patch_fixture.py) requires four
   consecutive observations with fresh ADC and tach readings, no rising
   temperature, quiet outputs and an independent simulated cold reference.
   It also checks additional fault flags, pending serial activity, EEPROM
   activity and the return stack. Four observation ticks are a test sequence,
   not a real cooldown duration.
5. The test CPU presents that result on a single read of bit 7 of the
   five-bit PCLATH register. The real PIC has no such input. The normal PIC
   emulator also denies entry without the instrument. The instrument never
   rewrites a branch, changes the PC or substitutes a bootloader response.
6. On refusal, the guard restores the interrupt state and returns through the
   stock command exit. On a qualified test, it stops the receiver and branches
   through the unchanged reset vector. This is a **warm branch**. It does
   not reset the peripherals, GPIO latches or stack like power removal.
   OMF1 validates the application and opens its usual finite update window.
   Without an update, the valid program starts again. The request itself
   writes neither flash nor EEPROM.

### Why Off is insufficient

The recorded 2.06 controller still had exhaust fan feedback after reporting
Off. The recovered 2.02 cooldown comparison can admit Off after a timeout
even with high thermocouple points. The later code also tests the sensor.
A skipped conversion can leave a plausible old reading. See the
[measurement experiments](../../../tools/omf_patch_sensors.py) and
[telemetry units](../../../docs/reverse-engineering/telemetry-conversions.md).

A physical implementation would need independently verified cold measurements,
sensor failure and freshness checks, a measured dwell time, actuator and fan
feedback, and safe output behavior throughout the warm transition. No amount
of simulated time establishes those physical conditions.

## Size and placement

| Application | Histories | Changed program words | Read hook | Request code |
| --- | ---: | ---: | --- | --- |
| 2.02 | 1 | 90 | 116F | 1097 to 17BD |
| 2.06 | 2 | 88 | 114F | 110B |
| 2.70 | 2 | 88 | 1244 | 1205 |
| 2.71 | 2 | 88 | 121E | 11DF |

Addresses are hexadecimal PIC word addresses. The overlay occupies 91 or 89
positions. One word already matches the intended value in each image.
The shared read handler and guard use 17F3–17FF and 1E5F–1E7F. The application
contains 7,808 words. OMF1 still has its entire 384-word reservation. The
application digest changes, so the emulator generates a matching OMF1 validity
record. The resident loader, reset stub, relocated startup and EEPROM stay
unchanged.

The [builder](../../../tools/omf_patch.py) accepts only the seven authenticated
[logical layouts](../../../tools/omf_images.py). The two base images are PICkit
reads. Five layouts model inherited words after sparse updates. Some candidate
locations still contain older instructions. The [control-flow check](../../../tools/omf_reachability.py)
follows reset and interrupt paths, branches, call returns and bounded tables.
It assumes a valid stack and normal indirect writes. This does not establish
that the space is unused as data or safe on an unknown board.

## What passed in the emulator?

Seven layouts cover four firmware versions and the different contents left
behind by earlier updates. The [report](verification.json) records results
for each layout. The PIC tests and the independent loader tests use different
emulators.

| PIC16F877A check | Result per layout |
| --- | --- |
| Read the version | Both marker bytes matched. The other 254 controller replies and all 256 EEPROM replies matched stock. |
| Use ordinary controls | 24 completed comparisons matched. Two more matched up to the emulator limit. |
| Compare telemetry | All forced slots matched, 22 on 2.02, 30 on 2.06 and 2.70, and 31 on 2.71. |
| Request recovery with a bad state, temperature, output or other disqualifier | The PIC code rejected 759 cases before asking for the simulated cold signal. |
| Remove or invalidate the extra cold evidence | The test instrument denied 25 cases. |
| Vary interrupt timing | Recovery stayed blocked across 65 Timer2 offsets. |
| Provide the simulated cold signal and let the update window expire | OMF1 replied and the application restarted with the same identity, patch version and settings. |
| Restore the original application through the warm update window | The marker disappeared, the application identity and settings stayed intact, and all 8,192 program words matched the expected image with OMF1 installed. |

The initial 2.70 run exposed a timing problem. Timer2 could change the state
byte from A0 to 20 hex while the request argument was being checked. The PIC
now masks interrupts before inspecting inputs. The instrument separately
discards its observations if it sees a non-idle state before the final check.

The C loader tests covered all 49 pairs of patched images, seven stock
application upgrades and seven returns to stock with OMF1 still installed.
In 56 interrupted transfers, OMF1 stayed in recovery until a full resend
succeeded. Seven incorrect application checksums were rejected. Seven
post-update bit flips prevented startup.

## Reproduce offline

Use the repository checkout with its preserved corpus, Python 3.11+, gpasm
from gputils and a C99 compiler. Run from the repository root on Linux.

```sh
export PYTHONPATH=src:.
python3 -m tools.verify_omf_patch --jobs 4 --report /tmp/patch-check.json
python3 -m unittest discover -s tests -p 'test_*patch*.py'
```

The [verification report](verification.json) separates application execution,
synthetic sensor checks and the independent C loader matrix. No serial port
or programmer is used. The Python test starts at the physical reset vector,
executes OMF1, checks the application identity, sends the simulated request
and checks the binary loader reply. It then follows two paths from the same
processor state. One waits for the application to restart. The other sends
the original application without resetting the PIC, checks every reply and
write address, and repeats the identity and marker checks after startup.
The 2.02 fixture seeds Off at the first state dispatch
after handoff because the emulator lacks the required CCP1 event.

The differential tests compare all 256 controller reads and 256 EEPROM reads,
ordinary controls and telemetry slots with the originals. The two marker
replies are intentional differences. Unsupported reads took 6–73 extra
emulator steps on 2.02 and 6–8 on the later versions.
CW05 and CW0A reach the same 50,000-step limit in both builds. Matching those
partial traces does not prove actuator completion. The separate C interpreter
compares all 8,192 program words and stops at application entry. It does not
model combustion or a voltage collapse during a flash pulse.
