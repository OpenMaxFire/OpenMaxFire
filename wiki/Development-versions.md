# What do the version numbers mean?

**OpenMaxFire is the program on the computer. OMF-BL starts the controller. OMF-CFW runs the stove application.** All three can have different versions. The data format is a fourth number.

For example, a Preview 12 report can describe a 2.71 application, OMF-CFW v1.2, OMF-BL v1.2 and format 07. The matching “v1.2” labels describe two different components.

| Name in a report | Meaning |
| --- | --- |
| Public OpenMaxFire 0.14.0 | Desktop, browser and terminal monitoring with a simulator. The public app uses read-only connections to real controllers. |
| Private 0.15–0.17 | Service development, programmer support, settings conversion and separate stock and custom trials. |
| 0.18 Previews 1–9 | Guided maintenance, connection handoff, settings checks, backup, restore and an experimental receiver-only application. |
| Preview 10 | A source-only experiment let modified 2.71 identify a running loader without restarting. It did not provide software entry. |
| Preview 11 | The single combined custom choice paired 2.71 OMF-CFW v1.2 with OMF-BL v1.2. Both recorded installations matched storage. Automatic reconnection failed twice. |
| Preview 12 | The desktop and browser workflows were aligned. All 1,810 recorded software checks passed. The same firmware was retained. |

## Can the running stove tell which bootloader it has?

Stock firmware can report its own version. It provides no confirmed loader report during normal operation. The modified 2.71 application reads a small fixed sample twice. If it matches a known pattern, the app can show a **reported** loader. The tests changed another part of the loader without changing the result. A report gives a useful clue. Verifying the entire loader requires a separate comparison.

## What about the lights and recovery mode?

- **OMF-BL v1.0** checked the application and stayed in recovery if the check failed.
- **v1.1** added program readback over J3. Its program backup excludes the settings.
- **v1.2** also addressed startup state and added modeled panel feedback. In recovery the eight lamps alternated together on and off. During transfer the odd and even groups alternated. Physical display behavior remains unverified. Use the [factory fault guide](Fault-lights.md) for the normal stove application.
- **OMF-CFW v1.2** combines the J3 receiver correction, loader reporting and a guarded request to enter recovery. The required independent cold indication existed only in the simulator. The tests do not establish a working software-only transition on a physical stove.

[Loader and patch studies](../docs/research-record/loader-lab.md) · [Preview menus](Preview-workflows.md) · [Preview 12 screens](../docs/research-record/preview-12.md) · [Testing overview](Test-results.md) · [All guides](Home.md)
