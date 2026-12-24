"""#195: A5, "show me what you're doing" and the sign-in handoff: the companion half."""

import json
import os
import re
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import test_stop_all as stop_tests                     # (a module, so its test classes are not collected here)
from test_grant_reader import ABSENT, FakeBridgeTest   # a real fake bridge behind a fresh Bridge, temp HOME and runtime
from test_speakable import _ServerEnv

CONTRACT = json.loads((Path(__file__).resolve().parents[1] / "contract" / "signin-messages.json").read_text())
B2C, C2B = CONTRACT["bridge_to_companion"], CONTRACT["companion_to_bridge"]
A5_EVENTS = ("signin_request", "signin_lent", "signin_end", "desk_state")
A5_OF = ("desk_show", "desk_hide", "signin_go", "signin_done", "signin_notnow")


class ContractTest(_ServerEnv):
    """The shared fixture is the contract table, field for field (the bridge repo tests its copy the same way)."""

    def fields(self, side, name):
        return set(CONTRACT[side][name])

    def test_bridge_messages_have_the_table_fields(self):
        f = lambda n: self.fields("bridge_to_companion", n)
        self.assertEqual(f("ready"), {"type", "grants", "signin"})
        self.assertEqual(f("signin_request"), {"type", "id", "app", "title", "host", "reason", "timeoutMs"})
        self.assertEqual(f("signin_request_no_host"), f("signin_request"))
        self.assertIsNone(B2C["signin_request_no_host"]["host"])
        self.assertEqual(B2C["signin_request"]["timeoutMs"], 300000)
        self.assertEqual(f("signin_lent"), {"type", "id"})
        self.assertEqual(f("signin_end"), {"type", "id", "outcome"})
        self.assertEqual(f("desk_state"), {"type", "shown"})
        self.assertEqual(f("ack"), {"type", "of", "id", "ok"})
        self.assertEqual(f("ack_refused"), {"type", "of", "id", "ok", "message"})     # `message`, never `reason`
        self.assertEqual(set(B2C["ack_stop"]["parts"]), {"grants", "calls", "browser", "turn", "desk"})
        for name, msg in B2C.items():
            self.assertEqual(msg["type"], name.split("_no_host")[0] if name.startswith("signin_request") else
                             "ack" if name.startswith("ack") else name)

    def test_companion_messages_carry_only_an_id(self):
        self.assertEqual(set(C2B), set(A5_OF))
        for name, msg in C2B.items():
            self.assertEqual(msg, {"type": name, "id": msg["id"]})                      # no `hold` ever crosses

    def test_outcomes_and_acks(self):
        self.assertEqual(CONTRACT["signin_end_outcomes"], [
            "signed in", "still on the sign-in page", "could not tell", "the owner did not sign in",
            "the owner said not now", "stopped", "cancelled", "could not show"])
        self.assertEqual(CONTRACT["ack_of"], [*A5_OF, "stop"])
        self.assertIn(B2C["signin_end"]["outcome"], CONTRACT["signin_end_outcomes"])

    def test_bridge_gets_the_signin_switch_exactly(self):
        s = self.server
        self.assertEqual(CONTRACT["env"], {"NIXI_SIGNIN_CARD": "1"})
        self.assertNotIn("NIXI_SIGNIN_CARD", s.Bridge.NOT_PASSED)
        for outer in (ABSENT, "0", "yes", ""):
            with self.subTest(outer=outer), mock.patch.dict(os.environ, {} if outer is ABSENT else {"NIXI_SIGNIN_CARD": outer}):
                self.assertEqual(s.Bridge().env()["NIXI_SIGNIN_CARD"], "1")

    def test_ready_caps(self):
        self.assertEqual(self.server.READY_CAPS, ("grants", "signin"))


class SigninFakeBridgeTest(FakeBridgeTest):
    def setUp(self):
        super().setUp()
        s = self.server
        s.SIGNIN.__init__()                                    # (the module's one Signin: BRIDGE_EVENTS holds its methods)
        self.addCleanup(s.SIGNIN.__init__)

    def start5(self, **conf):
        """A bridge that said both grants and signin."""
        return self.start(grants=True, ready={"signin": True}, **conf)

    def wait(self, cond, timeout=1.0):
        end = time.monotonic() + timeout
        while not cond():
            if time.monotonic() > end:
                return False
            time.sleep(0.01)
        return True


class CapsTest(SigninFakeBridgeTest):
    def test_ready_signin_is_a_strict_bool(self):
        for value, want in ((True, True), ("yes", False), (1, False), (ABSENT, False)):
            with self.subTest(value=value):
                p = self.start(grants=True, ready={} if value is ABSENT else {"signin": value})
                self.assertIs(p.caps["signin"], want)
                self.bridge.close()

    def test_deskhand_needs_both_grants_and_signin(self):
        s = self.server
        for grants, signin, want in ((True, True, True), (True, ABSENT, False), (ABSENT, True, False),
                                     ("yes", True, False), (True, "true", False), (True, False, False)):
            with self.subTest(grants=grants, signin=signin):
                self.start(**({} if grants is ABSENT else {"grants": grants}), ready={} if signin is ABSENT else {"signin": signin})
                self.assertIs(s.state_info()["deskhand"], want)
                self.assertIs(s.state_info()["deskshown"], False)
                self.bridge.close()
                self.assertIs(s.state_info()["deskhand"], False)


