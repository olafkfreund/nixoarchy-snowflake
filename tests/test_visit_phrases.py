"""Asking another machine by voice or by typing (#291): the phrases, the sentences in three languages, and what they never touch."""
import datetime
import itertools
import json
import re
import sys
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import lang  # noqa: E402
import quick  # noqa: E402
import stages  # noqa: E402
import visits  # noqa: E402

GB = 2 ** 30
NOW = datetime.datetime(2026, 12, 30, 14, 5)
LOAD = {"cpu_pct": 37.4, "mem": {"total": 47 * GB, "available": 13 * GB}}
OK = {"failed": {"count": 0, "names": []}, "disk_pct": 61, "uptime_s": 3 * 86400}
VERSION = {"rev": "abcdef1234", "built": "2026-12-29"}


class Env(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, lang, "active", lang.active)
        self.enterContext(mock.patch.object(quick, "visit_names", lambda: ["razer", "p620", "home-server"]))
        self.enterContext(mock.patch.object(quick, "command_names", lambda: ["razer", "p620", "home-server"]))
        self.enterContext(mock.patch.object(quick, "why_names", lambda: ["razer", "home-server"]))
        lang.active = "en"


class PhraseTest(Env):
    def test_every_phrase_in_every_language(self):
        n = 0
        for code in lang.LANGS:
            lang.active = code
            for q in ("load", "ok", "version"):
                phrases = lang.load(code)["phrases"]["visit_" + q]
                self.assertGreater(len(phrases), 5)
                for ph in phrases:
                    for said, name in ((ph.format(machine="razer"), "razer"), ("Hey Nixi, " + ph.format(machine="Razer") + "?", "razer"), (ph.format(machine="home server").capitalize() + ".", "home-server"), (ph.format(machine="P 620"), "p620")):
                        with self.subTest(code=code, said=said):
                            self.assertEqual(quick.handle(said), {"visit": {"machine": name, "q": q}})
                            self.assertTrue(quick.matches(said))
                            n += 1
        self.assertGreater(n, 200)

    def test_everyday_visits_use_whole_local_sentences(self):
        for code in lang.LANGS:
            lang.active = code
            for q in ("free", "built", "back", "stop"):
                phrases = lang.load(code)["phrases"]["visit_" + q]
                self.assertIn(len(phrases), (2, 3))
                for phrase in phrases:
                    said = phrase.format(machine="home server")
                    result = {"q": q} if q == "free" else {"machine": "home-server", "q": q}
                    self.assertEqual(quick.handle(said), {"visit": result})
                    self.assertIsNone(quick.visit_phrase(said + " tomorrow"))
                    with mock.patch.object(quick, "visit_names", list):
                        self.assertIsNone(quick.visit_phrase(said))

    def test_as_people_say_it(self):
        for said in ("ask razer what is the load", "Ask Razer, what is the load?", "Nixi, how busy is razer", "please ask razer what the load is"):
            self.assertEqual(quick.handle(said), {"visit": {"machine": "razer", "q": "load"}}, said)

    def test_ordinary_speech_stays_ordinary(self):
        for said in ("is Anna ok", "how busy is Anna", "ask Anna what the load is", "is razer ok with python 3", "how is razer doing compared to last week", "I think razer is ok", "tell me how busy is razer", "ask razer to reboot", "is razer ok " * 30, ""):
            self.assertIsNone(quick.visit_phrase(said), said)
        self.assertEqual(quick.handle("status of razer"), {"session_status": "razer", "loose": True})
        with mock.patch.object(quick, "visit_names", list):
            self.assertIsNone(quick.handle("is razer ok"))


class CommandPhraseTest(Env):
    """#298: the four commands. A full sentence, for a machine there is a command key for."""

    def test_every_phrase_in_every_language(self):
        n = 0
        for code in lang.LANGS:
            lang.active = code
            for cmd in visits.wire.COMMANDS:
                phrases = lang.load(code)["phrases"]["visit_" + cmd]
                self.assertGreater(len(phrases), 5)
                for ph in phrases:
                    for said, name in ((ph.format(machine="razer"), "razer"), ("Hey Nixi, " + ph.format(machine="Razer") + ".", "razer"), (ph.format(machine="home server").capitalize(), "home-server")):
                        with self.subTest(code=code, said=said):
                            self.assertEqual(quick.handle(said), {"visit": {"machine": name, "cmd": cmd}})
                            n += 1
        self.assertGreater(n, 200)

    def test_near_misses_are_ordinary_speech(self):
        for said in ("restart razer", "reboot razer", "ask razer to reboot", "shut down razer", "lock Anna", "don't lock razer", "do not suspend razer", "should I lock razer", "lock razer and p620", "lock razer in ten minutes",
                     "ask razer to lock its screen; rm -rf /", "he said lock razer", "ask razer to run ls", "how do I put razer to sleep", "why did razer go to sleep", "ask razer to lock its screen " * 9):
            self.assertIsNone(quick.visit_phrase(said), said)

    def test_only_with_a_command_key(self):
        with mock.patch.object(quick, "command_names", list):
            self.assertIsNone(quick.visit_phrase("lock razer"))
            self.assertEqual(quick.visit_phrase("is razer ok"), {"machine": "razer", "q": "ok"})
        with mock.patch.object(quick, "command_names", lambda: ["p620"]):
            self.assertIsNone(quick.visit_phrase("lock razer"))


