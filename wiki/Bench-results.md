# What worked on an actual board?

**The owner reports a complete PICkit 3 read, write and verification through main-board J5.** On J3 the owner recalls reaching both loaders. No successful end-to-end J3 firmware replacement has been documented on this board.

## Latest owner report

The date of this session, programmer logs and independent before-and-after chip images are unavailable. The following account corrects the earlier description of the power source.

| Question | What the owner observed |
| --- | --- |
| How was the loose controller powered? | From **120 V AC wall power** through its usual input. No separate bench supply was used. The owner described the appliance loads as disconnected. |
| What worked on J5? | With the board powered, a PICkit 3 and its supplied ribbon could read, program and verify the chip in place. The gray wire was unused. Its pin number and function are unconfirmed. |
| What worked on J3? | The owner remembers roughly one stock bootloader entry and a couple of OpenMaxFire v1 entries. These are estimates. The attempt count, complete responses and transfer results are unknown. |

This shows why the main-board header deserves further investigation. It does **not** establish safe electrical isolation, a universal cable orientation, a specific power requirement or compatibility with another programmer. A fuse and insulating tape do not establish protection against electric shock or a safe path to a USB-connected computer.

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
- The stock bench writer runs one internal rehearsal. Prior repetitions are optional. The separate disposable test has no rehearsal and writes a fixed idle program. The stock test can replace the startup row or the whole application. OMF1 replaces the whole application.
- The idle program cannot run a stove. The [offline results](Simulator-results.md) do not qualify this procedure on mains-powered hardware.

[How evidence is classified](Evidence.md) · [What to save next time](Contribute.md) · [Research safety policy](../SAFETY.md)

---

[All guides](Home.md)  /  **Research and records**  /  Next • [Simulator results](Simulator-results.md)
