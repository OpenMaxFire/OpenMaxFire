#!/usr/bin/env bash
set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$repo_root"
sha256sum --check preservation/SHA256SUMS.txt
(
  cd reverse-engineering/firmware/stock-bootloader
  sha256sum --check SHA256SUMS
)
(
  cd reverse-engineering/firmware/derived-pickit
  sha256sum --check SHA256SUMS
)
(
  cd research/live/2026-09-09-isolated-cable
  sha256sum --check SHA256SUMS
)
for collection in research/bootloader/audit research/bootloader/stress downloads; do
  (
    cd "$collection"
    sha256sum --check SHA256SUMS
  )
done
