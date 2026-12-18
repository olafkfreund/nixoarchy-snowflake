"""Synthetic calendar and MeetingAI replies, with no local daemon access."""
import datetime
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import meetingai
from test_speakable import _ServerEnv


EVENT = {"id": "calendar-1", "title": " Example   Sync ", "start": "2026-12-03T11:00:00+01:00"}
SESSION = {"kind": "meeting", "id": "one", "title": "example sync", "started_at": "2026-12-03T10:15:00Z"}


class MeetingTest(unittest.TestCase):
    def test_ambiguity_and_reordering_require_exact_choice(self):
        other = dict(SESSION, id="two")
        read = Mock(side_effect=[[SESSION, other]])
        self.assertEqual(meetingai.lookup(EVENT, read=read)["state"], "choose")
        self.assertEqual(read.call_count, 1)
        read = Mock(side_effect=[[other, SESSION], {"text": "Original note"}, [
            {"id": "a", "meeting_id": "one", "source_line": 2, "text": "Follow up"},
            {"id": "b", "meeting_id": "two", "source_line": 3, "text": "Wrong meeting"}]])
        result = meetingai.lookup(EVENT, "one", read)
        self.assertEqual(result["text"], "Original note")
        self.assertEqual([x["id"] for x in result["items"]], ["a"])
        self.assertEqual(read.call_args_list[-1].args, ("items.list", "one"))

    def test_match_boundaries_and_visibility(self):
        for values in ({"kind": "interview"}, {"started_at": "2026-12-03T10:15:01Z"},
                       {"started_at": "2026-12-03T10:00:00"}, {"event_id": "another"}):
            read = Mock(return_value=[dict(SESSION, **values)])
            self.assertEqual(meetingai.lookup(EVENT, read=read)["state"], "missing")
            self.assertEqual(read.call_count, 1)

    def test_shared_id_precedes_title(self):
        read = Mock(side_effect=[[SESSION, dict(SESSION, id="two", event_id="calendar-1", title="Changed")],
                                 {"processing": True}])
        result = meetingai.lookup(EVENT, read=read)
        self.assertEqual((result["id"], result["state"]), ("two", "pending"))
        self.assertEqual(read.call_count, 2)

    def test_failed_note_does_not_present_old_text_as_ready(self):
        read = Mock(side_effect=[[SESSION], {"status": "failed", "text": "Incomplete"}, []])
        self.assertEqual(meetingai.lookup(EVENT, read=read)["state"], "unavailable")
        self.assertEqual(read.call_count, 2)

    def test_interrupted_and_daemon_down(self):
        for flags in ({"capture_interrupted": True}, {"stale": True}):
            read = Mock(side_effect=[[SESSION], dict(text="Partial text", **flags), []])
            self.assertEqual(meetingai.lookup(EVENT, read=read)["state"], "stale")
        for failure in (FileNotFoundError(), TimeoutError(), ValueError()):
            self.assertEqual(meetingai.lookup(EVENT, read=Mock(side_effect=failure)), {"state": "unavailable"})

    def test_cli_has_fixed_argv_and_enforces_byte_and_time_limits(self):
        with tempfile.TemporaryDirectory() as path, patch.dict(os.environ, {"PATH": path}):
            binary = Path(path, "nixarchy-meetingai")
            def install(source):
                binary.write_text("#!" + sys.executable + "\n" + source)
                binary.chmod(0o700)
            install('import json,sys\nprint(json.dumps({"ok":True,"data":sys.argv[1:]}))')
            mid = 'a" b'
            self.assertEqual(meetingai._read("notes.get", mid), ["ctl", "--agent", "notes.get", json.dumps({"meeting": mid})])
            for cmd in ("record.start", "session.delete", "transcript.get"):
                with self.assertRaises(ValueError):
                    meetingai._read(cmd, mid)
            install('import sys\nsys.stdout.write("x"*1000000)')
            self.assertEqual(meetingai.lookup(EVENT), {"state": "unavailable"})
            install('import time\ntime.sleep(20)')
            with patch.object(meetingai, "BUDGET", 0.1):
                self.assertEqual(meetingai.lookup(EVENT), {"state": "unavailable"})


