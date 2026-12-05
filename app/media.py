"""Local Now Playing metadata and bounded, on-demand artwork and lyrics."""
import base64
import hashlib
import http.client
import io
import json
import os
import re
import stat
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlencode, urlsplit

import quick

PREFIX = "org.mpris.MediaPlayer2."
OBJECT = "/org/mpris/MediaPlayer2"
PLAYER = PREFIX + "Player"
PROPERTIES = "org.freedesktop.DBus.Properties"
IMAGE_BYTES = 2_000_000
LYRIC_BYTES = 32_000
VIDEO_HOSTS = ("youtube.com", "youtu.be", "twitch.tv", "vimeo.com", "netflix.com")


def is_video(name, url):
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        host = ""
    return name.lower().split(".", 1)[0] in ("freetube", "grayjay") or any(
        host == domain or host.endswith("." + domain) for domain in VIDEO_HOSTS
    )


def players():
    ok, output = quick._run(["playerctl", "--list-all"], timeout=2)
    return [name for name in output.splitlines() if re.fullmatch(r"[\w.-]{1,200}", name)] if ok else []


def dbus(destination, path, interface, method, signature, args):
    from gi.repository import Gio, GLib

    try:
        connection = Gio.bus_get_sync(Gio.BusType.SESSION)
        reply = connection.call_sync(
            destination, path, interface, method, GLib.Variant(signature, args),
            None, Gio.DBusCallFlags.NO_AUTO_START, 1000, None,
        )
        return reply.unpack()
    except GLib.Error as error:
        raise RuntimeError("Media player is unavailable") from error


