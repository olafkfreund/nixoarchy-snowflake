"""Instant local commands: things Nixi can do himself in a blink instead of asking Claude.

    handle(text) -> None (not a quick command → goes to Claude) or a dict:
        {"say": "...", "mood": "happy", "cd": "/path" (switch folder), "sfx": "ok"}

Volume / music / brightness / timers & reminders / time & date / lock screen / open an app / switch project.
Anything that doesn't clearly match falls through to Claude, so false positives are kept to a minimum.
"""
import os
import re
import shlex
import shutil
import subprocess
import threading
import time
import hypr_words
import lang
from datetime import datetime, timedelta
from pathlib import Path

# filled in by server.py
notify = None          # notify(title, body)
publish = None         # publish(**event) → page
cfg = None             # the live config dict
save_config = None     # save_config(**kw)
phone_device_name = None  # read-only Flux device-name check for Norwegian "ring"
phone_screen_names = None  # (#246) () -> {serial: name}, the owner's device names

NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
       "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
       "forty-five": 45, "fifty": 50, "sixty": 60, "ninety": 90, "half an": 0.5, "a half": 0.5, "couple": 2, "a couple": 2,
       "a few": 3, "few": 3}


_dry = threading.local()   # set while matches() asks "would this phrase be answered?": nothing may run, start or change


def _spawn(cmd):
    if not getattr(_dry, "on", False):
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def _run(cmd, timeout=4):
    if getattr(_dry, "on", False):
        return True, ""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, (r.stdout or "").strip()
    except (OSError, subprocess.TimeoutExpired):
        return False, ""


def _num(s):
    s = (s or "").strip().lower()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return NUM.get(s)


# ---------------------------------------------------------------- volume
def _volume_pct():
    if shutil.which("wpctl"):
        ok, out = _run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])
        m = re.search(r"([\d.]+)", out)
        if ok and m:
            return round(float(m.group(1)) * 100), "MUTED" in out
    if shutil.which("pactl"):
        ok, out = _run(["pactl", "get-sink-volume", "@DEFAULT_SINK@"])
        m = re.search(r"(\d+)%", out)
        mu = _run(["pactl", "get-sink-mute", "@DEFAULT_SINK@"])[1]
        if ok and m:
            return int(m.group(1)), "yes" in mu
    return None, False


def _volume(op, val=None):
    w, p = shutil.which("wpctl"), shutil.which("pactl")
    if not (w or p):
        return None
    if op == "set":
        val = max(0, min(150, val))
        _run(["wpctl", "set-volume", "-l", "1.5", "@DEFAULT_AUDIO_SINK@", f"{val / 100:.2f}"] if w else
             ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{int(val)}%"])
    elif op in ("up", "down"):
        step = val or 10
        _run(["wpctl", "set-volume", "-l", "1.5", "@DEFAULT_AUDIO_SINK@", f"{step}%{'+' if op == 'up' else '-'}"] if w else
             ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{'+' if op == 'up' else '-'}{step}%"])
    elif op in ("mute", "unmute"):
        _run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1" if op == "mute" else "0"] if w else
             ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "1" if op == "mute" else "0"])
        return {"say": "Muted." if op == "mute" else "Sound's back on.", "mood": "wink", "sfx": "ok"}
    pct, _ = _volume_pct()
    return {"say": f"Volume {pct} percent." if pct is not None else "Done.", "mood": "happy", "sfx": "ok"}


# ---------------------------------------------------------------- media
def _media(op):
    if not shutil.which("playerctl"):
        return {"say": "I need playerctl for that — pacman -S playerctl.", "mood": "confused"}
    if op == "what":
        ok, out = _run(["playerctl", "metadata", "--format", "{{title}} by {{artist}}"])
        return {"say": f"That's {out}." if ok and out.strip(" by") else "Nothing's playing.", "mood": "curious"}
    ok, _ = _run(["playerctl", {"pause": "pause", "play": "play", "toggle": "play-pause", "next": "next",
                                "previous": "previous"}[op]])
    if not ok:
        return {"say": "I can't find anything playing.", "mood": "confused"}
    return {"say": {"pause": "Paused.", "play": "Playing.", "toggle": "Okay.", "next": "Next one.",
                    "previous": "Going back."}[op], "mood": "happy", "sfx": "ok"}


