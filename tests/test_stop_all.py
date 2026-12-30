"""#253 step 6: stop_all, the one Stop behind the mark, the bar, the menu, Settings, the window's cancel and the voice."""

import io
import json
import os
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
from unittest import mock

import test_grant_reader as gr                   # (a module, so its test classes are not collected here)

PARTS = {"grants": True, "calls": True, "browser": True, "turn": True}
BACK = "Control is back with you."
HINT = "Press Super, Shift and Escape."
MIRROR = """#!{python}
import json, sys, time
from pathlib import Path
here = Path(sys.argv[0]).parent
conf = json.loads((here / "mirror.json").read_text())
with open(here / "mirror.log", "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
if sys.argv[1:] == ["status"]:
    print(json.dumps({{"owner": "off" if (here / "off").exists() else conf.get("owner", "agent")}}))
elif sys.argv[1:] == ["control", "off"]:
    time.sleep(conf.get("delay", 0))
    if conf.get("remember"):
        (here / "off").touch()
    print(json.dumps({{"owner": "off"}}))
    sys.exit(conf.get("exit", 0))
"""


class StopBase(gr.FakeBridgeTest):
    """The fake bridge, and a PATH that holds only `sleep` (for the fake's grandchild) and, when a test asks, a fake ai-mirror."""

    def setUp(self):
        super().setUp()
        s = self.server
        s.GRANTS.__init__()
        self.addCleanup(s.GRANTS.__init__)
        self.enterContext(mock.patch.object(s, "held_reason", return_value=None))
        self.enterContext(mock.patch.object(s.Wake, "asleep", False))
        self.enterContext(mock.patch.multiple(s.ST, cam_turn=False, cam_proc=None, proc=None))
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        (self.bin / "sleep").symlink_to(shutil.which("sleep"))
        self.enterContext(mock.patch.dict(os.environ, PATH=str(self.bin)))       # never the live ai-mirror
        self.log = self.dir / "stdin.log"
        self.q = self.bus()

    def mirror(self, **conf):
        (self.bin / "mirror.json").write_text(json.dumps(conf))
        path = self.bin / "ai-mirror"
        path.write_text(MIRROR.format(python=sys.executable))
        path.chmod(0o755)

    def mirror_log(self):
        path = self.bin / "mirror.log"
        return path.read_text().splitlines() if path.exists() else []

    def grants(self, parts=PARTS, **conf):
        return self.start(grants=True, ack=True, log=str(self.log), ack_fields={"stop": {"parts": parts, "forced": 0}}, **conf)

    def lines(self, ty):
        return [o for o in map(json.loads, self.log.read_text().splitlines()) if o.get("type") == ty] if self.log.exists() else []

    def failed_for(self, ack):
        return self.server.stop_failed(ack, mock.Mock(caps={"grants": True}))

    def bus_types(self):
        out = []
        while not self.q.empty():
            out.append(self.q.get_nowait().get("t"))
        return out


