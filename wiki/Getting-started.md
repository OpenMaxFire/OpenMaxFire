# Install and launch OpenMaxFire

> [!CAUTION]
> **Stove safety and release of claims.** Connecting to or changing a pellet stove can cause fire, carbon monoxide poisoning, electric shock, serious injury, death, or property damage. Read the [safety guidance](../SAFETY.md) and [release of claims](../RELEASE_TERMS.md) before using OpenMaxFire software, firmware, or bootloaders with a stove.

**Start with the portable ZIP.** It runs on Windows, macOS and Linux with Python 3.11 or newer. No stove, service cable or account is needed for the simulator.

## Open the portable app

1. [Download OpenMaxFire 0.14.0](https://github.com/OpenMaxFire/OpenMaxFire/raw/main/downloads/OpenMaxFire-0.14.0.zip). The [download guide](../downloads/README.md) shows how to compare its SHA-256 checksum.
2. Extract the **entire** ZIP. Keep the launchers, `OpenMaxFire.pyz` and sample recording in the same folder. The bundle includes pySerial. You supply [Python](https://www.python.org/downloads/) and, for the native window, Tk.
3. Open **OpenMaxFire Desktop.pyw** on Windows or **OpenMaxFire Desktop.command** on macOS. Or use a terminal in the extracted folder.

| Interface | Windows | macOS or Linux |
| --- | --- | --- |
| Native desktop | `py -3 OpenMaxFire.pyz desktop` | `python3 OpenMaxFire.pyz desktop` |
| Local browser | `py -3 OpenMaxFire.pyz gui` | `python3 OpenMaxFire.pyz gui` |
| Terminal | `py -3 OpenMaxFire.pyz shell` | `python3 OpenMaxFire.pyz shell` |

**First check** • Look for Simulator and firmware 2.06. Follow the [first controls walk-through](OpenMaxFire.md), or [replay a real cooldown](Logging.md).

- **Desktop won’t open?** Try `py -3 -m tkinter` on Windows or `python3 -m tkinter` on macOS or Linux. Expect a small window. Use Tk 8.6 or later. Debian and Ubuntu package Tk as `python3-tk`. The other interfaces work without Tk.
- **No browser tab?** Use the private link printed in the terminal on the same computer. Keep that terminal open. Tabs using the same URL share a session. Keep the URL private and the port local. Press **Ctrl+C** in the terminal to stop the server.

![Local OpenMaxFire dashboard with simulated stove readings and heat controls](../docs/app/images/browser.png)

## Install the Python library and command-line tools

Choose this route for [Python examples](Python-API.md) or the installed `openmaxfire` command. Download and extract the [source archive](https://github.com/OpenMaxFire/OpenMaxFire/archive/refs/heads/main.zip). Open a terminal in the folder containing `pyproject.toml`.

**Windows PowerShell**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\openmaxfire.exe desktop
```

**macOS or Linux**

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
openmaxfire desktop
```

Use a Python 3.11+ interpreter for these commands. On Windows you can keep using `.\.venv\Scripts\openmaxfire.exe` wherever the Wiki shows `openmaxfire`. Replace `desktop` with `shell` or `gui` to change interfaces.

### Sources

[Portable files and checksums](../downloads/README.md) · [Application guide](../docs/app/README.md) · [Package dependencies](../pyproject.toml)

---

[All guides](Home.md)  /  **OpenMaxFire**  /  Previous • [Choose an interface](OpenMaxFire.md)  /  Next • [Terminal guide](Command-line.md)
