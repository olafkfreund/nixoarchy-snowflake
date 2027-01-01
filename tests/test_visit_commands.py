"""Commands from another machine (#298): each id once, only with the right permission, and always a record. Nothing real is ever run here."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "app"))
import visit_commands as vc  # noqa: E402
import visit_serve  # noqa: E402
import visit_wire as wire  # noqa: E402
import visits  # noqa: E402

A, B = "a" * 32, "b" * 32


class CommandsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.now, self.ran, self.shown = Path(tmp.name), 1000.0, [], []
        self.ok, self.hold, self.on, self.gate = True, None, {"razer", "p510"}, threading.Event()
        self.gate.set()
        self.enterContext(mock.patch.object(vc.os, "fsync"))              # (a busy disk must not decide what comes first)
        for k, v in (("GOING", 0.1), ("ANSWER_IN", 0.4)):
            p = mock.patch.object(vc, k, v)
            p.start()
            self.addCleanup(p.stop)
        self.c = self.new()

    def new(self):
        def do(cmd):
            def run():
                self.assertIn((cmd, "authorised"), [(e["cmd"], e["state"]) for e in self.disk()])          # written down before it starts
                self.ran.append(cmd)
                self.gate.wait(5)
                return self.ok
            return run
        return vc.Commands(self.dir, lambda n: n in self.on, lambda: self.hold, self.shown.append, {k: do(k) for k in ("lock", "pause", "suspend", "restart-nixi")}, lambda: self.now)

    def disk(self):
        return json.loads((self.dir / "visit_commands.json").read_text())

    def until(self, f, secs=3):
        end = time.monotonic() + secs
        while not f():
            self.assertLess(time.monotonic(), end, "it did not happen")
            time.sleep(0.01)

    def order(self, cmd="lock", cid=A, policy="allow", name="razer", c=None):
        return (c or self.c).order(name, cmd, cid, {}, policy)

    def ask(self, cid=A, cmd="suspend"):
        self.assertEqual(self.order(cmd, cid, "ask"), "asking")
        self.until(self.c.card)
        self.key = self.c.card()["ask"]
        self.assertNotEqual(self.key, cid)

    # ---- allowed without a click
    def test_allowed_runs_at_once_also_when_held(self):
        self.hold = "locked"
        self.assertEqual(self.order(), "done")
        self.until(lambda: self.shown)
        self.assertEqual((self.ran, self.shown, self.disk()[0]["state"]), (["lock"], [{"did": "lock", "from": "razer", "look": {}}], "done"))

    def test_a_failure_and_a_crash_are_failed(self):
        self.ok = False
        self.assertEqual(self.order(), "failed")
        self.c.do["pause"] = lambda: 1 / 0
        self.assertEqual(self.order("pause", B), "failed")

    def test_visits_off(self):
        self.on = set()
        self.assertEqual((self.order(), self.order(cmd="suspend", cid=B, policy="ask")), ("no", "no"))
        self.assertEqual((self.ran, self.shown), ([], []))

    # ---- once
    def test_the_same_id_runs_once(self):
        self.gate.clear()
        got = []
        ts = [threading.Thread(target=lambda: got.append(self.order())) for _ in range(8)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(5)
        self.assertEqual((set(got), self.ran), ({"running"}, ["lock"]))
        self.gate.set()
        self.until(lambda: self.c.status("razer", A) == "done")
        self.assertEqual((self.order(), self.order(c=self.new()), self.ran), ("done", "done", ["lock"]))

    def test_an_id_is_never_forgotten(self):
        self.assertEqual(self.order(), "done")
        for i in range(vc.KEEP + 1):
            self.order("pause", f"{i:032x}")
        self.assertEqual((len(self.disk()), [e for e in self.disk() if e["id"] == A]), (vc.KEEP, []))
        n = len(self.ran)
        self.assertEqual((self.order(), self.order(c=self.new()), len(self.ran)), ("unknown", "unknown", n))

    def test_no_record_no_command(self):
        with mock.patch.object(vc.os, "fsync", side_effect=OSError):
            self.assertEqual(self.order(), "failed")
        self.assertEqual(self.order(cid=B), "failed")                      # and from then on
        for name, text in (("visit_commands.json", "[{"), ("visit_commands.json", '{"a": 1}'), ("visit_commands.json", '[{"id": 1}]')):
            with self.subTest(text=text):
                (self.dir / name).write_text(text)
                c = self.new()
                self.assertEqual((self.order(c=c, cid="c" * 32), c.broken), ("failed", True))
        self.assertEqual(self.ran, [])

    def test_no_record_at_the_click(self):
        self.ask()
        with mock.patch.object(vc.os, "replace", side_effect=OSError):
            self.assertFalse(self.c.answer(self.key, True))
        self.assertEqual((self.c.status("razer", A), self.ran), ("failed", []))

    def test_one_at_a_time(self):
        self.ask()
        self.assertEqual((self.order(cid=B), self.ran), ("busy", []))
        self.c.answer(self.key, False)
        self.assertEqual(self.order(cid="c" * 32), "done")

    # ---- the click
    def test_a_yes(self):
        self.ask()
        self.assertEqual(self.ran, [])
        self.assertTrue(self.c.answer(self.key, True))
        self.assertFalse(self.c.answer(self.key, True))                           # a second click on the same card
        self.assertEqual(self.c.status("razer", A), "sleeping")
        self.until(lambda: self.disk()[0]["state"] == "sleeping")
        self.assertEqual((self.ran, self.shown[-1]), (["suspend"], {"gone": self.key}))

    def test_the_card_for_a_new_page_and_stop_here(self):
        self.assertIsNone(self.c.card())
        self.c.dismiss()
        self.ask()
        self.assertEqual(self.c.card(), {"ask": self.key, "from": "razer", "cmd": "suspend", "look": {}})
        self.c.dismiss()
        self.assertEqual((self.c.card(), self.c.status("razer", A), self.ran), (None, "refused", []))

    def test_a_no_and_an_unknown_card(self):
        self.ask()
        self.assertTrue(self.c.answer(self.key, False))
        self.assertEqual((self.c.answer(self.key, True), self.c.answer(B, True), self.c.status("razer", A), self.ran), (False, False, "refused", []))

    def test_what_makes_a_click_too_late(self):
        def later(secs):
            self.now += secs

        def quiet():
            later(6.1)

        def expired():
            for _ in range(12):
                later(5)
                self.c.live and self.c.live[next(iter(self.c.live))].update(seen=self.now)
        cases = {"withdrawn": quiet, "expired": expired, "no": lambda: self.on.discard("razer"), "held": lambda: setattr(self, "hold", "meeting")}
        for i, (want, change) in enumerate(cases.items()):
            with self.subTest(want), mock.patch.object(self.c.cond, "wait", side_effect=lambda t=None: (self.c.cond.release(), time.sleep(0.4), self.c.cond.acquire())):
                cid = f"{i:032x}"
                self.ask(cid)
                change()                                                   # and the click comes before the card is cleared away
                self.assertFalse(self.c.answer(self.key, True))
                self.assertEqual(self.c.status("razer", cid), want)
                self.on, self.hold = {"razer", "p510"}, None
        self.assertEqual(self.ran, [])

    def test_a_card_goes_by_itself(self):
        for want, change in (("withdrawn", lambda: setattr(self, "now", self.now + 7)), ("no", self.on.clear)):
            with self.subTest(want):
                cid = want[0].encode().hex() * 16
                self.ask(cid)
                change()
                self.until(lambda c=self.key: self.shown[-1] == {"gone": c})
                self.assertEqual(self.disk()[-1]["state"], want)

    def test_a_status_keeps_the_card(self):
        self.ask()
        for _ in range(8):
            self.now += 5
            self.assertEqual(self.c.status("razer", A), "asking")
            time.sleep(0.03)
        self.assertTrue(self.c.answer(self.key, True))

    def test_nobody_can_click(self):
        self.hold = "locked"
        self.assertEqual(self.order("suspend", policy="ask"), "held")
        self.assertEqual(self.ran, [])
        self.assertEqual(len(self.shown), 1)
        self.assertNotEqual(self.shown[0]["gone"], A)

    def test_cancel(self):
        self.ask()
        self.assertEqual(self.c.status("razer", A, cancel=True), "withdrawn")
        self.assertFalse(self.c.answer(self.key, True))
        self.gate.clear()
        self.ask(B, "restart-nixi")
        self.assertTrue(self.c.answer(self.key, True))
        self.assertEqual(self.c.status("razer", B, cancel=True), "running")      # what was allowed is not undone
        self.gate.set()

    def test_another_machine_and_an_unknown_id(self):
        self.ask()
        self.assertEqual((self.c.status("p510", A), self.c.status("p510", A, cancel=True), self.order(name="p510"), self.c.status("razer", B)), ("foreign", "foreign", "foreign", "unknown"))
        self.assertEqual(self.c.status("razer", A), "asking")

    # ---- what the review of the diff found
    def test_a_late_sign_of_life_does_not_revive_a_card(self):
        with mock.patch.object(self.c.cond, "wait", side_effect=lambda t=None: (self.c.cond.release(), time.sleep(0.4), self.c.cond.acquire())):
            self.ask()
            self.now += 7
            self.assertEqual((self.c.status("razer", A), self.c.answer(self.key, True), self.ran), ("withdrawn", False, []))

    def test_a_lost_record_stops_a_waiting_card(self):
        self.ask()
        with mock.patch.object(self.c, "ids", self.dir):                   # (a folder: it can't be written)
            self.assertEqual(self.order(cid=B), "failed")
        self.assertFalse(self.c.answer(self.key, True))
        self.assertEqual((self.c.status("razer", A), self.ran), ("failed", []))

    def test_stop_here_before_the_card_is_drawn(self):
        asked, go = threading.Event(), threading.Event()
        self.c.held = lambda: (asked.set(), go.wait(5), None)[2]
        self.assertEqual(self.order("suspend", policy="ask"), "asking")
        self.assertTrue(asked.is_set())
        self.c.dismiss()
        go.set()
        time.sleep(0.1)
        self.assertEqual(self.c.status("razer", A), "refused")
        self.assertNotEqual(self.shown[0]["gone"], A)

    def test_a_waiting_card_outlives_a_flood(self):
        self.ask()
        for i in range(vc.KEEP + 5):
            self.assertEqual(self.order(cid=f"{i:032x}", name="p510"), "busy")
        self.assertEqual((self.c.status("razer", A), self.c.card()["ask"], len(self.disk())), ("asking", self.key, vc.KEEP))
        self.assertTrue(self.c.answer(self.key, True))
        self.until(lambda: [e["state"] for e in self.disk() if e["id"] == A] == ["sleeping"])

    def test_the_list_of_ids_missing_or_damaged(self):
        self.assertEqual((self.order(), self.order("pause", B)), ("done", "done"))
        good = (self.dir / "visit_command_ids").read_text()
        for text in (None, "", A + "\n", good + "abc", good.replace(B, B[:-1])):
            with self.subTest(text=text):
                (self.dir / "visit_command_ids").write_text(text or "")
                if text is None:
                    (self.dir / "visit_command_ids").unlink()
                c = self.new()
                self.assertEqual((c.broken, self.order(c=c, cid="c" * 32)), (True, "failed"))
        (self.dir / "visit_command_ids").write_text(good)
        self.assertFalse(self.new().broken)

    def test_the_record_is_read_again_when_this_nixi_takes_over(self):
        second = self.new()
        self.assertEqual(self.order(), "done")                             # the first one still answers
        second.start()
        self.assertEqual((self.order(c=second), len(self.ran), len(self.disk())), ("done", 1, 1))

    # ---- a new start
    def test_after_a_restart(self):
        now = round(time.time())
        def e(i, cmd, state, ago=5):
            return {"id": f"{i:032x}", "from": "razer", "cmd": cmd, "state": state, "at": now - ago}
        (self.dir / "visit_commands.json").write_text(json.dumps([e(0, "restart-nixi", "authorised"), e(1, "restart-nixi", "authorised", 500), e(2, "suspend", "authorised"),
                                                                  e(3, "restart-nixi", "asking"), e(4, "lock", "done")]))
        (self.dir / "visit_command_ids").write_text("".join(f"{i:032x}\n" for i in range(5)))
        c = self.new()
        self.assertEqual([c.status("razer", f"{i:032x}") for i in range(5)], ["done", "unknown", "unknown", "withdrawn", "done"])
        self.assertEqual(self.disk()[0]["state"], "authorised")            # importing writes nothing
        c.start()
        self.assertEqual(self.disk()[0]["state"], "done")
        self.assertFalse(c.answer(f"{3:032x}", True))
        self.assertEqual(self.ran, [])

    def test_the_list_for_settings(self):
        for i in range(25):
            self.order("pause", f"{i:032x}")
        self.on.clear()
        self.order(cid=A)
        got = self.c.recent()
        self.assertEqual((len(got), got[0]["state"], got[1]["state"], set(got[0])), (20, "no", "done", {"from", "cmd", "state", "at"}))


class DoingTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(vc.time, "sleep")
        p.start()
        self.addCleanup(p.stop)
        self.argv = []

    def run_as(self, *answers):
        left = list(answers)

        def run(argv):
            self.argv.append(argv)
            return left.pop(0) if len(left) > 1 else left[0]
        return run

    def test_lock_is_seen(self):
        seen = [None, False, True]
        self.assertTrue(vc.lock(self.run_as((0, "")), lambda: seen.pop(0)))
        for never in (False, None):
            self.assertFalse(vc.lock(self.run_as((0, "")), lambda n=never: n, wait=0.01))
        self.assertEqual(self.argv[0], ["loginctl", "lock-session"])

    def test_pause_is_seen(self):
        none = (1, "No players found\n")
        self.assertTrue(vc.pause(self.run_as((0, ""), (0, "Playing\nPaused\n"), (0, "Paused\nPaused\n"))))
        self.assertTrue(vc.pause(self.run_as(none)))
        self.assertFalse(vc.pause(self.run_as((0, ""), (0, "Playing\n"))))
        self.assertFalse(vc.pause(self.run_as((127, ""))))                     # no playerctl, or no session bus: not "nothing plays"
        self.assertFalse(vc.pause(self.run_as((0, ""), (1, "bus gone"))))

    def test_suspend(self):
        self.assertEqual((vc.suspend(self.run_as((0, ""))), vc.suspend(self.run_as((1, "")))), (True, False))


class DeskTest(unittest.TestCase):
    """What the door passes on reaches the commands, checked again on this side."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.calls = []

        class Fake:
            order = lambda _s, *a: self.calls.append(a) or "asking"
            status = lambda _s, *a: self.calls.append(a) or "foreign"
            start = lambda _s: None
        self.shown = []
        self.desk = visits.Desk(tmp.name, lambda n: True, lambda: {"character": "skull"}, lambda: None, self.shown.append, Fake())
        self.desk.start()
        self.addCleanup(self.desk.stop)
        end = time.monotonic() + 3
        while not self.desk.sock and time.monotonic() < end:
            time.sleep(0.01)

    def tell(self, **line):
        return visit_serve.tell_desk(self.desk.path, os.getuid(), {"from": "razer", "id": A, **line}, wire.clean_command_reply)

    def test_both_requests(self):
        got = self.tell(cmd="lock", look={}, policy="allow")
        self.assertEqual((got["state"], got["look"]["character"], self.tell(cancel=True)), ("asking", "skull", {"state": "foreign"}))
        self.assertEqual((self.calls[0][:3], self.calls[0][4], self.calls[1]), (("razer", "lock", A), "allow", ("razer", A, True)))

    def test_what_the_door_should_have_stopped(self):
        for bad in ({"cmd": "suspend", "look": {}, "policy": "allow"}, {"cmd": "rm", "look": {}, "policy": "allow"}, {"cmd": "lock", "look": {}}, {"cmd": "lock", "look": {}, "policy": "ask", "x": 1}, {"cancel": 1}, {}):
            with self.subTest(bad):
                self.assertEqual(self.tell(**bad), {"state": "slow"})
        self.desk.commands = None
        self.assertEqual((self.tell(cmd="lock", look={}, policy="allow"), self.calls), ({"state": "slow"}, []))

    def test_what_was_done_is_shown_each_time(self):
        for _ in range(2):
            self.desk.did("razer", "lock", {})
        self.assertEqual([ev["q"] for ev in self.shown], ["cmd_lock"] * 2)


if __name__ == "__main__":
    unittest.main()
