"""Characters (#178): the Snowflake page is pixel-identical to origin/main, and each character holds to its registry contract (tests/character_fit.mjs).

Starts the server in a throwaway home and a headless Chromium with the GPU switched off (software rendering only: an
animated page on a GPU-forced Chrome hung an AMD GPU twice, #138). The pixel case builds origin/main in a temporary git
worktree (CHARACTER_BASE overrides the ref). Skipped without node and chromium. A character that is not in CHARACTERS
yet (step 3 artwork) skips its own case; nothing else is skipped."""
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
BASE_REF = os.environ.get("CHARACTER_BASE", "origin/main")
# #213: a synthetic plugin character, a plain circle with two dots
FIXTURE_ART = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-96 -120 192 220"><circle cx="0" cy="4" r="80" fill="#778899"/>'
               '<circle cx="-30" cy="-60" r="4" fill="#223344"/><circle cx="30" cy="-60" r="4" fill="#223344"/></svg>')
MISSING = 77                                                  # the .mjs says: this id is not in CHARACTERS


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


class CharacterBrowserFixture:
    @classmethod
    def setUpClass(cls):
        cls.procs, cls.dirs = [], []
        cls.cdp = _free_port()
        home = Path(tempfile.mkdtemp(prefix="nixi-charfit-"))
        cls.dirs.append(home)
        cls.procs.append(start_browser(BROWSER, cls.cdp, home / "chromium"))
        cls.url = cls._serve(REPO, fixture=True)
        assert _wait(f"http://127.0.0.1:{cls.cdp}/json/version"), "chromium did not start"

    @classmethod
    def _serve(cls, tree, fixture=False):
        """Serve `tree` from a throwaway home, with the fixture face and Night Shift when requested."""
        home = Path(tempfile.mkdtemp(prefix="nixi-charfit-"))
        cls.dirs.append(home)
        env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                   XDG_DATA_HOME=str(home / "data"), XDG_STATE_HOME=str(home / "state"))
        for d in (".config/nixi-companion", "data", "state"):
            (home / d).mkdir(parents=True, exist_ok=True)
        port = _free_port()
        (home / ".config/nixi-companion/config.json").write_text(json.dumps({"port": port}))
        if fixture:
            d = home / "data/nixi-companion/plugins/fixture"
            d.mkdir(parents=True)
            c = {"label": "<b>x</b>", "template": "round", "fill": "#778899", "back": "back.svg", "front": "front.svg", "fits": ["none", "halo"]}
            (d / "plugin.json").write_text(json.dumps({"api": 1, "id": "fixture", "name": "Fixture", "version": "1", "character": c}))
            (d / "back.svg").write_text(FIXTURE_ART)
            (d / "front.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-96 -120 192 220"><circle cx="0" cy="40" r="3" fill="#223344"/></svg>')
            shutil.copytree(tree / "plugins/examples/night-shift", d.parent / "night-shift")
            (d.parent.parent / "plugins-state.json").write_text(json.dumps({
                plugin: {"enabled": True, "sha256": None} for plugin in ("fixture", "night-shift")
            }))
        cls.procs.append(subprocess.Popen([sys.executable, str(tree / "app/server.py")], env=nixi_env.server_env(env, home),
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        assert _wait(f"http://127.0.0.1:{port}/"), "server did not start"
        rt = home / "data/nixi-companion/runtime.json"
        for _ in range(40):                                  # runtime.json carries the page's token
            if rt.exists():
                break
            time.sleep(0.25)
        return f"http://127.0.0.1:{port}/#t={json.loads(rt.read_text())['token']}"

    @classmethod
    def tearDownClass(cls):
        for p in cls.procs:
            p.terminate()
        for p in cls.procs:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        for d in cls.dirs:
            shutil.rmtree(d, ignore_errors=True)

    def node(self, *args):
        return subprocess.run(["node", str(REPO / "tests/character_fit.mjs"), str(self.cdp), self.url, *args],
                              capture_output=True, text=True, timeout=900)


@unittest.skipUnless(shutil.which("node") and BROWSER, "needs node and chromium")
class CharacterFit(CharacterBrowserFixture, unittest.TestCase):
    def pixels_match_origin_main(self, cid):
        if subprocess.run(["git", "rev-parse", "--verify", "-q", BASE_REF], cwd=REPO, capture_output=True).returncode:
            self.skipTest(f"no {BASE_REF} to compare with")
        wt = Path(tempfile.mkdtemp(prefix="nixi-charbase-")) / "base"
        subprocess.run(["git", "worktree", "add", "--detach", str(wt), BASE_REF], cwd=REPO, check=True, capture_output=True)
        try:
            base_url = self._serve(wt)
            r = self.node("pixels", base_url, cid)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=REPO, capture_output=True)
            shutil.rmtree(wt.parent, ignore_errors=True)

    def test_snowflake_pixels_match_origin_main(self):
        self.pixels_match_origin_main("snowflake")

    def test_devil_pixels_match_origin_main(self):
        self.pixels_match_origin_main("devil")

    def _char(self, cid):
        r = self.node("char", cid)
        if r.returncode == MISSING and cid != "snowflake":
            self.skipTest("needs step 3 artwork")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_snowflake(self):
        self._char("snowflake")

    def test_terminal(self):
        self._char("terminal")

    def test_robot(self):
        self._char("robot")

    def test_devil(self):
        self._char("devil")

    def test_einstein(self):
        r = self.node("char", "einstein")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_skull(self):
        r = self.node("char", "skull")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_conversation_attachment_geometry(self):
        r = self.node("attachment")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_plugin_character(self):
        """#213: plug:fixture holds to the contract; its label is text, its art is clipped, and it goes when the plugin does."""
        self._char("plug:fixture")
        r = self.node("plugpage")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
