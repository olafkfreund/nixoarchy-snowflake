"""Check the showcase covers everything Nixi has (#238).

    python3 docs/media/coverage.py              # inventory and tour against the source
    python3 docs/media/coverage.py --inventory  # inventory only (before the tour exists)
    python3 docs/media/coverage.py --list       # print every item found in the source
    python3 docs/media/coverage.py --write SHA  # rewrite the inventory from the source at SHA

Items come from the source, not the docs, each with a stable id: characters, moods, face
tags, skins, props, quick-command patterns (id = a hash of the pattern, so a changed phrase
shows up as new), page phrase patterns, phrase lists, plugins, settings keys and keys.
docs/media/promo/inventory.md maps every id to a tour heading; docs/SHOWCASE.md must have
that heading, the ai-mirror section and twelve distinct character pictures."""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INVENTORY = ROOT / "docs/media/promo/inventory.md"
TOUR = ROOT / "docs/SHOWCASE.md"
AI_MIRROR = ("https://github.com/olafkfreund/ai-mirror", "kill switch", "Super+Shift+Esc", "privacy.py")


def _block(src, start):
    i = src.index(start) + len(start) - 1
    depth = 0
    for j in range(i, len(src)):
        depth += {"{": 1, "}": -1}.get(src[j], 0)
        if depth == 0:
            return src[i:j + 1]
    raise ValueError(start)


def _char_keys(page):
    """CHARACTERS entries: the first on the const line, the rest on two-space-indented lines."""
    bodies = [_block(page, "const CHARACTERS={")]
    at = 0
    while (at := page.find("Object.assign(CHARACTERS,{", at) + 1) > 0:   # later characters are added this way
        bodies.append(_block(page[at - 1:], "Object.assign(CHARACTERS,{"))
    return [k for b in bodies for k in re.findall(r"(?:^\{|^  )'?([a-z][a-z-]*)'?:\{", b, re.M)]


def items(root=ROOT):
    page = (root / "app/static/index.html").read_text()
    server = (root / "app/server.py").read_text()
    quick = (root / "app/quick.py").read_text()
    found = {}

    def add(kind, names):
        for n in names:
            found[f"{kind}:{n}"] = True

    add("char", _char_keys(page))
    add("mood", re.findall(r"^\s*([a-z]+)\s*:", _block(page, "const MOODS={"), re.M))
    tags = re.search(r"^FACE_TAGS = \((.*)\)", server, re.M)
    skins = re.search(r"const SKIN_LABELS=\{(.*?)\}", page)
    if not tags or not skins:
        raise SystemExit("FACE_TAGS or SKIN_LABELS not found: update docs/media/coverage.py")
    add("face", re.findall(r'"([a-z]+)"', tags.group(1)))
    add("skin", re.findall(r"([a-z]+):'", skins.group(1)))
    add("prop", sorted(set(re.findall(r"\blook_(beat|coding|fullscreen|meeting|music|night|party|weather)\b", page))))
    body = quick[quick.index("def handle(text"):]
    pats = re.findall(r"""re\.(?:match|fullmatch|search)\(\s*r?(["'])(.+?)\1""", body)
    add("quick", [hashlib.sha1(p.encode()).hexdigest()[:8] for _, p in pats])
    add("page", re.findall(r"^const ([A-Z_]+)\s*=\s*(?:/|CAM_SAY\(|CAM_START\(|new RegExp)", page, re.M))
    add("server", [n for n in ("WAKE_RE", "VOICE_WORDS") if re.search(rf"^{n} = ", server, re.M)])
    add("phrase", json.loads((root / "app/lang/en.json").read_text())["phrases"])
    add("plugin", sorted(p.name for p in (root / "plugins/examples").iterdir() if (p / "plugin.json").exists()))
    add("setting", re.findall(r"^\| `([a-z_0-9]+)`", (root / "docs/GUIDE.md").read_text(), re.M))
    add("key", sorted(set(re.findall(r"e\.key===['\"]([^'\"]+)['\"]", page))))
    return list(found)


