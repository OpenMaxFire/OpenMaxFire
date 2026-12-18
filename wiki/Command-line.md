# Control the simulator from a terminal

**Use `openmaxfire shell` when you want the next command to remember the previous one.** Every separate app launch starts a fresh session. These examples run without hardware.

Using the [portable ZIP](Getting-started.md)? In the extracted folder, replace `openmaxfire` with `py -3 OpenMaxFire.pyz` on Windows or `python3 OpenMaxFire.pyz` on macOS and Linux.

## Change heat and check the result

Start `openmaxfire shell`. Type the lines below **inside** the shell. Leave off the `openmaxfire` prefix here.

```text
overview
heat 6 --preview
heat 6
heat
down
stop
start
```

On a fresh 2.06 demo, the preview plans two presses from level 4. The next command selects 6. After `down` the selection is 5, and `stop` leaves it selected while current heat becomes unavailable. Type `heat` at any time to compare both values.

## Handy commands inside the shell

| Goal | Type |
| --- | --- |
| Check one reading or poll repeatedly | `status --brief` or `watch --count 5` |
| See [faults](Fault-lights.md) or flue warnings | `alarms` or `flue` |
| Inspect a controller register | `read CR02` |
| Check fuel B at level 4 | `fuel B --level 4` |
| Find fan settings in bank A | `settings --bank A --filter fan` |
| Show a [Checkout](Checkout.md) overview | `checkout guide` |
| Compare firmware behavior in a fresh simulator | `simulator 2.71` |
| Get help or quit | `help`, `help checkout`, `exit` |

Try this in the same simulator before changing profiles. Run it in a writable folder and use fresh filenames.

```text
backup -o baseline.json
report -o fuel.txt
checkout simulate --apply
checkout report -o checks.json
exit
```

The JSON backup contains all 256 settings bytes. The text report is a partial comparison. The Checkout report describes a **simulated** run. Direct controls change the simulator immediately. Detailed plans such as `control level 5` preview before you add `--apply`.

## Run just one command

Back at your operating system prompt, use global options before the command.

```sh
openmaxfire --profile 2.71 status --brief
openmaxfire --profile 2.71 --json diagnostics
```

Expect firmware 2.71 and format 07. The second command prints structured output for scripts. Check individual results as well as the process exit code.

The separate `maxfirectl` utility has its own syntax and hardware restrictions. It is absent from the portable ZIP. For a real serial problem, start with [Connection problems](Connection-problems.md). For recording, see [Logging](Logging.md).

### Sources

[Application CLI](../docs/app/README.md) · [Command definitions](../src/openmaxfire/app/cli.py) · [Research CLI](../docs/cli/cross-platform-service-tool.md)

---

[All guides](Home.md)  /  **OpenMaxFire**  /  Previous • [Install the app](Getting-started.md)  /  Next • [Python API](Python-API.md)
