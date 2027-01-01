"""Step 1: strict agent speech never changes to a local voice."""
import io
import json
import time
import unittest
from unittest import mock

from test_speakable import _ServerEnv


class AgentVoiceTest(_ServerEnv):
    def setUp(self):
        s = self.server
        saved = dict(s.CFG)
        self.addCleanup(lambda: (s.CFG.clear(), s.CFG.update(saved)))
        s.CFG.update(tts="elevenlabs", eleven_on=True, eleven_voice="fake-voice", tts_fallback="espeak")
        s.Speaker.stop()
        self.addCleanup(s.Speaker.stop)
        with s.Speaker.cv:
            s._eleven_sticky.update(reply=None, kind="")
        self.events = []
        p = mock.patch.object(s.BUS, "pub", side_effect=lambda **event: self.events.append(event))
        p.start()
        self.addCleanup(p.stop)
        for obj, name, value in ((s.eleven, "has_key", True), (s.eleven, "voices", [{"id": "fake-voice"}]),
                                 (s.shutil, "which", "/bin/espeak-ng")):
            p = mock.patch.object(obj, name, return_value=value)
            p.start()
            self.addCleanup(p.stop)

    def test_strict_rejects_every_local_path_without_synth(self):
        s = self.server
        with mock.patch.object(s, "synth") as synth:
            self.assertIsNone(s.speak_sentence("Local.", s.Speaker.gen, engine="espeak", strict=True))
            self.assertIsNone(s.speak_sentence("Local flag.", s.Speaker.gen, local=True, strict=True))
            s.CFG["eleven_on"] = False
            self.assertIsNone(s.speak_sentence("Off.", s.Speaker.gen, engine="elevenlabs", strict=True))
            s.CFG["eleven_on"] = True
            with s.Speaker.cv:
                s._eleven_sticky.update(reply="same", kind="cap")
            self.assertIsNone(s.speak_sentence("Sticky.", s.Speaker.gen, "same", "elevenlabs", strict=True))
            with s.Speaker.cv:
                s._eleven_sticky.update(reply=None, kind="")
            old = s.Speaker.gen
            s.Speaker.cut_cloud()
            self.assertIsNone(s.speak_sentence("Stale.", old, engine="elevenlabs", strict=True))
            self.assertIsNone(s.speak_sentence("Requeued.", old, engine="espeak", strict=True))
            synth.assert_not_called()
        self.assertFalse(any(e["t"] == "spk_skip" for e in self.events))

    def test_strict_cloud_error_keeps_sticky_without_local_synth(self):
        s = self.server
        with mock.patch.object(s.eleven, "reserve"), mock.patch.object(s.eleven, "settle"), \
             mock.patch.object(s.eleven, "speak", side_effect=s.eleven.ElevenError("cap", 429, True)), \
             mock.patch.object(s, "synth") as synth:
            self.assertIsNone(s.speak_sentence("Cap.", s.Speaker.gen, "r1", "elevenlabs", strict=True))
            synth.assert_not_called()
        self.assertEqual(s._eleven_sticky["kind"], "cap")
        self.assertFalse(self.events)

    def test_non_strict_and_non_eleven_modes_still_synth(self):
        s = self.server
        with mock.patch.object(s, "synth", return_value=(b"audio", 1.0)) as synth:
            self.assertEqual(s.speak_sentence("Normal.", s.Speaker.gen, engine="espeak"), (b"audio", 1.0, "espeak"))
            s.CFG["tts"] = "espeak"
            self.assertEqual(s.speak_sentence("Strict local mode.", s.Speaker.gen, engine="espeak", strict=True),
                             (b"audio", 1.0, "espeak"))
            self.assertEqual(synth.call_count, 2)

    def test_maker_skips_strict_rewritten_item_once(self):
        s = self.server
        S = s.Speaker
        with S.cv:
            S.strict.add(41)
            S.todo = [(S.gen, 41, "Rewritten.", False, "espeak", "r1", True)]
        with mock.patch.object(S.cv, "wait", side_effect=StopIteration), mock.patch.object(s, "synth") as synth:
            with self.assertRaises(StopIteration):
                S._maker()
            synth.assert_not_called()
        self.assertEqual([e["id"] for e in self.events if e["t"] == "spk_skip"], [41])
        self.assertNotIn(41, S.strict)

    def test_maker_reads_strict_in_the_block_that_pops(self):
        s = self.server
        S = s.Speaker
        real, fired = S.cv, []

        class CV:                      # a stop() slips in the moment the lock is released after the pop
            def __enter__(self):
                return real.__enter__()

            def __exit__(self, *a):
                r = real.__exit__(*a)
                if not fired:
                    fired.append(1)
                    S.strict.clear()
                return r

            def __getattr__(self, n):
                return getattr(real, n)
        with real:
            S.strict.add(42)
            S.todo = [(S.gen, 42, "Race.", False, "elevenlabs", "r1", False)]
        with mock.patch.object(S, "cv", CV()), mock.patch.object(S.cv, "wait", side_effect=StopIteration), \
             mock.patch.object(s, "speak_sentence", return_value=None) as sp:
            with self.assertRaises(StopIteration):
                S._maker()
        self.assertTrue(sp.call_args.kwargs["strict"])

    def test_cut_cloud_skips_strict_drops_and_keeps_rewritten_strict(self):
        s = self.server
        S = s.Speaker
        with S.cv:
            S.strict.update((1, 2, 3, 4, 5))
            S.todo = [(S.gen, 1, "cloud", False, "elevenlabs", "r1", False),
                      (S.gen, 5, "local", False, "espeak", "r1", True)]
            S.ready = [(S.gen, 2, "cloud", b"", 22050, None, None, 1, False, "elevenlabs", "r1")]
            S.making_item = (S.gen, 3, "cloud", False, "elevenlabs", "r1", False)
            S.current_engine, S.current_sid = "elevenlabs", 4
        S.cut_cloud()
        skips = [e["id"] for e in self.events if e["t"] == "spk_skip"]
        self.assertEqual(skips, [1, 2, 3, 4])
        self.assertFalse(any(e["t"] == "spk_done" for e in self.events))
        self.assertEqual([x[1] for x in S.todo], [5])
        self.assertIn(5, S.strict)
        with mock.patch.object(s, "synth") as synth:
            self.assertIsNone(s.speak_sentence("local", S.gen, "r1", S.todo[0][4], S.todo[0][6], strict=True))
            synth.assert_not_called()
        S.cut_cloud()
        self.assertEqual([e["id"] for e in self.events if e["t"] == "spk_skip"], skips)

    def test_epoch_drop_skips_and_stop_clears_strict(self):
        s = self.server
        S = s.Speaker
        with mock.patch.object(S, "_start"):
            S.stop(epoch=10)
            S.say("Old.", 9, epoch=9, strict=True)
            self.assertEqual([e["id"] for e in self.events if e["t"] == "spk_skip"], [9])
            self.assertNotIn(9, S.strict)
            S.say("New.", 10, epoch=10, strict=True)
            self.assertIn(10, S.strict)
            S.stop()
            self.assertFalse(S.strict)

    def test_strict_tts_returns_no_voice_and_does_not_open_follow_window(self):
        s = self.server
        h = object.__new__(s.Handler)
        h.path = "/api/tts"
        h.headers = {"X-Nixi-Token": s.TOKEN}
        h.wfile = io.BytesIO()
        h._host_ok = lambda: True
        h._body = lambda: json.dumps({"text": "Hello.", "strict": True}).encode()
        h.send_response = mock.Mock()
        h.send_header = mock.Mock()
        h.end_headers = mock.Mock()
        with mock.patch.object(s, "synth") as synth:
            s.CFG["eleven_on"] = False
            h.do_POST()
            synth.assert_not_called()
        h.send_response.assert_called_with(204)
        s.Wake.talking_until(time.monotonic() - 1, False)
        self.assertFalse(s.Wake.window_open())

    def test_say_endpoint_passes_strict_to_speaker(self):
        s = self.server
        h = object.__new__(s.Handler)
        h.path = "/api/say"
        h.headers = {"X-Nixi-Token": s.TOKEN}
        h._host_ok = lambda: True
        h._body = lambda: json.dumps({"text": "Hello.", "id": 17, "strict": True}).encode()
        h._json = mock.Mock()
        with mock.patch.object(s.Speaker, "say") as say:
            h.do_POST()
        say.assert_called_once_with("Hello.", 17, None, True, None, strict=True)


