"""Synthetic conversations through the wake recorder, up to the server's wake event."""

import math
import struct
import threading
from contextlib import ExitStack
from itertools import groupby
from unittest import mock

from test_speakable import _ServerEnv
from turn_clips import FRAME_BYTES, FRAME_MS, FRAME_SAMPLES, FakeClock, FakeMic

WORD_FRAMES = 8
SILENCE = bytes(FRAME_BYTES)


def tone(cycles):
    return struct.pack(f"<{FRAME_SAMPLES}h", *(int(9000 * math.sin(2 * math.pi * cycles * i / FRAME_SAMPLES))
                                              for i in range(FRAME_SAMPLES)))


def wake(text, path="wake", follow=False):
    return {"t": "wake", "text": text, "path": path, "follow": follow}


class WakeTalkTest(_ServerEnv):
    def join(self, worker):
        worker.join(3)
        self.assertFalse(worker.is_alive(), "wake worker did not finish")

    def replay(self, phrases, *, talking=False, window=False, cost=0, pipe_bytes=None, cut=None, close=None,
               delay_start=False, fail_first=False, interrupt=None, reopen=False, hold="stt", after_recording=None,
               during_handoff=None, exit_boundary=False):
        s, W = self.server, self.server.Wake
        words = dict.fromkeys(" ".join(phrases).split())
        tones = {word: tone(n) for n, word in enumerate(words, start=5)}
        by_frame = {frame: word for word, frame in tones.items()}
        # Loud enough to start a segment, but with no words for the speech detector.
        clips = [b"".join(tones[word] * WORD_FRAMES for word in phrase.split()) or tone(1) * 25 for phrase in phrases]
        tail_frames = 250 if pipe_bytes else 40
        pcm = SILENCE * 5 + (SILENCE * 35).join(clips) + SILENCE * tail_frames
        clock = FakeClock()
        recorder = threading.current_thread()
        entered, release = threading.Event(), threading.Event()
        done = threading.Event()
        workers, model_threads, missed = [], [], []
        events, transcripts, speech_checks = [], [], []
        wait_for_start = bool((cost or interrupt or after_recording) and not delay_start)
        case = self

        class Worker(threading.Thread):
            def start(self):
                workers.append(self)
                super().start()

            def run(self):
                if not delay_start or release.wait(3):
                    super().run()
                if exit_boundary and self is workers[0]:
                    done.set()
                    release.wait(3)

        class Mic(FakeMic):
            interrupted = False

            def read(self, timeout):
                if cut and self.frames_read == 5 + len(clips[0]) // FRAME_BYTES:
                    W.end_follow(cut)
                if close and self.frames_read == 5 + len(clips[0]) // FRAME_BYTES:
                    s.Ambient.meeting = True
                if wait_for_start and speech_checks and workers:
                    if not entered.is_set():
                        case.assertTrue(entered.wait(3), "first request did not reach the gate")
                    case.assertFalse(release.is_set())
                if exit_boundary and speech_checks and workers:
                    case.assertTrue(done.wait(3), "first worker did not finish its clip")
                if interrupt and not self.interrupted and len(speech_checks) >= len(clips):
                    self.interrupted = True
                    closing.enter_context(interrupt(s))
                return super().read(timeout)

        mic = Mic(pcm, clock=clock, pipe_bytes=pipe_bytes)

        def hold_request():
            entered.set()
            if not release.wait(3):
                missed.append("the recorder did not finish")
                raise RuntimeError(missed[-1])

        def sampled_words(pcm):
            return [by_frame.get(pcm[i:i + FRAME_BYTES]) for i in range(0, len(pcm), FRAME_BYTES)]

        def transcribe(pcm, **_):
            said = []
            for word, frames in groupby(sampled_words(pcm)):
                count = sum(1 for _ in frames)
                if word:
                    said.extend([word] * (count // WORD_FRAMES))
            text = " ".join(said)
            transcripts.append(text)
            model_threads.append(threading.current_thread())
            if len(transcripts) == 1 and fail_first:
                raise RuntimeError("failed transcription")
            if threading.current_thread() is recorder:
                clock.advance(cost)          # the old recorder falls behind while the model runs
            elif wait_for_start and hold == "stt" and len(transcripts) == 1:
                hold_request()
                clock.advance(cost)
            return text

        def media_playing():
            if wait_for_start and hold == "media" and not entered.is_set() and threading.current_thread() is not recorder:
                hold_request()
            return False

        def speech_seconds(pcm):
            seconds = sum(word is not None for word in sampled_words(pcm)) * FRAME_MS / 1000
            speech_checks.append(seconds)
            if during_handoff:
                during_handoff(s)
            return seconds

        def last_speech_end(pcm):
            return max((i for i, word in enumerate(sampled_words(pcm), 1) if word), default=0) * FRAME_MS / 1000

        with (mock.patch.dict(s.CFG, wake_word=True, barge_in=True, follow_up=4, turn_wait="normal"),
              mock.patch.multiple(W, speaking_until=0.0, follow_from=0.0, follow_until=0.0, follow_on=False,
                                  paused_until=0.0, stopping=None, cut=None, asleep=False, held=False),
              mock.patch.multiple(s.Ambient, meeting=False, phone_call=False),
              mock.patch.multiple(s, MIC_TARGET="", _other_mic=mock.Mock(return_value=None), open_mic=mock.Mock(return_value=(mic, "fake", b"")),
                                  media_playing=media_playing, last_speech_end=last_speech_end,
                                  transcribe_pcm=transcribe, speech_seconds=speech_seconds),
              mock.patch.object(s.time, "monotonic", side_effect=clock.monotonic),
              mock.patch.object(s.threading, "Thread", Worker),
              mock.patch.object(s.lang, "active", "en"), mock.patch.object(s.stages, "lang_active", return_value="en"),
              mock.patch.object(s.Speaker, "idle", return_value=not talking),
              mock.patch.object(s.Mirror, "snapshot", return_value={"owner": "off"}),
              mock.patch.object(s.GRANTS, "snapshot", return_value=dict(s.GRANTS_OFF)),
              mock.patch.object(s.FLOOR, "floor_overlaps", return_value=False),
              mock.patch.multiple(s.WaVoice, playing=mock.Mock(return_value=False), overlaps=mock.Mock(return_value=False)),
              mock.patch.multiple(s.MicAuto, soft=1.0, learn=mock.Mock()),
              mock.patch.object(s, "stop_all") as stop,
              mock.patch.object(s.BUS, "pub", side_effect=lambda **event: events.append(event)),
              ExitStack() as closing):
            if window:
                # The timer is open after a sentence, but queued speech can still keep him talking.
                W.talking_until(clock.monotonic())
            try:
                W.session()
                if cost and workers:
                    self.assertTrue(entered.is_set())
                    self.assertEqual(len(transcripts), 1)
                    self.assertGreaterEqual(mic.frames_read, 5 + len(clips[0] + clips[1]) // FRAME_BYTES + 35)
                if after_recording:
                    after_recording(s)
            finally:
                if reopen:
                    closing.close()
                release.set()
                for worker in workers:
                    self.join(worker)
            if W.stopping:
                W.stopping.join(1)
            stop.assert_not_called()
        self.assertEqual(missed, [])              # (the worker itself only prints an error)
        self.assertTrue(mic.closed)
        if not close and cut != "cancel":
            self.assertTrue(speech_checks, "the clip never reached the speech check")
        if exit_boundary:
            self.assertEqual(len(workers), 2)
            self.assertEqual(model_threads, [workers[0]] * 2 + [workers[1]] * 2)
        elif workers:
            self.assertEqual(len(workers), 1)
            self.assertEqual(model_threads, [workers[0]] * len(transcripts))
        actions = []
        follow_events = []
        for event in events:
            if event["t"] in ("hear", "follow"):
                follow_events.append(event["t"])
            else:
                if event["t"] == "wake":
                    event = {key: value for key, value in event.items()
                             if key not in ("media", "transcript_ms", "elapsed_ms")}
                    event.setdefault("follow", False)
                actions.append(event)
        return transcripts, actions, set(follow_events)

    def test_conversations(self):
        answer = "the terminal is already open"
        call = "Hey Nixi open the terminal please"
        for name, words, options, transcripts, actions, feedback in (
            ("noise", "", {}, [], [], set()),
            ("mention", "I told Nixi about the terminal", {}, ["I told Nixi about the terminal"], [], set()),
            ("one breath", call, {}, [call, call], [wake("open the terminal please")], set()),
            ("answer echo", answer, {"talking": True, "window": True}, [answer], [], set()),
            ("silent follow-up", answer, {"window": True}, [answer], [wake(answer, "follow", True)], {"hear", "follow"}),
        ):
            with self.subTest(clip=name):
                heard, published, shown = self.replay([words], **options)
                self.assertEqual(published, actions)
                self.assertEqual(heard, transcripts)
                self.assertEqual(shown, feedback)

    def test_two_requests_at_different_transcription_speeds(self):
        first, second = "Hey Nixi open the terminal", "Hey Nixi show tomorrow's weather"
        for cost in (0.5, 2, 4):
            with self.subTest(transcription_seconds=cost):
                transcripts, actions, feedback = self.replay([first, second], cost=cost, pipe_bytes=64_000)
                self.assertEqual(actions, [wake("open the terminal"), wake("show tomorrow's weather")])
                self.assertEqual(transcripts, [first, first, second, second])
                self.assertEqual(feedback, set())

    def test_first_clip_and_newest_speech_survive_a_delayed_worker_start(self):
        first, second, third = "Hey Nixi open the terminal", "Hey Nixi play some music", "Hey Nixi show the weather"
        for fail_first in (False, True):
            with self.subTest(fail_first=fail_first):
                transcripts, actions, _ = self.replay([first, second, third, ""], delay_start=True, fail_first=fail_first)
                self.assertEqual(transcripts, [first] * (1 if fail_first else 2) + [third, third])
                self.assertEqual(actions, ([] if fail_first else [wake("open the terminal")]) + [wake("show the weather")])

    def test_a_short_clip_is_never_replaced(self):
        first, last = "Hey Nixi open the terminal", "Hey Nixi show the weather"
        transcripts, _, _ = self.replay([first, "stop", "Hey Nixi play some music", last], delay_start=True)
        self.assertEqual(transcripts, [first, first, "stop", last, last])

    def test_finish_hands_over_the_follow_up_and_cancel_drops_it(self):
        phrase = "show the weather"
        for cut, transcripts, actions in (("finish", [phrase], [wake(phrase, "follow", True)]), ("cancel", [], [])):
            with self.subTest(cut=cut):
                heard, published, _ = self.replay([phrase], window=True, cut=cut, delay_start=True)
                self.assertEqual(heard, transcripts)
                self.assertEqual(published, actions)

    def test_new_clip_at_worker_exit_gets_a_worker(self):
        first, second = "Hey Nixi open the terminal", "Hey Nixi show the weather"
        transcripts, actions, _ = self.replay([first, second], exit_boundary=True)
        self.assertEqual(transcripts, [first, first, second, second])
        self.assertEqual(actions, [wake("open the terminal"), wake("show the weather")])

    def test_meeting_discards_a_follow_up_still_being_said(self):
        transcripts, actions, _ = self.replay(["show the weather"], window=True, close="meeting")
        self.assertEqual(transcripts, [])
        self.assertEqual(actions, [])

    def test_closed_mic_discards_pending_requests_even_after_it_reopens(self):
        reasons = (
            ("hidden", lambda s: mock.patch.object(s.Wake, "asleep", True)),
            ("call", lambda s: mock.patch.object(s.Ambient, "phone_call", True)),
            ("meeting", lambda s: mock.patch.object(s.Ambient, "meeting", True)),
            ("recording", lambda s: s.Listen.lock),
            ("voice note", lambda s: mock.patch.object(s.WaVoice, "playing", return_value=True)),
            ("other voice", lambda s: mock.patch.object(s.FLOOR, "floor_overlaps", return_value=True)),
        )
        second = "Hey Nixi show the weather"
        for reason, interrupt in reasons:
            for phase in ("waiting", "stt", "media"):
                # A bare wake in the media case goes straight to the final publish check.
                first = "Hey Nixi" if phase == "media" else "Hey Nixi open the terminal"
                heard = [] if phase == "waiting" else [first]
                for reopen in (False, True):
                    with self.subTest(reason=reason, phase=phase, reopen=reopen):
                        transcripts, actions, _ = self.replay([first, second], interrupt=interrupt, reopen=reopen,
                                                              delay_start=phase == "waiting", hold=phase)
                        self.assertEqual(actions, [])
                        self.assertEqual(transcripts, heard)

    def test_follow_up_invalidation(self):
        phrase = "show the weather"

        def pause_resume(s):
            s.Wake.pause(True)
            s.Wake.pause(False)

        for name, action in (("cancel", lambda s: s.Wake.end_follow("cancel")), ("hush", lambda s: s.Wake.hush()),
                             ("pause and resume", pause_resume), ("new window", lambda s: s.Wake.talking_until(s.time.monotonic()))):
            with self.subTest(action=name):
                transcripts, actions, _ = self.replay([phrase], window=True, after_recording=action)
                self.assertEqual(transcripts, [phrase])
                self.assertEqual(actions, [])

    def test_cancel_during_handoff_drops_the_clip_before_transcribing(self):
        transcripts, actions, _ = self.replay(["show the weather"], window=True,
                                              during_handoff=lambda s: s.Wake.end_follow("cancel"))
        self.assertEqual(transcripts, [])
        self.assertEqual(actions, [])

    def test_hide_and_show_between_reads_invalidates_active_clip(self):
        def hide_and_show(s):
            s.Wake.set_asleep(True)
            s.Wake.set_asleep(False)

        _, actions, _ = self.replay(["Hey Nixi show the weather"], after_recording=hide_and_show)
        self.assertEqual(actions, [])

    def test_hide_and_show_at_handoff_invalidates_buffered_audio(self):
        s, W = self.server, self.server.Wake
        started, capture_gen = s.time.monotonic(), W.clip_gen
        with mock.patch.multiple(W, asleep=False, paused_until=0.0), mock.patch.object(s, "speech_seconds") as speech:
            W.set_asleep(True)
            W.set_asleep(False)
            W.hand(tone(5) * 25, started, False, capture_gen=capture_gen)
        speech.assert_not_called()

    def test_two_follow_ups_from_one_window_only_publish_once(self):
        first, second = "show the weather", "bring my calendar"
        _, actions, _ = self.replay([first, second], window=True, delay_start=True)
        self.assertEqual(actions, [wake(first, "follow", True)])
