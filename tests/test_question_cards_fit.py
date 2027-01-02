"""The cards that ask for a decision: what their buttons send, and that all of it can be read and clicked (#301, tests/question_cards_fit.mjs)."""
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "app/static/style"))
import gallery  # noqa: E402


@unittest.skipUnless(shutil.which("node") and shutil.which("chromium"), "needs node and chromium")
class QuestionCardsFit(unittest.TestCase):
    def test_the_cards(self):
        for mode in ("dark", "light"):
            with self.subTest(mode), gallery.page() as (cdp, url):
                r = subprocess.run(["node", str(REPO / "tests/question_cards_fit.mjs"), str(cdp), url, mode], capture_output=True, text=True, timeout=240)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("all ok", r.stdout)


if __name__ == "__main__":
    unittest.main()
