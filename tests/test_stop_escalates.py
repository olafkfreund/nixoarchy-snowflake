"""#267: Stop ends a turn that does not listen. Real processes and clocks; never a live Nixi, never the real Claude."""

import os
import queue
import signal
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

import test_stop_all as stops                    # (a module, so its test classes are not collected here)
from test_speakable import _ServerEnv

AGENT = Path(__file__).with_name("fake_stubborn_agent.py")
NOTE = mock.call(t="note", text="Stop had to end it by force.")
FRESH = mock.call(t="note", text="Stop had to end it by force. The conversation starts fresh.")
TEXT, DONE = {"type": "text", "text": "x"}, {"type": "done"}


def wait_for(ok, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if ok():
            return True
        time.sleep(0.02)
    return ok()


def gone(pid):
    """Dead, or dead and only waiting to be collected by its new parent."""
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] in "ZX"
    except (FileNotFoundError, ProcessLookupError):
        return True


class Direct(_ServerEnv):
    def setUp(self):
        s = self.server
        self.dir = Path(tempfile.mkdtemp(prefix="stubborn-"))
        self.runs, self.pids, self.signals = 0, [], []
        self.pub = self.enterContext(mock.patch.object(s.BUS, "pub"))
        self.enterContext(mock.patch.object(s, "BRIDGED", False))
        self.enterContext(mock.patch.object(s, "claude_bin", return_value=sys.executable))
        self.enterContext(mock.patch.object(s.ST, "holds", None))
        self.enterContext(mock.patch.object(s.ST, "cwd", str(self.dir)))
        real = os.killpg

        def killpg(pid, sig):
            self.signals.append(sig)
            if self.hold and self.signals.count(signal.SIGTERM) == 2:
                self.hold.wait(10)                             # the second Stop is stuck here, with proc.reap taken
            real(pid, sig)

        self.hold = None
        self.enterContext(mock.patch.object(s.os, "killpg", side_effect=killpg))
        s.ST.stopped = False
        self.addCleanup(setattr, s.ST, "stopped", False)
        self.addCleanup(self.end)                              # before anything joins a thread: a red run must end too

    def end(self):
        for pid in self.pids:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def turn(self, *opts):
        """The real run_claude() on a thread, once the stand-in is ready → (thread, events, process, pids)."""
        self.runs += 1
        ready, events = self.dir / f"ready{self.runs}", []
        self.server.ST.stopped = False
        self.enterContext(mock.patch.object(self.server, "build_cmd", return_value=[sys.executable, str(AGENT), str(ready), *opts]))
        th = threading.Thread(target=self.server.run_claude, args=("hi", lambda **e: events.append(e), False), daemon=True)
        th.start()
        self.assertTrue(wait_for(ready.exists, 20), "the stand-in started")
        pids = [int(p) for p in ready.read_text().split()]
        self.pids += pids
        return th, events, self.server.ST.proc, pids

    def ended(self, th, events, pids):
        self.assertTrue(wait_for(lambda: all(map(gone, pids))), "every process of the turn is gone within five seconds")
        th.join(2)
        self.assertFalse(th.is_alive(), "the turn has ended")
        self.assertIn({"t": "stopped"}, events)
        self.assertTrue(wait_for(lambda: NOTE in self.pub.call_args_list))    # (published on the timer's thread, after the kill)
        self.assertEqual(self.pub.call_args_list.count(NOTE), 1)
        self.assertIsNone(self.server.ST.proc)

    def test_a_process_that_ignores_stop_is_ended(self):
        for opts in ((), ("child",)):
            with self.subTest(opts=opts):
                self.pub.reset_mock()
                th, events, _, pids = self.turn(*opts)
                t0 = time.monotonic()
                self.server.stop_proc()
                self.assertLess(time.monotonic() - t0, 0.2)
                self.ended(th, events, pids)
        self.assertTrue(self.turn()[0].is_alive(), "the next question runs")

    def test_a_child_that_holds_the_output_is_ended_after_its_parent(self):
        for stops in (1, 2):
            with self.subTest(stops=stops):
                self.pub.reset_mock()
                th, events, _, pids = self.turn("child", "leave")
                self.assertTrue(wait_for(lambda: gone(pids[0])))
                self.server.stop_proc()
                if stops == 2:
                    time.sleep(1)
                    self.server.stop_proc()
                self.ended(th, events, pids)

    def test_a_process_that_stops_in_time_is_not_killed(self):
        th, events, _, pids = self.turn("polite")
        self.server.stop_proc()
        th.join(3)
        self.assertFalse(th.is_alive())
        time.sleep(max(0, self.server.STOP_ACK_TIMEOUT - 0.5))
        self.assertEqual(self.signals, [signal.SIGTERM])
        self.assertNotIn(NOTE, self.pub.call_args_list)

    def test_a_late_timer_never_signals_a_collected_process(self):
        th, _, proc, pids = self.turn("polite")
        self.server.stop_proc()
        th.join(3)
        self.assertTrue(proc.collected)
        self.signals.clear()
        self.server._force_stop(proc)
        self.assertEqual(self.signals, [])
        self.assertNotIn(NOTE, self.pub.call_args_list)

    def test_a_second_stop_at_the_deadline_does_not_lose_the_kill(self):
        th, events, proc, pids = self.turn()
        self.hold = threading.Event()
        self.addCleanup(self.hold.set)
        self.server.stop_proc()
        second = threading.Thread(target=self.server.stop_proc, daemon=True)
        second.start()
        self.assertTrue(wait_for(lambda: len(self.signals) == 2))
        time.sleep(self.server.STOP_ACK_TIMEOUT + 0.5)
        self.assertTrue(proc.reap.locked())
        self.assertFalse(gone(pids[0]))
        self.hold.set()
        second.join(5)
        self.ended(th, events, pids)
        self.assertEqual(self.signals.count(signal.SIGKILL), 1)


