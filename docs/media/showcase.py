"""Showcase recordings (#238): staged scenes of the real page, in a throwaway home with a headless, GPU-off Chromium.

    nix develop .#ci -c python3 docs/media/showcase.py scenes [OUT]

Writes the six character stills README lacks to docs/media/ and the eight scene videos to OUT (default: a new
temporary folder, printed): the videos are raw material for the promo, not repository files. Each scene checks
what it shows before it records; a failed check stops the run. Never the live desktop or the real config."""
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from capture import LIVE, REPO, free_port, nixi_env, start_browser, wait  # noqa: E402
import os  # noqa: E402

SCENES = ["faces", "heynixi", "agents", "day", "quiet", "look", "plugins", "stop"]


def scenes(out):
    for tool in ("chromium", "node", "ffmpeg"):
        if not shutil.which(tool):
            sys.exit(f"needs {tool}: nix develop .#ci -c python3 docs/media/showcase.py scenes")
    browser = shutil.which("chromium")
    home = Path(tempfile.mkdtemp(prefix="nixi-showcase-"))
    procs = []
    try:
        cdp, port = free_port(), free_port()
        env = {k: v for k, v in os.environ.items() if k not in LIVE}
        env.update({"HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"), "XDG_DATA_HOME": str(home / "data"),
                    "XDG_STATE_HOME": str(home / "state"), "XDG_CACHE_HOME": str(home / "cache")})
        for d in (".config/nixi-companion", "data", "state", "cache"):
            (home / d).mkdir(parents=True, exist_ok=True)
        for plugin in ("party-hat-plus", "night-shift"):      # the plugin props, as tests/test_accessories_fit.py installs them
            shutil.copytree(REPO / "plugins/examples" / plugin, home / "data/nixi-companion/plugins" / plugin)
        (home / "data/nixi-companion/plugins-state.json").write_text(json.dumps(
            {p: {"enabled": True, "sha256": None} for p in ("party-hat-plus", "night-shift")}))
        (home / ".config/nixi-companion/config.json").write_text(json.dumps({"port": port, "update_check": False,
            "wake_word": False, "listen_on_show": False, "barge_in": False, "follow_up": 0, "stt_prewarm": False, "tts": "off"}))
        env = nixi_env.server_env(env, home)
        procs.append(start_browser(browser, cdp, home / "chromium", env=env))
        procs.append(subprocess.Popen([sys.executable, str(REPO / "app/server.py")], env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        if not (wait(f"http://127.0.0.1:{cdp}/json/version") and wait(f"http://127.0.0.1:{port}/")):
            sys.exit("chromium or the server did not start")
        rt = home / "data/nixi-companion/runtime.json"
        for _ in range(40):
            if rt.exists():
                break
            time.sleep(0.25)
        url = f"http://127.0.0.1:{port}/#t={json.loads(rt.read_text())['token']}"
        subprocess.run(["node", str(Path(__file__).with_name("showcase.mjs")), str(cdp), url,
                        str(Path(__file__).parent), str(out)], check=True)
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        shutil.rmtree(home, ignore_errors=True)
    missing = [s for s in SCENES if not (out / f"{s}.mp4").exists()]
    if missing:
        sys.exit(f"scenes missing: {missing}")
    print("scenes in", out)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["scenes"]:
        out = Path(args[1]) if len(args) > 1 else Path(tempfile.mkdtemp(prefix="nixi-scenes-"))
        out.mkdir(parents=True, exist_ok=True)
        scenes(out)
    else:
        sys.exit(__doc__)
