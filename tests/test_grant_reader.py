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
                self.assertEqual(p.caps, {"grants": want, "signin": False})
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
        self.assertEqual(p.caps, {"grants": False, "signin": False})
        self.assertEqual(p.level, {})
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


class AckTest(FakeBridgeTest):
    """Step 3: Bridge.ask_ack and kill_group, and the three helpers that wait for an ack."""

    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(self.server, "ACK_TIMEOUT", 0.5))

    def gone_pid(self, pid, timeout=3.0):
        end = time.monotonic() + timeout
        while True:
            try:                                                 # a zombie waiting for its reaper counts as gone
                if Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z":
                    return True
            except (FileNotFoundError, ProcessLookupError):
                return True
            if time.monotonic() >= end:
                return False
            time.sleep(0.02)

    def grandchild(self):
        """A fake that never acks and leaves a child in its group; returns (p, child pid)."""
        path = self.dir / "child.pid"
        p = self.start(grants=True, grandchild=str(path))
        pid = int(path.read_text())
        self.addCleanup(self.kill_pid, pid)
        return p, pid

    @staticmethod
    def kill_pid(pid):
        try:
            os.kill(pid, signal.SIGKILL)                         # (only the child this test's fake started)
        except ProcessLookupError:
            pass

    def test_helpers_answer_with_their_messages(self):
        s = self.server
        self.start(grants=True, reply={"trust": {"type": "ack", "of": "trust", "ok": True, "trust": "mechanic"},
                                       "remember": {"type": "ack", "of": "remember", "ok": False, "message": "no link"}})
        self.assertEqual(s.bridge_trust("mechanic"), "Trust set to Mechanic.")
        self.assertEqual(s.bridge_remember("a fact"), (False, "no link"))
        self.assertIsNotNone(self.bridge.proc)                   # an answered ask leaves the bridge running

    def test_fatal_gives_the_fixed_texts_and_reaps(self):
        s = self.server
        fatal = {"type": "fatal", "message": "fixture fatal"}
        for name, call, want in (("trust", lambda: s.bridge_trust("guide"), "The nixi bridge stopped before it confirmed the trust level."),
                                 ("remember", lambda: s.bridge_remember("x"), (False, "The nixi bridge stopped before it saved that."))):
            with self.subTest(name=name):
                p = self.start(grants=True, reply={name: fatal})
                self.assertEqual(call(), want)
                self.assertIsNotNone(p.poll(), "the helper returns only after the old bridge is reaped")
                self.assertIsNone(self.bridge.proc)

    def test_no_answer_ends_within_the_timeout_and_retires(self):
        s = self.server
        for name, call in (("trust", lambda: s.bridge_trust("guide")), ("remember", lambda: s.bridge_remember("x"))):
            with self.subTest(name=name):
                p = self.start(grants=True)
                t0 = time.monotonic()
                call()
                self.assertLess(time.monotonic() - t0, 2.5)
                self.assertIsNotNone(p.poll())
                self.assertIsNone(self.bridge.proc)
                self.assertEqual(p.waiters, {})

    def test_back_to_back_stop_acks_reach_their_own_ask(self):
        p = self.start(grants=True, ack=True, ack_delay={"S1": 0.4, "S2": 0.1})
        got = {}

        def ask(sid):
            got[sid] = self.bridge.ask_ack(p, "stop", {"type": "stop", "id": sid}, timeout=2, id=sid)
        ts = [threading.Thread(target=ask, args=(sid,)) for sid in ("S1", "S2")]
        for t in ts:
            t.start()
        for t in ts:
            t.join(5)
        self.assertEqual({sid: o["id"] for sid, o in got.items()}, {"S1": "S1", "S2": "S2"})
        self.assertTrue(p.q.empty())
        self.assertIsNotNone(self.bridge.proc)

    def test_back_to_back_mutant_without_id_fails(self):
        p = self.start(grants=True, ack=True, ack_delay={"S1": 0.4, "S2": 0.1})
        got = {}

        def ask(sid):                                            # mutant: the waiter is keyed by `of` only
            got[sid] = self.bridge.ask_ack(p, "stop", {"type": "stop", "id": sid}, timeout=1)
        ts = [threading.Thread(target=ask, args=(sid,)) for sid in ("S1", "S2")]
        for t in ts:
            t.start()
            time.sleep(0.05)
        for t in ts:
            t.join(5)
        self.assertNotEqual({sid: (o or {}).get("id") for sid, o in got.items()}, {"S1": "S1", "S2": "S2"})

    def test_stop_ack_without_a_waiter_is_dropped(self):
        p = self.start(grants=True, idle=[{"type": "ack", "of": "stop", "id": "S9", "ok": True}, {"type": "x_mark"}])
        self.assertEqual(p.q.get(timeout=1), {"type": "x_mark"})

    def test_timeout_empties_the_waiters_and_no_late_ack_is_queued(self):
        p = self.start(grants=True, ack=True, ack_delay={"S1": 1.5})
        self.assertIsNone(self.bridge.ask_ack(p, "stop", {"type": "stop", "id": "S1"}, timeout=0.3, id="S1"))
        self.assertEqual(p.waiters, {})
        p.reader.join(5)
        self.assertEqual(p.q.get(timeout=1), None)               # only the EOF sentinel
        self.assertTrue(p.q.empty())

    def test_ack_taken_just_after_the_timeout_is_returned(self):
        s, p = self.server, self.start(grants=True)
        ack = {"type": "ack", "of": "stop", "id": "S1", "ok": True}
        real = queue.Queue

        class LateQueue(real):                                   # the reader takes the waiter as the timeout fires
            def get(self_, block=True, timeout=None):
                if timeout == 0.3:
                    with p.wlock:
                        w = p.waiters.pop(("stop", "S1"))
                    threading.Timer(0.1, w.put, args=(ack,)).start()
                    raise queue.Empty
                return real.get(self_, block, timeout)
        with mock.patch.object(s.queue, "Queue", LateQueue), mock.patch.object(s.Bridge, "kill_group") as kill:
            self.assertEqual(self.bridge.ask_ack(p, "stop", {"type": "stop", "id": "S1"}, timeout=0.3, id="S1"), ack)
        kill.assert_not_called()

    def test_blocked_write_does_not_block_the_ask(self):
        p = self.start(grants=True, read_stdin=False)
        threading.Thread(target=self.bridge.send, args=({"type": "pad", "text": "x" * 400000},), daemon=True).start()
        time.sleep(0.2)
        self.assertTrue(self.bridge.lock.locked(), "the large write holds the lock on a full pipe")
        t0 = time.monotonic()
        self.assertIsNone(self.bridge.ask_ack(p, "stop", {"type": "stop", "id": "S1"}, timeout=2, id="S1"))
        self.assertLess(time.monotonic() - t0, 3.5)
        self.assertIsNotNone(p.poll())
        self.assertTrue(self.bridge.lock.acquire(timeout=1))
        self.bridge.lock.release()

    def test_timeout_kills_the_grandchild_with_sigkill_only(self):
        s = self.server
        p, pid = self.grandchild()
        with mock.patch.object(s.os, "killpg", wraps=os.killpg) as killpg:
            self.assertIsNone(self.bridge.ask_ack(p, "stop", {"type": "stop", "id": "S1"}, timeout=0.3, id="S1"))
        self.assertTrue(self.gone_pid(pid), "the grandchild survived")
        self.assertEqual(killpg.call_args_list, [mock.call(p.pid, signal.SIGKILL)])      # never SIGINT or SIGTERM to the group
        self.assertIsNone(self.bridge.proc)

    def test_kill_group_mutant_p_kill_leaves_the_grandchild(self):
        s = self.server
        p, pid = self.grandchild()
        with mock.patch.object(s.Bridge, "kill_group", lambda self, p: (p.kill(), self.close(only=p))):
            self.bridge.ask_ack(p, "stop", {"type": "stop", "id": "S1"}, timeout=0.3, id="S1")
        self.assertFalse(self.gone_pid(pid, 0.5))

    def reaped_leader(self):
        p, pid = self.grandchild()
        os.kill(p.pid, signal.SIGKILL)                           # the leader only: its reader retires it at EOF
        p.reader.join(5)
        self.assertIsNotNone(p.poll())
        self.assertIsNone(self.bridge.proc)
        return p, pid

    def test_reaped_leader_still_has_its_grandchild_killed(self):
        p, pid = self.reaped_leader()
        self.bridge.kill_group(p)
        self.assertTrue(self.gone_pid(pid))

    def test_returncode_guard_mutant_leaves_the_grandchild(self):
        s, orig = self.server, self.server.Bridge.kill_group
        p, pid = self.reaped_leader()
        with mock.patch.object(s.Bridge, "kill_group", lambda self, p: p.returncode is None and orig(self, p)):
            self.bridge.kill_group(p)
        self.assertFalse(self.gone_pid(pid, 0.5))

    def test_kill_group_signals_once(self):
        s, p = self.server, self.start(grants=True)
        with mock.patch.object(s.os, "killpg", wraps=os.killpg) as killpg:
            self.bridge.kill_group(p)
            self.bridge.kill_group(p)
        self.assertEqual(killpg.call_count, 1)

    def test_close_fallback_is_sigkill_only(self):
        s, p = self.server, self.start(grants=True, read_stdin=False)       # ignores close and stdin EOF
        with mock.patch.object(s.os, "killpg", wraps=os.killpg) as killpg:
            self.bridge.close()
        self.assertEqual(killpg.call_args_list, [mock.call(p.pid, signal.SIGKILL)])
        self.assertEqual(p.returncode, -signal.SIGKILL)

    def gone_count(self, proc_ends):
        calls = []
        self.enterContext(mock.patch.object(self.server, "BRIDGE_GONE", [calls.append]))
        p = self.start(grants=True)
        proc_ends(p)
        p.reader.join(5)
        return calls.count(p)

    def test_gone_callbacks_run_once_per_proc(self):
        def ends(p):
            self.bridge.kill_group(p)
            self.bridge.close()
            self.bridge.close(only=p)
        self.assertEqual(self.gone_count(ends), 1)

    def test_gone_mutant_without_the_flag_runs_twice(self):
        s = self.server

        def gone(p):
            for fn in list(s.BRIDGE_GONE):
                fn(p)
        self.enterContext(mock.patch.object(s.Bridge, "_gone", staticmethod(gone)))
        self.assertGreater(self.gone_count(self.bridge.kill_group), 1)

    def test_close_of_a_retired_proc_does_nothing(self):
        s, p = self.server, self.start(grants=True)
        self.bridge.close(only=p)
        calls = []
        with mock.patch.object(s.APPROVALS, "cancel_all") as cancel, mock.patch.object(s, "BRIDGE_GONE", [calls.append]):
            self.bridge.close(only=p)
        cancel.assert_not_called()
        self.assertEqual(calls, [])


