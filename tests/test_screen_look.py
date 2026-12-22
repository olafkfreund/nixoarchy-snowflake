import base64
import contextlib
import io
import json
import subprocess
from pathlib import Path
from unittest import mock

import test_camera as camera


class ScreenLook(camera._CamBase):
    ask = camera.CameraTurnTest.ask
    bridged = camera.CameraTurnTest.bridged
    bridge_prompts = camera.CameraTurnTest.bridge_prompts
    cam_files = camera.CameraTurnTest.cam_files

    def setUp(self):
        self.real_shrink = self.server._shrink
        super().setUp()
        s = self.server
        self.captures = []
        self.clients = []
        self.selection = b"-800,30 80x70\n"
        self.cancel = False
        self.grim_status = 0
        self.after = lambda: None
        self.payload = camera.TINY_JPEG
        self.rect = (-800, 30, 80, 70)
        self.client = dict(mapped=True, pinned=False, workspace={"name": "2"}, at=[-790, 40],
                           size=[10, 10], title="SECRET_TITLE", **{"class": "bitwarden"})
        def command(argv, **kw):
            data = b""
            if argv[0] == "slurp":
                return subprocess.CompletedProcess(argv, int(self.cancel), self.selection, b"SECRET_STDERR")
            if argv[0] == "grim":
                self.captures.append(argv[1:-1])
                Path(argv[-1]).write_bytes(self.payload)
                self.after()
                return subprocess.CompletedProcess(argv, self.grim_status, data, b"SECRET_STDERR")
            elif "activewindow" in argv:
                data = json.dumps({"at": self.rect[:2], "size": self.rect[2:], "class": "editor"} if self.rect else {}).encode()
            elif "clients" in argv:
                data = json.dumps(self.clients).encode()
            elif "monitors" in argv:
                data = b'[{"activeWorkspace":{"name":"2"},"specialWorkspace":{"name":""}}]'
            else:
                raise RuntimeError("unknown command")
            return subprocess.CompletedProcess(argv, 0, data, b"SECRET_STDERR")
        def shrink(path, **kwargs):
            jpg = path.with_suffix(".jpg")
            jpg.write_bytes(self.payload)
            return jpg
        for name, replacement in [("_run", command),
                                  ("_shrink", shrink), ("mail_on_screen", lambda: False),
                                  ("auto_compact", mock.Mock()), ("hist_add", mock.Mock())]:
            self.enterContext(mock.patch.object(s, name, replacement))
        self.pub = self.enterContext(mock.patch.object(s.BUS, "pub"))
        s.ST.stopped = False
        self.bridged("true")

    def look(self, area="window", success=False, grabs=0):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            events, response = self.ask(dict(prompt="describe", attach=[dict(kind="look", area=area)]))
        self.assertEqual(len(self.captures), grabs)
        self.assertEqual(self.cam_files(), [])
        seen = mock.call(t="saw", kind="look", request_id=None) in self.pub.call_args_list
        self.assertEqual(seen, success)
        prompts = self.bridge_prompts()
        if success:
            self.assertEqual(len(prompts), 1)
            img, = prompts[0]["images"]
            self.assertEqual(img["mimeType"], "image/jpeg")
            self.assertEqual(base64.b64decode(img["data"]), self.payload)
            self.assertEqual(self.captures, [["-g", "-800,30 80x70"]])
        else:
            self.assertFalse(prompts)
            self.assertTrue(response or any(e["t"] == "error" for e in events))
        output = str([events, response, errors.getvalue(), self.server.hist_add.call_args_list, self.pub.call_args_list])
        for secret in ("SECRET_TITLE", "SECRET_STDERR", str(self.server._cams_dir()), base64.b64encode(camera.TINY_JPEG).decode()):
            self.assertNotIn(secret, output)

    def test_window(self): self.look(success=True, grabs=1)
    def test_region(self): self.look("region", success=True, grabs=1)
    def test_invalid(self): self.look("desktop")
    def test_unknown(self):
        self.rect = None
        self.look()
    def test_cancel(self):
        self.cancel = True
        self.look("region")
    def test_malformed(self):
        self.selection = b"bad"
        self.look("region")
    def test_sensitive(self):
        self.clients.append(self.client)
        self.look()
    def test_late_sensitive(self):
        self.after = lambda: self.clients.append(self.client)
        self.look(grabs=1)
    def test_mail_phone(self):
        for name in ("mail_on_screen", "phone_on_screen"):
            for late in (False, True):
                self.captures.clear()
                with self.subTest(name=name, late=late), mock.patch.object(self.server, name, side_effect=lambda: not late or bool(self.captures)):
                    self.look(grabs=int(late))
    def test_capability(self):
        self.bridged("false")
        self.look()
    def test_consent(self):
        with mock.patch.object(self.server, "consent_ask", return_value={"nonce":"test"}), mock.patch.object(self.server, "consent_wait", return_value=False):
            self.look()
    def test_replace(self):
        self.after = self.server.BRIDGE.close
        self.look(grabs=1)
    def test_revoke(self):
        self.after = lambda: self.server.CONSENT_PATH.unlink()
        self.look(grabs=1)
    def test_large(self):
        self.payload = bytes(1000001)
        self.look(grabs=1)
    def test_conversion(self):
        self.payload = b"not an image"
        with mock.patch.object(self.server, "_shrink", self.real_shrink):
            self.look(grabs=1)
    def test_capture_failure(self):
        self.grim_status = 1
        self.look(grabs=1)

    def test_legacy(self):
        with mock.patch.object(self.server, "BRIDGED", False), mock.patch.object(self.server, "run_claude", return_value="done") as agent:
            self.ask(dict(prompt="describe", attach=[dict(kind="screen", path=str(self.jpeg))]))
            self.assertIn(str(self.jpeg), agent.call_args.args[0])
