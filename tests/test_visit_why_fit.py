"""The fan question and the written answer, in headless Chromium."""
import json
import shutil
import subprocess
import unittest

import test_style_fit as style
from test_visit_why_two import ANSWER, READINGS

import lang
from visit_why import words


@unittest.skipUnless(shutil.which("node") and (shutil.which("chromium") or shutil.which("chromium-browser")), "needs node and chromium")
class VisitWhyFit(unittest.TestCase):
    def test_the_question_and_the_answer(self):
        note = "\n".join(words(READINGS))
        cards = [dict(t="visit_ask", id=code, why="fan", name="P620", note=note,
                      q=lang.lines(code)["visit.ask_fan"].format(machine="P620"),
                      hint=lang.lines(code)["visit.fan_consent"].format(machine="P620")) for code in lang.LANGS]
        with style.gallery.page() as (cdp, url):
            got = subprocess.run(["node", str(style.REPO / "tests/visit_why_fit.mjs"), str(cdp), url, json.dumps(cards), ANSWER],
                                 capture_output=True, text=True, timeout=120)
        self.assertEqual(got.returncode, 0, got.stdout + got.stderr)


if __name__ == "__main__":
    unittest.main()
