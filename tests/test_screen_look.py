import base64
import contextlib
import datetime
import io
import json
import os
import subprocess
from pathlib import Path
from unittest import mock

import test_camera as camera
from test_capture_privacy import Painter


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
        self.levels = {str(i): [] for i in range(4)}
        self.layers = {"DP-1": {"levels": self.levels}}
        self.popup = dict(namespace="mako", x=-799, y=40, w=20, h=20)
        self.selection = b"-800,30 80x70\n"
        self.cancel = False
        self.grim_status = 0
        self.after = self.picking = lambda: None
        self.ran = []
        self.instances = [{"instance": "sigA", "wl_socket": "wayland-9"}]
        self.hyprctl_status = 0
        self.paint = Painter()
        self.monitor = {"name": "DP-1", "activeWorkspace": {"name": "2"}, "specialWorkspace": {"name": ""}, "solitaryBlockedBy": []}
        self.monitors = [self.monitor]
        self.payload = camera.TINY_JPEG
        self.rect = (-800, 30, 80, 70)
        self.client = dict(address="0x1", initialClass="", initialTitle="", mapped=True, pinned=False, workspace={"name": "2"}, at=[-790, 40],
                           size=[10, 10], title="SECRET_TITLE", **{"class": "bitwarden"})
        def command(argv, **kw):
            data = b""
            self.ran.append(argv[1] if argv[0] == "hyprctl" else argv[0])
            if argv[0] == "slurp":
                self.picking()
                return subprocess.CompletedProcess(argv, int(self.cancel), self.selection, b"SECRET_STDERR")
            if argv[0] == "grim":
                self.captures.append(argv[1:-1])
                Path(argv[-1]).write_bytes(self.payload)
                self.after()
                return subprocess.CompletedProcess(argv, self.grim_status, data, b"SECRET_STDERR")
            elif self.hyprctl_status:
                return subprocess.CompletedProcess(argv, self.hyprctl_status, b"", b"SECRET_STDERR")
            elif argv[1] in ("getprop", "dispatch", "animations"):
                return self.paint(argv)
            elif "instances" in argv:
                data = json.dumps(self.instances).encode()
            elif "activewindow" in argv:
                data = json.dumps({"at": self.rect[:2], "size": self.rect[2:], "class": "editor"} if self.rect else {}).encode()
            elif "clients" in argv:
                data = json.dumps(self.clients).encode()
            elif "layers" in argv:
                data = json.dumps(self.layers).encode()
            elif "monitors" in argv:
                data = json.dumps(self.monitors).encode()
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
        # one live Hyprland session, sigA on wayland-9 (XDG_RUNTIME_DIR stays: _cams_dir() puts the picture there)
        self.enterContext(mock.patch.dict(os.environ, {"HYPRLAND_INSTANCE_SIGNATURE": "sigA", "WAYLAND_DISPLAY": "wayland-9"}))
        self.enterContext(mock.patch.object(s.Desk, "dir", None))
        self.enterContext(mock.patch.object(s.Desk, "instance", return_value=Path("/run/fake/hypr/sigA")))
        self.pub = self.enterContext(mock.patch.object(s.BUS, "pub"))
        s.ST.stopped = False
        self.bridged("true")

    def look(self, area="window", success=False, grabs=0, event="error", text=None):
        errors, sent = io.StringIO(), len(self.bridge_prompts())       # (the prompt log is shared: count only this look's)
        with contextlib.redirect_stderr(errors):
            events, response = self.ask(dict(prompt="describe", attach=[dict(kind="look", area=area)]))
        self.events = events
        self.assertEqual(len(self.captures), grabs)
        self.assertEqual(self.cam_files(), [])
        seen = mock.call(t="saw", kind="look", request_id=None) in self.pub.call_args_list
        self.assertEqual(seen, success)
        prompts = self.bridge_prompts()[sent:]
        if success:
            self.assertEqual(len(prompts), 1)
            img, = prompts[0]["images"]
            self.assertEqual(img["mimeType"], "image/jpeg")
            self.assertEqual(base64.b64decode(img["data"]), self.payload)
            self.assertEqual(self.captures, [["-g", "-800,30 80x70"]])
        else:
            self.assertFalse(prompts)
            self.assertTrue(response or any(e["t"] == event for e in events))
        if text:
            self.assertEqual([e["text"] for e in events if e["t"] == "error"], [text])
        output = str([events, response, errors.getvalue(), self.server.hist_add.call_args_list, self.pub.call_args_list])
        for secret in ("SECRET_TITLE", "SECRET_STDERR", str(self.server._cams_dir()), base64.b64encode(camera.TINY_JPEG).decode()):
            self.assertNotIn(secret, output)

    def test_window(self): self.look(success=True, grabs=1)
    def test_region(self): self.look("region", success=True, grabs=1)
    def test_one_session(self):
        s, env = self.server, os.environ
        cases = {"desk is elsewhere": mock.patch.object(s.Desk, "instance", return_value=Path("/run/fake/hypr/sigB")),
                 "desk was elsewhere": mock.patch.object(s.Desk, "dir", Path("/run/fake/hypr/sigB")),
                 "no signature": mock.patch.dict(env, {"HYPRLAND_INSTANCE_SIGNATURE": ""}),
                 "another display": mock.patch.dict(env, {"WAYLAND_DISPLAY": "wayland-1"}),
                 "not running": mock.patch.object(self, "instances", [{"instance": "sigB", "wl_socket": "wayland-9"}]),
                 "no answer": mock.patch.object(self, "hyprctl_status", 1)}
        for name, broken in cases.items():
            for area in ("window", "region"):
                with self.subTest(name=name, area=area), broken:
                    self.ran.clear()
                    self.captures.clear()
                    self.pub.reset_mock()
                    self.look(area, text="screen capture unavailable")
                    self.assertFalse({"slurp", "grim", "activewindow"} & set(self.ran))

    def test_session_ends_while_picking(self):
        self.picking = lambda: setattr(self, "hyprctl_status", 1)
        self.look("region", text="screen capture unavailable")
        self.assertIn("slurp", self.ran)

    def test_lock_unknown(self):
        # Desk.locked() says unlocked here (_CamBase), so these are the words of the check on Hyprland's own answer
        unknown = "I can't tell if the screen is locked"
        bare = {k: v for k, v in self.monitor.items() if k != "solitaryBlockedBy"}
        for name, monitors, text in [("no monitors", [], unknown), ("no field", [bare], unknown),
                                     ("text", [{**bare, "solitaryBlockedBy": "LOCK"}], unknown),
                                     ("locked", [{**bare, "solitaryBlockedBy": ["LOCK"]}], "the screen is locked"),
                                     ("nothing blocks", [{**bare, "solitaryBlockedBy": None}], None)]:
            with self.subTest(name=name):
                self.monitors = monitors
                self.captures.clear()
                self.pub.reset_mock()
                self.look(success=text is None, grabs=int(text is None), text=text)

    def test_lock_unknown_late(self):
        self.after = lambda: self.monitor.pop("solitaryBlockedBy")
        self.look(grabs=1, text="I can't tell if the screen is locked")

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
    def test_black(self):
        self.paint.known = True
        told = "[A black box in it hides a private window."
        for private in (False, True):
            self.clients[:] = [self.client] if private else []
            self.captures.clear()
            self.pub.reset_mock()
            self.look("region", success=True, grabs=1)
            self.assertEqual(told in str(self.bridge_prompts()[-1]), private)
            self.assertEqual("I got the picture: a private window is black in it." in str(self.events), private)
            self.assertNotIn("bitwarden", str(self.events) + str(self.bridge_prompts()[-1]))
        self.assertEqual(self.paint.on, {"0x1": False})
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

    def test_popup(self):
        self.levels["3"].append(self.popup)
        with self.assertRaisesRegex(RuntimeError, "^a notification or overlay$"):
            self.server.capture_screen("region")
        self.assertFalse(self.captures)

    def test_late_popup(self):
        self.after = lambda: self.levels["2"].append(self.popup)
        self.look(grabs=1)

    def test_popup_elsewhere_and_bar(self):
        self.levels["2"].extend([dict(self.popup, namespace="waybar"), dict(self.popup, x=0)])
        self.look(success=True, grabs=1)

    def test_shell_chrome(self):
        # namespaces as `hyprctl layers -j` reports them on the nixarchy desk (#197)
        self.levels["2"].extend(dict(self.popup, namespace=n, x=-900, y=0, w=400, h=400)
                                for n in ("omarchy-bar", "omarchy-dock", "omarchy-ai-mirror-frame"))
        self.layers["HDMI-A-1"] = {"levels": {str(i): [] for i in range(4)}}   # (an output monitors -j leaves out)
        self.look(success=True, grabs=1)

    def test_notification_surface(self):
        self.levels["3"].append(dict(self.popup, namespace="omarchy-notifications", x=-900, y=0, w=579, h=1440))
        for probe, ok in [('{"toasts":1,"expanded":false}', False), ('{"toasts":0,"expanded":true}', False),
                          (None, False), ("garbled", False), ('{"toasts":0,"expanded":false}', True)]:   # (success last: the prompt log is shared)
            with self.subTest(probe=probe), mock.patch.object(self.server.Inbox, "call", lambda m, *a, p=probe: p if m == "probe" else None):
                self.captures.clear(); self.pub.reset_mock()
                self.look(success=ok, grabs=int(ok))

    def test_unknown_layers(self):
        for levels in (None, {"2": []}, {**self.levels, "3": [{}]}):
            with self.subTest(levels=levels):
                self.layers = {} if levels is None else {"DP-1": {"levels": levels}}
                self.look()

    def test_window_replaced(self):
        self.clients.append({**self.client, "class": "editor"})
        self.after = lambda: self.clients[0].update(address="0x2")
        self.look(grabs=1)

    def test_layer_changed(self):
        self.after = lambda: self.levels["2"].append(dict(self.popup, namespace="waybar"))
        with mock.patch.object(self.server, "_shrink") as shrink:
            self.look(grabs=1)
        shrink.assert_not_called()                                # (checked right after grim, before the slow conversion)

    def test_meeting(self):
        soon = datetime.datetime.now().astimezone() + datetime.timedelta(seconds=30)
        with mock.patch.object(self.server.Ambient, "events", [(soon, "meeting", "1")]):
            self.look()

    def test_call_during_capture(self):
        self.after = lambda: setattr(self.server.Ambient, "phone_call", True)
        self.look(grabs=1)

    def test_stop(self):
        self.after = self.server.stop_proc
        self.look(grabs=1, event="stopped")

    def test_invalid_turn(self):
        look = dict(kind="look", area="window")
        for bridged, follow, attachments in [(True, True, [look]), (False, False, [look]),
                                              (True, False, [look, dict(kind="camera")])]:
            with mock.patch.object(self.server, "BRIDGED", bridged):
                _, response = self.ask(dict(prompt="describe", follow=follow, attach=attachments))
                self.assertEqual(response["code"], 400)
        self.assertFalse(self.captures)
        self.assertFalse(self.bridge_prompts())

    def test_sensitive_region(self):
        self.clients.append(self.client)
        self.look("region")

    def test_legacy(self):
        with mock.patch.object(self.server, "BRIDGED", False), mock.patch.object(self.server, "run_claude", return_value="done") as agent:
            self.ask(dict(prompt="describe", attach=[dict(kind="screen", path=str(self.jpeg))]))
            self.assertIn(str(self.jpeg), agent.call_args.args[0])
