"""Phrase matching and quick-route dispatch for phone screen commands (#242)."""

import json
import unittest
from unittest import mock

from test_speakable import _ServerEnv


class PhoneScreenTest(_ServerEnv):
    def test_screen_phrases(self):
        cases = (
            ({"do": "screen_read"},
             "what's on my phone screen", "hva står på telefonskjermen", "co jest na ekranie telefonu"),
            ({"do": "screen_key", "key": "home"},
             "go home on my phone", "gå til startskjermen på telefonen", "przejdź do ekranu głównego na telefonie"),
            ({"do": "screen_key", "key": "back"},
             "go back on my phone", "gå tilbake på telefonen", "cofnij na telefonie"),
            ({"do": "screen_scroll", "direction": "down"},
             "scroll down on my phone", "rull ned på telefonen", "przewiń w dół na telefonie"),
            ({"do": "screen_scroll", "direction": "up"},
             "scroll up on my phone", "rull opp på telefonen", "przewiń w górę na telefonie"),
            ({"do": "screen_locked"},
             "is my phone locked", "er telefonen låst", "czy telefon jest zablokowany"),
            ({"do": "screen_front"},
             "what's open on my phone", "hva er åpent på telefonen", "co jest otwarte na telefonie"),
        )
        s = self.server
        for expected, *phrases in cases:
            for code, phrase in zip(("en", "nb", "pl"), phrases):
                with self.subTest(code=code, phrase=phrase), mock.patch.object(s.lang, "active", code):
                    self.assertEqual(s.quick.handle(phrase + "?"), {"phone": expected})
                    self.assertEqual(s.quick.handle(phrases[0]), {"phone": expected})

    def test_device_phrases(self):
        """#246 step 1: {device} templates carry the spoken device, spelled as said, per language; English is the fallback."""
        open_ = lambda app, dev: {"do": "screen_open", "app": app, "device": dev}
        cases = (
            ("en", "open Google Maps on my phone", open_("google maps", "phone")),
            ("nb", "åpne Google Maps på telefonen", open_("google maps", "telefonen")),
            ("pl", "otwórz Google Maps na telefonie", open_("google maps", "telefonie")),
            ("en", "open Spotify on my tablet", open_("spotify", "tablet")),
            ("nb", "åpne Spotify på nettbrettet", open_("spotify", "nettbrettet")),
            ("pl", "otwórz Spotify na tablecie", open_("spotify", "tablecie")),
            ("en", "open Spotify on the Pixel", open_("spotify", "pixel")),
            ("nb", "åpne Spotify på Pixelen", open_("spotify", "pixelen")),
            ("pl", "otwórz Spotify na Pixelu", open_("spotify", "pixelu")),
            ("nb", "open Spotify on the Pixel", open_("spotify", "pixel")),          # English fallback, English spelling
            ("en", "open google maps on the pixel", open_("google maps", "pixel")),
            ("en", "open the door on the left", open_("the door", "left")),
            ("en", "what's on the Pixel's screen", {"do": "screen_read", "device": "pixel"}),
            ("en", "what’s on the Pixel screen", {"do": "screen_read", "device": "pixel"}),
            ("nb", "hva står på skjermen til Pixelen", {"do": "screen_read", "device": "pixelen"}),
            ("pl", "co jest na ekranie Pixela", {"do": "screen_read", "device": "pixela"}),
            ("en", "go home on the Pixel", {"do": "screen_key", "key": "home", "device": "pixel"}),
            ("nb", "gå tilbake på nettbrettet", {"do": "screen_key", "key": "back", "device": "nettbrettet"}),
            ("pl", "przewiń w dół na tablecie", {"do": "screen_scroll", "direction": "down", "device": "tablecie"}),
            ("en", "scroll up on the tablet", {"do": "screen_scroll", "direction": "up", "device": "tablet"}),
            ("en", "is the Pixel locked", {"do": "screen_locked", "device": "pixel"}),
            ("nb", "er nettbrettet låst", {"do": "screen_locked", "device": "nettbrettet"}),
            ("pl", "co jest otwarte na tablecie", {"do": "screen_front", "device": "tablecie"}),
            ("en", "what's open on the Pixel", {"do": "screen_front", "device": "pixel"}),
        )
        s = self.server
        for code, phrase, expected in cases:
            with (self.subTest(code=code, phrase=phrase), mock.patch.object(s.lang, "active", code),
                  mock.patch.object(s.quick, "cfg", s.CFG, create=True)):
                self.assertEqual(s.quick.handle(phrase), {"phone": expected})
                self.assertNotIn("device", (s.quick.handle(phrase, device_templates=False) or {}).get("phone", {}))

    def test_exact_phrases_carry_no_device(self):
        s = self.server
        for code, phrase in (("en", "go back on my phone"), ("en", "what's on my phone screen"), ("nb", "er telefonen låst"),
                             ("pl", "cofnij na telefonie"), ("en", "phone status")):
            with self.subTest(code=code, phrase=phrase), mock.patch.object(s.lang, "active", code):
                self.assertNotIn("device", s.quick.handle(phrase)["phone"])

    def test_dry_matcher_device_words(self):
        s = self.server
        with mock.patch.object(s.lang, "active", "en"), mock.patch.object(s.quick, "cfg", s.CFG, create=True):
            self.assertFalse(s.quick.matches("open the door on the left"))
            self.assertTrue(s.quick.matches("open spotify on my tablet"))
        with mock.patch.object(s.lang, "active", "pl"), mock.patch.object(s.quick, "cfg", s.CFG, create=True):
            self.assertTrue(s.quick.matches("otwórz spotify na tablecie"))

    def test_bare_moves_are_not_phone_actions(self):
        s = self.server
        for code, phrase in (("en", "scroll up"), ("nb", "rull opp"), ("pl", "przewiń w górę"), ("en", "go back"), ("en", "go home")):
            with self.subTest(code=code, phrase=phrase), mock.patch.object(s.lang, "active", code):
                self.assertNotIn("phone", s.quick.handle(phrase) or {})

    def test_open_passes_colon_to_phone_quick_for_refusal(self):
        s = self.server
        with mock.patch.object(s.lang, "active", "en"):
            self.assertEqual(s.quick.handle("open tel:123 on my phone"),
                             {"phone": {"do": "screen_open", "app": "tel:123", "device": "phone"}})

    def test_existing_phone_phrases(self):
        s = self.server
        cases = (
            ({"do": "read"}, "read my texts", "les meldingene mine", "przeczytaj moje wiadomości"),
            ({"do": "ring", "name": None, "generic": True},
             "find my phone", "finn telefonen min", "znajdź mój telefon"),
            ({"do": "status", "name": None}, "phone status", "telefonstatus", "status telefonu"),
        )
        for expected, *phrases in cases:
            for code, phrase in zip(("en", "nb", "pl"), phrases):
                with self.subTest(code=code, phrase=phrase), mock.patch.object(s.lang, "active", code):
                    self.assertEqual(s.quick.handle(phrase), {"phone": expected})

    def test_call_and_ring_collisions(self):
        s = self.server
        with mock.patch.object(s.lang, "active", "nb"), mock.patch.object(s.quick, "phone_device_name") as known:
            known.return_value = False
            self.assertEqual(s.quick.handle("ring Anna"), {"phone": {"do": "call", "target": "anna"}})
            known.return_value = True
            self.assertEqual(s.quick.handle("ring Anna"), {"phone": {"do": "ring", "name": "anna"}})
        with mock.patch.object(s.lang, "active", "pl"):
            self.assertEqual(s.quick.handle("zadzwoń do Anny"), {"phone": {"do": "call", "target": "anny"}})
            self.assertEqual(s.quick.handle("zadzwoń na Pixela"), {"phone": {"do": "ring", "name": "pixela"}})

    def test_whatsapp_diversion(self):
        s = self.server
        handler = mock.Mock(path="/api/quick", headers={"Host": "127.0.0.1", "X-Nixi-Token": s.TOKEN})
        handler._host_ok = lambda: s.Handler._host_ok(handler)
        handler._body.return_value = json.dumps({"text": "open WhatsApp on my phone"}).encode()
        with (mock.patch.object(s.lang, "active", "en"),
              mock.patch.object(s, "phone_quick", return_value={"say": "Phone stub"}) as phone_quick,
              mock.patch.object(s, "wa_quick", return_value={"say": "WhatsApp stub"}) as wa_quick,
              mock.patch.object(s, "BRIDGED", False),
              mock.patch.object(s.recall, "answer", return_value=None)):
            s.Handler.do_POST(handler)
            phone_quick.assert_called_once()                # (the WhatsApp guard's one status probe rides along as _status)
            act = {k: v for k, v in phone_quick.call_args.args[0].items() if k != "_status"}
            self.assertEqual(act, {"do": "screen_open", "app": "whatsapp", "device": "phone"})
            wa_quick.assert_not_called()
            handler._json.assert_called_once_with({"handled": True, "say": "Phone stub"})

            handler._json.reset_mock()
            handler._body.return_value = json.dumps({"text": "open WhatsApp"}).encode()
            s.Handler.do_POST(handler)
            wa_quick.assert_called_once_with({"do": "read"})
            self.assertEqual(phone_quick.call_count, 1)
            handler._json.assert_called_once_with({"handled": True, "say": "WhatsApp stub"})




