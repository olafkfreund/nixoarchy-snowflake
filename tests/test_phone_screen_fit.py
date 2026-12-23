"""The phone screen card, its Settings switch and the presence line, pinned (tests/phone_screen_fit.mjs, #242).

Starts the server in a throwaway home and a headless Chromium with the GPU switched off (#138), then runs the
check. Skipped without node and chromium."""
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
class PhoneScreenFit(unittest.TestCase):
    def test_screen_card_switch_and_presence(self):
        home = Path(tempfile.mkdtemp(prefix="nixi-phscrfit-"))
        env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                   XDG_DATA_HOME=str(home / "data"), XDG_STATE_HOME=str(home / "state"))
        for d in (".config/nixi-companion", "data", "state"):
            (home / d).mkdir(parents=True, exist_ok=True)
        (home / "bin").mkdir()                               # stubs first on PATH: the real omarchy phone and adb never run
        for name in ("omarchy", "omarchy-phone-status", "adb"):
            (home / "bin" / name).write_text("#!/bin/sh\nexit 1\n")
            (home / "bin" / name).chmod(0o755)
        env["PATH"] = str(home / "bin") + os.pathsep + env.get("PATH", "")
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
            r = subprocess.run(["node", str(REPO / "tests/phone_screen_fit.mjs"), str(cdp),
                                f"http://127.0.0.1:{port}/?native=1#t={token}"], capture_output=True, text=True, timeout=300)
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
