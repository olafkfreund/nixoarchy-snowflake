"""One visual style, in app/static/style (#301): its check passes here, and finds what it should find."""
import importlib.util
import json
import re
import unittest
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
STYLE = REPO / "app/static/style"
spec = importlib.util.spec_from_file_location("nixi_style_check", STYLE / "check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
PAGE = "<style>#a{color:#123456;box-shadow:0 1px 2px #000;border-radius:7px;font-size:13px;transition:top 1s cubic-bezier(.1,.2,.3,1)}</style><script></script>"


def judge(page, base=PAGE, **baseline):
    now = check.page_items(page)
    return check.values(now, check.page_items(base), {"counts": check.counts(now), **baseline})


class Here(unittest.TestCase):
    def test_the_style_holds(self):                          # O2, O4, O5: against origin/main where there is one
        self.assertEqual(check.main([]), 0)

    def test_the_folder_is_whole_and_found_first(self):      # O1, O3
        guide = (STYLE / "README.md").read_text()
        for f in ("POLICY.md", "nixi.css", "template.html", "surfaces.md", "example.png"):
            self.assertIn(f"({f})", guide)
            self.assertTrue((STYLE / f).is_file(), f)
        for f in ("check.py", "baseline.json", "gallery.py", "gallery.mjs"):
            self.assertIn(f, guide)
            self.assertTrue((STYLE / f).is_file(), f)
        agents = (REPO / "AGENTS.md").read_text()
        self.assertLess(agents.index("app/static/style/README.md"), agents.index("\n## "), "the pointer comes before everything else")
        self.assertIn("app/static/style/README.md", agents.split("## Change Nixi himself", 1)[1].split("\n## ", 1)[0])

    def test_each_value_is_there_once(self):                 # O2
        page = (REPO / "app/static/index.html").read_text().split("<style>", 1)[1].split("</style>", 1)[0]
        root = re.sub(r"/\*.*?\*/", "", (STYLE / "nixi.css").read_text(), flags=re.S).split(":root{", 1)[1].split("}", 1)[0]
        own = re.findall(r"(--[\w-]+):", re.search(r":root\{([^}]*)\}", page)[1])
        names = re.findall(r"(--[\w-]+):", root)
        self.assertEqual([n for n in own if n in names], [])
        self.assertEqual([n for n, c in Counter(names).items() if c > 1], [])


class Values(unittest.TestCase):
    def test_the_same_page_passes(self):
        self.assertEqual(judge(PAGE), [])

    def test_one_new_value_of_each_kind_fails(self):         # O4
        for kind, css in (("colour", "color:#abcdef"), ("colour", "color:rgba(1, 2, 3, .5)"), ("shadow", "box-shadow:0 9px 9px var(--x)"), ("corner", "border-radius:9px"),
                          ("size", "font-size:17px"), ("size", "font:600 17px/1.2 Inter,sans-serif"), ("curve", "transition:top 1s cubic-bezier(.5,.5,.5,1)"), ("curve", "transition:top 1s steps(3)"), ("colour", "color:red"),
                          ("colour", "background:oklch(.5 .1 20)"), ("corner", "border-radius:10%"), ("corner", "border-radius:var(--rad) 1em"), ("size", "font-size:7vw"), ("size", "font-size:larger"),
                          ("size", "font:italic 600 1.2em/1 Inter")):
            with self.subTest(css):
                bad = judge(PAGE.replace("</style>", "#a b{" + css + "}</style>"))
                self.assertTrue(any(f"new raw {kind}" in b for b in bad), bad)

    def test_a_swap_a_second_use_and_markup_fail(self):      # O4
        self.assertTrue(judge(PAGE.replace("#123456", "#654321")))
        self.assertTrue(judge(PAGE.replace("</style>", "#a i{color:#123456}</style>")))
        self.assertTrue(judge(PAGE + '<p style="color:#fff">'))

    def test_a_raised_baseline_does_not_help(self):          # O4: judge() always gives it counts that match the page
        self.assertEqual(len(judge(PAGE.replace("</style>", "#a b{color:#abcdef}</style>"))), 1)

    def test_without_main_the_baseline_still_holds(self):
        now = check.page_items(PAGE.replace("</style>", "#a b{color:#abcdef}</style>"))
        self.assertTrue(check.values(now, None, {"counts": check.counts(check.page_items(PAGE))}))

    def test_fewer_values_pass_once_the_baseline_says_so(self):
        less = PAGE.replace("color:#123456;", "")
        self.assertEqual(judge(less), [])
        self.assertIn("--update", check.values(check.page_items(less), check.page_items(PAGE), {"counts": check.counts(check.page_items(PAGE))})[0])

    def test_the_old_looks_are_gone(self):                   # windows plan O5; the desk stays behind the phone cards until they change too
        counts = json.loads((REPO / "app/static/style/baseline.json").read_text())["counts"]
        old = {".board", ".notebook", ".map", ".sky", ".term", ".cinema", ".press", ".ci-card"}
        self.assertEqual([g for g in counts if g.startswith("#stg") and old & set(re.findall(r"\.[\w-]+", g))], [])
        self.assertLess(sum(sum(c.values()) for c in counts.values()), 721)

    def test_an_exception_needs_a_reason_and_covers_one_value(self):
        page, e = PAGE.replace("</style>", "#a b{color:#abcdef}</style>"), {"where": "#a", "kind": "colour", "value": "#abcdef"}
        self.assertEqual(judge(page, exceptions=[{**e, "reason": "the brand colour of the phone"}]), [])
        self.assertTrue(judge(page, exceptions=[{**e, "reason": " "}]))
        self.assertTrue(judge(page.replace("</style>", "#a u{color:#abcdef}</style>"), exceptions=[{**e, "reason": "only one of them"}]))

    def test_names_and_plain_rings_are_no_raw_values(self):
        self.assertEqual(check.css_items("#a{color:var(--x);border-radius:0 50% 999px calc(var(--r) - 8px);font:italic 600 var(--fs)/1.2 'Red Hat', a;color:currentColor;animation:red 1s linear;box-shadow:var(--s),inset 0 0 0 1.5px var(--x);"
                                         "transition:top 1s var(--ease);background:url(#abc)}"), Counter())

    def test_rules_inside_media_and_keyframes_count(self):
        items = check.css_items("@media (x){body.bar #a:hover .b{color:#111}}@keyframes k{0%{color:#222}}/* #a{color:#333} */")
        self.assertEqual(set(items), {("#a", "colour", "#111"), ("@keyframes k", "colour", "#222")})


class Surfaces(unittest.TestCase):
    ROW = "| `a`, `b` | Change | It gets the card | x |\n"

    def test_the_list_is_whole(self):                        # O5
        self.assertEqual(check.surfaces(self.ROW, {"a", "b"}, ["a", "b", "b__long"]), [])
        for why, md, want in (("missing", self.ROW, {"a", "b", "c"}), ("stale", self.ROW, {"a"}), ("verdict", self.ROW.replace("Change", "Maybe"), {"a", "b"}),
                              ("reason", self.ROW.replace("It gets the card", ""), {"a", "b"}), ("twice", self.ROW + self.ROW, {"a", "b"}),
                              ):
            with self.subTest(why):
                self.assertTrue(check.surfaces(md, want, ["a", "b"]))
        for why, known in (("a surface without a picture", ["a"]), ("a picture without a surface", ["a", "b", "c"])):    # O7
            with self.subTest(why):
                self.assertTrue(check.surfaces(self.ROW, {"a", "b"}, known))

    def test_a_new_surface_on_the_page_is_noticed(self):     # O5
        html = (REPO / "app/static/index.html").read_text()
        for old, new, name in (("function stageBuild(ev){", "function stageBuild(ev){ if(ev.kind==='novelty') return;", "novelty"), ('<div id="cap"', '<div id="novelty"></div>\n<div id="cap"', "novelty"),
                               ("</style>", "#novelty{position:fixed;top:0}\n</style>", "novelty"), ("</style>", "#novelty{border-radius:1px;background:#000}\n</style>", "novelty"), ('<button id="tab-more"', '<button id="tab-novelty"></button><button id="tab-more"', "set:novelty")):
            with self.subTest(name):
                self.assertIn(old, html)
                self.assertIn(name, check.expected(html.replace(old, new, 1)))


if __name__ == "__main__":
    unittest.main()
