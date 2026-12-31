"""Keep Nixi's look in one place (#301). Standard library only, no browser.

    python3 app/static/style/check.py            what breaks the style; exit 1 if anything does
    python3 app/static/style/check.py --update   write the new, lower counts to baseline.json

- A colour, shadow, corner, text size or curve has its value in nixi.css, under :root, and nowhere else.
- The old raw values in index.html are counted per surface. They may only become fewer. The comparison is with the page on
  origin/main, value by value, so neither a swap nor a higher number in baseline.json gets a new one in.
- An exception is an entry in baseline.json with a reason; "n" is how many of that value the surface may have in all.
- Every surface has a row in surfaces.md with a verdict and a reason.
Pictures drawn as SVG and colours set from JavaScript are not read: characters and props are art."""
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PAGE = "app/static/index.html"
KINDS = ("colour", "shadow", "corner", "size", "curve")
VERDICTS = ("Fits", "Change", "Own look")
COLOUR = re.compile(r"#[0-9a-f]{3,8}\b|\b(?:rgb|hsl)a?\([^()]*\)", re.I)
LENGTH = re.compile(r"(?<![\w.-])\d*\.?\d+(?:px|r?em|pt)\b")
FAMILY = re.compile(r"\s/|/")


def split(value):
    """The parts of a value between commas, but not those inside brackets."""
    out, depth, part = [], 0, ""
    for c in value:
        depth += (c == "(") - (c == ")")
        if c == "," and not depth:
            out.append(part)
            part = ""
        else:
            part += c
    return [p.strip() for p in [*out, part]]


def raw(prop, value):
    """(kind, value) for every raw value in one declaration."""
    v = re.sub(r"url\([^)]*\)|\"[^\"]*\"|'[^']*'", "", value.replace("!important", "")).strip()
    for c in COLOUR.findall(v):
        yield "colour", c.lower()
    if prop in ("box-shadow", "text-shadow"):
        for p in split(v):                                   # a name, nothing, or a plain ring in a named colour is fine
            if not re.fullmatch(r"none|inherit|var\(.*\)|(inset )?0 0 0 [\d.]+(px)? var\(--[\w-]+\)", p):
                yield "shadow", p
    if re.fullmatch(r"border(-\w+)*-radius", prop):
        for p in LENGTH.findall(re.sub(r"calc\([^;]*var\([^;]*\)|999px", "", v)):
            yield "corner", p
    if prop == "font-size":
        for p in LENGTH.findall(v):
            yield "size", p
    if prop == "font" and (m := LENGTH.search(FAMILY.split(v)[0])):
        yield "size", m[0]
    for c in re.findall(r"cubic-bezier\([^)]*\)", v):
        yield "curve", c.replace(" ", "")


def owner(selector):
    """The surface a rule belongs to: `body.bar #stg.visit .vt` -> `#stg.visit`, `.vt b` -> `.vt`."""
    parts = [p for p in re.split(r"[\s>+~]+", selector.split(",")[0].strip()) if not re.match(r"(body|html)\b", p)]
    first = parts[0] if parts else selector.strip()
    m = re.match(r"#stg(\.[\w-]+)?|[#.][\w-]+|@[\w-]+ [\w-]+|:root|\w+|\*", first)
    return m[0] if m else first


def css_items(css):
    out, stack, buf = Counter(), [], ""
    for c in re.sub(r"/\*.*?\*/", "", css, flags=re.S):
        if c == "{":
            stack.append(buf.strip())
            buf = ""
        elif c in ";}":
            if ":" in buf and stack:
                prop, value = buf.split(":", 1)
                frames = next((s for s in stack if s.startswith("@keyframes")), None)
                out.update((" ".join(frames.split()) if frames else owner(stack[-1]), k, v) for k, v in raw(prop.strip(), value))
            buf = ""
            if c == "}":
                stack = stack[:-1]
        else:
            buf += c
    return out


def page_items(html):
    """Every raw value of a page: its style blocks, and the style="..." in its markup and in the markup its scripts write."""
    out = Counter()
    for css in re.findall(r"<style>(.*?)</style>", html, re.S):
        out += css_items(css)
    for style in re.findall(r"style=\"([^\"]*)\"", re.sub(r"<style>.*?</style>", "", html, flags=re.S)):
        for d in style.split(";"):
            if ":" in d:
                out.update(("style=", k, v) for k, v in raw(*(x.strip() for x in d.split(":", 1))))
    return out


def counts(items):
    out = {}
    for (where, kind, _), n in items.items():
        out.setdefault(where, Counter())[kind] += n
    return {w: {k: out[w][k] for k in KINDS if out[w][k]} for w in sorted(out)}


