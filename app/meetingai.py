"""On-demand local MeetingAI reads. Nothing is cached, logged, or sent to a model."""
import datetime
import json
import os
import selectors
import subprocess
import time
import unicodedata

BUDGET = 3
LIMIT = 512 * 1024


def _id(value):
    return isinstance(value, str) and 0 < len(value) <= 256 and value.isprintable()


def _read(command, meeting=None):
    if not ((command in ("session.list", "state.get") and meeting is None) or
            (command in ("notes.get", "items.list") and _id(meeting))):
        raise ValueError("invalid request")
    argv = ["nixarchy-meetingai", "ctl", "--agent", command]
    if meeting is not None:
        argv.append(json.dumps({"meeting": meeting}))
    deadline = time.monotonic() + BUDGET
    data = bytearray()
    with subprocess.Popen(argv, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdout=subprocess.PIPE) as proc:
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout, selectors.EVENT_READ)
                while len(data) <= LIMIT:
                    left = deadline - time.monotonic()
                    if left <= 0 or not sel.select(left):
                        raise TimeoutError
                    block = os.read(proc.stdout.fileno(), min(65536, LIMIT + 1 - len(data)))
                    if not block:
                        break
                    data.extend(block)
            if len(data) > LIMIT or proc.wait(timeout=max(0, deadline - time.monotonic())):
                raise ValueError("invalid response")
        finally:
            if proc.poll() is None:
                proc.kill()
    reply = json.loads(data)
    if not isinstance(reply, dict) or reply.get("ok") is not True:
        raise ValueError("unavailable")
    return reply["data"]


def recording():
    """Return the recording flag, or None when the daemon's state is unknown."""
    try:
        data = _read("state.get")
    except (KeyError, OSError, ValueError, subprocess.SubprocessError, RecursionError):
        return None
    flag = data.get("recording") if isinstance(data, dict) else None
    return flag if type(flag) is bool else None


def _instant(value):
    if isinstance(value, (float, int)) and not isinstance(value, bool):
        return value
    try:
        stamp = datetime.datetime.fromisoformat(value)
        return stamp.timestamp() if stamp.tzinfo else None
    except (TypeError, ValueError, OverflowError):
        return None


def _title(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split()) if isinstance(text, str) else ""


def lookup(event, selected=None, read=_read):
    unavailable = {"state": "unavailable"}
    try:
        sessions = read("session.list")
        if not isinstance(sessions, list):
            raise ValueError
        exact, near = {}, {}
        start = _instant(event["start"])
        title = _title(event["title"])
        for s in sessions:
            if not isinstance(s, dict) or s.get("kind") != "meeting" or not _id(s.get("id")):
                continue
            stamp = _instant(s.get("started_at"))
            event_id = s.get("calendar_event_id") or s.get("event_id")
            if event.get("id") and event_id:
                if event_id != event["id"]:
                    continue
                group = exact
            elif (start is not None and stamp is not None and abs(start - stamp) <= 900
                  and title and title == _title(s.get("title"))):
                group = near
            else:
                continue
            group[s["id"]] = {k: s.get(k) for k in ("id", "title", "started_at")}
        choices = exact or near
        if not choices or selected is not None and selected not in choices:
            return {"state": "missing"}
        if selected is None and len(choices) > 1:
            return {"state": "choose", "choices": list(choices.values())}
        mid = selected or next(iter(choices))
        unavailable["id"] = mid
        result = {**choices[mid], "state": "missing"}
        note = read("notes.get", mid)
        if note is None:
            return result
        if not isinstance(note, dict) or note.get("meeting_id", mid) != mid:
            raise ValueError
        if note.get("status") in ("failed", "error", "unavailable"):
            return unavailable
        if note.get("processing") or note.get("status") in ("pending", "processing", "queued"):
            return {**result, "state": "pending"}
        text = note.get("text")
        stale = note.get("stale") or note.get("capture_interrupted") or note.get("status") in ("stale", "interrupted")
        if not isinstance(text, str) or not text.strip():
            return {**result, "state": "stale" if stale else "missing"}
        rows = read("items.list", mid)
        if not isinstance(rows, list):
            raise ValueError
        items = []
        for x in rows:
            if not isinstance(x, dict) or x.get("meeting_id") != mid:
                continue
            action = x.get("text") or x.get("action")
            aid = x.get("id")
            if isinstance(action, str) and (_id(aid) or type(aid) is int):
                items.append({"id": aid, "text": action, "source_line": x.get("source_line")})
        return {**result, "state": "stale" if stale else "ready", "text": text, "items": items}
    except (KeyError, OSError, ValueError, subprocess.SubprocessError, RecursionError):
        return unavailable
