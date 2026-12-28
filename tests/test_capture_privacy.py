"""#265: private windows stay out of capture()'s screenshots. Fake hyprctl, slurp and grim; never the live desktop."""

import json
import os
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

import test_camera as camera


class _Screen(camera._CamBase):
    """A two-monitor Hyprland with no windows, answered by a fake _run that knows only the commands it lists."""

    def setUp(self):
        super().setUp()
        self.clients, self.popups = [], []
        self.monitors = [self.monitor("DP-1", "2"), self.monitor("DP-2", "3")]
        self.mail = self.enterContext(mock.patch.object(self.server, "mail_on_screen", return_value=False))
        self.enterContext(mock.patch.object(self.server.Inbox, "call", return_value='{"toasts": 0, "expanded": false}'))
        self.enterContext(mock.patch.object(self.server, "_run", self.command))

    @staticmethod
    def monitor(name, workspace):
        return {"name": name, "activeWorkspace": {"name": workspace}, "specialWorkspace": {"name": ""}, "solitaryBlockedBy": []}

    @staticmethod
    def window(at=(-790, 40), workspace="2", cls="bitwarden", address="0x1"):
        return {"address": address, "initialClass": "", "initialTitle": "", "mapped": True, "pinned": False, "at": list(at),
                "workspace": {"name": workspace}, "size": [10, 10], "title": "SECRET_TITLE", "class": cls}

    def answer(self, name):
        levels = {str(i): [] for i in range(4)}
        return {"monitors": self.monitors, "clients": self.clients,
                "layers": {"DP-1": {"levels": {**levels, "3": self.popups}}, "DP-2": {"levels": levels}}}[name]

    def command(self, argv, **kw):
        assert argv[0] == "hyprctl" and argv[2:] == ["-j"], f"unknown command: {argv}"
        return subprocess.CompletedProcess(argv, 0, json.dumps(self.answer(argv[1])).encode(), b"")

    def overlay(self):
        self.popups = [{"namespace": "mako", "x": -799, "y": 40, "w": 20, "h": 20}]


class Check(_Screen):
    rect = (-800, 30, 80, 70)

    def check(self, by, strict=True):
        return self.server._screen_check(self.rect, by, strict=strict)

    def refused(self, by, needle, kind=None):
        with self.assertRaises(RuntimeError) as e:
            self.check(by)
        self.assertIs(type(e.exception), kind or self.server.ScreenRefused)
        self.assertIn(needle, str(e.exception))
        self.assertNotIn("SECRET_TITLE", str(e.exception))
        self.assertNotIn("bitwarden", str(e.exception))

    def test_clear(self):
        self.clients = [self.window(cls="editor")]
        for by in ("user", "claude"):
            self.assertEqual(self.check(by), ({"0x1"}, set()))

    def test_private_things_refuse_both(self):
        for by in ("user", "claude"):
            with self.subTest(by=by):
                self.clients = [self.window()]
                self.refused(by, "a password manager")
                self.clients = []
                self.mail.return_value = True
                self.refused(by, "mail is visible")
                self.mail.return_value = False
                with mock.patch.object(self.server, "phone_on_screen", return_value=True):
                    self.refused(by, "phone messages are on screen")

    def test_meeting_call_and_overlay_refuse_only_claude(self):
        with mock.patch.object(self.server.Ambient, "phone_call", True):
            self.refused("claude", "on a call")
            self.assertEqual(self.check("user"), (set(), set()))
        with mock.patch.object(self.server, "privacy_env_block", return_value="you're in a meeting"):
            self.refused("claude", "in a meeting")
            self.assertEqual(self.check("user"), (set(), set()))
        self.overlay()
        self.refused("claude", "a notification or overlay", RuntimeError)
        self.assertEqual(self.check("user"), (set(), set()))

    def test_lock_is_read_from_the_monitors(self):
        unknown = "I can't tell if the screen is locked"
        for by in ("user", "claude"):
            with self.subTest(by=by):
                self.monitors[1]["solitaryBlockedBy"] = ["WINDOWED", "LOCK"]
                self.refused(by, "the screen is locked")
                self.monitors[1]["solitaryBlockedBy"] = "LOCK"
                self.refused(by, unknown)
                self.monitors[1]["solitaryBlockedBy"] = None
                self.check(by)
                del self.monitors[1]["solitaryBlockedBy"]
                self.refused(by, unknown)
                kept, self.monitors = self.monitors, []
                self.refused(by, unknown)
                self.monitors = kept

    def test_nixi_mode_is_not_strict(self):
        for m in self.monitors:
            del m["solitaryBlockedBy"]
        self.assertEqual(self.server._screen_check(self.rect), (set(), set()))


