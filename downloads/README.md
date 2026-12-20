# Portable OpenMaxFire

> [!CAUTION]
> **Stove safety and release of claims.** Connecting to or changing a pellet stove can cause fire, carbon monoxide poisoning, electric shock, serious injury, death, or property damage. Read the [safety guidance](../SAFETY.md) and [release of claims](../RELEASE_TERMS.md) before using OpenMaxFire software, firmware, or bootloaders with a stove.
>
> **You are responsible for work you perform or authorize on your stove.** To the fullest extent permitted by law, OpenMaxFire's creator, maintainers, authors, and contributors disclaim liability for bricked controllers, fire, injury, and property damage arising from use or modification. This includes stock firmware updates and custom firmware changes.
>
> Read the [acceptance wording](../RELEASE_TERMS.md#acceptance-and-open-source-rights) before downloading. A direct GitHub download provides the file without recording agreement.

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
python tools/build_app.py dist/openmaxfire-0.14.0-py3-none-any.whl
python -I -S dist/OpenMaxFire.pyz status --brief
```

The wheel supplies the app and library. The bundle exposes only the
`openmaxfire` interface. Install the source project separately to use
the [research CLI](../docs/cli/cross-platform-service-tool.md).
