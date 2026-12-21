# Settings, backups and calibration

Use the full JSON backup for restoration. Use a BixCheck text report to
compare the settings it actually contains. Even an exact report match can
hide a difference elsewhere in the 256 EEPROM bytes.

**The configuration executor is simulator-only.** None of the calculated
values are operating recommendations. The only physical change established
by archived evidence is a checksum repair on one 2.06 controller. General
settings changes, recovery after power loss and safe stove operation still
need independent hardware verification.

| Firmware | Format | Matched BixCheck | Named fuel settings | Editable in simulation | Checksum range |
| --- | --- | --- | ---: | ---: | --- |
| 2.02 | 04 | Unknown | 58 | 58 | A02–A69 |
| 2.06 | 05 | 5.0.21 | 71 | 70 | A02–A9A |
| 2.70 | 07 | 5.5.00 | 82 | 82 | A02–AFF |
| 2.71 | 07 | 5.5.01 | 82 | 82 | A02–AFF |

The counts exclude identity, format and spare fields. Two pairs of format-07
flags share addresses, so the 82 adjustments occupy 80 bytes.

## Field names and behavior

A field may be editable in an offline image even when a particular
application ignores it. The [firmware audit](../reverse-engineering/eeprom.md)
distinguishes a named field, an editor control, a read and a measured effect.
For example, the normal 5.0.21 Fuel Monitor creates 70 controls. Its final
table entry is absent from the form. On the two 07 versions the restart
checkbox changes bit 1 in storage, but the two tested decisions do not
distinguish that bit. Retain unknown bits during edits.

## Try the workflows offline

With the package installed, run these from the repository root.

```sh
python examples/replay_configuration.py
python examples/simulate_configuration.py --profile fw206-format05
python examples/simulate_configuration.py --profile fw202-format04 --json
```

[Replay](../../examples/replay_configuration.py) checks ten archived
captures. The two 2.02 captures agree. All three initial 2.06 captures have
a stored checksum of D168. The predicted checksum-only change to 576B matches
five later captures including a cold boot. All other 254 bytes agree across
all eight 2.06 captures. These are repeated observations of one controller.

[Simulation](../../examples/simulate_configuration.py) edits both banks,
verifies the result, restores all bytes, interrupts a second edit and
recovers after reopening a session. It writes files under a unique folder
and prints the path. Pass `--directory` with an existing parent to keep
those files somewhere durable. The synthetic changes only exercise the API.

## Read and compare

```python
from pathlib import Path
from openmaxfire import load_eeprom_backup, configuration_schema, plan_configuration_update

capture = Path("research/live/2026-09-09-isolated-cable/eeprom-01.json")
backup = load_eeprom_backup(capture)
profile = backup.identity.profile
image = backup.image
assert profile and image.validate(profile).valid
print(backup.sha256, image.decoded()["fuel_b.thermostat_heat_level"])
fields = configuration_schema(image.data_format).by_name
print(fields["fuel_b.thermostat_heat_level"].writable)  # False for 2.06

# In-memory comparison on a copy of the archived image.
plan = plan_configuration_update(image, {"fuel_a.fan.level_1": 71}, profile)
for change in image.diff(plan.target):
    print(change.to_dict())
```

Use `session.configuration_backup_document()` and
`save_json_document(document, path)` to save a v1 capture. The writer syncs
the file and by default refuses to overwrite an existing path.
`load_eeprom_backup(path)` rejects duplicate JSON keys, inconsistent identity
or diagnostics, a missing byte or disagreement between the address map and
raw hex. `parse_eeprom_backup(document)` accepts an already parsed mapping.
New captures include SHA-256 over all 256 bytes. For historical v1 captures
without a digest the reader computes it on import. A locally computed hash
cannot authenticate a source or detect changes made before the first hash.

A valid file can faithfully record a bad controller checksum. Inspection
remains available. Check `image.validate(profile)` before use. Ordinary
editing and restore plans require a valid starting image. Independent
evidence for the data is essential before considering
`plan_checksum_repair(image, profile)`. It asks the emulated firmware to
recompute the checksum and never changes any settings.

## Edit policy

- [Format 04](../reverse-engineering/configuration04.md) exposes two banks of
  29 fields from PIC address traces. Their 0–255 raw byte range describes
  storage. A matching vendor editor, its limits and calculator remain unknown.
