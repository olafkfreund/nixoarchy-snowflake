import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import nixi_env
from test_settings_fit import _free_port, _wait
from _browser import start_browser


REPO = Path(__file__).resolve().parent.parent
BROWSER = shutil.which("chromium") or shutil.which("chromium-browser")


@unittest.skipUnless(shutil.which("node") and BROWSER, "needs node and chromium")
class ActionSearch(unittest.TestCase):
    def test_local_search_and_dispatch(self):
        with tempfile.TemporaryDirectory(prefix="nixi-action-search-", ignore_cleanup_errors=True) as root:   # Chromium helpers can outlive it (#230)
            home = Path(root)
            config = home / ".config/nixi-companion"
            config.mkdir(parents=True)
            port, cdp = _free_port(), _free_port()
            (config / "config.json").write_text(json.dumps({
                "port": port, "wake_word": False, "listen_on_show": True,
            }))
            env = nixi_env.server_env(dict(os.environ, HOME=root, XDG_CONFIG_HOME=str(home / ".config"),
                                          XDG_DATA_HOME=str(home / "data"), XDG_STATE_HOME=str(home / "state")), home)
            with subprocess.Popen([sys.executable, str(REPO / "app/server.py")], env=env,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as server:
                browser = None
                try:
                    self.assertTrue(_wait(f"http://127.0.0.1:{port}/"))
                    browser = start_browser(BROWSER, cdp, home / "chromium")
                    self.assertTrue(_wait(f"http://127.0.0.1:{cdp}/json/version"))
                    token = json.loads((home / "data/nixi-companion/runtime.json").read_text())["token"]
                    check = subprocess.run(
                        ["node", str(REPO / "tests/action_search.mjs"), str(cdp),
                         f"http://127.0.0.1:{port}/#t={token}"],
                        capture_output=True, text=True, timeout=45,
                    )
                    self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
                finally:
                    processes = [p for p in (browser, server) if p is not None]
                    for process in processes:
                        process.terminate()
                    for process in processes:
                        try:
                            process.wait(5)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait()


if __name__ == "__main__":
    unittest.main()
