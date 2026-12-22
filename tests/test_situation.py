import datetime
import json
import os
import queue
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv


class SituationTest(_ServerEnv):
    """Meeting mode and calendar quiet, plus the situational cues."""

    def setUp(self):
        S = self.server
        saved = dict(S.CFG)
        self.addCleanup(lambda: (S.CFG.clear(), S.CFG.update(saved)))
        S.CFG.update(proactive=True, ambient_calendar=False, look_music=False)
        failed = mock.patch.object(S.plugins, "_failed", side_effect=lambda cmd, out, i: out.__setitem__(i, []))
        failed.start()
        self.addCleanup(failed.stop)
        ipc = mock.patch.object(S.Inbox, "call", return_value=None)
        ipc.start()
        self.addCleanup(ipc.stop)
        env = mock.patch.dict(os.environ, {"XDG_STATE_HOME": os.path.join(self.tmp, "sit-state")})
        env.start()
        self.addCleanup(env.stop)
        ev = mock.patch.object(S.Ambient, "events", [])
        ev.start()
        self.addCleanup(ev.stop)
        lk = mock.patch.object(S.Desk, "locked", return_value=False)
        self.lock = lk.start()
        self.addCleanup(lk.stop)
        S.Ambient.meeting = S.Ambient.music = S.Ambient.video = False
        self.addCleanup(lambda: (setattr(S.Ambient, "meeting", False), setattr(S.Ambient, "quiet", None)))
        self.addCleanup(lambda: (setattr(S.Ambient, "music", False), setattr(S.Ambient, "video", False)))
        self.addCleanup(lambda: S.Ambient.__dict__ and [setattr(S.Ambient, k, False) for k in ("cpu_hot", "ram_low", "fullscreen", "locked")])
        S.Ambient.hot_since, S.Ambient.lock_since = None, 0.0
        S.Desk.fullscreen = False
        self.addCleanup(setattr, S.Desk, "fullscreen", False)
        S.Ambient.sky, S.Ambient.birthdays = None, set()
        for k in ("look_weather", "look_night", "look_party", "look_coding", "ambient_weather"):
            S.CFG[k] = False

    def flag(self, on):
        f = Path(os.environ["XDG_STATE_HOME"]) / "meeting-mode" / "active"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.unlink(missing_ok=True)
        if on:
            f.touch()

    def test_flag_file_means_meeting(self):
        A = self.server.Ambient
        self.flag(False)
        self.server.Quiet.poll_once()
        self.assertFalse(A.meeting)
        self.flag(True)
        self.server.Quiet.poll_once()
        self.assertTrue(A.meeting)
        self.flag(False)
        self.server.Quiet.poll_once()
        self.assertFalse(A.meeting)

    def test_legacy_flag_counts_without_proactive_opt_in(self):
        A = self.server.Ambient
        self.server.CFG["proactive"] = False
        self.flag(True)
        self.addCleanup(self.flag, False)
        self.server.Quiet.poll_once()
        self.assertTrue(A.meeting)  # #215: the legacy flag counts with proactive off.

    def test_calendar_item_a_minute_away(self):
        S = self.server
        now = datetime.datetime.now().astimezone()
        self.flag(False)
        end = now + datetime.timedelta(minutes=30)
        with mock.patch.object(S.Ambient, "cal_items", [{"start": now + datetime.timedelta(seconds=45), "end": end}]):
            S.Quiet.poll_once(now)
            self.assertFalse(S.Ambient.meeting)           # calendar cues are off
            S.CFG["ambient_calendar"] = True
            S.Quiet.poll_once(now)
            self.assertTrue(S.Ambient.meeting)
        with mock.patch.object(S.Ambient, "cal_items", [{"start": now + datetime.timedelta(minutes=5), "end": end}]):
            S.Quiet.poll_once(now)
            self.assertFalse(S.Ambient.meeting)

    def test_wake_word_pauses_in_a_meeting(self):
        S = self.server
        S.CFG["wake_word"] = True
        with mock.patch.object(S.Wake, "asleep", False), mock.patch.object(S.Wake, "speaking", return_value=False), \
                mock.patch.object(S.FLOOR, "floor_overlaps", return_value=False):      # (not this machine's real voice lock)
            S.Ambient.meeting = False
            self.assertTrue(S.Wake.should_run())
            S.Ambient.meeting = True
            self.assertFalse(S.Wake.should_run())

    def proc(self, load, avail, total=1000):
        d = Path(tempfile.mkdtemp(dir=self.tmp))
        (d / "loadavg").write_text(f"{load} 1.0 1.0 1/100 123\n")
        (d / "meminfo").write_text(f"MemTotal:       {total} kB\nMemFree: 1 kB\nMemAvailable:   {avail} kB\n")
        return str(d)

    def test_cpu_needs_30s_and_clears_at_70_percent(self):
        S = self.server
        S.CFG["react_load"] = True
        cores = os.cpu_count() or 1
        A = S.Ambient
        hot, mid, cool = self.proc(cores + 1, 900), self.proc(cores * .8, 900), self.proc(cores * .5, 900)
        A.sense(proc=hot, mono=100)
        A.sense(proc=hot, mono=125)
        self.assertFalse(A.cpu_hot)
        A.sense(proc=hot, mono=131)
        self.assertTrue(A.cpu_hot)
        A.sense(proc=mid, mono=140)                       # between 0.7 and 1.0 x cores: stays hot
        self.assertTrue(A.cpu_hot)
        A.sense(proc=cool, mono=150)
        self.assertFalse(A.cpu_hot)
        A.sense(proc=hot, mono=160)                       # a dip restarts the 30 s
        A.sense(proc=hot, mono=185)
        self.assertFalse(A.cpu_hot)

    def test_ram_hysteresis(self):
        S = self.server
        S.CFG["react_load"] = True
        A = S.Ambient
        A.sense(proc=self.proc(1, 90))
        self.assertTrue(A.ram_low)
        A.sense(proc=self.proc(1, 200))                   # 20%: still low (re-arms above 25%)
        self.assertTrue(A.ram_low)
        A.sense(proc=self.proc(1, 300))
        self.assertFalse(A.ram_low)

    def test_load_and_ram_need_both_switches(self):
        A = self.server.Ambient
        cores = os.cpu_count() or 1
        for cfg in ({"react_load": False}, {"react_load": True, "proactive": False}):
            self.server.CFG.update(cfg)
            A.sense(proc=self.proc(cores + 5, 10), mono=1)
            A.sense(proc=self.proc(cores + 5, 10), mono=100)
            self.assertFalse(A.cpu_hot or A.ram_low, cfg)

    def test_lock_edges_and_publishing(self):
        S = self.server
        A = S.Ambient
        q = S.BUS.sub()
        self.addCleanup(S.BUS.unsub, q)
        self.lock.return_value = True
        A.sense(mono=1000)
        self.assertEqual((A.locked, A.lock_since), (True, 1000))
        self.assertEqual(q.get_nowait()["locked"], True)
        A.sense(mono=1100)                                # no change, nothing published
        self.assertTrue(q.empty())
        self.lock.return_value = False
        A.sense(mono=1400)
        self.assertEqual((A.locked, A.lock_since, A.unlocked_at, A.last_lock_len), (False, 0.0, 1400, 400))
        self.assertEqual(q.get_nowait()["locked"], False)

    def at(self, y, mo, d, h=12, mi=0):
        return datetime.datetime(y, mo, d, h, mi).astimezone()

    def test_sky_glyphs(self):
        A = self.server.Ambient
        self.assertEqual(A.sky_of("\ue318\n"), "rain")
        self.assertEqual(A.sky_of("\ue3ad"), "rain")
        self.assertEqual(A.sky_of("\ue327 "), "snow")
        self.assertIsNone(A.sky_of("\ue30d"))             # sun
        self.assertIsNone(A.sky_of(""))
        self.assertIsNone(A.sky_of(None))                  # offline: exit 1

    def test_the_look_keys_gate_weather_night_party(self):
        S = self.server
        A = S.Ambient
        night = self.at(2026, 10, 30, 23, 30)
        A.sky = "snow"
        A.sense(night)
        self.assertEqual((A.weather, A.night, A.party), (None, False, False))     # all off by default
        S.CFG.update(look_weather=True, look_night=True, look_party=True, ambient_weather=True)
        A.sense(self.at(2026, 12, 25, 23, 30))
        self.assertEqual((A.weather, A.night, A.party), ("snow", True, True))
        S.CFG["ambient_weather"] = False                   # the weather look needs the weather source
        A.sense(night)
        self.assertIsNone(A.weather)
        S.CFG["proactive"] = False
        A.sense(night)
        self.assertEqual((A.weather, A.night, A.party), (None, False, False))
        A.sky = None

    def test_night_window_edges(self):
        S = self.server
        S.CFG.update(look_night=True)
        A = S.Ambient
        for (h, mi), want in {(22, 59): False, (23, 0): True, (4, 59): True, (5, 0): False}.items():
            A.sense(self.at(2026, 10, 30, h, mi))
            self.assertEqual(A.night, want, (h, mi))

    def test_party_dates(self):
        S = self.server
        S.CFG.update(look_party=True)
        A = S.Ambient
        for (mo, d), want in {(1, 1): True, (12, 24): True, (12, 25): True, (12, 31): True, (12, 26): False, (6, 15): False}.items():
            A.sense(self.at(2026, mo, d))
            self.assertEqual(A.party, want, (mo, d))

    def test_a_birthday_in_the_calendar_keeps_no_title(self):
        S = self.server
        A = S.Ambient
        S.CFG.update(look_party=True)
        conf = S.NIXI_CONF.parent / "calendars.json"
        conf.parent.mkdir(parents=True, exist_ok=True)
        conf.write_text(json.dumps([{"enabled": True, "googleCalendarId": "cal"}]))
        self.addCleanup(conf.unlink)
        out = json.dumps({"events": [
            {"id": "a", "summary": "Anna's birthday", "start": {"date": "2026-10-30"}},            # all-day
            {"id": "b", "summary": "Standup", "start": {"dateTime": "2026-10-30T09:00:00+00:00"}},
            {"id": "c", "summary": "Pappas BURSDAG", "start": {"dateTime": "2026-10-31T18:00:00+00:00"}}]})
        with mock.patch.object(S.Ambient, "run", return_value=out):
            A.fetch("cal")
        self.addCleanup(setattr, A, "birthdays", set())
        self.assertEqual(A.birthdays, {"2026-10-30", "2026-10-31"})
        self.assertNotIn("Anna", repr(vars(A)))
        self.assertNotIn("Anna", repr(A.events))
        self.assertEqual([e[1] for e in A.events], ["Standup", "Pappas BURSDAG"])      # (timed items keep their cue, as before)
        A.sense(self.at(2026, 10, 30))
        self.assertTrue(A.party)
        A.sense(self.at(2026, 10, 29))
        self.assertFalse(A.party)

    def test_a_failed_lock_query_is_not_an_unlock(self):
        A = self.server.Ambient
        self.lock.return_value = True
        A.sense(mono=1000)
        self.lock.return_value = None
        A.sense(mono=1100)
        self.assertEqual((A.locked, A.lock_since, A.unlocked_at), (True, 1000, 0.0))

    def test_fullscreen_stops_the_lease(self):
        S = self.server
        with mock.patch.object(S.BUS, "subs", [queue.Queue()]), mock.patch.object(S.Wake, "asleep", False):
            S.CFG.update(notifications_takeover=True)
            self.assertTrue(S.Inbox.want())
            S.Desk.fullscreen = True
            self.assertFalse(S.Inbox.want())
            S.Ambient.sense()
            self.assertTrue(S.Ambient.fullscreen)

    def test_display_holds_publish_with_proactive_off(self):
        S = self.server
        S.CFG.update(proactive=False, whatsapp_on=False)
        with mock.patch.object(S.BUS, "pub") as pub, mock.patch.object(S.Desk, "ask") as ask:
            for t, locked, fullscreen in ((1000, True, False), (1001, False, False),
                                          (1002, False, True), (1003, False, False)):
                with self.subTest(locked=locked, fullscreen=fullscreen, t=t):
                    pub.reset_mock()
                    self.lock.return_value = locked
                    ask.return_value = {"fullscreen": 2 if fullscreen else 0}
                    S.Ambient.sense(mono=t)
                    events = [c.kwargs for c in pub.call_args_list if c.kwargs.get("t") == "situation"]
                    self.assertEqual([(e["locked"], e["fullscreen"]) for e in events], [(locked, fullscreen)])

    def test_track_counts_changes_of_the_followed_player_only(self):
        S = self.server
        A = S.Ambient
        S.CFG.update(look_music=True, reactions=True)
        self.addCleanup(lambda: (setattr(A, "followed", None), setattr(A, "track", 0), setattr(A, "music", False)))
        A.followed, A.track, A.music = None, 0, False
        def sense(*rows):
            A.music_due = 0.0
            out = "".join(f"{n}\t{st}\t\t{t}\n" for n, st, t in rows)
            with mock.patch.object(A, "run", return_value=out) as r:
                A.sense()
            self.assertEqual(r.call_args[0][0][:3], ["playerctl", "-a", "metadata"])
        sense(("mpv", "Playing", "/t/1Song\tA"))
        self.assertTrue(A.music)
        self.assertEqual(A.track, 0)                                      # starting is not a change
        sense(("mpv", "Playing", "/t/1Song\tA"))
        self.assertEqual(A.track, 0)
        sense(("mpv", "Playing", "/t/1Song\tA"), ("firefox", "Playing", "/x/9Video"))
        self.assertEqual(A.track, 0)                                      # a second player starting changes nothing
        sense(("mpv", "Playing", "/t/2Song B"), ("firefox", "Playing", "/x/9Video"))
        self.assertEqual(A.track, 1)
        sense(("mpv", "Paused", "/t/2Song B"))
        self.assertFalse(A.music)
        self.assertNotIn("Song", repr(vars(A)))                           # no title is kept
        self.assertNotIn("Song", json.dumps(A.situation()))

    def test_track_stays_put_with_reactions_off(self):
        S = self.server
        A = S.Ambient
        S.CFG.update(look_music=True, reactions=False)
        self.addCleanup(lambda: (setattr(A, "followed", None), setattr(A, "track", 0), setattr(A, "music", False)))
        A.followed, A.track = None, 0
        for out in ("spotify\tPlaying\tspotify:track:1\t/t/1Song A\n", "spotify\tPlaying\tspotify:track:2\t/t/2Song B\n"):
            A.music_due = 0.0
            with mock.patch.object(A, "run", return_value=out) as r:
                A.sense()
            self.assertEqual(r.call_args[0][0], ["playerctl", "-a", "metadata", "--format",
                                               "{{playerName}}\t{{status}}\t{{xesam:url}}\t{{mpris:trackid}}{{title}}"])
        self.assertTrue(A.music)
        self.assertEqual(A.track, 0)

    def test_chrome_youtube_window_classifies_url_less_player(self):
        S, A = self.server, self.server.Ambient
        S.CFG.update(look_music=True, reactions=False)
        track = "A small video"
        row = f"chromium.instance\tPlaying\t\t/track/{track}\n"
        cases = (
            (f"{track} - YouTube - Google Chrome", True),
            (f"{track} - Google Chrome", False),
            ("Another video - YouTube - Google Chrome", False),
            (None, False),
        )
        for window, want_video in cases:
            with self.subTest(window=window):
                A.music_due = 0
                def run(argv, timeout=3):
                    if argv[:3] == ["playerctl", "-a", "metadata"]:
                        return row
                    if argv == ["hyprctl", "clients", "-j"]:
                        return json.dumps([{"class": "google-chrome", "title": window}]) if window else None
                    if argv == ["playerctl", "-p", "chromium.instance", "metadata", "title"]:
                        return track
                    self.fail(f"unexpected command: {argv}")
                with mock.patch.object(A, "run", side_effect=run) as calls:
                    A.sense()
                self.assertEqual((A.music, A.video), (not want_video, want_video))
                self.assertEqual(sum(c.args[0] == ["hyprctl", "clients", "-j"] for c in calls.call_args_list), 1)
                self.assertNotIn(track, json.dumps(A.situation()))

    def test_media_kind_player_rows(self):
        S = self.server
        cases = (
            ("spotify\tPlaying\tspotify:track:1\tSong", (True, False)),
            ("firefox\tPlaying\thttps://www.youtube.com/watch?v=x\tVideo", (False, True)),
            ("firefox\tPlaying\thttps://m.youtube.com/watch?v=x\tVideo", (False, True)),
            ("firefox\tPlaying\thttps://youtu.be/x\tVideo", (False, True)),
            ("firefox\tPlaying\thttps://www.twitch.tv/x\tVideo", (False, True)),
            ("firefox\tPlaying\thttps://vimeo.com/x\tVideo", (False, True)),
            ("firefox\tPlaying\thttps://netflix.com/x\tVideo", (False, True)),
            ("firefox\tPlaying\thttps://notyoutube.com/x\tSong", (True, False)),
            ("firefox\tPlaying\thttps://youtube.com.evil.net/x\tSong", (True, False)),
            ("mpv\tPlaying\tfile:///x/probe.mkv\tFile", (True, False)),
            ("mpv\tPlaying\thttps://www.youtube.com/watch?v=jNQXAC9IVRw\tVideo", (False, True)),
            ("freetube\tPlaying\t\tVideo", (False, True)),
            ("grayjay\tPlaying\t\tVideo", (False, True)),
            ("chromium\tPlaying\t\tVideo", (True, False)),
            ("mpv\tPlaying\tfile:///x/probe.mkv\tA\tB", (True, False)),
            ("mpv\tPlaying\thttp://[::1\tBad URL", (True, False)),
            ("mpv\tPlaying", (True, False)),
            ("mpv\tPaused\thttps://youtube.com/x\tVideo", (False, False)),
            ("", (False, False)),
        )
        for row, want in cases:
            with self.subTest(row=row):
                self.assertEqual(S.media_kind([row]), want)
        self.assertEqual(S.media_kind(["mpv\tPlaying\thttps://www.youtube.com/watch?v=jNQXAC9IVRw\tVideo",
                                       "chromium\tPlaying\t\tVideo"]), (False, True))
        self.assertEqual(S.media_kind([]), (False, False))

    def test_media_sense_publishes_only_kind_and_clears_it(self):
        S, A = self.server, self.server.Ambient
        S.CFG.update(look_music=True, reactions=False)
        q = S.BUS.sub()
        self.addCleanup(S.BUS.unsub, q)
        url = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
        title = "Private\tTitle"
        A.music_due = 0.0
        with mock.patch.object(A, "run", return_value=f"mpv\tPlaying\t{url}\t{title}\n"):
            A.sense()
        self.assertEqual((A.music, A.video), (False, True))
        event = q.get_nowait()
        self.assertEqual((event["music"], event["video"]), (False, True))
        self.assertNotIn(url, repr(event))
        self.assertNotIn(title, repr(event))
        self.assertNotIn(url, repr(A.situation()))
        A.music_due = 0.0
        with mock.patch.object(A, "run", return_value=None):
            A.sense()
        self.assertEqual((A.music, A.video), (False, False))
        S.CFG["look_music"] = False
        A.video = True
        A.sense()
        self.assertEqual((A.music, A.video), (False, False))
        with mock.patch.object(S.Wake, "asleep", True):
            A.music = A.video = True
            A.sense()
        self.assertEqual((A.music, A.video), (False, False))

    def test_player_check_output_through_sense(self):
        S, A = self.server, self.server.Ambient
        S.CFG.update(look_music=True, reactions=False)
        chromium = "chromium\tPlaying\t\tBrowser"
        file = "mpv\tPlaying\tfile:///x/probe.mkv\tFile"
        video = "mpv\tPlaying\thttps://www.youtube.com/watch?v=jNQXAC9IVRw\tVideo"
        for out, want in ((chromium, (True, False)), (file, (True, False)),
                          (video, (False, True)), (video + "\n" + chromium, (False, True))):
            with self.subTest(out=out):
                A.music_due = 0.0
                with mock.patch.object(A, "run", return_value=out) as run:
                    A.sense()
                self.assertEqual(run.call_count, 2 if out == chromium else 1)
                self.assertEqual((A.music, A.video), want)

if __name__ == "__main__":
    unittest.main()
