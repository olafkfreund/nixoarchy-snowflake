"""#214: the companion reads and changes desktop-agent settings through the bridge."""

import json
import signal
import sys
import threading
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv  # imports server under a temp HOME and nixi_env runtime


FAKE_BRIDGE = """
import json
import os
import sys
import time
from pathlib import Path

fixture, log = map(Path, sys.argv[1:])
ready = json.loads(fixture.read_text())

def emit(**event):
    print(json.dumps(event), flush=True)

emit(type="ready", **ready)
for line in sys.stdin:
    msg = json.loads(line)
    if msg["type"] == "close":
        break
    with log.open("a") as out:
        out.write(line)
    if msg["type"] == "prompt":
        emit(type="settings", desktopAgents={"installed": ["ai-mirror"], "enabled": []})
        emit(type="done")
    elif msg["type"] == "desktopAgents":
        enabled = msg["enabled"]
        if enabled == ["ai-mirror"]:
            emit(type="ack", of="desktopAgents", ok=False, message="fixture refused")
        elif enabled == ["omarchy"]:
            os.close(0); os.close(1); time.sleep(30)   # pipes gone, still alive until Bridge.close() sends SIGTERM (#227)
        elif enabled == ["omarchy", "ai-mirror"]:
            emit(type="fatal", message="fixture fatal")
        elif enabled == ["ai-mirror", "omarchy"]:
            time.sleep(2)
            break
        else:
            state = {"installed": ["ai-mirror", "omarchy"], "enabled": ["ai-mirror"]}
            fixture.write_text(json.dumps({"desktopAgents": state}))
            emit(type="ack", of="desktopAgents", ok=True, desktopAgents=state)
"""

INITIAL = {"installed": ["ai-mirror"], "enabled": ["ai-mirror"]}
RESOLVED = {"installed": ["ai-mirror", "omarchy"], "enabled": ["ai-mirror"]}


