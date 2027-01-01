"""Offline turn-taking clips and replay harness (no NumPy, standard library only)."""

import contextlib
import dataclasses
import math
import random
import struct
import threading
import time
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

RATE = 16000
FRAME_MS = 40
FRAME_SAMPLES = RATE * FRAME_MS // 1000   # 640
FRAME_BYTES = FRAME_SAMPLES * 2           # 1280 (s16le mono)


@dataclasses.dataclass(frozen=True)
class Clip:
    name: str
    kind: str
    pcm: bytes
    true_end_frame: int | None   # 1-based frame count where true speech ends; None for non-speech
    speech_seconds: float
    expect_cancel: bool
    transcript: str


@dataclasses.dataclass
class ReplayResult:
    name: str
    end_frame: int
    true_end_frame: int | None
    reason: str
    events: list
    transcript_ms: int | None
    early: str
    early_wait_ms: int
    early_cutoff: bool
    eot_ms: int | None


def _pack_samples(samples) -> bytes:
    clamped = [max(-32768, min(32767, int(round(s * 32767.0)))) for s in samples]
    return struct.pack(f"<{len(clamped)}h", *clamped)


def _speech_frames(rng: random.Random, n_frames: int, rms: float) -> bytes:
    """Deterministic speech-like modulated multi-sine + noise at target linear RMS."""
    out = bytearray()
    t_idx = 0
    for _ in range(n_frames):
        raw = []
        for _ in range(FRAME_SAMPLES):
            t = t_idx / RATE
            env = 0.65 + 0.35 * math.sin(2.0 * math.pi * 4.5 * t)
            sig = (
                0.55 * math.sin(2.0 * math.pi * 190.0 * t)
                + 0.30 * math.sin(2.0 * math.pi * 410.0 * t)
                + 0.15 * math.sin(2.0 * math.pi * 880.0 * t)
                + 0.10 * rng.uniform(-1.0, 1.0)
            ) * env
            raw.append(sig)
            t_idx += 1
        cur_rms = math.sqrt(sum(x * x for x in raw) / len(raw)) or 1.0
        scale = rms / cur_rms
        out += _pack_samples(x * scale for x in raw)
    return bytes(out)


def _fan_frames(rng: random.Random, n_frames: int, rms: float) -> bytes:
    """Steady fan hum + broadband noise at consistent per-frame RMS."""
    out = bytearray()
    t_idx = 0
    for _ in range(n_frames):
        raw = []
        for _ in range(FRAME_SAMPLES):
            t = t_idx / RATE
            sig = (
                0.45 * math.sin(2.0 * math.pi * 120.0 * t)
                + 0.25 * math.sin(2.0 * math.pi * 240.0 * t)
                + 0.30 * rng.uniform(-1.0, 1.0)
            )
            raw.append(sig)
            t_idx += 1
        cur_rms = math.sqrt(sum(x * x for x in raw) / len(raw)) or 1.0
        scale = rms / cur_rms
        out += _pack_samples(x * scale for x in raw)
    return bytes(out)


def _mix_pcm(a: bytes, b: bytes) -> bytes:
    """Sample-wise saturating sum of two equal-length s16le byte strings."""
    n = min(len(a), len(b)) // 2
    sa = struct.unpack(f"<{n}h", a[: n * 2])
    sb = struct.unpack(f"<{n}h", b[: n * 2])
    mixed = [max(-32768, min(32767, x + y)) for x, y in zip(sa, sb)]
    return struct.pack(f"<{n}h", *mixed)


def _silence_frames(n_frames: int) -> bytes:
    return b"\x00" * (n_frames * FRAME_BYTES)


