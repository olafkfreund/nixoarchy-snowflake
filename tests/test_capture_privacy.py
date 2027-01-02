"""#265: private windows stay out of capture()'s screenshots. Fake hyprctl, slurp and grim; never the live desktop."""

import contextlib
import io
import json
import os
import re
import subprocess
import tempfile
import threading
from pathlib import Path
from unittest import mock

import test_camera as camera


class Painter:
    """hyprctl's getprop and set_prop for no_screen_share (#322). It keeps one value per window, as Hyprland does."""

    def __init__(self, known=False):
        self.speed, self.known, self.on, self.sent, self.deaf, self.lost, self.lie = .01, known, {}, [], False, False, {}

    def __call__(self, argv):
        out = b"ok\n"
        if argv[1] == "animations":
            return subprocess.CompletedProcess(argv, 0, json.dumps([[{"name": "workspaces", "enabled": True, "speed": self.speed}]]).encode(), b"")
        if argv[1] == "getprop":
            address = argv[2].removeprefix("address:")
            if argv[3:] != ["no_screen_share", "-j"]:
                raise AssertionError(argv)
            if address in self.lie:
                if isinstance(self.lie[address], Exception):
                    raise self.lie[address]
                out = self.lie[address]
            else:
                out = json.dumps({"no_screen_share": self.on.get(address, False)}).encode() if self.known else b"prop not found"
        else:
            address, value = re.fullmatch(r'hl\.dsp\.window\.set_prop\(\{ window = "address:(0x[0-9a-f]+)", prop = "no_screen_share", value = "(1|unset)" \}\)', argv[2]).groups()
            self.sent.append((address, value))
            if not self.deaf:
                self.on[address] = value == "1"
            if self.lost:
                raise subprocess.TimeoutExpired("hyprctl", 3)
            out = b"error: no" if self.deaf else out
        return subprocess.CompletedProcess(argv, 0, out, b"")


class _Screen(camera._CamBase):
    """A two-monitor Hyprland with no windows, answered by a fake _run that knows only the commands it lists."""

    def setUp(self):
        super().setUp()
        self.clients, self.popups, self.paint = [], [], Painter()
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
        if argv[:2] in (["hyprctl", "getprop"], ["hyprctl", "dispatch"], ["hyprctl", "animations"]):
            return self.paint(argv)
        assert argv[0] == "hyprctl" and argv[2:] == ["-j"], f"unknown command: {argv}"
        return subprocess.CompletedProcess(argv, 0, json.dumps(self.answer(argv[1])).encode(), b"")

    def overlay(self):
        self.popups = [{"namespace": "mako", "x": -799, "y": 40, "w": 20, "h": 20}]