def values(now, base, baseline):
    """Problems with the raw values. now, base: page_items of this page and of origin/main's (None: not known here)."""
    bad, allowed = [], Counter()
    for e in baseline.get("exceptions", []):
        if not str(e.get("reason", "")).strip():
            bad.append(f"baseline.json: the exception for {e.get('where')} {e.get('value')} has no reason")
        else:
            allowed[(e["where"], e["kind"], e["value"])] += e.get("n", 1)
    for key, n in sorted(now.items() if base is not None else ()):
        if n > max(base[key], allowed[key]):
            bad.append(f"{key[0]}: new raw {key[1]} {key[2]}. Use a name from nixi.css, or add one there")
    old, new = baseline.get("counts", {}), counts(now)
    for where in sorted({*old, *new}):
        for kind in KINDS:
            a, b = old.get(where, {}).get(kind, 0), new.get(where, {}).get(kind, 0)
            if b > a:
                bad.append(f"{where}: {b} raw {kind} values, {a} are allowed")
            elif b < a:
                bad.append(f"{where}: only {b} raw {kind} values left of {a}. Good: run check.py --update")
    return bad


def clean(name, items, but=()):
    return [f"{name}: raw {k} {v} in {w}. Give it a name under :root" for w, k, v in sorted(items) if w not in but]


def expected(html):
    """Every surface the page has: the kinds of cards, the panels, the tabs of Settings and what has its own place on the page."""
    build = html.split("function stageBuild(ev){", 1)[1].split("\nfunction ", 1)[0]
    kinds = set(re.findall(r"ev\.kind==='(\w+)'", build))
    body = html.split("</style>", 1)[1].split("<script>", 1)[0]
    alone = set(re.findall(r"^<(?:div|section|form|button|svg)[^>]*?\bid=\"([\w-]+)\"", body, re.M))
    panels = set(re.findall(r"openPanel\('(\w+)'\)", html)) | set(re.findall(r"kind==='(\w+)'", html.split("async function openPanel(kind){", 1)[1].split("\n}", 1)[0]))
    placed = set(re.findall(r"^#([\w-]+)\{[^}]*position:(?:absolute|fixed)", html.split("<style>", 1)[1].split("</style>", 1)[0], re.M))   # also what scripts add
    return kinds | {"facts"} | alone | placed | {"panel:" + p for p in panels} | {"set:" + t for t in re.findall(r"id=\"tab-(\w+)\"", body)}


def rows(md):
    """The rows of surfaces.md: (names, verdict, reason, pictures)."""
    for line in md.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("| `") and len(cells) == 5:
            yield re.findall(r"`([^`]+)`", cells[0]), cells[1], cells[2], re.findall(r"`([^`]+)`", cells[3])


def surfaces(md, want):
    bad, seen = [], Counter()
    for names, verdict, reason, shots in rows(md):
        seen.update(names)
        if verdict not in VERDICTS:
            bad.append(f"surfaces.md: {names[0]} has the verdict {verdict!r}, not one of {', '.join(VERDICTS)}")
        if len(reason) < 8:
            bad.append(f"surfaces.md: {names[0]} has no reason")
        if verdict == "Fits" and not shots:
            bad.append(f"surfaces.md: {names[0]} fits, so it needs a picture in gallery.mjs for the page test")
    return bad + [f"surfaces.md: no row for {n}" for n in sorted(want - set(seen))] + [
        f"surfaces.md: {n} is not on the page" for n in sorted(set(seen) - want)] + [f"surfaces.md: {n} is there twice" for n, c in seen.items() if c > 1]


def on_main(ref):
    r = subprocess.run(["git", "show", f"{ref}:{PAGE}"], cwd=REPO, capture_output=True, text=True)
    return page_items(r.stdout) if r.returncode == 0 else None


def main(argv):
    html, base = (REPO / PAGE).read_text(), on_main(os.environ.get("STYLE_BASE", "origin/main"))
    file = HERE / "baseline.json"
    baseline, now = json.loads(file.read_text()), page_items(html)
    if "--update" in argv:
        baseline["counts"] = counts(now)
        file.write_text(json.dumps(baseline, indent=1, ensure_ascii=False) + "\n")
    bad = values(now, base, baseline) + clean("nixi.css", css_items((HERE / "nixi.css").read_text()), (":root",))
    bad += clean("template.html", page_items((HERE / "template.html").read_text())) + surfaces((HERE / "surfaces.md").read_text(), expected(html))
    if base is None:
        print("no origin/main here: compared with baseline.json only")
        if os.environ.get("CI"):
            bad.append("CI must compare with origin/main")
    print("\n".join(bad) or f"the style holds; {sum(now.values())} old raw values left")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
