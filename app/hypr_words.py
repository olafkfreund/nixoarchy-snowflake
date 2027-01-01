"""Key questions, workspaces and windows, asked of Hyprland itself (#318). The sentences are patterns in quick.handle()."""
import json
import os
import re

SMALL = set("a an the my this that it is are i do does can to for of in on with press use hit does which what key keys shortcut shortcuts go goes switch switches take takes".split())
MODS = ((64, "Super"), (4, "Ctrl"), (8, "Alt"), (1, "Shift"))
NIXI = "Nixi"


def _words(text):
    text = re.sub(r"\bfull[ -]screen", "fullscreen", text.lower().replace("'s", ""))
    return {re.sub(r"(?<=\w{3})(?:ing|es|s|e)$", "", w) for w in re.findall(r"[a-z0-9]+", text) if w not in SMALL}


def _ask(run, what):
    if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return []
    ok, out = run(["hyprctl", what, "-j"])
    try:
        got = json.loads(out) if ok else []
    except ValueError:
        return []
    return [x for x in got if isinstance(x, dict)] if isinstance(got, list) else []


def _name(bind):
    code, key = bind.get("keycode"), str(bind.get("key") or "")
    if not key and isinstance(code, int) and 10 <= code <= 19:
        key = str((code - 9) % 10)
    elif not key and isinstance(code, int) and code > 0:
        key = f"key code {code}"
    mods = bind.get("modmask") or 0
    if not key or bind.get("mouse") or bind.get("submap") or key.startswith("mouse") or mods & ~77:      # (a modifier without a name here: no half answer)
        return None
    return "+".join([n for bit, n in MODS if mods & bit] + [key if len(key) > 1 and not key.isupper() else key.capitalize()])


def key(run, question):
    """The keys for something, from the live list: key and description only, never what the key runs. None: no answer."""
    want, found = _words(question), {}
    if not want:
        return None
    for b in _ask(run, "binds"):
        about, name = str(b.get("description") or "").strip(), _name(b)
        if name and want <= _words(about) and name not in found.setdefault(about[:80], []):
            found[about[:80]].append(name)
    if not found:
        return None
    least = min(len(_words(d)) for d in found)
    best = [d for d in found if len(_words(d)) == least][:3]
    return {"say": " ".join(f"{' or '.join(found[d][:3])}: {d}." for d in best), "mood": "curious"}


def _do(run, command, said, done=lambda: True):
    ok, out = run(["hyprctl", "dispatch", command])          # (it ends with 0 even when it fails: only "ok" counts)
    return {"say": said, "mood": "happy", "sfx": "ok"} if ok and out == "ok" and done() else {"say": "Hyprland didn't do that.", "mood": "sad"}


def workspace(run, to):
    if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return None
    where = {"next": '"e+1"', "previous": '"e-1"', "last": '"previous"'}.get(to) or str(int(to))
    return _do(run, f"hl.dsp.focus({{ workspace = {where} }})", "There you go.")


def window(run, what, to=None):
    """Move, full screen or float the window used last that isn't Nixi's own. By address: if it has gone, nothing else is touched."""
    if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return None
    wins = [w for w in _ask(run, "clients") if w.get("mapped", True) and NIXI not in (w.get("class"), w.get("initialClass"))
            and isinstance(w.get("focusHistoryID"), int) and w["focusHistoryID"] >= 0 and re.fullmatch(r"0x[0-9a-f]+", str(w.get("address")))]
    if not wins:
        return {"say": "I can't find a window to do that with.", "mood": "curious"}
    args = {"move": f"workspace = {int(to or 0)}, follow = true", "fullscreen": 'action = "set", mode = "fullscreen"', "unfullscreen": 'action = "unset", mode = "fullscreen"',
            "float": 'action = "enable"', "tile": 'action = "disable"'}[what]      # (Hyprland 0.57 takes "set" here as a toggle)
    name = {"unfullscreen": "fullscreen", "tile": "float"}.get(what, what)
    target = min(wins, key=lambda w: w["focusHistoryID"])["address"]

    def done():                                              # (a window that has gone still gets an "ok")
        w = next((w for w in _ask(run, "clients") if w.get("address") == target), None)
        full = bool(w and (w.get("fullscreen") or 0) & 2)      # (3: maximized too, as in Desk.is_full())
        return bool(w) and {"move": (w.get("workspace") or {}).get("id") == int(to or 0), "fullscreen": full, "unfullscreen": not full,
                            "float": w.get("floating") is True, "tile": w.get("floating") is False}[what]
    return _do(run, f'hl.dsp.window.{name}({{ window = "address:{target}", {args} }})', "Done.", done)
