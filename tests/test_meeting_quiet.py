import concurrent.futures
import contextlib
import datetime
import io
import json
import os
import subprocess
import sys
import threading
import time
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
        mock.patch.object(s, "FLOOR", mock.Mock()).start()
        mock.patch.multiple(s.Wake, hush=mock.Mock(), end_follow=mock.Mock(), talking_until=mock.Mock()).start()
        mock.patch.multiple(s.Speaker, todo=[], ready=[], strict=set(), queued_at={}, mail_sids={}, phone_sids={},
                            phone_call_sids=set(), proc=None, written=0, t0=0.0, prate=1000, gen=0,
                            drop_before=0, current_engine=None, current_sid=None,
                            stats={"sentences": 0, "audio_s": 0.0}, _start=mock.Mock()).start()
        mock.patch.object(s.Nudge, "pending", {}).start()
        mock.patch.object(s.Quiet, "recording_failures", 0, create=True).start()
        fake_bin = Path(self.tmp) / "bin"
        fake_bin.mkdir(exist_ok=True)
        self.binary = fake_bin / "nixarchy-meetingai"
        self.addCleanup(self.binary.unlink, missing_ok=True)
        mock.patch.dict(os.environ, PATH=f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}").start()

    def active(self, pid):
        self.mode.write_text(json.dumps({"active": True, "pid": pid}))

    def process(self, name):
        # Use the already running interpreter's executable so a Nix wrapper cannot re-exec during the cmdline read.
        proc = subprocess.Popen([name, "-c", "import time; time.sleep(30)"], executable="/proc/self/exe")
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        end = time.monotonic() + 5
        while not Path(f"/proc/{proc.pid}/cmdline").read_bytes() and time.monotonic() < end:      # empty for an instant after the start
            time.sleep(0.001)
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
                self.assertIs(s.meetingai.recording(), value if type(value) is bool else None)
        self.install('print(\'{"ok":true,"data":[]}\')\n')
        self.assertIsNone(s.meetingai.recording())
        self.install("sys.exit(1)\n")
        self.assertIsNone(s.meetingai.recording())

    def test_recording_timeout_kills_child_and_recovers(self):
        s = self.server
        pid_file = Path(self.tmp) / "hung-meetingai.pid"
        self.reply(True)
        s.Quiet.poll_recording_once()
        self.assert_quiet("recording", True)
        self.install(f"import os, time\nwith open({str(pid_file)!r}, 'w') as f: f.write(str(os.getpid()))\n"
                     "time.sleep(30)\n")
        with mock.patch.object(s.meetingai, "BUDGET", 0.5):
            for expected in (True, True, False):
                s.Quiet.poll_recording_once()
                with self.assertRaises(ProcessLookupError):
                    os.kill(int(pid_file.read_text()), 0)
                self.assert_quiet("recording" if expected else None, expected)
        self.reply(True)
        s.Quiet.poll_recording_once()
        self.assert_quiet("recording", True)
        self.reply(False)
        s.Quiet.poll_recording_once()
        self.assert_quiet(None, False)

    def test_quiet_poll_runs_during_a_blocked_ambient_calendar_fetch(self):
        s = self.server
        started, release = threading.Event(), threading.Event()
        s.CFG.update(ambient_system=False, ambient_calendar=True)

        def stalled(argv, **kwargs):
            self.assertEqual(argv[:5], ["gog", "--readonly", "--json", "calendar", "events"])
            started.set()
            release.wait()

        with mock.patch.multiple(s.Ambient, run=mock.Mock(side_effect=stalled), cal_ids=mock.Mock(return_value=["fixture"]),
                                 due={"cal": 0},
                                 data={"sys": [], "cal": None, "weather": None}), \
                concurrent.futures.ThreadPoolExecutor(max_workers=2) as worker:
            ambient = worker.submit(s.Ambient.step)
            try:
                self.assertTrue(started.wait(2))
                self.legacy.touch()
                worker.submit(s.Quiet.poll_once).result(timeout=2)
                self.assertIs(s.Ambient.meeting, True)
                self.assertEqual(s.Ambient.quiet, "meeting")
                self.assertFalse(ambient.done())
            finally:
                release.set()
            ambient.result(timeout=2)

    def test_poll_loops_recover_and_log_distinct_errors_once(self):
        q = self.server.Quiet
        for loop, poll, errors in ((q.loop, "poll_once", ["poll interrupted"]),
                                   (q.recording_loop, "poll_recording_once",
                                    ["poll interrupted", "poll interrupted", "something else"])):
            with self.subTest(poll=poll):
                stop, stderr = threading.Event(), io.StringIO()

                def attempt():
                    if fn.call_count <= len(errors):
                        raise RuntimeError(errors[fn.call_count - 1])
                    stop.set()

                with mock.patch.object(stop, "wait"), mock.patch.object(q, "stop", stop), \
                        mock.patch.object(q, poll, side_effect=attempt) as fn, contextlib.redirect_stderr(stderr):
                    loop()
                self.assertEqual(fn.call_count, len(errors) + 1)
                for error in set(errors):
                    self.assertEqual(stderr.getvalue().count(error), 1)

    def test_call_still_cancels_follow_and_listen_during_a_meeting(self):
        s = self.server
        s.CFG["phone_on"] = True
        s.Ambient.meeting, s.Ambient.quiet = True, "meeting"
        listen = mock.Mock()
        with mock.patch.object(s, "Phone", mock.Mock(call_active=True, devices=lambda: [{"call": {"state": "talking"}}])), \
                mock.patch.multiple(s.Listen, current=listen, lock=mock.Mock(locked=lambda: True)):
            s.phone_call_sync()
            s.phone_call_sync()
        self.assertEqual(s.Ambient.quiet, "call")
        listen.stop.assert_called_once_with(cancel=True)
        s.Wake.end_follow.assert_called_once_with("cancel")

    def test_ringing_announcement_and_tone_only_when_free(self):
        s = self.server
        s.CFG.update(phone_on=True, proactive=True)
        phone, hfp = s.phone.Phone(), s.hfp.Hfp()
        ring = {"state": "ringing", "caller": "Anna", "since": 1}
        pixel = {"id": "pixel", "name": "Pixel", "paired": True, "call": ring}
        with mock.patch.multiple(s, Phone=phone, Hfp=hfp, audio_player_cmd=mock.Mock(return_value=["fake-player"]),
                                 tts_engine=mock.Mock(return_value="local")), \
                mock.patch.object(s.Desk, "locked", return_value=False), mock.patch.object(s.Wake, "asleep", False), \
                mock.patch.object(s.Ambient, "dnd", False):
            for case, meeting, recording, devices, hfp_states, reason in (
                ("free", False, False, [pixel], [], None),
                ("HFP incoming", False, False, [pixel], ["incoming"], None),
                ("meeting", True, False, [pixel], [], "meeting"),
                ("recording", False, True, [pixel], [], "recording"),
                ("Flux answered", False, False, [pixel, {"paired": True, "call": {"state": "talking"}}], [], "call"),
                ("Flux waiting", False, False, [{**pixel, "call": {**ring, "waiting": True}}], [], "call"),
                ("HFP answered", False, False, [pixel], ["incoming", "active"], "call"),
                ("HFP held", False, False, [pixel], ["incoming", "held"], "call"),
            ):
                with self.subTest(case=case):
                    phone.snap = {"approvals": [], "devices": devices}
                    hfp.calls = {str(i): {"state": state} for i, state in enumerate(hfp_states)}
                    if meeting:
                        self.legacy.touch()
                    else:
                        self.legacy.unlink(missing_ok=True)
                    s.Ambient.recording = recording
                    s.Quiet.poll_once()
                    s.phone_call_sync()
                    s.Speaker.todo.clear()
                    s.phone_on_call(("call", "pixel", 1), ring)
                    self.assertEqual(s.Ambient.situation()["quiet"], reason)
                    self.assertEqual(s.Ambient.phone_call, reason == "call")
                    self.assertEqual(s.Ring.allowed(), reason is None)
                    self.assertEqual([item[2] for item in s.Speaker.todo],
                                     ["Anna is calling on your Pixel"] if reason is None else [])

    def test_playing_ring_stops_on_meeting_or_answered_edge(self):
        s = self.server
        s.CFG["phone_on"] = True
        phone = s.phone.Phone()
        with mock.patch.multiple(s, Phone=phone, audio_player_cmd=mock.Mock(return_value=["fake-player"])), \
                mock.patch.object(s.Desk, "locked", return_value=False), mock.patch.object(s.Wake, "asleep", False), \
                mock.patch.object(s.Ambient, "dnd", False), mock.patch.object(s.Speaker, "idle", return_value=True):
            for reason in ("meeting", "call"):
                with self.subTest(reason=reason):
                    started, killed, stop = threading.Event(), threading.Event(), threading.Event()
                    proc = mock.Mock()
                    proc.stdin.write.side_effect = lambda data: started.set()
                    proc.poll.side_effect = lambda: 0 if killed.is_set() else None
                    proc.kill.side_effect = killed.set
                    with mock.patch.object(s, "make_player", return_value=proc), \
                            concurrent.futures.ThreadPoolExecutor(max_workers=1) as worker:
                        future = worker.submit(s.Ring._loop, stop)
                        try:
                            self.assertTrue(started.wait(2))
                            if reason == "meeting":
                                self.legacy.touch()
                                s.Quiet.poll_once()
                            else:
                                phone.snap = {"approvals": [], "devices": [{"paired": True, "call": {"state": "talking"}}]}
                                s.phone_call_sync()
                            self.assertTrue(killed.wait(1), f"ring kept playing on the {reason} edge")
                        finally:
                            stop.set()
                            future.result(timeout=2)
                            self.legacy.unlink(missing_ok=True)
                            s.Quiet.poll_once()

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

    def post(self, path, **body):
        s = self.server
        h = object.__new__(s.Handler)
        h.path = path
        h.headers = {"X-Nixi-Token": s.TOKEN}
        h._host_ok = lambda: True
        h._body = lambda: json.dumps(body).encode()
        h.wfile = io.BytesIO()
        h.send_response = mock.Mock()
        h.send_header = mock.Mock()
        h.end_headers = mock.Mock()
        h.do_POST()
        return h.send_response.call_args.args[0], h.wfile.getvalue()

    def test_say_follow_reply_only_queues_outside_quiet(self):
        s = self.server
        with mock.patch.object(s, "tts_engine", return_value="local"):
            self.assertEqual(self.post("/api/say", text="Hello.", id=1, follow=True)[0], 200)
            self.assertEqual([row[1] for row in s.Speaker.todo], [1])
            s.Speaker.todo.clear()
            s.Ambient.meeting = True
            self.assertEqual(self.post("/api/say", text="Hello.", id=2, follow=True)[0], 200)
            self.assertEqual(s.Speaker.todo, [])
            self.publish.assert_any_call(t="spk_skip", id=2)

    def test_tts_returns_conflict_at_entry_and_across_synthesis(self):
        s = self.server
        with mock.patch.object(s, "tts_engine", return_value="local"), \
                mock.patch.object(s, "speak_sentence", return_value=None) as synth:
            s.Ambient.meeting, s.Ambient.quiet = True, "meeting"
            with self.subTest(when="entry"):
                code, body = self.post("/api/tts", text="Hello.")
                synth.assert_not_called()
                self.assertEqual((code, json.loads(body)), (409, {"error": "quiet", "reason": "meeting"}))
            s.Ambient.meeting, s.Ambient.quiet = False, None
            self.legacy.touch()
            synth.side_effect = lambda *args, **kwargs: s.Quiet.poll_once()
            with self.subTest(when="during synthesis"):
                code, body = self.post("/api/tts", text="Hello.")
                self.assertEqual(code, 409)
                self.assertEqual(json.loads(body), {"error": "quiet", "reason": "meeting"})

    def ready(self):
        self.server.Speaker.ready.append((0, 17, "Hello", b"\0" * 200, 1000, None, None, 0, True, "local", None))

    def play_ready(self):
        s = self.server

        class Done(Exception):
            pass

        with mock.patch.object(s.Speaker.cv, "wait", side_effect=Done):
            with self.assertRaises(Done):
                s.Speaker._player_loop()

    def test_player_releases_floor_when_quiet_starts_during_hold(self):
        s = self.server
        waiting, release = threading.Event(), threading.Event()
        proc = mock.Mock()
        self.ready()

        def hold(*args, **kwargs):
            waiting.set()
            return release.wait(3)

        s.FLOOR.hold.side_effect = hold
        with mock.patch.object(s.Speaker, "_player", side_effect=lambda rate: setattr(s.Speaker, "proc", proc)) as player, \
                concurrent.futures.ThreadPoolExecutor(max_workers=1) as worker:
            future = worker.submit(self.play_ready)
            try:
                self.assertTrue(waiting.wait(2))
                self.assertFalse(s.Speaker.ready)
                s.Ambient.meeting = True
            finally:
                release.set()
            future.result(timeout=3)
        player.assert_not_called()
        proc.stdin.write.assert_not_called()
        s.FLOOR.release.assert_called_once_with("speaker", 0)

    def test_live_local_stream_stops_after_first_chunk(self):
        s = self.server
        s.Speaker.proc = mock.Mock()
        s.Speaker.current_engine = "local"
        s.Speaker.proc.stdin.write.side_effect = lambda data: setattr(s.Ambient, "meeting", True)
        self.assertFalse(s.Speaker._write(b"\0" * 200, s.Speaker.gen))
        s.Speaker.proc.stdin.write.assert_called_once_with(b"\0" * 40)

    def test_quiet_edge_discards_queued_audio_and_ends_follow(self):
        s = self.server
        self.ready()
        self.legacy.touch()
        s.Quiet.poll_once()
        with mock.patch.object(s.Speaker, "_player") as player:
            self.play_ready()
        player.assert_not_called()
        s.Wake.end_follow.assert_called_once_with("cancel")

    def test_sorry_mail_and_ring_are_dropped_at_speaker(self):
        s = self.server
        s.Ambient.meeting = True
        with mock.patch.object(s.FLOOR, "floor_overlaps", return_value=False), \
                mock.patch.object(s.WaVoice, "overlaps", return_value=False), \
                mock.patch.multiple(s.Wake, in_window=mock.Mock(return_value=False), speaking=mock.Mock(return_value=False)), \
                mock.patch.object(s.MicAuto, "learn"), mock.patch.object(s, "speech_seconds", return_value=1), \
                mock.patch.object(s, "transcribe_pcm", return_value="that wasn't for you"), \
                mock.patch.object(s.stages, "lang_active", return_value="en"), \
                mock.patch.object(s.HeardCounts, "mark_not_me", return_value=True), mock.patch.object(s, "stop_proc"):
            s.Wake.check(b"\0" * 32000, 0)
        self.publish.assert_any_call(t="spk_skip", id=None)
        with mock.patch.multiple(s, MAIL_SID=17, _gog=mock.Mock(return_value={"body": "Hello"}),
                                 ollama_summary=mock.Mock(return_value="A summary"),
                                 mail_hear_current=mock.Mock(return_value=True), _mail_hear_ok=mock.Mock(return_value=True),
                                 mail_may_speak=mock.Mock(return_value=True)), \
                mock.patch.object(s.Speaker, "available", return_value=True):
            summary = s.mail_hear_work("token", "test@example.org", "id", "model", 0)
        self.assertIn("A summary", summary["summary"])
        self.publish.assert_any_call(t="spk_skip", id=18)
        with mock.patch.object(s, "PHONE_SID", 18), mock.patch.object(s, "phone_may_announce", return_value=True), \
                mock.patch.object(s.Phone, "devices", return_value=[{"id": "pixel", "name": "Pixel"}]):
            s.phone_on_call(("call", "pixel", 1), {"state": "ringing", "caller": "Anna"})
        self.publish.assert_any_call(t="spk_skip", id=19)
        self.assertFalse(s.Speaker.mail_sids)
        self.assertFalse(s.Speaker.phone_call_sids)
        self.assertFalse(s.Speaker.todo)

    def test_call_privacy_and_notify_sound_hint(self):
        s = self.server
        s.CFG.update(phone_on=True, proactive=True)
        with mock.patch.object(s.Desk, "locked", return_value=False), \
                mock.patch.object(s.Wake, "asleep", False), mock.patch.object(s.Ambient, "dnd", False), \
                mock.patch.object(s.Speaker, "available", return_value=True), \
                mock.patch.object(s.shutil, "which", return_value="/fake/notify-send"), \
                mock.patch.object(s.subprocess, "Popen") as popen:
            self.assertTrue(s.phone_may_announce())
            s.notify("Title", "Body")
            self.assertNotIn("boolean:suppress-sound:true", popen.call_args.args[0])
            s.Ambient.phone_call = True
            with self.subTest(gate="ring"):
                self.assertFalse(s.phone_may_announce())
            with self.subTest(gate="notification"):
                s.notify("Title", "Body")
                self.assertEqual(popen.call_args.args[0][-4:], ["-h", "boolean:suppress-sound:true", "Title", "Body"])

    def test_nudges_from_before_and_during_quiet_drain_as_text(self):
        s, a, n = self.server, self.server.Ambient, self.server.Nudge
        s.CFG["proactive"] = True
        with mock.patch.multiple(a, locked=False, dnd=False, fullscreen=False, unlocked_at=30), \
                mock.patch.multiple(n, last_visual=None, last_speech=None, last_kind={}, skip_cool=set(),
                                    default_ttl=set(), held=set(), watch=mock.Mock()):
            n.offer("ram", "Before quiet", True, t=10)
            self.legacy.touch()
            s.Quiet.poll_once()
            n.offer("cpu", "During quiet", True, t=20)
            self.legacy.unlink()
            s.Quiet.poll_once()
            for kind, line in (("ram", "Before quiet"), ("cpu", "During quiet")):
                with self.subTest(kind=kind):
                    n.last_visual = n.last_speech = None
                    n.tick(mono=31)
                    self.publish.assert_any_call(t="nudge", kind=kind, text=line, speak=False,
                                                 wait=None, keep=True, held=True)   # (a meeting lifted their deadlines, #216)

    def test_desk_show_is_held_in_a_meeting_a_call_and_a_recording(self):
        """#195: /api/desk's show sends nothing while held, in that reason's words; hide still goes."""
        s = self.server
        ack = {"type": "ack", "of": "desk_hide", "id": "d", "ok": True}
        mock.patch.object(s, "desk_proc", return_value=object()).start()
        mock.patch.multiple(s.Desk, locked=mock.Mock(return_value=False), fullscreen_now=mock.Mock(return_value=False)).start()
        mock.patch.object(s.Ambient, "dnd", False, create=True).start()
        ask = mock.patch.object(s.BRIDGE, "ask_ack", return_value=ack).start()

        def recording():
            self.reply(True)
            s.Quiet.poll_recording_once()
            s.Quiet.poll_once()                                  # (as assert_quiet: a recording counts as a meeting)
            self.assertEqual(s.Ambient.situation()["quiet"], "recording")
        for name, setup, words in (("meeting", lambda: setattr(s.Ambient, "meeting", True), "Not while you're in a meeting"),
                                   ("call", lambda: setattr(s.Ambient, "phone_call", True), "Not while you're in a call"),
                                   ("recording", recording, "Not while you're in a meeting")):
            with self.subTest(name=name):
                s.Ambient.meeting = s.Ambient.phone_call = False
                setup()
                r = s.desk_request("show")
                self.assertEqual((r["ok"], r["say"], r["quiet"]), (False, words, True))
                ask.assert_not_called()
                self.assertTrue(s.desk_request("hide")["ok"])
                self.assertEqual(ask.call_args.args[1], "desk_hide")
                ask.reset_mock()
