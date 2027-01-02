import contextlib
import io
import json
import os
import signal
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv


class BridgeFixture(_ServerEnv):
    def setUp(self):
        s = self.server
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.tmp)))
        self.config, self.starts, self.log, self.gate = (self.folder / n for n in ("config", "starts", "stdin", "gate"))
        self.configure()
        self.bridge = self.enterContext(mock.patch.object(s, "BRIDGE", s.Bridge()))
        argv = [sys.executable, str(Path(__file__).with_name("fake_grant_bridge.py")), str(self.config)]
        self.enterContext(mock.patch.multiple(s, BRIDGED=True, NIXI_BRIDGE=json.dumps(argv),
                                             location=lambda: {"chosen": False}))
        self.enterContext(mock.patch.multiple(s.ST, cwd=str(self.folder), stopped=False, holds=None, stage_run=None))
        self.enterContext(mock.patch.dict(s.CFG, answer_stages=False, nixi_lean=False, barge_in=False))
        self.enterContext(mock.patch.object(s.Wake, "asleep", False))
        self.enterContext(mock.patch.object(s.Desk, "locked", return_value=False))
        self.enterContext(mock.patch.object(s, "Ambient"))
        self.enterContext(mock.patch.object(s, "BUS"))
        self.addCleanup(self.bridge.close)

    def configure(self, **fields):
        self.config.write_text(json.dumps({"starts": str(self.starts), "log": str(self.log), **fields}))

    @staticmethod
    def lines(path):
        return path.read_text().splitlines() if path.exists() else []

    def messages(self):
        return [json.loads(line)["type"] for line in self.lines(self.log)]

    def until(self, check):
        deadline = time.monotonic() + 4
        while not check():
            self.assertLess(time.monotonic(), deadline, "timed out waiting for the fake bridge")
            time.sleep(0.01)

    def background(self, fn):
        result = []

        def run():
            try:
                result.append(fn())
            except Exception as e:
                result.append(e)

        t = threading.Thread(target=run, daemon=True)
        t.start()
        return t, result

    def joined(self, task):
        t, result = task
        t.join(4)
        self.assertFalse(t.is_alive(), "bridge caller was still waiting")
        return result[0]

    def post(self, path, **body):
        s = self.server
        h = s.Handler.__new__(s.Handler)
        h.path, h.headers = "/api/" + path, {"Host": "127.0.0.1", "X-Nixi-Token": s.TOKEN}
        h._body = lambda: json.dumps(body).encode()
        h._json = lambda reply, status=200: (reply, status)
        h.events = lambda: "connected"
        return h.do_POST()

    def question(self):
        events = []
        self.server.run_bridge("hello", lambda **event: events.append(event))
        return events