PICK_REASON = "More than one phone is connected. Pick one with --device"


def discovery_err(pairs):
    """Omarchy's exact two stderr lines for several devices (device.py pick(), cli.py main() with --json)."""
    return PICK_REASON + "\n" + json.dumps({"candidates": [{"serial": s, "model": m} for s, m in pairs]}, ensure_ascii=False) + "\n"


class FakeOmarchy:
    """#246: a fake `omarchy` on PATH, driven by a JSON spec of replies; never a phone, adb or the real tool.
    Reply keys: "<verb>:<serial>" for a --device run, then "<verb>", then "*"; each {"out", "err", "rc"}."""

    def setUp(self):
        super().setUp()
        import os
        import sys
        import tempfile
        self.bin = tempfile.mkdtemp(prefix="nixi-phone-bin-")
        self.log = os.path.join(self.bin, "argv.log")
        script = f"""#!{sys.executable}
import json, os, sys
d = os.path.dirname(os.path.abspath(__file__))
a = sys.argv[1:]
with open(os.path.join(d, "argv.log"), "a") as f:
    f.write("\\t".join(a) + "\\n")
with open(os.path.join(d, "spec.json")) as f:
    spec = json.load(f)
verb = a[1] if len(a) > 1 else ""
dev = a[a.index("--device") + 1] if "--device" in a[:-1] else None
r = (spec.get(verb + ":" + dev) if dev else None) or spec.get(verb) or spec.get("*") or {{}}
sys.stdout.write(r.get("out", ""))
sys.stderr.write(r.get("err", ""))
sys.stderr.flush()
sys.stderr.buffer.write(bytes.fromhex(r.get("err_hex", "")))
sys.exit(r.get("rc", 0))
"""
        for name in ("omarchy", "omarchy-phone-status"):
            path = os.path.join(self.bin, name)
            with open(path, "w") as f:
                f.write(script)
            os.chmod(path, 0o755)
        self.fake({})
        self.path = mock.patch.dict(os.environ, {"PATH": self.bin + os.pathsep + os.environ.get("PATH", "")})
        self.path.start()
        self.addCleanup(self.path.stop)
        self.cfg = mock.patch.dict(self.server.CFG, {"phone_screen_on": True})
        self.cfg.start()
        self.addCleanup(self.cfg.stop)

    def fake(self, replies):
        import os
        with open(os.path.join(self.bin, "spec.json"), "w") as f:
            json.dump(replies, f)
        if os.path.exists(self.log):
            os.remove(self.log)

    def api_quick(self, text, mem=None):
        s = self.server
        handler = mock.Mock(path="/api/quick", headers={"Host": "127.0.0.1", "X-Nixi-Token": s.TOKEN})
        handler._host_ok = lambda: s.Handler._host_ok(handler)
        handler._body.return_value = json.dumps({"text": text}).encode()
        with mock.patch.object(s, "BRIDGED", False), mock.patch.object(s.recall, "answer", return_value=mem):
            s.Handler.do_POST(handler)
        return handler._json.call_args.args[0]

    def argv(self):
        try:
            with open(self.log) as f:
                return [line.rstrip("\t").split("\t") for line in f.read().splitlines()]
        except FileNotFoundError:
            return []


