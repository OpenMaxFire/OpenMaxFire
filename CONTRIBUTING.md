# Contributing to OpenMaxFire

Contributions are welcome for the code, historical archive and stove research.
Each has different review requirements because some files are irreplaceable
and changes to the controller can affect appliance safety.

## Before changing anything

1. Read [SAFETY.md](SAFETY.md).
2. Check the current evidence boundary in [docs/STATUS.md](docs/STATUS.md).
3. Keep reusable controller behavior in `src/openmaxfire/`. CLI, desktop, browser,
   and Home Assistant clients must not duplicate protocol or safety logic.
4. Do not enable a physical state-changing path merely because it works in the
   simulator. Capability gates require preserved live evidence and a documented
   recovery path.
5. Read [SUPPORT.md](SUPPORT.md) before attaching controller evidence and
   [SECURITY.md](SECURITY.md) before publicly describing a safety-sensitive bug.

## Preservation rules

> **Unsupported firmware?** Some Bixby releases are missing from the archive. Email
> [contact@openmaxfire.com](mailto:contact@openmaxfire.com) or
> [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml)
> to [request support](SUPPORT.md#report-unsupported-firmware).

- Never edit a file under `preservation/original/` in place.
- Put derived output under `reverse-engineering/` and record its source.
- Update provenance, manifests, and checksums whenever a preserved or derived
  archive artifact is added or intentionally changed.
- Keep raw live traffic byte-identical. Put interpretation in documentation,
  not inside the capture.
- Remove private serial numbers, addresses, credentials, usernames, and local
  workstation paths from metadata and reports before committing them.
- Do not recommit duplicate root-level bench captures after they have been
  curated under `research/live/`.
- Vendor artifacts and user photographs are not relicensed by the MIT license.

## Python development

OpenMaxFire targets Python 3.11 through 3.13 on Windows, Linux, and macOS.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
python -m unittest discover -s tests -v
```

Before submitting a change:

- add or update tests for observable behavior;
- keep hardware I/O bounded and fail closed;
- preserve exact raw bytes in structured results or audit trails;
- update the applicable API/status/research documentation;
- run `python tools/check_repository.py` and `bash tools/verify_archive.sh`;
- follow the [release checklist](docs/RELEASE_CHECKLIST.md) for a release
  candidate.

## Documentation boundaries

- `docs/api/` describes the presentation-neutral Python API.
- `docs/cli/` describes the human-facing command-line client.
- `docs/app/` describes the shared desktop, browser and terminal workflows.
- `research/bootloader/` records emulator results separately from physical evidence.
- `docs/reverse-engineering/` records interpreted technical evidence.
- `research/live/` contains raw physical evidence and local session notes.

When a conclusion is uncertain, retain the raw value and state the evidence
level instead of assigning a convenient meaning.

Use the issue and pull-request templates so environment, evidence, privacy, and
safety boundaries are explicit. Firmware 2.73 and every other unrecognized
exact identity must fail closed; do not add a nearby-profile fallback.