class EarlyBridgeTest(BridgeFixture):
    def test_two_callers_wait_for_one_ready_process(self):
        self.configure(ready_gate=str(self.gate), ready={"images": True})
        first = self.background(self.bridge.start)
        try:
            self.until(lambda: self.lines(self.starts))
            with mock.patch.object(self.bridge, "env", wraps=self.bridge.env) as env:
                second = self.background(self.bridge.start)
                second[0].join(0.2)
                self.assertTrue(second[0].is_alive(), "the second caller returned before ready")
                env.assert_not_called()
        finally:
            self.gate.touch()
            p = self.joined(first)
        self.assertIs(self.joined(second), p)
        self.assertEqual(len(self.lines(self.starts)), 1)
        self.assertIs(self.bridge.images, True)

    def test_inherited_stdout_cannot_hold_either_caller(self):
        child = self.folder / "child"
        self.configure(ready_gate=str(self.gate), detached=str(child))
        timer = threading.Timer
        with mock.patch.object(self.server.Bridge, "READY_TIMEOUT", 0.3, create=True), \
                mock.patch.object(threading, "Timer", side_effect=lambda _, fn: timer(0.3, fn)):
            first = self.background(self.bridge.start)
            self.until(lambda: self.lines(child))
            first_pid = self.lines(child)[0]
            second = self.background(self.bridge.start)
            try:
                first[0].join(1.5)
                self.assertFalse(first[0].is_alive(), "stdout held open past the startup timeout")
                self.assertIsInstance(first[1][0], OSError)
                self.assertIsInstance(self.joined(second), OSError)
            finally:
                # This child deliberately lives outside the fake bridge's process group.
                for pid in {first_pid, *self.lines(child)}:
                    with contextlib.suppress(ProcessLookupError):
                        os.kill(int(pid), signal.SIGKILL)
                self.gate.touch()
                first[0].join(4)
                second[0].join(4)

    def test_new_retires_the_start_before_publish_or_ready(self):
        s = self.server
        for published in (False, True):
            with self.subTest(published=published):
                self.bridge.close()
                self.starts.unlink(missing_ok=True)
                self.gate.unlink(missing_ok=True)
                self.configure(ready_gate=str(self.gate), ready={"images": True})
                entered, release = threading.Event(), threading.Event()
                popen = s.subprocess.Popen

                def spawn(*args, **kwargs):
                    p = popen(*args, **kwargs)
                    if not entered.is_set():
                        self.until(lambda: self.lines(self.starts))
                        entered.set()
                        release.wait(5)
                    return p

                with mock.patch.object(s.subprocess, "Popen", side_effect=popen if published else spawn), \
                        mock.patch.multiple(s.ST, fresh=lambda: None, save=lambda: None), \
                        mock.patch.object(s, "state_info", return_value={}):
                    start = self.background(self.bridge.start)
                    try:
                        self.until(lambda: self.lines(self.starts) if published else entered.is_set())
                        original = self.bridge.proc
                        new = self.background(lambda: self.post("new"))
                        self.until(lambda: self.bridge.proc is None)
                        self.gate.touch()
                        self.assertEqual(self.joined(new), ({}, 200))
                    finally:
                        release.set()
                        self.gate.touch()
                    p = self.joined(start)
                    self.assertEqual(len(self.lines(self.starts)), 2)
                    self.assertIsNot(p, original)
                    self.assertIs(self.bridge.proc, p)
                    self.assertIs(self.bridge.images, True)
                self.bridge.close()

    def wake(self):
        s = self.server
        with mock.patch.multiple(s.Wake, speaking=lambda: False, controlled=lambda: False,
                                 paused=lambda: False, in_window=lambda _: False), \
                mock.patch.multiple(s.Ambient, meeting=False, phone_call=False), \
                mock.patch.multiple(s, speech_seconds=lambda _: 1, transcribe_pcm=lambda *a, **kw: "Hey Nixi",
                                    media_playing=lambda: False), \
                mock.patch.object(s.FLOOR, "floor_overlaps", return_value=False), \
                mock.patch.object(s.WaVoice, "overlaps", return_value=False), mock.patch.object(s.MicAuto, "learn"):
            s.Wake.check(b"", False, False, s.Wake.follow_gen, s.Wake.clip_gen, time.monotonic())

    def wait_warm(self):
        self.until(lambda: self.bridge.warming is False)

    def test_connect_show_and_wake_without_a_prompt(self):
        for trigger in (lambda: self.post("events"), lambda: self.post("sleep", on=False), self.wake):
            with self.subTest(trigger=trigger):
                self.starts.unlink(missing_ok=True)
                self.log.unlink(missing_ok=True)
                trigger()
                self.until(lambda: self.lines(self.starts))
                self.wait_warm()
                self.assertEqual(len(self.lines(self.starts)), 1)
                self.assertEqual(self.messages(), [])
                self.bridge.close()

    def test_show_replies_while_lock_check_and_start_are_held(self):
        s = self.server
        entered, unlock = threading.Event(), threading.Event()
        self.configure(ready_gate=str(self.gate))

        def locked():
            entered.set()
            unlock.wait(5)
            return False

        with mock.patch.object(s.Desk, "locked", side_effect=locked) as check:
            try:
                self.assertEqual(self.joined(self.background(lambda: self.post("sleep", on=False))),
                                 ({"ok": True, "asleep": False}, 200))
                self.assertTrue(entered.wait(1), "show did not check the lock in the background")
                self.wake()
                unlock.set()
                self.until(lambda: self.lines(self.starts))
                self.assertEqual(self.post("sleep", on=False), ({"ok": True, "asleep": False}, 200))
            finally:
                unlock.set()
                self.gate.touch()
            self.wait_warm()
            check.assert_called_once()
        self.assertEqual(len(self.lines(self.starts)), 1)
        self.assertEqual(self.messages(), [])

    def test_ineligible_warm_starts_do_not_launch(self):
        s = self.server
        for bridged, hidden, locked in ((False, False, False), (True, True, False),
                                        (True, False, True), (True, False, None)):
            with self.subTest(bridged=bridged, hidden=hidden, locked=locked), \
                    mock.patch.object(s, "BRIDGED", bridged), mock.patch.object(s.Wake, "asleep", hidden), \
                    mock.patch.object(s.Desk, "locked", return_value=locked):
                self.post("events")
                self.wait_warm()
                self.assertEqual(self.lines(self.starts), [])

    def test_warm_failures_are_silent_and_only_warm_retries_wait(self):
        s = self.server
        now = time.monotonic()
        for fatal in (True, False):
            with self.subTest(fatal=fatal), mock.patch.object(s.Bridge, "READY_TIMEOUT", 0.2, create=True):
                self.starts.unlink(missing_ok=True)
                self.configure(**({"startup": {"type": "fatal", "message": "fake fault"}} if fatal else
                                  {"ready_gate": str(self.gate)}))
                s.BUS.pub.reset_mock()
                now += 61
                with mock.patch.object(s, "time", wraps=time) as clock, \
                        contextlib.redirect_stderr(io.StringIO()) as log:
                    clock.monotonic.side_effect = lambda: now
                    self.post("events")
                    self.wait_warm()
                    self.assertEqual(len(self.lines(self.starts)), 1)
                    self.assertIn("[bridge] OSError", log.getvalue())
                    self.assertNotIn("fake fault", log.getvalue())
                    s.BUS.pub.assert_not_called()
                    now += 59
                    self.post("events")
                    self.assertEqual(len(self.lines(self.starts)), 1)
                    self.assertEqual(self.question()[-1]["t"], "error")
                    self.assertEqual(len(self.lines(self.starts)), 2)
                    now += 2
                    self.post("events")
                    self.wait_warm()
                    self.assertEqual(len(self.lines(self.starts)), 3)

    def test_stop_during_start_success_or_failure(self):
        s = self.server
        for published in (False, True):
            for fatal in (False, True):
                with self.subTest(published=published, fatal=fatal):
                    s.ST.stopped = False
                    self.log.unlink(missing_ok=True)
                    self.starts.unlink(missing_ok=True)
                    self.gate.unlink(missing_ok=True)
                    self.configure(ready_gate=str(self.gate), **(
                        {"startup": {"type": "fatal", "message": "fake fault"}} if fatal else {}))
                    entered, release = threading.Event(), threading.Event()
                    env = self.bridge.env

                    def environment():
                        entered.set()
                        release.wait(5)
                        return env()

                    with mock.patch.object(self.bridge, "env", side_effect=env if published else environment):
                        question = self.background(self.question)
                        try:
                            self.until(lambda: self.lines(self.starts) if published else entered.is_set())
                            s.stop_proc()
                        finally:
                            release.set()
                            self.gate.touch()
                        events = self.joined(question)
                    self.bridge.close()
                    self.assertEqual(events, [{"t": "stopped"}])
                    self.assertNotIn("prompt", self.messages())

    def test_choice_changes_only_before_the_first_prompt(self):
        s = self.server
        for key, old, new in (("agent", "claude", "codex"), ("model", "small", "large"),
                              ("reasoningEffort", "low", "high"), ("lean", False, True),
                              ("folder", str(self.folder), str(self.folder / "other"))):
            with self.subTest(key=key):
                self.bridge.close()
                conf = {"agent": "claude"}

                def choose(value):
                    if key == "lean":
                        s.CFG["nixi_lean"] = value
                    elif key == "folder":
                        os.environ["NIXI_CWD"] = value
                    else:
                        conf[key] = value

                with mock.patch.object(s, "nixi_conf", side_effect=lambda: conf), \
                        mock.patch.dict(s.CFG), mock.patch.dict(os.environ):
                    choose(old)
                    first = self.bridge.start()
                    choose(new)
                    self.assertEqual(self.question()[-1]["t"], "result")
                    second = self.bridge.proc
                    self.assertIsNot(first, second)
                    choose(old)
                    self.assertEqual(self.question()[-1]["t"], "result")
                    self.assertIs(self.bridge.proc, second)

    def test_a_picture_question_keeps_the_bridge_it_asked(self):
        s = self.server
        conf = {"agent": "claude", "model": "small"}
        with mock.patch.object(s, "nixi_conf", side_effect=lambda: conf):
            first = self.bridge.start()
            conf["model"] = "large"                       # while the picture card was open
            self.assertIs(self.bridge.start(keep=first), first)
            self.assertIsNot(self.bridge.start(), first)

    def test_a_stale_connector_list_does_not_replace_a_bridge(self):
        s = self.server
        deny = ["mcp__other"]
        with mock.patch.object(s, "nixi_conf", return_value={"agent": "claude", "trust": "mechanic"}), \
                mock.patch.dict(s.CFG, nixi_lean=True, connectors=["mail"]), \
                mock.patch.object(s, "mcp_deny", side_effect=lambda *_: deny):
            deny = None
            strict = self.bridge.start()
            self.assertIs(self.bridge.start(), strict)
            deny = ["mcp__other"]                         # the list has arrived: once more, with the connectors
            known = self.bridge.start()
            self.assertIsNot(known, strict)
            deny = None                                   # an hour later it is stale
            self.assertIs(self.bridge.start(), known)
            s.CFG["connectors"] = ["calendar"]
            self.assertIsNot(self.bridge.start(), known)

    def test_a_hidden_page_that_reconnects_starts_nothing(self):
        self.post("events", hidden=True)
        self.assertTrue(self.server.Wake.asleep)
        self.wait_warm()
        self.assertEqual(self.lines(self.starts), [])

    def test_first_event_timing(self):
        self.configure(turn_delay=0.12, turn=[{"type": "text", "text": "hi"}, {"type": "done"}])
        with contextlib.redirect_stderr(io.StringIO()) as log:
            self.question()
            self.question()
        lines = [line for line in log.getvalue().splitlines() if line.startswith("[bridge] first event after ")]
        self.assertEqual(len(lines), 2)
        for line, suffix in zip(lines, ("started for this question", "already running")):
            self.assertGreaterEqual(int(line.split()[4]), 100)
            self.assertTrue(line.endswith(f"({suffix})"))

    def test_first_event_can_be_handled_outside_the_turn_queue(self):
        noticed = threading.Event()
        self.configure(on={"prompt": [{"type": "desk_state"}]}, turn_delay=0.6)
        with mock.patch.dict(self.server.BRIDGE_EVENTS, desk_state=lambda p, o: noticed.set()), \
                contextlib.redirect_stderr(io.StringIO()) as log:
            question = self.background(self.question)
            try:
                self.assertTrue(noticed.wait(4))
                self.assertIn("[bridge] first event after ", log.getvalue())
            finally:
                self.joined(question)
