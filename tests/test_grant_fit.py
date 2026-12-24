"""The grant card (#253): click-only Allow, held while quiet, closed by grant_done and stop_all (tests/grant_fit.mjs).

Starts the server in a throwaway home and a headless Chromium with the GPU switched off (software rendering only:
an animated page on a GPU-forced Chrome hung an AMD GPU twice, #138), then runs the check. Skipped without node and
chromium."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path
import nixi_env
from _browser import start_browser

REPO = Path(__file__).resolve().parent.parent
BROWSER = shutil.which("chromium") or shutil.which("chromium-browser")


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait(url, secs=20):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        try:
            urllib.request.urlopen(url, timeout=1).read()
            return True
        except OSError:
            time.sleep(0.3)
    return False


@unittest.skipUnless(shutil.which("node") and BROWSER, "needs node and chromium")
class GrantFit(unittest.TestCase):
    def test_grant_card(self):
        home = Path(tempfile.mkdtemp(prefix="nixi-grantfit-"))
        env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                   XDG_DATA_HOME=str(home / "data"), XDG_STATE_HOME=str(home / "state"))
        # no ai-mirror on this server's PATH, whatever the machine has: the test drives the page itself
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
            for _ in range(40):                              # runtime.json carries the page's token
                rt = home / "data/nixi-companion/runtime.json"
                if rt.exists():
                    break
                time.sleep(0.25)
            token = json.loads(rt.read_text())["token"]
            shots = home / "shots"                           # the mark previews stay in this throwaway home
            shots.mkdir()
            r = subprocess.run(["node", str(REPO / "tests/grant_fit.mjs"), str(cdp),
                                f"http://127.0.0.1:{port}/?native=1#t={token}", str(shots)], capture_output=True, text=True, timeout=300)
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


FORBIDDEN = ("your screen is safe", "no agent can", "nothing can", "guaranteed", "always protected")


def _trust_text():
    """The trust card's text (the Guide offer, #253): the one string in index.html that opens "You decide who controls"."""
    src = (REPO / "app/static/index.html").read_text()
    i = src.index("You decide who controls the desktop")
    q = src[i - 1]                                   # the quote that opened the string
    return src[i:src.index(q, i)].replace("\\'", "'")


def _strings(path):
    """String literals that mention control or grant: tokenized for Python, quoted runs per line for the page."""
    text = path.read_text()
    if path.suffix == ".py":
        import io
        import tokenize
        found = [t.string for t in tokenize.generate_tokens(io.StringIO(text).readline) if t.type == tokenize.STRING]
    else:
        import re
        found = re.findall(r"'(?:[^'\\\n]|\\.)*'|\"(?:[^\"\\\n]|\\.)*\"|`[^`]*`", text)
    return [x for x in found if "control" in x.lower() or "grant" in x.lower()]


class GrantWording(unittest.TestCase):
    """The trust text claims no more than brokered tools (#253 step 10). No browser."""

    def test_trust_text(self):
        t = _trust_text()
        self.assertNotIn("a later", t)
        self.assertIn("A shell command you approve can still act as you", t)
        self.assertIn("only a click grants", t)
        self.assertIn("Stop ends what Nixi brokered", t)
        for bad in FORBIDDEN:
            self.assertNotIn(bad, t.lower())

    def test_no_forbidden_claim_in_control_or_grant_strings(self):
        for rel in ("app/static/index.html", "app/quick.py", "app/server.py"):
            strings = _strings(REPO / rel)
            self.assertTrue(strings, rel)                # (the scan found something to check)
            for x in strings:
                for bad in FORBIDDEN:
                    self.assertNotIn(bad, x.lower(), f"{rel}: {x[:120]}")


if __name__ == "__main__":
    unittest.main()
