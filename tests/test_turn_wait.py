"""#198 step 3: the end-of-speech waits are a setting (O1)."""

import json
from pathlib import Path

import turn_clips
from test_speakable import _ServerEnv

BASELINE = json.loads((Path(__file__).resolve().parent / "fixtures" / "turns" / "baseline.json").read_text())


class TurnWaitTest(_ServerEnv):
    def setUp(self):
        s = self.server
        saved = dict(s.CFG)
        self.addCleanup(lambda: (s.CFG.clear(), s.CFG.update(saved)))

    def end_frame(self, value):
        clean = next(c for c in turn_clips.build_clips() if c.name == "clean")
        return turn_clips.replay_clip(self.server, clean, cfg_overrides={"turn_wait": value}).end_frame

    def test_default_is_normal_and_normal_is_todays_waits(self):
        s = self.server
        self.assertEqual(s.DEFAULTS["turn_wait"], "normal")
        self.assertEqual(s.SHARED_RULES["turn_wait"], ("enum", ("relaxed", "normal", "quick")))
        s.CFG["turn_wait"] = "normal"
        self.assertEqual(s.turn_wait(), (1.2, 1.6))            # Listen, as before #198
        self.assertEqual(s.turn_wait(wake=True), (0.7, 1.3))   # Wake, as before #198

    def test_each_value_sets_both_loops(self):
        s = self.server
        for value, listen, wake in (("relaxed", (1.6, 2.0), (0.9, 1.6)), ("normal", (1.2, 1.6), (0.7, 1.3)),
                                    ("quick", (0.8, 1.2), (0.5, 1.0))):
            s.CFG["turn_wait"] = value
            self.assertEqual(s.turn_wait(), listen, value)
            self.assertEqual(s.turn_wait(wake=True), wake, value)

    def test_a_bad_stored_value_falls_back_to_normal(self):
        s = self.server
        for bad in ("fast", "", None, 3):
            s.CFG["turn_wait"] = bad
            self.assertEqual(s.turn_wait(), (1.2, 1.6))
            self.assertEqual(s.turn_wait(wake=True), (0.7, 1.3))

    def test_listen_ends_the_clean_clip_sooner_when_quick_and_later_when_relaxed(self):
        normal, quick, relaxed = self.end_frame("normal"), self.end_frame("quick"), self.end_frame("relaxed")
        self.assertEqual(normal, BASELINE["clean"]["end_frame"])    # O8: the default is today's number
        self.assertEqual(normal - quick, 10)                         # 0.4 s sooner, in 40 ms frames
        self.assertEqual(relaxed - normal, 10)                       # 0.4 s later

    def test_diagnostics_names_the_setting(self):
        s = self.server
        s.CFG["turn_wait"] = "quick"
        self.assertIn("turn_wait=quick", s.diagnostics())
