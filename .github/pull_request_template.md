## Summary

Describe the user-visible change and its evidence level.

## Verification

- [ ] Tests were added or updated for observable behavior.
- [ ] `python -m unittest discover -s tests -v` passes.
- [ ] `python tools/check_repository.py` passes.
- [ ] `git diff --check` passes.
- [ ] `bash tools/verify_archive.sh` passes.
- [ ] Applicable API, CLI, status, roadmap, or research documentation was updated.

## Safety and preservation

- [ ] No physical capability was enabled from simulator or static evidence alone.
- [ ] Firmware 2.73 and every other unknown identity remain contact-guided,
      fail-closed refusals without profile fallback.
- [ ] Original artifacts and raw live captures were not edited in place.
- [ ] Logs and documentation contain no credentials or private personal data.
- [ ] State-changing paths preserve compatibility checks, authorization,
      bounded timing, verification, audit evidence, and cleanup as applicable.
