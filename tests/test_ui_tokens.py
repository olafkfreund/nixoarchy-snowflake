"""#223: the panel block of the page's stylesheet speaks one small design vocabulary.

Between the markers `/* panels (settings, history, memory, actions) */` and
`/* look: preview + parts + picker */`: type sizes and radii come from tokens, ordinary
panel text uses three tones, and panel controls share one transition, hover border and
danger colour. Semantic surfaces (warning and consent cards, swatches) keep their colours.
"""
import re
import unittest
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "app" / "static" / "index.html"
START = "/* panels (settings, history, memory, actions) */"
END = "/* look: preview + parts + picker */"

FS = r"var\(--fs(-s|-h)?\)"
TONES = re.compile(r"^var\(--(text|dim|faint)\)$")
# the ordinary panel rules whose text colour must be a tone (O2)
TONED = {".pn .hd b", ".pn .x", ".tabs button", "#tabs button", ".row .t", ".row .h", ".item .meta",
         ".item .y", ".item .a", ".note span", ".opt small", ".tg small", ".qa button small", ".empty",
         ".keys", ".seg button", ".voices button"}
INHERITS = {".pn .hd b", ".row .t"}                  # body text: they take the panel's --text
STATE = re.compile(r":hover|\.on\b|\.pri\b|:disabled|:last-child|:focus(-visible)?")
# panel controls sharing one transition (O3)
MOVING = [".btn", ".chips button", ".opt", ".qa button", ".seg button", ".tabs button", "#tabs button",
          ".item", ".voices button", ".note button"]
BORDERED = [".btn", ".chips button", ".opt", ".item", ".voices button"]
DANGER = [".btn.danger:hover", ".note button:hover", ".item .meta .bad"]


def block():
    css = PAGE.read_text().split("<style>", 1)[1].split("</style>", 1)[0]
    a, b = css.index(START), css.index(END)
    return re.sub(r"/\*.*?\*/", "", css[a:b], flags=re.S)


def rules(css):
    """(selector parts, {prop: value}) for every innermost rule; an @container's inner rule counts."""
    out = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        decls = {}
        for d in body.split(";"):
            if ":" in d:
                k, v = d.split(":", 1)
                decls[k.strip()] = v.strip().replace("!important", "").strip()
        out.append(([s.strip() for s in sel.split(",")], decls))
    return out


def find(rs, selector):
    return [d for parts, d in rs if selector in parts]


class PanelTokensTest(unittest.TestCase):
    def setUp(self):
        self.rs = rules(block())

    def test_type_sizes_are_tokens(self):           # O1
        bad = []
        for parts, d in self.rs:
            for k in ("font-size", "font"):
                v = d.get(k)
                if v is None or v == "inherit":
                    continue
                if k == "font-size":
                    ok = re.fullmatch(FS, v)
                else:                                   # the shorthand's size is a token, and no other length is
                    ok = re.search(FS, v) and not re.search(r"(?<![\w-])\d*\.?\d+(px|r?em|pt|%)", v)
                if not ok:
                    bad.append(f"{parts[0]} {k}:{v}")
        self.assertEqual(bad, [], "font sizes must be var(--fs-s|--fs|--fs-h)")

    def test_radii_are_tokens(self):                # O1
        bad = []
        for parts, d in self.rs:
            v = d.get("border-radius")
            if v is None:
                continue
            if not all(p in ("0", "50%", "999px") or re.fullmatch(r"var\(--rad(-s|-l|-xl|-o)?\)", p) for p in v.split()):
                bad.append(f"{parts[0]} border-radius:{v}")
        self.assertEqual(bad, [], "radii must be var(--rad-s|--rad|--rad-l|--rad-xl|--rad-o), 0, 50% or 999px")

    def test_text_tones(self):                      # O2
        for s in TONED:                                 # each named rule is still there and sets a tone, or inherits one
            cs = [d["color"] for d in find(self.rs, s) if "color" in d]
            if s in INHERITS:
                self.assertTrue(find(self.rs, s) and not cs, f"{s} inherits the panel's text colour")
            else:
                self.assertTrue(cs, f"{s} sets no colour")
        bad = []
        for parts, d in self.rs:
            v = d.get("color")
            if v is None:
                continue
            for s in parts:
                if STATE.sub("", s).strip() not in TONED:
                    continue
                if TONES.match(v) or (v == "var(--nw-room)" and re.search(r"\.on\b|\.pri\b", s)):
                    continue
                bad.append(f"{s} color:{v}")
        self.assertEqual(bad, [], "panel text uses --text, --dim or --faint (the window's dark ink only on the accent: chosen or primary)")

    def test_tokens_defined(self):
        css = (PAGE.parent / "style/nixi.css").read_text()
        root = css.split(":root{", 1)[1].split("}", 1)[0]
        for t in ("--faint:#6e6e6e", "--fs-s:11px", "--fs:12.5px", "--fs-h:14px", "--rad-s:6px", "--rad:10px",
                  "--rad-l:14px", "--rad-xl:18px", "--dur:.2s", "--bad:#ff9b9b"):
            self.assertIn(t, root)
        self.assertIn('<link rel="stylesheet" href="style/nixi.css">', PAGE.read_text())

    def test_controls_share_one_transition(self):   # O3
        for s in MOVING:
            ts = [d["transition"] for d in find(self.rs, s) if "transition" in d]
            self.assertTrue(ts, f"{s} has no transition")
            for t in ts:
                for part in t.split(","):               # every transition is <property> var(--dur) var(--ease)
                    self.assertRegex(part.strip(), r"^[a-z-]+ var\(--dur\) var\(--ease\)$", f"{s} transition:{t}")

    def test_bordered_controls_hover_edge(self):    # O3
        for s in BORDERED:
            hov = [d for d in find(self.rs, s + ":hover") if "border-color" in d]
            self.assertTrue(hov, f"{s}:hover sets no border-color")
            for d in hov:
                self.assertEqual(d["border-color"], "var(--edge2)", s)

    def test_danger_colour(self):                   # O3
        for s in DANGER:
            ds = [d for d in find(self.rs, s) if "color" in d]
            self.assertTrue(ds, f"{s} sets no colour")
            for d in ds:
                self.assertEqual(d["color"], "var(--err)", s)
        shared = find(self.rs, "#sharedList .note button:hover")
        self.assertTrue(any(d.get("color") == "var(--text)" for d in shared), "the shared-link button keeps its link style")


if __name__ == "__main__":
    unittest.main()
