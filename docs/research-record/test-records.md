# How to check the software test record

**Preview 12 has 1,810 distinct passing tests in 198 modules.** The 99
portable checks repeat names from that set. A module can exercise several
versions, and one test may run thousands of model cases. No test count on
this page represents physical programming attempts.

[What ran on a board](../preservation/qualification.md) · [Preview 12 workflow tests](preview-12.md) · [All experiments](README.md)

## Find a particular result

| File | One row represents | Useful question |
| --- | --- | --- |
| [Test run index](test-runs.csv) | One complete Python unittest summary in a distinct transcript | Did this run fail, skip cases or finish cleanly? |
| [Failed checks](failed-checks.csv) | One failure or error heading, including repeated failures and subtests | Which assertion or setup failed? |
| [Preview test inventory](preview-tests.csv) | One fully qualified test identifier in the union of six passing lists | Was this exact name present in the final inventory for a given preview? |
| [Source register](source-register.csv) | One selected report, handoff, validation file, package or other source record | Does a retained copy match the evidence used here? |

The register has **259 entries**. It covers the early API comparison,
Service build records, simulation studies and every private 0.18 preview.
Some reports also circulated as standalone results. Byte-identical
materials can share one digest. The register identifies files by family,
name, byte length and SHA-256. A recorded handoff is a plan unless its
outcomes have their own supporting record. File hashes provide a way to
compare copies. They cannot authenticate the publisher.

### Reading the six preview lists

A `pass` in a preview column means the exact module, class and method
appeared in its saved passing index. An empty cell makes no claim. A
renamed case can disappear from one column and reappear under another
name. The same name can also change its assertions between releases.

| 0.18 preview | Distinct passing names | Modules | Appeared since preceding list | Absent since preceding list |
| --- | ---: | ---: | ---: | ---: |
| 7 | 1,601 | 174 | — | — |
| 8 | 1,664 | 182 | 64 | 1 |
| 9 | 1,713 | 189 | 49 | 0 |
| 10 | 1,723 | 192 | 19 | 9 |
| 11 | 1,775 | 195 | 63 | 11 |
| 12 | 1,810 | 198 | 35 | 0 |

Across the six lists, **1,822 names** appeared at least once and **1,588**
appeared in every list. The nine names absent between Previews 9 and 10
agree with the nine optional PIC cases omitted in the Preview 10 report.
All nine appear in both subsequent passing lists. Earlier releases have
[build-specific results](preview-history.md#validation-ledger) with different
scope. They do not have equivalent complete named indexes in this collection.

For example, filter `test` for
`test_j5_firmware_only_shortcut_uses_same_backup_and_previous_loader`.
The [failure register](failed-checks.csv) shows an earlier assertion in
the web test. The final name appears in Preview 12. Its last two columns
identify the source and packaged runs. See [what changed](preview-12.md#what-failed-during-development)
before attributing the failure to a controller.

## What the failed runs tell us

The inventory found 593 copies of text records with complete unittest
summaries. Grouping exact file bytes by SHA-256 left **460 transcripts**.
Some contain multiple runs. Of **465 summaries**, 356 finished OK without
reported skips, 30 finished OK with skips and 79 reported failures or
errors. Skips in a failed summary remain visible in its own row.

The 79 unsuccessful summaries contain 304 failure or error headings across
154 distinct identifiers. Of those identifiers, 144 appear in the final
Preview 12 pass list. Ten have no exact match there, including two failed
imports and a class-level setup error. The overlap is a way to find later
evidence. It does not prove 144 distinct defects were fixed or that every
earlier assertion is still present.

| Example from development | Evidence and interpretation |
| --- | --- |
| First audit | The early runner could not import two test modules. A failed import never exercises the underlying tests. The [controls review](controls-lab.md) records later working selections. |
| Local web server | A temporary 812-case run recorded 12 socket permission errors plus one pseudo-terminal I/O error and 17 skips. Another 812-case run completed with 17 skips. A separate 80-case notice review had 12 socket errors and seven skips. These runs cannot be used to evaluate an FTDI cable. |
| Simulated disconnect | A temporary 824-case run hit an I/O error during a serial flush when the peer disconnected. The 825-case follow-up finished with three skips. The disconnect test appears in the later passing indexes as well. |
| Service interface | A 64-case review returned an HTTP error when the test Service lacked a settings-pairing method. The loopback test appears in the later passing lists. This was an internal interface mismatch. |
| Loader and UI work | The [build history](preview-history.md) separates retired test images, package contents and stale selections from reports of physical communication loss. |
| Board design | GitHub's separate [controller placement check](review-boundaries.md#controller-layout-check) uses a different toolchain. It does not contribute cases to these unittest figures. |

### Reconstructing the counts

1. For each retained transcript, use its SHA-256 plus the one-based
   `summary` number as the join key. `copies` includes the indexed copy.
   Two runs with different byte content remain separate even when their test
   selection was identical. Byte-identical outputs cannot establish separate
   executions.
2. Group the run index by `result`. Do not sum `ran` across files. A run
   includes its skipped tests and can repeat a subset from another run.
   Compare each failed summary's reported failure and error counts with
   the matching rows in the failure index. All 79 totals agree.
3. For each preview column, count `pass` rows and distinct module names in
   those rows. The file contains one row for each unique
   `module.class.test`. Compare adjacent columns by identifier. Differences in total counts alone
   hide cases that dropped out.
4. For Preview 12, group the nonempty source and portable columns separately.
   The nine source logs cover all 1,810 names exactly once. All three
   portable groups are subsets. The last targeted 19-test rerun is also a
   subset. Attributing a mixed runner group to a whole platform would
   overstate its coverage.

## Limits of the inventory

This is a retrospective audit of saved materials. It includes the working
trees, staged evidence, build and test directories, archived validation
reports and recognizable temporary project logs. The run table covers
complete standard unittest summaries in retained project log and text files
up to 4 MB, plus the root test logs and matching temporary logs. It
excludes virtual environments, dependency caches, generated build trees
and the documentation review itself. A representative filename and area
identify each group of identical copies. Files without a complete summary,
single-command shell output, PIC sweeps, other test frameworks and bench
experiments are outside that table. Their outcomes appear in the relevant
chapters where evidence survives.

The review rechecked saved results, compared manifests, inspected both
software packages for every preview and checked links. It did not repeat
historical device operations or execute every historical source revision.
No count here estimates installed-stove reliability. Original logs, user
IDs, access details, device backups and private application packages stay
outside these public records.
