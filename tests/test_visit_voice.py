"""A voice per sentence (#291): another machine's Nixi never sounds like yours, is never made in the cloud, and is silent once its visit ends."""
import io
import json
import threading
import time
import urllib.request
import wave
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv


def tone(rate=22050, secs=0.3):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(b"\x00\x20" * int(rate * secs))
    return buf.getvalue()


def wait_for(cond, secs=4):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


class Player:
    """Stands in for the audio player; keeps when it was started and killed."""
    log = []

    def __init__(self, rate):
        self.rate, self.stdin, self.dead = rate, mock.Mock(), False
        Player.log.append(("start", rate, time.monotonic()))

    def poll(self):
        return 0 if self.dead else None

    def kill(self):
        self.dead = True
        Player.log.append(("kill", self.rate, time.monotonic()))


class VoiceEnv(_ServerEnv):
    def setUp(self):
        s = self.server
        cfg, active = dict(s.CFG), s.lang.active
        self.addCleanup(lambda: (s.Speaker.stop(), s.CFG.clear(), s.CFG.update(cfg), setattr(s.lang, "active", active), setattr(s.VISITS, "current", None)))
        s.Speaker.stop()
        s.CFG.update(tts="auto", tts_fallback="auto", voice="girl", voice_by_character={}, kokoro_voice="", piper_voice="", eleven_on=False)
        self.events, self.made, self.fetched, self.have = [], [], [], None
        for name, new in (("kokoro_ready", lambda: True), ("piper_bin", lambda: "/bin/piper"), ("voice_ok", lambda n: self.have is None or n in self.have), ("fetch_voice", self.fetched.append),
                          ("piper_voice", lambda: "/voices/mine.onnx"), ("kokoro_synth", self.kokoro), ("piper_inproc", self.piper), ("make_player", Player), ("quiet", lambda: False)):
            self.patch(s, name, new)
        self.patch(s.shutil, "which", lambda n: "/bin/" + n)
        self.patch(s.BUS, "pub", lambda **e: self.events.append(e))
        self.cloud = self.patch(s.eleven, "speak", mock.Mock(side_effect=AssertionError("the cloud")))
        Player.log = []

    def patch(self, obj, name, new):
        p = mock.patch.object(obj, name, new)
        p.start()
        self.addCleanup(p.stop)
        return new

    def kokoro(self, text, voice, speed):
        self.made.append((text, "kokoro:" + voice, round(1 / speed, 2)))
        return tone(24000)

    def piper(self, model, text, pitch):
        self.made.append((text, "piper:" + Path(model).stem, pitch))
        return tone()

    def visit(self, voice="british", vid="v1"):
        self.server.VISITS.current = {"id": vid, "look": {"character": "skull", "voice": voice}}

    def cloud_on(self):
        s = self.server
        s.CFG.update(tts="elevenlabs", eleven_on=True, eleven_voice="abcdefghij1234")
        self.patch(s.eleven, "has_key", lambda: True)
        self.patch(s.eleven, "voices", lambda: [{"id": "abcdefghij1234"}])

    def skipped(self, sid):
        return any(e["t"] == "spk_skip" and e["id"] == sid for e in self.events)

    def played(self, sid):
        return any(e["t"] == "spk" and e["id"] == sid for e in self.events)


