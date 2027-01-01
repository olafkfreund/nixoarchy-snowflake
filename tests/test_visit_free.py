"""Comparison snapshots retain configuration order and never select missing readings."""
import threading
from unittest import mock

from test_visits import Pair, visits, wait_for


class Free(Pair):
    def test_snapshots(self):
        peers = [{"name": n} for n in ("slow", "equal", "no", "timeout", "higher")]

        def answer(peer, q, look):
            if peer["name"] == "no":
                return {"case": "no"}
            if peer["name"] == "timeout":
                return {"case": "slow"}
            return {"case": "away", "readings": {"cpu_pct": 7 if peer["name"] == "higher" else 5, "mem": {"available": 5, "total": 10}}}

        with mock.patch.object(visits, "ask", answer), mock.patch.object(visits, "collect", return_value={"cpu_pct": 5, "mem": None}):
            first = self.asker.free("comparison", peers, "local")
            self.assertTrue(wait_for(lambda: self.events and self.events[-1].get("say")))
        self.assertEqual(first["seq"], 0)
        self.assertEqual([h["name"] for h in first["hosts"]], ["local", "slow", "equal", "no", "timeout", "higher"])
        self.assertEqual(self.events[-1]["best"], 1)
        self.assertEqual([s["seq"] for s in self.events], list(range(1, 7)))

    def test_a_finished_comparison_does_not_hold_a_return(self):
        now = [visits.time.monotonic()]
        with mock.patch.object(visits, "ask", return_value={"case": "no"}), mock.patch.object(visits, "collect", return_value={"cpu_pct": 5, "mem": None}), \
                mock.patch.object(visits.time, "monotonic", lambda: now[0]):
            self.asker.free("comparison", [{"name": "razer"}], "local")
            self.assertTrue(self.asker.busy())
            self.assertTrue(wait_for(lambda: self.events and self.events[-1].get("say")))
            self.assertTrue(self.asker.busy())                  # he is still saying it
            now[0] += visits.SHOWN + 1                          # and the page never ended it
            self.assertFalse(self.asker.busy())

    def test_replacement_shares_the_four_workers(self):
        asked, release = [], threading.Event()

        def answer(peer, q, look):
            asked.append(peer["name"])
            release.wait(3)
            return {"case": "no"}

        with mock.patch.object(visits, "ask", answer), mock.patch.object(visits, "collect", return_value={"cpu_pct": None, "mem": None}):
            try:
                self.asker.free("first", [{"name": str(i)} for i in range(8)], "local")
                self.assertTrue(wait_for(lambda: len(asked) == 4))
                self.asker.free("second", [{"name": "new"}], "local")
                self.assertFalse(wait_for(lambda: len(asked) > 4, 0.1))
            finally:
                release.set()
            self.assertTrue(wait_for(lambda: self.events[-1].get("say") and self.events[-1]["id"] == "second"))
            self.assertEqual(asked[-1], "new")
            self.assertEqual(len(asked), 5)
            self.assertEqual(self.events[-1]["say"], "I couldn't compare them.")
            self.assertNotIn("best", self.events[-1])