# ---------------------------------------------------------------- brightness
def _bright(op, val=None):
    if not shutil.which("brightnessctl"):
        return {"say": "I need brightnessctl for that — pacman -S brightnessctl.", "mood": "confused"}
    arg = f"{int(val)}%" if op == "set" else f"{int(val or 10)}%{'+' if op == 'up' else '-'}"
    ok, _ = _run(["brightnessctl", "set", arg])
    ok2, cur = _run(["brightnessctl", "-m"])
    m = re.search(r",(\d+)%,", cur)
    return {"say": f"Brightness {m.group(1)} percent." if ok and m else
            ("Done." if ok else "Couldn't change the brightness on this screen."), "mood": "happy" if ok else "confused"}


# ---------------------------------------------------------------- timers & reminders
TIMERS = []          # [{"id", "at", "what", "timer"}]
_tlock = threading.Lock()


def _fire(item):
    with _tlock:
        if item in TIMERS:
            TIMERS.remove(item)
    what = item["what"]
    msg = f"Reminder: {what}" if what else "Time's up!"
    if notify:
        notify("Nixi", msg)
    if publish:
        publish(t="remind", text=msg)


def _schedule(secs, what):
    item = {"id": f"{time.time():.0f}", "at": time.time() + secs, "what": what}
    if getattr(_dry, "on", False):
        return item
    item["timer"] = threading.Timer(secs, _fire, args=(item,))
    item["timer"].daemon = True
    with _tlock:
        TIMERS.append(item)
    item["timer"].start()
    return item


def _dur_words(secs):
    if secs < 60:
        return f"{int(secs)} seconds"
    m = round(secs / 60)
    if m < 60:
        return f"{m} minute{'s' if m != 1 else ''}"
    h, m = divmod(m, 60)
    return f"{h} hour{'s' if h != 1 else ''}" + (f" {m} minutes" if m else "")


UNIT = {"s": 1, "sec": 1, "secs": 1, "second": 1, "seconds": 1, "m": 60, "min": 60, "mins": 60, "minute": 60,
        "minutes": 60, "h": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600}
NUMRE = r"(\d+(?:\.\d+)?|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|forty-five|fifty|sixty|ninety|half an|a couple|couple|a few|few)"
DUR_RE = re.compile(NUMRE + r"(?:\s+of)?\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h)\b(?:\s+and\s+(?:a\s+)?half)?")


def _parse_dur(t):
    total, found = 0.0, False
    for m in DUR_RE.finditer(t):
        n = _num(m.group(1))
        if n is None:
            continue
        found = True
        mult = UNIT.get(m.group(2), 60)
        total += n * mult + (0.5 * mult if "half" in m.group(0)[len(m.group(1)):] else 0)
    return total if found else None


def _parse_clock(t):
    m = re.search(r"\bat\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?", t)
    if not m:
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").replace(".", "")
    if ap == "pm" and h < 12:
        h += 12
    if ap == "am" and h == 12:
        h = 0
    now = datetime.now()
    at = now.replace(hour=h % 24, minute=mi, second=0, microsecond=0)
    if not ap and at <= now and h < 12:             # "at 5" in the afternoon → 5 pm
        at += timedelta(hours=12)
    if at <= now:
        at += timedelta(days=1)
    return (at - now).total_seconds(), at


def _timer(t):
    what = ""
    m = re.search(r"\bto\s+(.+)$", t)
    if m and "remind" in t:
        what = m.group(1).strip(" .")
    clock = _parse_clock(t)
    secs = clock[0] if clock else _parse_dur(t)
    if not secs or secs <= 0:
        return None
    if secs > 3 * 86400:
        return {"say": "That's a bit far off for me — try a calendar for that one.", "mood": "confused"}
    _schedule(secs, what)
    when = f"at {clock[1].strftime('%-I:%M %p').lower()}" if clock else f"in {_dur_words(secs)}"
    return {"say": f"Okay, I'll remind you {when}{' to ' + what if what else ''}." if what or "remind" in t
            else f"Timer set for {_dur_words(secs)}.", "mood": "wink", "sfx": "ok"}


def _timers_left():
    with _tlock:
        items = sorted(TIMERS, key=lambda i: i["at"])
    if not items:
        return {"say": "No timers running.", "mood": "curious"}
    parts = [f"{_dur_words(i['at'] - time.time())}{' — ' + i['what'] if i['what'] else ''}" for i in items[:3]]
    return {"say": "Left: " + "; ".join(parts) + ".", "mood": "curious"}


def _cancel_timers():
    if getattr(_dry, "on", False):
        return {"say": "", "mood": "happy"}
    with _tlock:
        n = len(TIMERS)
        for i in TIMERS:
            i["timer"].cancel()
        TIMERS.clear()
    return {"say": f"Cancelled {n} timer{'s' if n != 1 else ''}." if n else "There weren't any.", "mood": "happy"}


