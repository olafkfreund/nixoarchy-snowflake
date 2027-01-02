"""The showcase covers every phrase, setting, key, character and plugin the code has (#290)."""

import re
import struct
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "docs/media"))
import coverage

sys.path.insert(0, str(coverage.ROOT / "app"))
import quick

AGENT, PAGE = "the agent", "the page"
# the README's examples: what must happen with each sentence
SAY = {"A task": AGENT, "An explanation": AGENT, "Your screen": (PAGE, "LOOK_RE"), "Stopping": (PAGE, "STOP_ONLY"),
       "Music": ["playerctl", "next"], "A timer": {"say": "Timer set for 10 minutes."}, "WhatsApp": {"whatsapp": {"do": "summary", "name": "sam"}},
       "Your phone": {"phone": {"do": "ring", "name": None, "generic": True}}, "Your day": {"whats_next": True},
       "His memory": (PAGE, "MEM_ADD"), "Another machine": {"visit": {"machine": "razer", "q": "load"}}}


class ShowcaseTest(unittest.TestCase):
    def test_showcase_covers_the_code(self):
        src, problems = coverage.check()
        self.assertGreater(len(src), 200)
        self.assertEqual(problems, [], "\nupdate docs/SHOWCASE.md, then: python3 docs/media/coverage.py --write <main sha>")

    def test_a_missing_example_is_noticed(self):
        tour = coverage.TOUR.read_text()
        self.assertEqual(coverage.without_example(coverage.ROOT, tour), [])
        for line, item in (("Operating the phone's screen", "phrase:phone_home"), ("The agent's own desktop.", "desk:show"),
                           ("**Locking:**", "quick: "),
                           ("**A note for one app", "page:APP_ADD")):
            cut = "\n".join(l for l in tour.splitlines() if line not in l)
            self.assertNotEqual(cut, tour)
            self.assertTrue(any(m.startswith(item) for m in coverage.without_example(coverage.ROOT, cut)), item)

    def test_a_missing_row_is_noticed(self):
        coverage._self_test()


class ReadmeTest(unittest.TestCase):
    """The clip and the examples at the top of the README (#285)."""
    readme = (coverage.ROOT / "README.md").read_text()

    def test_the_clip(self):
        top = self.readme[:self.readme.index("\n## ")]
        img = re.search(r'<img src="(docs/media/clip\.gif)" width="\d+" alt="([^"]{80,})">', top)
        self.assertTrue(img, "the clip, with a text that tells the story, stands above the first heading")
        gif = (coverage.ROOT / img[1]).read_bytes()
        self.assertEqual(gif[:6], b"GIF89a")
        self.assertEqual(struct.unpack("<HH", gif[6:10]), (600, 467))       # a first frame of another size stretches everything
        self.assertLessEqual(len(gif), 4_000_000)
        secs = sum(struct.unpack("<H", d)[0] for d in re.findall(rb"\x21\xf9\x04.(..).\x00[\x2c\x21]", gif, re.S)) / 100
        self.assertTrue(20 <= secs <= 40, secs)
        film = re.search(r'href="(docs/media/promo/promo\.mp4)"', top)
        self.assertTrue(film and (coverage.ROOT / film[1]).is_file())

    def test_the_examples(self):
        rows = re.findall(r"^\| ([^|]+) \| “([^”]+)” \| ([^|]+) \|$", self.readme, re.M)
        self.assertEqual([r[0] for r in rows], list(SAY))
        page = (coverage.ROOT / "app/static/index.html").read_text()
        for what, said, who in rows:
            want, calls = SAY[what], []
            with self.subTest(said), mock.patch.object(quick, "visit_names", lambda: ["razer"]), mock.patch.object(quick.threading, "Timer"), \
                    mock.patch.object(quick, "_spawn"), mock.patch("shutil.which", lambda name, *a, **k: f"/bin/{name}"), \
                    mock.patch("subprocess.run", side_effect=lambda a, **k: calls.append(a) or mock.Mock(returncode=0, stdout="", stderr="")):
                self.assertEqual(who.startswith("the agent"), want == AGENT or what == "Your screen")
                if isinstance(want, tuple):
                    body, flags = re.search(rf"^const {want[1]}=/(.+?)/(i?)[;,]", page, re.M).groups()
                    self.assertRegex(said, re.compile(body, re.I if flags else 0))
                    continue
                got = quick.handle(said)
                if want == AGENT:
                    self.assertIsNone(got)
                elif isinstance(want, list):
                    self.assertEqual(calls, [want])
                else:
                    self.assertEqual({k: got.get(k) for k in want}, want)


if __name__ == "__main__":
    unittest.main()
