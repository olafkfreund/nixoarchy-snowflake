"""Mic selection and silence notices, without accessing the host audio stack."""

import itertools
import json
import struct
from unittest import mock

from test_speakable import _ServerEnv


class MicChoiceTest(_ServerEnv):
    def setUp(self):
        s = self.server
        self.events = []
        for target, name, value in (
            (s.BUS, "pub", lambda **event: self.events.append(event)),
            (s.shutil, "which", lambda name: name if name in {"pactl", "parecord", "pw-record", "arecord"} else None),
            (s.subprocess, "run", self.pactl),
        ):
            patch = mock.patch.object(target, name, side_effect=value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(s.subprocess, "Popen", side_effect=AssertionError("real recorder attempted"))
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(s.CFG.__setitem__, "mic_device", s.CFG.get("mic_device"))
        self.addCleanup(s.CFG.__setitem__, "mic_cmd", s.CFG.get("mic_cmd"))
        for name in ("MIC_TARGET", "_MIC_NOTE_LAST", "_MIC_NOTE_CHOICE"):
            self.addCleanup(setattr, s, name, getattr(s, name))
        s.CFG["mic_device"], s.CFG["mic_cmd"] = "chosen", ""
        s.MIC_TARGET, s._MIC_NOTE_LAST, s._MIC_NOTE_CHOICE = "", None, None
        self.mics = [{"name": "other", "description": "Other mic"}]

    def pactl(self, cmd, **kwargs):
        self.assertEqual(cmd, ["pactl", "-f", "json", "list", "sources"])
        return mock.Mock(stdout=json.dumps(self.mics))

    def notes(self):
        return [e["text"] for e in self.events if e.get("t") == "note"]

    def test_missing_device_uses_default_on_all_recorders_and_notes_once(self):
        s = self.server
        for _ in range(2):
            cmds = s.mic_cmds()
            self.assertEqual([c[0] for c in cmds], ["parecord", "pw-record", "arecord"])
            self.assertFalse(any("chosen" in arg for cmd in cmds for arg in cmd))
            self.assertEqual(s.MIC_TARGET, "")
        self.assertEqual(self.notes(), ["The mic you chose (chosen) is gone. I'm using the default mic, so I may hear your speakers."])

    def test_present_device_is_kept_and_resets_missing_notice(self):
        s = self.server
        s.mic_cmds()
        self.mics.append({"name": "chosen"})
        cmds = s.mic_cmds()
        self.assertIn("--device=chosen", cmds[0])
        self.assertEqual(cmds[1][-3:-1], ["--target", "chosen"])
        self.assertEqual(cmds[2][-2:], ["-D", "chosen"])
        self.assertEqual(s.MIC_TARGET, "chosen")
        self.mics.pop()
        s.mic_cmds()
        self.assertEqual(len(self.notes()), 2)

    def test_silent_note_is_not_repeated_by_each_new_session(self):
        s = self.server
        self.mics.append({"name": "chosen"})
        for _ in range(2):
            s.mic_cmds()
            s._mic_note("The mic you chose (chosen) sends no sound.")
        self.assertEqual(self.notes(), ["The mic you chose (chosen) sends no sound."])

    def test_empty_list_keeps_device_and_change_resets_notice(self):
        s = self.server
        s.mic_cmds()
        self.mics.clear()
        self.assertIn("--device=chosen", s.mic_cmds()[0])
        self.assertEqual(s.MIC_TARGET, "chosen")
        s.CFG["mic_device"] = "new"
        self.mics.append({"name": "other"})
        s.mic_cmds()
        self.assertIn("(new)", self.notes()[-1])

    def test_no_pactl_keeps_device(self):
        s = self.server
        with mock.patch.object(s.shutil, "which", side_effect=lambda name: None if name == "pactl" else name):
            cmds = s.mic_cmds()
        self.assertIn("--device=chosen", cmds[0])
        self.assertEqual(s.MIC_TARGET, "chosen")
        self.assertEqual(self.notes(), [])

    def run_frames(self, frames):
        s = self.server
        mic = mock.Mock(other="")
        mic.read.return_value = b""
        with mock.patch.object(s, "open_mic", return_value=(mic, "fake", frames)), \
             mock.patch.object(s.Wake, "should_run", side_effect=itertools.chain([True], itertools.repeat(False))), \
             mock.patch.object(s.Wake, "speaking", return_value=False), \
             mock.patch.object(s.Wake, "window_open", return_value=False):
            s.Wake.session()
        mic.close.assert_called_once()

    def test_default_fallback_zero_frames_do_not_blame_chosen_mic(self):
        s = self.server
        s.mic_cmds()
        self.run_frames(bytes(s.FRAME * (10 * s.RATE * 2 // s.FRAME + 1)))
        self.assertFalse(any("sends no sound" in note for note in self.notes()))

    def test_zero_frames_note_once_at_ten_seconds_but_near_silence_does_not(self):
        s = self.server
        self.mics.append({"name": "chosen"})
        s.mic_cmds()
        limit = 10 * s.RATE * 2 // s.FRAME
        self.run_frames(bytes(s.FRAME * (limit - 1)))
        self.assertEqual(self.notes(), [])
        self.run_frames(bytes(s.FRAME * (limit + 3)))
        self.assertEqual(self.notes(), ["The mic you chose (chosen) sends no sound."])
        self.events.clear()
        self.run_frames(struct.pack("h", 1) * (s.FRAME // 2) * limit)
        self.run_frames(struct.pack("h", -1) * (s.FRAME // 2) * limit)
        self.assertEqual(self.notes(), [])

    def test_custom_command_skips_zero_check(self):
        s = self.server
        self.mics.append({"name": "chosen"})
        s.CFG["mic_cmd"] = "custom-recorder"
        s.mic_cmds()
        self.run_frames(bytes(s.FRAME * (10 * s.RATE * 2 // s.FRAME)))
        self.assertEqual(self.notes(), [])

    def test_loop_notes_each_new_open_error_once(self):
        s = self.server
        with mock.patch.object(s.Wake, "wanted", side_effect=[True, True, True, False]), \
             mock.patch.object(s.Wake, "should_run", return_value=True), \
             mock.patch.object(s.Wake, "session", side_effect=[RuntimeError("first"), RuntimeError("first"), RuntimeError("second")]), \
             mock.patch.object(s.time, "sleep"):
            s.Wake.loop()
        self.assertEqual(self.notes(), ["I can't open the mic: first", "I can't open the mic: second"])

    def test_state_and_doctor_skip_the_check(self):
        s = self.server
        with mock.patch.object(s.subprocess, "run", side_effect=AssertionError("pactl run for state")):
            cmds = s.mic_cmds(check=False)
        self.assertIn("--device=chosen", cmds[0])
        self.assertEqual((s.MIC_TARGET, self.notes()), ("", []))

    def test_alsa_name_is_not_checked_against_pulse(self):
        s = self.server
        s.CFG["mic_device"] = "hw:1,0"
        cmds = s.mic_cmds()
        self.assertEqual(cmds[2][-2:], ["-D", "hw:1,0"])
        self.assertEqual(s.MIC_TARGET, "hw:1,0")
        self.assertEqual(self.notes(), [])

    def test_list_mics_times_out_to_empty(self):
        s = self.server
        with mock.patch.object(s.subprocess, "run", side_effect=s.subprocess.TimeoutExpired("pactl", 3)):
            self.assertEqual(s.list_mics(), [])


def source(name, bus="usb", cls="sound", port="available", **more):
    return {"name": name, "description": f"The {name}", "mute": False, "active_port": "in" if port else None,
            "ports": [{"name": "in", "availability": port}] if port else [], "properties": {"device.bus": bus, "device.class": cls}, **more}


HEADSET, DESK, LAPTOP = source("bluez_input.AA", "bluetooth"), source("desk"), source("laptop", "pci", port="availability unknown")


class HeadsetTest(_ServerEnv):
    """Another mic than a Bluetooth headset's (#320)."""

    def setUp(self):
        s = self.server
        self.events, self.default, self.mics, self.opened, self.broken, self.asked = [], HEADSET["name"], [HEADSET, LAPTOP, DESK], [], (), 0
        self.enterContext(mock.patch.dict(s.CFG, mic_device="", mic_cmd=""))
        self.enterContext(mock.patch.dict(s._MIC_OTHER, off=False, said=False))
        self.enterContext(mock.patch.multiple(s, MIC_TARGET="", _MIC_NOTE_LAST=None, _MIC_NOTE_CHOICE=None))
        self.enterContext(mock.patch.object(s.BUS, "pub", side_effect=lambda **ev: self.events.append(ev)))
        self.have = {"pactl", "parecord", "pw-record", "arecord"}
        self.enterContext(mock.patch.object(s.shutil, "which", side_effect=lambda name: name if name in self.have else None))
        self.enterContext(mock.patch.object(s.subprocess, "run", side_effect=self.pactl))
        self.enterContext(mock.patch.object(s.subprocess, "Popen", side_effect=self.popen))
        self.enterContext(mock.patch.object(s, "kill"))
        self.enterContext(mock.patch.object(s.select, "select", side_effect=lambda r, *_: (r if r[0] else [], [], [])))
        self.enterContext(mock.patch.object(s.os, "read", return_value=b"\x01\x00"))

    def pactl(self, cmd, env=None, **_):
        self.asked += 1
        if not self.server.CFG["mic_device"]:
            self.assertEqual((env["LC_ALL"], env["LANGUAGE"]), ("C.UTF-8", ""))         # (else "not available" comes translated)
        if self.default is None:
            raise self.server.subprocess.TimeoutExpired("pactl", 3)
        self.assertIn(cmd[1:], (["get-default-source"], ["-f", "json", "list", "sources"]))
        return mock.Mock(returncode=0, stdout=self.default + "\n" if cmd[1] == "get-default-source" else self.mics if isinstance(self.mics, str) else json.dumps(self.mics))

    def popen(self, cmd, **_):
        self.opened.append(cmd)
        out = mock.MagicMock()
        out.__bool__.return_value = not any(b in " ".join(cmd) for b in self.broken)
        return mock.Mock(stdout=out, stderr=mock.Mock(read=lambda: b"no"))

    def used(self):
        self.opened.clear()
        return self.server.open_mic()[0].other

    def notes(self):
        return [e["text"] for e in self.events if e.get("t") == "note"]

    def test_the_other_mic_and_one_note(self):
        self.assertEqual([self.used(), self.used()], ["desk", "desk"])              # USB before the laptop's own
        self.assertEqual(self.opened[0][-1], "--device=desk")
        self.assertEqual(self.server.MIC_TARGET, "")
        self.assertEqual(self.notes(), ["Your Bluetooth headset keeps its good sound: I'm listening on The desk."])
        self.have.remove("parecord")
        self.assertEqual((self.used(), self.opened[0][-3:]), ("desk", ["--target", "desk", "-"]))

    def test_only_when_the_default_is_a_headset(self):
        self.default = "desk"
        self.assertEqual((self.used(), self.asked, self.notes()), ("", 1, []))
        self.assertFalse(any("--device" in a for a in self.opened[0]))

    def test_your_choice_wins(self):
        s = self.server
        with mock.patch.dict(s.CFG, mic_device=HEADSET["name"]):
            self.assertEqual(self.used(), "")
            self.assertIn("--device=" + HEADSET["name"], self.opened[0])
        with mock.patch.dict(s.CFG, mic_cmd="my-recorder"):
            self.assertEqual((self.used(), self.opened[0]), ("", ["my-recorder"]))
        self.assertEqual(self.notes(), [])

    def test_what_is_never_picked(self):
        self.mics = [HEADSET, source("out.monitor", cls="monitor"), source("echo", None, None, None), source("quiet", mute=True), source("socket", port="not available"),
                     source("bluez_source.BB", None)]
        self.assertEqual((self.used(), self.notes()), ("", []))

    def test_no_answer_is_as_before(self):
        for default, mics in ((None, []), (HEADSET["name"], "{"), (HEADSET["name"], "[1]"), (HEADSET["name"], "{}")):
            self.default, self.mics = default, mics
            self.assertEqual(self.used(), "")
        self.have.remove("pactl")
        self.assertIsNone(self.server._other_mic())
        self.assertEqual(self.used(), "")

    def test_a_picked_mic_that_does_not_open(self):
        self.broken = ("desk",)
        self.assertEqual((self.used(), len(self.opened), self.notes()), ("", 3, []))
        self.assertEqual((self.used(), len(self.opened)), ("", 1))                  # (not tried again and again)
        self.broken, self.have = (), {"pactl", "arecord"}                           # a recorder that can't be told which one
        self.server._MIC_OTHER["off"] = False
        self.assertEqual((self.used(), self.server._other_mic()), ("", ("", "")))

    def session(self, reads, other="", follow=False):
        """Each read is one second: how many were done before the session ended by itself?"""
        s, done, self.heard = self.server, [], []
        mic = mock.Mock(other=other)

        def read(_):
            done.append(1)
            return reads(len(done))
        mic.read = read
        with mock.patch.object(s, "open_mic", return_value=(mic, "fake", b"")), \
             mock.patch.object(s.Wake, "should_run", side_effect=lambda: len(done) < 40), \
             mock.patch.object(s.Wake, "speaking", return_value=False), mock.patch.object(s.Wake, "only_words", return_value=False), \
             mock.patch.object(s.Wake, "hand", side_effect=lambda *a, **_: self.heard.append(a)), mock.patch.object(s, "last_speech_end", return_value=None), \
             mock.patch.object(s.Wake, "window_open", return_value=follow), \
             mock.patch.object(s.time, "monotonic", side_effect=lambda: 1000.0 + len(done)):
            s.Wake.session()
        mic.close.assert_called_once()
        return len(done)

    def quiet(self, n):
        return struct.pack("h", 1) * (self.server.FRAME // 2)

    def test_a_headset_that_comes_or_goes_while_listening(self):
        self.assertEqual(self.session(self.quiet), 11)                             # it came: reopened once, on the desk mic
        self.assertEqual(self.session(lambda n: b""), 11)                           # also when the recorder says nothing any more
        self.assertEqual(self.session(self.quiet, "desk"), 40)                      # nothing changed
        self.default = "laptop"
        self.assertEqual(self.session(self.quiet, "desk"), 11)                      # it went
        self.default = None
        self.assertEqual(self.session(self.quiet, "desk"), 40)                      # no answer changes nothing
        self.default, self.mics = HEADSET["name"], "{}"
        self.assertEqual(self.session(self.quiet, "desk"), 40)

    def test_never_in_the_middle_of_a_word(self):
        loud = struct.pack("h", 20000) * (self.server.FRAME // 2)
        self.assertEqual(self.session(lambda n: loud if 10 <= n < 14 else self.quiet(n)), 17)   # starts just before the check is due: after the word
        self.assertEqual(len(self.heard), 1)
        self.assertEqual(self.session(lambda n: loud if 11 <= n < 15 else self.quiet(n)), 18)   # starts in the very read that makes it due
        self.assertEqual(len(self.heard), 1)
        self.assertEqual(self.session(self.quiet, follow=True), 40)

    def test_a_picked_mic_that_is_silent(self):
        s = self.server
        zero = bytes(s.FRAME)
        many = zero * (10 * s.RATE * 2 // s.FRAME)
        self.assertEqual(self.session(lambda n: many, "desk"), 1)
        self.assertEqual(self.used(), "")                                            # the default, not the laptop's mic
        s._MIC_OTHER["off"] = False
        mic = mock.Mock(other="desk", read=mock.Mock(side_effect=EOFError))
        with mock.patch.object(s, "open_mic", return_value=(mic, "fake", bytes(2 * s.RATE * 2))):
            s.Listen("ptt").run(lambda **_: None)
        self.assertEqual(self.used(), "")
        self.assertFalse(any("you chose" in note for note in self.notes()))