# ---------------------------------------------------------------- apps
def _desktop_files():
    dirs = [Path.home() / ".local/share/applications", Path("/usr/share/applications"),
            Path("/var/lib/flatpak/exports/share/applications"), Path.home() / ".local/share/flatpak/exports/share/applications"]
    for d in dirs:
        if d.is_dir():
            yield from d.glob("*.desktop")


def _find_app(name):
    name = name.lower().strip(" .")
    best = None
    for f in _desktop_files():
        try:
            txt = f.read_text(errors="replace")
        except OSError:
            continue
        if re.search(r"^NoDisplay\s*=\s*true", txt, re.M):
            continue
        nm = re.search(r"^Name\s*=\s*(.+)$", txt, re.M)
        nm = (nm.group(1).strip() if nm else f.stem)
        score = 0
        low = nm.lower()
        if low == name or f.stem.lower() == name:
            score = 3
        elif low.startswith(name) or name in low.split():
            score = 2
        elif name in low or name in f.stem.lower():
            score = 1
        if score and (not best or score > best[0]):
            best = (score, f, nm)
    return best


def _open_app(name):
    hit = _find_app(name)
    if not hit:
        return None                                  # unknown → let Claude figure it out
    _, f, nm = hit
    if shutil.which("gtk-launch"):
        cmd = ["gtk-launch", f.stem]
    else:
        ex = re.search(r"^Exec\s*=\s*(.+)$", f.read_text(errors="replace"), re.M)
        if not ex:
            return None
        cmd = [a for a in shlex.split(ex.group(1)) if not a.startswith("%")]
    _spawn(cmd)
    return {"say": f"Opening {nm}.", "mood": "happy", "sfx": "ok", "opened": True}   # (#208: the page plays its "open" reaction)


def _lock():
    for cmd in (["loginctl", "lock-session"], ["hyprlock"], ["swaylock", "-f"], ["xdg-screensaver", "lock"]):
        if shutil.which(cmd[0]):
            _spawn(cmd)
            return {"say": "Locking up. See you soon!", "mood": "wink"}
    return {"say": "I don't know how to lock this screen.", "mood": "confused"}


# ---------------------------------------------------------------- projects
def projects():
    return dict(cfg.get("projects") or {})


def add_project(name, path):
    name = " ".join(re.sub(r"\b(my|the|project|folder|repo)\b", " ", name.lower()).split())
    p = os.path.abspath(os.path.expanduser(path.strip().rstrip(".,!")))
    if not name or not os.path.isdir(p):
        return None
    pr = projects()
    pr[name] = p
    save_config(projects=pr)
    return name, p


def _find_project(name):
    name = " ".join(re.sub(r"\b(my|the|project|folder|repo|directory)\b", " ", name.lower()).split())
    if not name:
        return None
    pr = projects()
    if name in pr:
        return name, pr[name]
    for k, v in pr.items():
        if name in k or k in name or os.path.basename(v).lower() == name.replace(" ", "-"):
            return k, v
    return None


# ---------------------------------------------------------------- the matcher
NIXI = r"(?:nixi's|nixi|nixie|nixy|nixey|nixee|nicksy|nicksie|niksi)"   # how speech-to-text spells him (as WAKE_RE)


def matches(text):
    """True if handle() would answer this phrase. Side-effect free: nothing is run, started, scheduled or cancelled."""
    _dry.on = True
    try:
        return handle(text) is not None
    finally:
        _dry.on = False


def _phone_phrase(t, key):
    """-> the {name} a phrase of the language's `key` list names ("" if it has none), or None if t is none of them."""
    for code in dict.fromkeys((lang.active, "en")):
        for ph in lang.load(code).get("phrases", {}).get(key, []):
            m = re.fullmatch(re.escape(ph).replace(r"\{name\}", r"(?P<name>[\w .'-]{1,30})"), t)
            if m:
                name = (m.groupdict().get("name") or "").strip()
                return "" if name in lang.load(code).get("phrases", {}).get("phone_generic", []) else name
    return None


_SCREEN_KEYS = (
    ("phone_open", {"do": "screen_open"}),
    ("phone_screen", {"do": "screen_read"}),
    ("phone_home", {"do": "screen_key", "key": "home"}),
    ("phone_back", {"do": "screen_key", "key": "back"}),
    ("phone_scroll_down", {"do": "screen_scroll", "direction": "down"}),
    ("phone_scroll_up", {"do": "screen_scroll", "direction": "up"}),
    ("phone_locked", {"do": "screen_locked"}),
    ("phone_front", {"do": "screen_front"}),
)


