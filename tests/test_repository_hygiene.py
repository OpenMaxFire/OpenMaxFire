import importlib.util
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/check_repository.py"
SPEC = importlib.util.spec_from_file_location("check_repository", TOOL)
assert SPEC is not None and SPEC.loader is not None
CHECK_REPOSITORY = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = CHECK_REPOSITORY
SPEC.loader.exec_module(CHECK_REPOSITORY)


class RepositoryHygieneTests(unittest.TestCase):
    def test_complete_repository_is_structurally_valid(self):
        report = CHECK_REPOSITORY.run_checks(ROOT)
        self.assertGreater(report.repository_files, 700)
        self.assertGreater(report.jsonl_records, 1_000)
        self.assertGreater(report.markdown_links, 250)
        self.assertGreater(report.manifest_entries, 100)


if __name__ == "__main__":
    unittest.main()
