# Where did my 24 settings go?

**A downgrade from 07 to 04 keeps 58 named settings. The older layout has no verified place for the other 24.** That is twelve per fuel bank. The number counts settings. It tells you nothing about failed writes or missing bytes.

The MaxFire 110/115 has **four recovered applications and three layouts**. Version 2.02 expects 04, 2.06 expects 05, and both 2.70 and 2.71 expect 07. Every full settings backup holds 256 bytes.

## What changes in the example?

| Action | What to expect |
| --- | --- |
| Move from 2.71 to 2.02 | Keep the fan, feed and ash tables plus matching startup and ash values. The 24 newer entries include thermostat, lean-burn, ignition, ash, convection, trim and restart settings. |
| Convert that 04 file back to 07 | The converter can initialize 24 values. It cannot recover the owner's original values from a file that no longer describes them. |
| Compare with the original backup | Check the entire image. Even when every displayed setting agrees, reserved or unchecked bytes may differ. |
| Restore an earlier snapshot | An appropriate same-controller original can recover settings absent from a conversion. The original layout must still match the intended firmware. A settings-only backup cannot restore a lost program. |

## Would an intermediate version help?

A detour can change the result. In the software study, **112 of 256** examples differed from direct conversion after going through another version. Among examples that ended on the original version, **40 of 64** differed. A separate exact restore from the original backup matched in **16 of 16** cases. The examples deliberately varied the settings and cannot predict a failure rate on real stoves.

## Why do some totals disagree?

The four version maps contain 293 named entries in total. The Preview 12 simulator editor exposes 292 of them for editing. Tests found a local operating effect for 282. The other eleven include six older startup percentages, the 2.06 Fuel B thermostat entry and four restart flags. Preserve them. Some affect the checksum or matter again on downgrade.

**Never rely on a “Disable automatic restart” setting to prevent a restart.** The tested 07 firmware paths showed no corresponding decision change. A checksum tells you whether the data agree with a saved number. It cannot qualify calibration.

[Settings map](Settings-map.md) · [Backup types](Backups-and-restore.md) · [Conversion examples and source tables](../docs/research-record/settings-lab.md) · [All guides](Home.md)
