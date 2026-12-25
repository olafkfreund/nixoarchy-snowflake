"""`hypr_rules` in bin/nixi-companion against a fake hyprctl (#260): never the live Hyprland or the real HOME."""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
LAUNCHER = Path(os.environ.get("NIXI_TEST_LAUNCHER", REPO_ROOT / "bin" / "nixi-companion"))   # red runs point this at an old copy

RULES = [("float", "float = true"), ("pin", "pin = true"), ("noborder", "border_size = 0"),
         ("noshadow", "no_shadow = true"), ("noblur", "no_blur = true"), ("norounding", "rounding = 0"),
         ("noanim", "no_anim = true")]

FAKE = r"""#!/usr/bin/env bash
printf '%s\x1f%s\x1f%s\n' "$1" "$2" "$3" >> "$FAKE_CALLS"
case "$FAKE_MODE:$1:$2" in
  lua:eval:hl.window_rule\(*) echo ok ;;
  keyword:keyword:windowrulev2) echo ok ;;
  *) [ "$1" = eval ] && echo "error: eval refused" || echo "unknown request" ;;
esac
"""


def hypr_rules_source():
    m = re.search(r"^hypr_rules\(\)\{\n.*?^\}\n", LAUNCHER.read_text(), re.S | re.M)
    assert m, "hypr_rules not found in the launcher"
    return m.group(0)


class HyprRulesTest(unittest.TestCase):
    def run_rules(self, mode):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "bin").mkdir()
            (root / "home").mkdir()
            (root / "run").mkdir()
            fake = root / "bin" / "hyprctl"
            fake.write_text(FAKE)
            fake.chmod(0o755)
            calls, log = root / "calls", root / "server.log"
            script = hypr_rules_source() + "hypr_rules\n"
            env = {"PATH": f"{root / 'bin'}:{os.environ['PATH']}", "HOME": str(root / "home"),
                   "XDG_RUNTIME_DIR": str(root / "run"), "HYPRLAND_INSTANCE_SIGNATURE": "test",
                   "LOG": str(log), "FAKE_CALLS": str(calls), "FAKE_MODE": mode}
            r = subprocess.run(["bash", "-euo", "pipefail", "-c", script], env=env, capture_output=True, text=True, timeout=20)
            got = [tuple(l.split("\x1f")) for l in calls.read_text().splitlines()] if calls.exists() else []
            return r, got, (log.read_text() if log.exists() else "")

    def test_lua_config_hyprland_takes_every_rule_through_eval(self):
        r, calls, log = self.run_rules("lua")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(calls, "the fake hyprctl was never called")
        evals = [c[1] for c in calls if c[0] == "eval"]
        want = [f'hl.window_rule({{ name = "nixi-{old}", match = {{ class = "^(Nixi)$" }}, {lua} }})' for old, lua in RULES]
        self.assertEqual(evals, want)
        per_rule = [c[0] for c in calls]
        self.assertEqual(per_rule, ["keyword", "keyword", "keyword", "eval"] * len(RULES))   # keyword spellings first (O2)
        self.assertEqual(log, "")

    def test_older_hyprland_keeps_the_keyword_calls_and_never_evals(self):
        r, calls, log = self.run_rules("keyword")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(calls, "the fake hyprctl was never called")
        self.assertNotIn("eval", [c[0] for c in calls])
        want = []
        for old, _ in RULES:
            want += [("keyword", "windowrule", f"{old}, class:^(Nixi)$"), ("keyword", "windowrulev2", f"{old}, class:^(Nixi)$")]
        self.assertEqual(calls, want)
        self.assertEqual(log, "")

    def test_nothing_accepted_logs_each_rule_with_the_first_refusal(self):
        r, calls, log = self.run_rules("none")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(calls, "the fake hyprctl was never called")
        self.assertEqual([c[0] for c in calls].count("eval"), len(RULES))   # the Lua spelling was tried too
        lines = log.splitlines()
        self.assertEqual(len(lines), len(RULES))
        for (old, _), line in zip(RULES, lines):
            self.assertEqual(line, f"[nixi] hyprland rule '{old}' for Nixi not accepted: unknown request")


if __name__ == "__main__":
    unittest.main()
