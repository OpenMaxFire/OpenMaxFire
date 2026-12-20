# Release checklist

Use this checklist for every OpenMaxFire software or documentation release.
Physical hardware requires its own explicitly approved first-article release;
passing this checklist is not permission to fabricate or operate a controller.

## Scope and evidence

- [ ] The release scope and user-visible behavior are summarized in
      [`CHANGELOG.md`](../CHANGELOG.md).
- [ ] Package version, `openmaxfire --version`, `maxfirectl --version`, documentation, and release notes
      agree.
- [ ] New protocol or hardware claims identify their evidence level.
- [ ] No physical capability is promoted from static or simulator evidence
      without the required live qualification and recovery evidence.
- [ ] Firmware 2.73 and every other unknown identity still fail closed without
      selecting a nearby profile.

## Preservation and privacy

- [ ] Files under `preservation/original/` are byte-identical unless the release
      intentionally adds a new, separately provenance-recorded artifact.
- [ ] Raw live captures were not edited in place; interpretation is separate.
- [ ] `preservation/MANIFEST.md` and `preservation/SHA256SUMS.txt` include every
      intentional preservation change.
- [ ] Logs, metadata, and documentation contain no credentials, private serial
      numbers, addresses, usernames, or workstation-specific home paths.

## Local verification

Run from the repository root:

```sh
python -m unittest discover -s tests -v
python -m tools.verify_api --examples-only
python -m tools.verify_omf_loader --demo
python -m research.bootloader.verify_evidence
(cd downloads && sha256sum -c SHA256SUMS)
python tools/check_repository.py
bash tools/verify_archive.sh
python -m compileall -q src tests tools
git diff --check
python -m build
```

- [ ] All commands pass on a supported Python version.
- [ ] The built wheel installs into a clean environment and reports the expected
      `openmaxfire` and `maxfirectl` versions.
- [ ] Shell scripts pass `bash -n`.
- [ ] Hardware source changes pass `bun install --frozen-lockfile` and
      `bun run check` in `hardware/openmaxfire-controller/`.

## Review and publication

- [ ] The official download and launch agreement flows use the versioned
      [release terms](../RELEASE_TERMS.md#acceptance-and-open-source-rights).
      Verify that missing or declined acceptance prevents continuing in those
      flows, and that acceptance records identify the terms version, app
      build, and time. Keep the tested prompt with the release records.
- [ ] Tester agreements are retained separately from app-local receipts when
      testers receive builds under a signed agreement.
- [ ] Check Windows, Linux and macOS CI for all supported Python versions.
- [ ] Review skipped GUI tests, run the Tk suite with a display, rebuild the
      [portable bundle](../downloads/README.md) and check its hash and example recording.
- [ ] The diff contains no generated caches, local environments, transient
      renders, credentials, or unrelated files.
- [ ] Safety, support, status, and compatibility documentation match the actual
      code paths.
- [ ] The tag is created only after the candidate commit is reviewed; preserved
      vendor version labels are never rewritten as project versions.