def _screen_phrase(t, phrase):
    """A screen template with {app} / {device} slots -> its slot values, or None. Phrases without a slot are matched exactly."""
    if "{" not in phrase:
        return None
    pat = re.escape(phrase).replace(r"\{app\}", r"(?P<app>.+)").replace(r"\{device\}", r"(?P<device>[\w .'-]{1,30})")
    m = re.fullmatch(pat, t)
    return {k: v.strip() for k, v in m.groupdict().items()} if m else None


def _device_groups():
    """{group: every word of it in en, nb and pl}: device words are spoken across languages."""
    out = {}
    for code in ("en", "nb", "pl"):
        for group, words in lang.load(code).get("phrases", {}).get("phone_device_generic", {}).items():
            out.setdefault(group, set()).update(w.casefold() for w in words)
    return out


def device_word_group(word):
    """The meaning group (phone | tablet | device) of a spoken device word in any language's phone_device_generic, else None."""
    w = (word or "").casefold()
    return next((group for group, words in _device_groups().items() if w in words), None)


_DEVICE_ENDINGS = ("'s", "s", "en", "et", "a", "ens", "ets", "u", "em", "ie", "y", "owi")   # en, nb, pl (#246)


def device_words(text, spoken=False):
    """Casefolded words; a spoken device also loses a leading my / the / min / mitt / mój."""
    words = (text or "").casefold().split()
    return words[1:] if spoken and words[:1] in (["my"], ["the"], ["min"], ["mitt"], ["mój"]) else words


def device_word_match(w, m):
    """A spoken word w is the word m, or m (3+ letters, no digit) with one fixed ending: "pixelen" is "pixel", "pixelated" is not."""
    return w == m or (sum(c.isalpha() for c in m) >= 3 and not any(c.isdigit() for c in m) and w.startswith(m)
                      and w[len(m):] in _DEVICE_ENDINGS)


def device_name_hits(d, names):
    """The owner names a spoken device means -> [(serial, name)]: exact, else by endings, else by device-word group."""
    dw = device_words(d, spoken=True)
    named = [(serial, name, device_words(name)) for serial, name in (names or {}).items()]
    if not dw:
        return []
    hits = [(s, n) for s, n, nw in named if nw == dw]
    if not hits:
        hits = [(s, n) for s, n, nw in named if len(nw) == len(dw) and all(map(device_word_match, dw, nw))]
    group = device_word_group(dw[0]) if not hits and len(dw) == 1 else None
    if group:
        hits = [(s, n) for s, n, nw in named if len(nw) == 1 and nw[0] in _device_groups()[group]]
    return hits


def _device_claimed(d):
    """Dry run: a device template is ours only for a device word or an owner name (models can't be known here)."""
    dw = device_words(d, spoken=True)
    return bool(dw) and (len(dw) == 1 and device_word_group(dw[0]) is not None
                         or bool(device_name_hits(d, phone_screen_names() if phone_screen_names else {})))


def _phone(t, device_templates=True):
    """Match device and phone screen commands. The server does the work."""
    if t in lang.load(lang.active).get("phrases", {}).get("phone_notes", []) or t in lang.load("en").get("phrases", {}).get("phone_notes", []):
        return {"phone": {"do": "notes"}}
    if t in lang.load(lang.active).get("phrases", {}).get("phone_read", []) or t in lang.load("en").get("phrases", {}).get("phone_read", []):
        return {"phone": {"do": "read", **({"sms": True} if re.search(r"\bsms", t) else {})}}
    for key, do in (("phone_find", "ring"), ("phone_send", "clip"), ("phone_send_shot", "shot"), ("phone_status", "status")):
        name = _phone_phrase(t, key)
        if name is not None:
            if key == "phone_find" and lang.active == "nb" and t.startswith("ring ") and t != "ring my phone" and name and not (
                    phone_device_name and phone_device_name(name)):
                continue
            generic = bool(re.search(r"\b(?:my phone|telefonen min|mobilen min|mój telefon)\b", t))
            return {"phone": {"do": do, "name": name or None, **({"generic": True} if generic else {})}}
    for code in dict.fromkeys((lang.active, "en")):
        phrases = lang.load(code).get("phrases", {})
        for key, action in _SCREEN_KEYS:                     # exact #242 phrases first: they carry no device
            if t in phrases.get(key, []) and "{" not in t:   # (a typed template is no exact phrase)
                return {"phone": dict(action)}
        if not device_templates:                             # (#246: the server's second pass after an unknown device)
            continue
        for key, action in _SCREEN_KEYS:
            for phrase in phrases.get(key, []):
                slots = _screen_phrase(t, phrase)
                if slots is not None and (not getattr(_dry, "on", False) or "device" not in slots
                                          or _device_claimed(slots["device"])):
                    return {"phone": {**action, **slots}}
    return None