class Gate(_Screen):
    """The real capture() on one live Hyprland session, sigA on wayland-9."""

    def setUp(self):
        super().setUp()
        s = self.server
        self.shots = Path(tempfile.mkdtemp(prefix="shots-", dir=self.bin))
        self.grabs, self.after = [], lambda: None
        self.active = {"at": [-800, 30], "size": [80, 70], "class": "editor"}
        self.selection, self.status = b"-800,30 80x70\n", {}
        self.instances = [{"instance": "sigA", "wl_socket": "wayland-9"}]
        self.enterContext(mock.patch.dict(os.environ, {"HYPRLAND_INSTANCE_SIGNATURE": "sigA", "WAYLAND_DISPLAY": "wayland-9",
                                                       "XDG_RUNTIME_DIR": "/run/fake"}))
        self.enterContext(mock.patch.object(s, "SHOTS", self.shots))
        self.enterContext(mock.patch.object(s.Desk, "dir", None))
        self.instance = self.enterContext(mock.patch.object(s.Desk, "instance", return_value=Path("/run/fake/hypr/sigA")))
        self.tools = {"grim", "slurp", "hyprctl"}
        self.enterContext(mock.patch.object(s.shutil, "which", side_effect=lambda t: t if t in self.tools else None))

    def answer(self, name):
        return {"instances": self.instances, "activewindow": self.active}[name] if name in ("instances", "activewindow") \
            else super().answer(name)

    def command(self, argv, **kw):
        if argv[0] == "slurp":
            return subprocess.CompletedProcess(argv, self.status.get("slurp", 0), self.selection, b"")
        if argv[0] == "grim":
            self.grabs.append(argv[1:-1])
            Path(argv[-1]).write_bytes(b"image")
            self.after()
            return subprocess.CompletedProcess(argv, self.status.get("grim", 0), b"", b"")
        return super().command(argv, **kw)

    def refused(self, needle, kind="screen", grabs=0, **by):
        self.grabs.clear()
        kept = set(self.shots.iterdir())
        with self.assertRaises(RuntimeError) as e:
            self.server.capture(kind, **by)
        text = str(e.exception)
        self.assertIn(needle, text)
        for secret in ("SECRET_TITLE", "bitwarden"):
            self.assertNotIn(secret, text)
        self.assertEqual(len(self.grabs), grabs)
        self.assertEqual(set(self.shots.iterdir()), kept, "a refused picture leaves no file")

    def test_a_private_window_refuses_by_default(self):
        self.clients = [self.window()]
        self.refused("a password manager")

    def test_a_private_window_refuses_every_kind_and_asker(self):
        self.clients = [self.window()]
        for by in ("user", "claude"):
            for kind in ("window", "region", "screen"):
                with self.subTest(by=by, kind=kind):
                    self.refused("a password manager", kind, by=by)

    def test_only_what_is_in_the_picture_counts(self):
        self.clients = [self.window(at=(5000, 40), workspace="3")]        # on the second monitor
        self.assertEqual(self.server.capture("window", by="user")["kind"], "window")
        self.refused("a password manager", "screen", by="user")

    def test_a_window_not_found_is_checked_as_the_whole_screen(self):
        self.active = {**self.active, "class": "Nixi"}
        self.assertEqual(self.server.capture("window", by="user")["kind"], "screen")
        self.clients = [self.window(at=(5000, 40), workspace="3")]
        self.refused("a password manager", "window", by="user")

    def test_what_appears_during_the_picture_refuses(self):
        def private(): self.clients = [self.window()]
        def other(): self.clients = [self.window(cls="editor", address="0x2")]
        def mail(): self.mail.return_value = True
        for appear, why in ((private, "a password manager"), (other, "screen contents changed"), (mail, "mail is visible")):
            with self.subTest(why=why):
                self.clients, self.after = [], appear
                self.refused(why, grabs=1, by="user")

    def test_cannot_tell_refuses(self):
        why = "screen capture unavailable"
        def broken(error=None, out=b"", code=4):
            def run(argv, **kw):
                if argv[0] != "hyprctl":
                    return self.command(argv, **kw)
                if error:
                    raise error
                return subprocess.CompletedProcess(argv, code, out, b"")
            return mock.patch.object(self.server, "_run", run)
        for case in (dict(error=FileNotFoundError("hyprctl")), dict(), dict(out=b"not json", code=0),
                     dict(error=subprocess.TimeoutExpired("hyprctl", 3))):
            with self.subTest(case=case), broken(**case):
                self.refused(why, by="user")
        self.monitors = {}
        self.refused("I can't tell if the screen is locked", by="user")
        self.monitors = [self.monitor("DP-1", "2")]
        del self.monitors[0]["solitaryBlockedBy"]
        self.refused("I can't tell if the screen is locked", by="user")
        self.monitors = [{}]
        self.refused("I can't tell if the screen is locked", by="user")
        self.monitors = ["odd"]
        self.refused(why, by="user")

    def test_the_checks_and_the_picture_are_one_session(self):
        why = "screen capture unavailable"
        self.instance.return_value = Path("/run/fake/hypr/sigB")
        self.refused(why, by="user")
        self.instance.return_value = Path("/run/fake/hypr/sigA")
        with mock.patch.object(self.server.Desk, "dir", Path("/run/fake/hypr/sigB")):
            self.refused(why, by="user")
        with mock.patch.dict(os.environ, {"HYPRLAND_INSTANCE_SIGNATURE": ""}):
            self.refused(why, by="user")
        for display in ("wayland-1", "/elsewhere/wayland-9", ""):
            with self.subTest(display=display), mock.patch.dict(os.environ, {"WAYLAND_DISPLAY": display}):
                self.refused(why, by="user")
        with mock.patch.dict(os.environ, {"WAYLAND_DISPLAY": "/run/fake/wayland-9"}):
            self.assertEqual(self.server.capture("screen", by="user")["kind"], "screen")
        self.instances = [{"instance": "sigB", "wl_socket": "wayland-9"}]
        self.refused(why, by="user")

    def test_nothing_private_works_as_before(self):
        self.clients = [self.window(cls="editor")]
        for kind, area, label in (("window", ["-g", "-800,30 80x70"], "your window"), ("region", ["-g", "-800,30 80x70"], "screen area"),
                                  ("screen", [], "screenshot")):
            for by in ("user", "claude"):
                with self.subTest(kind=kind, by=by):
                    self.grabs.clear()
                    got = self.server.capture(kind, by=by)
                    self.assertEqual((sorted(got), got["kind"], got["label"]), (["kind", "label", "path"], kind, label))
                    self.assertEqual(self.grabs, [area])
                    self.assertTrue(Path(got["path"]).is_file())

    def test_you_may_in_a_meeting_or_under_an_overlay_and_claude_may_not(self):
        self.overlay()
        self.assertEqual(self.server.capture("screen", by="user")["kind"], "screen")
        self.refused("a notification or overlay", by="claude")
        self.popups = []
        with mock.patch.object(self.server, "privacy_env_block", return_value="you're in a meeting"):
            self.assertEqual(self.server.capture("screen", by="user")["kind"], "screen")
            self.refused("in a meeting", by="claude")

    def test_failures_keep_their_words(self):
        self.status = {"slurp": 1}
        self.refused("cancelled", "region", by="user")
        self.status, self.selection = {}, b"bad"
        self.refused("unknown screen area", "region", by="user")
        self.status = {"grim": 1}
        self.refused("screenshot failed", grabs=1, by="user")
        self.tools = {"hyprctl", "spectacle"}                             # another tool picks its own area: never used here
        self.refused("no screenshot tool", by="user")

    def test_another_desktop(self):
        self.instance.return_value = None
        self.clients = [self.window()]
        with mock.patch.dict(os.environ, {"HYPRLAND_INSTANCE_SIGNATURE": "", "WAYLAND_DISPLAY": "wayland-test"}):
            got = self.server.capture("screen", by="user")
            self.assertEqual(got["note"], "private windows can't be checked on this desktop")
            Path(got["path"]).unlink()
            self.refused("private windows can't be checked on this desktop", by="claude")


if __name__ == "__main__":
    import unittest
    unittest.main()
