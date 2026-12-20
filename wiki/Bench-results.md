# What worked on an actual board?

## December 2026 · Factory bootloader

**Three J3 updates passed on one unloaded MaxFire 115 spare.** A
development build took the application from 2.02 to 2.70, back to 2.02
and up to 2.70 again. Independent J5 reads matched the entire chip before
and after a power cycle for each update. Each version also passed a
separate cold start.

In eight scans of the running 2.70 application, three finished, two
missed a reply and three received a different address. An extra J5 read
confirmed unchanged memory. The [stock bench report](../docs/app/stock-j3-20261219.md)
explains the settings conversion and why the receive queue is under
investigation. The released app has no firmware installer.

## December 2026 · OMF-BL v1.1

**The program verified. The settings failed.** On December 19 an unloaded
MaxFire 115 with a spare PIC ran 2.70 after a J3 transfer from 2.02. A
separate J5 read confirmed all 8,192 program words. Both checksum bytes
still held the old value. The team stopped before a cold restart.

The [bench report and offline investigation](../docs/app/validation-20261219.md)
compare this failure with four complete image matches on December 18.
These tests used an experimental loader and operator-reported isolated
low-voltage DC. The later factory loader tests used a different settings procedure.

## Earlier undated report

This account comes from memory. No session date, programmer logs or independent chip images from before and after the test are available. The power source listed below corrects the earlier description of a separate bench supply.

| Question | Reported observation |
| --- | --- |
| How was the loose controller powered? | **120 V AC wall power** through the board’s usual input, with the appliance loads disconnected. There was no separate bench supply. |
| What worked on J5? | With the board powered, a PICkit 3 and its supplied ribbon could read, program and verify the chip in place. The gray wire was unused. Its pin number and function remain unconfirmed. |
| What worked on J3? | Roughly one entry into the stock bootloader and two into OMF-BL v1.0. These counts are estimates. The total number of attempts, complete responses and transfer results are unknown. |

This report does **not** establish safe electrical isolation, a universal cable orientation, a specific power requirement or compatibility with another programmer. A fuse and insulating tape do not establish protection against electric shock or a safe path to a USB-connected computer.

**Do not reproduce the energized setup.** These are observations on one board. Do not connect a programmer to an energized appliance or combine J3 with J5. The [two boards use J5 for different purposes](J3-and-J5.md).

## Earlier records with saved evidence

| Record | What the files support |
| --- | --- |
| [August 2026, 2.02](../research/live/2026-08-23-fw202-control-faults/README.md) | Captured control traffic and flashing indicator behavior. The coverage varies by input and command. |
| [August 29–30, stock programming](../flash-sessions/README.md) | A no-write loader entry and exit succeeded. Three programming sessions logged 12 block-zero attempts with reversed word bytes. No required completion reply was recorded. A programmer read showed three changed startup words. |
| [Original recovery](../docs/guides/pickit3-emergency-recovery.md) | External restoration brought back 2.02 identity and EEPROM evidence. A whole-chip post-restore read was not retained. |
| [August 30, 2.06](../research/live/2026-08-30-fw206-compatibility/README.md) | Readings, cooldown, switch changes and configuration evidence. A checksum-only correction was observed on this controller. |
| [September, isolated cable](../research/live/2026-09-09-isolated-cable/README.md) | Ten monitor cycles, 150 successful controller reads and two matching EEPROM backups. This particular recording contains no loader traffic. |

## How to read a future result

- **Entry** means a loader replied. A **rehearsal** checks the return to the application without writing.
- **Acknowledged** means the expected protocol replies arrived. Independent **readback** compares actual chip contents. **Restart** checks the handoff.
- The stock bench writer runs one internal rehearsal. Prior repetitions are optional. The separate disposable test has no rehearsal and writes a fixed idle program. The stock test can replace the startup row or the whole application. OMF-BL v1.0 replaces the whole application.
- The idle program cannot run a stove. The [offline results](Simulator-results.md) do not qualify this procedure on mains-powered hardware.

[How evidence is classified](Evidence.md) · [What to save next time](Contribute.md) · [Research safety policy](../SAFETY.md)

---

[All guides](Home.md)  /  **Research and records**  /  Next • [Simulator results](Simulator-results.md)
