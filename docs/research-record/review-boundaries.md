# Evidence, gaps and earlier checkpoints

This review compares the retained development records with the public
0.14.0 checkout and the [December preservation review](https://github.com/OpenMaxFire/OpenMaxFire/pull/10).
It covers software through 0.18.0 Preview 12. The scope is the Bixby
MaxFire 110/115 project. Records from other controller families cannot
extend its compatibility.

## What was reconciled

| Record family | Earlier account | Additional evidence in this review |
| --- | --- | --- |
| Public library and interfaces | [API verification](../api/verification.md) and [BixCheck comparisons](../reviews/README.md) | [How individual test failures changed the display, controls, calculations and Checkout](controls-lab.md) |
| Image provenance | [Original and reconstructed files](../preservation/archive-review.md) | [What was lost in 309 stock-reader controls](stock-lab.md), independent external file plans and unseeded 2.02 timing |
| December programming | [Stock research](https://github.com/OpenMaxFire/OpenMaxFire/pull/5), [physical recovery](https://github.com/OpenMaxFire/OpenMaxFire/pull/6), [stock matrix](https://github.com/OpenMaxFire/OpenMaxFire/pull/8) and [FTDI trials](https://github.com/OpenMaxFire/OpenMaxFire/pull/9) | [Host revisions between the bench trials](service-builds.md) and [how missing and contradictory data were modeled](serial-lab.md) |
| Settings | [EEPROM investigation](https://github.com/OpenMaxFire/OpenMaxFire/pull/7) and [lookup tables](../preservation/settings-map.md) | [Route-by-route loss, independently checked conversion plans and restoration](settings-lab.md) |
| Custom builds | [Resident and application history](../preservation/custom-firmware.md) | [Interruptions, timer state, panel signals, receiver changes and remaining physical veto](loader-lab.md) |
| Guided maintenance | [Physical preview review](../app/preview-bench-20261220.md) | [Previously missing Preview 10 and other private builds](preview-history.md), [Preview 12 interface checks](preview-12.md) and [saved run inventory](test-records.md) |

The local engineering records preserve more detail about earlier versions
than the app currently offers. A handoff can propose a test that never ran.
If a later report contradicts an early assumption, retain the original
result and use the later report for its new scope. A good example is the
earlier hypothesis that the programmer supply could not support the board.
The later [J5 experiments](../preservation/qualification.md) establish
successful access under specific conditions. They supply no measurement
that resolves the earlier electrical cause.

## What still needs evidence

- **Application communication.** The model reproduced a lost or incorrect
  addressed reply. It did not isolate the physical cause at the PIC pins.
  A controlled virtual peer and a timing sweep answer different questions.
- **Physical settings recovery.** The verified stock version matrix used
  an external backup. Some later transfers used only FTDI as host input.
  A complete physical stock settings-only repair over that route and an
  interrupted live transaction resumed from the saved journal have separate
  evidence requirements.
- **Custom firmware.** The private 2.71 application combines a receiver
  correction, a loader hint and guarded recovery logic. Correct storage
  leaves the actual running behavior open. An application version or a
  partial loader signature cannot supply a cold reference.
- **Serviceability.** Reconnection, cold startup after an independent
  power cycle, correct checksums, durable settings and usable calibration
  are separate claims. The detached controller did not test combustion,
  installed loads, safety shutdowns or long-term use.
- **Preservation.** An unsupported firmware cannot be inferred from a
  matching version string. A record of a missing version is not a copy of it.

## Controller layout check

The GitHub Actions runs reviewed for the six December documentation
branches each reported a controller design check failure. The
[hardware job for the preservation review](https://github.com/OpenMaxFire/OpenMaxFire/actions/runs/50728932170/job/156538084391)
reported **0.53 mm overlap between the placement clearances of C1 and
U608**. That job ended with a nonzero result even though its separate
placement DRC summary showed zero errors and warnings. The design check
is distinct from the Python application and firmware experiments.
The [earlier Pass Two workflow](https://github.com/OpenMaxFire/OpenMaxFire/actions/runs/50662952692)
also reported a Wiki footer wording assertion. The December preservation
branch contains the wording expected by that check. These links identify
historical runs. They do not describe subsequent CI status.

See the [full controller checkpoint](../../hardware/openmaxfire-controller/CURRENT_STATUS.md),
the [service adapter checkpoint](../../hardware/openmaxfire-service-adapter/CURRENT_STATUS.md)
and [additional routing and diagnostics observations](../preservation/archive-review.md#hardware-design-records-and-physical-evidence).
A connected design or successful host test does not establish electrical
isolation, board manufacturability or physical operation. No hardware
design or test requirement was changed for this review.

## Records kept outside this publication

Raw traffic, controller images, programmer exports, unsigned private
application packages, private handoffs, device identifiers, personal
correspondence and temporary machine paths stay outside this documentation
set. The [test index](test-records.md) describes how to compare a retained
record without distributing it. The owner-facing [evidence guide](../../wiki/Evidence.md)
explains when a saved observation carries more weight than a recollection.
