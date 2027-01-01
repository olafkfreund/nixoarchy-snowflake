"""Return waits use a monotonic deadline and check ownership after the last probe."""
import socket
import unittest
from unittest import mock

from test_visits import visits


class Back(unittest.TestCase):
    def setUp(self):
        self.peer = {"name": "razer", "address": "127.0.0.1", "visit_port": 23, "port": 24}
        self.calls, self.held, self.now = [], False, 100
        self.watch = visits.Watch(lambda: self.held, self.calls.append)
        self.enterContext(mock.patch.object(visits, "_awake", lambda: self.now))

    def wait_for_peer(self, peer=None):
        with mock.patch.object(self.watch, "probe", return_value=False):
            self.assertEqual(self.watch.add(peer or self.peer), "waiting")

    def advance(self, seconds):
        self.now += seconds
        self.watch.round()

    def test_refused_is_present_but_door_is_not_ready(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.peer["visit_port"] = s.getsockname()[1]
            self.assertEqual(self.watch.add(self.peer), "already")
            self.assertFalse(self.watch.probe(self.peer, door=True))

    def test_door_deadline_and_hold(self):
        self.wait_for_peer()
        with mock.patch.object(self.watch, "probe", side_effect=lambda p, door=False: not door):
            self.advance(30)
            for _ in range(11):
                self.advance(10)
            self.assertFalse(self.calls)
            self.held = True
            self.advance(10)
            self.assertFalse(self.calls)
            self.held = False
            self.advance(10)
        self.assertEqual(self.calls, [self.peer])

    def test_cancel_renew_or_clear_during_last_probe(self):
        for change in ("cancel", "renew", "clear"):
            with self.subTest(change=change):
                self.wait_for_peer()
                def final_probe():
                    if change == "renew":
                        self.wait_for_peer()
                    elif change == "clear":
                        self.watch.cancel()
                    else:
                        self.watch.cancel("razer")
                    return True
                probes = iter((True, True, final_probe))
                def probe(*args, **kwargs):
                    result = next(probes)
                    return result() if callable(result) else result
                with mock.patch.object(self.watch, "probe", side_effect=probe):
                    self.advance(30)
                self.assertFalse(self.calls)

    def test_ready_after_forty_seconds_then_gone_again(self):
        self.wait_for_peer()
        with mock.patch.object(self.watch, "probe", side_effect=[True, False, True, False, True, True, True]) as probe:
            self.advance(30)
            self.advance(9)
            self.assertEqual(probe.call_count, 2)
            self.advance(1)
            self.assertFalse(self.calls)
            self.advance(30)
            self.assertEqual(self.calls, [self.peer])

    def test_two_return_in_order(self):
        other = {**self.peer, "name": "p620", "visit_port": None}
        self.wait_for_peer()
        self.wait_for_peer(other)
        def start(peer):
            self.calls.append(peer)
            self.held = True
        self.watch.call = start
        with mock.patch.object(self.watch, "probe", return_value=True):
            self.advance(30)
            self.assertEqual(self.calls, [self.peer])
            self.held = False
            self.advance(10)
            self.assertEqual(self.calls, [self.peer, other])

    def test_expiry_and_restart(self):
        self.wait_for_peer()
        with mock.patch.object(self.watch, "probe", return_value=True) as probe:
            self.advance(86400)
            probe.assert_not_called()
        self.wait_for_peer()
        self.watch.stop()
        self.assertFalse(self.watch.entries)
        self.assertFalse(self.calls)

    def test_one_fault_does_not_end_the_watcher(self):
        rounds = []

        def fault():
            rounds.append(1)
            if len(rounds) > 1:
                self.watch.stopping.set()
            raise RuntimeError("once")
        with mock.patch.object(self.watch, "round", fault), mock.patch.object(self.watch.stopping, "wait", lambda _: self.watch.stopping.is_set()):
            self.watch.run()
        self.assertEqual(len(rounds), 2)