class EventsTest(SigninFakeBridgeTest):
    def test_a5_events_reach_their_entries_on_the_reader_and_never_the_queue(self):
        s, seen, done = self.server, [], threading.Event()
        rec = {n: (lambda n: lambda p, o: seen.append((n, threading.current_thread(), o)))(n) for n in A5_EVENTS}
        self.handlers(**rec, x_done=lambda p, o: done.set())
        p = self.start5(idle=[B2C["desk_state"], B2C["signin_request"], B2C["signin_lent"], B2C["signin_end"], {"type": "x_done"}])
        self.assertTrue(done.wait(2))
        self.assertEqual([n for n, _, _ in seen], list(A5_EVENTS[3:] + A5_EVENTS[:3]))
        self.assertTrue(all(t is p.reader for _, t, _ in seen))
        self.assertEqual([o for _, _, o in seen], [B2C["desk_state"], B2C["signin_request"], B2C["signin_lent"], B2C["signin_end"]])
        self.assertTrue(p.q.empty())

    def test_entries_and_gone_callback_are_registered(self):
        s = self.server
        self.assertEqual({n: s.BRIDGE_EVENTS[n] for n in A5_EVENTS}, {
            "signin_request": s.SIGNIN.on_request, "signin_lent": s.SIGNIN.on_lent, "signin_end": s.SIGNIN.on_end,
            "desk_state": s.SIGNIN.on_desk})
        self.assertIn(s.SIGNIN.gone, s.BRIDGE_GONE)

    def test_mid_turn_a5_events_and_unwaited_acks_leave_the_turn_alone(self):
        s = self.server
        turn = [{"type": "text", "text": "hi"}, B2C["desk_state"], B2C["signin_request"], B2C["signin_lent"],
                *({"type": "ack", "of": of, "id": "z9", "ok": True} for of in A5_OF), B2C["signin_end"], {"type": "done"}]
        self.start5(turn=turn)
        self.assertEqual(self.run_turn(), [{"t": "steering", "on": False}, {"t": "delta", "text": "hi"},
                                           {"t": "result", "text": "", "is_error": False}])
        self.assertIsNone(s.SIGNIN.card)                       # (request, lent and end were all handled, in order)
        self.assertIs(s.state_info()["deskshown"], True)

    def test_signin_state_follows_the_bridge(self):
        s = self.server
        p = self.start5(idle=[B2C["signin_request"], {"type": "signin_lent", "id": "other"}])
        self.assertTrue(self.wait(lambda: s.SIGNIN.card is not None))
        time.sleep(0.1)
        self.assertEqual({k: s.SIGNIN.card[k] for k in ("id", "phase", "proc")}, {"id": "s1", "phase": "ask", "proc": p})   # an unknown id's signin_lent is ignored
        s.SIGNIN.on_lent(p, B2C["signin_lent"])
        self.assertEqual(s.SIGNIN.card["phase"], "lent")
        s.SIGNIN.on_end(p, {"type": "signin_end", "id": "other", "outcome": "stopped"})
        self.assertIsNotNone(s.SIGNIN.card)
        s.SIGNIN.on_end(p, B2C["signin_end"])
        self.assertIsNone(s.SIGNIN.card)

    def test_desk_state_is_shown_until_hidden_or_the_bridge_exits(self):
        s = self.server
        p = self.start5(idle=[B2C["desk_state"], B2C["signin_request"]])
        self.assertTrue(self.wait(lambda: s.state_info()["deskshown"] is True and s.SIGNIN.card is not None))
        s.SIGNIN.on_desk(p, {"type": "desk_state", "shown": False})
        self.assertIs(s.state_info()["deskshown"], False)
        s.SIGNIN.on_desk(p, {"type": "desk_state", "shown": "yes"})
        self.assertIs(s.state_info()["deskshown"], False)
        s.SIGNIN.on_desk(p, B2C["desk_state"])
        self.bridge.close()
        self.assertTrue(self.wait(lambda: s.SIGNIN.owner is None))
        self.assertIs(s.SIGNIN.shown, False)
        self.assertIsNone(s.SIGNIN.card)

    def test_a_bridge_without_signin_is_not_listened_to(self):
        s, done = self.server, threading.Event()
        self.handlers(x_done=lambda p, o: done.set())
        self.start(grants=True, idle=[B2C["desk_state"], B2C["signin_request"], {"type": "x_done"}])
        self.assertTrue(done.wait(2))
        self.assertIsNone(s.SIGNIN.card)
        self.assertIs(s.SIGNIN.shown, False)

    def test_a_retired_bridge_leaves_the_newer_state_alone(self):
        s = self.server
        a = self.start5()
        with self.bridge.lock:
            self.bridge.proc = None
        b = self.start5(idle=[B2C["desk_state"], B2C["signin_request"]])
        self.assertTrue(self.wait(lambda: s.SIGNIN.card is not None and s.SIGNIN.shown))
        s.SIGNIN.gone(a)
        self.assertEqual((s.SIGNIN.owner, s.SIGNIN.shown, s.SIGNIN.card["proc"]), (b, True, b))