class GuestVoiceTest(VoiceEnv):
    def sound(self, preset, engine):
        return self.server._sound({**preset, "piper": Path(preset["model"]).stem} if preset.get("model") else preset, engine, True)

    def differs(self, a, b):
        return a[0] != b[0] or max(a[1], b[1]) / min(a[1], b[1]) >= 1.12

    def test_every_pair_in_every_language(self):
        s, n = self.server, 0
        self.patch(s, "piper_voice", lambda: s.voice_preset().get("piper") or "/voices/other.onnx")
        for code in ("en", "nb", "pl"):
            s.lang.active = code
            for mode in ("auto", "piper", "espeak", *(["kokoro"] if code == "en" else [])):
                s.CFG["tts"] = mode
                for have in (None, set()):                              # every model on disk, or none yet
                    self.have = have
                    for mine in s.VOICES:
                        for theirs in (*s.VOICES, None):
                            s.CFG["voice"] = mine
                            with self.subTest(code=code, mode=mode, have=have, mine=mine, theirs=theirs):
                                got = s.guest_voice(theirs)
                                own = s.own_sound(got["engine"], mode == "auto")
                                self.assertTrue(self.differs(self.sound(got["preset"], got["engine"]), own), (got, own))
                                n += 1
        self.assertGreater(n, 1000)

    def test_its_own_voice_when_that_differs(self):
        s = self.server
        for theirs, name in (("british", "bm_george"), ("deep", "am_onyx")):
            self.assertEqual(s.guest_voice(theirs)["preset"]["kokoro"], name)
        self.assertEqual(s.guest_voice("robot")["preset"]["espeak"], "en-us+m3")

    def test_pins_are_yours_only(self):
        s = self.server
        s.CFG.update(kokoro_voice="bm_george")
        self.assertNotEqual(s.guest_voice("british")["preset"]["kokoro"], "bm_george")      # your pinned voice is the one it would have had
        self.visit("deep")
        s.synth("Me.", local=True)
        s.speak_sentence("Guest.", s.Speaker.gen, guest=s.visit_voice("v1"))
        self.assertEqual([m[1] for m in self.made], ["kokoro:bm_george", "kokoro:am_onyx"])

    def test_a_missing_model_is_fetched_and_yours_speaks_at_another_pitch(self):
        s = self.server
        s.CFG["tts"], self.have = "piper", {"en_US-amy-medium"}
        got = s.guest_voice("british")
        self.assertEqual((self.fetched, got["preset"]["model"], got["preset"]["pitch"]), (["en_GB-alan-medium"], "/voices/mine.onnx", 0.84))
        self.visit()
        s.speak_sentence("Guest.", s.Speaker.gen, guest=s.visit_voice("v1"))
        self.assertEqual(self.made, [("Guest.", "piper:mine", 0.84)])

    def test_no_engine_no_voice(self):
        self.server.CFG["tts"] = "off"
        self.assertIsNone(self.server.guest_voice("british"))