class WhyPhraseTest(Env):
    def test_fixed_questions_in_three_languages(self):
        for code, example in (("en", "ask razer why its fan is loud"), ("nb", "spør razer hvorfor viften bråker"),
                              ("pl", "zapytaj razer, dlaczego wentylator jest głośny")):
            with self.subTest(code=code):
                lang.active = code
                self.assertEqual(quick.handle(example), {"visit": {"machine": "razer", "why": "fan"}})
                for phrase in lang.load(code)["phrases"]["visit_why_fan"]:
                    said = phrase.format(machine="Home Server")
                    self.assertEqual(quick.handle("Hey Nixi, " + said + "?"), {"visit": {"machine": "home-server", "why": "fan"}})
                    self.assertIsNone(quick.visit_phrase(said + " tomorrow"))
                    self.assertIsNone(quick.visit_phrase(phrase.format(machine="p620")))

    def test_every_state_has_its_own_words_in_each_language(self):
        for code in lang.LANGS:
            lines = lang.load(code)["lines"]
            for state in visits.wire.WHY_STATES:
                with self.subTest(code=code, state=state):
                    self.assertTrue(lines.get("visit.why_" + state))


class SentenceTest(Env):
    def say(self, q, r, rev=None):
        return " ".join(visits.answer_lines(q, r, rev))

    def test_the_real_numbers_are_said(self):
        for code in lang.LANGS:
            lang.active = code
            with self.subTest(code):
                self.assertEqual(re.findall(r"\d+", self.say("load", LOAD)), ["37", "13", "47"])
                self.assertEqual(re.findall(r"\d+", self.say("ok", {"failed": {"count": 2, "names": ["a.service", "b.service"]}, "disk_pct": 93, "uptime_s": 5 * 3600 + 9})), ["2", "93", "5"])
                self.assertIn("a.service, b.service", self.say("ok", {**OK, "failed": {"count": 2, "names": ["a.service", "b.service"]}}))
                self.assertIn("29", self.say("version", VERSION))
        lang.active = "en"
        self.assertEqual(self.say("load", LOAD), "37 percent processor use, and 13 of 47 gigabytes of memory are free.")
        self.assertEqual(self.say("ok", OK), "No failed services. On for 3 days.")
        self.assertNotIn("full", self.say("ok", {**OK, "disk_pct": 90}))
        self.assertIn("A disk is 91 percent full.", self.say("ok", {**OK, "disk_pct": 91}))
        self.assertEqual(self.say("version", VERSION, "abcdef1234"), "Built on December 29, the same version as here.")
        lang.active = "nb"
        self.assertEqual(self.say("version", VERSION, "ffff0000"), "Bygget 29. desember, en annen versjon enn her.")
        lang.active = "pl"
        self.assertEqual(self.say("version", VERSION), "Wersja z 29 grudnia.")

    def test_the_same_version_only_when_that_is_known(self):
        for rev, mine in ((None, None), (None, "abc"), ("abcdef1", None), ("abcdef1-dirty", "abcdef1-dirty"), ("abcdef1", "abcdef1-dirty")):
            self.assertEqual(self.say("version", {**VERSION, "rev": rev}, mine), "Built on December 29.")

    def test_every_missing_reading_in_every_language(self):
        failed = [None, {"count": 0, "names": []}, {"count": 1, "names": ["a.service"]}, {"count": 1, "names": []}, {"count": 9, "names": ["a.service", "b.service", "c.service"]}]
        cases = [("load", {"cpu_pct": c, "mem": m}) for c in (None, 0, 37.4) for m in (None, LOAD["mem"])]
        cases += [("ok", {"failed": f, "disk_pct": d, "uptime_s": u}) for f, d, u in itertools.product(failed, (None, 0, 90, 91), (None, 0, 3600, 7300, 86400, 900000))]
        cases += [("version", {"rev": r, "built": b}) for r in (None, "abcdef1234", "ffffff0") for b in (None, "2026-01-01")]
        cannot = {"en": "can't tell", "nb": "kan (?:ikke jeg|jeg ikke|ikke)", "pl": "Nie wiem|nie potrafię"}
        for code in lang.LANGS:
            lang.active = code
            for q, r in cases:
                with self.subTest(code=code, q=q, r=r):
                    said = self.say(q, r, "abcdef1234")
                    self.assertTrue(said)
                    self.assertNotRegex(said, r"[{}]|None|False|visit\.")
                    missing = any(v is None for k, v in r.items() if k != "rev")
                    self.assertEqual(bool(re.search(cannot[code], said)), missing, said)
                    zeros = [0 for k in ("cpu_pct", "disk_pct") if r.get(k) == 0]
                    if not zeros:
                        self.assertNotIn(" 0 ", f" {said} ")
                    self.assertIsNotNone(stages.validate(visits.card("razer", q, r, NOW)))

    def test_what_is_missing_is_said(self):
        base = {"id": "v", "machine": "razer", "q": "load"}
        today, before = NOW.replace(hour=14, minute=2).timestamp(), datetime.datetime(2026, 12, 28, 9).timestamp()
        for ev, want in (({"case": "gone", "last": None}, "I can't reach Razer."), ({"case": "gone", "last": today}, "I can't reach Razer. It last answered at 14:02."), ({"case": "gone", "last": before}, "I can't reach Razer. It last answered on December 28."),
                         ({"case": "no"}, "Razer isn't taking visits from this machine."), ({"case": "busy"}, "Razer has a visitor. Try again in a moment."), ({"case": "key"}, "Razer doesn't recognise this machine's key."),
                         ({"case": "unreadable"}, "Razer gave an answer I can't read."), ({"case": "slow"}, "Razer's Nixi isn't answering right now."), ({"case": "away"}, "Razer is on, but its Nixi isn't running.")):
            got = visits.told({**base, **ev}, now=NOW)
            self.assertEqual(got["lines"], [{"who": "me", "text": want}])
            self.assertFalse({"card", "look"} & set(got))
            for code in lang.LANGS:
                lang.active = code
                self.assertNotRegex(visits.told({**base, **ev}, now=NOW)["lines"][0]["text"], r"[{}]|visit\.")
            lang.active = "en"
        away = visits.told({**base, "case": "away", "readings": LOAD}, now=NOW)
        self.assertEqual(([x["who"] for x in away["lines"]], away["card"]["source"], "look" in away), (["me", "me"], "Read at 14:05", False))
        answer = visits.told({**base, "case": "answer", "readings": LOAD, "look": {"character": "skull", "voice": "british"}}, now=NOW)
        self.assertEqual(([x["who"] for x in answer["lines"]], answer["look"]), (["guest"], {"character": "skull"}))