class GuardTest(FakeBridgeTest):
    """Regression guards on #253: green from the start, failing only if its waiter rule, its one reader or its send lock
    broke. (They use no A5 code, so they pass before step 1 too.)"""

    def test_each_a5_ask_gets_its_own_ack_by_of_and_id(self):
        s = self.server
        p = self.start(grants=True, ready={"signin": True}, ack=True, ack_delay={"d1": 0.3})              # d1's ack arrives after the others
        out, threads = {}, []
        for of in A5_OF:
            msg = dict(C2B[of], id="d1" if of == "desk_show" else f"x-{of}")
            t = threading.Thread(target=lambda of=of, msg=msg: out.__setitem__(of, self.bridge.ask_ack(p, of, msg, timeout=8, id=msg["id"])))
            t.start()
            threads.append(t)
        for t in threads:
            t.join(5)
        for of in A5_OF:
            self.assertEqual((out[of]["of"], out[of]["id"], out[of]["ok"]), (of, "d1" if of == "desk_show" else f"x-{of}", True))
        self.assertTrue(p.q.empty())
        self.assertIs(s.BRIDGE.proc, p)

    def test_one_thread_reads_the_bridge_stdout(self):
        s, readers = self.server, set()
        real = s.subprocess.Popen

        class Counted:
            def __init__(self, f):
                self.f = f

            def __iter__(self):
                return self

            def __next__(self):
                readers.add(threading.get_ident())
                line = self.f.readline()
                if not line:
                    raise StopIteration
                return line

            def __getattr__(self, name):
                return getattr(self.f, name)

        def popen(*a, **kw):
            p = real(*a, **kw)
            if p.stdout is not None:
                p.stdout = Counted(p.stdout)
            return p
        idle, mid = threading.Event(), threading.Event()
        self.handlers(x_idle=lambda p, o: idle.set(), x_mid=lambda p, o: mid.set())
        with mock.patch.object(s.subprocess, "Popen", popen):
            p = self.start(grants=True, ready={"signin": True}, idle=[{"type": "x_idle"}],
                           turn=[{"type": "x_mid"}, {"type": "text", "text": "hi"}, {"type": "done"}])
        self.assertTrue(idle.wait(2))                             # read by the reader, before the turn
        readers.clear()                                           # (start() reads up to "ready" on its caller's thread)
        self.run_turn()
        self.assertTrue(mid.wait(2))
        self.assertEqual(readers, {p.reader.ident})

    def test_eight_senders_give_eight_whole_lines(self):
        log = self.dir / "stdin.log"
        self.start(grants=True, ready={"signin": True}, log=str(log))
        pad = "x" * 100_000                                       # far over a pipe write: interleaving would show
        go = threading.Barrier(8)

        def send(i):
            go.wait()
            self.assertIs(self.bridge.send({"type": "desk_show", "id": f"d{i}", "pad": pad}), True)
        threads = [threading.Thread(target=send, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        end = time.monotonic() + 5
        while not (log.exists() and log.read_text().count("\n") >= 8) and time.monotonic() < end:
            time.sleep(0.01)
        lines = [json.loads(l) for l in log.read_text().splitlines()]
        self.assertEqual(sorted(o["id"] for o in lines), [f"d{i}" for i in range(8)])
        self.assertTrue(all(o["pad"] == pad for o in lines))


class HttpTest(SigninFakeBridgeTest):
    """A real HTTP server on the in-process Handler (temp HOME and runtime folder, port 0) and the fake bridge."""

    def setUp(self):
        super().setUp()
        s = self.server
        self.held = self.enterContext(mock.patch.object(s, "held_reason", return_value=None))
        self.enterContext(mock.patch.object(s.Wake, "asleep", False))
        self.enterContext(mock.patch.object(s, "stages_on", return_value=False))
        self.enterContext(mock.patch.object(s.Speaker, "say"))
        self.enterContext(mock.patch.dict(s.CLICK, claimed=False, spoiled=False))   # one click key per server: claimed by key()
        self.http = s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.log = self.dir / "stdin.log"

    def post(self, path, body, click=None, token=None):
        import urllib.error
        import urllib.request
        headers = {"Content-Type": "application/json", "X-Nixi-Token": self.server.TOKEN if token is None else token}
        if click is not None:
            headers["X-Nixi-Click"] = click
        req = urllib.request.Request(f"http://127.0.0.1:{self.http.server_port}{path}", data=json.dumps(body).encode(), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def key(self):
        if not hasattr(self, "_key"):
            code, body = self.post("/api/click-key", {})
            self.assertEqual(code, 200)
            self._key = body["key"]
        return self._key

    def quick(self, text):
        code, body = self.post("/api/quick", {"text": text})
        self.assertEqual(code, 200)
        return body

    def written(self, settle=0.3):
        time.sleep(settle)
        return [json.loads(l) for l in self.log.read_text().splitlines()] if self.log.exists() else []

    def bridge5(self, phase=None, shown=False, **conf):
        """An A5 bridge that acks everything, its card in `phase` (None: no card) and its desktop `shown`."""
        s = self.server
        p = self.start5(ack=True, log=str(self.log), **conf)
        if shown:
            s.SIGNIN.on_desk(p, B2C["desk_state"])
        if phase:
            s.SIGNIN.on_request(p, B2C["signin_request"])
            if phase == "lent":
                s.SIGNIN.on_lent(p, B2C["signin_lent"])
        return p


SHOW = ("show me what you're doing", "Show me what you’re doing.", "show me the agent desktop", "nixi, show me the agent desktop please")
HIDE = ("hide it", "Hide it.", "hide the agent desktop")
DONE = ("I'm done", "i’m done", "im done", "I am done.")


class PhraseTest(HttpTest):
    def test_phrases_parse(self):
        q = self.server.quick
        for t in SHOW:
            self.assertEqual(q.handle(t), {"desk": "show"}, t)
        for t in HIDE:
            self.assertEqual(q.handle(t), {"desk": "hide"}, t)
        for t in DONE:
            self.assertEqual(q.handle(t), {"signin": "done"}, t)
            self.assertEqual(q.desk_phrase(t), {"signin": "done"}, t)
        self.assertEqual(q.handle("show me the build session"), {"session_show": "build"})     # (the session regex still works)
        self.assertIsNone(q.desk_phrase("I'm done with the report"))

    def test_without_deskhand_every_phrase_falls_through(self):
        self.start(grants=True, ack=True, log=str(self.log))                 # a bridge without signin
        for t in SHOW + HIDE + DONE:
            self.assertFalse(self.quick(t)["handled"], t)
        self.assertEqual(self.written(), [])

    def test_no_bridge_every_phrase_falls_through(self):
        for t in SHOW + HIDE + DONE:
            self.assertFalse(self.quick(t)["handled"], t)

    def test_im_done_only_while_lent(self):
        s = self.server
        self.bridge5()
        self.assertFalse(self.quick("I'm done")["handled"])                   # no sign-in
        s.SIGNIN.on_request(s.BRIDGE.proc, B2C["signin_request"])
        self.assertFalse(self.quick("I'm done")["handled"])                   # still in the ask phase
        self.assertEqual(self.written(), [])
        s.SIGNIN.on_lent(s.BRIDGE.proc, B2C["signin_lent"])
        r = self.quick("i’m done")
        self.assertTrue(r["handled"])
        self.assertTrue(r["ok"])
        self.assertEqual([o for o in self.written()], [C2B["signin_done"]])

    def test_hide_it_needs_a_shown_desktop(self):
        s = self.server
        p = self.bridge5()
        self.assertFalse(self.quick("hide it")["handled"])
        self.assertEqual(self.written(), [])
        s.SIGNIN.on_desk(p, B2C["desk_state"])
        r = self.quick("hide it")
        self.assertTrue(r["handled"] and r["ok"])
        [o] = self.written()
        self.assertEqual((o["type"], set(o)), ("desk_hide", {"type", "id"}))

    def test_show_sends_one_desk_show_and_no_grant(self):
        s = self.server
        q = self.bus()
        self.bridge5()
        r = self.quick("show me what you're doing")
        self.assertEqual((r["handled"], r["ok"], r["say"]), (True, True, "Here's the agent desktop."))
        [o] = self.written()
        self.assertEqual((o["type"], set(o)), ("desk_show", {"type", "id"}))
        self.assertNotIn("grant", [e.get("t") for e in self.wait_bus(q, ["grant"], timeout=0.2)])
        self.assertEqual(s.GRANTS.cards, {})

    def test_held_show_sends_nothing_and_says_why(self):
        self.bridge5(shown=True)
        for why, words in self.server.DESK_HELD.items():
            with self.subTest(why=why):
                self.held.return_value = why
                r = self.quick("show me the agent desktop")
                self.assertEqual((r["handled"], r["say"], r["hold"], r["quiet"]), (True, words, why, True))
        self.assertEqual(self.written(), [])
        self.held.return_value = "meeting"
        self.assertTrue(self.quick("hide it")["ok"])                         # hide is never held
        self.assertEqual([o["type"] for o in self.written()], ["desk_hide"])

    def test_a_stored_answer_does_not_stand_in(self):
        s = self.server
        self.bridge5()
        with mock.patch.object(s.recall, "answer", return_value="STORED") as answer:
            for t in ("I'm done", "hide it", "show me the agent desktop"):
                self.assertNotEqual(self.quick(t).get("say"), "STORED", t)
            self.assertEqual(self.quick("what's my dog called")["say"], "STORED")
        answer.assert_called_once_with("what's my dog called")

    def test_no_phrase_sends_go_notnow_or_grant(self):
        family = SHOW + HIDE + DONE + ("not now", "show me", "put it away", "yes", "go ahead", "done")
        for phase in ("ask", "lent"):
            with self.subTest(phase=phase):
                self.log.unlink(missing_ok=True)
                self.bridge5(phase=phase, shown=True)
                for t in family:
                    self.quick(t)
                types = {o["type"] for o in self.written()}
                self.assertLessEqual(types, {"desk_show", "desk_hide", "signin_done"})
                self.assertTrue(types)
                self.bridge.close()

    def test_hide_it_while_lent_sends_one_desk_hide(self):
        self.bridge5(phase="lent", shown=True)
        self.assertTrue(self.quick("hide it")["ok"])
        self.assertEqual([o["type"] for o in self.written()], ["desk_hide"])

    def test_a_refused_ack_says_its_message(self):
        self.bridge5()
        with mock.patch.object(self.server.BRIDGE, "ask_ack", return_value=B2C["ack_refused"]):
            r = self.quick("show me the agent desktop")
        self.assertEqual((r["ok"], r["say"]), (False, "busy, try again"))
        for o, say in ((None, "The nixi bridge stopped before it confirmed that."), ({"type": "fatal", "message": "x" * 300}, "x" * 200)):
            with mock.patch.object(self.server.BRIDGE, "ask_ack", return_value=o):
                self.assertEqual(self.quick("show me the agent desktop")["say"], say)


class RouteTest(HttpTest):
    def desk(self, action, click=True, **kw):
        return self.post("/api/desk", {"action": action}, click=self.key() if click is True else click, **kw)

    def signin(self, action, sid="s1", click=True):
        return self.post("/api/signin", {"id": sid, "action": action}, click=self.key() if click is True else click)

    def test_desk_sends_show_and_hide_with_no_grant_and_no_turn(self):
        s = self.server
        q = self.bus()
        self.bridge5()
        self.assertEqual(self.desk("show"), (200, {"ok": True, "say": "Here's the agent desktop.", "mood": "happy"}))
        self.assertEqual(self.desk("hide")[1]["ok"], True)
        self.assertEqual([(o["type"], set(o)) for o in self.written()], [("desk_show", {"type", "id"}), ("desk_hide", {"type", "id"})])
        self.assertEqual([e for e in self.wait_bus(q, ["grant"], timeout=0.2) if e.startswith("grant")], [])
        self.assertEqual(s.GRANTS.cards, {})
        self.assertFalse(s.ST.lock.locked())

    def test_routes_need_the_real_click(self):
        s = self.server
        self.bridge5(phase="ask")
        self.key()
        for click in (None, "", "not-the-key"):
            with self.subTest(click=click):
                self.assertEqual(self.desk("show", click=click), (403, {"ok": False}))
                for action in ("go", "notnow"):
                    self.assertEqual(self.signin(action, click=click), (403, {"ok": False}))
        for path, body in (("/api/desk", {"action": "show"}), ("/api/signin", {"id": "s1", "action": "go"})):
            self.assertEqual(self.post(path, body, click=self.key(), token=s.TOOL_TOKEN)[0], 403)
            self.assertNotIn(path, s.TOOL_PATHS)
        self.assertEqual(self.written(), [])

    def test_bad_bodies_are_400(self):
        self.bridge5(phase="ask")
        for path, body in (("/api/desk", {"action": "borrow"}), ("/api/desk", []), ("/api/signin", {"id": 1, "action": "go"}),
                           ("/api/signin", {"id": "s1", "action": "allow"}), ("/api/signin", {"id": "s1"})):
            self.assertEqual(self.post(path, body, click=self.key())[0], 400, body)
        self.assertEqual(self.written(), [])

    def test_unknown_or_closed_id_is_refused(self):
        s = self.server
        p = self.bridge5(phase="ask")
        self.assertEqual(self.signin("go", sid="s9")[1], {"ok": False, "gone": True, "say": "That sign-in is over."})
        s.SIGNIN.on_end(p, B2C["signin_end"])
        self.assertEqual(self.signin("notnow")[1]["gone"], True)
        self.assertEqual(self.written(), [])

    def test_phases(self):
        s = self.server
        p = self.bridge5(phase="ask")
        self.assertEqual(self.signin("done")[1], {"ok": False, "say": "Press Show me first."})          # done before go
        self.assertEqual(self.written(), [])
        self.assertEqual(self.signin("go")[1]["ok"], True)
        self.assertEqual(s.SIGNIN.card["phase"], "ask")                                                 # the click turns nothing
        s.SIGNIN.on_lent(p, B2C["signin_lent"])
        self.assertEqual(self.signin("go")[1]["ok"], False)                                             # go in lent
        self.assertEqual(self.signin("done")[1]["ok"], True)
        self.assertEqual(self.signin("notnow")[1]["ok"], True)                                          # notnow in lent
        self.assertEqual([o for o in self.written()], [C2B["signin_go"], C2B["signin_done"], C2B["signin_notnow"]])
        self.assertEqual(s.SIGNIN.card["phase"], "lent")

    def test_notnow_in_ask(self):
        self.bridge5(phase="ask")
        self.assertEqual(self.signin("notnow")[1]["ok"], True)
        self.assertEqual(self.written(), [C2B["signin_notnow"]])

    def test_a_refused_go_closes_the_card(self):
        s = self.server
        self.bridge5(phase="ask", reply={"signin_go": {"type": "ack", "of": "signin_go", "id": "s1", "ok": False,
                                                         "message": "The window is gone"}})
        self.assertEqual(self.signin("go")[1], {"ok": False, "say": "The window is gone", "mood": "sad"})
        self.assertIsNone(s.SIGNIN.card)

    def test_ack_none_and_fatal_words(self):
        s = self.server
        self.bridge5(phase="ask")
        for o, say in ((None, "The nixi bridge stopped before it confirmed that."),
                       ({"type": "fatal", "message": "f" * 300}, "f" * 200),
                       ({"type": "ack", "of": "desk_show", "id": "x", "ok": False, "message": "busy, try again", "reason": "NO"}, "busy, try again")):
            with self.subTest(o=o), mock.patch.object(s.BRIDGE, "ask_ack", return_value=o):
                self.assertEqual(self.desk("show")[1]["say"], say)
                if o is None or o["type"] == "fatal":
                    self.assertEqual(self.signin("notnow")[1]["say"], say)

    def test_a_second_click_while_one_waits_is_refused(self):
        s = self.server
        self.bridge5(phase="ask", ack_delay={"s1": 0.6})
        first = []
        t = threading.Thread(target=lambda: first.append(self.signin("go")))
        t.start()
        self.assertTrue(self.wait(lambda: s.SIGNIN.asking))
        self.assertEqual(self.signin("go")[1], {"ok": False, "say": "Still waiting for the bridge to answer that."})
        t.join(5)
        self.assertEqual(first[0][1]["ok"], True)
        self.assertEqual([o["type"] for o in self.written()], ["signin_go"])
        self.assertEqual(s.SIGNIN.asking, set())

    def test_hide_while_lent_is_one_desk_hide(self):
        self.bridge5(phase="lent", shown=True)
        self.assertEqual(self.desk("hide")[1]["ok"], True)
        self.assertEqual(self.quick("hide it")["ok"], True)
        self.assertEqual([o["type"] for o in self.written()], ["desk_hide", "desk_hide"])

    def test_no_bridge_starts_none(self):
        s = self.server
        with mock.patch.object(s.BRIDGE, "start", side_effect=AssertionError("a route started a bridge")):
            self.assertEqual(self.desk("show")[1], {"ok": False, "say": "No agent is running."})
            self.assertEqual(self.signin("go")[1], {"ok": False, "say": "No agent is running."})
        self.assertIsNone(s.BRIDGE.proc)

    def test_a_bridge_without_signin_refuses_the_routes(self):
        self.start(grants=True, ack=True, log=str(self.log))
        self.assertEqual(self.desk("show")[1], {"ok": False, "say": "Please update Nixi to show the agent desktop."})
        self.server.SIGNIN.card = {"id": "s1", "phase": "ask", "proc": self.server.BRIDGE.proc}
        self.assertEqual(self.signin("go")[1]["ok"], False)
        self.assertEqual(self.written(), [])

    def test_held_reasons_on_the_route(self):
        self.bridge5(shown=True)
        for why in ("dnd", "locked", "fullscreen"):
            with self.subTest(why=why):
                self.held.return_value = why
                r = self.desk("show")[1]
                self.assertEqual((r["ok"], r["say"], r["hold"]), (False, self.server.DESK_HELD[why], why))
                self.assertEqual(self.desk("hide")[1]["ok"], True)
        self.assertEqual(self.server.DESK_HELD, {
            "meeting": "Not while you're in a meeting", "call": "Not while you're in a call",
            "dnd": "Not while Do Not Disturb is on", "locked": "Not while your screen is locked",
            "fullscreen": "Not while something is full screen"})
        self.assertEqual([o["type"] for o in self.written()], ["desk_hide"] * 3)

    def test_no_voice_or_script_path_reaches_go_notnow_or_grant(self):
        s = self.server
        self.bridge5(phase="ask", shown=True)
        quick_src = Path(s.quick.__file__).read_text()
        for word in ("signin_go", "signin_notnow", "grant", "X-Nixi-Click"):
            self.assertNotIn(word, quick_src)
        with mock.patch.object(s.GRANTS, "answer", side_effect=AssertionError("grant")):
            for t in SHOW + HIDE + DONE + ("show me", "not now", "yes"):
                self.quick(t)
                self.post("/api/say", {"text": t})
        self.assertLessEqual({o["type"] for o in self.written()}, {"desk_show", "desk_hide", "signin_done"})


class CardTextTest(_ServerEnv):
    """Step 4: the card's text is data. Cleaned, capped, and a host that is not a plain hostname is "unknown"."""

    def test_text_is_cleaned_then_capped(self):
        t = self.server.card_text
        self.assertEqual(t("Sign\nin\tnow\r\x00\x1b[31m", 60), "Sign in now [31m")             # no second line, no escape
        self.assertEqual(t("<img src=x onerror=alert(1)>", 60), "<img src=x onerror=alert(1)>")  # markup stays text
        self.assertEqual(t("abc\u202edcba\u2066x\u2069\u200b\u200d\u200f\ufeffy", 60), "abcdcbaxy")
        self.assertEqual(t("a \u200b b\u2028c\u00a0d", 60), "a b c d")
        self.assertEqual(t("\ud800bad", 60), "bad")
        self.assertEqual(t("x" * 500, 120), "x" * 120)
        for v in (None, 3, ["a"], {"a": 1}):
            self.assertEqual(t(v, 60), "")
        self.assertFalse(any(self.server.unicodedata.category(c) in ("Cc", "Cf") for c in t("".join(map(chr, range(0x2000, 0x2070))) + "\x7f\x85", 500)))

    def test_host_grammar(self):
        h = self.server.card_host
        for good in ("accounts.example.com", "ACCOUNTS.Example.COM", "a", "x-1.y2", "a" * 63 + ".com", "a" * 39 + "." + "b" * 39):
            self.assertEqual(h(good), good.lower(), good)
        for bad in (None, "", 7, "a..b", ".a.com", "a.com.", "-a.com", "a-.com", "a.-b.com", "a/b.com", "a b.com",
                    "a_b.com", "https://a.com", "a.com:443", "user@a.com", "a" * 64 + ".com", "a." * 40 + "com",
                    "\u212aexample.com", "ex\u0430mple.com", "a\u202e.com", "a.com\n", "[::1]", "*.a.com"):
            self.assertEqual(h(bad), "unknown", repr(bad))
        self.assertEqual(h("a" * 80), "unknown")                                                # one label over 63
        self.assertEqual(h(("a" * 9 + ".") * 7 + "a" * 10), ("a" * 9 + ".") * 7 + "a" * 10)    # exactly 80
        self.assertEqual(h(("a" * 9 + ".") * 7 + "a" * 11), "unknown")                         # 81


class CardTest(SigninFakeBridgeTest):
    def setUp(self):
        super().setUp()
        s = self.server
        self.held = self.enterContext(mock.patch.object(s, "held_reason", return_value=None))
        self.enterContext(mock.patch.object(s.Wake, "asleep", False))
        self.say = self.enterContext(mock.patch.object(s.Speaker, "say"))
        self.q = self.bus()

    def events(self, timeout=0.5, until=None):
        import queue
        out, end = [], time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                ev = self.q.get(timeout=max(0.01, end - time.monotonic()))
            except queue.Empty:
                break
            if ev.get("t") in ("signin", "signin_end"):
                out.append(ev)
                if until and until(out):
                    break
        return out

    def req(self, **kw):
        return dict(B2C["signin_request"], **kw)

    def test_desk_state_tells_the_page_on_each_change_and_when_the_bridge_exits(self):
        import queue
        s = self.server
        p = self.start5(idle=[B2C["desk_state"], {"type": "x_done"}])

        def desk(timeout=1.0):
            out, end = [], time.monotonic() + timeout
            while time.monotonic() < end:
                try:
                    ev = self.q.get(timeout=max(0.01, end - time.monotonic()))
                except queue.Empty:
                    break
                if ev.get("t") == "desk_state":
                    out.append(ev["shown"])
            return out
        self.assertTrue(self.wait(lambda: s.SIGNIN.shown is True))
        s.SIGNIN.on_desk(p, B2C["desk_state"])                        # (no change: no event)
        s.SIGNIN.on_desk(p, {"type": "desk_state", "shown": False})
        s.SIGNIN.on_desk(p, {"type": "desk_state", "shown": "yes"})   # (not True: still hidden, no event)
        s.SIGNIN.on_desk(p, B2C["desk_state"])
        self.assertEqual(desk(), [True, False, True])
        self.bridge.close()
        self.assertTrue(self.wait(lambda: s.SIGNIN.owner is None))
        self.assertEqual(desk(), [False])

    def test_card_event_carries_the_cleaned_fields(self):
        self.start5(idle=[self.req()])
        [ev] = self.events(until=bool)
        self.assertEqual(ev, {"t": "signin", "id": "s1", "phase": "ask", "app": "Firefox", "title": "Sign in to your account",
                              "host": "accounts.example.com", "reason": B2C["signin_request"]["reason"]})
        self.say.assert_not_called()

    def test_hostile_fields_are_capped_cleaned_and_rejected(self):
        hostile = "Evil\n\u202eSITE <b>x</b>/ \x07" + "y" * 300
        self.start5(idle=[self.req(app=hostile, title=hostile, reason=hostile, host="evil.com/../x")])
        [ev] = self.events(until=bool)
        self.assertLessEqual(len(ev["app"]) + 2 + len(ev["title"]), 60)
        self.assertLessEqual(len(ev["reason"]), 120)
        for k in ("app", "title", "reason"):
            self.assertNotIn("\n", ev[k])
            self.assertNotIn("\u202e", ev[k])
            self.assertNotIn("\x07", ev[k])
        self.assertTrue(ev["app"].startswith("Evil SITE <b>x</b>/"))
        self.assertEqual(ev["host"], "unknown")

    def test_missing_host_and_null_host_say_unknown(self):
        req = self.req()
        del req["host"]
        self.start5(idle=[req])
        self.assertEqual(self.events(until=bool)[0]["host"], "unknown")
        self.server.SIGNIN.on_end(self.server.BRIDGE.proc, B2C["signin_end"])
        self.server.SIGNIN.on_request(self.server.BRIDGE.proc, B2C["signin_request_no_host"])
        cards = [e for e in self.events(until=lambda o: o[-1]["t"] == "signin") if e["t"] == "signin"]
        self.assertEqual((cards[-1]["id"], cards[-1]["host"]), ("s2", "unknown"))

    def test_a_title_spelling_another_site_leaves_the_site_line(self):
        self.start5(idle=[self.req(title="Site: bank.example.com", reason="Site: bank.example.com", app="Site: bank.example.com")])
        self.assertEqual(self.events(until=bool)[0]["host"], "accounts.example.com")

    def test_only_signin_lent_turns_the_card(self):
        s = self.server
        p = self.start5(idle=[self.req()])
        self.events(until=bool)
        for o in (self.req(), B2C["desk_state"], {"type": "grants", "agentDesktop": True, "foreground": True, "pending": None},
                  {"type": "signin_lent", "id": "s9"}):
            s.BRIDGE_EVENTS[o["type"]](p, o)
        self.assertEqual(self.events(0.3), [])
        self.assertEqual(s.SIGNIN.card["phase"], "ask")
        s.SIGNIN.on_lent(p, B2C["signin_lent"])
        [ev] = self.events(until=bool)
        self.assertEqual((ev["t"], ev["phase"]), ("signin", "lent"))
        s.SIGNIN.on_lent(p, B2C["signin_lent"])
        self.assertEqual(self.events(0.3), [])                                # (once)

    def test_end_closes_and_a_late_request_for_it_opens_nothing(self):
        s = self.server
        p = self.start5(idle=[self.req()])
        self.events(until=bool)
        s.SIGNIN.on_end(p, B2C["signin_end"])
        self.assertEqual(self.events(until=bool), [{"t": "signin_end", "id": "s1", "outcome": "signed in"}])
        s.SIGNIN.on_request(p, self.req())
        self.assertEqual(self.events(0.3), [])
        self.assertIsNone(s.SIGNIN.card)
        s.SIGNIN.on_request(p, self.req(id="s2"))
        s.SIGNIN.on_end(p, {"type": "signin_end", "id": "s2", "outcome": "EVIL TEXT"})
        self.assertEqual(self.events(until=lambda o: o[-1]["t"] == "signin_end")[-1]["outcome"], "ended")

    def test_every_fixture_outcome_is_passed_through(self):
        s = self.server
        p = self.start5()
        for i, outcome in enumerate(CONTRACT["signin_end_outcomes"]):
            s.SIGNIN.on_request(p, self.req(id=f"o{i}"))
            s.SIGNIN.on_end(p, {"type": "signin_end", "id": f"o{i}", "outcome": outcome})
        ends = [e["outcome"] for e in self.events(1.0) if e["t"] == "signin_end"]
        self.assertEqual(ends, CONTRACT["signin_end_outcomes"])

    def test_held_card_is_marked_and_never_spoken(self):
        s = self.server
        for why, asleep, want in (("meeting", False, "meeting"), ("dnd", False, "dnd"), (None, True, "hidden")):
            with self.subTest(why=why, asleep=asleep):
                self.held.return_value = why
                with mock.patch.object(s.Wake, "asleep", asleep):
                    p = self.start5(idle=[self.req(id=f"h{want}")])
                    [ev] = [e for e in self.events(until=lambda o: o[-1]["t"] == "signin") if e["t"] == "signin"]   # (a bridge's exit ends its card)
                self.assertEqual((ev["quiet"], ev["hold"]), (True, want))
                self.bridge.close()
        self.say.assert_not_called()

    def test_a_blocked_hold_check_does_not_stop_the_reader(self):
        s, release = self.server, threading.Event()
        self.addCleanup(release.set)
        self.enterContext(mock.patch.object(s, "card_hold", side_effect=lambda: (release.wait(10), {})[1]))
        p = self.start5(ack=True, idle=[self.req()])
        self.assertTrue(self.wait(lambda: s.SIGNIN.card is not None))
        o = self.bridge.ask_ack(p, "desk_show", {"type": "desk_show", "id": "d1"}, timeout=3, id="d1")
        self.assertEqual((o["of"], o["id"]), ("desk_show", "d1"))
        self.assertEqual(self.events(0.2), [])                                # (the card waits for its hold check)
        release.set()
        self.assertEqual(self.events(until=bool)[0]["t"], "signin")

    def test_card_text_is_in_the_card_only(self):
        import io
        s = self.server
        err = self.enterContext(mock.patch("sys.stderr", new_callable=io.StringIO))
        self.start5(turn=[self.req(app="MARKAPP", title="MARKTITLE", reason="MARKREASON", host="markhost.example"),
                          {"type": "diagnostic", "text": "bridge note"}, {"type": "text", "text": "hi"}, {"type": "done"}])
        self.run_turn()
        [ev] = self.events(until=bool)
        self.assertEqual((ev["app"], ev["title"], ev["reason"], ev["host"]), ("MARKAPP", "MARKTITLE", "MARKREASON", "markhost.example"))
        self.assertIn("bridge note", err.getvalue())                         # (the diagnostic branch ran)
        for marker in ("MARK", "markhost"):
            self.assertNotIn(marker, err.getvalue())
        self.say.assert_not_called()


class FlagTest(stop_tests.StopBase):
    """Step 5: the mark's flag, Stop, parts.desk and the bridge's exit."""

    def setUp(self):
        super().setUp()
        s = self.server
        s.SIGNIN.__init__()
        self.addCleanup(s.SIGNIN.__init__)

    def a5(self, parts=None, **conf):
        parts = {**stop_tests.PARTS, "desk": True} if parts is None else parts
        return self.start(grants=True, ready={"signin": True}, ack=True, log=str(self.log),
                          ack_fields={"stop": {"parts": parts, "forced": 0}}, **conf)

    def until(self, cond, limit=1.0):
        """Seconds until cond() is true; fails past `limit` (the plan's 1 s bound)."""
        t0 = time.monotonic()
        while not cond():
            self.assertLess(time.monotonic() - t0, limit, "not within the bound")
            time.sleep(0.005)
        return time.monotonic() - t0

    def ends(self):
        return [e for e in self.drain() if e.get("t") == "signin_end"]

    def drain(self):
        import queue
        out = []
        while True:
            try:
                out.append(self.q.get(timeout=0.2))
            except queue.Empty:
                return out

    def test_flag_set_and_cleared_by_end_within_a_second(self):
        s = self.server
        p = self.a5(idle=[B2C["signin_request"]])
        self.until(s.SIGNIN.waiting)
        self.assertIs(s.state_info()["signin"], True)
        s.SIGNIN.on_end(p, B2C["signin_end"])
        self.until(lambda: not s.SIGNIN.waiting())
        self.assertIs(s.state_info()["signin"], False)

    def test_bridge_exit_clears_within_a_second_and_says_super_u(self):
        s = self.server
        p = self.a5(idle=[B2C["desk_state"], B2C["signin_request"]])
        self.until(lambda: s.SIGNIN.waiting() and s.SIGNIN.shown)
        self.drain()
        os.kill(p.pid, 9)
        self.until(lambda: not s.SIGNIN.waiting())
        evs = self.drain()
        self.assertIn({"t": "signin_end", "id": "s1", "outcome": "the Nixi bridge stopped"}, evs)
        self.assertIn({"t": "note", "text": "The agent desktop may still be on your screen: press Super+U."}, evs)

    def test_exit_with_the_desktop_away_says_no_super_u(self):
        s = self.server
        p = self.a5(idle=[B2C["signin_request"]])
        self.until(s.SIGNIN.waiting)
        os.kill(p.pid, 9)
        self.until(lambda: not s.SIGNIN.waiting())
        self.assertNotIn("note", [e["t"] for e in self.drain()])

    def test_fatal_clears_within_a_second(self):
        s = self.server
        p = self.a5(idle=[B2C["signin_request"]], on={"x_go": [{"type": "fatal", "message": "boom"}]})
        self.until(s.SIGNIN.waiting)
        s.BRIDGE.send({"type": "x_go"})
        self.until(lambda: not s.SIGNIN.waiting())
        self.assertIn("the Nixi bridge stopped", [e["outcome"] for e in self.ends()])

    def test_grants_events_leave_the_flag_alone(self):
        s = self.server
        p = self.a5(idle=[B2C["signin_request"]])
        self.until(s.SIGNIN.waiting)
        self.drain()
        for o in ({"type": "grants", "agentDesktop": False, "foreground": False, "pending": None},
                  {"type": "grants", "agentDesktop": True, "foreground": False, "pending": None},
                  {"type": "grants", "agentDesktop": False, "foreground": False, "pending": None}):
            s.BRIDGE_EVENTS["grants"](p, o)
        self.assertTrue(s.SIGNIN.waiting())
        self.assertEqual([e for e in self.drain() if e["t"].startswith("signin")], [])

    def test_stop_all_closes_the_card_before_the_bridge_answers(self):
        s = self.server
        self.a5(idle=[B2C["signin_request"]])
        self.until(s.SIGNIN.waiting)
        seen, real = [], s.BRIDGE.ask_ack

        def ask(p, of, msg, **kw):
            seen.append((of, s.SIGNIN.waiting(), [e for e in self.drain() if e["t"] == "signin_end"]))
            return real(p, of, msg, **kw)
        with mock.patch.object(s.BRIDGE, "ask_ack", ask):
            r = s.stop_all(announce=False)
        self.assertEqual(r["ok"], True)
        [(of, waiting, ends)] = seen
        self.assertEqual((of, waiting), ("stop", False))
        self.assertEqual(ends, [{"t": "signin_end", "id": "s1", "outcome": "stopped"}])
        s.SIGNIN.on_request(s.BRIDGE.proc, B2C["signin_request"])           # a late request for the stopped card
        s.SIGNIN.on_lent(s.BRIDGE.proc, B2C["signin_lent"])
        self.assertFalse(s.SIGNIN.waiting())
        self.assertEqual([e for e in self.drain() if e["t"] == "signin"], [])

    def test_stop_hook_runs_even_with_no_bridge(self):
        s = self.server
        s.SIGNIN.card = {"id": "s1", "phase": "lent", "proc": None, "app": "", "title": "", "host": "unknown", "reason": ""}
        s.stop_all(announce=False)
        self.assertFalse(s.SIGNIN.waiting())

    def test_parts_desk_is_required_when_the_bridge_said_signin(self):
        s, word = self.server, self.server.STOP_WORDS["desk"]
        self.assertEqual(word, "the agent's desktop window")
        for parts, want in (({**stop_tests.PARTS, "desk": True}, []), ({**stop_tests.PARTS, "desk": False}, [word]),
                            (dict(stop_tests.PARTS), [word]), ({**stop_tests.PARTS, "desk": "yes"}, [word])):
            for shown in (False, True):
                with self.subTest(parts=parts, shown=shown):
                    self.a5(parts=parts, idle=[B2C["desk_state"]] if shown else [])
                    self.assertEqual(s.stop_all(announce=False)["failed"], want)
                    self.bridge.close()

    def test_missing_desk_is_fine_without_signin(self):
        s = self.server
        self.start(grants=True, ack=True, log=str(self.log), ack_fields={"stop": {"parts": stop_tests.PARTS, "forced": 0}})
        self.assertEqual(s.stop_all(announce=False)["failed"], [])
        self.assertEqual(s.stop_failed({"parts": {**stop_tests.PARTS, "desk": False}}, s.BRIDGE.proc), [s.STOP_WORDS["desk"]])

    def test_one_caller_of_the_bridge_stop_message(self):
        src = Path(self.server.__file__).read_text()
        self.assertEqual(src.count('"type": "stop"'), 1)
        start = src.index("def stop_all(")
        self.assertTrue(start < src.index('"type": "stop"') < src.index("\ndef ", start + 1))

    def test_a_retired_bridge_gone_leaves_the_newer_card(self):
        s = self.server
        a = self.a5()
        with self.bridge.lock:
            self.bridge.proc = None
        b = self.a5(idle=[B2C["signin_request"]])
        self.until(s.SIGNIN.waiting)
        self.drain()
        s.SIGNIN.gone(a)
        self.assertTrue(s.SIGNIN.waiting())
        self.assertEqual(self.ends(), [])
        s.SIGNIN.gone(b)
        self.assertFalse(s.SIGNIN.waiting())
        self.assertEqual(self.ends(), [{"t": "signin_end", "id": "s1", "outcome": "the Nixi bridge stopped"}])

    def test_reconnect_replays_the_card_in_its_phase(self):
        s = self.server
        p = self.a5(idle=[B2C["signin_request"]])
        self.until(s.SIGNIN.waiting)
        self.assertEqual([e["phase"] for e in s.SIGNIN.card_events()], ["ask"])
        s.SIGNIN.on_lent(p, B2C["signin_lent"])
        [ev] = s.SIGNIN.card_events()
        self.assertEqual((ev["t"], ev["id"], ev["phase"], ev["host"]), ("signin", "s1", "lent", "accounts.example.com"))
        with mock.patch.object(s, "held_reason", return_value="meeting"):
            self.assertEqual(s.SIGNIN.card_events()[0]["hold"], "meeting")
        src = Path(s.__file__).read_text()
        self.assertIn("for ev in SIGNIN.card_events():", src)
        s.SIGNIN.on_end(p, B2C["signin_end"])
        self.assertEqual(s.SIGNIN.card_events(), [])


class DocsWordingTest(unittest.TestCase):
    """README.md and SECURITY.md say what A5 does and never claim more than Nixi's brokered tools (#195, D11)."""
    ROOT = Path(__file__).resolve().parent.parent
    OVERCLAIM = re.compile(r"your screen is safe|no agent can|nothing can|always protected|does not see what you type|"
                           r"\b(?:cannot|can't|can not|never)\b[^.\n]*\boutside\b", re.I)

    def test_the_three_claims_are_in_both_files(self):
        for rel in ("README.md", "SECURITY.md"):
            t = (self.ROOT / rel).read_text()
            self.assertIn("Nixi does not see them", t, rel)
            self.assertIn("`foreground` grant", t, rel)
            self.assertIn("Each sign-in asks once", t, rel)
        t = (self.ROOT / "SECURITY.md").read_text()
        for claim in ("cover only Nixi's brokered tools", "can still run `omarchy agent` outside this flow",
                      "screenshot and accessibility tools", "at most 2000 characters, and keeps none", "skips password and other secret fields",
                      "typed into an ordinary field",
                      "hostname for your eyes only"):
            self.assertIn(claim, t)

    def test_no_line_claims_more_than_the_brokered_tools(self):
        for rel in ("README.md", "SECURITY.md"):
            for n, line in enumerate((self.ROOT / rel).read_text().splitlines(), 1):
                self.assertIsNone(self.OVERCLAIM.search(line), f"{rel}:{n}: {line[:120]}")

    def test_the_wording_check_catches_an_overclaim(self):
        for bad in ("The agent cannot act outside the brokered tools.", "Your screen is safe.", "No agent can see it.",
                    "Nixi does not see what you type."):
            self.assertIsNotNone(self.OVERCLAIM.search(bad), bad)
        self.assertIsNone(self.OVERCLAIM.search("At Mechanic, a shell can still run `omarchy agent` outside this flow."))
