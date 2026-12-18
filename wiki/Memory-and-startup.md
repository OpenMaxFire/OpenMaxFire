# What happens when the stove powers on?

The MaxFire 110/115 controller starts a small program called the **bootloader** first. It gives a computer a brief chance to start an update. When the loader hands over control, the **application** initializes the stove and manages cooldown, fans, fuel and heat.

This map comes from the PIC16F877A chips with applications 2.02 and 2.06 and the recovered 2.70 and 2.71 update files. The 120 and UBB use a different controller family.

## Where does the program live?

The PIC has 8,192 program words of 14 bits each. Addresses below are hexadecimal **word** addresses. The physical layout is the same size with either loader.

```text
0000–0003      4  Reset instructions that jump to the loader
0004–1E7F  7,804  Application body, including the interrupt entry
                  ┌─ 384 words reserved at the top of memory ─┐
1E80–1E83      4  │ Stock words or OMF1 validity record       │
1E84–1E87      4  │ Application's first four instructions     │
1E88–1FFF    376  │ Room for the resident bootloader          │
                  └───────────────────────────────────────────┘
```

The update file treats the application's first four words as addresses `0000–0003`. On the chip, those addresses already send the PIC to the loader. The loader stores the four application words at `1E84–1E87` instead. That makes **7,808 application words** in total, including the four moved words.

## What happens next?

| Stage | What the PIC does |
| --- | --- |
| Reset | Begins at `0000` and jumps to the loader at `1E88`. |
| Stock loader | Listens briefly on J3. With no update request it continues to the application, even if a previous transfer stopped partway. |
| [OpenMaxFire Bootloader v1](OMF1.md) | Checks the complete application before starting its update window. A missing or incorrect integrity record keeps it in recovery. |
| Handoff | Runs the four moved words. They jump to `1800` for 2.02, 2.06 and 2.70, or `1825` for 2.71. |

## Where are my settings?

**EEPROM** holds 256 bytes of saved data, including identity and calibration. **RAM** holds temporary working values such as the current operating state. Configuration bits and chip identification fields occupy separate locations. A saved EEPROM file can preserve settings but cannot restore the program.

See [firmware versions](Firmware.md), [settings formats](Data-formats.md) and [the two bootloaders](Bootloaders.md).

## Sources

- [Original PICkit reads and program map](../docs/reverse-engineering/bootloader.md)
- [Application versions and EEPROM](../docs/reverse-engineering/firmware-comparison.md)
- [Operating states in RAM](../docs/reverse-engineering/operating-state-machine.md)
- [OMF1 startup and entry points](../firmware/openmaxfire/README.md)

---

[All guides](Home.md)  /  **Bixby software**  /  Previous • [Firmware versions](Firmware.md)  /  Next • [Operating states](Operating-states.md)