class RouteTest(_ServerEnv):
    def setUp(self):
        s = self.server
        cfg = dict(s.CFG)
        self.addCleanup(lambda: (s.CFG.clear(), s.CFG.update(cfg), s.VISITS.end()))
        srv = s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler)
        srv.daemon_threads = True
        self.port, self.events = srv.server_port, []
        s.CFG.update(port=self.port, visits_on=True)
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        self.asked = []

        def ask(peer, q, look):
            self.asked.append((peer["name"], q))
            return {"case": "answer", "look": {"character": "skull", "voice": "british"}, "readings": {"load": LOAD, "ok": OK, "version": VERSION, "built": {}}[q]}
        for obj, name, new in ((s, "PEERS", [{"name": "razer", "address": "127.0.0.1", "port": 1}]), (s.visits, "ask", ask), (s.BUS, "pub", lambda **e: self.events.append(e)),
                               (s.plugins, "rev_built", lambda: ("abcdef1234", None)), (s.recall, "answer", mock.Mock(return_value=None)), (s.subprocess, "Popen", mock.Mock(side_effect=AssertionError("a process was started")))):
            self.enterContext(mock.patch.object(obj, name, new))

    def post(self, path, **body):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", json.dumps(body).encode(), {"X-Nixi-Token": self.server.TOKEN, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())

    def visit(self, n=1, secs=3):
        end = time.monotonic() + secs
        while time.monotonic() < end:
            got = [e for e in self.events if e["t"] == "visit"]
            if len(got) >= n:
                return got[-1]
            time.sleep(0.01)
        self.fail("no answer")

    def test_the_three_questions_without_an_agent(self):
        s, rid = self.server, "0" * 36 + ":1"
        s.recall.answer.return_value = "an old answer"
        notes = json.dumps([getattr(s.ST, k, None) for k in ("history", "notes", "sid")], default=str)
        with mock.patch.object(s.HeardCounts, "add") as heard, mock.patch.object(s.APPROVALS, "cancel_all") as cancel:
            for i, (said, q) in enumerate((("ask razer what is the load", "load"), ("Hey Nixi, is Razer OK?", "ok"), ("which version is razer on", "version")), 1):
                r = self.post("/api/quick", text=said, request_id=rid)
                self.assertEqual((r["handled"], r["visit"]["id"], r["visit"]["machine"], r["visit"]["call"], "say" in r), (True, rid, "razer", "Razer?", False))
                ev = self.visit(i)
                self.assertEqual((ev["id"], ev["q"], ev["lines"][0]["who"]), (rid, q, "guest"))
            heard.assert_not_called()
            cancel.assert_not_called()
        self.assertIn("the same version as here", ev["lines"][0]["text"])
        s.recall.answer.assert_not_called()                                    # an old answer never replaces a fresh one
        self.assertEqual(json.dumps([getattr(s.ST, k, None) for k in ("history", "notes", "sid")], default=str), notes)
        self.assertEqual(self.asked, [("razer", "load"), ("razer", "ok"), ("razer", "version")])

    def test_everyday_visits_bypass_memory_and_agent(self):
        s = self.server
        history = lambda: json.dumps([getattr(s.ST, k, None) for k in ("history", "notes", "sid")], default=str)
        before = history()
        with mock.patch.object(s.WATCH, "probe", return_value=False), mock.patch.object(visits, "collect", return_value=LOAD):
            for text in ("tell razer the build is done", "which machine is free", "tell me when razer is back", "stop waiting for razer"):
                self.assertTrue(self.post("/api/quick", text=text)["handled"])
            for _ in range(100):
                if any(e.get("say") for e in self.events if e["t"] == "free"):
                    break
                time.sleep(0.02)
            else:
                self.fail("no comparison result")
        self.assertEqual(before, history())
        s.recall.answer.assert_not_called()

    def test_switching_off_forgets_waits_and_a_return_opens_a_normal_visit(self):
        s, watch = self.server, self.server.WATCH
        self.addCleanup(watch.cancel)
        # saving a setting also answers with the page's whole state and starts the listener: neither belongs here
        self.enterContext(mock.patch.object(s, "state_info", return_value={}))
        self.enterContext(mock.patch.object(s.Wake, "ensure"))
        with mock.patch.object(watch, "probe", return_value=False):
            self.post("/api/quick", text="tell me when razer is back")
            self.assertIn("razer", watch.entries)
            self.post("/api/settings", visits_on=False)
            self.post("/api/settings", visits_on=True)
            self.assertFalse(watch.entries)
            self.post("/api/quick", text="tell me when razer is back")
        with mock.patch.object(watch, "held", return_value=False), mock.patch.object(watch, "probe", return_value=True):
            watch.entries["razer"]["next"] = 0
            watch.round()
        called = next(e for e in self.events if e["t"] == "visit_call")
        self.assertEqual(called["call"], "Razer is back.")
        self.assertEqual(self.visit()["id"], called["id"])
        self.assertEqual(self.asked, [("razer", "ok")])
        s.recall.answer.assert_not_called()

    def test_a_return_waits_for_a_recording_and_an_answer(self):
        s = self.server
        with mock.patch.object(s, "card_hold", return_value={}):
            self.assertFalse(s.WATCH.held())
            for lock in (s.ST.lock, s.Listen.lock):
                with lock:
                    self.assertTrue(s.WATCH.held())

    def test_off_or_unknown_goes_on_to_the_agent(self):
        self.assertEqual(self.post("/api/quick", text="is Anna ok"), {"handled": False})
        self.server.CFG["visits_on"] = False
        self.assertEqual(self.post("/api/quick", text="is razer ok"), {"handled": False})
        self.assertEqual(self.asked, [])

    def test_the_page_can_end_it_before_it_begins(self):
        rid = "0" * 36 + ":2"
        self.assertTrue(self.post("/api/visit/end", id=rid)["ok"])
        self.assertTrue(self.post("/api/quick", text="is razer ok", request_id=rid)["handled"])
        time.sleep(0.1)
        self.assertEqual((self.asked, [e for e in self.events if e["t"] == "visit"]), ([], []))

    def test_whisper_is_told_the_names(self):
        self.assertEqual(self.server.quick.visit_names(), ["razer"])
        self.server.CFG["visits_on"] = False
        self.assertEqual(self.server.quick.visit_names(), [])


if __name__ == "__main__":
    unittest.main()