def _phone_call(t):
    for code in dict.fromkeys((lang.active, "en")):
        phrases = lang.load(code).get("phrases", {})
        for verb in sorted(phrases.get("phone_call", []), key=len, reverse=True):
            m = re.fullmatch(re.escape(verb) + r"\s+(.+)", t)
            if not m:
                continue
            target = m[1].strip()
            number = re.fullmatch(r"(?:tel:)?[\d+*#(),;.pw\s\-\u2010-\u2015]+", target) and (sum(c.isdigit() for c in target) >= 3 or
                                                                                               any(c in target for c in "*#"))
            name = re.fullmatch(r"[^\W\d_]+(?:['-]?[^\W\d_]+)*(?:\s+[^\W\d_]+(?:['-]?[^\W\d_]+)*){0,3}", target)
            stop = set(phrases.get("phone_call_stop", [])) | set(lang.load("en").get("phrases", {}).get("phone_call_stop", []))
            if (number or name) and target.split()[0] not in stop:
                return {"phone": {"do": "call", "target": target}}
    return None


def _whatsapp_reply(phone_text):
    cleaned = phone_text.replace("’", "'").strip()
    no_punct = cleaned.rstrip(" .!?")
    for code in dict.fromkeys((lang.active, "en")):
        for phrase in lang.load(code).get("phrases", {}).get("wa_reply", []):
            if "{text}" in phrase:
                pat = re.escape(phrase).replace(r"\{name\}", r"(?P<name>[\w .'-]{1,60}?)").replace(r"\{text\}", r"(?P<text>.+)")
                m = re.fullmatch(pat, cleaned, re.I | re.S)
                if m and m["name"].strip() and m["text"].strip():
                    name = m["name"].strip()
                    if code == "pl" and name.lower().endswith("nnie"):
                        name = name[:-2] + "a"
                    elif code == "pl" and name.lower().endswith("nny"):
                        name = name[:-1] + "a"
                    return {"whatsapp": {"do": "reply", "name": name, "text": m["text"].strip()}}
            else:
                pat = re.escape(phrase).replace(r"\{name\}", r"(?P<name>[\w .'-]{1,60})")
                m = re.fullmatch(pat, no_punct, re.I)
                if m and m["name"].strip():
                    return {"whatsapp": {"do": "reply", "name": m["name"].strip(), "text": ""}}
    return None


def _whatsapp(t):
    for code in dict.fromkeys((lang.active, "en")):
        phrases = lang.load(code).get("phrases", {})
        if t in phrases.get("wa_read", []):
            return {"whatsapp": {"do": "read"}}
    for key, do in (("wa_summary", "summary"), ("wa_file", "file"), ("wa_open", "open")):
        for code in dict.fromkeys((lang.active, "en")):
            for ph in lang.load(code).get("phrases", {}).get(key, []):
                m = re.fullmatch(re.escape(ph).replace(r"\{name\}", r"(?P<name>[\w .'-]{1,60})"), t)
                if m:
                    name = (m.groupdict().get("name") or "").strip()
                    if do == "open" and name in ("chats", "messages", "meldinger", "chatter", "samtaler", "wiadomości", "czaty", "rozmowy"):
                        return {"whatsapp": {"do": "read"}}
                    if name:
                        return {"whatsapp": {"do": do, "name": name}}
    return None


def _norm(text):
    t = " ".join((text or "").lower().replace("’", "'").split()).strip(" .!?")
    t = re.sub(r"^((?:hey|hi|okay|ok|yo|oi|hei|hallo|hej|cześć) nixi|nixi)[,\s]+", "", t)
    t = re.sub(r"^(please|can you|could you|would you|will you)\s+", "", t)
    return re.sub(r"\s+please$", "", t)


# the agent desktop and the sign-in hand-back (#195): exact whole phrases; the server drops each when it doesn't apply
DESK_PHRASES = {"show me what you're doing": {"desk": "show"}, "show me the agent desktop": {"desk": "show"},
                "hide it": {"desk": "hide"}, "hide the agent desktop": {"desk": "hide"},
                "i'm done": {"signin": "done"}, "im done": {"signin": "done"}, "i am done": {"signin": "done"}}


def desk_phrase(text):
    """The DESK_PHRASES result for `text`, or None (the server keeps its quick memory from standing in for these)."""
    r = DESK_PHRASES.get(_norm(text))
    return dict(r) if r else None