class PhoneScreenRunTest(FakeOmarchy, _ServerEnv):
    """The runner, the private read card and the gates, with a fake `omarchy` on PATH (no phone, no adb) (#242)."""

    def setUp(self):
        import os
        import stat
        super().setUp()                                   # FakeOmarchy: the bin folder on PATH and the switch on (#246)
        self.os = os
        self.status = {"serial": "s1", "locked": False, "secure": True, "app": {"package": "com.x", "title": "Maps"}}
        self.write_fake(0, json.dumps(self.status), act_out="SENTINEL-OUT")
        self.stat = stat

    def write_fake(self, status_rc, status_out, act_out="", act_rc=0, read_out="SCREEN-SECRET line"):
        import os
        import stat
        script = f"""#!/bin/sh
for a in "$@"; do printf '%s\\t' "$a"; done >> {self.log}; echo >> {self.log}
echo SENTINEL-ERR >&2
case "$2" in
  status) printf '%s' '{status_out}'; exit {status_rc} ;;
  read) printf '%s' '{read_out}'; exit 0 ;;
  *) printf '%s' '{act_out}'; exit {act_rc} ;;
esac
"""
        for name in ("omarchy", "omarchy-phone-status"):
            path = os.path.join(self.bin, name)
            with open(path, "w") as f:
                f.write(script)
            os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)

    def quick(self, action):
        return self.server.phone_quick(action)

    def test_examples_reach_argv_through_api_quick(self):
        """Every en, nb and pl example of the plan, through /api/quick, to the fake's argv (#242 O1)."""
        import contextlib
        import io
        s = self.server
        examples = (
            (["phone", "open", "google maps", "--no-changes"],
             "open Google Maps on my phone", "åpne Google Maps på telefonen", "otwórz Google Maps na telefonie"),
            (["phone", "open", "whatsapp", "--no-changes"],
             "open WhatsApp on my phone", "åpne WhatsApp på telefonen", "otwórz WhatsApp na telefonie"),
            (["phone", "key", "home", "--no-changes"],
             "go home on my phone", "gå til startskjermen på telefonen", "przejdź do ekranu głównego na telefonie"),
            (["phone", "key", "back", "--no-changes"],
             "go back on my phone", "gå tilbake på telefonen", "cofnij na telefonie"),
            (["phone", "scroll", "down", "--no-changes"],
             "scroll down on my phone", "rull ned på telefonen", "przewiń w dół na telefonie"),
            (["phone", "scroll", "up", "--no-changes"],
             "scroll up on my phone", "rull opp på telefonen", "przewiń w górę na telefonie"),
            (None, "is my phone locked", "er telefonen låst", "czy telefon jest zablokowany"),
        )
        err = io.StringIO()
        with mock.patch.object(s.BUS, "pub") as pub, contextlib.redirect_stderr(err):
            for argv, *phrases in examples:
                for code, phrase in zip(("en", "nb", "pl"), phrases):
                    with self.subTest(code=code, phrase=phrase), mock.patch.object(s.lang, "active", code):
                        if self.os.path.exists(self.log):
                            self.os.remove(self.log)
                        r = self.api_quick(phrase)
                        self.assertTrue(r.get("handled"), r)
                        self.assertNotIn("SENTINEL", json.dumps(r))
                        want = [["phone", "status", "--json"]] + ([argv] if argv else [])
                        self.assertEqual(self.argv(), want)
        self.assertNotIn("SENTINEL", err.getvalue())
        self.assertFalse(any("SENTINEL" in json.dumps(c.kwargs, default=str) for c in pub.call_args_list))

    def test_missing_and_off(self):
        s = self.server
        with mock.patch.object(s.shutil, "which", return_value=None):
            self.assertEqual(self.quick({"do": "screen_open", "app": "Maps"})["say"], s.lang.t("phone.missing"))
        with mock.patch.dict(s.CFG, {"phone_screen_on": False}):
            self.assertEqual(self.quick({"do": "screen_read"})["say"], s.lang.t("phone.screen_off"))
        self.assertEqual(self.argv(), [])

    def test_open_runs_status_then_open_with_no_changes(self):
        s = self.server
        r = self.quick({"do": "screen_open", "app": "Maps"})
        self.assertEqual(r["say"], s.lang.t("phone.opened", app="Maps"))
        self.assertEqual(self.argv(), [["phone", "status", "--json"], ["phone", "open", "Maps", "--no-changes"]])
        self.assertNotIn("SENTINEL", json.dumps(r))

    def test_links_never_run(self):
        s = self.server
        for app in ("tel:1", "https://x", "-x", ""):
            with self.subTest(app=app):
                self.assertEqual(self.quick({"do": "screen_open", "app": app})["say"], s.lang.t("phone.refused_link"))
        self.assertEqual(self.argv(), [])

    def test_keys_and_scroll(self):
        s = self.server
        self.assertEqual(self.quick({"do": "screen_key", "key": "home"})["say"], s.lang.t("phone.done"))
        self.assertEqual(self.quick({"do": "screen_scroll", "direction": "down"})["say"], s.lang.t("phone.done"))
        self.assertEqual(self.quick({"do": "screen_key", "key": "enter"})["say"], s.lang.t("phone.failed"))
        acts = [a for a in self.argv() if a[1] != "status"]
        self.assertEqual(acts, [["phone", "key", "home", "--no-changes"], ["phone", "scroll", "down", "--no-changes"]])

    def test_preflight_failures_run_no_action(self):
        s = self.server
        for rc, out, key in ((3, "", "phone.several"), (1, "", "phone.no_phone"), (0, "not json", "phone.no_phone")):
            with self.subTest(rc=rc):
                import os
                if os.path.exists(self.log):
                    os.remove(self.log)
                self.write_fake(rc, out)
                self.assertEqual(self.quick({"do": "screen_open", "app": "Maps"})["say"], s.lang.t(key))
                self.assertEqual(self.argv(), [["phone", "status", "--json"]])

    def test_timeout(self):
        s = self.server
        with mock.patch.object(s.subprocess, "run", side_effect=s.subprocess.TimeoutExpired("omarchy", 20)):
            self.assertEqual(self.quick({"do": "screen_key", "key": "back"})["say"], s.lang.t("phone.no_phone"))

    def test_status_answers(self):
        s = self.server
        self.assertEqual(self.quick({"do": "screen_locked"})["say"], s.lang.t("phone.is_unlocked"))
        with mock.patch.object(s, "privacy_env_block", return_value=None):
            self.assertEqual(self.quick({"do": "screen_front"})["say"], s.lang.t("phone.front", app="Maps"))
        with mock.patch.object(s, "privacy_env_block", return_value="you're in a meeting"):
            self.assertEqual(self.quick({"do": "screen_front"})["say"], s.lang.t("phone.cant_tell"))
        self.write_fake(0, json.dumps({"serial": "s1"}))
        self.assertEqual(self.quick({"do": "screen_locked"})["say"], s.lang.t("phone.cant_tell"))

    def test_read_is_a_private_card_with_gated_local_speech(self):
        s = self.server
        with mock.patch.object(s.BUS, "pub") as pub, mock.patch.object(s.Speaker, "available", return_value=True), \
                mock.patch.object(s.Speaker, "say") as say, mock.patch.object(s, "privacy_env_block", return_value=None), \
                mock.patch.object(s.Ambient, "dnd", False), mock.patch.dict(s.CFG, {"phone_on": False}):
            r = self.quick({"do": "screen_read"})
        self.assertNotIn("SCREEN-SECRET", json.dumps(r))
        cur = s.STAGES.current()
        self.assertEqual(cur["kind"], "phone_screen")
        self.assertIn("SCREEN-SECRET", cur["text"])
        self.assertTrue(s.phone_on_screen())
        say.assert_called_once()
        self.assertEqual(say.call_args.kwargs.get("local"), True)
        self.assertFalse(any("SENTINEL" in json.dumps(c.kwargs, default=str) for c in pub.call_args_list))
        # at playback: dropped when the switch, the room or do-not-disturb changes
        board = cur
        with mock.patch.object(s, "privacy_env_block", return_value=None), mock.patch.object(s.Ambient, "dnd", False):
            self.assertTrue(s.phone_play_ok((s.PHONE_GEN, board)))
            with mock.patch.dict(s.CFG, {"phone_screen_on": False}):
                self.assertFalse(s.phone_play_ok((s.PHONE_GEN, board)))
            with mock.patch.object(s.Ambient, "dnd", True):
                self.assertFalse(s.phone_play_ok((s.PHONE_GEN, board)))
        for why in ("the screen is locked", "you're in a meeting", "you're on a call"):
            with mock.patch.object(s, "privacy_env_block", return_value=why):
                self.assertFalse(s.phone_play_ok((s.PHONE_GEN, board)))
        # Back never brings it back
        s.STAGES.put({"v": 1, "kind": "facts", "title": "x", "points": ["y"]})
        self.assertIsNone(s.STAGES._keep(s.STAGES.prev))

    def test_state_runs_no_subprocess(self):
        s = self.server
        with mock.patch.object(s.subprocess, "run") as run, mock.patch.object(s.quick, "cfg", s.CFG, create=True):
            self.assertEqual(s.state_info()["phone_screen"], "on")
            with mock.patch.object(s.shutil, "which", return_value=None):
                self.assertEqual(s.state_info()["phone_screen"], "missing")
            self.assertFalse(any("omarchy" in str(c.args[:1]) for c in run.call_args_list))

    def test_privacy_block_still_covers_phone_cards(self):
        s = self.server
        with mock.patch.object(s, "privacy_env_block", return_value=None), mock.patch.object(s, "phone_on_screen", return_value=True):
            self.assertEqual(s.privacy_block(), "phone messages are on screen")


