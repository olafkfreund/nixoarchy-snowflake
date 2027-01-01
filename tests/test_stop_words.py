"""#280: "stop", "wait", "thanks" and "go on" mean different things, and are heard while an agent has control."""
import array
import contextlib
import io
import json
import math
import threading
import time
from unittest import mock

import turn_clips
from test_speakable import _ServerEnv

YES = {
    "en": {"stop": ["stop", "Stop!", "stop, stop, stop", "okay stop", "Hey Nixi, stop.", "nixi stop now", "stop please", "enough", "that’s enough"],
           "wait": ["wait", "Wait, wait", "hold on", "hang on please"],
           "hush": ["shh", "shhhh", "quiet", "be quiet", "stop talking", "thanks", "thank you", "Thank you, Nixi", "ok thanks", "got it"],
           "go": ["go on", "Go on.", "carry on", "keep going", "continue", "okay go on"]},
    "nb": {"stop": ["stopp", "Hei Nixi, stopp", "det holder", "stop"], "wait": ["vent", "vent vent", "wait"],
           "hush": ["takk", "ok takk", "hysj", "vær stille", "thanks"], "go": ["fortsett", "gå videre", "go on"]},
    "pl": {"stop": ["stop", "wystarczy", "Hej Nixi, stop"], "wait": ["czekaj", "poczekaj", "wait"],
           "hush": ["dzięki", "dziękuję", "cicho", "ciszej"], "go": ["kontynuuj", "mów dalej"]}}
NO = ["don't stop now", "the bus stop", "stop the music", "stop it from starting", "wait for me", "I can't wait", "wait a minute and see",
      "go on holiday", "thanks for that", "got it from the shop", "stop thanks", "continue the song", "", "nixi", "hold on to it",
      "vent på meg", "ikke stopp nå", "stopp musikken", "nie czekaj na mnie", "przystanek stop jest tam", "go on then stop"]
CONTROL = {"ai-mirror": ("agent", {}), "own desktop": ("off", {"agentDesktop": True}), "screen": ("off", {"foreground": True})}
BARGE = {"t": "barge", "listen": False, "text": ""}


