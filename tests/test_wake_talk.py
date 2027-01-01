"""Synthetic conversations through the wake recorder, up to the server's wake event."""

import math
import struct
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
    def replay(self, phrases, *, talking=False, window=False, cost=0, pipe_bytes=None):
        s, W = self.server, self.server.Wake
        words = dict.fromkeys(" ".join(phrases).split())
        tones = {word: tone(n) for n, word in enumerate(words, start=5)}
        by_frame = {frame: word for word, frame in tones.items()}
        # Loud enough to start a segment, but with no words for the speech detector.
        clips = [b"".join(tones[word] * WORD_FRAMES for word in phrase.split()) or tone(1) * 25 for phrase in phrases]
        tail_frames = 250 if pipe_bytes else 40
        pcm = SILENCE * 5 + (SILENCE * 35).join(clips) + SILENCE * tail_frames
        clock = FakeClock()
        mic = FakeMic(pcm, clock=clock, pipe_bytes=pipe_bytes)
        events, transcripts, speech_checks = [], [], []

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
            clock.advance(cost)
            return text

        def speech_seconds(pcm):
            seconds = sum(word is not None for word in sampled_words(pcm)) * FRAME_MS / 1000
            speech_checks.append(seconds)
            return seconds

        def last_speech_end(pcm):
            return max((i for i, word in enumerate(sampled_words(pcm), 1) if word), default=0) * FRAME_MS / 1000

        with (mock.patch.dict(s.CFG, wake_word=True, barge_in=True, follow_up=4, turn_wait="normal"),
              mock.patch.multiple(W, speaking_until=0.0, follow_from=0.0, follow_until=0.0, follow_on=False,
                                  paused_until=0.0, stopping=None, cut=None, asleep=False, held=False),
              mock.patch.multiple(s.Ambient, meeting=False, phone_call=False),
              mock.patch.multiple(s, MIC_TARGET="", _other_mic=mock.Mock(return_value=None), open_mic=mock.Mock(return_value=(mic, "fake", b"")),
                                  media_playing=mock.Mock(return_value=False), last_speech_end=last_speech_end,
                                  transcribe_pcm=transcribe, speech_seconds=speech_seconds),
              mock.patch.object(s.time, "monotonic", side_effect=clock.monotonic),
              mock.patch.object(s.lang, "active", "en"), mock.patch.object(s.stages, "lang_active", return_value="en"),
              mock.patch.object(s.Speaker, "idle", return_value=not talking),
              mock.patch.object(s.Mirror, "snapshot", return_value={"owner": "off"}),
              mock.patch.object(s.GRANTS, "snapshot", return_value=dict(s.GRANTS_OFF)),
              mock.patch.object(s.FLOOR, "floor_overlaps", return_value=False),
              mock.patch.multiple(s.WaVoice, playing=mock.Mock(return_value=False), overlaps=mock.Mock(return_value=False)),
              mock.patch.multiple(s.MicAuto, soft=1.0, learn=mock.Mock()),
              mock.patch.object(s, "stop_all") as stop,
              mock.patch.object(s.BUS, "pub", side_effect=lambda **event: events.append(event))):
            if window:
                # The timer is open after a sentence, but queued speech can still keep him talking.
                W.talking_until(clock.monotonic())
            W.session()
            if W.stopping:
                W.stopping.join(1)
            stop.assert_not_called()
        self.assertTrue(mic.closed)
        self.assertTrue(speech_checks, "the clip never reached the speech check")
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
        # Today's blocking wake passes lose the tail of the second request once this two-second pipe is full (#284).
        for cost, heard, text in ((0.5, second, "show tomorrow's weather"),
                                  (2, "Hey Nixi show tomorrow's", "show tomorrow's"),
                                  (4, "Hey Nixi show tomorrow's", "show tomorrow's")):
            with self.subTest(transcription_seconds=cost):
                transcripts, actions, feedback = self.replay([first, second], cost=cost, pipe_bytes=64_000)
                self.assertEqual(actions, [wake("open the terminal"), wake(text)])
                self.assertEqual(transcripts, [first, first, heard, heard])
                self.assertEqual(feedback, set())
