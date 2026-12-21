# Stock J3 experiments and the 2.02 reconstruction

A stock serial session can return the running controller's **settings**.
A complete read of the original **program** is a different question.
The stock loader can check bytes as it writes them, but the supported
protocol has no confirmed way to return program memory to the host.
These experiments explain why a working updater and a preservation tool
need different evidence.

[Research index](README.md) · [Original file provenance](../preservation/archive-review.md) · [Physical transfer matrix](../preservation/qualification.md)

## Could an added reader preserve an unknown original?

Only six application positions were erased across all seven reference
layouts. A sparse update can leave previous words in what look like gaps
in a file. The two layouts from complete images and five derived layouts
are mapped in the [preservation study](../preservation/archive-review.md#can-a-stock-j3-reader-preserve-the-unmodified-program).
Of 18 modeled update histories, seven matched a trusted reference and
eleven did not.

| Modeled design | Trials | Positions changed before reading | Original positions still observable | One-position ambiguity checks |
| --- | ---: | ---: | ---: | ---: |
| Common placement | 7 | 33 | 8,159 | 231 |
| Alternate placement | 2 | 39 | 8,153 | 78 |

The PIC emulator returned two streams per trial, after handoff and after a
modeled cold start. All 18 streams matched all 8,192 words **as then
installed**, including the loader. Each trial restored the starting program
using values from a unique matching reference. The synthetic EEPROM stayed
unchanged. The stream excluded settings, user IDs and configuration.

The decisive control changed one original position at a time. All 309
altered originals became indistinguishable from the corresponding reference
after the reader occupied those positions. A previous full-image check
could reject every altered example. Someone trying to preserve an unknown
original lacks that earlier comparison. Even the alternative location
replaced one nonblank instruction. A second matching read cannot resolve
that loss.

The reader stayed in the lab. The 2.73 case was a synthetic rejection
test. The project still lacks an authenticated 2.73 image. See the
[unknown firmware reporting guide](../../wiki/Contribute.md#report-unsupported-firmware).
Sources include the archived *Stock Reader Lab* report and the
`test_stock_reader` results for layout, mutation, changed histories,
inconsistent reads and restoration.

## Which 2.02 file was tested?

The reconstructed **MaxFire_0202_Downloader.hex** contains the logical
application, including its four startup words, derived from the catalog
and independently checked against the original controller capture.
Its file SHA-256 is
`086bd7d0cf5c93543dd29af9fc09b0964cc3df5d2f13b1d664511c4da78090c4`.
It is a different artifact from the [archived controller read](https://archive.org/details/bixby-maxfire-110-115-firmware-2.02).
No vendor distribution of this particular update has been authenticated.

| Independent check | Observed result |
| --- | --- |
| File structure and comparison | 976 data records and one end record. All 7,808 logical words matched after accounting for relocated startup. |
| BixCheck 5.0.21, 5.5.00 and 5.5.01 | Both emulated file paths in each version returned every address and value. All three modeled 488-block streams matched the expected data. Windows dialogs and real transfers were outside this test. |
| Private 0.16.8 portable application | With each of the four source versions, both J3 and J5 **plans** matched the internal catalog plan. This is eight planning checks. |
| PIC instruction model | Four starts per delivery method, eight transfers total. Every target matched all 8,192 program words and all 256 bytes of its respective settings plan. The later 2.02 identity checks used the first-Off fixture. |

The vendor transfer model left the existing EEPROM in place. OpenMaxFire
planned settings separately. All rows target **2.02**, which expects 04.

| Source | Vendor model, blocks and resulting format | OpenMaxFire model, blocks and resulting format |
| --- | --- | --- |
| 2.02 | 488 · 04 | 489 · 04 |
| 2.06 | 488 · 05 | 495 · 04 |
| 2.70 | 488 · 07 | 495 · 04 |
| 2.71 | 488 · 07 | 495 · 04 |

The host split out the application entry and added six settings blocks
in each of these crossing examples. That count depends on the settings
difference. The vendor models on the last three rows reached the intended
application with an incompatible layout. A program match alone would
have missed the problem. The records are `vendor-reader.txt`,
`vendor-blocks.txt`, `pic-results.txt` and `portable-results.txt` in the
[source register](source-register.csv).

## What changed the 2.02 emulator result?

An early fixture reached application entry and supplied the first Off
state to continue testing. A separate 0.16.8 experiment kept one continuous
CPU instance, began at reset with valid synthetic 04 settings and left the
state unseeded. It varied two timing inputs, accelerated Timer1 compare
events and a periodic external interrupt flag. Each complete scan required
six identity replies, 256 addressed byte replies and the same six identity
replies again, with no retries.

| Entry and timing model | Outcome |
| --- | --- |
| Reset, original interpreter | One dispatch, no scan |
| Reset, external interrupt flag alone | One dispatch, no scan |
| Reset, compare scale 256 alone | Request 39 timed out at AR20 |
| Reset, compare scale 256 and periodic flag | 268 matching replies |
| Reset, compare scale 512 and periodic flag | 268 matching replies |
| Identify and exit without programming, scale 256 and periodic flag | 268 matching replies |

The scale factors were artificial. The model raised the flag at eligible
20,480-step intervals. No input frequency, wiring requirement or sensor
fault follows from the result. All six runs retained program and EEPROM.
This explains the asterisk on the [earlier 2.02 simulation](../../wiki/Simulator-results.md#the-202-asterisk).
The [later physical trials](../preservation/qualification.md) supply separate
evidence. The original fixture result still has its original limitation.

## Can the stock loader accept settings alone?

The 0.16.8 instruction study kept each application installed and supplied
only synthetic EEPROM changes. Four layout changes used 15 blocks and
211 changed bytes each. Three same-layout cases used five blocks and 21
bytes each. That produced **907 writes, 907 internal checks and zero
program writes**. In all seven histories the model matched every program
word and every settings byte at handoff and after reset. Continuous
application reads on 2.06 and later produced twelve full scans. This
particular fixture could not sustain the 2.02 scan.

One bad payload checksum caused no writes. A different trial reset the
2.70 model between bytes eight and nine of a valid 16-byte block.
Eight changes persisted, the completion reply was missing and the stored
checksum failed. The model commits whole bytes. It cannot describe what
a voltage collapse does during one write. The standalone stock J3 repair
route still lacks a corresponding completed physical test in Pass Two.

## What an acknowledgement can miss

The 0.16.8 host fault study used a synthetic 2.02 → 2.70 plan with 489
application blocks, ten settings blocks covering 81 changes and one exit.
The simulated link injected one fault per session. It ran no PIC code.

| Test | Application | Settings | Exit |
| --- | ---: | ---: | ---: |
| Detected faults that stopped the host | 4,890 | 100 | 6 |
| Omitted request with an indistinguishable old reply | 489 | 10 | 1 |

The 4,996 detected cases included silence, extra replies, wrong status,
buffered data and late arrivals. Two-byte replies also had truncation,
reversal and rejection controls. No stopped case repeated the block or
advanced to a later one. Immediate clean replies and split replies at
740 ms passed. The late control used 760 ms against a modeled 750 ms
deadline.

The second row is the important limit. In all **500** cases an old
identical reply arrived at the expected time. No address or transaction
number in that reply tied it to the missing request. The host could not
distinguish it from success. These artificial cases test what can be
inferred. They cannot estimate the frequency of a real fault. This is why a
[read after programming](../preservation/qualification.md#read-each-result-by-stage)
has its own result column.

The private source notes for these three studies are
`stock-202-timing-0168.md`, `stock-eeprom-0168.md` and
`stock-ack-faults-0168.md`. The [serial study](serial-lab.md) covers the
separate problem of missing replies after the application starts.
