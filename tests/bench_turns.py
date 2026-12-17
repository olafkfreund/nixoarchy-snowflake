"""Offline and real-Whisper turn-taking benchmark (#198)."""

import argparse
import contextlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

import nixi_env
import turn_clips

FIXTURES_DIR = TESTS_DIR / "fixtures" / "turns"
CLIPS_JSON = FIXTURES_DIR / "clips.json"


def _parse_val(raw: str):
    low = raw.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    try:
        return int(raw)
    except ValueError:
        pass
    try:
        return float(raw)
    except ValueError:
        return raw


def parse_sets(items: list[str]) -> dict:
    out = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"--set expects key=value, got {item!r}")
        k, v = item.split("=", 1)
        out[k.strip()] = _parse_val(v.strip())
    return out


def percentile(values: list[int | float], pct: int) -> int | None:
    if not values:
        return None
    s = sorted(values)
    idx = min(len(s) - 1, max(0, round((pct / 100.0) * (len(s) - 1))))
    return round(s[idx])


@contextlib.contextmanager
def isolated_server():
    """Import app/server.py under a throwaway HOME and XDG_RUNTIME_DIR."""
    if "server" in sys.modules:
        srv = sys.modules["server"]
        if not str(srv.CONF_PATH).startswith(tempfile.gettempdir()):
            raise RuntimeError(f"server.py was imported outside a throwaway HOME; CONF_PATH={srv.CONF_PATH}")
        nixi_env.check_floor_path(srv.FLOOR.path)
        yield srv
        return

    orig_env = os.environ.copy()
    tmp = tempfile.mkdtemp(prefix="nixi-bench-turns-")
    try:
        for k, d in (("HOME", ""), ("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state")):
            os.environ[k] = os.path.join(tmp, d)
            os.makedirs(os.environ[k], exist_ok=True)
        os.environ["XDG_RUNTIME_DIR"] = nixi_env.run_dir()
        sys.path.insert(0, str(REPO_ROOT / "app"))
        import server
        if not str(server.CONF_PATH).startswith(tempfile.gettempdir()):
            raise RuntimeError(f"server.py was imported outside a throwaway HOME; CONF_PATH={server.CONF_PATH}")
        nixi_env.check_floor_path(server.FLOOR.path)
        yield server
    finally:
        os.environ.clear()
        os.environ.update(orig_env)
        shutil.rmtree(tmp, ignore_errors=True)


def load_whisper_clips() -> list[turn_clips.Clip]:
    if not CLIPS_JSON.exists():
        raise FileNotFoundError(f"missing {CLIPS_JSON}; run step 2 to add WAV fixtures")
    meta = json.loads(CLIPS_JSON.read_text())
    clips = []
    for entry in meta:
        wav_path = FIXTURES_DIR / entry["file"]
        pcm = turn_clips.load_wav_pcm(wav_path)
        clips.append(
            turn_clips.Clip(
                name=entry.get("name") or wav_path.stem,
                kind=entry.get("kind", "spoken"),
                pcm=pcm,
                true_end_frame=entry.get("end_frame"),
                speech_seconds=float(entry.get("speech_seconds", 1.0)),
                expect_cancel=bool(entry.get("expect_cancel", False)),
                transcript=entry.get("text", ""),
            )
        )
    return clips


def measure_wake_contention(server, *, fake_clock: bool = True, model_cost_s: float = 0.300) -> int:
    """Measure how long a Wake transcribe_pcm call waits behind an active Listen call."""
    clock = turn_clips.FakeClock() if fake_clock else None
    listen_in_model = threading.Event()
    wake_timed = threading.Event()
    release_listen = threading.Event()
    wake_wait_ms = None

    class _ContentionModel:
        _nixi_name = "base.en"
        _nixi_dev = "cpu"
        _nixi_ct = "int8"

        def transcribe(self, _audio, **kw):
            if kw.get("beam_size") == 1:
                return [type("S", (), {"text": "hey nixi"})()], None
            listen_in_model.set()
            if not release_listen.wait(5.0):
                raise TimeoutError("Listen transcription was not released within 5s")
            if fake_clock and clock is not None:
                clock.advance(model_cost_s)
            else:
                time.sleep(model_cost_s)
            return [type("S", (), {"text": "listen"})()], None

    old_whisper = server._whisper
    old_stt = server._stt
    old_err = server._whisper_err
    old_active = server.lang.active
    model = _ContentionModel()
    pcm = b"\x01\x00" * 6000

    stack = contextlib.ExitStack()
    try:
        server._whisper = model
        server._stt = (model, "en", "cpu")
        server._whisper_err = None
        server.lang.active = "en"
        stack.enter_context(mock.patch.object(server, "pcm_audio", side_effect=lambda b: b))
        stack.enter_context(mock.patch.object(server, "stt_names", return_value=[]))
        if fake_clock and clock is not None:
            stack.enter_context(mock.patch.object(server.time, "monotonic", side_effect=clock.monotonic))

        t_listen = threading.Thread(target=lambda: server.transcribe_pcm(pcm), daemon=True)
        t_listen.start()
        if not listen_in_model.wait(2.0):
            raise TimeoutError("Listen transcription did not enter the model within 2s")

        def run_wake():
            nonlocal wake_wait_ms
            t0 = clock.monotonic() if fake_clock and clock is not None else time.monotonic()
            wake_timed.set()
            server.transcribe_pcm(pcm, beam=1, hint="Hey Nixi.")
            t1 = clock.monotonic() if fake_clock and clock is not None else time.monotonic()
            wake_wait_ms = round((t1 - t0) * 1000)

        t_wake = threading.Thread(target=run_wake, daemon=True)
        t_wake.start()
        try:
            if not wake_timed.wait(2.0):
                raise TimeoutError("Wake transcription did not record its start within 2s")
        finally:
            release_listen.set()
            t_listen.join(timeout=2.0)
            t_wake.join(timeout=2.0)
        if t_listen.is_alive() or t_wake.is_alive() or wake_wait_ms is None:
            raise RuntimeError("Contention measurement did not finish")
    finally:
        stack.close()
        server._whisper = old_whisper
        server._stt = old_stt
        server._whisper_err = old_err
        server.lang.active = old_active

    return wake_wait_ms


