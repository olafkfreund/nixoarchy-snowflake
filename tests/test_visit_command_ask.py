"""Asking another machine for one of the four commands (#298), the whole way, and the server's own routes for them. Nothing real is ever run."""
import json
import os
import queue
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "app"))
import visit_commands as vc  # noqa: E402
import visit_serve  # noqa: E402
import visit_wire as wire  # noqa: E402
import visits  # noqa: E402

A, B = "a" * 32, "b" * 32


class AskingTest(unittest.TestCase):
    """The whole way: razer's Asker, a real door, p620's desk and its commands. What runs only counts."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp, self.ran, self.cards, self.events, self.posts = Path(tmp.name), [], [], queue.Queue(), []
        self.on, self.hold, self.ok, self.gate = True, None, True, threading.Event()
        self.gate.set()
        self.enterContext(mock.patch.object(vc.os, "fsync"))              # (a busy disk must not decide what comes first)
        for m, k, v in ((vc, "GOING", 0.3), (visits, "EVERY", 0.1), (visit_serve, "EVERY", 0), (visit_serve, "STATUS_EVERY", 0)):
            self.enterContext(mock.patch.object(m, k, v))
        (self.tmp / "key").write_text("the-command-key-of-this-pair")
        self.desk = visits.Desk(self.tmp, lambda n: self.on, lambda: {"character": "moth", "voice": "guy"}, lambda: self.hold, lambda ev: None)
        self.commands = self.desk.commands = self.new()
        self.desk.start()
        self.addCleanup(lambda: self.desk.stop())
        end = time.monotonic() + 3
        while not self.desk.sock and time.monotonic() < end:
            time.sleep(0.01)
        self.door = visit_serve.Door(("127.0.0.1", 0), {"127.0.0.1": ("razer", b"the-visit-key-of-this-pair")}, self.tmp / "nixi.sock", os.getuid(),
                                     {"razer": (b"the-command-key-of-this-pair", {"lock": "allow", "pause": "ask", "restart-nixi": "ask", "suspend": "ask"})})
        t = threading.Thread(target=self.door.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        t.start()
        self.addCleanup(lambda: (self.door.shutdown(), self.door.server_close(), t.join(3)))
        self.peer = {"name": "p620", "address": "127.0.0.1", "port": 1, "visit_port": self.door.server_port, "command_key_file": str(self.tmp / "key")}
        self.asker = visits.Asker(lambda: {"character": "robot"}, self.events.put, self.tmp / "seen.json")
        self.addCleanup(self.asker.end)
        real, self.drop = visits._post, 0

        def post(peer, key_file, path, body, clean):
            self.posts.append((path, body))
            got = real(peer, key_file, path, body, clean)
            if self.drop:
                self.drop -= 1
                return "slow", None                                         # it arrived; the answer did not
            return got
        self.enterContext(mock.patch.object(visits, "_post", post))

    def new(self):
        def do(cmd):
            return lambda: (self.ran.append(cmd), self.gate.wait(5), self.ok)[2]
        return vc.Commands(self.tmp, lambda n: self.on, lambda: self.hold, lambda ev: "ask" in ev and self.cards.append(ev["ask"]), {k: do(k) for k in wire.COMMANDS})

    def go(self, cmd, vid="v1"):
        self.asker.command(vid, self.peer, cmd)

    def next(self, secs=5):
        ev = self.events.get(timeout=secs)
        return ev.get("more", False), ev["case"], [line["text"] for line in ev["lines"]]

    def click(self, yes=True):
        end = time.monotonic() + 3
        while not self.cards and time.monotonic() < end:
            time.sleep(0.01)
        self.assertTrue(self.commands.answer(self.cards.pop(), yes))

    def sent(self):
        return sum(p == "/v1/command" for p, _b in self.posts)

    def silent(self, secs=0.4):
        with self.assertRaises(queue.Empty):
            self.fail(self.events.get(timeout=secs))

    def test_allowed(self):
        self.go("lock")
        ev = self.events.get(timeout=5)
        self.assertEqual((ev["id"], ev["machine"], ev["name"], ev["q"], ev["case"], ev["more"], ev["look"]["character"], "voice" in ev["look"]), ("v1", "p620", "P620", "lock", "answer", False, "moth", False))
        self.assertEqual((ev["lines"], self.asker.guest("v1")["voice"]), ([{"who": "guest", "text": "I'll lock the screen."}, {"who": "guest", "text": "The screen is locked."}], "guy"))
        self.asker.end("v1")                                                # over: there is nothing to call off
        self.silent()
        self.assertEqual((self.ran, [p for p, _b in self.posts]), (["lock"], ["/v1/command"]))

    def test_a_click_first(self):
        self.go("pause")
        self.assertEqual(self.next(), (True, "answer", ["Somebody has to click Allow here first."]))
        self.silent()                                                       # said once, however long it takes
        self.gate.clear()
        self.click()
        self.assertEqual(self.next(), (True, "answer", ["I'll pause what is playing."]))
        self.gate.set()
        self.assertEqual(self.next(), (False, "answer", ["Nothing is playing now."]))
        self.assertEqual((self.ran, self.sent()), (["pause"], 1))

    def test_no_nobody_and_failed(self):
        self.go("pause")
        self.next()
        self.click(False)
        self.assertEqual(self.next(), (False, "answer", ["The answer here was no."]))
        self.hold = "locked"
        self.go("pause", "v2")
        self.assertEqual(self.next(), (False, "answer", ["Nobody can click here right now, so I left it."]))
        self.ok = False
        self.go("lock", "v3")
        self.assertEqual(self.next(), (False, "answer", ["I'll lock the screen.", "I can't see that the screen is locked."]))
        self.on = False
        self.go("lock", "v4")
        self.assertEqual(self.next(), (False, "no", ["P620 isn't taking visits from this machine."]))

    def test_sleep_is_only_announced(self):
        self.go("suspend")
        self.next()
        self.click()
        self.assertEqual(self.next(), (False, "answer", ["I'm going to sleep now."]))
        end = time.monotonic() + 4
        while not self.ran and time.monotonic() < end:
            time.sleep(0.01)
        self.assertEqual(self.ran, ["suspend"])

    def test_a_restart_comes_back(self):
        self.go("restart-nixi")
        self.next()
        self.gate.clear()
        self.click()
        self.assertEqual(self.next(), (True, "answer", ["I'll restart now."]))
        self.desk.commands = None                                           # nobody answers for a while ...
        self.silent(1.5)
        self.desk.commands = self.new()                                     # ... then the new Nixi reads its record
        self.assertEqual(self.next(), (False, "answer", ["I'm back."]))
        self.assertEqual((self.ran, self.sent()), (["restart-nixi"], 1))
        self.gate.set()

    def test_a_lost_answer_is_never_sent_again(self):
        self.drop = 1
        self.go("lock")
        self.assertEqual(self.next(), (False, "answer", ["I'll lock the screen.", "The screen is locked."]))
        self.drop = 2                                                       # (its disk is busy: two silent rounds are not the end)
        self.go("pause", "v3")
        self.assertEqual(self.next(8), (True, "answer", ["Somebody has to click Allow here first."]))
        self.click(False)
        self.next()
        self.drop = 99
        self.go("lock", "v2")
        self.assertEqual(self.next(10), (False, "unknown", ["I don't know whether P620 did it."]))
        self.assertEqual((self.ran, self.sent()), (["lock", "lock"], 3))

    def test_stop_calls_it_off(self):
        for i, stop in enumerate((lambda: self.asker.end(), lambda: self.asker.end("v1"), lambda: self.asker.start("v9", {**self.peer, "visit_key_file": "/nowhere"}, "load"))):
            with self.subTest(i):
                self.asker.ended = []
                self.go("suspend")
                self.assertTrue(self.next()[0])
                stop()
                end = time.monotonic() + 2
                while self.commands.recent()[0]["state"] != "withdrawn" and time.monotonic() < end:
                    time.sleep(0.01)
                self.assertEqual((self.commands.recent()[0]["state"], self.commands.answer(self.cards.pop(), True), self.ran), ("withdrawn", False, []))
        self.assertGreaterEqual(sum(bool(b.get("cancel")) for _p, b in self.posts), 3)

    def test_stop_before_anything_is_sent(self):
        look, go = self.asker.look, threading.Event()
        self.asker.look = lambda: (go.wait(5), look())[1]
        self.go("lock")
        self.asker.end("v1")
        go.set()
        self.silent(0.5)
        self.assertEqual((self.sent(), self.ran), (0, []))

    def test_stop_does_not_wait_for_an_answer_on_its_way(self):
        self.go("suspend")
        self.next()
        self.cards.clear()
        go, real = threading.Event(), visits._post
        self.enterContext(mock.patch.object(visits, "_post", lambda *a: (a[3].get("cancel") or go.wait(5), real(*a))[1]))
        time.sleep(0.3)                                                      # (its status request hangs now)
        self.asker.end()
        end = time.monotonic() + 2
        while self.commands.recent()[0]["state"] != "withdrawn" and time.monotonic() < end:
            time.sleep(0.01)
        self.assertEqual(self.commands.recent()[0]["state"], "withdrawn")
        go.set()

    def test_the_desk_reads_the_record_before_it_answers(self):
        with mock.patch.object(self.commands, "start") as start:
            self.desk.stop()
            d = visits.Desk(self.tmp, lambda n: True, dict, lambda: None, lambda ev: None, self.commands)
            d.start()
            self.addCleanup(d.stop)
            end = time.monotonic() + 3
            while not start.called and time.monotonic() < end:
                time.sleep(0.01)
        start.assert_called_once_with()

    def test_stop_before_the_first_answer(self):
        self.go("pause")
        end = time.monotonic() + 3
        while not self.posts and time.monotonic() < end:                    # (on its way: the stop can even get there first)
            time.sleep(0.001)
        self.asker.end()
        end = time.monotonic() + 3
        while not (self.commands.items and self.commands.recent()[0]["state"] == "withdrawn") and time.monotonic() < end:
            time.sleep(0.01)
        self.assertEqual(self.commands.recent()[0]["state"], "withdrawn")
        self.silent(0.2)

    def test_what_can_go_wrong_before(self):
        self.desk.stop()
        self.go("lock")
        self.assertEqual(self.next(), (False, "away", ["P620 is on, but its Nixi isn't running."]))
        (self.tmp / "key").write_text("another-key-altogether")
        self.go("lock", "v2")
        self.assertEqual(self.next(), (False, "key", ["P620 doesn't let this machine do that."]))
        with mock.patch.object(visits.http.client.HTTPConnection, "connect", side_effect=TimeoutError):
            self.go("lock", "v3")
            self.assertRegex(self.next()[2][0], r"^I can't reach P620\. It last answered at \d\d:\d\d\.$")
        self.assertEqual(self.ran, [])

    def test_every_state_has_a_sentence(self):
        import lang
        self.addCleanup(setattr, lang, "active", lang.active)
        for code in lang.LANGS:
            lang.active = code
            for cmd in wire.COMMANDS:
                for state in (*wire.COMMAND_STATES, "key", "gone"):
                    if state in ("foreign", "slow") or (state, cmd) == ("done", "suspend") or state == "sleeping" and cmd != "suspend" or (state, cmd) == ("running", "suspend"):
                        continue                                            # (never told)
                    for guest in (True, False):
                        ev = visits.commanded({"id": "v", "machine": "p620", "cmd": cmd, "state": state, "said": None, "guest": guest, "more": False, "look": {"character": "moth"}})
                        with self.subTest(code=code, cmd=cmd, state=state):
                            self.assertTrue(ev["lines"])
                            for line in ev["lines"]:
                                self.assertRegex(line["text"], r"^[^{}]+[.]$")
                                self.assertNotIn("visit.", line["text"])


class ServerCommandTest(_ServerEnv):
    """A card open on the real server: its routes, its settings and its switches. The programs are only written down."""

    def setUp(self):
        s = self.server
        s.COMMANDS.__init__(Path(tempfile.mkdtemp(dir=self.tmp)), s.VISIT_DESK.allowed, lambda: None, s.visit_command_show, s.COMMANDS.do)
        self.log = Path(self.tmp, "log")
        self.log.write_text("")
        self.enterContext(mock.patch.dict(os.environ, NIXI_COMMAND_LOG=str(self.log)))
        self.enterContext(mock.patch.object(vc, "GOING", 0.1))
        self.enterContext(mock.patch.dict(s.CFG, visits_on=True, visits_off=[]))
        self.enterContext(mock.patch.dict(s.CLICK, claimed=False, spoiled=False))
        self.enterContext(mock.patch.object(s.quick, "cfg", s.CFG))
        self.http = s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler)
        threading.Thread(target=self.http.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.q = s.BUS.sub()
        self.addCleanup(s.BUS.unsub, self.q)

    def post(self, path, body, token=None, click=None):
        h = {"Content-Type": "application/json", "X-Nixi-Token": token or self.server.TOKEN, **({"X-Nixi-Click": click} if click else {})}
        try:
            with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{self.http.server_port}{path}", json.dumps(body).encode(), h), timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            e.read()
            return e.code, None

    def event(self, t):
        end = time.monotonic() + 3
        while time.monotonic() < end:
            try:
                ev = self.q.get(timeout=0.2)
            except queue.Empty:
                continue
            if ev["t"] == t:
                return ev
        self.fail(f"no {t}")

    def ran(self):
        return [json.loads(x) for x in self.log.read_text().splitlines()]

    def test_only_a_real_click(self):
        s = self.server
        self.assertEqual(s.COMMANDS.order("razer", "suspend", A, {}, "ask"), "asking")
        card = self.event("visit_ask")
        self.assertNotEqual(card["id"], A)
        self.assertEqual(card, {"t": "visit_ask", "id": card["id"], "cmd": "suspend", "name": "Razer", "q": "Razer asks: put this computer to sleep?",
                                                   "note": "Razer can't wake it again. You do that here.", "hint": "Click Allow or Deny within a minute"})
        with s.ST.lock:
            self.assertTrue(s.visit_card(s.COMMANDS.card())["note"].endswith("I'm in the middle of something."))
        self.assertNotIn("/api/visit/allow", s.TOOL_PATHS)
        key = self.post("/api/click-key", {})[1]["key"]
        yes = {"id": card["id"], "answer": "allow"}
        self.assertEqual([self.post("/api/visit/allow", yes)[0], self.post("/api/visit/allow", yes, click="x" * len(key))[0], self.post("/api/visit/allow", yes, token=s.TOOL_TOKEN, click=key)[0],
                          self.post("/api/visit/allow", {"id": A, "answer": "yes"}, click=key)[0], self.post("/api/visit/allow", [], click=key)[0]], [403, 403, 403, 400, 400])
        self.assertEqual((s.COMMANDS.status("razer", A), self.ran()), ("asking", []))
        self.assertEqual(self.post("/api/visit/allow", yes, click=key), (200, {"ok": True}))
        self.assertEqual(self.post("/api/visit/allow", yes, click=key), (200, {"ok": False, "gone": True}))
        self.assertEqual(self.event("visit_ask_gone")["id"], card["id"])
        end = time.monotonic() + 5
        while s.COMMANDS.recent()[0]["state"] != "sleeping" and time.monotonic() < end:
            time.sleep(0.02)
        self.assertEqual((self.ran(), s.state_info()["visit_commands"][0]["state"]), ([["systemctl", "suspend"]], "sleeping"))

    def test_question_uses_the_same_click_gate(self):
        s = self.server
        runs = []
        why = s.visit_why.Why(lambda _: True, lambda: None, s.visit_command_show,
                              lambda language, readings, started: runs.append(readings) or "answer", commands=s.COMMANDS, available=lambda: True)
        self.addCleanup(why.dismiss)
        with mock.patch.object(s, "WHY", why), mock.patch.object(s.visit_why, "facts", return_value={"fans": [4210]}):
            why.order("razer", "fan", A, "en", {})
            card = self.event("visit_ask")
            self.assertEqual(card["rows"], ["4210 RPM"])
            self.assertIn("Claude", card["hint"])
            self.assertIn("Razer", card["hint"])
            yes = {"id": card["id"], "answer": "allow"}
            key = self.post("/api/click-key", {})[1]["key"]
            for headers in ({}, {"click": "bad"}, {"click": key, "token": s.TOOL_TOKEN}):
                self.assertEqual(self.post("/api/visit/allow", yes, **headers)[0], 403)
            self.assertFalse(self.post("/api/visit/allow", {**yes, "id": A}, click=key)[1]["ok"])
            self.assertEqual(runs, [])
            self.assertTrue(self.post("/api/visit/allow", yes, click=key)[1]["ok"])
            self.assertFalse(self.post("/api/visit/allow", yes, click=key)[1]["ok"])
            self.assertEqual(runs, [{"fans": [4210]}])

    def test_no_and_stop_need_no_key(self):
        s = self.server
        s.COMMANDS.order("razer", "lock", A, {}, "ask")
        card = self.event("visit_ask")
        self.assertEqual(self.post("/api/visit/allow", {"id": card["id"], "answer": "deny"}), (200, {"ok": True}))
        s.COMMANDS.order("razer", "lock", B, {}, "ask")
        self.event("visit_ask")
        s.STOP_HOOKS[0]()
        self.assertEqual(([e["state"] for e in s.COMMANDS.recent()], self.ran()), (["refused", "refused"], []))

    def test_the_four_programs(self):
        s = self.server
        with mock.patch.object(s.Desk, "locked", return_value=True):
            for i, (cmd, want) in enumerate({"lock": [["loginctl", "lock-session"]], "pause": [["playerctl", "-a", "pause"], ["playerctl", "-a", "status"]],
                                             "suspend": [["systemctl", "suspend"]], "restart-nixi": [["nixi-companion", "restart"]]}.items()):
                with self.subTest(cmd):
                    self.log.write_text("")
                    self.assertTrue(s.COMMANDS.do[cmd]())
                    self.assertEqual(self.ran(), want)
            s.VISIT_DESK.kept = []
            self.enterContext(mock.patch.object(s, "held_reason", side_effect=lambda: "locked" if s.Desk.locked() else None))
            self.enterContext(mock.patch.object(s.Wake, "asleep", False))
            self.assertEqual(s.COMMANDS.order("razer", "lock", A, {"character": "skull"}, "allow"), "done")
            end = time.monotonic() + 3
            while not s.VISIT_DESK.kept and time.monotonic() < end:
                time.sleep(0.01)
            self.assertEqual([k["q"] for k in s.VISIT_DESK.kept], ["cmd_lock"])            # nothing behind the lock screen; said once it is open
        self.assertEqual(s.COMMANDS.order("razer", "pause", B, {"character": "skull"}, "allow"), "done")
        self.assertEqual(self.event("visited")["line"], "Razer paused what was playing.")

    def test_switched_off(self):
        s = self.server
        for i, change in enumerate(({"visits_on": False}, {"visits_off": ["razer"]})):
            with self.subTest(change), mock.patch.dict(s.CFG, change):
                self.assertEqual(s.COMMANDS.order("razer", "lock", f"{i:032x}", {}, "allow"), "no")
        self.assertEqual(self.ran(), [])

    def test_only_the_owners_words_start_one(self):
        s = self.server
        peer = {"name": "p620", "address": "100.64.0.1", "port": 1, "visit_port": 1, "command_key_file": "/nowhere"}
        said = {"text": "lock p620", "request_id": "12345678-1234-4123-8123-123456789abc:1"}
        with mock.patch.object(s, "PEERS", [peer]), mock.patch.object(s.VISITS, "command") as go, mock.patch.object(s.quick, "cfg", {**s.CFG, "projects": {}}):
            with mock.patch.dict(s.CFG, visits_on=False):
                self.assertNotIn("visit", self.post("/api/quick", said)[1])
            self.assertEqual(self.post("/api/quick", said, token=s.TOOL_TOKEN)[0], 403)
            s.quick.handle("lock p620")                                     # what a phone message and the media keys go through
            go.assert_not_called()
            got = self.post("/api/quick", said)[1]["visit"]
            self.assertEqual((got["machine"], got["q"], got["call"]), ("p620", "lock", "P620?"))
            go.assert_called_once_with("12345678-1234-4123-8123-123456789abc:1", peer, "lock")

    def test_a_program_that_is_missing_or_hangs(self):
        s = self.server
        with mock.patch.dict(os.environ), mock.patch.object(s.subprocess, "run", side_effect=[FileNotFoundError, s.subprocess.TimeoutExpired("x", 10)]) as run:
            del os.environ["NIXI_COMMAND_LOG"]
            self.assertEqual((s._command_run(["a"]), s._command_run(["a"])), ((127, ""), (127, "")))
        self.assertNotIn("shell", run.call_args.kwargs)

    def test_a_server_started_by_hand_is_not_restarted(self):
        s = self.server
        with mock.patch.dict(os.environ), mock.patch.object(s, "_launch_restart") as go:
            del os.environ["NIXI_COMMAND_LOG"]
            self.assertFalse(s.visit_restart())
        go.assert_not_called()


if __name__ == "__main__":
    unittest.main()