class CandidateParseTest(FakeOmarchy, _ServerEnv):
    """#246 step 2: the runner's --device, the status-only stderr pipe and the exact exit-3 device list (O7, O9, O10)."""

    TWO = (("P1", "Pixel 8"), ("T1", "SM-X710"))

    def status(self, err, rc=3, out=""):
        self.fake({"status": {"out": out, "err": err, "rc": rc}})
        return self.server.phone_screen_status()

    def test_untargeted_discovery_returns_the_pairs(self):
        state, st = self.status(discovery_err(self.TWO))
        self.assertEqual((state, st), ("several", {"candidates": [("P1", "Pixel 8"), ("T1", "SM-X710")]}))
        self.assertEqual(self.argv(), [["phone", "status", "--json"]])

    def test_stderr_is_piped_for_status_only(self):
        s = self.server
        real = s.subprocess.run
        with mock.patch.object(s.subprocess, "run", side_effect=real) as run:
            s.phone_screen("status", as_json=True)
            for verb, *args in (("open", "Maps"), ("read",), ("key", "home"), ("scroll", "down")):
                s.phone_screen(verb, *args)
        seen = {c.args[0][2]: c.kwargs.get("stderr") for c in run.call_args_list}
        self.assertEqual(seen, {"status": s.subprocess.PIPE, "open": s.subprocess.DEVNULL, "read": s.subprocess.DEVNULL,
                                "key": s.subprocess.DEVNULL, "scroll": s.subprocess.DEVNULL})

    def test_targeted_exit_3_is_gone(self):
        self.fake({"status:P1": {"err": discovery_err(self.TWO), "rc": 3}})
        self.assertEqual(self.server.phone_screen_status(device="P1"), ("gone", None))
        self.assertEqual(self.argv(), [["phone", "status", "--device", "P1", "--json"]])

    def test_device_goes_before_no_changes_and_json(self):
        s = self.server
        s.phone_screen("open", "spotify", device="P1")
        s.phone_screen("status", as_json=True, device="P1")
        self.assertEqual(self.argv(), [["phone", "open", "spotify", "--device", "P1", "--no-changes"],
                                       ["phone", "status", "--device", "P1", "--json"]])

    def test_a_bad_serial_runs_nothing(self):
        for bad in ("-x", "a b", "", "x;y", "P1$"):
            with self.subTest(bad=bad):
                self.assertEqual(self.server.phone_screen("status", as_json=True, device=bad), ("failed", ""))
                self.assertEqual(self.argv(), [])

    def test_rejected_lists_give_several_without_a_list(self):
        good = [{"serial": "P1", "model": "Pixel 8"}, {"serial": "T1", "model": "SM-X710"}]
        ten = [{"serial": f"S{i}", "model": "Pixel 8"} for i in range(10)]
        cases = {
            "reason alone": PICK_REASON + "\n",
            "extra key": PICK_REASON + "\n" + json.dumps({"candidates": good, "x": 1}) + "\n",
            "extra entry key": PICK_REASON + "\n" + json.dumps({"candidates": [{**good[0], "x": 1}, good[1]]}) + "\n",
            "non-string model": PICK_REASON + "\n" + json.dumps({"candidates": [{"serial": "P1", "model": 8}, good[1]]}) + "\n",
            "non-string serial": PICK_REASON + "\n" + json.dumps({"candidates": [{"serial": 1, "model": "x"}, good[1]]}) + "\n",
            "other first line": "No phone is connected.\n" + json.dumps({"candidates": good}) + "\n",
            "three lines": PICK_REASON + "\nERR-MARK\n" + json.dumps({"candidates": good}) + "\n",
            "duplicate serial": PICK_REASON + "\n" + json.dumps({"candidates": [good[0], good[0]]}) + "\n",
            "bad serial": PICK_REASON + "\n" + json.dumps({"candidates": [{"serial": "-P1", "model": "x"}, good[1]]}) + "\n",
            "one candidate": PICK_REASON + "\n" + json.dumps({"candidates": good[:1]}) + "\n",
            "bad fifth entry": PICK_REASON + "\n" + json.dumps({"candidates": ten[:4] + [{"serial": "a b", "model": "x"}] + ten[5:]}) + "\n",
            "not json": PICK_REASON + "\n{candidates\n",
        }
        for name, err in cases.items():
            with self.subTest(name):
                self.assertEqual(self.status(err), ("several", None))

    def test_all_candidates_are_kept_and_models_cleaned(self):
        pairs = [(f"D{i}", "Pixel 8") for i in range(9)] + [("D9", "Galaxy <Tab> S9 \u202e" + "x" * 60)]
        state, st = self.status(discovery_err(pairs))
        self.assertEqual(state, "several")
        self.assertEqual(len(st["candidates"]), 10)
        self.assertEqual(st["candidates"][9], ("D9", ("Galaxy Tab S9 " + "x" * 60)[:40]))

    def test_exit_1_and_a_ready_status_without_a_serial_are_no_phone(self):
        self.assertEqual(self.status(discovery_err(self.TWO), rc=1), ("no_phone", None))
        for out in (json.dumps({"locked": False}), json.dumps({"serial": "-x"}), json.dumps({"serial": 5})):
            with self.subTest(out=out):
                self.assertEqual(self.status("", rc=0, out=out), ("no_phone", None))

    def test_several_with_a_list_names_the_models(self):
        s = self.server
        self.fake({"status": {"err": discovery_err(self.TWO), "rc": 3}})
        with mock.patch.object(s.lang, "active", "en"):
            r = s.phone_quick({"do": "screen_open", "app": "Maps"})
            self.assertEqual(r["say"], s.lang.t("phone.several_which", labels="Pixel 8 and SM-X710"))
        self.assertEqual(self.argv(), [["phone", "status", "--json"]])

    def test_stderr_never_leaks(self):
        import contextlib
        import io
        s = self.server
        out, err = io.StringIO(), io.StringIO()
        mark = "ERR-MARK SCREEN-SECRET\n"
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(s.BUS, "pub") as pub:
            self.fake({"status": {"err": mark + discovery_err(self.TWO), "rc": 3}})
            replies = [s.phone_quick({"do": "screen_open", "app": "Maps"})]
            self.fake({"status": {"out": json.dumps({"serial": "s1"}), "err": mark}, "*": {"err": mark, "rc": 1}})
            replies += [s.phone_quick({"do": "screen_key", "key": "home"}), s.phone_quick({"do": "screen_open", "app": "Maps"})]
            self.fake({"status": {"err": mark, "rc": 3}})
            replies.append(s.phone_quick({"do": "screen_locked"}))
        blob = json.dumps(replies) + out.getvalue() + err.getvalue() + json.dumps([c.kwargs for c in pub.call_args_list], default=str)
        self.assertNotIn("ERR-MARK", blob)
        self.assertNotIn("SCREEN-SECRET", blob)
        self.assertNotIn(PICK_REASON, blob)


class DeviceHelpers(FakeOmarchy):
    """The two-device fake, names and /api/quick helpers for the #246 device tests."""

    TWO = (("P1", "Pixel 8"), ("T1", "SM-X710"))
    STATUS = ["phone", "status", "--json"]

    def setUp(self):
        super().setUp()
        s = self.server
        for p in (mock.patch.object(s.quick, "cfg", s.CFG, create=True), mock.patch.object(s.lang, "active", "en"),
                  mock.patch.object(s.ST, "save"), mock.patch.object(s.ST, "fresh"), mock.patch.object(s.ST, "cwd", s.ST.cwd),
                  mock.patch.object(s.APPROVALS, "reset"), mock.patch.dict(s.CFG, {"phone_screen_names": {}})):
            p.start()
            self.addCleanup(p.stop)

    def st(self, serial, model="Pixel 8", err=""):
        return {"out": json.dumps({"serial": serial, "model": model, "locked": False, "app": {"title": "Maps"}}), "err": err}

    def several(self, pairs=None, extra=None):
        pairs = pairs or self.TWO
        spec = {"status": {"err": discovery_err(pairs), "rc": 3}, "*": {"out": "OK"}}
        for serial, model in pairs:
            spec["status:" + serial] = self.st(serial, model)
        spec.update(extra or {})
        self.fake(spec)

    def one(self, serial="P1", model="Pixel 8"):
        self.fake({"status": self.st(serial, model), "*": {"out": "OK"}})

    def names(self, d):
        return mock.patch.dict(self.server.CFG, {"phone_screen_names": d})

    def say(self, text):
        return self.api_quick(text).get("say")

    def acts(self):
        return [a for a in self.argv() if a[1] != "status"]

    def t(self, key, **kw):
        return self.server.lang.t(key, **kw)



