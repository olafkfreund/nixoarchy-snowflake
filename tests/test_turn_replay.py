"""Offline turn-taking replay tests (#198)."""

import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import bench_turns
import turn_clips
from test_speakable import _ServerEnv

BASELINE_PATH = Path(__file__).resolve().parent / "fixtures" / "turns" / "baseline.json"


class TurnReplayTest(_ServerEnv):
    """Replay synthetic clips against Listen.run and verify baseline + harness timing."""

    def test_baseline_frames_and_reasons(self):
        baseline = json.loads(BASELINE_PATH.read_text())
        clips = turn_clips.build_clips()
        self.assertEqual([c.name for c in clips], list(baseline.keys()))
        for clip in clips:
            res = turn_clips.replay_clip(self.server, clip, fake_clock=True, model_cost_s=0.300)
            exp = baseline[clip.name]
            self.assertEqual(res.end_frame, exp["end_frame"], f"{clip.name}: end_frame mismatch")
            self.assertEqual(res.reason, exp["reason"], f"{clip.name}: reason mismatch")
            self.assertFalse(res.early_cutoff, f"{clip.name}: unexpected early cutoff")

    def test_fake_clock_transcript_ms_equals_model_cost(self):
        clean = next(c for c in turn_clips.build_clips() if c.name == "clean")
        res = turn_clips.replay_clip(self.server, clean, fake_clock=True, model_cost_s=0.300)
        self.assertEqual(res.transcript_ms, 300)
        text_ev = next(e for e in res.events if e.get("t") == "text")
        self.assertEqual(text_ev["text"], clean.transcript)

    def test_realtime_bench_sleeps_200ms_on_one_second_clip(self):
        clips = turn_clips.build_clips()
        clean = next(c for c in clips if c.name == "clean")
        # Trim to ~1 s of speech + 1.4 s trailing silence so the turn finishes in ~2.2 s real time
        short_clip = turn_clips.Clip(
            name="one_sec",
            kind="clean",
            pcm=clean.pcm[: 60 * turn_clips.FRAME_BYTES] + b"\x00" * (40 * turn_clips.FRAME_BYTES),
            true_end_frame=25,
            speech_seconds=1.0,
            expect_cancel=False,
            transcript="one second",
        )
        results, _, report = bench_turns.run_bench(
            use_whisper=False,
            clips=[short_clip],
            fake_clock=False,
            model_cost_s=0.200,
            include_contention=False,
        )
        self.assertEqual(len(results), 1)
        self.assertIsNotNone(results[0].transcript_ms)
        self.assertGreaterEqual(results[0].transcript_ms, 200)
        # Verify the printed table contains the >=200 ms stt_ms value
        row = next(ln for ln in report.splitlines() if ln.startswith("one_sec"))
        stt_col = int(row.split()[4])
        self.assertGreaterEqual(stt_col, 200)

    def test_bench_cli_prints_table(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = bench_turns.main(["--set", "turn_wait=normal"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("wake_behind_listen", out)
        self.assertIn("p50", out)
        self.assertIn("p95", out)


if __name__ == "__main__":
    unittest.main()
