"""#253: the companion half of A4: the grant card, one bridge reader and stop_all."""

import io
import json
import os
import queue
import signal
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv  # imports server under a temp HOME and nixi_env runtime

FAKE = Path(__file__).with_name("fake_grant_bridge.py")
TRANSCRIPT = Path(__file__).with_name("fixtures") / "old_bridge_transcript.jsonl"
ABSENT = object()


class GrantEnvTest(_ServerEnv):
    def test_bridge_gets_the_grant_card_switch(self):
        self.assertEqual(self.server.Bridge().env()["NIXI_GRANT_CARD"], "1")

    def test_grant_card_switch_is_passed(self):
        self.assertNotIn("NIXI_GRANT_CARD", self.server.Bridge.NOT_PASSED)

    def test_answers_are_the_bridge_strings(self):
        # A4's bridge.js stdin handler takes answer "allow" or "deny" (feat/251-grant-broker); a change is this one edit.
        self.assertEqual(self.server.GRANT_ANSWERS, {"allow": "allow", "deny": "deny"})


class FakeBridgeTest(_ServerEnv):
    """A real fake bridge process (tests/fake_grant_bridge.py) behind a fresh Bridge, so the reader meets real pipes."""

    def setUp(self):
        s = self.server
        self.dir = Path(tempfile.mkdtemp(dir=self.tmp))
        self.bridge = s.Bridge()
        self.procs = []
        self.enterContext(mock.patch.object(s, "BRIDGE", self.bridge))
        self.enterContext(mock.patch.object(s, "BRIDGED", True))
        self.enterContext(mock.patch.object(s, "NIXI_BRIDGE", ""))
        self.enterContext(mock.patch.multiple(s.ST, stopped=False, stage_run=None, cwd=str(self.dir)))
        self.enterContext(mock.patch.object(s, "location", return_value={"chosen": False}))
        self.enterContext(mock.patch.dict(s.CFG, answer_stages=False))
        self.enterContext(mock.patch.object(s.quick, "cfg", s.CFG))         # the app wires this at startup
        self.addCleanup(self.reap)

    def reap(self):
        self.bridge.close()
        for p in self.procs:                     # only the fakes this test started, each the leader of its own group
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait(5)
            reader = getattr(p, "reader", None)
            if reader:
                reader.join(5)

    def start(self, **conf):
        path = self.dir / f"conf{len(self.procs)}.json"
        path.write_text(json.dumps(conf))
        self.server.NIXI_BRIDGE = json.dumps([sys.executable, str(FAKE), str(path)])
        p = self.bridge.start()
        self.procs.append(p)
        return p

    def run_turn(self, prompt="hi", on_event=None):
        events = []

        def emit(**e):
            events.append(e)
            if on_event:
                on_event(e)
        self.assertEqual(self.server.run_bridge(prompt, emit), "done")
        return events

    def bus(self):
        q = self.server.BUS.sub()
        self.addCleanup(self.server.BUS.unsub, q)
        return q

    def wait_bus(self, q, names, timeout=1.0):
        seen, end = [], time.monotonic() + timeout
        while set(names) - set(seen):
            try:
                seen.append(q.get(timeout=max(0.01, end - time.monotonic()))["t"])
            except queue.Empty:
                break
        return seen

    def handlers(self, **extra):
        pub = {name: (lambda name: lambda p, o: self.server.BUS.pub(t="seen_" + name))(name) for name in ("grants", "grant_request")}
        return self.enterContext(mock.patch.dict(self.server.BRIDGE_EVENTS, {**pub, **extra}))

    GRANTS = {"type": "grants", "agentDesktop": False, "foreground": False, "pending": None}
    REQUEST = {"type": "grant_request", "id": "g1", "scope": "foreground"}


