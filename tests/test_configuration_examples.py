import json
from tempfile import TemporaryDirectory
import unittest

from examples.replay_configuration import replay
from examples.simulate_configuration import simulate
from openmaxfire import PROFILES, load_eeprom_backup


class ConfigurationExampleTests(unittest.TestCase):
    def test_all_archived_images_match_one_of_three_snapshots(self):
        result = replay()
        self.assertEqual(len(result["files"]), 10)
        self.assertEqual(sum(row["valid"] for row in result["files"]), 7)
        self.assertTrue(result["fw202_same_bytes"])
        self.assertTrue(result["fw206_initial_same_bytes"])
        self.assertEqual(result["fw206_after_matches"], [True] * 5)
        self.assertTrue(result["fw206_settings_unchanged"])
        self.assertEqual([c["address"] for c in result["fw206_repair_diff"]], ["A00", "A01"])
        json.dumps(result)

    def test_both_banks_restore_and_restart_on_all_four_profiles(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key), TemporaryDirectory() as directory:
                result = simulate(profile.key, directory)
                self.assertEqual(result["calculator"] is None, profile.data_format == 4)
                self.assertGreaterEqual(result["changed_settings_bytes"], 2)
                self.assertEqual(result["restored_sha256"], result["original_sha256"])
                self.assertEqual(result["recovered_sha256"], result["original_sha256"])
                for name, receipt in result["receipts"].items():
                    backup = load_eeprom_backup(receipt["backup_path"])
                    self.assertEqual(backup.identity.profile, profile)
                    self.assertEqual(backup.sha256, receipt["prewrite_backup_sha256"])
                    self.assertEqual(receipt["outcome"], "cancelled" if name == "interrupt" else "verified")
                json.dumps(result)
