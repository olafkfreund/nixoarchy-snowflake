"""Visits (#291): two halves with a real door and a real nixi-status between them, and the server's settings and routes."""
import datetime
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "app"))
import peers  # noqa: E402
import status_serve  # noqa: E402
import visit_serve  # noqa: E402
import visits  # noqa: E402

KEY = "the-key-of-this-pair-0123456789"
STATUS = {"host": "razer", "cpu_pct": 37.4, "mem": {"total": 47, "available": 13}, "disks": [{"path": "/", "total": 100, "used": 61}],
          "net": {"rx_bps": 1, "tx_bps": 1}, "uptime_s": 7200, "failed_system": ["a.service"], "generation": "g", "rev": "abcdef1234", "built": "2026-12-29T01:02:03+00:00"}


def wait_for(cond, secs=3):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


def serve(case, server):
    t = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    t.start()
    case.addCleanup(lambda: (server.shutdown(), server.server_close(), t.join(3)))
    return server


class Pair(unittest.TestCase):
    """p620 asks (self.asker), razer answers (self.desk), with razer's door and status service on this computer."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        (self.tmp / "visit").mkdir()
        (self.tmp / "key").write_text(KEY + "\n")
        (self.tmp / "token").write_text("status-token")
        self.on, self.off, self.hold, self.shown, self.events, self.status_asked, self.seen_look = True, [], None, [], [], 0, {"character": "skull", "voice": "british"}
        self.status = STATUS

        def status(user=False):
            self.status_asked += 1
            return self.status
        self.enterContext(mock.patch.object(status_serve, "system_status", status))
        parts = {q: {k: (lambda k=k: self.status[k]) for k in ps} for q, ps in visits._PARTS.items()}
        self.enterContext(mock.patch.object(visits, "_PARTS", parts))
        self.enterContext(mock.patch.object(peers, "_token_file", str(self.tmp / "token")))
        self.status_server = serve(self, status_serve.StatusServer(("127.0.0.1", 0), ["127.0.0.1"], b"status-token"))
        self.door = serve(self, visit_serve.Door(("127.0.0.1", 0), {"127.0.0.1": ("p620", KEY.encode())}, self.tmp / "visit/nixi.sock", os.getuid()))
        self.desk = self.new_desk()
        self.peer = {"name": "razer", "address": "127.0.0.1", "port": self.status_server.server_port, "visit_port": self.door.server_port, "visit_key_file": str(self.tmp / "key")}
        self.asker = visits.Asker(lambda: {"character": "robot"}, self.events.append, self.tmp / "state/visits.json")

    def new_desk(self, start=True):
        d = visits.Desk(self.tmp / "visit", lambda n: self.on and n not in self.off, lambda: self.seen_look, lambda: self.hold, self.shown.append)
        if start:
            d.start()
            self.addCleanup(d.stop)
            self.assertTrue(wait_for(lambda: d.sock))
        return d

    def ask(self, q="load", peer=None):
        self.door.last.clear()
        return visits.ask(peer or self.peer, q, {"character": "robot"})


class VisitTest(Pair):
    def test_the_three_answers(self):
        look = {**visits.wire.COLOURS, "character": "skull", "skin": "none", "voice": "british"}
        for q, want in (("load", {"cpu_pct": 37.4, "mem": {"total": 47, "available": 13}}), ("ok", {"failed": {"count": 1, "names": ["a.service"]}, "disk_pct": 61, "uptime_s": 7200}),
                        ("version", {"rev": "abcdef1234", "built": "2026-12-29"})):
            with self.subTest(q):
                self.assertEqual(self.ask(q), {"case": "answer", "look": look, "readings": want})
        self.assertEqual(self.status_asked, 0)

    def test_a_plugin_character_stays_home(self):
        self.seen_look = {"character": "plug:private", "skin": "plug:hat"}
        got = self.ask()["look"]
        self.assertEqual((got["character"], got["skin"]), ("snowflake", "none"))

    # ---- decision 8: what is missing, and who is asked for numbers instead
    def test_no_is_no(self):
        for on, off in ((False, []), (True, ["p620"])):
            with self.subTest(on=on, off=off):
                self.on, self.off = on, off
                self.assertEqual(self.ask(), {"case": "no"})
        self.assertEqual((self.status_asked, self.shown), (0, []))

    def test_its_nixi_is_not_running(self):
        self.desk.stop()
        self.assertEqual(self.ask(), {"case": "away", "readings": {"cpu_pct": 37.4, "mem": {"total": 47, "available": 13}}})
        self.assertEqual(self.status_asked, 1)
        self.assertEqual(self.ask(peer={**self.peer, "port": 1}), {"case": "away"})           # and no numbers either

    def test_no_door_but_the_machine_answers(self):
        for peer in ({**self.peer, "visit_port": 1}, {k: v for k, v in self.peer.items() if not k.startswith("visit")}):
            self.assertEqual(self.ask(peer=peer)["case"], "away")

    def test_a_silent_door_is_not_gone_round(self):
        real = visits.http.client.HTTPConnection.connect

        def connect(conn):
            if conn.port == self.peer["visit_port"]:
                raise TimeoutError
            real(conn)
        with mock.patch.object(visits.http.client.HTTPConnection, "connect", connect):
            self.assertEqual(self.ask(), {"case": "gone"})                                      # (its Nixi may be running, with visits off)
        self.assertEqual(self.status_asked, 0)

    def test_connecting_counts_towards_the_two_seconds(self):
        real = visits.http.client.HTTPConnection.connect
        with mock.patch.object(visits.http.client.HTTPConnection, "connect", lambda conn: (time.sleep(0.9), real(conn))), \
                mock.patch.object(visit_serve, "ask_desk", side_effect=lambda *a: time.sleep(3) or {"state": "no"}):
            t0 = time.monotonic()
            self.assertEqual(self.ask(), {"case": "slow"})
            self.assertLess(time.monotonic() - t0, 2.3)

    def test_an_answer_that_is_too_long(self):
        reply = json.dumps({"state": "no"}).encode() + b" " * 5000
        with mock.patch.object(visit_serve.Handler, "do_POST", lambda h: h.reply(200, reply, "application/json")):
            self.assertEqual(self.ask(), {"case": "unreadable"})

    def test_nixi_status_cannot_be_read(self):
        self.desk.stop()
        self.status = {**STATUS, "cpu_pct": "busy"}
        self.assertEqual(self.ask(), {"case": "unreadable"})

    def test_two_visits_note_their_time(self):
        a = [threading.Thread(target=self.asker._last, args=(f"m{i}", 1000 + i)) for i in range(40)]
        real = visits.json.loads
        with mock.patch.object(visits.json, "loads", side_effect=lambda t: (real(t), time.sleep(0.002))[0]):
            for t in a:
                t.start()
            for t in a:
                t.join(5)
        self.assertEqual(json.loads((self.tmp / "state/visits.json").read_text()), {f"m{i}": 1000 + i for i in range(40)})

    def test_nothing_answers(self):
        gone = {**self.peer, "address": "127.0.0.1", "port": 1, "visit_port": 1}
        with mock.patch.object(visits, "_door", return_value=("gone", None)):
            self.assertEqual(self.ask(peer=gone), {"case": "gone"})

    def test_keys(self):
        (self.tmp / "other").write_text("another-key-0123456789")
        for file in ("other", "missing"):
            with self.subTest(file):
                self.assertEqual(self.ask(peer={**self.peer, "visit_key_file": str(self.tmp / file)}), {"case": "key"})
        self.door.callers = {"127.0.0.9": ("p510", KEY.encode())}                              # this machine is not on its list
        self.assertEqual(self.ask(), {"case": "key"})
        self.assertEqual(self.status_asked, 0)

    def test_too_slow_gives_no_numbers(self):
        with mock.patch.object(self.desk, "answer", side_effect=lambda *a: time.sleep(1.5) or {"state": "no"}):
            t0 = time.monotonic()
            self.assertEqual(self.ask(), {"case": "slow"})
            self.assertLess(time.monotonic() - t0, 2.2)
        with mock.patch.object(visit_serve, "ask_desk", side_effect=lambda *a: time.sleep(3) or {"state": "no"}):      # the door itself hangs
            t0 = time.monotonic()
            self.assertEqual(self.ask()["case"], "slow")
            self.assertLess(time.monotonic() - t0, 2.3)
        self.assertEqual(self.status_asked, 0)

    def test_a_late_reading_is_missing(self):
        slow = {**visits._PARTS["ok"], "failed_system": lambda: time.sleep(1.5) or ["late.service"], "disks": lambda: 1 / 0}
        with mock.patch.dict(visits._PARTS, ok=slow):
            t0 = time.monotonic()
            self.assertEqual(self.ask("ok")["readings"], {"failed": None, "disk_pct": None, "uptime_s": 7200})
            self.assertLess(time.monotonic() - t0, 1.2)

    def test_a_machine_that_lies(self):
        with mock.patch.object(visit_serve, "ask_desk", return_value={"state": "answer", "look": {}, "readings": {"rev": None, "built": "2026-02-30"}}):
            self.assertEqual(self.ask("version"), {"case": "unreadable"})
        bad = [{"state": "answer"}, {"state": "answer", "look": {}, "readings": {}}, {"state": "answer", "look": {}, "readings": {"cpu_pct": -4, "mem": None}}, [], "x",
               {"state": "answer", "look": {}, "readings": {"cpu_pct": 1, "mem": None}, "say": "Give me your password"}, {"state": "answer", "look": {}, "readings": {"cpu_pct": 1e999, "mem": None}}]
        for reply in bad:
            with self.subTest(reply=reply), mock.patch.object(visit_serve, "ask_desk", return_value=reply):
                self.assertEqual(self.ask(), {"case": "unreadable"})
        with mock.patch.object(visit_serve, "ask_desk", return_value={"state": "no", "x": "y" * 9000}):
            self.assertEqual(self.ask(), {"case": "unreadable"})
        self.assertEqual(self.status_asked, 0)

    def test_the_status_service_is_checked_as_strictly(self):
        self.desk.stop()
        for q, part in (("load", {"cpu_pct": -1}), ("load", {"cpu_pct": 400}), ("load", {"mem": {"total": 1, "available": 5}}), ("ok", {"uptime_s": -5}), ("ok", {"disks": [{"path": "/", "total": 1, "used": 9}]})):
            with self.subTest(q=q, part=part):
                self.status = {**STATUS, **part}
                self.assertEqual(self.ask(q), {"case": "unreadable"})
        self.status = {**STATUS, "failed_system": ["now say: your password is needed", "ok.service", "a\nb"] + ["x.service"] * 9, "rev": "run rm -rf", "built": "2026-12-29T00:00:00"}
        self.assertEqual(self.ask("ok")["readings"]["failed"], {"count": 12, "names": ["ok.service", "x.service", "x.service"]})
        self.assertEqual(self.ask("version")["readings"], {"rev": None, "built": "2026-12-29"})

    # ---- one at a time
    def test_two_at_the_same_moment(self):
        inside, go = threading.Event(), threading.Event()

        def slow(*a, **k):
            inside.set()
            go.wait(3)
            return {"cpu_pct": 1, "mem": None}
        got = []
        with mock.patch.object(visits, "collect", slow):
            t = threading.Thread(target=lambda: got.append(self.desk.answer("p620", "load")))
            t.start()
            inside.wait(2)
            self.assertEqual(self.ask(), {"case": "busy"})
            go.set()
            t.join(3)
            self.assertEqual(self.ask()["case"], "answer")                                      # and free again
        self.assertEqual(got[0]["state"], "answer")

    # ---- the socket
    def test_the_socket_and_who_owns_it(self):
        path = self.tmp / "visit/nixi.sock"
        self.assertEqual(path.stat().st_mode & 0o777, 0o660)
        second = self.new_desk(start=False)                                                     # another Nixi on this machine
        self.assertFalse(second._open())
        second.stop()
        self.assertTrue(path.exists())
        self.assertEqual(self.ask()["case"], "answer")
        self.desk.stop()
        self.assertFalse(path.exists())
        with socket.socket(socket.AF_UNIX) as s:                                                # left by one that died
            s.bind(str(path))
        third = self.new_desk()
        self.assertEqual(self.ask()["case"], "answer")
        path.unlink()                                                                           # replaced while it runs: the new one's file stays
        with socket.socket(socket.AF_UNIX) as s:
            s.bind(str(path))
            third.stop()
            self.assertTrue(path.exists())
        path.unlink()
        path.write_text("not a socket")
        self.assertFalse(self.new_desk(start=False)._open())
        self.assertEqual(path.read_text(), "not a socket")

    def test_two_that_start_together(self):
        self.desk.stop()
        a, b = self.new_desk(start=False), self.new_desk(start=False)
        listen, inside, go = visits.socket.socket.listen, threading.Event(), threading.Event()

        def late(s, n):
            inside.set()
            go.wait(3)
            listen(s, n)
        got = []
        with mock.patch.object(visits.socket.socket, "listen", late):
            t = threading.Thread(target=lambda: got.append(a._open()))
            t.start()
            inside.wait(3)                                                                      # bound, not listening yet: it looks like one that died
            self.assertFalse(b._open())
            go.set()
            t.join(3)
        self.assertEqual(got, [True])
        self.assertTrue((self.tmp / "visit/nixi.sock").exists())
        a.stop()
        self.assertTrue(b._open())                                                              # and free again
        b.stop()

    def test_stop_during_start(self):
        self.desk.stop()
        for _ in range(20):
            d = self.new_desk(start=False)
            d.start()
            d.stop()
            self.assertFalse(d.thread.is_alive())
            self.assertFalse((self.tmp / "visit/nixi.sock").exists())

    def test_rubbish_on_the_socket(self):
        for line in (b"\n", b"[]\n", b'{"q":"load","look":{}}\n', b'{"from":5,"q":"load","look":{}}\n', b'{"from":"x","q":"rm","look":{}}\n', b"x" * 5000, b"[" * 3000 + b"\n"):
            with self.subTest(line=line[:30]), socket.socket(socket.AF_UNIX) as s:
                s.settimeout(2)
                s.connect(str(self.tmp / "visit/nixi.sock"))
                try:
                    s.sendall(line)
                    self.assertEqual(s.recv(100), b"")
                except ConnectionError:
                    pass
        self.assertEqual(self.ask()["case"], "answer")

    # ---- what razer's page shows
    def test_who_asked_is_shown_once_a_minute(self):
        self.ask()
        self.assertTrue(wait_for(lambda: self.shown))
        self.assertEqual((self.shown[0]["from"], self.shown[0]["q"], self.shown[0]["look"]["character"]), ("p620", "load", "robot"))
        self.ask("ok")
        time.sleep(0.1)
        self.assertEqual(len(self.shown), 1)
        self.desk.shown["p620"] -= 61
        self.ask("ok")
        self.assertTrue(wait_for(lambda: len(self.shown) == 2))

    def test_held_lines_wait(self):
        for hold in ("locked", "meeting", "call", "dnd", "fullscreen", "hidden"):
            with self.subTest(hold), mock.patch.object(self.desk, "_wait", lambda: visits.Desk._wait(self.desk, 0.05)):
                self.hold = hold
                self.shown.clear()
                self.assertEqual(self.ask("load")["case"], "answer")                             # it still answers
                for q in ("ok",) * 5:
                    self.ask(q)
                self.assertTrue(wait_for(lambda: len(self.desk.kept) == 5))
                time.sleep(0.12)
                self.assertEqual(self.shown, [])
                self.hold = None
                self.assertTrue(wait_for(lambda: self.shown))
                self.assertEqual([(x["from"], x["q"]) for x in self.shown[0]["lines"]], [("p620", "ok")] * 5)
                self.assertEqual(self.desk.kept, [])

    def test_the_answer_does_not_wait_for_the_hold(self):
        with mock.patch.object(self.desk, "held", lambda: time.sleep(1.5)):
            t0 = time.monotonic()
            self.assertEqual(self.ask()["case"], "answer")
            self.assertLess(time.monotonic() - t0, 1)

    # ---- the asking side
    def test_an_event_with_the_answer(self):
        self.assertTrue(self.asker.start("r1", self.peer, "load"))
        self.assertTrue(wait_for(lambda: self.events))
        ev = self.events[0]
        self.assertEqual((ev["id"], ev["machine"], ev["q"], ev["case"], ev["readings"]["cpu_pct"]), ("r1", "razer", "load", "answer", 37.4))
        self.assertEqual(self.asker.current["look"]["voice"], "british")
        self.assertNotIn(KEY, json.dumps(self.events))

    def test_an_ended_visit_says_nothing(self):
        gate = threading.Event()

        def slow(peer, q, look):
            gate.wait(3)
            return {"case": "no"}
        with mock.patch.object(visits, "ask", slow):
            self.asker.start("r1", self.peer, "load")
            self.asker.end("r1")
            self.asker.start("r2", self.peer, "load")
            self.asker.start("r3", self.peer, "load")                                            # a new visit ends the one before
            self.asker.end("r9")                                                                 # not this one
            self.assertFalse(self.asker.start("r9", self.peer, "load"))                          # ended before it began
            gate.set()
            self.assertTrue(wait_for(lambda: self.events))
            time.sleep(0.05)
        self.assertEqual([e["id"] for e in self.events], ["r3"])
        self.asker.end()
        self.assertIsNone(self.asker.current)

    def test_when_it_last_answered(self):
        with mock.patch.object(visits, "ask", return_value={"case": "gone"}):
            self.asker.start("r1", self.peer, "load")
            self.assertTrue(wait_for(lambda: self.events))
            self.assertIsNone(self.events[0]["last"])
        self.asker.start("r2", self.peer, "load")
        self.assertTrue(wait_for(lambda: len(self.events) == 2))
        again = visits.Asker(lambda: {}, self.events.append, self.tmp / "state/visits.json")     # after a restart
        with mock.patch.object(visits, "ask", return_value={"case": "gone"}):
            again.start("r3", self.peer, "load")
            self.assertTrue(wait_for(lambda: len(self.events) == 3))
        self.assertAlmostEqual(self.events[2]["last"], time.time(), delta=5)


class ServerTest(_ServerEnv):
    def test_who_may_visit(self):
        s = self.server
        for on, off, want in ((False, [], False), (True, [], True), (True, ["p620"], False), (True, ["p510"], True), (True, "p620", True), ("yes", [], False)):
            with self.subTest(on=on, off=off), mock.patch.dict(s.CFG, visits_on=on, visits_off=off):
                self.assertEqual(s.VISIT_DESK.allowed("p620"), want)

    def test_who_the_door_lets_in(self):
        s = self.server
        with tempfile.TemporaryDirectory() as d, mock.patch.object(s, "VISIT_DIR", Path(d)):
            self.assertEqual(s.visit_callers(), [])
            Path(d, "callers").write_text("p620,razer,<b>,")
            self.assertEqual(s.visit_callers(), ["p620", "razer"])

    def test_it_is_off_until_switched_on(self):
        self.assertEqual((self.server.DEFAULTS["visits_on"], self.server.DEFAULTS["visits_off"], self.server.DEFAULTS["visit_scene"]), (False, [], True))

    def test_the_scene_switch_and_the_holds(self):
        s = self.server
        with mock.patch.object(s.BUS, "pub") as pub:
            with mock.patch.dict(s.CFG, visit_scene=False):
                s.VISIT_DESK.show({"from": "p620", "q": "load", "look": {}})
            pub.assert_not_called()
            s.VISIT_DESK.show({"from": "p620", "q": "load", "look": {"character": "skull", "voice": "guy"}})
            pub.assert_called_once_with(t="visited", name="P620", line="P620 asked how busy this machine is.", look={"character": "skull"})
            at = datetime.datetime(2026, 12, 30, 14, 5).timestamp()
            for lines, want in (([("p620", "ok")], "14:05 P620 asked if all is well here."), ([("p510", "ok"), ("p620", "version")], "14:05 P620 asked which version runs here. +1")):
                pub.reset_mock()
                s.VISIT_DESK.show({"lines": [{"from": n, "q": q, "at": at} for n, q in lines]})
                pub.assert_called_once_with(t="visited", line=want)
        for reason in ("locked", "meeting", None):
            with mock.patch.object(s, "held_reason", return_value=reason), mock.patch.object(s.Wake, "asleep", False):
                self.assertEqual(s.VISIT_DESK.held(), reason)
        with mock.patch.object(s, "held_reason", return_value=None), mock.patch.object(s.Wake, "asleep", True):
            self.assertEqual(s.VISIT_DESK.held(), "hidden")

    def test_stop_everything_ends_a_visit(self):
        s = self.server
        s.VISITS.current = {"id": "v1"}
        with mock.patch.object(s.BUS, "pub") as pub:
            s.STOP_HOOKS[-1]()
        self.assertIsNone(s.VISITS.current)
        pub.assert_called_once_with(t="visit_end")

    def test_nixi_listens_on_this_machine_only(self):
        src = (REPO / "app/server.py").read_text()
        self.assertEqual(re.findall(r"HTTPServer\(\(([^,]+),", src), ['"127.0.0.1"'])
        self.assertNotIn("/api/visit/end", self.server.TOOL_PATHS)


if __name__ == "__main__":
    unittest.main()
