"""Phone command approval and audit, without running a command."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import nixi_env


class PhoneClickTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        home = folder.name
        env = nixi_env.server_env(dict(HOME=home, XDG_CONFIG_HOME=home,
                                       XDG_DATA_HOME=home, XDG_STATE_HOME=home), home)
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
        with mock.patch.dict(os.environ, env):
            import server
        cls.s = server

    def test_actions(self):
        for program in ("omarchy phone", "omarchy-phone"):
            for args in ("press Send", "type hello", "tap 1 2", "swipe 1 2 3 4", "key enter",
                         "open tel:1", "open https://x", "unknown", "$V", "status; rm x",
                         "status\ntrue", "read > out", "status | cat", "open *", "apps --find",
                         "controls --bad", "screenshot --scale zero"):
                with self.subTest(program=program, args=args):
                    self.assertTrue(self.s.click_only(program + " " + args))
        for cmd in ("adb shell input tap 1 1", "sudo -u me /bin/adb devices",
                    "env A=B /bin/omarchy phone press Send", "omar${U:-chy} phone tap"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.s.click_only(cmd))

    def test_per_verb_commands(self):
        """Upstream Omarchy ships one omarchy-phone-<verb> command per verb: called directly, the same rule holds."""
        for cmd in ("omarchy-phone-press Send", "omarchy-phone-type hello", "/x/bin/omarchy-phone-tap 1 2",
                    "omarchy-phone-open tel:1", "omarchy-phone-key enter", "omarchy-phone-swipe 1 2 3 4"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.s.click_only(cmd))
        for cmd in ("omarchy-phone-status", "omarchy-phone-read", "omarchy-phone-key back", "omarchy-phone-open Maps",
                    "omarchy-phone-scroll down"):
            with self.subTest(cmd=cmd):
                self.assertFalse(self.s.click_only(cmd))

    def test_built_phone_words_fail_closed(self):
        """An expansion or an interpreter can build the phone command: any bare omarchy with "phone" or an expansion asks (#242 review)."""
        for cmd in ("omarchy $(echo phone) press Send", "omarchy `echo phone` press Send", "p=phone; omarchy $p press Send",
                    "omarchy ph*ne press Send", "omarchy ph?ne press Send",
                    "python3 -c \"import subprocess; subprocess.run(['omarchy','phone','press','Send'])\"",
                    "omarchy phone open -x", "omarchy phone open --text", "omarchy phone scroll down --text",
                    "omarchy phone --device -x status", "omarchy phone open '-x'"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.s.click_only(cmd))
        for cmd in ("omarchy theme set nord", "omarchy-theme-set nord", "ls ~/phone-backups"):
            with self.subTest(cmd=cmd):
                self.assertFalse(self.s.click_only(cmd))

    def test_herdr_write_mentioning_adb_audits_as_herdr(self):
        self.assertEqual(self.s.send_detail('herdr pane write 3 "adb devices"')["kind"], "herdr")

    def test_read_only(self):
        for program in ("omarchy phone", "omarchy-phone"):
            for args in ("status", "apps", "apps --find Maps", "controls", "controls --find Send",
                         "controls --role button --boxes", "read", "screenshot",
                         "screenshot --scale 2 --jpeg", "key back", "key home", "key recents",
                         "scroll up", "scroll down list", "scroll left", "scroll right",
                         "open Spotify", "--json key --device emulator-5554 home --no-changes"):
                with self.subTest(program=program, args=args):
                    self.assertFalse(self.s.click_only(program + " " + args))

    def test_audit(self):
        for flags, serial in (("", ""), ("--device abc ", "abc")):
            self.assertEqual(self.s.send_detail("omarchy phone " + flags + "press Send --text SENTINEL"),
                             {"kind": "phone", "verb": "press", "device": serial})

        self.assertEqual(self.s.send_detail('omarchy-phone type --text "--device" SENTINEL'),
                         {"kind": "phone", "verb": "type", "device": ""})
        self.assertEqual(self.s.send_detail("omarchy-phone read; echo --device SENTINEL"),
                         {"kind": "phone", "verb": "unknown", "device": ""})

    def test_bridge_timeout(self):
        options = [{"kind": k, "id": k} for k in ("allow_once", "allow_always", "reject_once")]
        with mock.patch.object(self.s.BUS, "pub") as pub:
            answer = self.s.Approvals().ask_bridge("Phone", options, command="omarchy phone press Send",
                                                   confirm=None, timeout=0.01)
        card, = [call.kwargs for call in pub.call_args_list if call.kwargs["t"] == "approve"]
        self.assertEqual((card["confirm"], card["always"], answer), ("click", False, "reject_once"))


if __name__ == "__main__":
    unittest.main()
