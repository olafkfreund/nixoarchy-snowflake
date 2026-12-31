"""The sign-in card and the agent desktop's menu entry, on the page (#195, tests/signin_fit.mjs).

Starts the server in a throwaway home on a free port and a headless Chromium with the GPU switched off (software
rendering only: an animated page on a GPU-forced Chrome hung an AMD GPU twice, #138), then runs the check. Skipped
without node and chromium. The page's /api/signin and /api/desk are stubbed inside the page: nothing reaches a bridge."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import nixi_env
from _browser import start_browser
from test_grant_fit import _free_port, _wait          # (names only: its test classes are not collected here)

REPO = Path(__file__).resolve().parent.parent
BROWSER = shutil.which("chromium") or shutil.which("chromium-browser")
PAGE = REPO / "app/static/index.html"


def _signin_code():
    src = PAGE.read_text()
    i = src.index("// #195: an agent asks the owner to sign in")
    return src[i:src.index("function fitCard()", i)]


class SigninSource(unittest.TestCase):
    """No browser: the card code writes text only, and the sign-in mark adds no filter and no animation."""

    def test_card_code_never_writes_markup(self):
        code = _signin_code()
        self.assertIn("textContent", code)
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "createContextualFragment"):
            self.assertNotIn(bad, code)

    def test_the_lent_hint_claims_only_passwords_and_codes(self):
        src = PAGE.read_text()
        self.assertIn("Nixi does not see your password or codes", _signin_code())
        self.assertNotIn("does not see what you type", src.lower())     # (the check can read ordinary field text, 1ab48c6)

    def test_the_mark_reads_the_cards_not_a_flag(self):
        self.assertNotRegex(PAGE.read_text(), r"SG\.on\s*=[^=]")

    def test_no_filter_or_animation_for_the_sign_in_mark(self):
        src = PAGE.read_text()
        css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", src, re.S))
        css += (PAGE.parent / "style/nixi.css").read_text()
        self.assertNotIn("signin", css.lower())                   # (no CSS of its own: it is drawn as agentdesk is)
        for line in src.splitlines():
            if "'signin'" in line or "SG.on" in line:
                self.assertNotIn("filter", line)
                self.assertNotIn("animation", line)


@unittest.skipUnless(shutil.which("node") and BROWSER, "needs node and chromium")
class SigninFit(unittest.TestCase):
    def test_signin_card(self):
        home = Path(tempfile.mkdtemp(prefix="nixi-signinfit-"))
        env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                   XDG_DATA_HOME=str(home / "data"), XDG_STATE_HOME=str(home / "state"))
        env["PATH"] = os.pathsep.join(d for d in os.environ.get("PATH", "").split(os.pathsep) if not os.path.exists(os.path.join(d, "ai-mirror")))
        for d in (".config/nixi-companion", "data", "state"):
            (home / d).mkdir(parents=True, exist_ok=True)
        port, cdp = _free_port(), _free_port()
        (home / ".config/nixi-companion/config.json").write_text(json.dumps({"port": port}))
        procs = []
        try:
            procs.append(subprocess.Popen([sys.executable, str(REPO / "app/server.py")], env=nixi_env.server_env(env, home),
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            procs.append(start_browser(BROWSER, cdp, home / "chromium"))
            self.assertTrue(_wait(f"http://127.0.0.1:{port}/"), "server did not start")
            self.assertTrue(_wait(f"http://127.0.0.1:{cdp}/json/version"), "chromium did not start")
            rt = home / "data/nixi-companion/runtime.json"
            for _ in range(40):
                if rt.exists():
                    break
                time.sleep(0.25)
            token = json.loads(rt.read_text())["token"]
            r = subprocess.run(["node", str(REPO / "tests/signin_fit.mjs"), str(cdp), f"http://127.0.0.1:{port}/?native=1#t={token}"],
                               capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        finally:
            for p in procs:
                p.terminate()
            for p in procs:
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
            shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