class StopTest(StopBase):

    # ---- the report
    def test_all_parts_true_is_back_with_you(self):
        self.grants()
        r = self.server.stop_all()
        self.assertEqual(r, {"ok": True, "say": BACK, "failed": [], "forced": 0})
        self.assertIsNotNone(self.bridge.proc)                   # an answered stop leaves the bridge running
        self.assertEqual(len(self.lines("stop")), 1)

    def test_each_known_part_false_or_missing_fails_by_name(self):
        words = self.server.STOP_WORDS
        for name in ("grants", "calls", "browser", "turn"):
            for parts in ({**PARTS, name: False}, {k: v for k, v in PARTS.items() if k != name}):
                with self.subTest(name=name, parts=parts):
                    self.assertEqual(self.failed_for({"ok": True, "parts": parts, "forced": 0}), [words[name]])
        self.grants(parts={**PARTS, "calls": False})
        r = self.server.stop_all()
        self.assertFalse(r["ok"])
        self.assertIn("Omarchy actions", r["say"])
        self.assertIn(HINT, r["say"])
        self.assertNotIn("back with you", r["say"])

    def test_top_level_ok_is_never_read(self):
        self.assertEqual(self.failed_for({"ok": True, "parts": {**PARTS, "turn": False}}), ["the running task"])

    def test_forced_counts_only_as_an_int(self):
        self.assertEqual(self.failed_for({"parts": PARTS, "forced": 1}), ["a call that had to be killed"])
        for forced in (True, "1", 0, -1, None, 1.0):
            with self.subTest(forced=forced):
                self.assertEqual(self.failed_for({"parts": PARTS, "forced": forced}), [])
        self.grants()
        with mock.patch.object(self.server.BRIDGE, "ask_ack", return_value={"type": "ack", "of": "stop", "parts": PARTS, "forced": 1}):
            r = self.server.stop_all()
        self.assertEqual((r["forced"], r["ok"]), (1, False))
        self.assertIn(HINT, r["say"])

    def test_unknown_parts(self):
        self.assertEqual(self.failed_for({"parts": {**PARTS, "desk": False}}), ["the agent's desktop window"])
        self.assertEqual(self.failed_for({"parts": {**PARTS, "desk": True, "future": "x"}}), [])
        self.assertEqual(self.failed_for({"parts": {**PARTS, "<b>" + "x" * 40: False}}), ["b" + "x" * 29])

    def test_parts_not_a_dict_fail_all_four(self):
        for parts in (None, [], "all", True):
            with self.subTest(parts=parts):
                self.assertEqual(len(self.failed_for({"parts": parts})), 4)

    def test_parts_required(self):
        s = self.server
        with mock.patch.dict(s.PARTS_REQUIRED, {"dummy": lambda p: True}):
            for value in (gr.ABSENT, "x", 1):
                with self.subTest(value=value):
                    parts = PARTS if value is gr.ABSENT else {**PARTS, "dummy": value}
                    self.assertEqual(self.failed_for({"parts": parts}), ["dummy"])
            self.assertEqual(self.failed_for({"parts": {**PARTS, "dummy": True}}), [])
        with mock.patch.dict(s.PARTS_REQUIRED, {"dummy": lambda p: False}):
            self.assertEqual(self.failed_for({"parts": PARTS}), [])
            self.assertEqual(self.failed_for({"parts": {**PARTS, "dummy": "x"}}), [])

    def test_stop_hooks_each_run_once(self):
        calls = []

        def boom():
            raise RuntimeError("hook")
        with mock.patch.object(self.server, "STOP_HOOKS", [boom, lambda: calls.append(1)]):
            self.server.stop_all()
        self.assertEqual(calls, [1])

    # ---- ai-mirror
    def test_failed_revoke_names_ai_mirror(self):
        self.mirror(exit=1)
        r = self.server.stop_all()
        self.assertEqual(r["failed"], ["ai-mirror"])
        self.assertIn(HINT, r["say"])

    def test_no_ai_mirror_and_a_good_stop_is_back_with_you(self):
        self.grants()
        self.assertEqual(self.server.stop_all()["say"], BACK)

    def test_mirror_off_skips_the_revoke(self):
        self.mirror(owner="off")
        self.assertTrue(self.server.stop_all()["ok"])
        self.assertEqual(self.mirror_log(), ["status"])

    def test_revoke_and_bridge_stop_overlap(self):
        self.mirror(delay=1.5)
        self.grants()
        s = self.server
        orig = s.Bridge.ask_ack

        def slow(self_, p, of, msg, timeout=None, id=None):     # the bridge's ack comes 1.5 s late
            time.sleep(1.5)
            return orig(self_, p, of, msg, timeout=timeout, id=id)
        with mock.patch.object(s.Bridge, "ask_ack", slow):
            t0 = time.monotonic()
            r = s.stop_all()
        self.assertTrue(r["ok"], r)
        self.assertLess(time.monotonic() - t0, 2.5)
        self.assertIn("control off", self.mirror_log())

    # ---- the bridge
    def test_voice_and_button_together(self):
        """#280: a spoken "stop" while the Stop button's stop still runs."""
        s = self.server
        self.mirror(delay=0.5, remember=True)
        self.grants(idle=[{"type": "grants", "agentDesktop": True}])
        out, real = [], s.stop_all

        def stop(*a, **k):
            start = time.monotonic()
            out.append((real(*a, **k), start, time.monotonic()))
        with mock.patch.object(s, "stop_all", side_effect=stop), mock.patch.object(s.Wake, "stopping", None):
            button = threading.Thread(target=s.stop_all)
            button.start()
            time.sleep(0.2)
            s.Wake.stop_task()
            button.join(15)
            s.Wake.stopping.join(15)
        self.assertEqual([r["ok"] for r, *_ in out], [True, True])
        self.assertLess(max(start for _, start, _ in out), min(end for *_, end in out))     # they did overlap
        self.assertEqual(len(self.lines("stop")), 2)
        self.assertIsNone(self.bridge.proc.poll())
        self.assertEqual(s.Mirror.live_owner(), "off")

    def test_no_ack_kills_the_group_and_clears_the_grants(self):
        s = self.server
        path = self.dir / "child.pid"
        p = self.start(grants=True, grandchild=str(path), idle=[{"type": "grants", "agentDesktop": True},
                                                                  {"type": "grant_request", "id": "g1", "scope": "foreground"}])
        pid = int(path.read_text())
        self.addCleanup(gr.AckTest.kill_pid, pid)
        end = time.monotonic() + 2
        while "g1" not in s.GRANTS.cards and time.monotonic() < end:
            time.sleep(0.02)
        t0 = time.monotonic()
        r = s.stop_all()
        self.assertLess(time.monotonic() - t0, 4.0)
        self.assertEqual(r["failed"], [s.STOP_BRIDGE])
        self.assertIsNotNone(p.poll())
        self.assertTrue(gr.AckTest.gone_pid(self, pid))
        self.assertIsNone(self.bridge.proc)
        self.assertEqual(s.GRANTS.snapshot(), s.GRANTS_OFF)
        self.assertEqual(s.GRANTS.cards, {})
        self.assertIsNot(self.start(grants=True), p)            # the next start is a fresh process

    def _wait_gone(self, p):
        end = time.monotonic() + 2
        while not p.gone and time.monotonic() < end:
            time.sleep(0.02)
        self.assertTrue(p.gone)

    def test_stop_after_a_fatal_ends_the_live_group(self):
        """Review F1: a fatal bridge that is still the live one gets its group killed, and its later events are not stored."""
        s = self.server
        path = self.dir / "child.pid"
        p = self.start(grants=True, grandchild=str(path), idle=[{"type": "fatal", "message": "stalled"},
                                                                  {"type": "grants", "agentDesktop": True},
                                                                  {"type": "grant_request", "id": "g9", "scope": "foreground"}])
        pid = int(path.read_text())
        self.addCleanup(gr.AckTest.kill_pid, pid)
        self._wait_gone(p)
        time.sleep(0.2)                                          # (the two events after the fatal are read)
        self.assertEqual(s.GRANTS.snapshot(), s.GRANTS_OFF)
        self.assertEqual(s.GRANTS.cards, {})
        self.assertIs(self.bridge.proc, p)
        r = s.stop_all()
        self.assertEqual(r["failed"], [s.STOP_BRIDGE])
        self.assertTrue(gr.AckTest.gone_pid(self, pid))
        self.assertIsNone(self.bridge.proc)

    def test_fatal_in_place_of_the_ack_ends_the_group(self):
        s = self.server
        path = self.dir / "child.pid"
        p = self.start(grants=True, grandchild=str(path), on={"stop": [{"type": "fatal", "message": "x"}]})
        pid = int(path.read_text())
        self.addCleanup(gr.AckTest.kill_pid, pid)
        r = s.stop_all()
        self.assertEqual(r["failed"], [s.STOP_BRIDGE])
        self.assertIsNotNone(p.poll())
        self.assertTrue(gr.AckTest.gone_pid(self, pid))

    def test_dead_leader_still_live_gets_its_group_killed(self):
        """Review F2: a leader that died before it was retired may leave a grandchild acting; Stop ends the group."""
        s = self.server
        path = self.dir / "child.pid"
        p = self.start(grants=True, grandchild=str(path))
        pid = int(path.read_text())
        self.addCleanup(gr.AckTest.kill_pid, pid)
        with mock.patch.object(p, "poll", return_value=0):       # (the leader reads as dead; still BRIDGE.proc)
            s.stop_all()
        self.assertTrue(gr.AckTest.gone_pid(self, pid))
        self.assertIsNone(self.bridge.proc)

    def test_no_session_starts_nothing(self):
        s = self.server
        with mock.patch.object(self.bridge, "start", side_effect=AssertionError("started")) as start, \
                mock.patch.object(s.subprocess, "Popen", side_effect=AssertionError("spawned")):
            self.assertEqual(s.stop_all(), {"ok": True, "say": BACK, "failed": [], "forced": 0})
        start.assert_not_called()

    def test_held_st_lock_does_not_block(self):
        self.grants()
        out = []
        with self.server.ST.lock:
            t = threading.Thread(target=lambda: out.append(self.server.stop_all()), daemon=True)
            t.start()
            t.join(5)
        self.assertEqual(out[0]["say"], BACK)

    def test_not_ready_yet_does_not_break(self):
        path = self.dir / "slow.json"
        path.write_text(json.dumps({"grants": True, "ready_delay": 1}))
        self.server.NIXI_BRIDGE = json.dumps([sys.executable, str(gr.FAKE), str(path)])
        threading.Thread(target=self.bridge.start, daemon=True).start()
        end = time.monotonic() + 0.9
        while self.bridge.proc is None and time.monotonic() < end:
            time.sleep(0.01)
        self.procs.append(self.bridge.proc)
        self.assertTrue(self.server.stop_all()["ok"])

    def test_second_stop_with_a_retired_bridge_returns_at_once(self):
        s = self.server
        p = self.start(grants=True)                              # never acks: a first Stop kills it
        self.assertFalse(s.stop_all()["ok"])
        self.bridge.proc = p                                     # a second Stop that read BRIDGE.proc before the first retired it
        try:
            t0 = time.monotonic()
            r = s.stop_all()
        finally:
            self.bridge.proc = None
        self.assertEqual(r["failed"], [])
        self.assertLess(time.monotonic() - t0, 1)

    def test_old_bridge_gets_one_cancel(self):
        s = self.server
        self.start(log=str(self.log))
        for _ in range(2):
            self.assertTrue(s.stop_all()["ok"])
        time.sleep(0.2)
        self.assertEqual(len(self.lines("cancel")), 2)            # one per Stop: stop_proc sends none of its own
        self.assertEqual(self.lines("stop"), [])

    def test_camera_turn_is_stopped_without_a_cancel_to_a_grants_bridge(self):
        s = self.server
        for grants, cancels in ((True, 0), (False, 1)):
            with self.subTest(grants=grants):
                self.log.unlink(missing_ok=True)
                self.grants() if grants else self.start(log=str(self.log))
                s.ST.stopped, s.ST.cam_turn = False, True
                s.stop_all()
                self.assertTrue(s.ST.stopped)
                time.sleep(0.2)
                self.assertEqual(len(self.lines("cancel")), cancels)
                self.bridge.close()
                s.ST.cam_turn = False

    def test_hung_old_bridge(self):
        s = self.server
        p = self.start(read_stdin=False)
        threading.Thread(target=self.bridge.send, args=({"type": "pad", "text": "x" * 400000},), daemon=True).start()
        time.sleep(0.2)
        t0 = time.monotonic()
        r = s.stop_all()
        self.assertLess(time.monotonic() - t0, 4.5)
        self.assertEqual(r["failed"], [s.STOP_BRIDGE])
        self.assertIsNotNone(p.poll())

    # ---- the turn
    def turn_in_thread(self):
        events, done = [], threading.Event()

        def run():
            self.server.run_bridge("hi", lambda **e: events.append(e))
            done.set()
        threading.Thread(target=run, daemon=True).start()
        end = time.monotonic() + 2
        while not any(e["t"] == "delta" for e in events) and time.monotonic() < end:
            time.sleep(0.01)
        return events, done

    def test_done_racing_the_stop_ends_the_turn_stopped(self):
        self.grants(turn=[{"type": "text", "text": "hi"}], on={"stop": [{"type": "done"}]})
        events, done = self.turn_in_thread()
        self.server.stop_all()
        self.assertTrue(done.wait(3))
        self.assertEqual(events[-1], {"t": "stopped"})

    def test_no_ack_kill_ends_the_turn_stopped(self):
        self.start(grants=True, turn=[{"type": "text", "text": "hi"}])
        events, done = self.turn_in_thread()
        self.server.stop_all()
        self.assertTrue(done.wait(3))
        self.assertEqual(events[-1], {"t": "stopped"})

    def test_stale_done_is_drained_before_a_prompt(self):
        p = self.start(grants=True, turn=[{"type": "text", "text": "hi"}, {"type": "done"}])
        p.q.put({"type": "done"})                                # a stopped turn's late done, left while idle
        self.assertEqual(self.run_turn()[-2:], [{"t": "delta", "text": "hi"}, {"t": "result", "text": "", "is_error": False}])

    def test_a_queued_fatal_survives_the_drain(self):
        p = self.start(grants=True)
        p.q.put({"type": "fatal", "message": "fixture fatal"})
        self.assertEqual(self.run_turn()[-1], {"t": "error", "text": "fixture fatal"})

    def test_idle_stop_then_a_normal_turn(self):
        s = self.server
        self.grants(on={"stop": [{"type": "done"}]}, turn=[{"type": "text", "text": "hi"}, {"type": "done"}])
        s.stop_all()
        time.sleep(0.2)                                          # the stop's done is now on p.q
        s.ST.stopped = False                                     # (the next ask resets it at turn start)
        self.assertEqual(self.run_turn()[-1], {"t": "result", "text": "", "is_error": False})


