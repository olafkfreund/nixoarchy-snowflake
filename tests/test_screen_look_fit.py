"""Run the screen look checks in an isolated native page."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import nixi_env
from _browser import start_browser
from test_camera_fit import _free_port, _wait

REPO = Path(__file__).resolve().parent.parent
BROWSER = shutil.which("chromium") or shutil.which("chromium-browser")


@unittest.skipUnless(shutil.which("node") and BROWSER, "needs node and chromium")
class ScreenLookFit(unittest.TestCase):
    def test_screen_look_page(self):
        with tempfile.TemporaryDirectory(prefix="nixi-screenfit-", ignore_cleanup_errors=True) as tmp:
            home = Path(tmp)
            env = nixi_env.server_env(dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                                          XDG_DATA_HOME=str(home / "data"), XDG_STATE_HOME=str(home / "state")), home)
            config = home / ".config/nixi-companion"
            config.mkdir(parents=True)
            port, cdp = _free_port(), _free_port()
            (config / "config.json").write_text(json.dumps({"port": port}))
            page = f"http://127.0.0.1:{port}/"
            procs = []
            try:
                procs.append(subprocess.Popen([sys.executable, str(REPO / "app/server.py")], env=env,
                                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
                procs.append(start_browser(BROWSER, cdp, home / "chromium", env=env))
                self.assertTrue(_wait(page), "server did not start")
                self.assertTrue(_wait(f"http://127.0.0.1:{cdp}/json/version"), "chromium did not start")
                token = json.loads((home / "data/nixi-companion/runtime.json").read_text())["token"]
                result = subprocess.run(["node", str(REPO / "tests/screen_look_fit.mjs"), str(cdp),
                                         f"{page}?native=1#t={token}"],
                                        capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            finally:
                for proc in procs:
                    proc.terminate()
                for proc in procs:
                    try:
                        proc.wait(5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()


if __name__ == "__main__":
    unittest.main()