class StopWordsTest(_ServerEnv):
    def setUp(self):
        s, W = self.server, self.server.Wake
        self.events, self.stops = [], []
        self.enterContext(mock.patch.multiple(W, paused_until=0.0, stopping=None, speaking_until=0.0, follow_from=0.0, follow_until=0.0,
                                              asleep=False, held=False, cut=None, follow_on=False))
        self.enterContext(mock.patch.dict(s.CFG, wake_word=True, barge_in=True, follow_up=4))
        self.enterContext(mock.patch.multiple(s.Ambient, meeting=False, phone_call=False))
        for obj, name, kw in ((s.BUS, "pub", {"side_effect": lambda **k: self.events.append(k)}),
                              (s, "stop_all", {"side_effect": lambda *a, **k: self.stops.append(threading.current_thread())}),
                              (s.FLOOR, "floor_overlaps", {"return_value": False}), (s.WaVoice, "overlaps", {"return_value": False}),
                              (s.WaVoice, "playing", {"return_value": False}), (s.MicAuto, "learn", {}),
                              (s, "speech_seconds", {"return_value": 1}), (s, "media_playing", {"return_value": False}),
                              (s.Speaker, "idle", {"return_value": True})):
            self.enterContext(mock.patch.object(obj, name, **kw))
        self.control(None)

    def control(self, kind, owner="off"):
        s = self.server
        owner, grants = CONTROL.get(kind, (owner, {}))
        self.enterContext(mock.patch.object(s.Mirror, "snapshot", return_value={"owner": owner}))
        self.enterContext(mock.patch.object(s.GRANTS, "snapshot", return_value={**s.GRANTS_OFF, **grants}))

    def hear(self, said, lang="en", talking=False, only=False):
        """One wake clip of `said`; -> (events, how often stop_all ran)."""
        s, W = self.server, self.server.Wake
        self.events.clear(), self.stops.clear()
        W.speaking_until = time.monotonic() + 60 if talking else 0.0
        with mock.patch.object(s.stages, "lang_active", return_value=lang), \
             mock.patch.object(s, "transcribe_pcm", side_effect=said if callable(said) else None, return_value=None if callable(said) else said):
            self.hear_wake(b"\0" * 32000, time.monotonic(), only)
        if W.stopping:
            W.stopping.join(5)
        return list(self.events), len(self.stops)

    # ---- the words
    def test_words(self):
        for lang, kinds in YES.items():
            for kind, phrases in kinds.items():
                for p in phrases:
                    with self.subTest(lang=lang, phrase=p):
                        self.assertEqual(self.server.voice_word(p, lang), kind)

    def test_longer_sentences_mean_nothing(self):
        for lang in YES:
            for p in NO:
                with self.subTest(lang=lang, phrase=p):
                    self.assertIsNone(self.server.voice_word(p, lang))

    def test_long_input_is_quick(self):
        start = time.perf_counter()
        for w in ("stop ", "shh", "thank ", "h"):
            self.server.voice_word(w * 2000 + "x", "en")
        self.assertLess(time.perf_counter() - start, 1)

    # ---- what they do
    def test_stop_and_wait_end_a_task(self):
        for control in CONTROL:
            self.control(control)
            for lang, words in (("en", ("stop", "wait")), ("nb", ("stopp", "vent")), ("pl", ("wystarczy", "czekaj"))):
                for word in words:
                    for talking in (False, True):
                        with self.subTest(control=control, word=word, talking=talking):
                            events, stops = self.hear(word, lang, talking)
                            self.assertEqual((events, stops), ([BARGE], 1))      # (always: a typed stop cuts speech only the page plays)
                            self.assertIsNot(self.stops[0], threading.current_thread())

    def test_without_control_no_task_ends(self):
        for owner in ("off", "pending", None):
            self.control(None, owner)
            for word, talking, want in (("stop", True, [BARGE]), ("stop", False, []), ("wait", True, [{**BARGE, "pause": True}]), ("wait", False, [])):
                with self.subTest(owner=owner, word=word, talking=talking):
                    self.assertEqual(self.hear(word, talking=talking), (want, 0))

    def test_hush_words_never_end_a_task(self):
        for control in (None, *CONTROL):
            self.control(control)
            for word in ("thanks", "got it", "shh"):
                with self.subTest(control=control, word=word):
                    self.assertEqual(self.hear(word, talking=True), ([BARGE], 0))
                    self.assertEqual(self.hear(word), ([], 0))

    def test_wait_pauses_and_go_on_resumes(self):
        W = self.server.Wake
        self.assertEqual(self.hear("go on"), ([], 0))                  # nothing is paused
        for word, event in (("go on", "resume"), ("stop", "unpause"), ("thanks", "unpause")):
            W.paused_until = time.monotonic() + 60
            with self.subTest(word=word):
                self.assertEqual(self.hear(word), ([{"t": event}], 0))
        W.paused_until = time.monotonic() - 1
        self.assertEqual(self.hear("go on"), ([], 0))                  # two minutes are over

    def test_pause_then_control(self):
        W = self.server.Wake
        W.paused_until = time.monotonic() + 60
        self.control("screen")
        self.assertEqual(self.hear("go on"), ([], 0))
        self.assertTrue(W.paused())
        self.assertEqual(self.hear("stop")[1], 1)
        self.assertFalse(W.paused())
        self.control(None)
        self.assertEqual(self.hear("go on"), ([], 0))

    def test_one_stop_at_a_time(self):
        s, gate = self.server, threading.Event()
        self.addCleanup(gate.set)
        with mock.patch.object(s, "stop_all", side_effect=lambda: gate.wait(5)) as stop:
            s.Wake.stop_task()
            s.Wake.stop_task()
            gate.set()
            s.Wake.stopping.join(5)
            stop.assert_called_once_with()
            s.Wake.stop_task()                                         # over: the next one counts
            s.Wake.stopping.join(5)
            self.assertEqual(stop.call_count, 2)

    def test_two_stops_at_the_same_moment(self):
        s = self.server
        class Slow(threading.Thread):
            def start(self):
                time.sleep(0.1)
                super().start()
        two = [threading.Thread(target=s.Wake.stop_task) for _ in range(2)]
        gate = threading.Event()
        self.addCleanup(gate.set)
        with mock.patch.object(s, "stop_all", side_effect=lambda: gate.wait(5)) as stop, mock.patch.object(s.threading, "Thread", Slow):
            for t in two:
                t.start()
            for t in two:
                t.join(5)
            gate.set()
            s.Wake.stopping.join(5)
            stop.assert_called_once_with()

    def test_the_switch_and_a_late_change(self):
        s = self.server
        self.control("screen")
        with mock.patch.dict(s.CFG, barge_in=False), mock.patch.object(s.Wake, "stop_task") as stop:      # "Hey Nixi" keeps the mic open
            self.hear("stop")
            stop.assert_not_called()
        for obj, name in ((s.Wake, "asleep"), (s.Ambient, "meeting"), (s.Ambient, "phone_call")):          # it began while he was transcribing
            with self.subTest(name), mock.patch.object(obj, name, True), mock.patch.object(s.Wake, "stop_task") as stop:
                self.hear("stop")
                stop.assert_not_called()

    # ---- the microphone
    def test_when_the_mic_is_open(self):
        s, W = self.server, self.server.Wake
        for control in (None, *CONTROL):
            for paused in (False, True):
                for wake in (False, True):
                    for barge in (False, True):
                        with self.subTest(control=control, paused=paused, wake=wake, barge=barge), \
                             mock.patch.dict(s.CFG, wake_word=wake, barge_in=barge):
                            self.control(control)
                            W.paused_until = time.monotonic() + 60 if paused else 0.0
                            self.assertEqual(W.should_run(), wake or (barge and bool(control or paused)))
        self.control("screen")
        with mock.patch.dict(s.CFG, wake_word=False):
            self.assertTrue(W.should_run())
            for obj, name in ((W, "asleep"), (s.Ambient, "meeting"), (s.Ambient, "phone_call")):
                with self.subTest(closed_by=name), mock.patch.object(obj, name, True):
                    self.assertFalse(W.should_run())
            with s.Listen.lock:
                self.assertFalse(W.should_run())
            with mock.patch.object(s.WaVoice, "playing", return_value=True):
                self.assertFalse(W.should_run())
            with mock.patch.object(s.FLOOR, "floor_overlaps", return_value=True):
                self.assertFalse(W.should_run())

    def test_only_these_words_when_the_wake_word_is_off(self):
        s, W = self.server, self.server.Wake
        self.control("screen")
        with mock.patch.dict(s.CFG, wake_word=False):
            self.assertTrue(W.only_words())
            for said in ("hey nixi what time is it", "not you", "thanks", "delete everything"):
                with self.subTest(said=said):
                    self.assertEqual(self.hear(said, only=True), ([], 0))

            def talks(*a, **k):                                        # he starts to talk meanwhile
                W.speaking_until = time.monotonic() + 60
                return "hey nixi what time is it"

            def switched_on(*a, **k):
                s.CFG["wake_word"] = True
                return "hey nixi what time is it"
            self.assertEqual(self.hear(talks, only=True), ([], 0))
            self.assertEqual(self.hear(switched_on, only=True), ([], 0))
            s.CFG["wake_word"] = False
            self.assertEqual(self.hear("stop", only=True), ([BARGE], 1))

            def hidden(*a, **k):
                W.asleep = True
                return "stop"
            self.assertEqual(self.hear(hidden, only=True), ([], 0))
            W.asleep = False
        self.assertFalse(W.only_words())                               # "hey Nixi" is on: he listens as always

    def session(self, change):
        """Speech through Wake.session with the wake word off; `change` runs in the middle. -> clip modes handed over."""
        s, W = self.server, self.server.Wake
        loud = array.array("h", (int(math.sin(i * 0.3) * 9000) for i in range(s.FRAME // 2))).tobytes()
        frames = [bytes(s.FRAME)] * 10 + [loud] * 25 + [bytes(s.FRAME)] * 60
        clock, seen = turn_clips.FakeClock(), []

        class Mic(turn_clips.FakeMic):
            def read(self, timeout):
                if self._idx == 25 and change:
                    change()
                return super().read(timeout)
        mic = Mic(b"".join(frames), clock=clock)
        with mock.patch.dict(s.CFG, wake_word=False), mock.patch.object(s, "open_mic", return_value=(mic, "fake", b"")), \
             mock.patch.multiple(s, MIC_TARGET="", _other_mic=lambda: None), mock.patch.object(s, "last_speech_end", return_value=None), \
             mock.patch.object(s.time, "monotonic", side_effect=clock.monotonic), \
             mock.patch.object(W, "hand", side_effect=lambda pcm, started, only, **kw: seen.append(only)), contextlib.suppress(EOFError):
            W.paused_until = clock.monotonic() + 60 if self.pausing else 0.0
            W.session()
        self.assertTrue(mic.closed)
        return seen

    def test_a_word_is_thrown_away_when_the_reason_ends(self):
        s, W = self.server, self.server.Wake
        self.pausing = False
        self.control("screen")
        self.assertEqual(self.session(None), [True])
        for name, change in (("hidden", lambda: setattr(W, "asleep", True)), ("meeting", lambda: setattr(s.Ambient, "meeting", True)),
                             ("control ends", lambda: self.control(None))):
            with self.subTest(name=name):
                self.control("screen")
                self.assertEqual(self.session(change), [])
            W.asleep = s.Ambient.meeting = False
        self.control(None)
        self.pausing = True
        self.assertEqual(self.session(None), [True])
        self.assertEqual(self.session(lambda: setattr(W, "paused_until", 0.0)), [])

    def test_what_the_transcriber_drops(self):
        s = self.server
        for said, code, want in (("Stop.", "en", "Stop."), ("Wait.", "en", "Wait."), ("Thanks.", "en", "Thanks."), ("Takk.", "nb", "Takk."),
                                 ("Thank you.", "en", "")):
            model = mock.Mock()
            model.transcribe.return_value = (iter([mock.Mock(text=said)]), None)
            with self.subTest(said=said), mock.patch.object(s, "whisper"), mock.patch.object(s, "_stt", (model, code, "cpu")):
                self.assertEqual(s.run_whisper(None, beam=1, hint="Hey Nixi."), want)

    # ---- the routes
    def post(self, path, body, token=True):
        s = self.server
        h = s.Handler.__new__(s.Handler)
        h.path, h.wfile = path, io.BytesIO()
        h.headers = {"Host": "127.0.0.1", "X-Nixi-Token": s.TOKEN if token is True else token or ""}
        h._body = lambda: json.dumps(body).encode()
        h.send_response, h.send_header, h.end_headers = mock.Mock(), mock.Mock(), mock.Mock()
        h.do_POST()
        raw = h.wfile.getvalue()
        return h.send_response.call_args[0][0], json.loads(raw) if raw[:1] == b"{" else raw

    def test_routes(self):
        s, W = self.server, self.server.Wake
        for path in ("/api/pause", "/api/word"):
            for token in (None, s.TOOL_TOKEN):
                with self.subTest(path=path):
                    self.assertEqual(self.post(path, {"on": True, "text": "stop"}, token)[0], 403)
        self.assertFalse(W.paused())
        self.post("/api/pause", {"on": True})
        self.assertAlmostEqual(W.paused_until - time.monotonic(), 120, delta=2)
        self.assertEqual(self.post("/api/word", {"text": "go on"})[1], {"do": "resume"})
        self.assertEqual(self.post("/api/word", {"text": "stop"})[1], {})
        self.post("/api/pause", {"on": False})
        self.assertFalse(W.paused())
        self.assertEqual(self.post("/api/word", {"text": "go on"})[1], {})
        self.post("/api/pause", {"on": True})
        self.post("/api/sleep", {"on": True})
        self.assertFalse(W.paused())
        W.asleep = False
        self.control("own desktop")
        for text, want in (("stop", {"do": "stop"}), ("hey nixi, wait", {"do": "stop"}), ("go on", {}), ("cancel", {}), ("thanks", {}),
                           ("stop the music", {}), (None, {}), (5, {})):
            self.stops.clear()
            with self.subTest(text=text):
                self.assertEqual(self.post("/api/word", {"text": text})[1], want)
                if W.stopping:
                    W.stopping.join(5)
                self.assertEqual(len(self.stops), int(bool(want)))
        self.assertEqual(self.post("/api/word", ["stop"])[1], {})

    def test_no_follow_up_while_paused(self):
        W = self.server.Wake
        W.follow_from, W.follow_until = 0.0, time.monotonic() + 60
        self.assertTrue(W.window_open())
        W.paused_until = time.monotonic() + 60
        self.assertFalse(W.window_open())
        for order in (("/api/speaking", "/api/pause"), ("/api/pause", "/api/speaking")):
            W.paused_until = W.follow_from = W.follow_until = 0.0
            for path in order:
                self.post(path, {"on": path == "/api/pause", "follow": True})
            with self.subTest(order=order):
                W.speaking_until = 0.0
                now = time.monotonic() + 1.5
                with mock.patch.object(self.server.time, "monotonic", return_value=now):
                    self.assertFalse(W.window_open())
                    self.assertFalse(W.in_window(now))
                self.assertEqual(self.hear("go on"), ([{"t": "resume"}], 0))