visit_names = list          # the machines that can be asked, set by the server (none: these phrases are ordinary speech)
command_names = list        # ... and those that this one has a key for commands to (#298)
why_names = list            # fan questions use the visit key, and need a door


def visit_phrase(text):
    """A question or a command for another machine's Nixi → {"machine", "q", "cmd" or "why"}, or None. The whole sentence, and a machine
    that is set up for it. Only /api/quick acts on it: the owner's own words in the window."""
    asks, does, explains = ({re.sub(r"[\s-]", "", n.lower()): n for n in f()} for f in (visit_names, command_names, why_names))
    if not asks and not does and not explains:
        return None
    t = " ".join(_norm(text).replace(",", " ").split())
    for code in dict.fromkeys((lang.active, "en")):
        phrases = lang.load(code).get("phrases", {})
        if asks and t in phrases.get("visit_free", []):
            return {"q": "free"}
        for kind, q, names in ([("q", q, asks) for q in ("load", "ok", "version", "built", "back", "stop")]
                               + [("cmd", c, does) for c in ("lock", "pause", "restart-nixi", "suspend")] + [("why", "fan", explains)]):
            for phrase in phrases.get(("visit_why_" if kind == "why" else "visit_") + q, []):
                m = re.fullmatch(re.escape(phrase).replace(r"\{machine\}", r"(?P<name>[\w .-]{1,40})"), t)
                name = m and names.get(re.sub(r"[\s-]", "", m["name"]))
                if name:
                    return {"machine": name, kind: q}
    return None


