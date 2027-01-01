"""#198 step 8: event-scripted Listen replay with the real transcription lock."""

import dataclasses
import json
import threading
from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from test_speakable import _ServerEnv
import turn_clips


CLIPS = {clip.name: clip for clip in turn_clips.build_clips()}
FRAME = turn_clips.FRAME_BYTES


class EarlySTTTest(_ServerEnv):
    def setUp(self):
        self.s = self.server
        self.clock = turn_clips.FakeClock()
        self.events, self.calls, self.early, self.threads = [], [], [], []
        self.gates = [(threading.Event(), threading.Event()) for _ in range(3)]
        self.joining, self.queued, self.waiting = (threading.Event() for _ in range(3))
        self.load_started, self.install = threading.Event(), threading.Event()
        self.frame_actions = {}
        self.lock = threading.Lock()
        self.prioritize_early = False
        self.model = SimpleNamespace(transcribe=self.transcribe)
        self.new_model = SimpleNamespace(transcribe=self.transcribe)
        self.clip = CLIPS["clean"]
        self.enterContext(mock.patch.multiple(
            self.s, _stt=(self.model, "en", "cpu"), _whisper=self.model, _whisper_err=None,
            _stt_run=self, sg=0, lang_status="", stt_names=lambda: [], pcm_audio=lambda pcm: pcm,
            speech_seconds=lambda _: 1.0, last_speech_end=lambda _: False, save_config=mock.Mock(),
            _load=self.load, _gpu_ok=lambda: False, lang_voice_name=lambda _: None,
            voice_ready_for=lambda _: True, restore_voice=mock.Mock(), tts_mode=lambda: "off",
            threading=mock.Mock(wraps=threading, Thread=self.make_thread),
        ))
        self.enterContext(mock.patch.object(self.s.lang, "active", "en"))
        self.enterContext(mock.patch.object(self.s.BUS, "pub"))
        self.enterContext(mock.patch.object(self.s.MicAuto, "learn"))
        self.enterContext(mock.patch.object(self.s.MicAuto, "soft", 1.0))
        self.enterContext(mock.patch.object(self.s.time, "monotonic", self.clock.monotonic))
        self.enterContext(mock.patch.dict(self.s.CFG, stt_early="on", turn_wait="normal"))
        self.addCleanup(self.finish_threads)

    def __enter__(self):
        if self.lock.acquire(blocking=False):
            return
        if threading.current_thread() in self.early:
            self.queued.set()
        else:
            self.waiting.set()
            if self.prioritize_early:
                self.wait(self.gates[0][0], "queued early model entry")
        self.assertTrue(self.lock.acquire(timeout=5), "transcription lock was never released")

    def __exit__(self, *_):
        self.lock.release()

    def wait(self, event, description):
        self.assertTrue(event.wait(5), f"never reached {description}")

    def make_thread(self, **kwargs):
        test = self

        class ObservedThread(threading.Thread):
            def join(self, timeout=None):
                test.joining.set()
                super().join(5)
                test.assertFalse(self.is_alive(), "early join did not finish")

        if kwargs.get("name") == "early transcription":
            thread = ObservedThread(**kwargs)
            self.early.append(thread)
        else:
            thread = threading.Thread(**kwargs)
        self.threads.append(thread)
        return thread

    def join(self, thread):
        threading.Thread.join(thread, 5)
        self.assertFalse(thread.is_alive(), f"{thread.name} did not finish")

    def finish_threads(self):
        self.install.set()
        for _, release in self.gates:
            release.set()
        for thread in self.threads:
            self.join(thread)

    def release(self, index, cost=0.300):
        entered, release = self.gates[index]
        self.wait(entered, f"early model call {index + 1}")
        self.clock.advance(cost)
        release.set()
        self.join(self.early[index])

    def transcribe(self, audio, **options):
        thread = threading.current_thread()
        self.calls.append((audio, options["language"]))
        if thread in self.early:
            entered, release = self.gates[self.early.index(thread)]
            entered.set()
            self.wait(release, "release of early model")
        else:
            self.clock.advance(0.300)
        text = self.clip.transcript if len(audio) >= self.clip.true_end_frame * FRAME else "check the weather"
        return [SimpleNamespace(text=text)], None

    def load(self, _device, _code):
        self.load_started.set()
        self.wait(self.install, "language install")
        return self.new_model

    def ask_for_switch(self):
        self.s.request_language("pl")
        self.wait(self.load_started, "language model load")
        return self.threads[-1]

    def start(self, name="clean", *, mode="auto", pcm=None):
        self.clip = CLIPS[name]
        self.pcm = self.clip.pcm if pcm is None else pcm
        self.ls = self.s.Listen(mode)
        test = self

        class ScriptedMic(turn_clips.FakeMic):
            eof = False

            def read(self, timeout):
                try:
                    frame = super().read(timeout)
                except EOFError:
                    self.eof = True
                    raise
                if action := test.frame_actions.get(self.frames_read):
                    action()
                return frame

        self.mic = ScriptedMic(self.pcm, clock=self.clock)
        self.enterContext(mock.patch.object(self.s, "open_mic", return_value=(self.mic, "fake", b"")))
        result = Future()

        def run():
            try:
                self.ls.run(lambda **ev: self.events.append(ev))
            except Exception as error:
                result.set_exception(error)
            else:
                result.set_result(None)

        thread = threading.Thread(target=run, daemon=True, name="Listen")
        self.threads.insert(0, thread)
        thread.start()
        return result

    def text(self, result, early, ms=300, wait=0, *, whole=False, words=None):
        result.result(timeout=5)
        (event,) = [ev for ev in self.events if ev["t"] == "text"]
        self.assertEqual((event["early"], event["transcript_ms"], event["early_wait_ms"]), (early, ms, wait))
        self.assertEqual(event["text"], words or self.clip.transcript)
        if whole:
            self.assertEqual(self.calls[-1][0], self.pcm[:self.mic.frames_read * FRAME])

    def cancelled(self, result):
        result.result(timeout=5)
        self.assertEqual([ev["t"] for ev in self.events if ev["t"] in ("cancel", "text")], ["cancel"])

    def test_clean_uses_finished_early_result(self):
        self.frame_actions[58] = lambda: self.release(0)
        self.text(self.start(), "used", ms=0)
        self.assertEqual(len(self.calls), 1)

    def test_off_preserves_baseline(self):
        baseline = json.loads(Path(__file__).with_name("fixtures").joinpath("turns/baseline.json").read_text())
        for name, clip in CLIPS.items():
            with self.subTest(clip=name):
                result = turn_clips.replay_clip(self.s, clip, cfg_overrides={"stt_early": "off"})
                self.assertEqual((result.end_frame, result.reason),
                                 (baseline[name]["end_frame"], baseline[name]["reason"]))
                self.assertEqual(result.early, "off")
                if name == "clean":
                    self.assertEqual(result.transcript_ms, 300)

    def ends(self, said, name="clean", *, then=None, pending=False, heard=None, **cfg):
        """The frame on which a turn ends when the early text says `said`, known as soon as it is asked for."""
        self.gates = [(threading.Event(), threading.Event()) for _ in range(3)]
        self.early, self.events = [], []
        self.joining.clear()
        done = []

        def each_frame(_):
            if len(self.early) > len(done) and not pending:
                done.append(self.release(len(done), cost=0))
                if then:
                    then()
        self.frame_actions = SimpleNamespace(get=lambda n: lambda: each_frame(n))
        clip = dataclasses.replace(CLIPS[name], transcript=said)
        with mock.patch.dict(CLIPS, {name: clip}), mock.patch.dict(self.s.CFG, cfg), \
                mock.patch.object(self.s, "last_speech_end", heard or (lambda _: False)):
            result = self.start(name)
            if pending:
                self.wait(self.joining, "the end of the turn")
                self.release(0, cost=0)
            result.result(timeout=5)
        return self.mic.frames_read

    def test_the_words_move_the_end_of_the_turn(self):
        usual = self.ends("check the weather")
        self.assertEqual(usual, self.ends("check the weather", stt_early="off"))
        self.assertEqual(self.ends("Next song."), usual - 15)                     # 0.6 seconds of 40 ms frames
        self.assertEqual(self.ends("Remind me to buy milk and..."), usual + 15)
        self.assertEqual(self.ends("Remind me to buy milk and", noise_escape=True), usual + 15)
        self.assertLess(self.ends("check the weather", noise_escape=True), usual)

    def test_a_detector_that_ends_the_turn_waits_longer_too(self):
        quiet_from = CLIPS["clean"].true_end_frame - 20            # it hears the end long before the level does

        def heard(tail):
            at = len(tail) / (self.s.RATE * 2) - max(0, self.mic.frames_read - quiet_from) * 0.040
            return at if at > 0 else None                          # (None: nobody in this last second)
        usual = self.ends("check the weather", heard=heard)
        self.assertLess(usual, self.ends("check the weather"))
        self.assertAlmostEqual(self.ends("buy milk and", heard=heard), usual + 20, delta=1)      # half of 1.6 seconds
        self.assertEqual(self.ends("next song", heard=heard), self.ends("next song"))       # only the level wait is shorter

    def test_a_text_that_is_late_or_outdated_moves_nothing(self):
        usual = self.ends("check the weather")
        self.assertEqual(self.ends("next song", pending=True), usual)

        def switched():
            self.s.sg += 1
        self.assertEqual(self.ends("next song", then=switched), usual)
        with mock.patch.object(self.s, "_stt", self.s._stt):
            self.assertEqual(self.ends("next song", then=lambda: setattr(self.s, "_stt", (self.new_model, "pl", "cpu"))), usual)

    def test_no_replayed_sentence_is_cut_off_with_early_text(self):
        baseline = json.loads(Path(__file__).with_name("fixtures").joinpath("turns/baseline.json").read_text())
        for name, clip in CLIPS.items():
            if clip.true_end_frame is None:
                continue
            with self.subTest(clip=name):
                end = self.ends(clip.transcript, name)
                self.assertEqual(end, baseline[name]["end_frame"])
                self.assertGreaterEqual(end, clip.true_end_frame)

    def test_the_lists_in_three_languages(self):
        s = self.s
        for code in s.lang.LANGS:
            with self.subTest(code=code), mock.patch.object(s.lang, "active", code):
                for said in s.TURN_DONE[code]:
                    self.assertTrue(s.quick.matches(said), said)
                    self.assertEqual(s.turn_hint(said.capitalize() + ".", code), 0.5)
                    self.assertEqual(s.turn_hint(said + " xyz", code), 1)
                for word in s.TURN_MORE[code].split():
                    for end in ("...", "\u2014", " -", ",", "\u2026"):
                        self.assertEqual(s.turn_hint(f"Xyz {word}{end}", code), 1.5)
        self.assertEqual(s.turn_hint("What\u2019s on my phone screen?", "en"), 0.5)
        for said, code in (("next song", "nb"), ("er telefonen låst", "en"), ("buy milk og", "en"), ("", "en"), (None, "en"),
                           ("lock the screen", "en"), ("pause the music", "en"), ("volume up", "en"), ("find my phone", "en"), ("where's my phone", "en")):
            self.assertEqual(s.turn_hint(said, code), 1, said)

    def test_auto_uses_loaded_gpu(self):
        self.s.CFG["stt_early"] = "auto"
        self.s._stt = (self.model, "en", "cuda")
        self.frame_actions[58] = lambda: self.release(0)
        self.text(self.start(), "used", ms=0)

    def test_resumed_speech_drops_inflight_result_and_keeps_every_word(self):
        self.frame_actions[30] = lambda: self.wait(self.gates[0][0], "early model before resumed speech")
        result = self.start("mid_pause")
        self.wait(self.waiting, "final transcription waiting on the early run")
        self.release(0, cost=0.200)
        self.text(result, "dropped", ms=500, wait=200, whole=True)
        self.assertLess(len(self.calls[0][0]), 33 * FRAME)
        self.assertEqual(len(self.calls), 2)

    def test_turn_ends_while_dropped_early_run_is_queued_on_lock(self):
        self.frame_actions[30] = lambda: self.wait(self.queued, "early transcription queued before resumed speech")
        self.prioritize_early = True
        with self.lock:
            result = self.start("mid_pause")
            self.wait(self.waiting, "final transcription queued at end of turn")
            self.assertTrue(self.mic.closed)
            self.assertEqual(self.calls, [])
        self.release(0, cost=0.200)
        self.text(result, "dropped", ms=500, wait=200, whole=True)
        self.assertEqual(len(self.calls), 2)

    def test_turn_ends_while_valid_early_run_is_queued_on_lock(self):
        with self.lock:
            result = self.start()
            self.wait(self.queued, "early transcription queued on the lock")
            self.wait(self.joining, "Listen joining the queued early transcription")
            self.assertTrue(self.mic.closed)
            self.assertEqual(self.calls, [])
        self.release(0, cost=0.200)
        self.text(result, "used", ms=200)
        self.assertEqual(len(self.calls), 1)

    def test_second_run_in_final_quiet_keeps_every_word(self):
        self.frame_actions[36] = lambda: self.release(0)
        self.frame_actions[64] = lambda: self.release(1)
        self.text(self.start("mid_pause"), "used", ms=0)
        self.assertEqual(len(self.calls), 2)

    def test_three_run_limit(self):
        clip = CLIPS["mid_pause"]
        burst_with_pause = clip.pcm[5 * FRAME:32 * FRAME]
        pcm = clip.pcm[:5 * FRAME] + burst_with_pause * 4 + clip.pcm[44 * FRAME:]
        for index in range(3):
            self.frame_actions[30 + 27 * index] = lambda index=index: self.release(index)
        self.text(self.start("mid_pause", pcm=pcm), "dropped", whole=True)
        self.assertEqual(len(self.early), 3)
        self.assertEqual(len(self.calls), 4)

    def test_detector_alone_invalidates_copy(self):
        def detector(tail):
            return len(tail) / (self.s.RATE * 2) - 0.040 if self.mic.frames_read >= 53 else False

        self.s.last_speech_end = detector
        self.frame_actions[58] = lambda: self.release(0)
        self.text(self.start(), "dropped", whole=True)
        self.assertEqual(len(self.calls), 2)

    def test_language_switch_during_early_run(self):
        def switch():
            self.wait(self.gates[0][0], "early model before language switch")
            prepare = self.ask_for_switch()
            self.install.set()
            self.join(prepare)
            self.release(0)

        self.frame_actions[58] = switch
        self.text(self.start(), "dropped", whole=True)
        self.assertEqual([language for _, language in self.calls], ["en", "pl"])

    def test_language_switch_during_join(self):
        result = self.start()
        self.wait(self.joining, "Listen joining early transcription")
        prepare = self.ask_for_switch()
        self.install.set()
        self.join(prepare)
        self.release(0)
        self.text(result, "dropped", ms=600, whole=True)
        self.assertEqual([language for _, language in self.calls], ["en", "pl"])

    def test_switch_requested_before_early_run_but_installed_during_it(self):
        prepare = self.ask_for_switch()

        def install():
            self.wait(self.gates[0][0], "old model after switch request")
            self.install.set()
            self.join(prepare)
            self.release(0)

        self.frame_actions[58] = install
        self.text(self.start(), "dropped", whole=True)
        self.assertEqual([language for _, language in self.calls], ["en", "pl"])

    def test_cancel_during_join(self):
        result = self.start()
        self.wait(self.joining, "Listen joining early transcription")
        self.ls.stop(cancel=True)
        self.release(0)
        self.cancelled(result)
        self.assertEqual(len(self.calls), 1)

    def test_cancel_during_fallback_lock_wait(self):
        self.frame_actions[30] = lambda: self.wait(self.gates[0][0], "early model before resumed speech")
        result = self.start("mid_pause")
        self.wait(self.waiting, "final transcription waiting on the dropped run")
        self.ls.stop(cancel=True)
        self.release(0)
        self.cancelled(result)
        self.assertEqual(len(self.calls), 2)

    def test_cancel_while_recording_with_early_run_inflight(self):
        def cancel():
            self.wait(self.gates[0][0], "early model before recording cancel")
            self.ls.stop(cancel=True)

        self.frame_actions[58] = cancel
        self.cancelled(self.start())
        self.release(0)
        self.assertEqual(len(self.calls), 1)

    def assert_ptt_release(self, at):
        self.assertTrue(self.mic.closed)
        self.assertFalse(self.mic.eof)
        self.assertLessEqual(at, self.mic.frames_read)
        self.assertLessEqual(self.mic.frames_read, at + 1)
        self.assertGreaterEqual(len(self.pcm) // FRAME - self.mic.frames_read, 25)

    def test_ptt_release_uses_finished_early_result(self):
        self.frame_actions[58] = lambda: self.release(0)
        self.frame_actions[60] = lambda: self.ls.stop(cancel=False)
        self.text(self.start(mode="ptt"), "used", ms=0)
        self.assert_ptt_release(60)
        self.assertEqual(len(self.calls), 1)

    def test_ptt_release_during_speech_transcribes_through_release_frame(self):
        self.frame_actions[36] = lambda: self.release(0)
        self.frame_actions[40] = lambda: self.ls.stop(cancel=False)
        self.text(self.start("mid_pause", mode="ptt"), "dropped", words="check the weather")
        self.assert_ptt_release(40)
        self.assertEqual(self.calls[-1][0], self.pcm[:40 * FRAME])

    def test_ptt_soft_word_after_early_copy_is_kept(self):
        # #198 review: a word between 0.6x and 1x the speech threshold keeps the turn going, so it must also
        # drop the early copy; otherwise the copy's shorter text wins.
        import random
        base_transcribe = self.transcribe

        def transcribe(audio, **options):
            base_transcribe(audio, **options)
            text = "open the terminal please" if len(audio) >= 56 * FRAME else "open the terminal"
            return [SimpleNamespace(text=text)], None

        self.model.transcribe = self.new_model.transcribe = transcribe
        clean = CLIPS["clean"].pcm
        soft = turn_clips._speech_frames(random.Random(1), 6, 0.009)
        pcm = clean[:38 * FRAME] + turn_clips._silence_frames(16) + soft + turn_clips._silence_frames(60)
        self.frame_actions[54] = lambda: self.release(0)
        self.frame_actions[63] = lambda: self.ls.stop(cancel=False)
        self.start("clean", mode="ptt", pcm=pcm).result(timeout=5)
        (event,) = [ev for ev in self.events if ev["t"] == "text"]
        self.assertEqual(event["text"], "open the terminal please")
        self.assertNotEqual(event["early"], "used")
