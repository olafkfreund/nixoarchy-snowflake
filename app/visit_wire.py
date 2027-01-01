"""What two Nixis may say to each other (#291): the questions, the looks and the readings, checked the same way at both ends.
Standard library only: the door runs this without the companion."""
import datetime
import re

QUESTIONS = ("load", "ok", "version", "built")
STATES = ("answer", "busy", "no", "away", "slow")
CHARACTERS = ("snowflake", "terminal", "robot", "devil", "einstein", "skull",
              "moth", "deep-sea-diver", "pocket-storm", "porcelain-ghost", "ember", "wax-seal")
VOICES = ("girl", "cute", "guy", "deep", "british", "story", "robot")
SKINS = ("none", "halo", "crown", "sprout", "bow")
COLOURS = {"body": "#1b2a4a", "pupL": "#3e5993", "pupR": "#3e5993", "whiteL": "#ffffff", "whiteR": "#ffffff"}
COMMANDS = {"lock": ("ask", "allow"), "pause": ("ask", "allow"), "restart-nixi": ("ask",), "suspend": ("ask",)}      # (#298) and what may be said of each
COMMAND_STATES = ("asking", "running", "done", "failed", "sleeping", "refused", "expired", "held", "withdrawn", "unknown", "busy", "no", "away", "slow", "foreign")
MAX_ASK, MAX_REPLY = 1024, 4096
_HEX = re.compile(r"#[0-9a-f]{6}")
_UNIT = re.compile(r"[A-Za-z0-9@:._\\-]{1,64}")
_REV = re.compile(r"[0-9a-f]{7,64}(?:-dirty)?")
_ID = re.compile(r"[0-9a-f]{32}")
_DAY = re.compile(r"\d{4}-\d\d-\d\d")


def clean_look(value):
    """A look this end can draw. What it doesn't know becomes the default: a plugin's character never crosses."""
    value = value if isinstance(value, dict) else {}

    def known(key, names, default):
        return value[key] if isinstance(value.get(key), str) and value[key] in names else default
    out = {k: value[k] if isinstance(value.get(k), str) and _HEX.fullmatch(value[k]) else d for k, d in COLOURS.items()}
    return {**out, "character": known("character", CHARACTERS, "snowflake"), "skin": known("skin", SKINS, "none"), "voice": known("voice", VOICES, None)}


def _num(v, top, whole=False):
    if v is None:
        return None
    if type(v) not in ((int,) if whole else (int, float)) or not 0 <= v <= top:      # (NaN fails this too)
        raise ValueError("number")
    return v


def readings(q, status):
    """The few readings question q needs, out of a system_status() (this machine's, or one read from nixi-status)."""
    if q == "built":
        return {}
    if q == "load":
        mem = status.get("mem")
        out = {"cpu_pct": status.get("cpu_pct"), "mem": mem and {k: mem[k] for k in ("total", "available")}}
    elif q == "ok":
        units, disks = status.get("failed_system"), status.get("disks")
        out = {"failed": None if units is None else {"count": len(units), "names": [u for u in units if _UNIT.fullmatch(u)][:3]},
               "disk_pct": max((round(100 * d["used"] / d["total"]) for d in disks or [] if d["total"]), default=None), "uptime_s": status.get("uptime_s")}
    else:
        rev, built = status.get("rev"), status.get("built")
        out = {"rev": rev if rev and _REV.fullmatch(rev) else None, "built": built[:10] if built else None}
    return clean_readings(q, out)


def clean_readings(q, value):
    """The readings, or ValueError: exactly the fields of question q, each a sane value or null."""
    fields = {"built": set(), "load": {"cpu_pct", "mem"}, "ok": {"failed", "disk_pct", "uptime_s"}, "version": {"rev", "built"}}[q]
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("fields")
    if q == "load":
        _num(value["cpu_pct"], 100)
        mem = value["mem"]
        if mem is not None:
            if not isinstance(mem, dict) or set(mem) != {"total", "available"} or not _num(mem["total"], 2 ** 60, True) or _num(mem["available"], mem["total"], True) is None:
                raise ValueError("mem")
    elif q == "ok":
        _num(value["disk_pct"], 100, True)
        _num(value["uptime_s"], 10 ** 9, True)
        failed = value["failed"]
        if failed is not None:
            if not isinstance(failed, dict) or set(failed) != {"count", "names"} or _num(failed["count"], 1000, True) is None:
                raise ValueError("failed")
            names = failed["names"]
            if not isinstance(names, list) or len(names) > min(3, failed["count"]) or not all(isinstance(n, str) and _UNIT.fullmatch(n) for n in names):
                raise ValueError("names")
    elif q == "version":
        for key, form in (("rev", _REV), ("built", _DAY)):
            if value[key] is not None and not (isinstance(value[key], str) and form.fullmatch(value[key])):
                raise ValueError(key)
        if value["built"] is not None:
            datetime.date.fromisoformat(value["built"])         # (2026-02-30 has the form too)
    return value