def handle(text, device_templates=True):
    t = _norm(text)
    # a send keeps its case and its punctuation (it is typed into another session) and may be longer than other phrases (#95)
    m = re.match(r"^\s*(?:(?:hey )?nixi,?\s+)?tell (?:the |my )?(.+?) session[:,]\s*(.+)$", (text or "").strip()[:600], re.I)
    if m and len(m.group(2)) <= 500:
        return {"session_send": [m.group(1).strip().lower(), m.group(2).strip()]}
    # hand the conversation to nixi's card (S20): with or without a new request, which keeps its case
    m = re.match(r"^\W*(?:(?:hey|hi|ok|okay)\W+)?(?:" + NIXI + r"\W+)?(?:open|go to|switch to) " + NIXI
                 + r"(?: and| &)? ask(?: (?:him|it)\b)?[,:]?\s+(.+)$", (text or "").strip()[:2100], re.I)
    if m and m.group(1).strip(" ,.:!?").lower() not in ("him", "it"):
        return {"nixi_ask": m.group(1).strip()}
    if re.fullmatch(r"(?:continue|carry on|keep going)(?: with)?(?: this| that| it)? in " + NIXI
                    + r"|(?:open|hand|send|move|take)(?: this| that| it)?(?: over)?(?: to| in| into) " + NIXI,
                    re.sub(r"^\W*(?:(?:hey|hi|ok|okay)\W+)?" + NIXI + r"\W+", "", t)):
        return {"nixi_ask": None}
    phone_text = re.sub(r"^\s*(?:(?:hey|hi|okay|ok|yo|oi|hei|hallo|hej|cześć)\s+)?" + NIXI + r"[,\s]+", "", (text or "").strip(), flags=re.I)
    phone_text = re.sub(r"^(?:please|can you|could you|would you|will you)\s+", "", phone_text, flags=re.I)
    r = _whatsapp_reply(phone_text)
    if r:
        return r
    for key, do in (("phone_when_done", "when_done"), ("phone_note", "note"), ("phone_notify_reply", "notify_reply")):
        for code in dict.fromkeys((lang.active, "en")):
            for phrase in lang.load(code).get("phrases", {}).get(key, []):
                pat = re.escape(phrase).replace(r"\{name\}", r"(?P<name>[\w .'-]{1,60})").replace(r"\{text\}", r"(?P<text>.+)")
                m = re.fullmatch(pat, phone_text.replace("’", "'").rstrip(" .!?") if do == "when_done" else phone_text, re.I | re.S)
                if not m:
                    continue
                text, name = (m.groupdict().get("text") or "").strip(), (m.groupdict().get("name") or "").strip()
                if do == "note" and ":" not in phrase and re.match(r"(?:when|once|after|as soon as|når|etter|gdy|kiedy|po)\b", text, re.I):   # (only the ambiguous "tell my phone …" form: an explicit "note: …" keeps its words)
                    do = "when_done"
                if do == "when_done":
                    return {"phone": {"do": do, "name": None}}
                if text and (do != "note" or len(text) <= 200):
                    return {"phone": {"do": do, "text": text, **({"name": name} if name else {})}}
    for code in dict.fromkeys((lang.active, "en")):
        for phrase in lang.load(code).get("phrases", {}).get("phone_reply", []):
            name_pat = r"(?P<name>[\w .'-]{1,60})" if "," in phrase else r"(?P<name>[\w'-]{1,60})"
            pat = re.escape(phrase).replace(r"\{name\}", name_pat).replace(r"\{text\}", r"(?P<text>.+)")
            m = re.fullmatch(pat, phone_text, re.I | re.S)
            if m and m["text"].strip():
                sms = bool(re.search(r"\b(?:sms|text message|melding|wiadomość)\b", phone_text[:m.start("text")], re.I))
                return {"phone": {"do": "reply", "name": m["name"].strip(), "text": m["text"].strip(),
                                  **({"sms": True} if sms else {})}}
    if not t or len(t) > 120:
        return None

    if t in ("what's next", "whats next", "what is next"):      # answered from the day desk's cache (#144)
        return {"whats_next": True}

    if t in ("read my mail", "any new email", "check my email"):   # the mail board, made by the server (#210)
        return {"mail": True}

    r = _whatsapp(t)
    if r:
        return r

    r = _phone(t, device_templates)
    if r:
        return r

    r = visit_phrase(text)
    if r:
        return {"visit": r}

    if t in ("take control back", "stop the agent", "revoke control", "give me my desktop back"):
        return {"mirror": "off"}
    if t in DESK_PHRASES:                   # (before "show me the X session")
        return dict(DESK_PHRASES[t])

    # keys, workspaces and windows, asked of Hyprland (#318): before projects and the volume, which these sentences also touch
    dry = getattr(_dry, "on", False)
    m = re.match(r"^(?:which|what)(?:'s| is| are)?(?: the)? (?:keys?|shortcuts?|key ?binds?|key ?bindings?)(?: for| to| that)? (.+)$", t)
    if m:
        return {} if dry else hypr_words.key(_run, m[1])      # (no answer: the agent's, and never the mute it asks about)
    m = re.match(r"^(?:go|switch|jump|move|take me)(?: over)? to workspace (?:number )?([1-9]|10|one|two|three|four|five|six|seven|eight|nine|ten)$", t)
    if m:
        return {} if dry else hypr_words.workspace(_run, _num(m[1]))
    m = re.match(r"^(?:(?:go|switch|jump|move) to )?(?:the )?(next|previous|last) workspace$", t)
    if m:
        return {} if dry else hypr_words.workspace(_run, m[1])
    m = re.match(r"^(?:move|send|put) (?:this|the|my) window (?:to|on) workspace (?:number )?([1-9]|10|one|two|three|four|five|six|seven|eight|nine|ten)$", t)
    if m:
        return {} if dry else hypr_words.window(_run, "move", _num(m[1]))
    m = re.match(r"^(?:make (?:this|the|my) window full ?screen|(leave|exit) full ?screen)$", t)
    if m:
        return {} if dry else hypr_words.window(_run, "unfullscreen" if m[1] else "fullscreen")
    m = re.match(r"^(float|tile) (?:this|the|my) window$", t)
    if m:
        return {} if dry else hypr_words.window(_run, m[1])

    # running agent sessions (#95): the server resolves the name and talks to herdr
    m = re.match(r"^(?:how is|how's|hows) (?:the |my )?(.+?) session (?:doing|going)$", t)
    if m:
        return {"session_status": m.group(1)}
    m = re.match(r"^(?:the )?status of (?:the |my )?(.+?)( session)?$", t)
    if m:                       # without the word "session" it may be about anything: the server falls through if nothing matches
        return {"session_status": m.group(1), "loose": not m.group(2)}
    m = re.match(r"^(?:show|open) me (?:the |my )?(.+?) session$", t)
    if m:
        return {"session_show": m.group(1)}
    # switch project / folder
    m = re.match(r"^(?:switch to|go to|jump to|work on|open|cd to|change to)\s+(?:my\s+|the\s+)?(.+?)(?:\s+(?:project|folder|repo|directory))?$", t)
    if m:
        hit = _find_project(m.group(1))
        if hit:
            return {"say": f"Switched to {hit[0]}.", "mood": "happy", "cd": hit[1], "sfx": "ok"}

    # volume
    if re.search(r"\b(volume|sound|audio)\b|\b(louder|quieter|softer)\b|\b(mute|unmute)\b", t) and not re.search(r"\b(yourself|your voice|you)\b", t):
        if re.search(r"\bunmute\b", t):
            return _volume("unmute")
        if re.search(r"\bmute\b", t):
            return _volume("mute")
        m = re.search(r"(?:to|at)\s+(\d{1,3})\s*(?:%|percent)?", t)
        if m:
            return _volume("set", int(m.group(1)))
        by = re.search(r"\bby\s+(\d{1,2})", t)
        if re.search(r"\b(up|louder|higher|raise|increase|more)\b", t):
            return _volume("up", int(by.group(1)) if by else None)
        if re.search(r"\b(down|quieter|softer|lower|decrease|less)\b", t):
            return _volume("down", int(by.group(1)) if by else None)
        if re.search(r"\bwhat'?s the volume|\bhow loud\b", t):
            return _volume("get")

    # music
    if re.fullmatch(r"(pause|stop)( the)?( music| song| video| playback)?( for a (sec|second|bit))?", t):
        return _media("pause")
    if re.fullmatch(r"(play|resume|unpause|continue)( the)?( music| song| playback)?", t):
        return _media("play")
    if re.fullmatch(r"(next|skip)( (song|track|one|this))?|play the next (song|track|one)|skip (this|the) (song|track)", t):
        return _media("next")
    if re.fullmatch(r"(previous|last|go back)( (song|track|one))?|play the (previous|last) (song|track|one)", t):
        return _media("previous")
    if re.search(r"what('s| is) (this song|playing|the song)", t):
        return _media("what")

    # brightness
    if re.search(r"\bbright(ness|er)?\b|\bdimmer\b|\bdim (the )?screen\b", t):
        m = re.search(r"(?:to|at)\s+(\d{1,3})\s*(?:%|percent)?", t)
        if m:
            return _bright("set", int(m.group(1)))
        if re.search(r"\b(up|brighter|raise|increase|more)\b", t):
            return _bright("up")
        if re.search(r"\b(down|dimmer|dim|lower|decrease|less)\b", t):
            return _bright("down")

    # timers & reminders
    if re.search(r"\b(cancel|stop|clear)\b.*\btimers?\b|\b(cancel|clear)\b.*\breminders?\b", t):
        return _cancel_timers()
    if re.search(r"\bhow (long|much time)\b.*\b(left|timer)\b|\bany timers\b", t):
        return _timers_left()
    if re.search(r"\b(timer|remind me|alarm)\b", t) or re.match(r"^" + NUMRE + r"\s+(minute|min|second|hour)s?\s+timer$", t):
        r = _timer(t)
        if r:
            return r

    r = _phone_call(t)
    if r:
        return r

    # time & date
    if re.fullmatch(r"(what'?s the |what is the )?time( is it)?( now)?|what time is it( now)?", t):
        return {"say": f"It's {datetime.now().strftime('%-I:%M %p').lower()}.", "mood": "curious"}
    if re.fullmatch(r"(what'?s|what is) (the )?(date|day)( today)?( is it)?|what day is (it|today)|what'?s today", t):
        return {"say": f"It's {datetime.now().strftime('%A, %B %-d')}.", "mood": "curious"}

    # screens: "move to the other screen", "next screen", "left screen", "come here" → the window moves (the page relays it)
    if re.fullmatch(r"come (here|over here)|(move|go|jump) (to )?(my |the )?(focused|current|active) (screen|monitor|display)", t):
        return {"say": "Here I am.", "mood": "happy", "monitor": "focused", "sfx": "ok"}
    m = re.fullmatch(r"(?:move|go|jump|switch)(?: over)?(?: to)?(?: the| my)? (other|next|previous|left|right|last) (?:screen|monitor|display)"
                     r"|(next|previous|other|left|right) (?:screen|monitor|display)", t)
    if m:
        w = m.group(1) or m.group(2)
        return {"say": "Over I go.", "mood": "happy", "sfx": "ok",
                "monitor": "prev" if w in ("previous", "last", "left") else "next"}   # (left/right: the screens are ordered left to right)

    # lock
    if re.fullmatch(r"lock (my |the )?(screen|computer|pc|laptop|desktop|session)( now)?", t):
        return _lock()

    # open an app (only when it's clearly "open <app name>")
    m = re.fullmatch(r"(?:open|launch|start|run)\s+(?:up\s+)?(?:the\s+)?([a-z0-9 .+-]{2,30}?)(?:\s+app)?", t)
    if m and not re.search(r"\b(file|folder|project|repo|this|that|it|my)\b", m.group(1)):
        return _open_app(m.group(1))
    return None
