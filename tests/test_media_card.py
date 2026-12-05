"""Now Playing uses the UI token and the exact D-Bus owner."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit
from unittest import mock

from test_speakable import _ServerEnv


class MediaCardTest(_ServerEnv):
    def test_token_boundary(self):
        s = self.server
        handler = s.Handler.__new__(s.Handler)
        handler.path = "/api/music"
        handler._body = lambda: json.dumps({"action": "open"}).encode()
        handler._json = mock.Mock()
        handler.headers = {"Host": "127.0.0.1", "X-Nixi-Token": s.TOOL_TOKEN}
        handler.do_POST()
        self.assertEqual(handler._json.call_args.args[-1], 403)

    def test_assets_stay_inside_roots_and_are_bounded(self):
        m = self.server.media
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "Music"
            root.mkdir()
            outside = root.parent / "other.txt"
            outside.write_text("outside")
            (root / "linked.txt").symlink_to(outside)
            (root / "song.txt").write_text("hello")
            self.assertIsNone(m.read_local(root / "linked.txt", (root,), 32))
            self.assertIsNone(m.read_local(root / "song.txt", (root,), 3))
            self.assertEqual(m.read_local(root / "song.txt", (root,), 32), b"hello")
        for url in ("http://i.scdn.co/image/a", "https://i.scdn.co:8080/image/a",
                    "https://i.scdn.co.example/image/a", "https://user@i.scdn.co/image/a"):
            with self.subTest(url=url), mock.patch.object(m, "download") as fetch:
                self.assertIsNone(m.artwork(url))
                fetch.assert_not_called()
        self.assertIsNone(m.NoRedirect().redirect_request(None, None, None, None, None))

    def test_local_lyrics_take_priority_and_online_defaults_off(self):
        s = self.server
        m = s.media
        track = {"title": "Song", "artist": "Artist", "words": "[00:01.20]a line"}
        with mock.patch.object(m, "download") as fetch:
            self.assertEqual(m.lyrics(track, True), {"status": "ok", "text": "a line"})
            self.assertEqual(m.lyrics(dict(track, words=""), False), {"status": "missing"})
            fetch.assert_not_called()
        self.assertFalse(s.DEFAULTS["music_online_lyrics"])

    def test_transport_uses_the_displayed_owner(self):
        m = self.server.media
        tracks = {
            "fixture.1": {"player": "fixture.1", "owner": ":1.10", "id": "a", "title": "Song",
                          "artist": "", "album": "", "status": "Playing", "url": "", "art": "",
                          "can_play": True, "can_pause": True, "can_next": True},
            "fixture.2": {"player": "fixture.2", "owner": ":1.11", "id": "b", "title": "Other",
                          "artist": "", "album": "", "status": "Playing", "url": "", "art": "",
                          "can_play": True, "can_pause": True, "can_next": True},
        }
        with mock.patch.object(m, "players", return_value=list(tracks)), \
                mock.patch.object(m, "descriptor", side_effect=tracks.get), \
                mock.patch.object(m, "dbus") as bus:
            opened = m.request({"action": "open"})["track"]
            self.assertEqual(opened["player"], "fixture.1")
            self.assertNotIn("url", opened)
            self.assertNotIn("owner", opened)
            target = {"player": opened["player"], "track": opened["id"]}
            self.assertEqual(m.request({"action": "pause", **target})["status"], "ok")
            bus.assert_called_once_with(":1.10", m.OBJECT, m.PLAYER, "Pause", "()", ())
            tracks["fixture.1"]["status"] = "Paused"
            self.assertEqual(m.request({"action": "refresh", **target})["track"]["status"], "Paused")
            self.assertEqual(m.request({"action": "next", **dict(target, track="old")})["status"], "stale")
            del tracks["fixture.1"]
            self.assertEqual(m.request({"action": "next", **target})["status"], "missing")
            self.assertEqual(bus.call_count, 1)
            self.assertEqual(m.request({"action": "open"})["track"]["player"], "fixture.2")

    def test_old_assets_are_discarded_during_track_changes(self):
        m = self.server.media
        old = {"id": "a", "status": "Playing", "url": "", "art": ""}
        new = dict(old, id="b")
        with mock.patch.object(m, "descriptor", side_effect=(old, new)), \
                mock.patch.object(m, "artwork", return_value="cover"):
            self.assertEqual(m.request({"action": "art", "player": "fixture", "track": "a"}), {"status": "stale"})

    def test_online_lookup_uses_fixed_host_and_only_track_fields(self):
        m = self.server.media
        track = {"title": "Song", "artist": "Artist", "album": "Album", "duration": 100, "url": "file:///other"}
        row = {"trackName": "Song", "artistName": "Artist", "albumName": "Album", "duration": 100,
               "syncedLyrics": "[00:12.20]matching"}
        with mock.patch.object(m, "download", return_value=json.dumps(row).encode()) as fetch:
            self.assertEqual(m.lyrics(track, True), {"status": "ok", "text": "matching"})
        url = urlsplit(fetch.call_args.args[0])
        self.assertEqual((url.scheme, url.netloc, url.path), ("https", "lrclib.net", "/api/get"))
        self.assertEqual(parse_qs(url.query), {"track_name": ["Song"], "artist_name": ["Artist"],
                                               "album_name": ["Album"], "duration": ["100"]})
        with mock.patch.object(m, "download", return_value=json.dumps([row, row]).encode()):
            self.assertEqual(m.lyrics({"title": "Song", "artist": "Artist"}, True), {"status": "missing"})