class ReaderTest(FakeBridgeTest):
    def test_ready_caps_are_strict_bools(self):
        for value, want in ((True, True), ("yes", False), (ABSENT, False)):
            with self.subTest(value=value):
                p = self.start(**({} if value is ABSENT else {"grants": value}))
                self.assertEqual(p.caps, {"grants": want})
                self.assertIs(p.caps["grants"], want)
                self.bridge.close()

    def test_idle_events_reach_the_bus(self):
        self.handlers()
        q = self.bus()
        self.start(grants=True, idle=[self.GRANTS, self.REQUEST])
        self.assertLessEqual({"seen_grants", "seen_grant_request"}, set(self.wait_bus(q, ["seen_grants", "seen_grant_request"])))

    def test_mid_turn_events_reach_the_bus_not_the_turn(self):
        self.handlers()
        q = self.bus()
        self.start(grants=True, turn=[{"type": "text", "text": "hi"}, self.GRANTS, self.REQUEST, {"type": "done"}])
        events = self.run_turn()
        self.assertEqual(events, [{"t": "steering", "on": False}, {"t": "delta", "text": "hi"},
                                  {"t": "result", "text": "", "is_error": False}])
        self.assertLessEqual({"seen_grants", "seen_grant_request"}, set(self.wait_bus(q, ["seen_grants", "seen_grant_request"])))

    def test_killed_bridge_ends_the_turn(self):
        p = self.start(grants=True, turn=[{"type": "text", "text": "hi"}])       # no done: the turn waits on the bridge
        events = self.run_turn(on_event=lambda e: e["t"] == "delta" and os.kill(p.pid, signal.SIGKILL))
        self.assertEqual(events[-1], {"t": "error", "text": "The nixi bridge exited."})
        self.assertIsNone(self.bridge.proc)

    def test_fatal_ends_the_turn_with_its_message(self):
        self.start(grants=True, turn=[{"type": "fatal", "message": "fixture fatal"}])
        self.assertEqual(self.run_turn()[-1], {"t": "error", "text": "fixture fatal"})
        self.assertIsNone(self.bridge.proc)

    def stale_eof(self):
        """A retired bridge A whose EOF lands after B is published: True, True when B and its card are left alone."""
        s = self.server
        a = self.start(grants=True)
        with self.bridge.lock:
            self.bridge.proc = None                  # A retired, its reader not yet at EOF
        b = self.start(grants=True)
        card = {"ans": None, "ev": threading.Event()}
        with mock.patch.dict(s.APPROVALS.pending, {"t253": card}):
            os.killpg(a.pid, signal.SIGKILL)
            a.reader.join(5)
            self.assertFalse(a.reader.is_alive())
            return self.bridge.proc is b and b.poll() is None, not card["ev"].is_set()

    def test_stale_eof_leaves_the_new_bridge_alone(self):
        self.assertEqual(self.stale_eof(), (True, True))

    def test_stale_eof_mutants_fail(self):
        s, orig = self.server, self.server.Bridge.close
        with mock.patch.object(s.Bridge, "close", lambda self, only=None: orig(self)):          # close(only=p) as close()
            self.assertFalse(self.stale_eof()[0])
        self.reap()
        self.procs = []
        with mock.patch.object(s.Bridge, "close", lambda self, only=None: (s.APPROVALS.cancel_all(), orig(self, only=only))[1]):
            self.assertFalse(self.stale_eof()[1])                                                # the check after cancel_all

    def test_registered_type_is_handled_and_unknown_type_queued(self):
        seen = []
        self.handlers(x_extra=lambda p, o: seen.append(o))
        p = self.start(grants=True, idle=[{"type": "x_extra"}, {"type": "x_unknown"}], turn=[{"type": "x_unknown"}, {"type": "done"}])
        self.assertEqual(p.q.get(timeout=1), {"type": "x_unknown"})
        self.assertEqual(seen, [{"type": "x_extra"}])
        self.assertTrue(p.q.empty())
        self.assertEqual(self.run_turn(), [{"t": "steering", "on": False}, {"t": "result", "text": "", "is_error": False}])

    def test_raising_gone_callback_does_not_stop_the_sentinel(self):
        def boom(p):
            raise RuntimeError("callback")
        self.enterContext(mock.patch.object(self.server, "BRIDGE_GONE", [boom]))
        p = self.start(grants=True, turn=[{"type": "text", "text": "hi"}])
        events = self.run_turn(on_event=lambda e: e["t"] == "delta" and os.kill(p.pid, signal.SIGKILL))
        self.assertEqual(events[-1], {"t": "error", "text": "The nixi bridge exited."})

    def test_logs_carry_no_content(self):
        done = threading.Event()

        def raises(p, o):
            raise ValueError("SENTINEL_EXC")
        self.handlers(grant_request=raises, x_done=lambda p, o: done.set())
        err = self.enterContext(mock.patch("sys.stderr", new_callable=io.StringIO))
        self.start(grants=True, idle=[
            {"type": "grant_request", "id": "g1", "scope": "foreground", "agent": "SENTINEL_AGENT"},
            {"type": "ack", "of": "stop", "id": "S9", "ok": False, "reason": "SENTINEL_REASON", "message": "SENTINEL_MSG"},
            {"type": "ack", "of": ["x"], "message": "SENTINEL_MSG2"}, {"type": [], "reason": "SENTINEL_REASON2"},
            {"type": "x_done"}])
        self.assertTrue(done.wait(2))
        self.assertIn("ValueError", err.getvalue())
        self.assertNotIn("SENTINEL", err.getvalue())

    def test_unhashable_lines_are_skipped(self):
        self.start(grants=True, turn=[{"type": "ack", "of": ["x"]}, {"type": []}, {"type": "ack", "of": "trust", "id": {}},
                                      {"type": "text", "text": "hi"}, {"type": "done"}])
        self.assertEqual(self.run_turn(), [{"t": "steering", "on": False}, {"t": "delta", "text": "hi"},
                                           {"t": "result", "text": "", "is_error": False}])

    def test_state_exists_before_ready(self):
        s = self.server
        path = self.dir / "slow.json"
        path.write_text(json.dumps({"grants": True, "ready_delay": 1}))
        s.NIXI_BRIDGE = json.dumps([sys.executable, str(FAKE), str(path)])
        t = threading.Thread(target=self.bridge.start, daemon=True)
        t.start()
        end = time.monotonic() + 0.9
        while self.bridge.proc is None and time.monotonic() < end:
            time.sleep(0.01)
        p = self.bridge.proc
        self.assertIsNotNone(p)
        self.procs.append(p)
        self.assertEqual(p.caps, {"grants": False})
        self.assertIsInstance(p.q, queue.Queue)
        self.assertEqual(p.waiters, {})
        self.assertTrue(hasattr(p.wlock, "acquire"))
        self.assertIs(p.gone, False)
        s.state_info()
        self.assertIs(self.bridge.start(), p)
        t.join(5)
        self.assertIs(p.caps["grants"], True)

    def test_close_rechecks_inside_the_lock(self):
        s, real = self.server, self.bridge.lock
        a, b = mock.Mock(), mock.Mock()
        self.bridge.proc = a

        class PublishFirst:                          # B is published between close()'s first check and its lock
            def __enter__(self_):
                self.bridge.proc = b
                real.acquire()

            def __exit__(self_, *exc):
                real.release()
        self.bridge.lock = PublishFirst()
        try:
            with mock.patch.object(s.APPROVALS, "cancel_all") as cancel, mock.patch.object(s.Bridge, "_gone") as gone:
                self.bridge.close(only=a)
        finally:
            self.bridge.lock = real
        self.assertIs(self.bridge.proc, b)
        cancel.assert_not_called()
        gone.assert_not_called()
        b.stdin.write.assert_not_called()
        self.bridge.proc = None

    def test_old_bridge_transcript_replays(self):
        # recorded once from nixi-nixarchy master (no ready.grants) for the prompt "say ok"; the events are the old loop's
        self.start(transcript=str(TRANSCRIPT))
        self.assertEqual(self.run_turn("say ok"), [{"t": "steering", "on": False}, {"t": "status", "text": "Thinking…"},
                                                   {"t": "delta", "text": "ok"}, {"t": "result", "text": "", "is_error": False}])
