import hashlib
import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "research/live/2026-09-09-isolated-cable"
EEPROM_SHA256 = (
    "5416b4acecd2e4b0f7dbc3d2bc76e6c4a846d96e55e7e404c94e7f0614d27ff2"
)


def document(name):
    return json.loads((EVIDENCE / name).read_text(encoding="utf-8"))


class IsolatedCableEvidenceTests(unittest.TestCase):
    def test_all_seventeen_evidence_hashes_match_manifest_and_origins(self):
        expected = {}
        for line in (EVIDENCE / "SHA256SUMS").read_text().splitlines():
            digest, name = line.split(maxsplit=1)
            expected[name] = digest
            with self.subTest(name=name):
                actual = hashlib.sha256((EVIDENCE / name).read_bytes()).hexdigest()
                self.assertEqual(actual, digest)
        self.assertEqual(len(expected), 17)
        origins = document("ORIGINS.json")["artifacts"]
        self.assertEqual({item["preserved"]: item["sha256"] for item in origins}, expected)

    def test_two_backups_match_repaired_baseline_and_identity(self):
        first, second = document("eeprom-01.json"), document("eeprom-02.json")
        self.assertEqual(first["raw_hex"], second["raw_hex"])
        raw = bytes.fromhex(first["raw_hex"])
        self.assertEqual(len(raw), 256)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), EEPROM_SHA256)
        for backup in (first, second):
            self.assertEqual(backup["controller_identity"]["profile_key"], "fw206-format05")
            self.assertEqual(
                backup["checksum"],
                {"stored": "576B", "calculated": "576B", "matches": True},
            )

    def test_recorded_physical_payloads_are_reads_not_loader_or_writes(self):
        requests = []
        for path in EVIDENCE.glob("*.jsonl"):
            for line in path.read_text().splitlines():
                event = json.loads(line)
                if event.get("event") == "traffic" and event.get("direction") == "tx":
                    request = bytes.fromhex(event["data_hex"])
                    self.assertIsNotNone(re.fullmatch(rb"(?:CR|AR)[0-9A-F]{2}", request))
                    requests.append(request)
        self.assertEqual(len(requests), 693)

    def test_full_flash_results_are_explicitly_simulation_only(self):
        for name in ("offline-full-flash-test.json", "offline-rehearsal-test.json"):
            report = document(name)
            self.assertTrue(report["successful"])
            self.assertEqual(report["execution_mode"], "in_process_simulation_only")
            self.assertFalse(report["physical_serial_opened"])
            self.assertFalse(report["physical_programming_performed"])
            self.assertFalse(report["reset_time_loader_entry_tested"])
        full = document("offline-full-flash-test.json")
        self.assertEqual(full["full_transfer"]["blocks_completed"], 481)
        self.assertTrue(full["whole_image_model_verification"]["memory_verified"])
        self.assertIsNone(document("offline-rehearsal-test.json")["full_transfer"])


if __name__ == "__main__":
    unittest.main()
