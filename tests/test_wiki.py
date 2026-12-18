"""Check the guide in the repository and the separate GitHub Wiki export."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools import check_wiki


class GuideTests(unittest.TestCase):
    def test_guide_and_staged_targets(self):
        pages = check_wiki.check(check_wiki.ROOT)
        self.assertIn(f"{check_wiki.GITHUB}/wiki/Connector-directory", pages["Home.md"])
        self.assertIn(f"{check_wiki.GITHUB}/wiki/Fault-lights", pages["_Sidebar.md"])
        self.assertIn("not responsible or liable", pages["_Footer.md"])
        for name in ("_Footer.md", "Home.md", "Contribute.md", "Firmware.md"):
            with self.subTest(page=name):
                self.assertIn("mailto:contact@openmaxfire.com", pages[name])
                self.assertIn(f"{check_wiki.GITHUB}/issues/new?template=preservation_lead.yml", pages[name])
        self.assertTrue((check_wiki.ROOT / ".github/ISSUE_TEMPLATE/preservation_lead.yml").is_file())
        self.assertIn(f"{check_wiki.RAW}/preservation/", pages["Main-board.md"])
        self.assertIn("blob/main/preservation/original/manuals/", pages["Archive.md"])

    def test_wiki_anchors_and_case(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        wiki = root / "wiki"
        wiki.mkdir()
        (wiki / "Light.md").write_text("# Light\n\n## Fan\n\n## Fan\n", encoding="utf-8")
        home = wiki / "Home.md"
        for reference, expected in (("light.md", "missing|wrong case"), ("Light.md#missing", "unknown heading"),
                                    ("#home", "orphan page")):
            home.write_text(f"# Home\n[link]({reference})", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, expected):
                check_wiki.check(root)
        home.write_text("# Home\n[Fan](Light.md#fan-1)\n\n```md\n[demo](Other.md)\n```\n",
                        encoding="utf-8")
        result = check_wiki.check(root)["Home.md"]
        self.assertIn("/wiki/Light#fan-1", result)
        self.assertIn("[demo](Other.md)", result)
