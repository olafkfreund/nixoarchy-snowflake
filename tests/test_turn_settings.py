"""#198: the server itself accepts, stores and gives back the turn-taking settings."""

import json
from unittest import mock

from test_speakable import _ServerEnv


class TurnSettingsTest(_ServerEnv):
    def setUp(self):
        s = self.server
        saved = dict(s.CFG)
        self.addCleanup(lambda: (s.CFG.clear(), s.CFG.update(saved)))
        for patch in (mock.patch.object(s.quick, "projects", return_value={}),
                      mock.patch.object(s.subprocess, "run", side_effect=FileNotFoundError),
                      mock.patch.object(s, "_run", side_effect=AssertionError("unexpected shell IPC")),
                      mock.patch.object(s, "_gog", side_effect=AssertionError("unexpected gog")),
                      mock.patch.object(s.Wake, "ensure")):
            patch.start()
            self.addCleanup(patch.stop)

    def post(self, body):
        s = self.server
        handler = s.Handler.__new__(s.Handler)
        handler.path = "/api/settings"
        handler.headers = {"Host": "localhost", "X-Nixi-Token": s.TOKEN}
        with mock.patch.object(handler, "_body", return_value=json.dumps(body).encode()), \
             mock.patch.object(handler, "_json", side_effect=lambda obj, code=200: (obj, code)):
            return handler.do_POST()

    def stored(self, key):
        """What a fresh read of the user's config file holds, not only the live CFG."""
        return json.loads(self.server.CONF_PATH.read_text()).get(key)

    def test_turn_wait_is_stored_and_given_back(self):
        s = self.server
        for value in ("relaxed", "quick", "normal"):
            got, code = self.post({"turn_wait": value})
            self.assertEqual(code, 200, got)
            self.assertEqual(got["turn_wait"], value)                 # the page reads it from here
            self.assertEqual(s.CFG["turn_wait"], value)
            self.assertEqual(self.stored("turn_wait"), value)
            self.assertEqual(s.state_info()["turn_wait"], value)

    def test_an_unknown_turn_wait_is_refused_and_nothing_is_stored(self):
        s = self.server
        self.post({"turn_wait": "quick"})
        for bad in ("fast", "", None, 1, ["quick"]):
            got, code = self.post({"turn_wait": bad, "follow_up": 9})
            self.assertEqual(code, 400, bad)
            self.assertIn("error", got)
            self.assertEqual(s.CFG["turn_wait"], "quick")
            self.assertEqual(self.stored("turn_wait"), "quick")
            self.assertNotEqual(s.CFG.get("follow_up"), 9)             # the whole call is refused

    def test_a_malformed_stored_turn_wait_reads_as_normal(self):
        s = self.server
        for bad in ([], {}, ["quick"], 3, "fast"):
            s.CFG["turn_wait"] = bad                                   # a hand-edited config file
            self.assertEqual(s.state_info()["turn_wait"], "normal", bad)

    def test_stt_early_post_round_trip_and_invalid_values(self):
        s = self.server
        self.assertEqual(s.DEFAULTS["stt_early"], "auto")
        self.assertEqual(s.SHARED_RULES["stt_early"], ("enum", ("auto", "on", "off")))
        for value in ("auto", "on", "off"):
            with self.subTest(value=value):
                got, code = self.post({"stt_early": value})
                self.assertEqual(code, 200, got)
                self.assertEqual(got["stt_early"], value)
                self.assertEqual(self.stored("stt_early"), value)
                self.assertEqual(s.state_info()["stt_early"], value)
        for bad in ("fast", "", None, True, 1, ["on"], {"value": "on"}):
            with self.subTest(bad=bad):
                got, code = self.post({"stt_early": bad})
                self.assertEqual(code, 400, got)
                self.assertEqual(self.stored("stt_early"), "off")
                self.assertEqual(s.state_info()["stt_early"], "off")

    def test_noise_escape_post_round_trip_and_invalid_values(self):
        s = self.server
        self.assertIs(s.DEFAULTS["noise_escape"], False)
        self.assertEqual(s.SHARED_RULES["noise_escape"], ("bool",))
        for value in (True, False):
            got, code = self.post({"noise_escape": value})
            self.assertEqual(code, 200, got)
            self.assertIs(got["noise_escape"], value)
            self.assertIs(self.stored("noise_escape"), value)
            self.assertIs(s.state_info()["noise_escape"], value)
        for bad in ("true", 1, None, [], {}):
            got, code = self.post({"noise_escape": bad})
            self.assertEqual(code, 400, got)
            self.assertIs(self.stored("noise_escape"), False)