def inventory_rows(text):
    rows = {}
    for line in text.splitlines():
        m = re.match(r"^\|\s*`([a-z]+:[^`]+)`\s*\|[^|]*\|\s*([^|]+?)\s*\|", line)
        if m:
            rows[m.group(1)] = m.group(2)
    return rows


def write_inventory(sha):
    """Write docs/media/promo/inventory.md from the source; the tour heading per item is chosen by kind and keywords."""
    R = ROOT; page = (R/"app/static/index.html").read_text().splitlines()
    server = (R/"app/server.py").read_text().splitlines(); quick = (R/"app/quick.py").read_text()
    qlines = quick.splitlines(); guide = (R/"docs/GUIDE.md").read_text().splitlines()
    def find(lines, pat, after=0):
        for i, l in enumerate(lines[after:], after+1):
            if re.search(pat, l): return i
        return 0
    SPEECH = [("workspace|window|shortcut|screen|monitor|come here|over here", "Screens, apps and projects"), ("open|launch", "Screens, apps and projects"),
              ("lock", "Screens, apps and projects"), ("project|switch to|go to", "Screens, apps and projects"),
              ("control|revoke|desktop back|stop the agent", "ai-mirror"),
              ("volume|mute|yourself|your voice|percent|louder|quieter|softer|higher|lower|raise|increase|decrease|\\bby\\b|\\bup\\b|\\bdown\\b", "Volume, music and brightness"),
              (r"by\\s", "Volume, music and brightness"), ("bright|dim", "Volume, music and brightness"), ("pause|play|song|skip|previous|playing", "Volume, music and brightness"),
              ("timer|remind|left|minute", "Timers, reminders and time"), ("time is|date|what day", "Timers, reminders and time"),
              ("next|agenda|calendar", "Your day"), ("mail|email|inbox", "Your day"), ("session", "Agents and sessions"), ("nixi|continue|carry on|keep going|hey", "Agents and sessions"),
              ("phone|text|sms|call|dial|ring|when|once|after|soon", "Phone and calls"), ("whatsapp", "WhatsApp")]
    def head_for_quick(p):
        for k, h in SPEECH:
            if re.search(k, p): return h
        return "Other quick commands"
    PAGE = {"LOOK_RE": "Camera and screen look", "PEEK_RE": "Camera and screen look", "SCREEN_RE": "Camera and screen look", "WHOLE_RE": "Camera and screen look",
            "LIVE_ON": "Camera and screen look", "LIVE_OFF": "Camera and screen look", "CLIP_RE": "Camera and screen look", "CONSENT_VOICE_YES": "Privacy and consent", "VOICE_NO": "Agents and terminals",
            "MEM_ADD": "Memory", "APP_ADD": "Memory", "MEM_DEL": "Memory", "CTX_TIDY": "Memory", "MEM_SHOW": "Memory", "PROJ_ADD": "Screens, apps and projects", "NICE": "Little things",
            "STOP_ONLY": "Stopping and steering", "LOOK_CAM": "Camera and screen look", "LOOK_CAM_START": "Camera and screen look", "LOOK_THIS": "Camera and screen look", "CAMLIVE_ON": "Camera and screen look", "CAMLIVE_OFF": "Camera and screen look", "FACE_TAG": "Moods and face tags"}
    rows = []
    body0 = quick.index("def handle(text")
    pats = [(m.start() + body0, m.group(2)) for m in re.finditer(r"""re\.(?:match|fullmatch|search)\(\s*r?(["'])(.+?)\1""", quick[body0:])]
    for it in items():
        kind, name = it.split(":", 1)
        if kind == "char": ln = find(page, rf"^\s*'?{re.escape(name)}'?:\{{|CHARACTERS=\{{{name}:"); f, h, w = "index.html", "Characters", name
        elif kind == "mood": ln = find(page, rf"^\s*{name}\s*:", find(page, r"^const MOODS=\{")); f, h, w = "index.html", "Moods and face tags", "mood"
        elif kind == "face": ln = find(server, r"^FACE_TAGS"); f, h, w = "server.py", "Moods and face tags", "tag the model can emit"
        elif kind == "skin": ln = find(page, r"^const SKIN_LABELS"); f, h, w = "index.html", "Skins and props", "skin"
        elif kind == "prop": ln = find(page, rf"look_{name}\b"); f, h, w = "index.html", "Skins and props", f"look_{name}"
        elif kind == "quick":
            pos, p = next((a, p) for a, p in pats if hashlib.sha1(p.encode()).hexdigest()[:8] == name)
            ln = quick[:pos].count("\n") + 1; ctx = qlines[ln - 1].strip()
            p = p if len(p) > 3 else ctx; f, h, w = "quick.py", head_for_quick(p.lower()), "`" + p[:70].replace("|", "¦") + ("…" if len(p) > 70 else "") + "`"
        elif kind == "page": ln = find(page, rf"^const {name}\s*="); f, h, w = "index.html", PAGE.get(name, "Other phrases"), name
        elif kind == "server": ln = find(server, rf"^{name} = "); f, h, w = "server.py", "Wake word" if name == "WAKE_RE" else "Stopping and steering", name
        elif kind == "phrase": f, h = "lang/en.json", ("WhatsApp" if name.startswith("wa_") else "Other machines" if name.startswith("visit_") else "Phone and calls"); ln = 0; w = ", ".join(list(json.loads((R/"app/lang/en.json").read_text())["phrases"][name])[:3])
        elif kind == "plugin": f, ln, h = f"plugins/examples/{name}/plugin.json", 0, "Plugins"; w = json.loads((R / f).read_text()).get("description", "")[:80]
        elif kind == "setting": ln = find(guide, rf"^\| `{name}`"); f, h, w = "GUIDE.md", "Settings", name
        elif kind == "key": ln = find(page, rf"e\.key===['\"]{re.escape(name)}['\"]"); f, h, w = "index.html", "Keys", repr(name)
        loc = f"{f}:{ln}" if ln else f
        rows.append(f"| `{it}` | {loc} | {h} | {w} |")
    out = [f"<!-- main {sha} -->", "", "# Showcase inventory", "",
           f"Every item `docs/media/coverage.py` finds in the source of main at `{sha}`, and the tour heading that covers it.",
           "Regenerate after a source change; `coverage.py` fails when the two disagree.", "",
           "| Item | Where | Tour heading | What |", "|---|---|---|---|"] + rows
    INVENTORY.parent.mkdir(parents=True, exist_ok=True)
    INVENTORY.write_text("\n".join(out) + "\n")
    return len(rows)