class Bridged(stops.StopBase):
    """Nixi mode: a real fake bridge, the real run_bridge() and stop_proc(). kill_group and send are watched, not replaced."""

    def setUp(self):
        super().setUp()
        s, b = self.server, self.bridge
        self.mirror()
        self.crashes, self.gone, self.gates, self.at = [], mock.Mock(), {}, {}
        self.enterContext(mock.patch.object(threading, "excepthook", self.crashes.append))
        self.addCleanup(lambda: self.assertEqual(self.crashes, [], "no thread raised"))
        self.enterContext(mock.patch.object(s, "BRIDGE_GONE", [*s.BRIDGE_GONE, self.gone]))
        self.pub = self.enterContext(mock.patch.object(s.BUS, "pub", wraps=s.BUS.pub))
        self.kills = self.enterContext(mock.patch.object(b, "kill_group", wraps=b.kill_group))
        real = b.send

        def send(msg):
            if msg["type"] in self.gates:
                self.at[msg["type"]].set()
                self.gates[msg["type"]].wait(15)
            return real(msg)
        self.enterContext(mock.patch.object(b, "send", side_effect=send))
        self.addCleanup(self.end)                              # first of all: close() can wait for a lock only the kill frees

    def end(self):
        for gate in self.gates.values():
            gate.set()
        for f in self.dir.glob("detached*"):
            os.kill(int(f.read_text()), signal.SIGKILL)
        for p in self.procs:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def gate(self, *types):
        for ty in types:
            self.gates[ty], self.at[ty] = threading.Event(), threading.Event()

    def turn(self, on_event=None):
        """A turn as the request handler runs it → (its thread, its events)."""
        s, events = self.server, []

        def emit(**e):
            events.append(e)
            if on_event:
                on_event(e)

        def run():
            if not s.ST.lock.acquire(timeout=5):
                return events.append({"t": "no turn lock"})
            try:
                with s.STOP_LOCK:
                    s.ST.stopped, s.BRIDGE.turn = False, None
                s.run_bridge("hi", emit)
            finally:
                s.ST.lock.release()
        th = threading.Thread(target=run, daemon=True)
        th.start()
        return th, events

    def stop(self):
        """Stop on its own thread, as the page's request is → the thread."""
        th = threading.Thread(target=self.server.stop_proc, daemon=True)
        th.start()
        return th

    def said(self, events, t):
        return wait_for(lambda: any(e["t"] == t for e in events))

    def ended(self, th, secs=5):
        th.join(secs)
        self.assertFalse(th.is_alive(), "the turn has ended")

    def alive_later(self, p, since, secs=4):
        time.sleep(max(0, since + secs - time.monotonic()))
        self.assertIs(self.bridge.proc, p)
        self.assertIsNone(p.poll())
        self.kills.assert_not_called()
        self.assertNotIn(FRESH, self.pub.call_args_list)

    def next_turn_works(self):
        self.assertTrue(wait_for(lambda: self.bridge.proc is None), "the old bridge is retired")
        self.start()
        th, events = self.turn()
        self.ended(th)
        self.assertEqual(events[-1]["t"], "result")

    def test_stop_all_ends_a_turn_whose_output_is_held(self):
        self.start(grants=True, detached=str(self.dir / "detached"), turn=[TEXT])
        th, events = self.turn()
        self.assertTrue(self.said(events, "delta"))
        t0 = time.monotonic()
        self.server.stop_all()
        self.ended(th, t0 + 6 - time.monotonic())

    def test_a_bridge_that_ignores_stop_is_ended(self):
        for conf in ({}, {"detached": str(self.dir / "detached")}):
            with self.subTest(conf=list(conf)):
                self.pub.reset_mock(), self.gone.reset_mock()
                p = self.start(turn=[TEXT], log=str(self.log), **conf)
                th, events = self.turn()
                self.assertTrue(self.said(events, "delta"))
                self.stop()
                self.assertTrue(wait_for(lambda: gone(p.pid)), "the bridge is gone within five seconds")
                self.ended(th)
                self.assertEqual(events[-1], {"t": "stopped"})
                self.assertTrue(wait_for(lambda: FRESH in self.pub.call_args_list))
                self.assertEqual(self.pub.call_args_list.count(FRESH), 1)
                self.gone.assert_called_once()
                self.assertEqual(self.mirror_log(), [], "control of the desktop is left alone")
                self.next_turn_works()
                self.bridge.close()

    def test_a_dead_bridge_whose_output_is_held(self):
        p = self.start(turn=[TEXT], detached=str(self.dir / "detached"))
        th, events = self.turn()
        self.assertTrue(self.said(events, "delta"))
        os.kill(p.pid, signal.SIGKILL)
        self.assertTrue(wait_for(lambda: p.poll() is not None))
        self.assertTrue(th.is_alive(), "the held output keeps the turn")
        with mock.patch.object(self.server.os, "killpg") as killpg:
            self.stop()
            self.ended(th)
            killpg.assert_not_called()                         # its number may belong to someone else by now
        self.assertEqual(events[-1], {"t": "stopped"})
        self.next_turn_works()

    def test_stop_follows_the_turns_own_bridge(self):
        s, p = self.server, self.start(turn=[TEXT])
        th, events = self.turn()
        self.assertTrue(self.said(events, "delta"))
        with mock.patch.object(s, "_stop_bridge_turn") as follow, \
                mock.patch.object(s.Bridge, "alive", side_effect=lambda: setattr(self.bridge, "proc", p) or True):
            self.bridge.proc = None                            # Stop came while the bridge was being replaced
            s.stop_proc()
            self.bridge.proc = p
            self.assertTrue(wait_for(lambda: follow.called))
        self.assertEqual(follow.call_args.args[:2], (p, s.BRIDGE.turn))

    def test_a_turn_that_stops_in_time_keeps_its_bridge(self):
        p = self.start(turn=[TEXT], on={"cancel": [DONE]}, on_delay={"cancel": 1})
        th, events = self.turn()
        self.assertTrue(self.said(events, "delta"))
        t0 = time.monotonic()
        self.stop()
        self.ended(th)
        self.assertEqual(events[-1], {"t": "stopped"})
        self.alive_later(p, t0)
        self.gone.assert_not_called()
        self.assertEqual(self.mirror_log(), [])

    def test_a_late_cancel_never_reaches_the_next_turn(self):
        p = self.start(turn_delay=[1, 4], log=str(self.log))
        self.gate("cancel")
        first, _ = self.turn()
        self.assertTrue(wait_for(lambda: self.lines("prompt")))
        self.stop()
        self.assertTrue(self.at["cancel"].wait(5))
        self.ended(first)
        second, events = self.turn()
        self.assertTrue(wait_for(lambda: len(self.lines("prompt")) == 2))
        self.gates["cancel"].set()
        self.ended(second, 8)
        self.assertEqual(events[-1]["t"], "result")
        self.assertEqual(self.lines("cancel"), [])
        self.assertIs(self.bridge.proc, p)
        self.kills.assert_not_called()

    def test_a_stop_that_waits_acts_on_one_turn_only(self):
        s = self.server
        p = self.start(turn_delay=[1, 60], on={"cancel": [DONE]}, log=str(self.log))
        go, waiting, real = threading.Event(), threading.Event(), s.STOP_LOCK
        self.addCleanup(go.set)

        class Held:
            def __enter__(self):
                if threading.current_thread() is stopper:
                    waiting.set()
                    go.wait(15)
                return real.__enter__()

            def __exit__(self, *a):
                return real.__exit__(*a)
        stopper = threading.Thread(target=s.stop_proc, daemon=True)
        with mock.patch.object(s, "STOP_LOCK", Held()):
            first, a = self.turn()
            self.assertTrue(wait_for(lambda: self.lines("prompt")))
            stopper.start()
            self.assertTrue(waiting.wait(5))
            self.ended(first)
            second, b = self.turn()
            self.assertTrue(wait_for(lambda: len(self.lines("prompt")) == 2))
            t0 = time.monotonic()
            go.set()
            self.ended(second)
        self.assertEqual((a[-1]["t"], b[-1]["t"]), ("result", "stopped"))
        self.assertEqual(len(self.lines("cancel")), 1)
        self.alive_later(p, t0)

    def test_an_older_hung_write_does_not_keep_the_turn(self):
        self.start(read_stdin=False)
        threading.Thread(target=self.bridge.send, args=({"type": "pad", "text": "x" * 400000},), daemon=True).start()
        time.sleep(0.3)
        th, events = self.turn()
        self.assertTrue(self.said(events, "steering"))
        time.sleep(0.3)
        self.stop()
        self.ended(th)
        self.assertEqual(events[-1], {"t": "stopped"})
        self.next_turn_works()

    def test_a_stop_before_the_turn_is_known_beats_a_hung_write(self):
        self.start(read_stdin=False)
        threading.Thread(target=self.bridge.send, args=({"type": "pad", "text": "x" * 400000},), daemon=True).start()
        time.sleep(0.3)
        th, events = self.turn(on_event=lambda e: self.server.stop_proc() if e["t"] == "steering" else None)
        self.ended(th)
        self.assertEqual(events[-1], {"t": "stopped"})

    def test_a_slow_page_does_not_make_a_finished_turn_look_stuck(self):
        p = self.start(turn=[TEXT], on={"cancel": [DONE]})
        th, events = self.turn(on_event=lambda e: time.sleep(5) if e["t"] == "stopped" else None)
        self.assertTrue(self.said(events, "delta"))
        t0 = time.monotonic()
        self.stop()
        self.alive_later(p, t0, 5)
        self.ended(th)

    def test_a_stop_before_the_prompt_stops_that_turn(self):
        for order in (("prompt", "cancel"), ("cancel", "prompt")):
            with self.subTest(first=order[0]):
                p = self.start(log=str(self.log))
                self.gate("prompt", "cancel")
                th, events = self.turn()
                self.assertTrue(self.at["prompt"].wait(5))
                t0 = time.monotonic()
                self.stop()
                self.assertTrue(self.at["cancel"].wait(5))
                self.gates[order[0]].set()
                time.sleep(0.3)
                self.gates[order[1]].set()
                self.ended(th)
                self.assertEqual(events[-1], {"t": "stopped"})
                self.assertEqual(self.lines("prompt"), [])
                self.alive_later(p, t0)

    def test_stop_returns_at_once_from_a_deaf_bridge(self):
        p = self.start(turn=[TEXT], deaf_after="prompt")
        th, events = self.turn()
        self.assertTrue(self.said(events, "delta"))
        threading.Thread(target=self.bridge.send, args=({"type": "pad", "text": "x" * 400000},), daemon=True).start()
        time.sleep(0.3)
        stopper = self.stop()
        stopper.join(0.2)
        self.assertFalse(stopper.is_alive(), "Stop has returned")
        self.assertTrue(wait_for(lambda: gone(p.pid)))
        self.ended(th)
        self.next_turn_works()

    def test_stop_from_the_turns_own_thread(self):
        self.start(turn=[TEXT])
        th, events = self.turn(on_event=lambda e: self.server.stop_proc() if e["t"] == "delta" else None)
        self.ended(th)
        self.assertEqual(events[-1], {"t": "stopped"})

    def test_stop_twice_is_one_stop(self):
        self.start(turn=[TEXT], log=str(self.log))
        th, events = self.turn()
        self.assertTrue(self.said(events, "delta"))
        self.stop()
        self.stop()
        self.ended(th)
        time.sleep(0.5)
        self.assertEqual((len(self.lines("cancel")), self.kills.call_count), (1, 1))

    def test_stop_and_then_stop_all(self):
        p = self.grants(turn=[TEXT], on={"stop": [DONE]})
        th, events = self.turn()
        self.assertTrue(self.said(events, "delta"))
        t0 = time.monotonic()
        self.stop()
        self.server.stop_all()
        self.ended(th)
        self.alive_later(p, t0)

    def test_a_stand_in_bridge_needs_nothing_new(self):
        p = mock.Mock(q=queue.Queue())
        p.poll.return_value = None
        with mock.patch.object(self.bridge, "proc", p), \
                mock.patch.object(self.bridge, "send", side_effect=lambda m: p.q.put(DONE) or True):
            th, events = self.turn()
            self.ended(th)
            self.assertEqual(events[-1]["t"], "result")
            self.stop().join(2)
            time.sleep(0.2)


if __name__ == "__main__":
    import unittest
    unittest.main()
