"""#267: Stop ends a turn that does not listen. Real processes and clocks; never a live Nixi, never the real Claude."""

import os
import signal
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv

AGENT = Path(__file__).with_name("fake_stubborn_agent.py")
NOTE = mock.call(t="note", text="Stop had to end it by force.")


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


if __name__ == "__main__":
    import unittest
    unittest.main()