class GrantsTest(FakeBridgeTest):
    """Step 4: the Grants state and cards, card_hold, state_info and the SSE re-emit."""

    def setUp(self):
        super().setUp()
        s = self.server
        s.GRANTS.__init__()                                      # (the module's one Grants: BRIDGE_EVENTS holds its methods)
        self.addCleanup(s.GRANTS.__init__)
        self.enterContext(mock.patch.object(s, "held_reason", return_value=None))
        self.enterContext(mock.patch.object(s.Wake, "asleep", False))
        self.q = self.bus()

    def events(self, timeout=0.5, until=None):
        out, end = [], time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                ev = self.q.get(timeout=max(0.01, end - time.monotonic()))
            except queue.Empty:
                break
            if ev.get("t") in ("grants", "grant", "grant_done"):
                out.append(ev)
                if until and until(out):
                    break
        return out

    def cards(self, evs):
        return [e for e in evs if e["t"] == "grant"]

    def req(self, gid="g1", scope="foreground", **kw):
        return {"type": "grant_request", "id": gid, "scope": scope, **kw}

    def test_old_bridge_opens_no_card(self):
        s = self.server
        self.start(idle=[self.req(), {"type": "grants", "agentDesktop": True, "foreground": True, "pending": None}])
        self.assertEqual(self.events(), [])
        self.assertEqual(s.GRANTS.cards, {})
        self.assertEqual(s.GRANTS.snapshot(), {"agentDesktop": False, "foreground": False, "pending": None})
        self.assertEqual(s.GRANTS.card_events(), [])
        self.assertIs(s.state_info()["grants"], False)

    def test_old_bridge_mutant_without_the_caps_guard_opens_a_card(self):
        s = self.server
        with mock.patch.object(s.Grants, "_live", staticmethod(lambda p: p is s.BRIDGE.proc)):
            self.start(idle=[self.req()])
            self.assertTrue(self.cards(self.events(until=self.cards)))

    def test_grants_bridge_in_state_info(self):
        self.start(grants=True)
        self.assertIs(self.server.state_info()["grants"], True)

    def test_scopes_give_their_lifetimes_and_two_cards_end_one_by_one(self):
        s = self.server
        self.start(grants=True, idle=[self.req("g1", "agent-desktop", agent="claude"), self.req("g2", "foreground")])
        cards = self.cards(self.events(until=lambda o: len(self.cards(o)) == 2))
        by_id = {c["id"]: c for c in cards}
        self.assertEqual(by_id["g1"], {"t": "grant", "id": "g1", "scope": "agent-desktop", "agent": "claude", "life": "chat", "allow": True})
        self.assertEqual((by_id["g2"]["life"], by_id["g2"]["agent"]), ("task", "An agent"))
        p = self.bridge.proc
        s.GRANTS.on_end(p, {"type": "grant_request_end", "id": "g1"})
        self.assertEqual(list(s.GRANTS.cards), ["g2"])
        s.GRANTS.on_end(p, {"type": "grant_request_end", "id": "g2"})
        self.assertEqual([(e["id"], e["why"]) for e in self.events() if e["t"] == "grant_done"], [("g1", "end"), ("g2", "end")])

    def test_unknown_scope_has_no_allow_and_bad_ids_are_dropped(self):
        self.start(grants=True, idle=[self.req("g1", "root"), self.req("bad id"), self.req("x" * 65), self.req(["g"]), self.req(None)])
        cards = self.cards(self.events())
        self.assertEqual([(c["id"], c["scope"], c["allow"]) for c in cards], [("g1", "unknown", False)])

    def test_agent_is_cut_and_stripped(self):
        self.start(grants=True, idle=[self.req(agent="<b>" + "a" * 300 + "</b>")])
        agent = self.cards(self.events(until=self.cards))[0]["agent"]
        self.assertEqual(agent, "b" + "a" * 39)

    def test_a_repeat_changes_nothing(self):
        s = self.server
        self.start(grants=True, idle=[self.req(agent="one"), self.req(agent="two")])
        self.assertEqual(len(self.cards(self.events())), 1)
        self.assertEqual(s.GRANTS.cards["g1"]["agent"], "one")

    def test_held_cards_are_marked_quiet_and_never_spoken(self):
        s = self.server
        for name, patch, hold in (("meeting", mock.patch.object(s, "held_reason", return_value="meeting"), "meeting"),
                                  ("asleep", mock.patch.object(s.Wake, "asleep", True), "hidden")):
            with self.subTest(name=name), patch:
                s.GRANTS.__init__()
                self.start(grants=True, idle=[self.req(name)])
                card = self.cards(self.events(until=self.cards))[0]
                self.assertEqual((card.get("quiet"), card.get("hold")), (True, hold))
                self.assertNotIn("say", card)
                self.bridge.close()

    def test_reload_gets_the_state_and_open_cards(self):
        s = self.server
        self.start(grants=True, idle=[{"type": "grants", "agentDesktop": True, "foreground": False, "pending": "foreground"},
                                      self.req()])
        self.events(until=self.cards)
        sent = []
        h = s.Handler.__new__(s.Handler)
        h._sse = lambda: (lambda **e: sent.append(e), [False])
        with mock.patch.object(s.Call, "current_event", return_value=None):
            h.events()
        self.assertIn({"t": "grants", "agentDesktop": True, "foreground": False, "pending": "foreground"}, sent)
        self.assertEqual([e["id"] for e in sent if e["t"] == "grant"], ["g1"])

    def ends_clear(self, end):
        s = self.server
        p = self.start(grants=True, idle=[{"type": "grants", "agentDesktop": True, "foreground": True, "pending": None}, self.req()],
                       turn=[{"type": "fatal", "message": "x"}])
        self.events(until=self.cards)
        end(p)
        evs = self.events(1.0, until=lambda o: o[-1]["t"] == "grants")
        return (s.GRANTS.snapshot() == {"agentDesktop": False, "foreground": False, "pending": None}
                and [(e["t"], e.get("id"), e.get("why")) for e in evs] == [("grant_done", "g1", "bridge"), ("grants", None, None)]
                and evs[-1] == {"t": "grants", "agentDesktop": False, "foreground": False, "pending": None})

    def eof(self, p):
        os.killpg(p.pid, signal.SIGKILL)

    def fatal(self, p):
        self.server.BRIDGE.send({"type": "prompt", "text": "x"})

    def test_eof_fatal_and_close_each_clear_the_grants(self):
        for name, end in (("eof", self.eof), ("fatal", self.fatal), ("close", lambda p: self.bridge.close())):
            with self.subTest(name=name):
                self.server.GRANTS.__init__()
                self.assertTrue(self.ends_clear(end))
                self.bridge.close()

    def test_reset_only_on_close_mutant_fails_at_eof(self):
        s, orig = self.server, self.server.Bridge.close
        with mock.patch.object(s, "BRIDGE_GONE", []), \
                mock.patch.object(s.Bridge, "close", lambda self, only=None: (s.GRANTS.gone(self.proc) if only is None and self.proc else None, orig(self, only))[1]):
            self.assertFalse(self.ends_clear(self.eof))

    def interleave(self, show=None):
        """grant_request_end lands while the card thread is between its check and its publish: the grant events seen."""
        s = self.server
        p = self.start(grants=True)
        end = {"type": "grant_request_end", "id": "g1"}
        with mock.patch.object(s, "card_hold", side_effect=lambda: (s.GRANTS.on_end(p, end), {})[1]), \
                mock.patch.object(s.threading, "Thread", side_effect=lambda target, args, daemon: mock.Mock(start=lambda: target(*args))):
            if show:
                self.enterContext(mock.patch.object(s.Grants, "_show", show))
            s.GRANTS.on_request(p, self.req())
        return [e["t"] for e in self.events()]

    def test_no_grant_after_its_grant_done(self):
        seen = self.interleave()
        self.assertNotIn("grant", seen[seen.index("grant_done"):] if "grant_done" in seen else [])

    def test_interleave_mutant_publishes_after_done(self):
        s = self.server

        def show(self_, gid):                                    # mutant: check, unlock, then hold and publish
            with self_.lock:
                c = self_.cards.get(gid)
            hold = s.card_hold()
            if c:
                s.BUS.pub(**self_._event(gid, c, hold))
        self.assertEqual(self.interleave(show), ["grant_done", "grant"])

    def test_answer_blocked_on_the_bridge_lock_does_not_stall_the_reader(self):
        s = self.server
        p = self.start(grants=True, idle=[self.req()])
        self.events(until=self.cards)
        with self.bridge.lock:                                   # a write that holds BRIDGE.lock on a full pipe
            t = threading.Thread(target=s.GRANTS.answer, args=("g1", "deny"), daemon=True)
            t.start()
            time.sleep(0.1)
            done = threading.Event()
            threading.Thread(target=lambda: (s.GRANTS.on_grants(p, {"type": "grants", "agentDesktop": True}), done.set()),
                             daemon=True).start()
            self.assertTrue(done.wait(1), "the reader's grants handling stalled behind Grants.answer")
        t.join(5)
        self.assertTrue(s.GRANTS.snapshot()["agentDesktop"])

    def test_retired_bridge_eof_leaves_the_newer_grants(self):
        s = self.server
        a = self.start(grants=True, idle=[self.req("ga")])
        self.events(until=self.cards)
        with self.bridge.lock:
            self.bridge.proc = None                              # A retired, its reader not yet at EOF
        b = self.start(grants=True, idle=[{"type": "grants", "agentDesktop": True}, self.req("gb")])
        self.events(until=lambda o: any(e.get("id") == "gb" for e in o))
        os.killpg(a.pid, signal.SIGKILL)
        a.reader.join(5)
        self.assertIs(self.bridge.proc, b)
        self.assertIn("gb", s.GRANTS.cards)
        self.assertTrue(s.GRANTS.snapshot()["agentDesktop"])