class DesktopAgentsTest(_ServerEnv):
    def setUp(self):
        s = self.server
        root = Path(self.tmp)
        script = root / "fake_bridge.py"
        script.write_text(FAKE_BRIDGE)
        self.fixture = root / "bridge-state.json"
        self.log = root / "bridge.log"
        self.log.unlink(missing_ok=True)
        self.fixture.write_text(json.dumps({"desktopAgents": INITIAL}))
        for target, name, option in (
            (s, "BRIDGED", {"new": True}),
            (s, "NIXI_BRIDGE", {"new": json.dumps([sys.executable, "-I", str(script), str(self.fixture), str(self.log)])}),
            (s, "nixi_conf", {"return_value": {}}),
            (s, "eleven_voices", {"return_value": ([], "")}),
            (s.eleven, "has_key", {"return_value": False}),
            (s.quick, "projects", {"return_value": {}}),
            (s.ST, "cwd", {"new": str(root)}),
            (s.ST, "stopped", {"new": False}),
            (s.Wake, "ensure", {}),
            (s, "save_config", {}),
            (s, "stages_off", {}),
        ):
            patch = mock.patch.object(target, name, **option)
            patch.start()
            self.addCleanup(patch.stop)
        self.new_bridge()

    def new_bridge(self):
        s = self.server
        bridge = s.Bridge()
        patch = mock.patch.object(s, "BRIDGE", bridge)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(bridge.close)
        return bridge

    def start(self):
        p = self.server.BRIDGE.start()
        for stream in (p.stdout, p.stderr, p.stdin):
            self.addCleanup(stream.close)
        self.addCleanup(self.server.BRIDGE.close)
        return p

    def post(self, body):
        s = self.server
        handler = s.Handler.__new__(s.Handler)
        handler.path = "/api/settings"
        handler.headers = {"Host": "localhost", "X-Nixi-Token": s.TOKEN}
        with mock.patch.object(handler, "_body", return_value=json.dumps(body).encode()), \
             mock.patch.object(handler, "_json", side_effect=lambda obj, code=200: (code, obj)):
            return handler.do_POST()

    def change(self, enabled):
        return self.post({"desktop_agents": enabled})

    def state(self):
        return self.server.state_info()["desktop_agents"]

    def test_ready_filters_enum_and_close_clears_state(self):
        self.fixture.write_text(json.dumps({"desktopAgents": {
            "installed": ["ai-mirror", "unknown", {"name": "omarchy"}], "enabled": ["ai-mirror", False],
        }}))
        self.assertIsNone(self.state())
        self.start()
        self.assertEqual(self.state(), INITIAL)
        self.server.BRIDGE.close()
        self.assertIsNone(self.state())

    def test_malformed_ready_gives_no_state(self):
        self.fixture.write_text(json.dumps({"desktopAgents": {"installed": ["ai-mirror"], "enabled": "ai-mirror"}}))
        self.start()
        self.assertIsNone(self.state())

    def test_ack_is_authoritative_and_ready_recovers_it_after_restart(self):
        s = self.server
        self.start()
        code, body = self.change([])
        self.assertEqual(code, 200, body)
        self.assertEqual(body, s.state_info())
        self.assertEqual(body["desktop_agents"], RESOLVED)
        self.assertEqual([json.loads(line) for line in self.log.read_text().splitlines()],
                         [{"type": "desktopAgents", "enabled": []}])
        s.save_config.assert_not_called()
        s.BRIDGE.close()
        self.new_bridge()
        self.assertIsNone(self.state())
        self.start()
        self.assertEqual(self.state(), RESOLVED)

    def test_bad_bodies_have_no_side_effects(self):
        s = self.server
        self.start()
        with mock.patch.object(s.BRIDGE, "send", wraps=s.BRIDGE.send) as send:
            for body in [{"desktop_agents": value} for value in
                         ("ai-mirror", ["unknown"], "false", ["false"], [["ai-mirror"]], [None], [1], [False], [{}])] + [
                             {"desktop_agents": [], "answer_stages": False},
                             {"desktop_agents": [], "look_preset": "undo"},
                         ]:
                with self.subTest(body=body):
                    self.assertEqual(self.post(body)[0], 400)
            send.assert_not_called()
        s.stages_off.assert_not_called()
        s.save_config.assert_not_called()
        s.Wake.ensure.assert_not_called()

    def test_no_running_bridge_is_never_started(self):
        with mock.patch.object(self.server.BRIDGE, "start", side_effect=AssertionError("unexpected start")) as start:
            code, body = self.change([])
        self.assertEqual(code, 409)
        self.assertIn("Nixi isn't running", body["error"])
        start.assert_not_called()

    def test_old_bridge_is_left_running_and_gets_no_message(self):
        self.fixture.write_text("{}")
        p = self.start()
        with mock.patch.object(self.server.BRIDGE, "send", wraps=self.server.BRIDGE.send) as send:
            code, body = self.change([])
        self.assertEqual(code, 409)
        self.assertIn("update Nixi", body["error"])
        self.assertIsNone(self.state())
        send.assert_not_called()
        self.assertIsNone(p.poll())

    def test_busy_turn_refuses_the_request(self):
        self.start()
        with self.server.ST.lock, mock.patch.object(self.server.BRIDGE, "send") as send:
            code, body = self.change([])
        self.assertEqual(code, 409)
        self.assertIn("still working on the last one", body["error"])
        send.assert_not_called()

    def test_negative_ack_releases_lock_and_keeps_bridge_alive(self):
        p = self.start()
        code, body = self.change(["ai-mirror"])
        self.assertGreaterEqual(code, 400)
        self.assertIn("fixture refused", body["error"])
        self.assertIsNone(p.poll())
        self.assertEqual(self.change([])[0], 200)

    def test_eof_and_fatal_release_lock_and_clear_state(self):
        for enabled in (["omarchy"], ["omarchy", "ai-mirror"]):
            with self.subTest(enabled=enabled):
                p = self.start()
                code, body = self.change(enabled)
                self.assertGreaterEqual(code, 400, body)
                self.assertIsNone(self.state())
                self.assertTrue(p.stdin.closed, "the retired bridge's stdin is closed (#227)")
                if enabled == ["omarchy"]:              # retired by close()'s SIGTERM, not the 10 s watchdog's kill
                    self.assertEqual(p.returncode, -signal.SIGTERM)
                else:
                    self.assertIn("fixture fatal", json.dumps(body))
                self.assertIn("Nixi isn't running", self.change([])[1]["error"])

    def test_close_after_the_child_exited_closes_stdin(self):
        """#227: a write that failed on a dead child leaves its line buffered; close() still closes stdin."""
        s = self.server
        p = self.start()
        p.kill()
        p.wait(5)
        with self.assertRaises(BrokenPipeError):         # the failed write leaves its line buffered
            p.stdin.write('{"type":"cancel"}\n')
            p.stdin.flush()
        s.BRIDGE.close()
        self.assertTrue(p.stdin.closed)
        p.stdin.close()                                  # a later close (or GC) has nothing left to flush

    def test_timeout_is_armed_before_send_and_releases_lock(self):
        s = self.server
        p = self.start()
        timer = threading.Timer
        timers = []
        send = s.BRIDGE.send
        armed = []

        def short_timer(seconds, callback):
            self.assertEqual(seconds, 10)
            deadline = timer(0.2, callback)
            timers.append(deadline)
            return deadline

        def check_send(message):
            armed.append(bool(timers) and timers[0].is_alive())
            return send(message)

        with mock.patch.object(s.threading, "Timer", side_effect=short_timer), \
             mock.patch.object(s.BRIDGE, "send", side_effect=check_send):
            code, body = self.change(["ai-mirror", "omarchy"])
        self.assertEqual(armed, [True])
        self.assertGreaterEqual(code, 400, body)
        self.assertLess(p.wait(timeout=1), 0)
        self.assertIsNone(self.state())
        self.assertIn("Nixi isn't running", self.change([])[1]["error"])

    def test_turn_reader_refreshes_state_from_settings(self):
        s = self.server
        self.start()
        emit = mock.Mock()
        with s.ST.lock, mock.patch.object(s, "location", return_value={"chosen": False}), \
             mock.patch.object(s, "stages_on", return_value=False), mock.patch.object(s.Plug, "agent_lines", return_value=""):
            s.run_bridge("hello", emit)
        emit.assert_any_call(t="result", text="", is_error=False)
        self.assertEqual(self.state(), {"installed": ["ai-mirror"], "enabled": []})