class DeviceChoiceTest(DeviceHelpers, _ServerEnv):
    """#246 step 3: choosing the device by name or model, the confirming probe and the /api/quick re-dispatch."""

    def test_o1_open_on_the_named_model(self):
        s = self.server
        for code, text in (("en", "open Spotify on the Pixel"), ("nb", "åpne Spotify på Pixelen"), ("pl", "otwórz Spotify na Pixelu")):
            with self.subTest(code), mock.patch.object(s.lang, "active", code):
                self.several()
                self.assertEqual(self.say(text), self.t("phone.opened", app="spotify"))
                self.assertEqual(self.argv(), [self.STATUS, ["phone", "status", "--device", "P1", "--json"],
                                               ["phone", "open", "spotify", "--device", "P1", "--no-changes"]])

    def test_o2_read_the_named_device(self):
        s = self.server
        self.several(extra={"read": {"out": "READ-TEXT", "err": "ERR-MARK"}})
        with mock.patch.object(s.BUS, "pub") as pub, mock.patch.object(s.Speaker, "available", return_value=True), \
                mock.patch.object(s.Speaker, "say") as say, mock.patch.object(s, "privacy_env_block", return_value=None), \
                mock.patch.object(s.Ambient, "dnd", False), mock.patch.dict(s.CFG, {"phone_on": False}):
            self.assertEqual(self.say("what's on the Pixel's screen"), self.t("phone.screen_ready"))
        self.assertEqual(self.acts(), [["phone", "read", "--device", "P1"]])
        cur = s.STAGES.current()
        self.assertEqual(cur["kind"], "phone_screen")
        self.assertIn("READ-TEXT", cur["text"])
        say.assert_called_once()
        self.assertEqual(say.call_args.kwargs.get("local"), True)
        self.assertNotIn("ERR-MARK", json.dumps([say.call_args_list, pub.call_args_list, cur], default=str))

    def test_o3_owner_names(self):
        s = self.server
        opened = [["phone", "open", "spotify", "--device", "T1", "--no-changes"]]
        with self.names({"T1": "tablet"}):
            for code, text in (("en", "open spotify on my tablet"), ("pl", "otwórz spotify na tablecie"),
                               ("nb", "åpne spotify på nettbrettet")):
                with self.subTest(code), mock.patch.object(s.lang, "active", code):
                    self.several()
                    self.assertEqual(self.say(text), self.t("phone.opened", app="spotify"))
                    self.assertEqual(self.argv()[1], ["phone", "status", "--device", "T1", "--json"])
                    self.assertEqual(self.acts(), opened)
                    self.one("P1")
                    self.assertEqual(self.say(text), self.t("phone.device_away", name="tablet"))
                    self.assertEqual(self.acts(), [])
            self.fake({"status": {"rc": 1}})
            self.assertEqual(self.say("open spotify on my tablet"), self.t("phone.device_away", name="tablet"))
            self.fake({"status": {"err": PICK_REASON + "\n", "rc": 3}})
            self.assertEqual(self.say("open spotify on my tablet"), self.t("phone.several"))
            self.assertEqual(self.argv(), [self.STATUS])

    def test_o5_several_which(self):
        which = lambda labels: self.t("phone.several_which", labels=labels)
        both = "Pixel 8 " + self.t("phone.and") + " SM-X710"
        self.several()
        self.assertEqual(self.say("open spotify on my phone"), which(both))
        self.assertEqual(self.argv(), [self.STATUS])
        self.several((("P1", "Pixel 8"), ("P2", "Pixel 8")))
        self.assertEqual(self.say("open spotify on the pixel"), which("Pixel 8 " + self.t("phone.and") + " Pixel 8"))
        self.assertEqual(self.argv(), [self.STATUS])
        self.several((("P1", "Pixel 8"), ("T1", "")))
        self.assertEqual(self.say("open spotify on my phone"), which("Pixel 8"))
        with self.names({"P1": "Pixel", "T1": "Pixelen"}):
            self.several()
            self.assertEqual(self.say("open spotify on the pixelens"), which(both))
            self.assertEqual(self.argv(), [self.STATUS])
            self.one("P1")
            self.assertEqual(self.say("open spotify on the pixelens"), self.t("phone.opened", app="spotify"))
            self.assertEqual(self.acts(), [["phone", "open", "spotify", "--device", "P1", "--no-changes"]])
            self.fake({"status": {"rc": 1}})
            self.assertEqual(self.say("open spotify on the pixelens"), self.t("phone.device_away", name="Pixel"))

    def test_o6_unknown_devices_fall_through(self):
        s = self.server
        states = {
            "missing": ({}, mock.patch.object(s, "phone_screen_installed", return_value=False)),
            "off": ({}, mock.patch.dict(s.CFG, {"phone_screen_on": False})),
            "no_phone": ({"status": {"rc": 1}}, mock.patch.dict(s.CFG, {})),
            "ready": ({"status": self.st("P1")}, mock.patch.dict(s.CFG, {})),
            "several, list": ({"status": {"err": discovery_err(self.TWO), "rc": 3}}, mock.patch.dict(s.CFG, {})),
            "several, no list": ({"status": {"err": PICK_REASON + "\n", "rc": 3}}, mock.patch.dict(s.CFG, {})),
        }
        for name, (spec, ctx) in states.items():
            with self.subTest(name), ctx:
                self.fake(spec)
                self.assertEqual(self.api_quick("open the door on the left"), {"handled": False})
                self.assertEqual(self.acts(), [])
                self.fake(spec)
                with mock.patch.dict(s.CFG, {"projects": {"door": "/tmp/nixi-door"}}):
                    self.assertEqual(self.say("open the door on the left"), "Switched to door.")
                self.assertEqual(self.acts(), [])
        with mock.patch.dict(s.CFG, {"phone_screen_on": False}):
            self.assertEqual(self.say("open tel:x on my phone"), self.t("phone.refused_link"))
        self.one("P1")
        self.assertEqual(self.api_quick("open tel:x on the left"), {"handled": False})
        good = [{"serial": "P1", "model": "Pixel 8"}, {"serial": "T1", "model": "SM-X710"}]
        ten = [{"serial": f"S{i}", "model": "Pixel 8"} for i in range(10)]
        for err in (PICK_REASON + "\n" + json.dumps({"candidates": good, "x": 1}) + "\n",
                    PICK_REASON + "\nERR-MARK\n" + json.dumps({"candidates": good}) + "\n",
                    PICK_REASON + "\n" + json.dumps({"candidates": ten[:4] + [{"serial": "a b", "model": "x"}] + ten[5:]}) + "\n"):
            with self.subTest(err=err[-40:]):
                self.fake({"status": {"err": err, "rc": 3}})
                self.assertEqual(self.say("open spotify on my phone"), self.t("phone.several"))
                self.assertEqual(self.argv(), [self.STATUS])

    def test_o7_forged_lists(self):
        forged = discovery_err((("X9", "Pixel 8"), ("T1", "SM-X710")))
        self.fake({"status": {"err": forged, "rc": 3}, "status:X9": {"err": "ERR-MARK\n", "rc": 3},
                   "status:P1": self.st("P1"), "*": {"out": "OK"}})
        self.assertEqual(self.say("open spotify on the pixel"), self.t("phone.device_gone"))
        self.assertEqual(self.argv(), [self.STATUS, ["phone", "status", "--device", "X9", "--json"]])
        self.fake({"status": {"err": discovery_err((("P1", "SM-X710"), ("T1", "Galaxy Tab"))), "rc": 3},
                   "status:P1": self.st("P1", "Pixel 8"), "*": {"out": "OK"}})
        self.assertEqual(self.say("open spotify on the sm-x710"), self.t("phone.cant_tell"))
        self.assertEqual(self.acts(), [])
        self.fake({"status": {"err": forged, "rc": 3}, "status:X9": self.st("P1"), "*": {"out": "OK"}})
        self.assertEqual(self.say("open spotify on the pixel"), self.t("phone.cant_tell"))
        self.assertEqual(self.acts(), [])

    def test_o8_probe_failures(self):
        s = self.server
        probe = ["phone", "status", "--device", "P1", "--json"]
        for reply, key in (({"rc": 3}, "phone.device_gone"), ({"rc": 1}, "phone.failed")):
            with self.subTest(key):
                self.several(extra={"status:P1": reply})
                self.assertEqual(self.say("open spotify on the pixel"), self.t(key))
                self.assertEqual(self.argv(), [self.STATUS, probe])
        real = s.subprocess.run

        def run(argv, **kw):
            if "--device" in argv:
                raise s.subprocess.TimeoutExpired(argv, 20)
            return real(argv, **kw)
        self.several()
        with mock.patch.object(s.subprocess, "run", side_effect=run):
            self.assertEqual(self.say("open spotify on the pixel"), self.t("phone.failed"))
        self.assertEqual(self.argv(), [self.STATUS])

    def test_o9_ten_candidates(self):
        models = ["Pixel 8", "Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel", "Pixel 8"]
        self.several([(f"S{i}", m) for i, m in enumerate(models)])
        self.assertEqual(self.say("open spotify on the pixel"),
                         self.t("phone.several_which", labels="Pixel 8 " + self.t("phone.and") + " Pixel 8"))
        self.assertEqual(self.argv(), [self.STATUS])
        ten = [{"serial": f"S{i}", "model": m} for i, m in enumerate(models)]
        ten[4] = {"serial": "a b", "model": "Delta"}
        self.fake({"status": {"err": PICK_REASON + "\n" + json.dumps({"candidates": ten}) + "\n", "rc": 3}})
        self.assertEqual(self.say("open spotify on my phone"), self.t("phone.several"))
        self.assertEqual(self.argv(), [self.STATUS])

    def test_o10_nothing_leaks(self):
        import contextlib
        import io
        s = self.server
        out, err = io.StringIO(), io.StringIO()
        replies = []
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(s.BUS, "pub") as pub, \
                mock.patch.object(s.Speaker, "available", return_value=True), mock.patch.object(s.Speaker, "say") as say, \
                mock.patch.object(s, "privacy_env_block", return_value=None), mock.patch.object(s.Ambient, "dnd", False), \
                mock.patch.dict(s.CFG, {"phone_on": False}):
            self.several(extra={"status:P1": self.st("P1", err="ERR-MARK\n"), "read": {"out": "READ-TEXT", "err": "ERR-MARK\n"},
                                "*": {"out": "OK", "err": "ERR-MARK\n"}})
            for text in ("what's on the pixel's screen", "open spotify on the pixel", "is the pixel locked",
                         "what's open on the pixel", "open spotify on my phone", "go home on the pixel"):
                replies.append(self.api_quick(text))
            self.fake({"status": {"err": discovery_err((("X9", "Pixel 8"), ("T1", "SM-X710"))), "rc": 3},
                       "status:X9": {"err": "ERR-MARK " + PICK_REASON + "\n", "rc": 3}})
            replies.append(self.api_quick("open spotify on the pixel"))
            self.fake({"status": {"err": "ERR-MARK\n" + discovery_err(self.TWO), "rc": 3}})
            replies.append(self.api_quick("open spotify on my phone"))
        blob = json.dumps(replies) + out.getvalue() + err.getvalue() + json.dumps(
            [pub.call_args_list, say.call_args_list], default=str)
        self.assertNotIn("ERR-MARK", blob)
        self.assertNotIn(PICK_REASON, blob)
        self.assertEqual([c.args[0] for c in say.call_args_list], ["READ-TEXT"])
        which = self.t("phone.several_which", labels="Pixel 8 " + self.t("phone.and") + " SM-X710")
        for r in replies:
            self.assertFalse(any(serial in json.dumps(r) for serial in ("P1", "T1", "X9")), r)
            if "Pixel 8" in json.dumps(r) or "SM-X710" in json.dumps(r):
                self.assertEqual(r.get("say"), which)
        self.assertIn(which, [r.get("say") for r in replies])

    def test_o11_one_device_and_a_generic_word(self):
        s = self.server
        for code, text in (("pl", "otwórz spotify na tablecie"), ("nb", "åpne spotify på nettbrettet"),
                           ("en", "open spotify on my tablet")):
            with self.subTest(code), mock.patch.object(s.lang, "active", code):
                self.one("P1")
                self.assertEqual(self.say(text), self.t("phone.opened", app="spotify"))
                self.assertEqual(self.argv(), [self.STATUS, ["phone", "open", "spotify", "--no-changes"]])
        self.fake({"status": {"out": json.dumps({"serial": "P1"})}, "*": {"out": "OK"}})
        self.assertEqual(self.say("open spotify on my phone"), self.t("phone.opened", app="spotify"))

    def test_names_words_and_endings(self):
        s = self.server
        to_t1 = [["phone", "open", "spotify", "--device", "T1", "--no-changes"]]
        for names in ({"P1": "Pixel", "T1": "Pixelen"}, {"T1": "Pixelen", "P1": "Pixel"}):
            with self.subTest(names=names), self.names(names):
                self.several()
                self.assertEqual(self.say("open spotify on the pixelen"), self.t("phone.opened", app="spotify"))
                self.assertEqual(self.acts(), to_t1)
        with self.names({"P1": "Sam", "T1": "Sam's"}):
            self.several()
            self.assertEqual(self.say("open spotify on the sam's"), self.t("phone.opened", app="spotify"))
            self.assertEqual(self.acts(), to_t1)
        for model, spoken in (("Galaxy 8", "8's"), ("Pixel 8", "pixelated")):
            with self.subTest(spoken):
                self.one("P1", model)
                self.assertEqual(self.api_quick(f"open spotify on the {spoken}"), {"handled": False})
                self.assertEqual(self.acts(), [])
        for names in ({}, {"P1": "Pixel 7", "T1": "Galaxy 8"}):
            with self.subTest(names=names), self.names(names):
                self.several((("P1", "Pixel 7"), ("T1", "Galaxy 8")))
                self.assertEqual(self.api_quick("open spotify on the pixel 8"), {"handled": False})
                self.assertEqual(self.acts(), [])

    def test_dry_matcher_with_names(self):
        s = self.server
        with mock.patch.object(s.quick, "phone_screen_names", lambda: {"T1": "Sam"}, create=True):
            self.assertTrue(s.quick.matches("open spotify on the sam"))
            self.assertFalse(s.quick.matches("open spotify on the bob"))
            with mock.patch.object(s.lang, "active", "pl"):
                self.assertTrue(s.quick.matches("otwórz spotify na tablecie"))
        with mock.patch.object(s.quick, "phone_screen_names", lambda: {"T1": "tablet"}, create=True), \
                mock.patch.object(s.lang, "active", "pl"):
            self.assertTrue(s.quick.matches("otwórz spotify na tablecie"))


