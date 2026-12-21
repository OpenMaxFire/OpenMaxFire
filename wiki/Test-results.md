# What has actually been tested?

**All four stock firmware versions have been installed and checked on one spare MaxFire 115 controller.** That includes upgrades, downgrades and reinstalling the same version. The full matrix used an external backup. The smaller cable-only trial had different requirements.

These were private development builds. The [public 0.14.0 application](OpenMaxFire.md) monitors live controllers and lets you practice with a simulator. No installed stove was qualified by the spare-board tests.

## Which result applies to me?

| Question | Short answer |
| --- | --- |
| Can I keep my settings with a serial cable? | A responding stock application can return the 256 settings bytes. Keep the original [settings backup](Backups-and-restore.md). It contains no program. |
| Does J3 support stock updates? | Yes, in the private tests. All 16 combinations had at least one success when the host required a J5 backup. A later stock test completed **2.70 to 2.06 and back** with only J3 as input. A programmer was still present for independent comparison and rescue. |
| Can I save the original stock firmware through J3? | No confirmed method reads the untouched program. The [experimental reader](Firmware-files.md) had to modify it first. |
| Can I change the bootloader with J3? | The tested replacement route used a programmer on main J5. An application update through J3 keeps the resident loader. |
| Does the update move my settings too? | It depends on the host and transfer path. See [when conversion happens](Upgrades-and-migration.md). |
| Can I trust a success message? | Check which stage it describes. A file comparison, a controller read and a cold start answer different questions. See [how to read an update result](Update-results.md). |

## What remains unresolved?

The private OMF-BL v1.2 trials matched the **program four times**. All four separate attempts to finish the settings change through the running application failed. In a later test, two J5 installations of the combined 2.71 custom application matched storage. Both automatic reconnects failed. These were different tests.

The [host and firmware guide](Development-versions.md) explains what changed between those builds. The [physical results](Bench-results.md) cover one spare. They cannot predict your board's wiring, sensor readings or calibration.

## Find the records

- [How the simulator works](Using-the-simulator.md) and [loader interruption tests](Simulator-results.md)
- [Which settings survive a downgrade?](Settings-conversion.md)
- [Stock matrix by version and test series](../docs/preservation/qualification.md)
- [Research library](../docs/research-record/README.md) and [test-by-test evidence](../docs/research-record/test-records.md)

[All guides](Home.md) · [Evidence guide](Evidence.md)
