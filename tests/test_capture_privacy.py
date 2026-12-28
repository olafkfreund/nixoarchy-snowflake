"""#265: private windows stay out of capture()'s screenshots. Fake hyprctl, slurp and grim; never the live desktop."""

import json
import subprocess
from unittest import mock

import test_camera as camera

EVERYWHERE = (-(1 << 30), -(1 << 30), 1 << 31, 1 << 31)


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


if __name__ == "__main__":
    import unittest
    unittest.main()