def without_example(root, tour):
    """Phrases the code knows and the tour shows no example of: a heading alone is not enough (#290)."""
    tour = tour.replace("\u2019", "'")
    said = [q.strip(" ?.!,").lower() for q in re.findall(r'"([^"\n]+)"', tour)]
    phrases = json.loads((root / "app/lang/en.json").read_text())["phrases"]
    missing = [f"phrase:{k}" for k, v in phrases.items()
               if not any(re.search(re.sub(r"\\\{\w+\\\}", r"[\\w' -]+", re.escape(p.lower())), tour.lower()) for p in v)]
    quick = (root / "app/quick.py").read_text()
    for _, p in re.findall(r"""re\.(?:match|fullmatch|search)\(\s*r?(["'])(.+?)\1""", quick[quick.index("def handle(text"):]):
        try:
            if not any(re.search(p, s) for s in said):
                missing.append(f"quick: {p}")
        except re.error:                                # (a pattern split over several strings)
            pass
    page = (root / "app/static/index.html").read_text()
    for name, lit, cam in re.findall(r"^const ([A-Z_]+)\s*=\s*(?:/(.+?)/[gimu]*(?=[;,])|(?:CAM_SAY|new RegExp\(CAM_START)\('([^']+)')", page, re.M):
        if name != "FACE_TAG" and not any(re.search(lit or f"(?:{cam})", s, re.I) for s in said):   # (a face tag is the model's, not something you say)
            missing.append(f"page:{name}")
    desk = re.findall(r'"([^"]+)": \{"(?:desk|signin)": "(\w+)"\}', quick)
    missing += [f"desk:{does}" for does in sorted({d for _, d in desk}) if not any(p in said for p, d in desk if d == does)]
    return missing