class EntryPointTest(StopBase):
    """The routes over real HTTP on the in-process Handler."""

    def setUp(self):
        super().setUp()
        s = self.server
        self.http = s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)

    def post(self, path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.http.server_port}{path}", data=json.dumps(body or {}).encode(),
                                     headers={"Content-Type": "application/json", "X-Nixi-Token": self.server.TOKEN})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def spy(self):
        s = self.server
        return self.enterContext(mock.patch.object(s, "stop_all", wraps=s.stop_all))

    def test_mirror_off_is_stop_all(self):
        spy = self.spy()
        self.grants()
        self.assertEqual(self.post("/api/mirror/off"), (200, {"ok": True, "say": BACK, "failed": [], "forced": 0}))
        spy.assert_called_once_with()

    def test_mirror_off_error_is_the_say(self):
        self.mirror(exit=1)
        code, r = self.post("/api/mirror/off")
        self.assertEqual((code, r["ok"]), (200, False))
        self.assertEqual(r["error"], r["say"])

    def test_hung_old_bridge_mirror_off_returns(self):
        self.start(read_stdin=False)
        threading.Thread(target=self.bridge.send, args=({"type": "pad", "text": "x" * 400000},), daemon=True).start()
        time.sleep(0.2)
        code, r = self.post("/api/mirror/off")
        self.assertEqual((code, r["failed"]), (200, [self.server.STOP_BRIDGE]))

    def test_api_stop_is_not_stop_all(self):
        spy = self.spy()
        self.grants()
        self.post("/api/stop")
        spy.assert_not_called()

    def voice(self):
        with mock.patch.object(self.server, "stages_on", return_value=False):
            return self.post("/api/quick", {"text": "take control back"})[1]

    def test_voice_shortcut_only_when_nothing_is_held(self):
        s = self.server
        spy = self.spy()
        self.assertEqual(self.voice()["say"], "No agent is controlling your screen through Nixi's tools.")
        spy.assert_not_called()
        self.grants(idle=[{"type": "grants", "agentDesktop": True}])
        end = time.monotonic() + 2
        while not s.GRANTS.snapshot()["agentDesktop"] and time.monotonic() < end:
            time.sleep(0.02)
        r = self.voice()
        self.assertEqual((r["say"], r["mood"]), (BACK, "happy"))
        spy.assert_called_once_with(announce=False)
        self.assertNotIn("stop_all", self.bus_types())

    def test_voice_with_a_turn_running_stops(self):
        spy = self.spy()
        with self.server.ST.lock:
            r = self.voice()
        spy.assert_called_once_with(announce=False)
        self.assertEqual(r["say"], BACK)

    def test_logs_carry_no_content(self):
        s = self.server
        err = self.enterContext(mock.patch("sys.stderr", new_callable=io.StringIO))
        self.start(grants=True, ack=True, idle=[{"type": "grant_request", "id": "g1", "scope": "foreground", "agent": "SENTINEL_AGENT"}],
                   ack_fields={"stop": {"ok": False, "parts": {**PARTS, "turn": False}, "reason": "SENTINEL_REASON",
                                         "message": "SENTINEL_MSG"}})
        end = time.monotonic() + 2
        while "g1" not in s.GRANTS.cards and time.monotonic() < end:
            time.sleep(0.02)
        self.post("/api/grant", {"id": "g1", "answer": "deny"})
        def hook():
            raise ValueError("SENTINEL_HOOK")
        with mock.patch.object(s, "STOP_HOOKS", [hook]):
            self.post("/api/mirror/off")
        self.assertIn("ValueError", err.getvalue())
        self.assertNotIn("SENTINEL", err.getvalue())