class Check(_Screen):
    rect = (-800, 30, 80, 70)

    def check(self, by):
        return self.server._screen_check(self.rect, by)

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
            self.assertEqual(self.check(by), ({"0x1"}, set(), set()))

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
            self.assertEqual(self.check("user"), (set(), set(), set()))
        with mock.patch.object(self.server, "privacy_env_block", return_value="you're in a meeting"):
            self.refused("claude", "in a meeting")
            self.assertEqual(self.check("user"), (set(), set(), set()))
        self.overlay()
        self.refused("claude", "a notification or overlay", RuntimeError)
        self.assertEqual(self.check("user"), (set(), set(), set()))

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

    def test_a_private_window_is_black(self):
        self.paint.known = True
        seen = []
        self.after = lambda: seen.append(dict(self.paint.on))
        for by in ("user", "claude"):
            for kind in ("window", "region", "screen"):
                with self.subTest(by=by, kind=kind):
                    self.clients = [self.window(), self.window(at=(-760, 40), cls="editor", address="0x2"), self.window(workspace="9", address="0x3")]
                    self.paint.sent.clear()
                    got = self.server.capture(kind, by=by)
                    self.assertEqual(got["note"], "a private window is black in it")
                    self.assertNotRegex(json.dumps(got), "SECRET_TITLE|bitwarden|password")
                    self.assertEqual(seen[-1], {"0x1": True, "0x3": True})            # also the one on another workspace: it may slide in
                    self.assertEqual(self.paint.sent, [("0x1", "1"), ("0x3", "1"), ("0x1", "unset"), ("0x3", "unset")])

    def test_no_note_when_nothing_black_is_in_the_picture(self):
        self.paint.known = True
        for private in (self.window(workspace="9"), self.window(at=(5000, 40), workspace="3")):
            self.clients = [private]
            self.assertNotIn("note", self.server.capture("window", by="user"))

    def test_still_refused(self):
        self.paint.known = True
        self.clients = [self.window(cls="pinentry-gtk")]
        self.refused("a credential prompt", by="user")
        for prompt in ({"class": "pinentry-qt", "title": "Unlock KeePassXC"}, {"class": "keepassxc", "initialClass": "polkit-agent"}):
            self.clients = [{**self.window(), **prompt}]                               # also a prompt that names a password manager
            self.refused("a password manager", by="user")
        self.clients = [{**self.window(at=(-800, 30)), "size": [80, 70]}]             # the window you asked for is the private one
        for kind in ("window", "region"):
            self.refused("a password manager", kind, by="user")
        self.assertIn("note", self.server.capture("screen", by="user"))

    def test_only_a_clear_yes_counts(self):
        self.paint.known, self.clients = True, [self.window()]
        unavailable = "screen capture unavailable"
        for answer, why in ((b'{"no_screen_share": false}', "a password manager"), (b"window not found", "a password manager"), (b'{"no_screen_share": 1}', "a password manager"),
                            (b'{"no_screen_share": "true"}', "a password manager"), (b"[true]", "a password manager"),
                            (subprocess.TimeoutExpired("hyprctl", 3), unavailable), (OSError("gone"), unavailable)):
            with self.subTest(answer=answer):
                self.paint.lie = {"0x1": answer}
                self.refused(why, by="user")
        self.paint.lie, self.paint.deaf = {}, True
        self.refused("a password manager", by="user")
        self.clients = [self.window(workspace="9")]                                    # it can slide in while the workspace changes
        self.refused("another workspace", by="user")
        self.paint.known = False                                                       # an older Hyprland: as before
        self.assertNotIn("note", self.server.capture("screen", by="user"))

    def test_black_at_both_checks(self):
        self.paint.known = True
        def light(): self.paint.on["0x1"] = False
        def second(): self.clients.append(self.window(address="0x2"))
        def gone(): self.clients.clear()
        def turned(): self.clients[-1] = self.window(cls="editor")
        for change, why in ((light, "a password manager"), (second, "a password manager"), (gone, "screen contents changed"), (turned, "screen contents changed")):
            with self.subTest(change=change.__name__):
                self.clients, self.after = [self.window()], change
                self.refused(why, grabs=1, by="user")
                self.assertFalse(self.paint.on["0x1"])

    def test_the_window_is_as_before(self):
        self.paint.known, self.clients = True, [self.window()]
        self.paint.on = {"0x1": True}                                                  # the person's own rule: not touched
        self.assertIn("note", self.server.capture("screen", by="user"))
        self.assertEqual((self.paint.sent, self.paint.on), ([], {"0x1": True}))
        answers = [subprocess.TimeoutExpired("hyprctl", 3)]                            # unknown at first: it may be theirs
        real = self.server._black
        with mock.patch.object(self.server, "_black", side_effect=lambda a: (_ for _ in ()).throw(answers.pop()) if answers else real(a)):
            self.assertIn("note", self.server.capture("screen", by="user"))
        self.assertEqual(self.paint.sent, [])
        self.paint.on, self.status = {}, {"grim": 1}
        self.refused("screenshot failed", grabs=1, by="user")
        self.assertEqual(self.paint.on, {"0x1": False})
        self.paint.sent.clear()
        self.status, self.paint.lost = {}, True                                        # set, but the answer got lost
        with contextlib.redirect_stderr(io.StringIO()) as log:
            self.server.capture("screen", by="user")
        self.assertEqual(self.paint.sent, [("0x1", "1"), ("0x1", "unset")])
        self.assertNotRegex(log.getvalue(), "SECRET_TITLE|bitwarden|password")

    def test_waits_until_nothing_moves(self):
        self.paint.known, self.paint.speed = True, 4
        naps, private = [], self.window(workspace="9")
        def other(): self.monitors[1]["activeWorkspace"] = {"name": "4"}
        def special(): self.monitors[1]["specialWorkspace"] = {"name": "special:x"}
        def dragged(): self.clients[0]["at"] = [-700, 90]
        for change in (other, special, dragged):
            for late in (False, True):
                with self.subTest(change=change.__name__, late=late):
                    self.monitors = [self.monitor("DP-1", "2"), self.monitor("DP-2", "3")]
                    self.clients, self.after = [dict(private)], change if late else lambda: None
                    with mock.patch.object(self.server.time, "sleep", side_effect=lambda t: (naps.append(t), late or change())):
                        self.refused("screen contents changed", grabs=int(late), by="user")
        self.assertEqual({round(t, 2) for t in naps}, {.45})
        self.after = lambda: None
        self.paint.speed = 100
        self.refused("screen capture unavailable", by="user")
        self.clients = [self.window(cls="editor")]                                     # nothing private: no wait
        with mock.patch.object(self.server.time, "sleep", side_effect=AssertionError("waited")):
            self.assertNotIn("note", self.server.capture("screen", by="user"))

    def test_you_are_told_when_the_agent_took_it(self):
        s = self.server
        for by, note, want in (("claude", s.SHOT_BLACK, 1), ("claude", None, 0), ("user", s.SHOT_BLACK, 0)):
            h = object.__new__(s.Handler)
            h.path, h.headers = "/api/capture", {"Host": "localhost", "X-Nixi-Token": s.TOOL_TOKEN if by == "claude" else s.TOKEN}
            shot = {"kind": "screen", "path": "/p.jpg", "label": "screenshot", **({"note": note} if note else {})}
            with self.subTest(by=by, note=note), mock.patch.object(s, "BRIDGED", False), mock.patch.object(s, "consent_ask", return_value=None), \
                 mock.patch.object(s, "consent_still", return_value=True), mock.patch.object(s, "capture", return_value=shot), \
                 mock.patch.object(s.BUS, "pub") as pub, mock.patch.object(h, "_json", create=True) as answer, \
                 mock.patch.object(h, "_host_ok", return_value=True), mock.patch.object(h, "_body", return_value=json.dumps({"kind": "screen", "by": by}).encode()):
                h.do_POST()
            answer.assert_called_once_with(shot)
            told = [c.kwargs["text"] for c in pub.call_args_list if c.kwargs["t"] == "note"]
            self.assertEqual(told, ["The agent took a picture of your screen: a private window is black in it."] * want)

    def test_an_attached_picture_says_so(self):
        picture = self.server.DATA_DIR / "p.jpg"
        picture.write_bytes(b"x")
        for live in (False, True):
            for note, told in (("a private window is black in it", True), (None, False), ("something else", False)):
                text = self.server.attach_prompt([{"kind": "screen", "path": str(picture), "live": live, "note": note}])
                self.assertEqual("A black box in it hides a private window." in text, told)

    def test_one_picture_at_a_time(self):
        self.paint.known, self.clients = True, [self.window()]
        busy, go, seen = threading.Event(), threading.Event(), []

        def slow():
            seen.append(self.paint.on["0x1"])
            if len(seen) == 1:
                busy.set()
                go.wait(5)
                seen.append(self.paint.on["0x1"])                                       # the second picture must not have ended it
        self.after = slow
        threads = [threading.Thread(target=self.server.capture, args=("screen", "user")) for _ in range(2)]
        threads[0].start()
        self.assertTrue(busy.wait(5))
        threads[1].start()
        threads[1].join(0.3)
        self.assertTrue(threads[1].is_alive())
        go.set()
        for t in threads:
            t.join(5)
        self.assertEqual((seen, self.paint.on), ([True] * 3, {"0x1": False}))

    def test_see_prints_the_note(self):
        s = self.server
        (s.DATA_DIR / "runtime.json").write_text(json.dumps({"port": 1, "tool_token": "t"}))
        for note, want in (({"note": "a private window is black in it"}, "screenshot, a private window is black in it — open"), ({}, "screenshot — open")):
            answer = io.BytesIO(json.dumps({"path": "/p.jpg", "label": "screenshot", **note}).encode())
            with mock.patch("urllib.request.urlopen", return_value=answer), mock.patch.object(s.sys, "argv", ["server.py", "--see", "screen"]), \
                 contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit) as end:
                s.main()
            self.assertEqual(end.exception.code, 0)
            self.assertIn(want, out.getvalue())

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
