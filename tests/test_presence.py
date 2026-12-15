"""#187: is the user at the desk? Keyboard and mouse idle from our own listener, and the lock. Never the camera."""

import os
import tempfile
import time
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv

SLEEPER = "#!/bin/sh\necho \"$0 $@\" >> \"$NIXI_TEST_IDLE_LOG\"\nexec sleep 30\n"


class PresenceTest(_ServerEnv):
    def setUp(self):
        s = self.server
        saved = dict(s.CFG)
        self.addCleanup(lambda: (s.CFG.clear(), s.CFG.update(saved)))
        self.bin = Path(tempfile.mkdtemp(prefix="nixi-idle-bin-"))
        self.log = self.bin / "calls"
        which = s.shutil.which

        def fake_which(name, *a, **kw):                   # the listeners come only from the fixture folder, never the desktop's
            if name in ("hypridle", "swayidle"):
                return str(self.bin / name) if (self.bin / name).exists() else None
            return which(name, *a, **kw)
        for patch in (mock.patch.object(s.shutil, "which", side_effect=fake_which),mock.patch.dict(os.environ, {"PATH": str(self.bin) + ":/run/current-system/sw/bin:/usr/bin:/bin",
                                                   "NIXI_TEST_IDLE_LOG": str(self.log)}),
                      mock.patch.object(s.IdleWatch, "proc", None), mock.patch.object(s.IdleWatch, "started", None),
                      mock.patch.object(s.Ambient, "presence", "unknown"),
                      mock.patch.object(s.Ambient, "idle_since", 0.0), mock.patch.object(s.Ambient, "last_idle_len", 0.0),
                      mock.patch.object(s.Ambient, "back_at", 0.0), mock.patch.object(s.Ambient, "lock_since", 0.0)):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self.stop_listener)

    def stop_listener(self):
        p = self.server.IdleWatch.proc
        if p and p.poll() is None:
            p.kill()
            p.wait()

    def tool(self, name, script=SLEEPER):
        f = self.bin / name
        f.write_text(script)
        f.chmod(0o755)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    # -- the listener -------------------------------------------------------------------------------------------------
    def test_hypridle_first_with_its_own_conf(self):
        self.tool("hypridle")
        self.tool("swayidle")
        self.server.IdleWatch.ensure(100.0)
        for _ in range(50):
            if self.calls():
                break
            time.sleep(0.05)
        self.assertIn("hypridle -c", self.calls()[0])
        conf = self.server.IdleWatch.flag().with_name("idle.conf").read_text()
        self.assertIn("inhibit_sleep = 0", conf)
        self.assertIn("timeout = 300", conf)
        self.assertIn("on-timeout = touch", conf)
        self.assertIn("on-resume = rm -f", conf)

    def test_swayidle_when_there_is_no_hypridle(self):
        self.tool("swayidle")
        self.server.IdleWatch.ensure(100.0)
        for _ in range(50):
            if self.calls():
                break
            time.sleep(0.05)
        self.assertRegex(self.calls()[0], r"swayidle -w timeout 300 touch .*idle resume rm -f .*idle")

    def test_neither_means_unknown(self):
        s = self.server
        s.IdleWatch.ensure(100.0)
        self.assertFalse(s.IdleWatch.alive())
        s.Ambient.presence_tick(100.0, False)
        self.assertEqual(s.Ambient.presence, "unknown")
        self.assertEqual(s.presence_line(), "")

    def test_restart_at_most_once_a_minute(self):
        s = self.server
        self.tool("hypridle", "#!/bin/sh\necho start >> \"$NIXI_TEST_IDLE_LOG\"\nexit 0\n")     # dies at once
        s.IdleWatch.ensure(100.0)
        s.IdleWatch.proc.wait()
        s.IdleWatch.ensure(130.0)                               # too soon
        s.IdleWatch.ensure(159.0)
        self.assertEqual(len(self.calls()), 1)
        s.IdleWatch.ensure(161.0)
        s.IdleWatch.proc.wait()
        self.assertEqual(len(self.calls()), 2)

    def test_a_stale_flag_is_removed_at_start(self):
        s = self.server
        flag = s.IdleWatch.flag()
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.touch()
        self.tool("hypridle")
        s.IdleWatch.ensure(100.0)
        self.assertFalse(flag.exists())

    # -- the four states ---------------------------------------------------------------------------------------------
    def live(self):
        self.tool("hypridle")
        self.server.IdleWatch.ensure(100.0)
        self.assertTrue(self.server.IdleWatch.alive())

    def test_active_idle_locked(self):
        s = self.server
        self.live()
        flag = s.IdleWatch.flag()
        s.Ambient.presence_tick(1000.0, False)
        self.assertEqual(s.Ambient.presence, "active")
        self.assertEqual(s.presence_line(), "[At the desk: in use]")
        flag.touch()
        s.Ambient.presence_tick(1000.0, False)
        self.assertEqual(s.Ambient.presence, "idle")
        self.assertIn("no keyboard or mouse input", s.presence_line())
        s.Ambient.presence_tick(1001.0, True)
        self.assertEqual(s.Ambient.presence, "locked")
        self.assertEqual(s.Ambient.situation()["presence"], "locked")

    def test_lock_is_read_with_reactions_off_while_listening(self):
        s = self.server
        self.live()
        s.CFG.update({"proactive": False, "whatsapp_on": False, "phone_on": False})
        with mock.patch.object(s.Desk, "locked", return_value=True) as locked, \
             mock.patch.object(s.Ambient, "machine"), mock.patch.object(s.Inbox, "call", return_value=None):
            s.Ambient.sense()
        locked.assert_called()
        self.assertEqual(s.Ambient.presence, "locked")

    def test_a_restarted_listener_is_not_the_user_coming_back(self):
        s = self.server
        self.live()
        flag = s.IdleWatch.flag()
        flag.touch()
        s.Ambient.presence_tick(1000.0, False)
        self.assertEqual(s.Ambient.presence, "idle")
        self.stop_listener()                                    # it dies during the idle spell
        s.IdleWatch.ensure(2000.0)                              # restarted: the flag is gone
        s.Ambient.presence_tick(2000.0, False)
        self.assertEqual(s.Ambient.presence, "active")
        self.assertEqual(s.Ambient.back_at, 0.0)

    # -- what it is used for -----------------------------------------------------------------------------------------
    def idle_then_back(self, minutes):
        s = self.server
        s.Ambient.presence, s.Ambient.idle_since = "idle", 10_000.0
        with mock.patch.object(s.IdleWatch, "alive", return_value=True), \
             mock.patch.object(s.IdleWatch, "flag", return_value=self.bin / "no-flag"):
            s.Ambient.presence_tick(10_000.0 + minutes * 60, False)
        self.assertEqual(s.Ambient.presence, "active")

    def watch(self, t):
        s = self.server
        s.CFG.update({"react_welcome": True, "react_break": True, "proactive": True})
        with mock.patch.object(s.Nudge, "offer") as offer, mock.patch.object(s.Nudge, "welcome", return_value="Welcome back!"), \
             mock.patch.object(s.Nudge, "seen_back", 0.0), mock.patch.object(s.Nudge, "active_since", 1.0), \
             mock.patch.object(s, "workout_cfg", return_value=[]):
            s.Nudge.watch(t, time.time(), str(self.bin / "hist.json"))
            return [c.args[0] for c in offer.call_args_list], s.Nudge.active_since

    def test_welcome_after_half_an_hour_of_idle(self):
        self.idle_then_back(31)
        kinds, _ = self.watch(10_000.0 + 31 * 60)
        self.assertIn("welcome", kinds)

    def test_no_welcome_after_twenty_minutes(self):
        self.idle_then_back(20)
        kinds, _ = self.watch(10_000.0 + 20 * 60)
        self.assertNotIn("welcome", kinds)

    def test_ten_idle_minutes_reset_the_break_counter(self):
        self.idle_then_back(11)
        _, since = self.watch(10_000.0 + 11 * 60)
        self.assertEqual(since, 10_000.0 + 11 * 60)

    def test_a_follow_up_stays_a_follow_up_with_presence_known(self):
        s = self.server
        seen = {}
        with mock.patch.object(s, "presence_line", return_value="[At the desk: in use]"), \
             mock.patch.object(s, "follow_prompt", side_effect=lambda said: "FOLLOW:" + said), \
             mock.patch.object(s, "BRIDGED", False), mock.patch.object(s, "stages_on", return_value=False), \
             mock.patch.object(s, "hist_add"), mock.patch.object(s.recall, "add"), mock.patch.object(s, "auto_compact"), \
             mock.patch.object(s, "run_claude", side_effect=lambda prompt, emit, partial: seen.update(prompt=prompt) or "done"):
            import io
            import json
            h = s.Handler.__new__(s.Handler)
            h.path, h.headers, h.wfile = "/api/ask", {"Host": "localhost", "X-Nixi-Token": s.TOKEN}, io.BytesIO()
            with mock.patch.object(h, "_body", return_value=json.dumps({"prompt": "and the other one", "follow": True}).encode()), \
                 mock.patch.object(h, "send_response"), mock.patch.object(h, "send_header"), mock.patch.object(h, "end_headers"):
                h.ask()
        self.assertTrue(seen["prompt"].startswith("FOLLOW:and the other one"))
        self.assertTrue(seen["prompt"].endswith("[At the desk: in use]"))


if __name__ == "__main__":
    import unittest
    unittest.main()
