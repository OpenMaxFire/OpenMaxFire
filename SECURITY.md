# Security and safety reporting

OpenMaxFire services a combustion appliance. A report that could enable unsafe
remote operation, bypass a compatibility or interlock check, leave an actuator
energized, corrupt calibration, expose private capture data, or make firmware
recovery impossible should not begin as a public proof-of-concept issue.

Send a private report to `contact@openmaxfire.com`. Include the following details.

- the affected OpenMaxFire version or commit;
- the exact controller firmware/data format and board revision, if relevant;
- the smallest safe reproduction description;
- whether any physical controller or stove was involved; and
- logs with private serial numbers, usernames, addresses, credentials, and
  workstation paths removed.

Do not test a suspected vulnerability by operating an installed stove,
disabling factory interlocks, energizing Checkout actuators, or entering the
firmware loader. Prefer an offline simulator reproduction. If physical evidence
already exists, preserve it byte-for-byte and describe the test conditions.

General bugs, documentation errors, and non-sensitive preservation leads may
use the public issue templates. Firmware 2.73 is explicitly unsupported because
the repository has no authenticated image or profile for it. All other unknown
identities also fail closed. Stop and request support before proceeding. Don’t
select a nearby profile.

Report priority depends on the impact on appliance safety, recovery, privacy
and data integrity. Response and resolution times are not guaranteed.
