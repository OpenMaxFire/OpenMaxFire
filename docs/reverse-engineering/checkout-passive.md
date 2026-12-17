# BixCheck verification and passive Checkout tests

The three [preserved programs](../../preservation/original/vendor-packages/)
matched the hashes in [the analyzer](../../tools/analyze_bixcheck.py).
This review used static disassembly and offline data. Addresses below are
hexadecimal Windows virtual addresses. Test numbers follow the
[factory report order](../bixcheck/checkout-tests.md).

## Verification, tests 1–3

The dialog checks communication, then format, then checksum. It reads
CR08 twice and CR0B–CR0E before transferring the configuration. It also
sends a [telemetry suppression write](../protocol/controller-writes.md).
The read-only API should omit the write.

| Evidence | 5.0.21 | 5.5.00 and 5.5.01 |
| --- | --- | --- |
| Suppression write and initial identity reads | 4066F4–40688D | 406789–40691D |
| Test 1 checks for 256 EEPROM responses and retries once if short | 4068C6–406900 | 406956–406990 |
| Test 3 reads cached A02, requests CR08 twice more and checks the final C08 buffer | 406929–406A2D | 4069B9–406ABD |
| Test 2 compares the stored word with the C08-selected calculation | 406A9A–406AE2 | 406B2A–406B72 |
| Final link checkbox follows the two other checkboxes | 406AE7–406B0F, 407554 | 406B77–406B9F, 4075E4 |
| Checksum routine | 4098E0–40995E | 40A010–40A1B1 |

- **Test 1.** A successful CR00 probe alone misses the configuration
  transfer. BixCheck ultimately checks the link box if both tests 2 and 3
  pass, even though it recorded the transfer count separately. Preserve
  transfer failures independently. Missing bytes make the checksum
  indeterminate.
- **Test 3.** The predicate is `C08 != 0 and C08 == A02`. There is no
  comparison of the two C08 samples. Using only session identity can
  conceal a changed response.
- **Test 2.** The big-endian A00/A01 word must be **nonzero** and match
  the checksum. BixCheck still calculates it after a format mismatch.
  It chooses the last covered address using C08, so an image checked using
  A02 can give a different answer. Profile compatibility is a separate
  question.

The accumulator starts at zero. For each byte beginning at A02, add the
byte modulo 65536 and rotate the 16-bit result left once. The inclusive
end is A4C for formats 02/03, A69 for 04 and A9A for 05. Only the two
5.5 builds explicitly select AFF for 07. Other codes fall through to A4B
in the executable. This fallback does not establish controller support.

### Two different checksum results

5.0.21 sums raw bytes. In both 5.5 releases the A-unit receiver at
408B8A, 409172–409256 converts A6B–A6D and A9B–A9D to display percentages
by address. The checksum routine at 40A070–40A17D converts those signed
display bytes back to controller values. Integer rounding can change a
byte. The [Python conversion helpers](../../src/openmaxfire/protocol.py)
allow the vendor calculation to be reproduced on a copy while retaining
the original bytes.

| Offline input | Raw calculation | 5.5 display round trip |
| --- | --- | --- |
| Format 07, A02 = 07, A6B = 7F, all other bytes zero | CFE1 | D001, since 7F displays as 100% and encodes as 80 |
| [2.06 cold-boot backup](../../research/live/2026-08-30-fw206-compatibility/checksum-repair/post-coldboot-eeprom.json), format 05 | 576B, matching the stored word and 5.0.21 | 5725, since A6B = FF becomes 200, signed −56, then B9 |

The second example deliberately compares releases on one image. The
5.5 value is an offline prediction. Preserve the original 2.06 checksum.

## Buttons, switches and operator observations

The [5.0.21](../../reverse-engineering/bixcheck/5.0.21/checkout-core.asm),
[5.5.00](../../reverse-engineering/bixcheck/5.5.00/checkout-core.asm) and
[5.5.01](../../reverse-engineering/bixcheck/5.5.01/checkout-core.asm)
interactive handlers use the same addresses. The jump instructions at
403087, 403282 and 403357 dispatch the action, read and analyzer by
`test number − 4`. The table gives values in hexadecimal.

| Test | Read and condition | Analyzer entry |
| --- | --- | --- |
| 4–8 | CR01 must equal 00 released, 02 ON, 01 OFF, 04 UP or 08 DOWN respectively. The full byte is compared, so 03 and 82 fail the ON test. | 4035FB, 4035D4, 4035AD, 403586, 4036A4 |
| 11–12 | CR02 mask 20, set for door open and clear for closed | 403532, 403508 |
| 13–14 | CR02 mask 40, set for drawer open and clear for closed | 403761, 4036CE |
| 16 | CR02 mask 01 clear **and** CR03 mask 02 clear | 403722 |
| 17 | Operator confirms plate position | 4033A0 |
| 33–34 | CR06 mask 04, set for thermostat open and clear for closed. A mismatch clears the prior operator approval. | 403412, 4033D1 |
| 35–37 | Operator checks wiring and the two fuel selections | 4033A0 |

The Yes/OK path checks the row before requesting and analyzing its result.
No/NG clears it and advances. See 407393–407421 in 5.0.21 and
407423–4074B1 in 5.5.x. For tests 4–8, the setup action at 4030C5 reads
CR00 twice through the two calls at 40732D/407372 or 4073BD/407402.
Only CR01 determines the button match. The vendor dialog also writes to
the panel. A passive sample establishes the input condition independently
of the operator's verdict.

**Plate stop.** The reader requests CR02 then CR03 at 4032E4–403319.
At 403739 a set limit-switch bit fails immediately. At 40374E a clear
motor bit leads to 40382B and SetChecked. Any other combination leads to
403756 and SetUnchecked. Require both fresh readings. The
[2.02 cold baseline](live-fw202-format04.md) of CR02 = 12 and CR03 = 08
satisfies the predicate. Physical switch polarity, actual motor motion
and plate position still require independent confirmation.

**Fuel selection.** Visible indices 32 and 33 return at 4032AB and
4033A0. The CR02 mask 04 analyzers at 4033AA and 40335E belong to
indices 34 and 35, beyond the normal interactive limit of 33 at 406DAE
or 406E3E. The [physical switch observations](../protocol/register-map.md)
support clear for wood/B and set for corn/A. Treat those observations as
additional evidence for tests 36 and 37. They cannot verify inlet wiring.
