# Recovered stove: serial 5215

## Identity

This is my stove. The entries marked “Owner report” come from my own observations.

| Field | Value | Confidence |
| --- | --- | --- |
| Product family | Bixby MaxFire room heater | Nameplate |
| Model | MaxFire 115 | Owner report |
| Serial number | 5215 | Nameplate photograph |
| Manufacture year | 2005 | Nameplate photograph |
| Manufacture month | December | Owner report |
| Main PCB | 9067-0604 | Directly legible in bare-board photograph |
| Internal assembly mark | `12/15` | Owner report |

A box or card number of 5232 came up during inventory. I use 5215 here
because the stove's nameplate clearly shows that serial number.

## Photographs

- [Nameplate and serial number](../../preservation/original/photos/nameplate-serial-5215.png)
- [Safety labels and side-panel warning](../../preservation/original/photos/safety-labels.png)
- [Front control panel](../../preservation/original/photos/front-control-panel.jpg)
- [Installed controller and stove-interior photograph set](installed-controller-photographs.md)
- [Bare controller, J3, PIC, and solder-side photograph set](bare-controller-photographs.md)

The nameplate identifies a 115 V, 60 Hz appliance rated 10 A at startup and 2 A while running. The safety label warns against operating with the side panel removed and requires power disconnection before servicing.

The later bare-board set makes the complete main-PCB `9067-0604` marking,
PIC16F877A, and `10.000` oscillator legible and directly exposes both sides of
J3. The manufacture month and my interpretation of the `12/15` mark still
rely in part on my observations.

The controller's live EEPROM contains serial string `2060` and production-date
string `01102007`, while the stove's nameplate says 5215 and 2005. I reported
December as the month. I preserved both records because I don't know why they
differ. See [the firmware-2.02 live report](../reverse-engineering/live-fw202-format04.md).
