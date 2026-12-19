# Portable OpenMaxFire

## 0.16.5 bench preview

[Download the bench ZIP](OpenMaxFire-0.16.5-bench.zip) · [SHA-256](SHA256SUMS) ·
[Physical and offline results](../docs/app/validation-20261218.md)

This branch build can program a controller through a separate service
workflow. Keep it on an unloaded isolated bench. It opens disconnected.
For file-only work, extract the ZIP and run
`python3 OpenMaxFire.pyz image desktop` with Python 3.11+ and Tk.
To practice offline use `python3 OpenMaxFire.pyz --simulate desktop`.
The catalog includes program words from the project's preserved inputs.
No new chip backup, EEPROM export or private session log is included.

## Earlier 0.14.0 download

[Download OpenMaxFire 0.14.0 for Windows, macOS or Linux](https://github.com/OpenMaxFire/OpenMaxFire/raw/main/downloads/OpenMaxFire-0.14.0.zip) · [SHA-256](SHA256SUMS) · [App guide](../docs/app/README.md)

This development snapshot includes the Python application, pySerial 3.5,
the Inter font, license notices and a de-identified example recording.
Install Python 3.11 or newer. Desktop mode also needs Tk. Extract the ZIP,
then run `python3 OpenMaxFire.pyz desktop` from the extracted directory.
Use `py -3` on Windows. For the local browser or terminal, replace
`desktop` with `gui` or `shell`.

Start with the built-in simulator. Real serial connections in the application
are read-only. This download contains no stove firmware or programming image.
Review [safety limits](../SAFETY.md) before connecting hardware.

> **Stove modifications are at your own risk.** To the extent permitted by law,
> OpenMaxFire is not responsible or liable for malfunctions, a bricked controller,
> stove damage, fire, injury or property damage caused by tampering or
> modifications. [Safety guidance](../SAFETY.md).
>
> **Unsupported firmware?** Some Bixby releases are missing from the archive. Email
> [contact@openmaxfire.com](mailto:contact@openmaxfire.com) or
> [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml)
> to [request support](../SUPPORT.md#report-unsupported-firmware).

## Verify a download

Compare the hash with [SHA256SUMS](SHA256SUMS). Use one command for your OS.

| System | Command |
| --- | --- |
| Windows PowerShell | `Get-FileHash .\OpenMaxFire-0.14.0.zip -Algorithm SHA256` |
| macOS | `shasum -a 256 OpenMaxFire-0.14.0.zip` |
| Linux | `sha256sum OpenMaxFire-0.14.0.zip` |

## Build from the checkout

In a clean environment from the project root, run the following with an
empty `dist` directory. Use the actual wheel filename for other versions.

```sh
python -m pip install build pyserial==3.5
python -m build --wheel
python tools/build_app.py dist/openmaxfire-0.16.5-py3-none-any.whl
python -I -S dist/OpenMaxFire.pyz --simulate status --brief
```

The wheel supplies the app and library. The bundle exposes only the
`openmaxfire` interface. Install the source project separately to use
the [research CLI](../docs/cli/cross-platform-service-tool.md).
