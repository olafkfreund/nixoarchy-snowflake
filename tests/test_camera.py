"""#187: the webcam. One frame, only inside a turn you asked for, never while it would be wrong to look."""

import json
import os
import stat
import tempfile
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv

FAKE_FFMPEG = """#!/bin/sh
echo "$@" >> "$NIXI_TEST_FFMPEG_LOG"
[ -n "$NIXI_TEST_FFMPEG_SLEEP" ] && sleep "$NIXI_TEST_FFMPEG_SLEEP"
[ -n "$NIXI_TEST_FFMPEG_ERR" ] && { echo "$NIXI_TEST_FFMPEG_ERR" >&2; exit 1; }
for out; do :; done
head -c "${NIXI_TEST_FFMPEG_BYTES:-2000}" /dev/zero > "$out"
"""


class CameraTest(_ServerEnv):
    def setUp(self):
        s = self.server
        saved = dict(s.CFG)
        self.addCleanup(lambda: (s.CFG.clear(), s.CFG.update(saved)))
        self.bin = Path(tempfile.mkdtemp(prefix="nixi-cam-bin-"))
        ff = self.bin / "ffmpeg"
        ff.write_text(FAKE_FFMPEG)
        ff.chmod(0o755)
        self.log = self.bin / "calls"
        env = {"PATH": f"{self.bin}:{os.environ.get('PATH', '')}", "NIXI_TEST_FFMPEG_LOG": str(self.log)}
        for k in ("NIXI_TEST_FFMPEG_SLEEP", "NIXI_TEST_FFMPEG_ERR", "NIXI_TEST_FFMPEG_BYTES"):
            os.environ.pop(k, None)
        for patch in (mock.patch.dict(os.environ, env),
                      mock.patch.object(s.Desk, "locked", return_value=False),
                      mock.patch.object(s.Ambient, "phone_call", False),
                      mock.patch.object(s.Ambient, "events", []),
                      mock.patch.object(s, "phone_on_screen", return_value=False),
                      mock.patch.object(s, "_shrink", side_effect=lambda p: p),
                      mock.patch.object(s.os, "stat", side_effect=self._stat)):
            patch.start()
            self.addCleanup(patch.stop)
        s.CFG.update({"camera": True, "camera_device": "/dev/video0", "proactive": False, "ambient_calendar": False})

    _real_stat = staticmethod(os.stat)

    def _stat(self, path, *a, **kw):
        if str(path) == "/dev/video0":                 # a fake character device: the tests need no real camera
            return os.stat_result((stat.S_IFCHR | 0o660, 0, 0, 1, os.getuid(), 0, 0, 0, 0, 0))
        return self._real_stat(path, *a, **kw)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def refused(self, needle):
        with self.assertRaises(RuntimeError) as cm:
            self.server.capture_camera()
        self.assertIn(needle, str(cm.exception))
        self.assertEqual(self.calls(), [], "ffmpeg must not run when the camera is refused")

    # -- the gates: ffmpeg never runs ------------------------------------------------------------------------------
    def test_off_by_default(self):
        self.assertIs(self.server.DEFAULTS["camera"], False)
        self.server.CFG["camera"] = False
        self.refused("the camera is off")

    def test_only_a_json_true_turns_it_on(self):
        for v in ("false", "true", 1, None):
            self.server.CFG["camera"] = v
            self.refused("the camera is off")

    def test_local_config_drops_a_non_boolean(self):
        s = self.server
        s.CONF_PATH.parent.mkdir(parents=True, exist_ok=True)
        old = s.CONF_PATH.read_text() if s.CONF_PATH.exists() else None
        self.addCleanup(lambda: s.CONF_PATH.write_text(old) if old is not None else s.CONF_PATH.unlink(missing_ok=True))
        s.CONF_PATH.write_text(json.dumps({"camera": "false"}))
        self.assertIs(s.load_config()["camera"], False)

    def test_no_private_runtime_folder(self):
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": ""}):
            self.refused("no private folder")
            self.server._cams_reset()                 # startup still works

    def test_locked_or_unknown_lock(self):
        for value, needle in ((True, "locked"), (None, "can't tell")):
            with mock.patch.object(self.server.Desk, "locked", return_value=value):
                self.refused(needle)

    def test_meeting_counts_even_with_reactions_off(self):
        flag = Path(os.environ["XDG_STATE_HOME"]) / "meeting-mode" / "active"
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.touch()
        self.addCleanup(flag.unlink)
        self.refused("meeting")

    def test_calendar_item_soon_counts_even_with_ambient_calendar_off(self):
        import datetime
        soon = datetime.datetime.now().astimezone() + datetime.timedelta(seconds=30)
        with mock.patch.object(self.server.Ambient, "events", [(soon, "standup", "1")]):
            self.refused("meeting")

    def test_phone_call_and_phone_on_screen(self):
        with mock.patch.object(self.server.Ambient, "phone_call", True):
            self.refused("call")
        with mock.patch.object(self.server, "phone_on_screen", return_value=True):
            self.refused("phone messages")

    def test_bad_device_setting(self):
        for dev in ("/etc/passwd", "/dev/sda", "/dev/video0; rm -rf /", ""):
            self.server.CFG["camera_device"] = dev
            self.refused("camera_device")

    # -- the grab ---------------------------------------------------------------------------------------------------
    def test_grab_one_frame_into_the_private_folder(self):
        s = self.server
        with mock.patch.object(s.subprocess, "Popen", wraps=s.subprocess.Popen) as popen:
            got = s.capture_camera()
        self.assertEqual((got["kind"], got["label"], got["live"]), ("camera", "webcam", False))
        path = Path(got["path"])
        self.addCleanup(path.unlink, missing_ok=True)
        self.assertEqual(path.parent, s._cams_dir())
        self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
        self.assertIs(popen.call_args.kwargs.get("preexec_fn"), s.pdeathsig_preexec)
        argv = self.calls()[0]
        self.assertIn("-f v4l2 -i /dev/video0", argv)
        self.assertIn("select=gte(n\\,5)", argv)
        self.assertIn("-frames:v 1", argv)
        self.assertIsNone(s.ST.cam_proc)

    def test_busy_camera(self):
        os.environ["NIXI_TEST_FFMPEG_ERR"] = "/dev/video0: Device or resource busy"
        with self.assertRaisesRegex(RuntimeError, "camera in use"):
            self.server.capture_camera()
        self.assertEqual(list(self.server._cams_dir().iterdir()), [])

    def test_too_large_is_refused_and_removed(self):
        os.environ["NIXI_TEST_FFMPEG_BYTES"] = str(self.server.CAM_MAX_BYTES + 1)
        with self.assertRaisesRegex(RuntimeError, "too large"):
            self.server.capture_camera()
        self.assertEqual(list(self.server._cams_dir().iterdir()), [])

    def test_lock_during_the_grab_deletes_the_frame(self):
        with mock.patch.object(self.server.Desk, "locked", side_effect=[False, True]):
            with self.assertRaisesRegex(RuntimeError, "locked"):
                self.server.capture_camera()
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(list(self.server._cams_dir().iterdir()), [])

    def test_startup_reset_empties_the_folder(self):
        d = self.server._cams_dir()
        d.mkdir(parents=True, exist_ok=True)
        (d / "cam-left.jpg").write_bytes(b"x")
        self.server._cams_reset()
        self.assertEqual(list(d.iterdir()), [])

    # -- nothing outside a turn can take one ------------------------------------------------------------------------
    def post_capture(self, token):
        s = self.server
        handler = s.Handler.__new__(s.Handler)
        handler.path = "/api/capture"
        handler.headers = {"Host": "localhost", "X-Nixi-Token": token}
        got = {}
        with mock.patch.object(handler, "_body", return_value=json.dumps({"kind": "camera"}).encode()), \
             mock.patch.object(handler, "_json", side_effect=lambda obj, code=200: got.update(obj=obj, code=code)):
            handler.do_POST()
        return got

    def test_capture_endpoint_refuses_the_camera_to_everyone(self):
        for token in (self.server.TOKEN, self.server.TOOL_TOKEN):
            got = self.post_capture(token)
            self.assertEqual(got["code"], 403)
        self.assertEqual(self.calls(), [])

    def test_settings_accept_only_a_boolean(self):
        s = self.server
        handler = s.Handler.__new__(s.Handler)
        handler.path = "/api/settings"
        handler.headers = {"Host": "localhost", "X-Nixi-Token": s.TOKEN}
        s.CFG["camera"] = False
        got = {}
        with mock.patch.object(handler, "_body", return_value=json.dumps({"camera": "false"}).encode()), \
             mock.patch.object(handler, "_json", side_effect=lambda obj, code=200: got.update(obj=obj, code=code)):
            handler.do_POST()
        self.assertEqual(got["code"], 400)
        self.assertIs(s.CFG["camera"], False)

    def test_device_is_machine_local(self):
        self.assertIn("camera_device", self.server.LOCAL_ONLY)
        self.assertIn("camera", self.server.SHARED_OK)


if __name__ == "__main__":
    import unittest
    unittest.main()
