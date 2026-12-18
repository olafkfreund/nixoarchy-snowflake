import datetime
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv


class MeetingQuietTest(_ServerEnv):
    def setUp(self):
        s = self.server
        self.mode = Path(os.environ["XDG_RUNTIME_DIR"]) / "meeting-mode.json"
        self.legacy = Path(os.environ["XDG_STATE_HOME"]) / "meeting-mode" / "active"
        self.legacy.parent.mkdir(exist_ok=True)
        self.addCleanup(self.mode.unlink, missing_ok=True)
        self.addCleanup(self.legacy.unlink, missing_ok=True)
        self.addCleanup(mock.patch.stopall)
        mock.patch.dict(s.CFG, proactive=False, ambient_calendar=False, meetingai_on=False,
                        ambient_weather=False, phone_on=False, whatsapp_on=False).start()
        mock.patch.multiple(s.Ambient, meeting=False, phone_call=False, cal_items=[], events=[],
                            held={}, digest_meeting=None, pending_digests=[]).start()
        for name, value in (("quiet", None), ("recording", False), ("digest_meeting_now", False)):
            mock.patch.object(s.Ambient, name, value, create=True).start()
        self.publish = mock.patch.object(s.BUS, "pub").start()
        fake_bin = Path(self.tmp) / "bin"
        fake_bin.mkdir(exist_ok=True)
        self.binary = fake_bin / "nixarchy-meetingai"
        self.addCleanup(self.binary.unlink, missing_ok=True)
        mock.patch.dict(os.environ, PATH=f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}").start()

    def active(self, pid):
        self.mode.write_text(json.dumps({"active": True, "pid": pid}))

    def process(self, name):
        proc = subprocess.Popen([name, "-c", "import time; time.sleep(30)"], executable=sys.executable)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        return proc

    def install(self, body):
        self.binary.write_text(f"#!{sys.executable}\nimport sys\n"
                               "assert sys.argv[1:] == ['ctl', '--agent', 'state.get']\n" + body)
        self.binary.chmod(0o700)

    def reply(self, recording):
        envelope = json.dumps({"ok": True, "data": {"recording": recording, "paused": True}})
        self.install(f"print({envelope!r})\n")

    def assert_quiet(self, reason, meeting):
        s = self.server
        s.Quiet.poll_once()
        self.assertEqual(s.Ambient.situation()["quiet"], reason)
        self.assertIs(s.Ambient.meeting, meeting)

    def test_meeting_mode_files_and_situation_changes(self):
        s = self.server
        self.assert_quiet(None, False)
        self.publish.assert_not_called()
        self.mode.write_text("{")
        self.assert_quiet(None, False)
        for name in ("quickshell", "qs", ".quickshell-wrapped_"):   # (the last is what NixOS runs, #215)
            self.active(self.process(name).pid)
            self.assert_quiet("meeting", True)
            self.publish.assert_called_with(t="situation", **s.Ambient.situation())
            self.assertTrue(s.phone_meeting_now())
        self.publish.reset_mock()
        self.assert_quiet("meeting", True)
        self.publish.assert_not_called()
        self.mode.write_text("{")
        self.legacy.touch()
        self.assert_quiet("meeting", True)
        self.legacy.unlink()
        self.assert_quiet(None, False)
        self.publish.assert_called_once_with(t="situation", **s.Ambient.situation())

    def test_invalid_pid_does_not_mask_recording(self):
        s = self.server
        dead = self.process("qs")
        dead.kill()
        dead.wait()
        for pid in (True, 0, 1, "42", 2.0, 10**100, dead.pid, self.process("unrelated").pid):
            with self.subTest(pid=pid):
                self.active(pid)
                s.Ambient.recording = False
                self.assert_quiet(None, False)
                self.assertFalse(s.phone_meeting_now())
                s.Ambient.recording = True
                self.assert_quiet("recording", True)

    def test_recording_envelope_and_nonzero_exit(self):
        s = self.server
        for value in (True, False, 1, "true"):
            with self.subTest(recording=value):
                self.reply(value)
                self.assertIs(s.meetingai.recording(), value is True)
        self.install("sys.exit(1)\n")
        self.assertIs(s.meetingai.recording(), False)

    def test_recording_timeout_kills_child_and_recovers(self):
        s = self.server
        pid_file = Path(self.tmp) / "hung-meetingai.pid"
        self.reply(True)
        s.Quiet.poll_recording_once()
        self.assert_quiet("recording", True)
        self.install(f"import os, time\nwith open({str(pid_file)!r}, 'w') as f: f.write(str(os.getpid()))\n"
                     "time.sleep(30)\n")
        with mock.patch.object(s.meetingai, "BUDGET", 0.5):
            s.Quiet.poll_recording_once()
        with self.assertRaises(ProcessLookupError):
            os.kill(int(pid_file.read_text()), 0)
        self.assert_quiet(None, False)
        self.reply(True)
        s.Quiet.poll_recording_once()
        self.assert_quiet("recording", True)

    def test_quiet_detects_meeting_while_sense_is_blocked(self):
        s = self.server
        started, release = threading.Event(), threading.Event()

        def stalled():
            started.set()
            release.wait()

        with mock.patch.object(s.Ambient, "sense", side_effect=stalled):
            thread = threading.Thread(target=s.Ambient.sense)
            thread.start()
            try:
                self.assertTrue(started.wait(2))
                self.legacy.touch()
                self.assert_quiet("meeting", True)
            finally:
                release.set()
                thread.join()

    def test_calendar_opt_in_and_reason_precedence(self):
        s = self.server
        now = datetime.datetime.now().astimezone()
        s.Ambient.cal_items = [dict(start=now - datetime.timedelta(minutes=5),
                                    end=now + datetime.timedelta(minutes=5), title="Focus")]
        self.assert_quiet(None, False)
        s.CFG["ambient_calendar"] = True
        self.assert_quiet("meeting", True)
        s.Ambient.recording = True
        self.assert_quiet("recording", True)
        s.Ambient.phone_call = True
        self.assert_quiet("call", True)
        s.Ambient.phone_call = False
        self.assert_quiet("recording", True)
        s.Ambient.recording = False
        self.assert_quiet("meeting", True)
        s.CFG["ambient_calendar"] = False
        self.assert_quiet(None, False)

    def test_recording_without_proactive_leaves_notification_body_on_bus(self):
        s = self.server
        s.CFG["meetingai_on"] = True
        self.reply(True)
        s.Quiet.poll_recording_once()
        self.assert_quiet("recording", True)
        row = {"key": "1", "category": "chat", "body": "Ordinary message", "app": "Test", "source": "Test"}
        with mock.patch.object(s.Inbox, "call", return_value="off"), \
                mock.patch.object(s.Ambient, "machine"), mock.patch.object(s.IdleWatch, "ensure"), \
                mock.patch.object(s.Hfp, "any_call", return_value=False), mock.patch.object(s.Beat, "sync"):
            s.Ambient.sense()
            self.assertIs(s.Ambient.digest_meeting_now, False)
            self.assertIs(s.Ambient.meeting, True)
            with mock.patch.multiple(s.Inbox, origin={}, unseen={}, acts={}, rxkeys={}, wanted=False,
                                     want=mock.Mock(return_value=True), rows=mock.Mock(return_value=[row])), \
                    mock.patch.object(s.Plug, "reaction", return_value=None):
                s.Inbox.tick()
        self.publish.assert_any_call(t="notify", **row)