- In format 05 the archived Fuel B thermostat byte A9A reads FF. The vendor
  calculator skips it. The [reference audit](../../reverse-engineering/eeprom/references/format05/README.md)
  identifies it as the last checksum input and found no operating lookup.
  The API preserves it as read-only. The [checksum study](../preservation/settings-map.md#format-05-thermostat-interpretation)
  found no requirement to store FF. Format 07 uses the same address for an
  active thermostat setting that needs separate initialization.
- The [BixCheck manual](../../preservation/original/manuals/1394047.pdf)
  gives a 0–100% ash dump target on page 9. Edits on 05 and 07 use that
  limit even though the 5.5 metadata permits a byte. Existing values survive
  unrelated changes.
- When either convection point changes, the 25% point must be at most 130
  and the 100% point at least 40 higher. Edit the pair together as needed.
  The API uses raw points. A conversion to degrees remains unverified.
  [Boundary tests](../../tests/test_configuration_workflow.py) run both banks
  through PIC word addresses 0C41–0C75 on 2.06, 0CB0–0CD5 on 2.70 and
  0D02–0D27 on 2.71. The firmware clamps the effective values. The editor
  rejects changes that would require clamping.
- A displayed value can have several raw encodings. An unchanged value
  preserves its original bytes. On 07, only masks 01 and 02 can change in
  A6E and A9E. A diff names only the flags that changed.
- Identity and reserved bytes A02–A2F, unmapped locations, and unsupported
  bits are protected in both directions. Supplying
  `allow_identity_changes=True` to the ordinary restore planner is refused.
  The low-level `with_edits(allow_identity=True)` option enables in-memory
  string previews only. It cannot authorize identity writes.

## Calculate, preview and export

```python
from openmaxfire import (
    CalibrationSelection, calculate_fuel_preset, preview_quickcal, quickcal_settings,
    format_configuration_report, parse_configuration_report, compare_configuration_report,
)
from datetime import datetime

# Continue from the 2.06 capture above.
fuel_b = calculate_fuel_preset(image, profile, "B", CalibrationSelection.defaults("B"))
print(fuel_b.labels, fuel_b.changes)
forms = preview_quickcal(image, profile, quickcal_settings(model=0))
print(forms.fuel_a.changes, forms.fuel_b.changes, forms.format_impact)
text = format_configuration_report(image, profile, run_date=datetime.now())
report = parse_configuration_report(text, profile=profile)
assert compare_configuration_report(report, image, profile) == {}
```

[Fuel calculators](../reverse-engineering/calibration-calculator.md) use
zero-based selections from `calibration_choices(profile)`. The same fuel
index 2 means 2% ash biomass in 5.0.21 and 5.5.00 and Wheat in 5.5.01.
[Independent x86 emulation](../reverse-engineering/calculator-validation.md)
matched 28,080 displayed values across 720 cases. Some inputs are synthetic,
including a wheel selection whose availability in the UI is uncertain.

[QuickCal](../reverse-engineering/individualization.md) returns independent
previews relative to one baseline. A caller can select settings from
`forms.fuel_a.values` and `forms.fuel_b.values` for a new edit plan.
`preview_individualization` and `preview_format_impact` are separate. The
5.5 Format workflow requests a full zero pass, including reserved areas.
The library exposes no format executor or identity write plan.

[Report layouts](../reverse-engineering/configuration-reports.md) differ
between Monitor and the grouped loader. The 5.5 Monitor format covers all 82
settings. Grouped reports cover 70 and use an OpenMaxFire title. A native
5.0.21 Monitor writer has not been located. Report units can differ from
editor units. Use `read_configuration_report` and
`write_configuration_report` for text files and compare only reported fields.
For 2.02 use the native backup, decoded fields and diffs.

## Restore and recover

1. Use `preflight_configuration_restore(current, backup, profile)` for a
   list of all conflicts. A backup needs an exact source profile. The
   two format-07 pairings cannot exchange backups. A standalone byte dump
   lacks this provenance. Unknown or placeholder serial numbers cannot
   establish that two captures came from the same physical board.
2. Inspect `plan_configuration_restore(current, backup, profile).to_dict()`.
   A plan describes changes, hashes, operations and the readback contract.
   The executor rebuilds its operations from the images before use.
3. On a write-enabled simulator only, call
   `execute_configuration_plan(session, plan, authorize=True, backup_path=path)`.
   Supply a fresh path. The default is a retained temporary folder subject
   to system cleanup. A no-op requires no write permission or backup.
   Execution is exclusive with normal control and Checkout output tests.
4. Before writing, the runner checks identity and reads all 256 bytes,
   publishes and reopens a backup, then checks the controller again.
   Each changed settings byte is read back individually. The firmware
   recomputes A00/A01 last. The runner compares a fresh 256-byte image,
   checksum and identity. Simulator memory can veto a misleading injected
   response. It cannot replace the protocol reads.
5. A cancellation callback may stop the operation. Check `outcome`,
   `backup_path` and `recovery_required`. An uncertain write stops further
   changes. No retry or rollback runs automatically.
6. Reopen the simulator, read a fresh image, reload the **original** saved
   file and call `plan_saved_recovery(observed, backup, profile)`. If the
   original plan is still available, use
   `plan_configuration_recovery(observed, backup, interrupted, profile)`.
   Recovery accepts only a prefix of that exact edit or restore, with old
   or new checksum bytes. It undoes the changes in reverse order so another
   interruption leaves a shorter prefix. Keep the original file until full
   verification. A different image requires investigation. Checksum repair
   uses its own separate workflow.

## Independent firmware checks

From a full checkout with the package installed, run the additional checks.

```sh
python -m tools.verify_settings_fields
python -m tools.verify_configuration
```

The [field sweep](../../tools/verify_settings_fields.py) independently
checks 66,150 single-setting cases and 4,080 additional flag cases, plus
3,080 invalid inputs. The [PIC test](../../tools/verify_configuration.py)
changes every editable adjustment, verifies each echo and readback, executes
the firmware checksum routine and restores the original bytes. The inputs
are saved 2.02 and 2.06 data and synthetic 2.70 and 2.71 data.

The 2.06, 2.70 and 2.71 checks run continuously through both passes. A long
2.02 sequence stalls at the CCP1 wait at 0C3E in the peripheral model. For
that version each pass starts with a cold/off dispatch seed. The eight
32-byte readback batches start from the same post-checksum snapshot.
This covers every address. Continuous 2.02 timing, real power interruption,
wear, persistence and physical adjustment effects remain open.