def build_clips(seed: int = 198) -> list[Clip]:
    """Return the fixed synthetic clip suite generated with a deterministic seed."""
    rng = random.Random(seed)

    # 1. Clean speech-like bursts
    clean_pcm = (
        _silence_frames(5)
        + _speech_frames(rng, 15, 0.20)
        + _silence_frames(3)
        + _speech_frames(rng, 15, 0.20)
        + _silence_frames(75)
    )
    clean = Clip(
        name="clean",
        kind="clean",
        pcm=clean_pcm,
        true_end_frame=5 + 15 + 3 + 15,
        speech_seconds=1.20,
        expect_cancel=False,
        transcript="open the terminal",
    )

    # 2. 0.6 s (15 frames) pause in the middle
    mid_pcm = (
        _silence_frames(5)
        + _speech_frames(rng, 12, 0.20)
        + _silence_frames(15)
        + _speech_frames(rng, 12, 0.20)
        + _silence_frames(75)
    )
    mid_pause = Clip(
        name="mid_pause",
        kind="mid_pause",
        pcm=mid_pcm,
        true_end_frame=5 + 12 + 15 + 12,
        speech_seconds=0.96,
        expect_cancel=False,
        transcript="check the weather tomorrow",
    )

    # 3. Quiet trailing word
    trail_pcm = (
        _silence_frames(5)
        + _speech_frames(rng, 18, 0.20)
        + _silence_frames(5)
        + _speech_frames(rng, 8, 0.045)
        + _silence_frames(75)
    )
    trailing_word = Clip(
        name="trailing_word",
        kind="trailing_word",
        pcm=trail_pcm,
        true_end_frame=5 + 18 + 5 + 8,
        speech_seconds=1.04,
        expect_cancel=False,
        transcript="play some music please",
    )

    # 4. Quiet trailing word with a steady fan
    fan_bg = _fan_frames(rng, 10 + 18 + 5 + 8 + 75, 0.020)
    voice_fg = (
        _silence_frames(10)
        + _speech_frames(rng, 18, 0.22)
        + _silence_frames(5)
        + _speech_frames(rng, 8, 0.085)
        + _silence_frames(75)
    )
    trailing_word_fan = Clip(
        name="trailing_word_fan",
        kind="trailing_word_fan",
        pcm=_mix_pcm(fan_bg, voice_fg),
        true_end_frame=10 + 18 + 5 + 8,
        speech_seconds=1.04,
        expect_cancel=False,
        transcript="play some music please",
    )

    # 5. Cough after the sentence (cough is not speech)
    cough_pcm = (
        _silence_frames(5)
        + _speech_frames(rng, 20, 0.20)
        + _silence_frames(8)
        + _speech_frames(rng, 3, 0.18)
        + _silence_frames(75)
    )
    cough_after = Clip(
        name="cough_after",
        kind="cough_after",
        pcm=cough_pcm,
        true_end_frame=5 + 20,
        speech_seconds=0.80,
        expect_cancel=False,
        transcript="set a timer for five minutes",
    )

    # 6. Pure fan (10 s, enough for the 8 s nospeech timeout)
    pure_fan = Clip(
        name="pure_fan",
        kind="pure_fan",
        pcm=_fan_frames(rng, 250, 0.020),
        true_end_frame=None,
        speech_seconds=0.0,
        expect_cancel=True,
        transcript="",
    )

    # 7. Silence (3 s, enough for the 1.5 s silent check)
    silence = Clip(
        name="silence",
        kind="silence",
        pcm=_silence_frames(75),
        true_end_frame=None,
        speech_seconds=0.0,
        expect_cancel=True,
        transcript="",
    )

    return [clean, mid_pause, trailing_word, trailing_word_fan, cough_after, pure_fan, silence]


def load_wav_pcm(path: Path) -> bytes:
    """Read a 16 kHz mono s16le WAV file and pad to a whole number of 40 ms frames."""
    with wave.open(str(path), "rb") as wf:
        if wf.getnchannels() != 1 or wf.getsampwidth() != 2 or wf.getframerate() != RATE:
            raise ValueError(f"{path}: expected 16 kHz mono s16le WAV")
        pcm = wf.readframes(wf.getnframes())
    rem = len(pcm) % FRAME_BYTES
    if rem:
        pcm += b"\x00" * (FRAME_BYTES - rem)
    return pcm


class FakeClock:
    """Deterministic monotonic clock driven by the harness and fake model."""

    def __init__(self, start: float = 1000.0):
        self._lock = threading.Lock()
        self._now = float(start)

    def monotonic(self) -> float:
        with self._lock:
            return self._now

    def advance(self, dt: float) -> float:
        with self._lock:
            self._now += float(dt)
            return self._now


class FakeMic:
    """In-memory mic yielding 40 ms frames, optionally through a bounded timed pipe."""

    other = ""                                   # (no mic instead of a headset's, #320)

    def __init__(self, pcm: bytes, clock: FakeClock | None = None, real_time: bool = False,
                 pipe_bytes: int | None = None):
        self._frames = [pcm[i : i + FRAME_BYTES] for i in range(0, len(pcm) - (len(pcm) % FRAME_BYTES), FRAME_BYTES)]
        self._idx = 0
        self._clock = clock
        self._real_time = real_time
        self._next_at: float | None = None
        if pipe_bytes is not None and (clock is None or real_time or pipe_bytes < FRAME_BYTES):
            raise ValueError("a timed pipe needs a fake clock and room for at least one frame")
        self._pipe_frames = pipe_bytes // FRAME_BYTES if pipe_bytes is not None else 0
        self._started = clock.monotonic() if self._pipe_frames else None
        self._arrived = 0
        self.closed = False

    @property
    def frames_read(self) -> int:
        return self._idx

    def read(self, _timeout: float) -> bytes:
        if self._pipe_frames:
            if self._arrived >= len(self._frames):
                raise EOFError
            frame_s = FRAME_MS / 1000
            now = self._clock.monotonic()
            ready = self._started + (self._arrived + 1) * frame_s
            if now < ready:
                now = self._clock.advance(ready - now)
            arrived = min(len(self._frames), int((now - self._started + 1e-9) / frame_s))
            end = min(arrived, self._arrived + self._pipe_frames)
            batch = self._frames[self._arrived:end]
            # The reader drains the pipe; arrivals after it filled were lost.
            self._arrived = arrived
            self._idx += len(batch)
            return b"".join(batch)
        if self._idx >= len(self._frames):
            raise EOFError
        if self._real_time:
            now = time.monotonic()
            if self._next_at is None:
                self._next_at = now
            self._next_at += FRAME_MS / 1000.0
            delay = self._next_at - now
            if delay > 0:
                time.sleep(delay)
        elif self._clock is not None:
            self._clock.advance(FRAME_MS / 1000.0)
        fr = self._frames[self._idx]
        self._idx += 1
        return fr

    def close(self):
        self.closed = True

    def err(self) -> str:
        return ""