class AgentEndpointsTest(_ServerEnv):
    TURN = "0123abcd-4567-89ef-0123-456789abcdef"

    def setUp(self):
        s = self.server
        saved = dict(s.CFG)
        self.addCleanup(lambda: (s.CFG.clear(), s.CFG.update(saved)))
        s.CFG["agent_voice_mute"] = []
        self.events = []
        for obj, name, value in ((s.BUS, "pub", None), (s.Wake, "asleep", False), (s.Ambient, "meeting", False),
                                 (s.BUS, "subs", [object()])):
            p = mock.patch.object(obj, name, **({"side_effect": lambda **e: self.events.append(e)} if name == "pub" else {"new": value}))
            p.start()
            self.addCleanup(p.stop)

    def body(self, **kw):
        return {"from": "claude", "name": "proj", "turn": self.TURN, "text": "Done.", "kind": "short", **kw}

    def post(self, path, body, token=None):
        s = self.server
        h = object.__new__(s.Handler)
        h.path = path
        h.headers = {"X-Nixi-Token": token or s.TOKEN}
        h._host_ok = lambda: True
        h._body = lambda: json.dumps(body).encode()
        h._json = mock.Mock()
        h.do_POST()
        return h._json.call_args.args

    def test_ready_reasons(self):
        s = self.server
        self.assertEqual(s.agent_say_ready("claude"), {"speak": True})
        s.CFG["agent_voice_mute"] = ["codex"]
        self.assertEqual(s.agent_say_ready("codex")["reason"], "muted-agent")
        with mock.patch.object(s.Wake, "asleep", True):
            self.assertEqual(s.agent_say_ready("claude")["reason"], "hidden")
        with mock.patch.object(s.Ambient, "meeting", True):
            self.assertEqual(s.agent_say_ready("claude"), {"speak": True, "held": "meeting"})     # written, shown as text (#216)
        with mock.patch.object(s.Ambient, "phone_call", True):
            self.assertEqual(s.agent_say_ready("claude"), {"speak": True, "held": "call"})
        with mock.patch.object(s.Ambient, "meeting", True), mock.patch.object(s.Wake, "asleep", True):
            self.assertEqual(s.agent_say_ready("claude")["reason"], "hidden")
        self.assertFalse(s.agent_say_ready("x")["speak"])

    def test_accept_publishes_and_each_reason(self):
        s = self.server
        self.assertEqual(self.post("/api/agent-say", self.body())[0], {"accepted": True})
        self.assertEqual([e["t"] for e in self.events], ["agent_say"])
        self.assertEqual(self.events[0]["turn"], self.TURN)
        self.events.clear()
        s.CFG["agent_voice_mute"] = ["claude"]
        self.assertEqual(self.post("/api/agent-say", self.body())[0]["reason"], "muted-agent")
        s.CFG["agent_voice_mute"] = []
        with mock.patch.object(s.Wake, "asleep", True):
            self.assertEqual(self.post("/api/agent-say", self.body())[0]["reason"], "hidden")
        with mock.patch.object(s.BUS, "subs", []):
            self.assertEqual(self.post("/api/agent-say", self.body())[0]["reason"], "no-page")
        self.assertFalse(self.events)

    def test_meeting_and_call_publish_text_only(self):
        s = self.server
        self.assertEqual(self.post("/api/agent-say", self.body())[0], {"accepted": True})
        self.assertNotIn("quiet", self.events[-1])                                         # not held: spoken as today
        for cue in ("meeting", "phone_call"):
            with mock.patch.object(s.Ambient, cue, True):
                self.assertEqual(self.post("/api/agent-say", self.body())[0], {"accepted": True}, cue)
            self.assertIs(self.events[-1]["quiet"], True, cue)

    def test_display_holds(self):
        s = self.server
        for dnd, locked, fullscreen, meeting, proactive, reason in (
                (True, True, True, False, True, "dnd"),
                (False, True, True, True, True, "locked"),
                (False, False, True, False, True, "fullscreen"),
                (False, False, True, True, False, "fullscreen")):
            with mock.patch.dict(s.CFG, {"proactive": proactive}), mock.patch.multiple(
                    s.Ambient, dnd=dnd, locked=locked, fullscreen=fullscreen and proactive, meeting=meeting), \
                    mock.patch.object(s.Desk, "locked", return_value=locked), \
                    mock.patch.object(s.Desk, "ask", return_value={"fullscreen": 2 if fullscreen else 0}), \
                    mock.patch.object(s, "agent_say_run") as run:
                with self.subTest(reason=reason, proactive=proactive, check="ready"):
                    self.assertEqual(self.post("/api/agent-say/ready", {"from": "claude"})[0],
                                     {"speak": True, "held": reason})
                with self.subTest(reason=reason, proactive=proactive, check="accept"):
                    self.assertEqual(self.post("/api/agent-say", self.body())[0], {"accepted": True})
                    self.assertIs(self.events[-1]["quiet"], True)
                    self.assertEqual(self.events[-1]["hold"], reason)
                with self.subTest(reason=reason, proactive=proactive, check="speech"):
                    self.assertEqual(self.post("/api/agent-say/check", {"from": "claude"})[0],
                                     {"go": False, "held": True})
                with self.subTest(reason=reason, proactive=proactive, check="text"):
                    self.assertEqual(self.post("/api/agent-say/check", {"from": "claude", "text": True})[0],
                                     {"go": False})
                run.assert_not_called()

    def test_bad_input_and_secret(self):
        for kw in ({"from": "bob"}, {"kind": "long"}, {"turn": "../x"}, {"turn": 5}, {"name": 5},
                   {"text": "t" * 2001}, {"text": ""}, {"text": 5}):
            self.assertEqual(self.post("/api/agent-say", self.body(**kw))[0]["reason"], "bad-input", kw)
        self.assertEqual(self.post("/api/agent-say", self.body(text="password: hunter2"))[0]["reason"], "secret")
        self.assertFalse(self.events)

    def test_name_is_cut_or_dropped_never_refused(self):
        self.assertEqual(self.post("/api/agent-say", self.body(name="my project " * 10))[0], {"accepted": True})
        self.assertEqual(self.events[-1]["name"], ("my project " * 10)[:80])
        self.assertEqual(self.post("/api/agent-say", self.body(name="password: hunter2"))[0], {"accepted": True})
        self.assertEqual(self.events[-1]["name"], "")

    def test_check_also_applies_ready(self):
        s = self.server
        with mock.patch.object(s, "agent_say_run", return_value=True) as run:
            self.assertEqual(self.post("/api/agent-say/check", {"from": "claude"})[0], {"go": True})
            for frm in ("bob", None, 5):
                self.assertEqual(self.post("/api/agent-say/check", {"from": frm})[0], {"go": False}, frm)
            self.assertEqual(self.post("/api/agent-say/check", [])[0], {"go": False})
            s.CFG["agent_voice_mute"] = ["claude"]
            self.assertEqual(self.post("/api/agent-say/check", {"from": "claude"})[0], {"go": False})
            s.CFG["agent_voice_mute"] = []
            with mock.patch.object(s.Ambient, "meeting", True):
                self.assertEqual(self.post("/api/agent-say/check", {"from": "claude"})[0], {"go": False, "held": True})
            with mock.patch.object(s.Ambient, "phone_call", True):
                self.assertEqual(self.post("/api/agent-say/check", {"from": "claude"})[0], {"go": False, "held": True})
            with mock.patch.object(s.Wake, "asleep", True):
                self.assertEqual(self.post("/api/agent-say/check", {"from": "claude"})[0], {"go": False})
            self.assertEqual(run.call_count, 1)

    def test_check_text_mode_never_speaks(self):
        s = self.server
        text = lambda frm="claude": self.post("/api/agent-say/check", {"from": frm, "text": True})[0]
        with mock.patch.object(s, "agent_say_run", return_value=True) as run:
            self.assertEqual(text(), {"go": True})
            for cue in ("meeting", "phone_call"):
                with mock.patch.object(s.Ambient, cue, True):
                    self.assertEqual(text(), {"go": True}, cue)
            for cue in ("dnd", "locked", "fullscreen"):
                with mock.patch.dict(s.CFG, {"proactive": True}), mock.patch.object(s.Ambient, cue, True), \
                        mock.patch.object(s.Ambient, "meeting", True):
                    self.assertEqual(text(), {"go": False}, cue)
            with mock.patch.dict(s.CFG, {"proactive": False}), mock.patch.object(s.Ambient, "meeting", True), \
                    mock.patch.object(s.Desk, "locked", return_value=False), \
                    mock.patch.object(s.Desk, "ask", return_value={"fullscreen": 2}):
                self.assertEqual(text(), {"go": False})                                    # the desk is asked with sensing off
            with mock.patch.object(s.Wake, "asleep", True):
                self.assertEqual(text(), {"go": False})
            s.CFG["agent_voice_mute"] = ["claude"]
            self.assertEqual(text(), {"go": False})
            self.assertEqual(text("bob"), {"go": False})
            run.assert_not_called()

    def test_more_validates_turn(self):
        s = self.server
        with mock.patch.object(s, "agent_say_run", return_value=True) as run:
            self.assertEqual(self.post("/api/agent-say/more", {"turn": self.TURN})[0], {"ok": True})
            run.assert_called_once_with(["more", self.TURN], None)
            for bad in ({}, {"turn": "../x"}, {"turn": 5}, []):
                self.assertEqual(self.post("/api/agent-say/more", bad)[0], {"ok": False}, bad)
            self.assertEqual(run.call_count, 1)

    def test_token_reach(self):
        s = self.server
        tool = s.TOOL_TOKEN
        self.assertEqual(self.post("/api/agent-say/ready", {"from": "claude"}, tool)[0], {"speak": True})
        self.assertEqual(self.post("/api/agent-say", self.body(), tool)[0], {"accepted": True})
        for path in ("/api/agent-say/check", "/api/agent-say/more", "/api/say"):
            self.assertEqual(self.post(path, {"text": "x"}, tool), ({"error": "forbidden"}, 403), path)

    def test_check_fails_closed_and_more_starts_without_shell(self):
        s = self.server
        with mock.patch.object(s.shutil, "which", return_value=None):
            self.assertEqual(self.post("/api/agent-say/check", {"from": "claude"})[0], {"go": False})
            self.assertEqual(self.post("/api/agent-say/more", {"turn": self.TURN})[0], {"ok": False})
        with mock.patch.object(s.shutil, "which", return_value="/bin/agent-say"), \
             mock.patch.object(s.subprocess, "run", side_effect=s.subprocess.TimeoutExpired("x", 3)) as run:
            self.assertEqual(self.post("/api/agent-say/check", {"from": "claude"})[0], {"go": False})
            self.assertEqual(run.call_args.args[0], ["/bin/agent-say", "held"])
            self.assertEqual(run.call_args.kwargs["timeout"], 3)
            self.assertNotIn("shell", run.call_args.kwargs)
        with mock.patch.object(s.shutil, "which", return_value="/bin/agent-say"), \
             mock.patch.object(s.subprocess, "run", return_value=mock.Mock(returncode=0)):
            self.assertEqual(self.post("/api/agent-say/check", {"from": "claude"})[0], {"go": True})
        with mock.patch.object(s.shutil, "which", return_value="/bin/agent-say"), \
             mock.patch.object(s.subprocess, "run", return_value=mock.Mock(returncode=1)):
            self.assertEqual(self.post("/api/agent-say/check", {"from": "claude"})[0], {"go": False})
        with mock.patch.object(s.shutil, "which", return_value="/bin/agent-say"), \
             mock.patch.object(s.subprocess, "Popen") as popen:
            self.assertEqual(self.post("/api/agent-say/more", {"turn": self.TURN})[0], {"ok": True})
            self.assertEqual(popen.call_args.args[0], ["/bin/agent-say", "more", self.TURN])
            self.assertNotIn("shell", popen.call_args.kwargs)

    def test_mute_setting_default_and_validation(self):
        s = self.server
        self.assertEqual(s.DEFAULTS["agent_voice_mute"], [])
        self.post("/api/settings", {"agent_voice_mute": ["codex", "codex"]}, token=s.TOKEN)
        self.assertEqual(s.CFG["agent_voice_mute"], ["codex"])
        self.post("/api/settings", {"agent_voice_mute": ["nobody"]}, token=s.TOKEN)
        self.assertEqual(s.CFG["agent_voice_mute"], ["codex"])

    def test_agent_voice_patch(self):
        s = self.server
        self.enterContext(mock.patch.object(s.Wake, "ensure"))
        self.enterContext(mock.patch.object(s, "state_info", side_effect=lambda: {"agent_voice_mute": s.CFG["agent_voice_mute"]}))
        self.post("/api/settings", {"agent_voice_mute": ["claude"]}, token=s.TOKEN)
        for patch, expected in (({"codex": False}, ["claude", "codex"]),
                                ({"claude": True, "agy": False}, ["codex", "agy"])):
            reply = self.post("/api/settings", {"agent_voice": patch}, token=s.TOKEN)
            self.assertEqual(reply, ({"agent_voice_mute": expected},))
            self.assertEqual(s.CFG["agent_voice_mute"], expected)
        for patch in (None, ["codex"], {"codex": True, "nobody": False}, {"agy": 1}, {"agy": "false"}):
            with self.subTest(patch=patch):
                self.assertEqual(self.post("/api/settings", {"agent_voice": patch}, token=s.TOKEN)[1], 400)
                self.assertEqual(s.CFG["agent_voice_mute"], ["codex", "agy"])


if __name__ == "__main__":
    unittest.main()
