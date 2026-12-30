"""The showcase covers every phrase, setting, key, character and plugin the code has (#290)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "docs/media"))
import coverage


class ShowcaseTest(unittest.TestCase):
    def test_showcase_covers_the_code(self):
        src, problems = coverage.check()
        self.assertGreater(len(src), 200)
        self.assertEqual(problems, [], "\nupdate docs/SHOWCASE.md, then: python3 docs/media/coverage.py --write <main sha>")

    def test_a_missing_row_is_noticed(self):
        coverage._self_test()


if __name__ == "__main__":
    unittest.main()