class PhoneScreenSettingTest(_ServerEnv):
    """Settings → Phone's screen switch is saved by the settings POST (found in the #246 review)."""

    def post(self, body):
        s = self.server
        handler = s.Handler.__new__(s.Handler)
        handler.path = "/api/settings"
        handler.headers = {"Host": "localhost", "X-Nixi-Token": s.TOKEN}
        got = {}
        with mock.patch.object(handler, "_body", return_value=json.dumps(body).encode()), \
             mock.patch.object(handler, "_json", side_effect=lambda obj, code=200: got.update(obj=obj, code=code)):
            handler.do_POST()
        return got

    def test_switch_saves_on_and_off(self):
        s = self.server
        with mock.patch.dict(s.CFG, {"phone_screen_on": False}):
            self.post({"phone_screen_on": True})
            self.assertIs(s.CFG["phone_screen_on"], True)
            self.assertIs(json.loads(s.CONF_PATH.read_text()).get("phone_screen_on"), True)
            self.post({"phone_screen_on": False})
            self.assertIs(s.CFG["phone_screen_on"], False)

    def test_only_a_json_boolean_switches_it(self):
        s = self.server
        with mock.patch.dict(s.CFG, {"phone_screen_on": False}):
            self.post({"phone_screen_on": "true"})
            self.assertIs(s.CFG["phone_screen_on"], False)