def check(root=ROOT, inventory_only=False):
    problems = []
    inv = (root / "docs/media/promo/inventory.md")
    text = inv.read_text() if inv.exists() else ""
    if not re.match(r"^<!-- main [0-9a-f]{7,40} -->", text):
        problems.append("inventory: first line must name the main commit (<!-- main <sha> -->)")
    rows = inventory_rows(text)
    src = items(root)
    problems += [f"missing from inventory: {i}" for i in src if i not in rows]
    problems += [f"inventory row not in source: {i}" for i in rows if i not in src]
    if not inventory_only:
        tour_path = root / "docs/SHOWCASE.md"
        tour = tour_path.read_text() if tour_path.exists() else ""
        heads = {h.strip() for h in re.findall(r"^#{2,4} (.+)$", tour, re.M)}
        problems += [f"tour has no heading '{h}' (for {i})" for i, h in rows.items() if h not in heads]
        pics = set(re.findall(r"media/(char-[a-z-]+\.png)", tour))
        chars = [i.split(":", 1)[1] for i in src if i.startswith("char:")]
        problems += [f"tour has no picture char-{c}.png" for c in chars if f"char-{c}.png" not in pics]
        problems += [f"picture file missing: {p}" for p in sorted(pics) if not (root / "docs/media" / p).exists()]
        problems += [f"tour has no example of {i}" for i in without_example(root, tour)]
        problems += [f"tour does not name {i}" for i in src if i.startswith(("setting:", "plugin:")) and i.split(":", 1)[1] not in tour]
        problems += [f"tour lacks ai-mirror detail: {w}" for w in AI_MIRROR if w not in tour]
        if "docs/SHOWCASE.md" not in (root / "README.md").read_text():
            problems.append("README does not link docs/SHOWCASE.md")
    return src, problems


def _self_test():
    """A missing inventory entry must fail (plan step 1's negative check)."""
    import shutil
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        for rel in ("app/static/index.html", "app/server.py", "app/quick.py", "app/lang/en.json", "docs/GUIDE.md",
                    "docs/media/promo/inventory.md"):
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, d / rel)
        shutil.copytree(ROOT / "plugins/examples", d / "plugins/examples")
        inv = d / "docs/media/promo/inventory.md"
        lines = inv.read_text().splitlines()
        drop = next(i for i, l in enumerate(lines) if l.startswith("| `char:"))
        inv.write_text("\n".join(lines[:drop] + lines[drop + 1:]) + "\n")
        _, problems = check(d, inventory_only=True)
        assert any(p.startswith("missing from inventory: char:") for p in problems), problems


def main():
    args = sys.argv[1:]
    if "--write" in args:                                  # --write <main sha>
        print(write_inventory(args[args.index("--write") + 1]), "rows")
        return 0
    if "--list" in args:
        print("\n".join(items()))
        return 0
    src, problems = check(inventory_only="--inventory" in args)
    _self_test()
    kinds = {}
    for i in src:
        kinds[i.split(":")[0]] = kinds.get(i.split(":")[0], 0) + 1
    print(" ".join(f"{k}={n}" for k, n in kinds.items()), f"total={len(src)}")
    for p in problems:
        print("FAIL", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