def format_report(results: list[turn_clips.ReplayResult], wake_wait_ms: int | None = None) -> str:
    header = (
        f"{'clip':<20} {'reason':<9} {'end_fr':>6} {'eot_ms':>7} "
        f"{'stt_ms':>7} {'cutoff':>6} {'early':<8} {'wait_ms':>7}"
    )
    lines = [header, "-" * len(header)]
    eot_vals = []
    stt_vals = []
    wait_vals = []
    cutoffs = 0
    early_used = 0
    early_dropped = 0

    for r in results:
        eot_s = str(r.eot_ms) if r.eot_ms is not None else "-"
        stt_s = str(r.transcript_ms) if r.transcript_ms is not None else "-"
        cut_s = "yes" if r.early_cutoff else "no"
        lines.append(
            f"{r.name:<20} {r.reason:<9} {r.end_frame:>6} {eot_s:>7} "
            f"{stt_s:>7} {cut_s:>6} {r.early:<8} {r.early_wait_ms:>7}"
        )
        if r.eot_ms is not None and r.reason == "done":
            eot_vals.append(r.eot_ms)
        if r.transcript_ms is not None:
            stt_vals.append(r.transcript_ms)
        wait_vals.append(r.early_wait_ms)
        if r.early_cutoff:
            cutoffs += 1
        if r.early == "used":
            early_used += 1
        elif r.early == "dropped":
            early_dropped += 1

    if wake_wait_ms is not None:
        lines.append(
            f"{'wake_behind_listen':<20} {'wake':<9} {'-':>6} {'-':>7} "
            f"{'-':>7} {'-':>6} {'-':<8} {wake_wait_ms:>7}"
        )
        wait_vals.append(wake_wait_ms)

    lines.append("-" * len(header))
    for label, pct in (("p50", 50), ("p95", 95)):
        p_eot = percentile(eot_vals, pct)
        p_stt = percentile(stt_vals, pct)
        p_wait = percentile(wait_vals, pct)
        lines.append(
            f"{label:<20} {'-':<9} {'-':>6} "
            f"{(str(p_eot) if p_eot is not None else '-'):>7} "
            f"{(str(p_stt) if p_stt is not None else '-'):>7} "
            f"{'-':>6} {'-':<8} "
            f"{(str(p_wait) if p_wait is not None else '-'):>7}"
        )
    lines.append(
        f"summary: cutoffs={cutoffs} early_used={early_used} early_dropped={early_dropped}"
    )
    return "\n".join(lines)


def run_bench(
    *,
    use_whisper: bool = False,
    cfg_overrides: dict | None = None,
    clips: list[turn_clips.Clip] | None = None,
    fake_clock: bool | None = None,
    model_cost_s: float = 0.300,
    model_factory=None,
    include_contention: bool = True,
) -> tuple[list[turn_clips.ReplayResult], int | None, str]:
    if fake_clock is None:
        fake_clock = not use_whisper
    if clips is None:
        clips = load_whisper_clips() if use_whisper else turn_clips.build_clips()

    with isolated_server() as server:
        results = []
        for clip in clips:
            model = model_factory(clip) if model_factory is not None else None
            res = turn_clips.replay_clip(
                server,
                clip,
                fake_clock=fake_clock,
                model_cost_s=model_cost_s,
                cfg_overrides=cfg_overrides,
                model=model,
                use_real_whisper=use_whisper,
            )
            results.append(res)
        wake_wait = (
            measure_wake_contention(server, fake_clock=fake_clock, model_cost_s=model_cost_s)
            if include_contention and not use_whisper
            else None
        )
    return results, wake_wait, format_report(results, wake_wait)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Replay turn-taking clips and print timing metrics.")
    ap.add_argument("--whisper", action="store_true", help="Use real detector and Whisper on tests/fixtures/turns/*.wav")
    ap.add_argument("--set", dest="sets", action="append", default=[], help="Override CFG setting as key=value")
    args = ap.parse_args(argv)
    cfg_overrides = parse_sets(args.sets)
    _, _, report = run_bench(use_whisper=args.whisper, cfg_overrides=cfg_overrides)
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
