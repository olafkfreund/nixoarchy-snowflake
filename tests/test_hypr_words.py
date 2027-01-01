"""Key questions, workspaces and windows without the model (#318). A stand-in for hyprctl, never the live one."""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import quick

SECRET = "curl -H token-4711 example.org"


def bind(about, mods=64, key="", code=0, **more):
    return {"description": about, "modmask": mods, "key": key, "keycode": code, "submap": "", "mouse": False, "arg": SECRET, **more}


BINDS = [bind("Close window", key="W"), bind("Close window", key="Q"), bind("Move window to workspace 3", 65, code=12), bind("Full screen", key="F"),
         bind("Mute", 0, "XF86AudioMute"), bind("", key="X"), bind("Grow window", key="G", submap="resize"), bind("Drag window", key="mouse:272", mouse=True),
         bind("Close all windows", 12, "DELETE")]
WINS = [{"address": "0xa1", "class": "Nixi", "initialClass": "x", "focusHistoryID": 0}, {"address": "0xa2", "class": "x", "initialClass": "Nixi", "focusHistoryID": 1},
        {"address": "0xb3", "class": "foot", "initialClass": "foot", "focusHistoryID": 3}, {"address": "0xb2", "class": "gimp", "initialClass": "gimp", "focusHistoryID": 2},
        {"address": "0xc4", "class": "never", "initialClass": "never", "focusHistoryID": -1}, {"address": "0xc5", "class": "gone", "mapped": False, "focusHistoryID": 1}]


class HyprWordsTest(unittest.TestCase):
    def setUp(self):
        self.calls, self.binds, self.wins, self.reply = [], BINDS, WINS, "ok"
        self.enterContext(mock.patch.dict(os.environ, HYPRLAND_INSTANCE_SIGNATURE="test"))
        self.enterContext(mock.patch.object(quick.subprocess, "run", self.run_))
        self.enterContext(mock.patch.object(quick.subprocess, "Popen", side_effect=AssertionError("started a program")))
        self.enterContext(mock.patch.object(quick, "_find_project", lambda name: ("workspace", "/w") if "workspace" in name else None))

    def run_(self, cmd, **_):
        self.calls.append(cmd)
        out = {"binds": json.dumps(self.binds), "clients": json.dumps(self.wins)}.get(cmd[1], self.reply)
        return mock.Mock(returncode=0, stdout=out)

    def sent(self, said):
        self.calls.clear()
        quick.handle(said)
        return [c[2] for c in self.calls if c[:2] == ["hyprctl", "dispatch"]]

    def test_keys(self):
        for said, want in (("Which key closes a window?", "Super+W or Super+Q: Close window."), ("hey nixi, what's the shortcut for full screen", "Super+F: Full screen."),
                           ("what is the key to move a window to workspace 3", "Super+Shift+3: Move window to workspace 3."), ("which key do I press to mute?", "XF86AudioMute: Mute.")):
            with self.subTest(said):
                self.calls.clear()
                got = quick.handle(said)["say"]
                self.assertTrue(got.startswith(want), got)
                self.assertNotIn("Move window", got.replace(want, ""))
                self.assertNotIn("4711", got)
                self.assertEqual(self.calls, [["hyprctl", "binds", "-j"]])

    def test_a_key_without_an_answer_is_the_agents(self):
        for said in ("which key do I press to unmute the sound", "what key is this song in", "which key grows a window", "which key drags a window", "which key is it"):
            with self.subTest(said):
                self.calls.clear()
                self.assertIsNone(quick.handle(said))
                self.assertLessEqual(len(self.calls), 1)         # (the list was read; nothing was muted)
        self.binds = "nonsense"
        self.assertIsNone(quick.handle("which key closes a window"))

    def test_commands(self):
        to = 'window = "address:0xb2"'
        for said, want in (("go to workspace 3", "hl.dsp.focus({ workspace = 3 })"), ("switch to workspace ten", "hl.dsp.focus({ workspace = 10 })"),
                           ("next workspace", 'hl.dsp.focus({ workspace = "e+1" })'), ("go to the previous workspace", 'hl.dsp.focus({ workspace = "e-1" })'),
                           ("last workspace", 'hl.dsp.focus({ workspace = "previous" })'),
                           ("move this window to workspace four", f"hl.dsp.window.move({{ {to}, workspace = 4, follow = true }})"),
                           ("make this window full screen", f'hl.dsp.window.fullscreen({{ {to}, action = "set", mode = "fullscreen" }})'),
                           ("leave full screen", f'hl.dsp.window.fullscreen({{ {to}, action = "unset", mode = "fullscreen" }})'),
                           ("float this window", f'hl.dsp.window.float({{ {to}, action = "set" }})'), ("tile this window", f'hl.dsp.window.float({{ {to}, action = "unset" }})')):
            with self.subTest(said):
                self.assertEqual(self.sent(said), [want])

    def test_a_window_that_cannot_be_named(self):
        for wins in ([], WINS[:2], [{"address": '0xb2" }) os.exit(', "class": "x", "focusHistoryID": 2}]):
            self.wins = wins
            self.assertEqual(self.sent("float this window"), [])
        self.wins, self.reply = WINS, "window not found"
        self.assertEqual(len(self.sent("float this window")), 1)      # (gone meanwhile: no second try on another one)
        self.assertIn("didn't", quick.handle("float this window")["say"])

    def test_everything_else_as_before(self):
        for said in ("close this window", "go to workspace 30", "make the window in the living room full screen", "what workspace am i on", "explain workspace 3"):
            with self.subTest(said):
                self.assertEqual(self.sent(said), [])
        self.assertEqual(quick.handle("switch to the workspace project")["cd"], "/w")
        with mock.patch.dict(os.environ):
            del os.environ["HYPRLAND_INSTANCE_SIGNATURE"]
            self.calls.clear()
            for said in ("which key closes a window", "go to workspace 3", "float this window"):
                self.assertIsNone(quick.handle(said))
            self.assertEqual(self.calls, [])

    def test_recognising_runs_nothing(self):
        for said in ("which key closes a window", "go to workspace 3", "last workspace", "move this window to workspace 3", "leave full screen", "tile this window"):
            self.assertTrue(quick.matches(said), said)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