class PhoneScreenNamesTest(FakeOmarchy, _ServerEnv):
    """#246 step 4: device names saved by the settings POST under the config lock, and the /api/phone/screen rows."""

    ERR = "phone_screen_name needs a serial and a name of letters, digits, spaces, ' . -"

    def setUp(self):
        super().setUp()
        s = self.server
        before = s.CONF_PATH.read_text() if s.CONF_PATH.exists() else None
        self.addCleanup(lambda: s.CONF_PATH.write_text(before) if before is not None else s.CONF_PATH.unlink(missing_ok=True))
        for p in (mock.patch.dict(s.CFG, {"phone_screen_names": {}}), mock.patch.object(s.quick, "cfg", s.CFG, create=True)):
            p.start()
            self.addCleanup(p.stop)
        s.save_config(phone_screen_names={})

    def handle(self, path, body):
        s = self.server
        handler = s.Handler.__new__(s.Handler)
        handler.path = path
        handler.headers = {"Host": "localhost", "X-Nixi-Token": s.TOKEN}
        got = {}
        with mock.patch.object(handler, "_body", return_value=json.dumps(body).encode()), \
             mock.patch.object(handler, "_json", side_effect=lambda obj, code=200: got.update(obj=obj, code=code)):
            handler.do_POST()
        return got

    def name(self, serial, name):
        return self.handle("/api/settings", {"phone_screen_name": {"serial": serial, "name": name}})

    def saved(self):
        return json.loads(self.server.CONF_PATH.read_text()).get("phone_screen_names")

    def probe(self):
        return self.handle("/api/phone/screen", {})["obj"]

    def test_a_name_only_post_saves(self):
        s = self.server
        self.assertEqual(self.name("P1", " Pixel ")["code"], 200)
        self.assertEqual(s.CFG["phone_screen_names"], {"P1": "Pixel"})
        self.assertEqual(self.saved(), {"P1": "Pixel"})

    def test_offline_names_are_kept_and_reload(self):
        s = self.server
        self.name("P1", "Pixel")
        self.name("T1", "tablet")
        self.assertEqual(self.saved(), {"P1": "Pixel", "T1": "tablet"})
        with mock.patch.dict(s.CFG, s.load_config()):
            self.assertEqual(s.phone_screen_names(), {"P1": "Pixel", "T1": "tablet"})
            self.assertEqual(s.phone_screen_pick("tablet", [("T1", "SM-X710")], s.phone_screen_names())[:2], ("serial", "T1"))

    def test_a_taken_name_is_409_and_saves_nothing(self):
        s = self.server
        self.name("P1", "tablet")
        before = s.CONF_PATH.read_text()
        for n in ("Tablet", "  tablet "):
            with self.subTest(n):
                self.assertEqual(self.name("T1", n), {"obj": {"error": "name_taken"}, "code": 409})
                self.assertEqual(s.CONF_PATH.read_text(), before)
        self.assertEqual(self.name("P1", "Tablet")["code"], 200)         # its own name again is no clash

    def test_bad_requests_are_400(self):
        for body in ({"serial": "-x", "name": "a"}, {"serial": "P1", "name": "a<b"}, {"serial": "P1", "name": "x" * 31},
                     {"serial": "P1"}, {"serial": "P1", "name": 5}, "P1", {"serial": 1, "name": "a"}):
            with self.subTest(body=body):
                self.assertEqual(self.handle("/api/settings", {"phone_screen_name": body}),
                                 {"obj": {"error": self.ERR}, "code": 400})
        self.assertEqual(self.saved(), {})

    def test_an_empty_name_removes_it(self):
        self.name("P1", "Pixel")
        self.assertEqual(self.name("P1", "  ")["code"], 200)
        self.assertEqual(self.saved(), {})

    def test_a_non_dict_value_is_replaced(self):
        s = self.server
        s.CFG["phone_screen_names"] = "junk"
        self.assertEqual(self.name("P1", "Pixel")["code"], 200)
        self.assertEqual(s.CFG["phone_screen_names"], {"P1": "Pixel"})

    def test_an_unspeakable_hand_edit_is_kept_and_still_blocks(self):
        s = self.server
        s.save_config(phone_screen_names={"T1": "Tab\tlet", "X1": 5})
        self.assertEqual(self.name("P1", "Pixel")["code"], 200)
        self.assertEqual(self.saved(), {"T1": "Tab\tlet", "P1": "Pixel"})
        self.assertEqual(self.name("P1", "tab let"), {"obj": {"error": "name_taken"}, "code": 409})

    def test_concurrent_saves(self):
        import threading
        s = self.server
        for pairs in ((("P1", "Pixel"), ("T1", "tablet")), (("P1", "same"), ("T1", "same"))):
            with self.subTest(pairs=pairs):
                s.save_config(phone_screen_names={})
                gate, codes = threading.Barrier(2), []

                def go(serial, name):
                    gate.wait()
                    codes.append(self.name(serial, name)["code"])
                threads = [threading.Thread(target=go, args=pair) for pair in pairs]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join(30)
                if pairs[0][1] != pairs[1][1]:
                    self.assertEqual(codes, [200, 200])
                    self.assertEqual(self.saved(), {"P1": "Pixel", "T1": "tablet"})
                else:
                    self.assertEqual(sorted(codes), [200, 409])
                    self.assertEqual(list(self.saved().values()), ["same"])

    def test_probe_rows(self):
        s = self.server
        row = lambda serial, model, name="", status="connected", speakable=True: {
            "serial": serial, "model": model, "name": name, "status": status, "speakable": speakable}
        st = lambda serial, model: {"out": json.dumps({"serial": serial, "model": model})}
        self.fake({"status": st("P1", "Pixel 8")})
        self.assertEqual(self.probe(), {"state": "ready", "devices": [row("P1", "Pixel 8")]})
        self.fake({"status": {"err": discovery_err((("P1", "Pixel 8"), ("T1", "SM-X710"))), "rc": 3}})
        self.assertEqual(self.probe(), {"state": "several", "devices": [row("P1", "Pixel 8"), row("T1", "SM-X710")]})
        s.save_config(phone_screen_names={"P1": "Pixel", "T1": "tablet"})
        self.fake({"status": st("P1", "Pixel 8")})
        self.assertEqual(self.probe(), {"state": "ready", "devices": [row("P1", "Pixel 8", "Pixel"),
                                                                      row("T1", "", "tablet", "away")]})
        unchecked = [row("P1", "", "Pixel", "unchecked"), row("T1", "", "tablet", "unchecked")]
        for name, spec in (("no_phone", {"status": {"rc": 1}}), ("several", {"status": {"err": PICK_REASON + "\n", "rc": 3}})):
            with self.subTest(name):
                self.fake(spec)
                self.assertEqual(self.probe(), {"state": name, "devices": unchecked})
        with mock.patch.object(s.subprocess, "run", side_effect=s.subprocess.TimeoutExpired("omarchy", 20)):
            self.assertEqual(self.probe(), {"state": "no_phone", "devices": unchecked})
        with mock.patch.dict(s.CFG, {"phone_screen_on": False}), mock.patch.object(s.subprocess, "run") as run:
            self.assertEqual(self.probe(), {"state": "off", "devices": unchecked})
            run.assert_not_called()
        s.save_config(phone_screen_names={"T1": "Tab\tlet"})
        self.fake({"status": st("T1", "SM-X710")})
        self.assertEqual(self.probe(), {"state": "ready", "devices": [row("T1", "SM-X710", "Tab\tlet", speakable=False)]})


