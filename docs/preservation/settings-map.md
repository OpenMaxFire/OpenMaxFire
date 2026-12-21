# EEPROM preservation and conversion

**Keep the original 256 bytes.** A valid checksum can coexist with a
different program, missing calibration, a layout mismatch or changes
outside the checksum span. No conversion replaces the original backup.

- [Look up a field across all four applications](field-crosswalk.csv).
  Each row is a setting name. Each filled version cell is one entry.
  A suffix such as `.1` means bit 1, counting from zero. A blank means
  that the named destination field is absent.
- [Look up an address across all four applications](address-crosswalk.csv).
  Each row is one physical EEPROM byte. The final column lists layouts
  whose checksum includes it. `stored` marks the two checksum bytes.
  A vertical bar separates controls sharing a byte.
- [Instruction, editor and conversion evidence](https://github.com/OpenMaxFire/OpenMaxFire/tree/4a00bab46719b27f1fc3ea4b9c0a20b7718c26a7/reverse-engineering/eeprom)
  supplies the underlying per-version records from [PR #7](https://github.com/OpenMaxFire/OpenMaxFire/pull/7).
  The two lookup files here pivot that public research by field and by
  address. Neither contains captured settings values.

## What each application expects

| Application | Format | Named controls A + B | Demonstrated local effect | Checksum input, inclusive | Unchecked tail |
| --- | --- | ---: | ---: | --- | --- |
| 2.02 | 04 | 29 + 29 | 58 | A02–A69 | A6A–AFF |
| 2.06 | 05 | 35 + 36 | 68 | A02–A9A | A9B–AFF |
| 2.70 | 07 | 41 + 41 | 78 | A02–AFF | None |
| 2.71 | 07 | 41 + 41 | 78 | A02–AFF | None |

The 82 cross-version rows give **293 named entries**. The address view
covers **1,024 positions** across four applications. These include 289
fuel bytes, 128 identity bytes, 52 reserved bytes, 292 unassigned bytes,
251 tail bytes, four format bytes and eight checksum bytes. Four flag
locations each hold two fields, which explains the difference between
289 fuel positions and 293 named entries.

A00 and A01 hold the high and low bytes of the checksum. Starting at
zero, add each input byte modulo 65,536 and rotate the 16-bit result left
by one bit after each addition, including the last. Use the **stored**
layout for diagnosis and the **destination** layout for a planned result.
The host treats a zero checksum as unusable. An unknown format does not
authorize guessing the span. Compare all 256 bytes after checking the sum.

A02 holds the layout. Preserve A03–A0A for the controller identifier,
A0B–A12 for the date, A13–A22 for the model and A23–A2F for reserved
identity-area bytes. Preserve unknown and spare bits at their positions
where the destination has no assignment. A matching identifier alone
does not prove that two files came from the same chip.

## Eleven fields that are easy to lose

| Versions | Positions | Entries | Observed behavior and preservation rule |
| --- | --- | ---: | --- |
| 2.06, 2.70 and 2.71 | A5A and A8A | 6 | Named startup-time fields. The tested calculations used A5B and A8B instead. Preserve these values in their own slots. Do not replace them with igniter timing. |
| 2.06 | A9A | 1 | Final checksum input. No operating lookup was found. Preserve a valid 05 value on a 05 reinstall. |
| 2.70 and 2.71 | A6E.1 and A9E.1 | 4 | The byte is read. Changing bit 1 did not change either tested restart decision. Preserve it separately from trim bit 0 and the six high bits. |

All eleven participate in checksum and conversion accounting. A local
effect was observed for the other 282 entries. The result describes
tested code paths. It cannot certify useful operating ranges or guarantee
the absence of every other possible consumer.

**Do not rely on the disable-automatic-restart flag to prevent restart.**
The tested 07 code reduced the input to zero or one before masking it
with two. Both results are zero. The corresponding trim-mode bit still
affects the tested trim decisions.

### Format 05 thermostat interpretation

BixCheck 5.0.21 names Fuel B thermostat heat level at A9A, but the
replayed editor and initializer skip that last entry. The 2.06 path
tested with a thermostat request used level 1 regardless of A9A.
The checksum changed with each of 256 possible byte values. Varying A9B
had no effect on that sum. Nineteen modeled starts showed no requirement
for FF to accept the checksum. This supersedes the earlier assumption
that 05 crossings needed a fixed sentinel for acceptance.

On 07 the thermostat control **is active** at A9A. Never treat the
archived 05 value FF as a valid 07 thermostat level. When crossing
between 05 and 07, record one dropped source meaning and one separately
initialized target meaning, even if the two raw values happen to match.
Entering 05 uses the archived 2.06 default for a new slot. Entering 07
uses the destination calculator. The historical reason for FF and actual
controller calibration remain open.

### When addresses and labels mislead

- A40 stores Fuel A ash increment level 1 on 04 and fan level 1 on 05
  and 07. A5B stores Fuel B feed level 7 on 04 and Fuel A igniter
  timing on 05 and 07. Read from an immutable source image before
  writing the destination. A sequential in-place copy can overwrite
  another field yet still produce a valid checksum.
- A4C and A69 affect timing in 2.02. Moving the named settings into the
  later layout does not reproduce that operating effect. Preserve the
  backup and flag changes in interpretation for calibration review.
- The three studied Factory Checkout implementations queried the Fuel A
  convection points twice. The Fuel B line can therefore display Fuel A
  values. Verify A98 and A99 independently on the applicable layouts.
- 2.70 and 2.71 both use 07 but scale a lean-burn input differently.
  A matched synthetic case produced thresholds of 0 and 8. A byte-exact
  conversion cannot guarantee identical behavior.

## Model 115 mapping

Cells give **retained / initialized / dropped** named entries. Each row
accounts for every source setting. Each column accounts for every target
setting. A dropped item remains recoverable in the original file.

| From ↓ / to → | 2.02 | 2.06 | 2.70 | 2.71 |
| --- | ---: | ---: | ---: | ---: |
| 2.02 | 58/0/0 | 58/13/0 | 58/24/0 | 58/24/0 |
| 2.06 | 58/0/13 | 71/0/0 | 70/12/1 | 70/12/1 |
| 2.70 | 58/0/24 | 70/1/12 | 82/0/0 | 82/0/0 |
| 2.71 | 58/0/24 | 70/1/12 | 82/0/0 | 82/0/0 |

Of the 1,259 actions in the reference matrix, 1,085 copy a field, 87
initialize one and 87 record a loss. The six same-layout paths retain
the complete source when no edits are requested. New fields use the
paired template only when the source has no compatible equivalent.
The Model 115 automatic reference uses the archived 2.06 additions or
the appropriate 5.5.00 or 5.5.01 calculator with the documented bank
choices. Preserve matching controls. Do not substitute an arbitrary
factory EEPROM, another controller's settings or a default chosen from
the format number alone.

**Route matters.** The reference study compared 64 ways to use one
intermediate release. Of these, 36 had identical final bit origins,
19 could differ in named fields and nine differed only outside the final
named settings. Entering 07 through 2.70 before moving to 2.71 can retain
four earlier lean-burn defaults. Downgrading 07 → 04 reuses six dropped
controls' locations for other purposes. Eighteen more entries can survive
as inactive bits in 16 bytes. Returning to 07 initializes all 24 again.
A 04 round trip can change up to 45 tail addresses without changing its
checksum. See the [route comparisons](https://github.com/OpenMaxFire/OpenMaxFire/blob/4a00bab46719b27f1fc3ea4b9c0a20b7718c26a7/reverse-engineering/eeprom/conversions/README.md).

### Independent check against Preview 11

The documentation review compared the packaged mapper with a separate
implementation using the research field actions, addresses and masks.
For each pair the reference began with the complete source, assigned
the target format, copied fields from the unchanged source and initialized
missing fields from the supplied target template. It recomputed the sum
separately and compared every byte. Source and destination field sets
were checked against the research inventory, including each individual
flag. No two masks in the same layout overlapped.

All **80 offline comparisons** passed. Each of the 16 pairs used a saved
source and four in-memory variants. The variants set the reserved identity
bytes, exception-bearing bytes where present and final byte to one of
00, 55, AA or FF hex before recalculating the test checksum. All six
same-layout paths preserved all 256 bytes for every input. This tests
mapping with supplied templates. It does not independently validate
automatic template selection, operating ranges or hardware behavior.

For physical evidence and interrupted changes see
[qualification and recovery](qualification.md) and
[Preview 11 installations](../app/preview-bench-20261220.md).