class MeetingIntegration(_ServerEnv):
    def test_ongoing_calendar_event_keeps_quiet_without_extending_digest(self):
        s, a = self.server, self.server.Ambient
        now = datetime.datetime.fromisoformat(EVENT["start"])
        row = {"start": now, "end": now + datetime.timedelta(hours=1), "title": "Focus"}
        with patch.dict(s.CFG, meetingai_on=True, proactive=True, ambient_calendar=True, ambient_weather=False,
                        look_music=False, phone_on=False, react_load=False), patch.object(a, "cal_items", [row]), \
                patch.object(a, "events", []), patch.multiple(a, meeting=False, quiet=None, digest_meeting_now=False), \
                patch.object(a, "machine"), \
                patch.object(a, "finish_digest") as digest, patch.object(s.Desk, "locked", return_value=False), \
                patch.object(s.Call, "sync"), patch.object(s.Hfp, "any_call", return_value=False), \
                patch.object(s.Inbox, "call", return_value="off"), patch.object(s.Beat, "sync"), patch.object(s.BUS, "pub"):
            s.Quiet.poll_once(now=now)
            a.sense(now=now)
            self.assertTrue(a.meeting)  # #215: an ongoing calendar event counts for quiet.
            digest.assert_called_once_with(None)

    def test_digest_only_counts_ordinary_rows_once_per_completion(self):
        s, a = self.server, self.server.Ambient
        with patch.dict(s.CFG, meetingai_on=True, proactive=True), patch.object(s.BUS, "pub") as publish, \
                patch.object(a, "held", {}), patch.object(a, "digest_meeting", None), patch.object(a, "pending_digests", []), \
                patch.object(s.BUS, "subs", []), patch.multiple(a, locked=False, dnd=False, fullscreen=False):
            a.finish_digest("first")
            self.assertTrue(a.hold_notification({"category": "chat", "body": "private sample"}))
            self.assertFalse(a.hold_notification({"category": "chat", "card": {"buttons": ["Approve"]}}))
            self.assertFalse(a.hold_notification({"category": "chat", "phone_call": True}))
            a.finish_digest("first")
            publish.assert_not_called()
            a.finish_digest("second")
            a.finish_digest(None)
            publish.assert_not_called()
            s.BUS.subs.append(object())
            a.finish_digest(None)
            a.finish_digest(None)
            publish.assert_called_once_with(t="toast", text="Held during meeting · 1 chat")
            self.assertFalse(a.hold_notification({"category": "other"}))

    def test_only_current_calendar_selection_can_read_on_unlocked_opted_in_desktop(self):
        s = self.server
        event = {"meeting_ref": EVENT, "when": "10:00", "title": "Example Sync"}
        self.assertIsNone(s.stages.validate({"v": 1, "kind": "meeting_note", "ref": EVENT}))
        self.assertEqual(s.stages.validate({"v": 1, "kind": "calendar", "events": [event]}), {"v": 1, "kind": "calendar"})
        store = s.stages.Store()
        page = store.put(s.stages.calendar_stage([event], "09:00"))
        token = page["events"][0]["meeting"]
        self.assertNotIn("calendar-1", str(page))
        with patch.object(s, "STAGES", store), patch.dict(s.CFG, meetingai_on=False, ambient_calendar=True), \
                patch.object(s.Desk, "locked", return_value=False) as locked, \
                patch.object(s.meetingai, "lookup", return_value={"state": "pending"}) as lookup:
            body = {"token": token, "selected": "one"}
            self.assertEqual(s.meeting_note(body)["state"], "unavailable")
            s.CFG["meetingai_on"] = True
            locked.return_value = None
            self.assertEqual(s.meeting_note(body)["state"], "unavailable")
            lookup.assert_not_called()
            locked.return_value = False
            self.assertEqual(s.meeting_note(body)["state"], "pending")
            lookup.assert_called_once_with(EVENT, "one")
            store.close()
            self.assertEqual(s.meeting_note(body)["state"], "missing")
            self.assertEqual(lookup.call_count, 1)

    def test_named_calendar_zone_matches_explicit_recording_offset(self):
        start = self.server.day.calendar_time({"dateTime": "2026-12-03T11:00:00", "timeZone": "Europe/Oslo"})
        self.assertEqual(start.timestamp(), datetime.datetime.fromisoformat(EVENT["start"]).timestamp())

    def test_interval_end_and_reordered_overlaps(self):
        s = self.server
        start = datetime.datetime.fromisoformat(EVENT["start"])
        first = {"start": start, "end": start + datetime.timedelta(minutes=30), "link": "https://meet.google.com/fixture",
                 "meeting_ref": EVENT, "title": "First"}
        second = dict(first, start=start + datetime.timedelta(minutes=15), end=start + datetime.timedelta(hours=1))
        with patch.dict(s.CFG, ambient_calendar=True), patch.object(s.Ambient, "cal_items", [second, first]):
            self.assertIsNone(s.calendar_meeting_now(start - datetime.timedelta(seconds=61)))
            self.assertIs(s.calendar_meeting_now(start - datetime.timedelta(seconds=60)), first)
            self.assertIs(s.calendar_meeting_now(second["start"]), first)
            s.Ambient.cal_items.reverse()
            self.assertIs(s.calendar_meeting_now(second["start"]), first)
            self.assertIs(s.calendar_meeting_now(first["end"]), second)
            self.assertIsNone(s.calendar_meeting_now(second["end"]))

    def test_day_notes_stay_available_after_the_meeting(self):
        s = self.server
        start = datetime.datetime.fromisoformat(EVENT["start"])
        event = dict(start=start, end=start+datetime.timedelta(minutes=30), title=EVENT["title"],
                     day=start.date().isoformat(), allDay=False, url=None, link=None, meeting_ref=EVENT)
        snap = s.day.build(event["end"], [event], [], [], {"cal": "ok", "gh": "off", "tasks": "off"})
        self.assertNotIn("recent", [r["key"] for r in s.day.stage(snap)["rows"]])
        store = s.stages.Store()
        page = store.put(s.day.stage(snap, meetings=True))
        row = page["rows"][-1]["items"][0]
        self.assertEqual(store.get(row["meeting"]), ("meeting", EVENT))
        self.assertNotIn(EVENT["title"], s.day.summary(snap))