class DiffReviewFixTest(DeviceHelpers, _ServerEnv):
    """#246 diff review r1: serials kept out of labels, exact JSON, raw stderr bytes, the WhatsApp guard, template literals,
    letters for endings, and a linear duplicate check."""

    def test_f2_a_model_holding_a_serial_is_never_spoken(self):
        self.several((("P1", "Pixel P1"), ("T1", "Galaxy"), ("X2", "Tab T1 x")))
        r = self.say("open spotify on my phone")
        self.assertEqual(r, self.t("phone.several_which", labels="Galaxy"))
        self.several((("P1", "P1"), ("T1", "T1")))
        self.assertEqual(self.say("open spotify on my phone"), self.t("phone.several"))

    def test_f3_duplicate_json_members_give_no_list(self):
        good = '{"serial": "P1", "model": "Pixel 8"}, {"serial": "T1", "model": "SM-X710"}'
        for raw in ('{"candidates": "x", "candidates": [' + good + ']}',
                    '{"candidates": [{"serial": "Q9", "serial": "P1", "model": "Pixel 8"}, {"serial": "T1", "model": "SM-X710"}]}'):
            with self.subTest(raw=raw):
                self.fake({"status": {"err": PICK_REASON + "\n" + raw + "\n", "rc": 3}})
                self.assertEqual(self.server.phone_screen_status(), ("several", None))

    def test_f4_undecodable_stderr_is_harmless(self):
        self.fake({"status": {**self.st("P1"), "err_hex": "fffe80"}, "*": {"out": "OK"}})
        self.assertEqual(self.say("is the pixel locked"), self.t("phone.is_unlocked"))
        self.several(extra={"status:P1": {"rc": 3, "err_hex": "fffe80"}})
        self.assertEqual(self.say("open spotify on the pixel"), self.t("phone.device_gone"))
        self.fake({"status": {"err_hex": "fffe80", "rc": 3}})
        self.assertEqual(self.say("open spotify on my phone"), self.t("phone.several"))

    def test_f5_an_unknown_device_keeps_the_whatsapp_guard(self):
        s = self.server
        self.one("P1")
        with mock.patch.dict(s.CFG, {"projects": {"whatsapp": "/tmp/nixi-wa"}}), \
                mock.patch.object(s, "wa_quick", return_value={"say": "WA-CARD"}) as wa:
            self.assertEqual(self.api_quick("open WhatsApp on the left"), {"handled": True, "say": "WA-CARD"})
            wa.assert_called_once()
            self.assertEqual(self.acts(), [])
            self.assertEqual(self.say("open WhatsApp on the pixel"), self.t("phone.opened", app="whatsapp"))
            self.assertEqual(self.acts(), [["phone", "open", "whatsapp", "--device", "P1", "--no-changes"]])

    def test_f6_a_template_literal_is_no_exact_phrase(self):
        s = self.server
        for text in ("go back on the {device}", "open {app} on my {device}"):
            with self.subTest(text):
                self.assertNotIn("phone", s.quick.handle(text) or {})

    def test_f7_endings_need_three_letters(self):
        q = self.server.quick
        self.assertFalse(q.device_word_match("x--s", "x--"))
        self.assertFalse(q.device_word_match("a_bs", "a_b"))
        self.assertTrue(q.device_word_match("pixelen", "pixel"))
        self.assertTrue(q.device_word_match("x--", "x--"))

    def test_f10_a_long_list_parses_in_linear_time(self):
        import time
        rows = [{"serial": f"S{i}", "model": "Pixel 8"} for i in range(20000)]
        err = PICK_REASON + "\n" + json.dumps({"candidates": rows}) + "\n"
        start = time.monotonic()
        pairs = self.server._phone_candidates(err, False)
        self.assertEqual(len(pairs), 20000)
        self.assertLess(time.monotonic() - start, 3.0)


class DiffReviewR2Test(DeviceHelpers, _ServerEnv):
    """#246 diff review r2: models stay matchable while only spoken labels hide serials, raw bytes for the report,
    quick memory before a named WhatsApp action."""

    def test_g1_a_redacted_model_still_matches(self):
        self.several((("S9", "Galaxy S9"), ("T1", "Galaxy Tab")))
        self.assertEqual(self.say("open spotify on the galaxy"), self.t("phone.several_which", labels="Galaxy Tab"))
        self.assertEqual(self.argv(), [self.STATUS])

    def test_g2_the_serial_check_uses_the_folded_length(self):
        long = "\u00df" * 21                                  # 21 characters, 42 once casefolded
        err = PICK_REASON + "\n" + json.dumps({"candidates": [{"serial": long, "model": long},
                                                              {"serial": "T1", "model": "Galaxy"}]}) + "\n"
        self.fake({"status": {"err": err, "rc": 3}})
        self.assertEqual(self.say("open spotify on my phone"), self.t("phone.several_which", labels="Galaxy"))

    def test_g3_an_undecodable_report_is_no_list(self):
        raw = (PICK_REASON + "\n" + '{"candidates": [{"serial": "P1", "model": "Pix').encode() + b"\xff" + \
              b'el"}, {"serial": "T1", "model": "Tab"}]}\n'
        self.fake({"status": {"err_hex": raw.hex(), "rc": 3}})
        self.assertEqual(self.server.phone_screen_status(), ("several", None))

    def test_g4_quick_memory_answers_before_a_named_whatsapp_action(self):
        self.one("P1")
        self.assertEqual(self.api_quick("open WhatsApp on the pixel", mem="MEM-ANSWER").get("say"), "MEM-ANSWER")
        self.assertEqual(self.acts(), [])
        self.one("P1")
        self.assertEqual(self.say("open WhatsApp on the pixel"), self.t("phone.opened", app="whatsapp"))
        self.assertEqual(self.argv(), [self.STATUS, ["phone", "open", "whatsapp", "--device", "P1", "--no-changes"]])


if __name__ == "__main__":
    unittest.main()