class SentenceTest(VoiceEnv):
    def post(self, path, body):
        s = self.server
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", json.dumps(body).encode(), {"X-Nixi-Token": s.TOKEN, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()

    def setUp(self):
        super().setUp()
        s = self.server
        srv = s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler)
        srv.daemon_threads = True
        self.port = srv.server_port
        self.patch(s, "CFG", s.CFG)
        s.CFG["port"] = self.port
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))

    def test_both_ways_to_play_use_the_guest_s_voice(self):
        s = self.server
        self.visit()
        self.post("/api/say", {"text": "Me.", "id": 1})
        self.post("/api/say", {"text": "Guest.", "id": 2, "visit": "v1"})
        self.assertTrue(wait_for(lambda: self.played(2)))
        code, wav = self.post("/api/tts", {"text": "Guest again.", "visit": "v1"})
        self.assertEqual((code, wav[:4]), (200, b"RIFF"))
        self.assertEqual(self.made, [("Me.", "kokoro:af_heart", 1.0), ("Guest.", "kokoro:bm_george", 1.0), ("Guest again.", "kokoro:bm_george", 1.0)])
        self.assertEqual(s.Speaker.guests, {})

    def test_never_the_cloud(self):
        s = self.server
        self.cloud_on()
        self.visit()
        self.post("/api/say", {"text": "Guest.", "id": 2, "visit": "v1", "strict": True})
        self.assertTrue(wait_for(lambda: self.played(2)))
        self.post("/api/tts", {"text": "Guest.", "visit": "v1"})
        self.assertEqual([m[1] for m in self.made], ["kokoro:bm_george"] * 2)
        gate, inside = threading.Event(), threading.Event()

        def slow(text, voice, speed):
            inside.set()
            gate.wait(3)
            return self.kokoro(text, voice, speed)
        with mock.patch.object(s, "kokoro_synth", slow):                     # the cloud is cut while a guest's sentence is made
            self.post("/api/say", {"text": "Cut.", "id": 3, "visit": "v1"})
            inside.wait(2)
            s.Speaker.cut_cloud()
            gate.set()
            self.assertTrue(wait_for(lambda: self.played(3)))
        self.assertEqual([e["t"] for e in self.events if e.get("id") == 3], ["spk"])     # not called done or skipped on the way
        self.assertEqual({m[1] for m in self.made if m[0] == "Cut."}, {"kokoro:bm_george"})
        self.cloud.assert_not_called()
        self.assertEqual(s.Speaker.guests, {})

    def test_an_unknown_or_ended_visit_is_silent(self):
        s = self.server
        self.visit(vid="v2")
        for vid in ("v1", None, 5, ["v2"], ""):
            with self.subTest(vid=vid):
                self.events.clear()
                self.post("/api/say", {"text": "Guest.", "id": 7, "visit": vid})
                self.assertTrue(self.skipped(7))
                self.assertEqual(self.post("/api/tts", {"text": "Guest.", "visit": vid})[0], 204)
        s.VISITS.current = {"id": "v2"}                                       # nobody has answered yet
        self.assertEqual(self.post("/api/tts", {"text": "Guest.", "visit": "v2"})[0], 204)
        self.assertEqual((self.made, s.Speaker.guests), ([], {}))

    def test_a_visit_that_ends_while_its_sentence_waits(self):
        s = self.server
        gate, inside = threading.Event(), threading.Event()

        def slow(text, voice, speed):
            inside.set()
            gate.wait(3)
            return self.kokoro(text, voice, speed)
        self.visit()
        with mock.patch.object(s, "kokoro_synth", slow):
            self.post("/api/say", {"text": "Being made.", "id": 1, "visit": "v1"})
            self.post("/api/say", {"text": "Queued.", "id": 2, "visit": "v1"})
            inside.wait(2)
            self.visit("deep", "v2")
            self.post("/api/say", {"text": "Next.", "id": 3, "visit": "v2"})
            gate.set()
            self.assertTrue(wait_for(lambda: self.played(3)))
        self.assertTrue(self.skipped(1) and self.skipped(2))
        self.assertFalse(self.played(1) or self.played(2))
        self.assertEqual([m[:2] for m in self.made], [("Being made.", "kokoro:bm_george"), ("Next.", "kokoro:am_onyx")])
        self.assertEqual(s.Speaker.guests, {})

    def test_stop_and_a_failure_leave_nothing_behind(self):
        s = self.server
        self.visit()
        with mock.patch.object(s, "kokoro_synth", side_effect=RuntimeError("x")):
            self.post("/api/say", {"text": "Fails.", "id": 1, "visit": "v1"})
            self.assertTrue(wait_for(lambda: self.skipped(1)))
        self.assertEqual(s.Speaker.guests, {})
        for i in range(2, 9):
            self.post("/api/say", {"text": "Many.", "id": i, "visit": "v1"})
        s.Speaker.stop()
        self.assertEqual(s.Speaker.guests, {})

    def test_the_last_words_are_heard_before_another_rate_starts(self):
        s = self.server
        self.visit("robot")                                                   # espeak: another rate than Kokoro
        self.patch(s, "synth", lambda text, engine=None, local=False, preset=None: (tone(22050 if preset else 24000, 0.6), 1.0))
        self.post("/api/say", {"text": "Me.", "id": 1})
        self.post("/api/say", {"text": "Guest.", "id": 2, "visit": "v1"})
        self.assertTrue(wait_for(lambda: self.played(2)))
        start, kill = [next(t for what, r, t in Player.log if what == w and r == 24000) for w in ("start", "kill")]
        self.assertGreater(kill - start, 0.6)


if __name__ == "__main__":
    import unittest
    unittest.main()