class FakeModel:
    """Fake WhisperModel that advances FakeClock (or sleeps in real-time mode)."""

    def __init__(self, text: str = "heard", cost_s: float = 0.300, clock: FakeClock | None = None,
                 real_time: bool = False):
        self.text = text
        self.cost_s = float(cost_s)
        self.clock = clock
        self.real_time = real_time
        self.calls: list[tuple[bytes, dict]] = []
        self._nixi_name = "base.en"
        self._nixi_dev = "cpu"
        self._nixi_ct = "int8"

    def transcribe(self, audio, **kw):
        self.calls.append((audio, kw))
        if self.real_time:
            if self.cost_s > 0:
                time.sleep(self.cost_s)
        elif self.clock is not None and self.cost_s > 0:
            self.clock.advance(self.cost_s)
        segs = [SimpleNamespace(text=self.text)] if self.text else []
        return segs, SimpleNamespace()


def _derive_reason(events: list[dict]) -> str:
    for ev in reversed(events):
        if ev.get("t") == "cancel":
            return str(ev.get("why") or "cancel")
        if ev.get("t") == "error":
            return "silent"
        if ev.get("t") == "text":
            return "done"
    return "stop"


def replay_clip(
    server,
    clip: Clip,
    *,
    fake_clock: bool = True,
    model_cost_s: float = 0.300,
    last_speech_end_fn=None,
    cfg_overrides: dict | None = None,
    model=None,
    use_real_whisper: bool = False,
) -> ReplayResult:
    """Run Listen('auto').run on `clip` with isolated mic, clock and detector."""
    clock = FakeClock() if fake_clock else None
    mic = FakeMic(clip.pcm, clock=clock, real_time=not fake_clock)
    events: list[dict] = []

    def emit(**ev):
        events.append(ev)

    old_cfg = dict(server.CFG)
    old_whisper = server._whisper
    old_stt = server._stt
    old_whisper_err = server._whisper_err
    old_active = server.lang.active

    if cfg_overrides:
        server.CFG.update(cfg_overrides)

    stack = contextlib.ExitStack()
    try:
        stack.enter_context(mock.patch.object(server, "open_mic", return_value=(mic, "fake", b"")))
        stack.enter_context(mock.patch.object(server.MicAuto, "learn", side_effect=lambda _pcm: None))
        stack.enter_context(mock.patch.object(server, "stt_names", return_value=[]))

        if fake_clock:
            stack.enter_context(mock.patch.object(server.time, "monotonic", side_effect=clock.monotonic))

        if not use_real_whisper:
            if model is None:
                model = FakeModel(
                    text=clip.transcript,
                    cost_s=model_cost_s,
                    clock=clock,
                    real_time=not fake_clock,
                )
            server._whisper = model
            server._stt = (model, "en", "cpu")
            server._whisper_err = None
            server.lang.active = "en"
            stack.enter_context(mock.patch.object(server, "pcm_audio", side_effect=lambda pcm: pcm))
            stack.enter_context(
                mock.patch.object(
                    server,
                    "last_speech_end",
                    side_effect=last_speech_end_fn or (lambda _pcm: False),
                )
            )
            stack.enter_context(mock.patch.object(server, "speech_seconds", return_value=clip.speech_seconds))
        elif last_speech_end_fn is not None:
            stack.enter_context(mock.patch.object(server, "last_speech_end", side_effect=last_speech_end_fn))

        ls = server.Listen("auto")
        ls.run(emit)
    finally:
        stack.close()
        server.CFG.clear()
        server.CFG.update(old_cfg)
        server._whisper = old_whisper
        server._stt = old_stt
        server._whisper_err = old_whisper_err
        server.lang.active = old_active

    text_ev = next((e for e in events if e.get("t") == "text"), None)
    reason = _derive_reason(events)
    end_frame = mic.frames_read
    early_cutoff = bool(clip.true_end_frame is not None and end_frame < clip.true_end_frame)
    eot_ms = (end_frame - clip.true_end_frame) * FRAME_MS if clip.true_end_frame is not None else None
    return ReplayResult(
        name=clip.name,
        end_frame=end_frame,
        true_end_frame=clip.true_end_frame,
        reason=reason,
        events=events,
        transcript_ms=text_ev.get("transcript_ms") if text_ev else None,
        early=str(text_ev.get("early", "off")) if text_ev else "off",
        early_wait_ms=int(text_ev.get("early_wait_ms", 0)) if text_ev else 0,
        early_cutoff=early_cutoff,
        eot_ms=eot_ms,
    )