def clean_ask(value):
    """→ (question, look), or ValueError."""
    if not isinstance(value, dict) or set(value) != {"q", "look"} or not isinstance(value["q"], str) or value["q"] not in QUESTIONS or not isinstance(value["look"], dict):
        raise ValueError("ask")
    return value["q"], clean_look(value["look"])


def clean_reply(q, value):
    """What the other side answered, or ValueError. Only an answer carries anything besides its state."""
    if not isinstance(value, dict) or not isinstance(value.get("state"), str) or value["state"] not in STATES:
        raise ValueError("state")
    if value["state"] != "answer":
        if set(value) != {"state"}:
            raise ValueError("extra")
        return {"state": value["state"]}
    if set(value) != {"state", "look", "readings"} or not isinstance(value["look"], dict):
        raise ValueError("answer")
    return {"state": "answer", "look": clean_look(value["look"]), "readings": clean_readings(q, value["readings"])}


def _id(v):
    if not isinstance(v, str) or not _ID.fullmatch(v):
        raise ValueError("id")
    return v


def clean_command(value):
    """→ (command, id, look), or ValueError (#298)."""
    if not isinstance(value, dict) or set(value) != {"cmd", "id", "look"} or not isinstance(value["cmd"], str) or value["cmd"] not in COMMANDS or not isinstance(value["look"], dict):
        raise ValueError("command")
    return value["cmd"], _id(value["id"]), clean_look(value["look"])


def clean_status(value):
    """→ (id, cancel), or ValueError."""
    if not isinstance(value, dict) or set(value) != {"id", "cancel"} or type(value["cancel"]) is not bool:
        raise ValueError("status")
    return _id(value["id"]), value["cancel"]


def clean_command_reply(value):
    """How a command stands, or ValueError: a state, and the look of who says so."""
    if not isinstance(value, dict) or set(value) - {"look"} != {"state"} or not isinstance(value["state"], str) or value["state"] not in COMMAND_STATES:
        raise ValueError("state")
    if not isinstance(value.get("look", {}), dict):
        raise ValueError("look")
    return {"state": value["state"], **({"look": clean_look(value["look"])} if "look" in value else {})}


WHY = ("fan",)
WHY_STATES = ("asking", "running", "answer", "refused", "expired", "withdrawn", "held", "unavailable", "busy", "no", "unknown")
PROGRAM = re.compile(r"[A-Za-z0-9._+-]{1,15}")


def clean_why(value):
    if not isinstance(value, dict) or set(value) != {"q", "id", "lang", "look"} or value["q"] not in WHY or value["lang"] not in ("en", "nb", "pl") or not isinstance(value["look"], dict):
        raise ValueError("why")
    return value["q"], _id(value["id"]), value["lang"], clean_look(value["look"])


def clean_text(value):
    if not isinstance(value, str):
        raise ValueError("text")
    text = "".join(c for c in value if c.isprintable() or c == "\n").strip()
    if not text or len(text.encode()) > 1024:
        raise ValueError("text")
    return text


def clean_facts(value):
    limits = {"cpu_pct": 100, "mem_pct": 100, "cpu_c": 200, "gpu_c": 200}
    if not isinstance(value, dict) or set(value) - limits.keys() - {"fans", "programs"}:
        raise ValueError("readings")
    for k in value.keys() & limits.keys():
        if _num(value[k], limits[k]) is None:
            raise ValueError(k)
    for k in ("fans", "programs"):
        items = value.get(k, [])
        if not isinstance(items, list) or len(items) > 3:
            raise ValueError(k)
        for item in items:
            if k == "fans":
                if _num(item, 100000, True) is None:
                    raise ValueError(k)
            elif not isinstance(item, dict) or set(item) != {"name", "pct"} or not isinstance(item["name"], str) or not PROGRAM.fullmatch(item["name"]) or _num(item["pct"], 100) is None:
                raise ValueError(k)
    return value


def clean_why_reply(value):
    if not isinstance(value, dict) or value.get("state") not in WHY_STATES:
        raise ValueError("state")
    got = {"state": value["state"]}
    if "look" in value:
        if not isinstance(value["look"], dict):
            raise ValueError("look")
        got["look"] = clean_look(value["look"])
    if value["state"] == "answer":
        if set(value) != {"state", "look", "text", "readings", "age_s"} or _num(value["age_s"], 120, True) is None:
            raise ValueError("answer")
        got.update(text=clean_text(value["text"]), readings=clean_facts(value["readings"]), age_s=value["age_s"])
    elif got.keys() != value.keys():
        raise ValueError("extra")
    return got
