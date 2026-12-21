# OpenMaxFire EEPROM evidence

[Start with the findings](../../docs/reverse-engineering/eeprom.md) · [Owner’s map](../../wiki/Settings-map.md) · [API field definitions](../../src/openmaxfire/configuration.py)

This directory maps the four archived MaxFire applications to their editor definitions and measured local behavior. The scripts run on synthetic copies in memory. They contain no live service workflow. Counts apply to the recovered versions, including both fuel banks. A different release can use the same address differently.

## Find an answer

| Question | Evidence |
| --- | --- |
| What is at A40, A9A or any other byte? | [1,024 byte positions](addresses.csv), sorted by firmware and address |
| Is this stored value used in operation? | [Reference audit](references/README.md), [reader sites](references/reads.csv) and [host reports](references/bixcheck/README.md) |
| Where is this setting read and what changed? | [293 named entries](settings.csv) and [11 with no measured effect](exceptions.csv) |
| What happens on 2.02? | [Format 04](fw04/README.md), [trim](fw04/trim.md), [field outputs](fw04/fields.csv) |
| What happens on 2.06? | [Format 05](fw05/README.md), [field outputs](fw05/fields.csv), [thermostat selection](core/README.md) |
| What differs between the two 07 builds? | [2.70 and 2.71](fw07/README.md) and [field outputs](fw07/fields.csv) |
| Which controls did the editors actually construct? | [BixCheck](bixcheck/README.md) and [comparison by field](bixcheck/comparison.csv) |
| Will an update preserve this value? | [Conversion rules](conversions/README.md), [16 pairs](conversions/fields.csv) and [64 routes](conversions/routes.csv) |
| Do write replies and checksums prove that data was saved? | [Reply and persistence tests](storage/README.md) and [bit sweep](core/README.md) |

## Read the evidence

A service read returns a stored value to the host. A control read supplies a value to a firmware calculation. The two operations have different instruction addresses. Program addresses are hexadecimal PIC word addresses. The field table keeps the original emulator result and a separate `firmware_use` column for the code review. The address table also gives the instruction for each control, checksum and header read. A blank control PC means the stock selection logic has no operating lookup for this position under the [documented assumptions](references/README.md). A shared flag byte can have a read even if its named bit makes no difference to the tested decision.

- **Local effect** means a measured register, branch or calculation changed in a selected fragment. Each row gives the condition. The classification includes conditional uses.
- **Read without local change** means a byte containing the named bit was read. Across the tested inputs, changing that bit did not affect the decision. These are the four restart flags.
- **No read seen** means the chosen control paths did not fetch that field. It may still affect checksum acceptance or be used in another state. This applies to six startup-time entries and the 2.06 thermostat entry.
- **Reserved** means identified as spare by the vendor. **Unassigned** is a covered byte without a mapped purpose. **Tail** is outside that application's checksum span. None is declared free space.

The four address maps account for 8 checksum locations, 4 format tags, 128 identity text positions, 52 explicit spare positions, 289 fuel bytes, 292 unassigned positions inside the checksum span and 251 outside it. These categories sum to 1,024. Four pairs of flags share bytes, so 289 fuel bytes hold 293 named entries. The mask column uses hex FF for a full field, 01 or 02 for the named bits, and FC for the remaining six bits to preserve. Whole-byte spare masks indicate preservation, not a write permission.

The direct tests cover 58 + 71 + 82 + 82 primary field sweeps. Each explores all 256 storage values, including values outside the editor domain. For flags the sweep varies the containing byte. Additional branch, invalid-data and timing controls overlap these cases. Do not interpret totals as independent trials on appliances.

## Rebuild the offline explorer

Use a complete checkout, Python 3.11 or newer and the project's normal Python dependencies. Run these commands from the repository root in a POSIX shell. The explorer embeds its data, works without a network and accepts no controller files.

```sh
export PYTHONPATH=src:tests:.
audit=reverse-engineering/eeprom
python3 -B "$audit/index.py" --check --html OpenMaxFire-EEPROM.html
```

Open the resulting HTML file, select the firmware and choose an address. Search by name, switch versions at the same position or filter for open questions. A green cell represents a measured effect. Amber takes priority if just one field in a shared byte has an open question.

## Reproduce the data

The [inventory and joins](index.py) check every firmware, address, mask and field against the public schema and the independently produced tables. The [SHA-256 manifest](SHA256SUMS.txt) covers the local audit sources and evidence files as UTF-8 text with LF endings. The manifest excludes itself and generated HTML. The audit uses the existing [firmware archive](../firmware/README.md), [PIC emulator](../../tools/pic14_emulator.py), [BixCheck data](../bixcheck/) and [vendor calculator reference](../../tests/fixtures/vendor-calculator.json). Original archives are unchanged.

For a fresh run, use a disposable checkout. The following commands regenerate outputs alongside their scripts or verify a checked-in result. Some sweeps take several minutes. Leave Python assertions enabled. The optional x86 form replay needs the dependency described in the [BixCheck notes](bixcheck/README.md).

```sh
export PYTHONPATH=src:tests:.
audit=reverse-engineering/eeprom
python3 -B "$audit/bixcheck/compare.py"
python3 -B "$audit/core/cells.py"
python3 -B "$audit/core/thermostat.py"
for step in audit conditions outputs trim
do
    python3 -B "$audit/fw04/$step.py" || exit 1
done
python3 -B "$audit/fw05/trace206.py"
python3 -B "$audit/fw05/check.py"
python3 -B "$audit/fw07/trace07.py"
python3 -B "$audit/fw07/controls07.py"
python3 -B "$audit/storage/audit.py" --check
python3 -B "$audit/storage/recheck.py" --check
python3 -B "$audit/storage/reply.py" --check
python3 -B "$audit/conversions/audit.py" --output "$audit/conversions"
python3 -B "$audit/references/references.py" --check
python3 -B "$audit/index.py" --check
```

The PIC tests use bounded entry states to separate arithmetic from missing peripherals and from checksum rejection. In particular, 2.02's service fixture uses the first application dispatch. The experiments cannot establish live timing, physical calibration, safe operating ranges, or the absence of a consumer in every possible state. No controller was programmed or operated during the audit.
