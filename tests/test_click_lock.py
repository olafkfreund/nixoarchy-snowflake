"""#268: after the page's click key is locked, the page is told what is off, and can restart Nixi.
Nothing here starts the real launcher or stops a real agent: both are recorders from setUp on."""

import json
import os
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv

LAUNCHER = "/made-up/bin/nixi-companion"
LOCKED = {"t": "click_locked"}
REFUSED = {"t": "click_locked", "refused": True}
PENDING, STARTED, NOT_STARTED = ({"pending": True}, 409), ({"ok": True, "restart": True}, 200), ({"ok": True, "restart": False}, 200)


class ClickLock(_ServerEnv):
    def setUp(self):
        s = self.server
        self.events, self.order = [], []
        self.enterContext(mock.patch.object(s.BUS, "pub", side_effect=lambda **e: self.events.append(e)))
        self.popen = mock.Mock(side_effect=lambda *a, **k: self.order.append("launcher"))
        real = s.subprocess.Popen                              # state_info() asks real helpers; only the launcher is recorded
        self.enterContext(mock.patch.object(s.subprocess, "Popen", side_effect=lambda cmd, *a, **k: (
            self.popen if cmd[0] == LAUNCHER else real)(cmd, *a, **k)))
        self.stop_all = self.enterContext(mock.patch.object(s, "stop_all", side_effect=lambda **k: self.order.append("stop_all")))
        self.enterContext(mock.patch.object(s, "_launcher", return_value=LAUNCHER))
        self.enterContext(mock.patch.object(s.quick, "projects", return_value={}))
        self.enterContext(mock.patch.object(s, "AGENT_APPROVALS", s.AgentApprovals()))
        self.enterContext(mock.patch.dict(s.CLICK, claimed=False, spoiled=False))
        self.stoppable = self.enterContext(mock.patch.object(s, "_launcher_stops", return_value=True, create=True))

    def post(self, path, body=None, token=None, click=""):
        h = object.__new__(self.server.Handler)
        h.path = path
        h.headers = {"X-Nixi-Token": token or self.server.TOKEN, "X-Nixi-Click": click}
        h._host_ok = lambda: True
        h._body = lambda: json.dumps(body or {}).encode()
        h._json = mock.Mock()
        h.connection = None
        h.do_POST()
        args = h._json.call_args.args
        return args[0], args[1] if len(args) > 1 else 200

    def lock(self):
        self.server.CLICK.update(claimed=True, spoiled=True)

    def restart(self, **body):
        return self.post("/api/restart", body)

    def later(self, seconds):
        real = time.monotonic
        return mock.patch.object(self.server.time, "monotonic", lambda: real() + seconds)

    # ---- the flag and the event
    def test_a_second_key_request_locks_and_says_so(self):
        s = self.server
        self.assertEqual(self.post("/api/click-key"), ({"key": s.CLICK_KEY}, 200))
        self.assertFalse(s.state_info().get("click_locked"))
        self.assertEqual(self.post("/api/click-key")[1], 403)
        self.assertEqual([e for e in self.events if e["t"] == "note"], [])
        self.assertIn(LOCKED, self.events)
        self.assertTrue(s.state_info().get("click_locked"))
        self.restart()
        self.assertEqual(self.post("/api/click-key"), ({"error": "forbidden", "locked": True}, 403))
        self.assertFalse(s.click_ok(s.CLICK_KEY), "a restart request gives no key back")

    # ---- the restart
    def test_restart_starts_the_launcher_once(self):
        self.lock()
        self.assertEqual(self.restart(), STARTED)
        self.popen.assert_called_once()
        self.assertEqual(self.popen.call_args.args, ([LAUNCHER, "restart"],))
        self.assertIs(self.popen.call_args.kwargs["start_new_session"], True)
        self.stop_all.assert_not_called()

    def test_the_launcher_gets_the_live_hyprland_session(self):
        s = self.server
        for live, want in ((["live"], "live"), (["live", "other"], "stale"), ([], "stale")):
            with self.subTest(live=live), tempfile.TemporaryDirectory() as run:
                for name in ("dead", "live", "other"):
                    (Path(run) / "hypr" / name).mkdir(parents=True)
                with mock.patch.dict(os.environ, XDG_RUNTIME_DIR=run, HYPRLAND_INSTANCE_SIGNATURE="stale"), \
                        mock.patch.object(s.Desk, "_alive", side_effect=lambda sock: Path(sock).parent.name in live):
                    self.lock()
                    s.CLICK.pop("restart", None)
                    self.assertEqual(self.restart(), STARTED)
                    self.assertEqual(self.popen.call_args.kwargs["env"]["HYPRLAND_INSTANCE_SIGNATURE"], want)
                    self.assertEqual(os.environ["HYPRLAND_INSTANCE_SIGNATURE"], "stale")

    def test_one_restart_at_a_time(self):
        self.lock()
        inside, go, first = threading.Event(), threading.Event(), []
        self.popen.side_effect = lambda *a, **k: (inside.set(), go.wait(10))
        th = threading.Thread(target=lambda: first.append(self.restart()), daemon=True)
        th.start()
        self.addCleanup(go.set)
        self.assertTrue(inside.wait(10))
        self.assertEqual(self.restart(), PENDING)
        go.set()
        th.join(10)
        self.assertEqual(first, [STARTED])
        self.assertEqual(self.restart(), PENDING)
        self.assertEqual(self.popen.call_count, 1)
        with self.later(21):
            self.assertEqual(self.restart(), STARTED)
        self.assertEqual(self.popen.call_count, 2)

    def test_a_restart_that_did_not_start_leaves_no_mark(self):
        s = self.server
        self.lock()

        def busy():
            with s.ST.lock:
                self.assertEqual(self.restart(), ({"busy": True}, 409))

        def broken():
            works, self.popen.side_effect = self.popen.side_effect, OSError
            self.assertEqual(self.restart(), NOT_STARTED)
            self.popen.side_effect = works
            self.popen.reset_mock()

        def not_ours():
            with mock.patch.object(s, "_launcher_stops", return_value=False):
                self.assertEqual(self.restart(), NOT_STARTED)

        for fail in (busy, broken, not_ours):
            with self.subTest(fail.__name__):
                fail()
                self.assertIsNone(s.CLICK.get("restart"))
                with self.later(21):
                    self.assertFalse(s.state_info()["restart_failed"])
        self.popen.assert_not_called()
        self.assertEqual(self.restart(), STARTED, "the next request tries at once")

    def test_a_server_that_was_not_replaced_says_so(self):
        self.lock()
        self.restart()
        self.assertIs(self.server.state_info()["restart_failed"], False)
        with self.later(21):
            self.assertIs(self.server.state_info()["restart_failed"], True)

    def test_a_running_turn_is_stopped_only_when_confirmed(self):
        self.lock()
        with self.server.ST.lock:
            self.assertEqual(self.restart(), ({"busy": True}, 409))
            self.assertEqual(self.order, [])
            self.assertEqual(self.restart(confirm=True), STARTED)
        self.stop_all.assert_called_once_with(announce=False)
        self.assertEqual(self.order, ["stop_all", "launcher"])

    def test_restart_is_only_for_the_window_and_only_while_locked(self):
        s = self.server
        self.assertEqual(self.restart()[1], 409)
        self.lock()
        self.assertEqual(self.post("/api/restart", token=s.TOOL_TOKEN), ({"error": "forbidden"}, 403))
        self.popen.assert_not_called()

    # ---- a refused click
    def test_a_refused_click_points_to_the_notice(self):
        s = self.server
        s.CLICK.update(claimed=True)
        self.assertEqual(self.post("/api/phone/send", {"draft": "x", "text": "y"}, click="wrong")[1], 403)
        self.assertEqual(self.events, [], "a wrong key is not a locked key")
        self.lock()
        self.assertEqual(self.post("/api/phone/send", {"draft": "x", "text": "y"}, click=s.CLICK_KEY)[1], 403)
        self.assertEqual(self.events, [REFUSED])

    def test_an_allowed_action_shows_nothing(self):
        self.lock()
        with mock.patch.object(self.server, "wa_open", return_value={"ok": True}) as opened:
            self.assertEqual(self.post("/api/wa/open", {}), ({"ok": True}, 200))
        opened.assert_called_once()
        self.assertEqual(self.events, [])

    def test_approvals_while_locked(self):
        s = self.server
        self.lock()

        def item(**extra):
            return {"id": "a", "ev": threading.Event(), "ans": None, **extra}

        def answer(ans):
            self.events.clear()
            return self.post("/api/approve/answer", {"id": "a", "ans": ans})[0]

        with mock.patch.dict(s.APPROVALS.pending, a=item()):
            self.assertEqual(answer("yes"), {"ok": True})
            self.assertEqual(self.events, [], "a yes that needs no key")
        with mock.patch.dict(s.APPROVALS.pending, a=item(click=True)):
            self.assertEqual(answer("yes"), {"ok": False})
            self.assertEqual(self.events, [REFUSED])
        with mock.patch.dict(s.AGENT_APPROVALS.pending, a=item()), \
                mock.patch.object(s.AGENT_APPROVALS, "_finish", return_value=True):
            self.assertEqual(answer("no"), {"ok": True})
            self.assertEqual(self.events, [])
            self.assertEqual(answer("yes"), {"ok": False})
            self.assertEqual(self.events, [REFUSED])


class CommandLine(_ServerEnv):
    def test_only_a_server_the_launcher_can_stop(self):
        for line, want in (("python3.13 /nix/store/x-nixi-companion-1.13.0/share/nixi-companion/app/server.py ", True),
                           ("python /home/u/nixi-companion/app/server.py ", True),
                           ("python app/server.py ", False),
                           ("python /home/u/nixoarchy-snowflake/app/server.py ", False)):
            with self.subTest(line=line):
                self.assertIs(self.server._launcher_stops(line), want)


if __name__ == "__main__":
    import unittest
    unittest.main()