def descriptor(instance):
    try:
        owner, = dbus("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                      "GetNameOwner", "(s)", (PREFIX + instance,))
        props, = dbus(owner, OBJECT, PROPERTIES, "GetAll", "(s)", (PLAYER,))
    except (ImportError, RuntimeError, TypeError, ValueError):
        return None
    metadata = props.get("Metadata", {})
    if not isinstance(metadata, dict) or props.get("PlaybackStatus") not in ("Playing", "Paused", "Stopped"):
        return None

    def field(key, limit=2048):
        value = metadata.get(key)
        return value[:limit].strip() if isinstance(value, str) else ""

    artists = metadata.get("xesam:artist")
    artist = ", ".join(a[:256] for a in artists[:8] if isinstance(a, str)) if isinstance(artists, (list, tuple)) else ""
    track_id = field("mpris:trackid")
    if track_id == OBJECT + "/TrackList/NoTrack":
        track_id = ""
    title, url = field("xesam:title", 512), field("xesam:url")
    identity = hashlib.sha256(json.dumps([instance, owner, track_id, url, title, artist]).encode()).hexdigest()
    micros = metadata.get("mpris:length")
    return {"player": instance, "owner": owner, "id": identity, "title": title,
            "artist": artist, "album": field("xesam:album", 512), "url": url,
            "art": field("mpris:artUrl"), "words": field("xesam:asText", LYRIC_BYTES),
            "duration": micros / 1_000_000 if type(micros) is int and 0 < micros < 86_400_000_000 else None,
            "status": props.get("PlaybackStatus"), "can_next": props.get("CanGoNext", True) is True,
            "can_play": props.get("CanPlay", True) is True, "can_pause": props.get("CanPause", True) is True}


def public(track):
    if not track:
        return {"status": "missing"}
    display = {key: track[key] for key in (
        "player", "id", "title", "artist", "album", "status", "can_next", "can_play", "can_pause"
    )}
    display["art_key"] = hashlib.sha256(track["art"].encode()).hexdigest() if track["art"] else ""
    return {"status": "ok", "track": display}


def music_root():
    ok, value = quick._run(["xdg-user-dir", "MUSIC"], timeout=1)
    home = Path.home().resolve()
    candidates = (Path(value), home / "Music") if ok and value else (home / "Music",)
    for path in candidates:
        try:
            if path.is_absolute() and (resolved := path.resolve()) not in (home, Path("/")):
                return resolved
        except (OSError, RuntimeError):
            continue
    return None


def local_path(url):
    try:
        parts = urlsplit(url)
        path = Path(unquote(parts.path))
        if parts.scheme == "file" and parts.netloc.lower() in ("", "localhost") and not (parts.query or parts.fragment) and path.is_absolute():
            return path.resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        pass
    return None


def read_local(path, roots, maximum):
    try:
        resolved = path.resolve(strict=True)
        allowed = tuple(root.resolve() for root in roots if root is not None)
        if not any(resolved.is_relative_to(root) for root in allowed) or not resolved.is_file():
            return None
        fd = os.open(resolved, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            actual = Path(os.readlink(f"/proc/self/fd/{fd}"))
            if not stat.S_ISREG(info.st_mode) or info.st_size > maximum:
                return None
            if not any(actual.is_relative_to(root) for root in allowed):
                return None
            data = stream.read(maximum + 1)
            return data if len(data) <= maximum else None
    except (OSError, RuntimeError, ValueError):
        return None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def download(url, maximum, timeout=2):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
    deadline = time.monotonic() + timeout
    request = urllib.request.Request(url, headers={"User-Agent": "nixi-companion/1"})
    with opener.open(request, timeout=timeout) as reply:
        data = bytearray()
        while len(data) <= maximum and time.monotonic() < deadline:
            chunk = reply.read1(min(65536, maximum - len(data) + 1))
            if not chunk:
                return bytes(data)
            data.extend(chunk)
    raise ValueError("Invalid media response length or timeout")


def artwork(url):
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        parts = urlsplit(url)
        if parts.scheme == "https" and parts.netloc.lower() in ("i.scdn.co", "i.scdn.co:443"):
            data = download(url, IMAGE_BYTES)
        else:
            path = local_path(url)
            if path is None:
                return None
            cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
            data = read_local(path, (music_root(), cache / "vlc" / "art"), IMAGE_BYTES)
        if not data:
            return None
        with Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as image:
            if image.width * image.height > 4_000_000:
                return None
            image.thumbnail((128, 128))
            clean = Image.new("RGB", image.size)
            clean.paste(image.convert("RGB"))
            out = io.BytesIO()
            clean.save(out, "JPEG", quality=85)
        return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")
    except (OSError, ValueError, http.client.HTTPException, Image.DecompressionBombError):
        return None


def transcript(text):
    return re.sub(r"(?m)^(?:\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\])+\s*|^\[(?:ar|al|ti|by|offset|re|ve):[^\n]*\]\s*$",
                  "", text[:LYRIC_BYTES]).strip()


def lyrics(track, online):
    local = track.get("words") or ""
    if not local and track.get("url"):
        path = local_path(track["url"])
        root = music_root()
        if path is not None and root is not None and path.is_relative_to(root) and path.is_file():
            for extension in (".lrc", ".txt"):
                if path.suffix.lower() == extension:
                    continue
                data = read_local(path.with_suffix(extension), (root,), LYRIC_BYTES)
                if data and (local := transcript(data.decode("utf-8-sig", errors="replace"))):
                    break
    if local := transcript(local):
        return {"status": "ok", "text": local}
    if not online or not track.get("title") or not track.get("artist"):
        return {"status": "missing"}

    fields = {k + "_name": track[k] for k in ("title", "artist", "album") if track.get(k)}
    fields["track_name"] = fields.pop("title_name")
    exact = bool(fields.get("album_name") and track.get("duration"))
    if exact:
        fields["duration"] = round(track["duration"])
    endpoint = "get" if exact else "search"
    try:
        result = json.loads(download(f"https://lrclib.net/api/{endpoint}?" + urlencode(fields), 200_000))
    except urllib.error.HTTPError as err:
        return {"status": "missing" if err.code == 404 else "error"}
    except (OSError, ValueError, http.client.HTTPException):
        return {"status": "error"}
    rows = result if not exact and isinstance(result, list) else [result]
    matches = [row for row in rows if isinstance(row, dict) and all(
        isinstance(row.get(key), str) and row[key].strip().casefold() == value.strip().casefold()
        for key, value in (("trackName", track["title"]), ("artistName", track["artist"]),
                           ("albumName", track.get("album"))) if value
    ) and (not track.get("duration") or (type(row.get("duration")) in (int, float)
           and abs(row["duration"] - track["duration"]) <= 2))]
    if len(matches) != 1:
        return {"status": "missing"}
    match = matches[0]
    if match.get("instrumental") is True:
        return {"status": "instrumental"}
    text = match.get("plainLyrics") or match.get("syncedLyrics")
    return {"status": "ok", "text": clean} if isinstance(text, str) and (clean := transcript(text)) else {"status": "missing"}


def request(body, online=False):
    if not isinstance(body, dict) or not isinstance(action := body.get("action"), str):
        return {"status": "invalid"}
    if action == "open":
        for name in players():
            track = descriptor(name)
            if track and track["status"] == "Playing" and not is_video(name, track["url"]):
                return public(track)
        return public(None)
    if action in ("quieter", "louder"):
        result = quick.handle(action)
        return {"status": "ok", "message": result["say"]} if result else {"status": "error"}

    instance = body.get("player")
    if not isinstance(instance, str) or not re.fullmatch(r"[\w.-]{1,200}", instance):
        return {"status": "invalid"}
    track = descriptor(instance)
    if not track or track["status"] == "Stopped" or is_video(instance, track["url"]):
        return public(None)
    if action == "refresh":
        return public(track)
    if track["id"] != body.get("track"):
        return {"status": "stale"}
    if action in ("pause", "play", "next"):
        if not track["can_" + action]:
            return {"status": "error"}
        try:
            dbus(track["owner"], OBJECT, PLAYER, action.capitalize(), "()", ())
        except (ImportError, RuntimeError, TypeError, ValueError):
            return {"status": "error"}
        return {"status": "ok", "message": {"pause": "Paused.", "play": "Playing.", "next": "Next track."}[action]}
    if action == "art":
        result = {"status": "ok", "art": artwork(track["art"])}
    elif action == "lyrics":
        result = lyrics(track, online)
    else:
        return {"status": "invalid"}
    latest = descriptor(instance)
    if latest is None or latest["id"] != track["id"] or (action == "art" and latest["art"] != track["art"]):
        return {"status": "stale"}
    return {"track": track["id"], **result}
