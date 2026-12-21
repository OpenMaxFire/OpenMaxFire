# Preview 12 desktop and browser checks

**The same maintenance decision should lead to the same plan in either
interface.** This was a private Linux test build for the MaxFire 110/115.
Tk ran on a virtual display. Local Chromium, virtual serial ports, a PIC
model and an in-memory programmer supplied the remaining evidence.
No controller was connected for these Preview 12 checks.

[Earlier previews](preview-history.md) · [Test inventory](test-records.md) · [Public application](../app/README.md)

## One example from start to finish

The test started with a simulated stock 2.02 controller, format 04 and a
valid stored checksum. In the J5 workflow, **Install OMF-CFW** selected
2.71 with OMF-CFW v1.2 and OMF-BL v1.2. The review showed 58 settings
retained, 24 initialized from defaults and zero dropped. A second fixture
already had the correct loader. In that case the preset kept it and
planned only the application change. A changed selection had to preserve
the verified backup and restore the previous loader choice.

**Desktop selection, using a test programmer**

![Desktop showing five J5 choices and a stock 2.02 source with format 04](images/program-menu.png)

**Browser review, with the same modeled source**
The “Physical controller” badge identifies the route under test. A test
double supplied the controller. This screenshot is evidence of the review
screen only.

![Browser showing a paired 2.71 plan and the 58 retained and 24 defaulted settings](images/web-review.png)

The simulated sequence also covered the combined installation, a J3 program
backup on the capable loader and a return to stock. The separate
[Preview 11 bench observations](../app/preview-bench-20261220.md) verified
two physical installations. Neither automatically reconnected. The
Preview 12 UI run cannot close either finding.

## What was compared

| Task | Expected behavior and tested boundary |
| --- | --- |
| First launch and connection | Local agreement precedes device access. One eligible FTDI adapter can be selected automatically. Manual selection, baud, simulation, disconnect and changing sources remain separate paths. |
| Identity | Show firmware, expected layout, stored layout, checksum and any loader hint separately. A missing or conflicting quick read stays unknown. A full settings check is needed for the checksum. |
| Daily controls | Start and stop, heat selection, following versus manual fuel choices and simulated inputs. Editing a different level in quick tuning does not select that level on the controller. |
| Monitor and replay | Live graphs, alarm history, CSV, snapshots, log field presets, playback and timeline navigation. Switching metrics preserves the selected sample. A missed live status disables stale controls during bounded read retries. Retrying status sends no new control action. |
| Fuel editor | Round trips covered both banks and 58, 70, 82 and 82 editable entries per interface, respectively. Format 05 has one additional read-only entry. Format 04 has no paired BixCheck calculator. |
| Diagnostics | Report, sensors, fault data, guided Checkout and individual examples. Fourteen unresolved 2.02 results stay indeterminate. No physical sensors or outputs were qualified. |
| Settings | Save, compare, convert a file, inspect changes, repair, restore and resume where a valid journal allows it. The version matrix includes all 16 ordered pairs. Unknown layout, wrong layout, corrupt input, bad checksum and unchanged data were separate cases. |
| Stock J3 | Recognized Downloader or catalog selection, settings backup, conversion, review, cancellation, restart prompts and limited verification retries. A firmware file cannot replace the original controller backup. |
| J5 | Firmware only, loader only, combined plan and complete same-controller restore. The active application and loader stay selected by default. A mismatched settings layout leads to review. |
| Image builder | Review differences, export and pass a plan to the programmer. A change to the source or intended target invalidates the handoff. Saving a file does not start a write. |
| Backup and recovery | Settings capture before guided entry where available, verified program backup on a capable OMF loader and separate section exports. Tests rejected changed manifests, stale files and inappropriate regions. Offline examples remain marked as such. |

**Recovery menu in the simulator**
Program backup includes the resident loader. EEPROM is separate. The
complete controller option uses the external programmer.

![Simulator showing separate J3 program and J5 controller backup choices](images/loader-recovery.png)

The interfaces still handle files differently. The native app presents an
OS save dialog and can locate MPLAB by folder. The browser follows its
download settings. The process hosting the web app uses its local MPLAB
installation or configured path. This comparison does not claim native
Windows or macOS verification.

## Reading the desktop results

The retained maintenance checks used an 890 × 622 Tk window, a disposable
profile and temporary files. The file pickers supplied test destinations.
The application saved actual local files, reopened them and compared their
contents. The browser used its own download handling.

| Simulated firmware | Fuel entries checked | Synthetic Checkout results out of 45 |
| --- | ---: | --- |
| 2.02 | 58 | 31 pass, 14 indeterminate |
| 2.06 | 70 | 45 pass |
| 2.70 | 82 | 45 pass |
| 2.71 | 82 | 45 pass |

Each desktop Checkout exercise retained the original synthetic settings.
Changing a fuel setting invalidated the previous diagnostic result.
A simulated door opening disabled heat changes and appeared in history.
The unsupported 2.73 fixture retained backup access without normal controls
or programming. Switching controllers discarded the previous authorization.
The fixture contained no recovered 2.73 firmware.

The private CLI used `info` and `check-patch` for identity, `service plan`
for a proposed operation and `image inspect`, `image preview` and
`image export` for file work. The `--cfw` choice named the same combined
pair as the graphical preset. A reviewed export stays bound to its input
and selections. These examples describe the private terminal guide and do
not imply identical command names in the public release. Compare the
[preview menus](../../wiki/Preview-workflows.md) and [public terminal guide](../../wiki/Command-line.md).

## What failed during development

- The web preset could include an unnecessary resident replacement.
  Switching back to stock could retain an OMF loader choice. A failing
  firmware-only assertion recorded the mismatch. The final source and
  packaged browser selections both passed.
- Desktop could lose the installed custom selection on a new plan. The
  final tests cover retaining the installed image and conversion choice
  when the user changes a selection.
- A fast second click on Fuel Presets during web editor loading could be
  lost. The regression test opens both views in the same browser action.
  Switching away from unsaved recording work also has a cancellation path.
- The original missed-status browser assertion relied on an evaluation
  blocked by the page's content policy. The final browser test observes
  the page directly. This test error was separate from a missed serial reply.
- An export fixture expected a retired loader absent from the portable
  catalog. The packaged test used the offered v1.2 loader instead. A
  separate catalog check still verifies legacy recognition. Development
  fixtures are broader than the install choices.

## Package and test accounting

The **nine final source groups** reported 503, 476 and 490 core cases,
45 loader cases, 69 PIC cases and 29, 14, 101 and 83 interface cases.
Their union matched all 1,810 identifiers in the source index with no
reported skips. The 35 names added since Preview 11 include the section
export, control and log comparisons. The portable rerun loaded the
application from its packaged Python archive and repeated **57 shared,
23 desktop and 19 browser checks**.

A separate build from the extracted source reproduced the tested Python
archive and portable ZIP byte for byte. Both v1.2 histories matched the
assembly in the catalog check. The [source register](source-register.csv)
records the package hashes. The three manifest entries checked again, ZIP
member validation passed on the 35-member portable and 1,533-member source
archives, and the retained download copies matched the four delivery files.

The [package comparison](../app/service-history.md#preview-12-package-comparison)
found the same catalog and firmware verification records as Preview 11.
This build changed host behavior. The physical handoff, custom settings
migration after startup, and installed appliance operation still need
separate evidence.
