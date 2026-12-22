"""Showcase recordings (#238): staged scenes of the real page, in a throwaway home with a headless, GPU-off Chromium.

    nix develop .#ci -c python3 docs/media/showcase.py scenes [OUT]
    python3 docs/media/showcase.py desktop [OUT]      # Nixi on a disposable headless sway desktop

Writes the six character stills README lacks to docs/media/ and the eight scene videos to OUT (default: a new
temporary folder, printed): the videos are raw material for the promo, not repository files. Each scene checks
what it shows before it records; a failed check stops the run. Never the live desktop or the real config."""
import json
import pwd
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
        # an allowlist: tokens, agent sockets and the owner's session never reach the server or the browser
        env = {k: v for k, v in os.environ.items() if k not in LIVE and (k in ("PATH", "LANG", "TZ", "LOCALE_ARCHIVE",
               "SSL_CERT_FILE", "XDG_DATA_DIRS", "FONTCONFIG_FILE") or k.startswith(("LC_", "NIX_", "PYTHON")))}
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


# the disposable desktop: nothing from the owner's session reaches it (an allowlisted environment, its own bus)
SWAY_CONF = """output HEADLESS-1 resolution 1920x1080 bg #1d2433 solid_color
default_border pixel 2
gaps inner 10
client.focused #7aa2f7 #7aa2f7 #1d2433 #7aa2f7
bar {{
    swaybar_command {home}/bar.sh
}}
workspace 1
exec {foot} -D {home}/work/sample-app env ENV={home}/shrc sh -i
exec {foot} -D {home}/work/sample-app env ENV={home}/shrc sh -i -c "cat {home}/demo.txt; exec env ENV={home}/shrc sh -i"
"""
WAYBAR = {"layer": "top", "position": "top", "height": 30, "modules-left": ["sway/workspaces"],
          "modules-center": ["clock"], "clock": {"format": "{:%a %d %b  %H:%M}"},
          "sway/workspaces": {"persistent-workspaces": {"1": [], "2": [], "3": []}}}
WAYBAR_CSS = "* { font-family: sans-serif; font-size: 14px; } window#waybar { background: #141a26; color: #c0caf5; }" \
             " #workspaces button { color: #c0caf5; padding: 0 8px; } #workspaces button.focused { background: #2a3350; }"


def _tool(attr):
    out = subprocess.run(["nix", "build", "--no-link", "--print-out-paths", attr], capture_output=True, text=True, check=True)
    return out.stdout.strip().splitlines()[-1]


def desktop(out, secs=24):
    nixi = _tool("path:" + str(REPO))                   # this checkout's Nixi
    tools = {t: _tool(f"nixpkgs#{t}") for t in ("sway", "foot", "waybar", "wf-recorder", "libfaketime", "dbus")}
    root = Path(tempfile.mkdtemp(prefix="nixi-desktop-"))
    home, run = root / "home", root / "run"
    for d in (home / ".config/nixi-companion", home / "work/sample-app", run):
        d.mkdir(parents=True, exist_ok=True)
    run.chmod(0o700)
    sample = home / "work/sample-app"
    for f, body in {"README.md": "# sample-app\n", "app.py": "print('hello')\n", "test_app.py": "def test_ok():\n    assert True\n"}.items():
        (sample / f).write_text(body)
    (home / ".config/nixi-companion/config.json").write_text(json.dumps({"port": free_port(), "update_check": False,
        "wake_word": False, "listen_on_show": False, "barge_in": False, "follow_up": 0, "stt_prewarm": False, "tts": "off"}))
    (home / "waybar.json").write_text(json.dumps(WAYBAR))
    (home / "waybar.css").write_text(WAYBAR_CSS)
    bar = home / "bar.sh"                                # the clock reads 10:00 whatever the real time
    bar.write_text(f"#!/bin/sh\nexport LD_PRELOAD={tools['libfaketime']}/lib/libfaketime.so.1 FAKETIME='@2026-12-22 10:00:00'\n"
                   f"exec {tools['waybar']}/bin/waybar -c {home}/waybar.json -s {home}/waybar.css\n")
    bar.chmod(0o755)
    (home / "shrc").write_text("PS1='demo@nixarchy:~/sample-app$ '\n")
    (home / "demo.txt").write_text("demo@nixarchy:~/sample-app$ nix flake check\nall checks passed\n"
                                   "demo@nixarchy:~/sample-app$ pytest -q\n........ 8 passed in 0.41s\n")
    (home / "sway.conf").write_text(SWAY_CONF.format(home=home,
                                                     foot=tools["foot"] + "/bin/foot"))
    env = {"PATH": ":".join(f"{t}/bin" for t in tools.values()) + ":/run/current-system/sw/bin", "HOME": str(home),
           "USER": "demo", "LANG": "C.UTF-8", "XDG_RUNTIME_DIR": str(run), "XDG_CONFIG_HOME": str(home / ".config"),
           "XDG_DATA_HOME": str(home / "data"), "XDG_STATE_HOME": str(home / "state"), "XDG_CACHE_HOME": str(home / "cache"),
           "WLR_BACKENDS": "headless", "WLR_RENDERER": "pixman", "WLR_LIBINPUT_NO_DEVICES": "1"}
    try:
        owner_bus = os.environ.get("DBUS_SESSION_BUS_ADDRESS", "") or "none"   # compared, never used
        subprocess.run(["dbus-run-session", "--", sys.executable, "-I", __file__, "_inside", str(out), str(secs), nixi,
                        str(home / "sway.conf"), owner_bus], env=env, check=True, executable=tools["dbus"] + "/bin/dbus-run-session")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("desktop recording in", out / "desktop.mp4")


def _inside(out, secs, nixi, conf, owner_bus):
    """Runs under the private bus: start sway, prove isolation, start Nixi, record."""
    owner = [pwd.getpwuid(os.getuid()).pw_dir, f"/run/user/{os.getuid()}"]   # no owner path may reach the desktop
    env = dict(os.environ)
    procs = [subprocess.Popen(["sway", "-c", conf], env=env, stdout=subprocess.DEVNULL, stderr=open(Path(out) / "sway.log", "w"))]
    run = Path(env["XDG_RUNTIME_DIR"])
    try:
        for _ in range(60):
            socks = [p.name for p in run.glob("wayland-*") if not p.name.endswith(".lock")]
            if socks and list(run.glob("sway-ipc.*.sock")):
                break
            time.sleep(0.25)
        else:
            sys.exit("sway did not start")
        env.update(WAYLAND_DISPLAY=socks[0], SWAYSOCK=str(next(run.glob("sway-ipc.*.sock"))))
        # isolation, before anything is recorded
        bad = [k for k, v in env.items() if any(o in v for o in owner) and k != "PATH"]
        if bad or "DISPLAY" in env or "HYPRLAND_INSTANCE_SIGNATURE" in env:
            sys.exit(f"owner session leaks into the desktop: {bad}")
        if any(o in env["WAYLAND_DISPLAY"] + env["SWAYSOCK"] for o in owner):
            sys.exit("not the new compositor")
        # the bus is the fresh socket dbus-run-session made: only processes given this address can reach it,
        # so none of the owner's services are on it (services it starts are new processes of its own)
        addr = env.get("DBUS_SESSION_BUS_ADDRESS", "")
        if not addr.startswith("unix:path=/tmp/dbus-") or addr == owner_bus or any(o in addr for o in owner):
            sys.exit("not the private bus")
        seen = subprocess.run(["busctl", "--user", "call", "org.freedesktop.DBus", "/org/freedesktop/DBus",
                               "org.freedesktop.DBus", "GetId"], env=env, capture_output=True, text=True).stdout.split()
        if not seen:
            sys.exit("busctl does not reach the private bus")
        print("isolation ok:", env["WAYLAND_DISPLAY"], env["DBUS_SESSION_BUS_ADDRESS"].split(",")[0])
        procs.append(subprocess.Popen([nixi + "/bin/nixi-companion", "show"], env={**env, "GDK_BACKEND": "wayland"},
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        time.sleep(18)                                   # the server, the window and his first idle look
        rec = subprocess.Popen(["wf-recorder", "-y", "-o", "HEADLESS-1", "-r", "30", "-f", str(Path(out) / "desktop.mp4")],
                               env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(float(secs))
        rec.send_signal(2)
        rec.wait(20)
    finally:
        for p in reversed(procs):
            p.terminate()
        for p in procs:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["_inside"]:
        _inside(*args[1:])
    elif args[:1] == ["desktop"]:
        out = Path(args[1]) if len(args) > 1 else Path(tempfile.mkdtemp(prefix="nixi-desktop-out-"))
        out.mkdir(parents=True, exist_ok=True)
        desktop(out)
    elif args[:1] == ["scenes"]:
        out = Path(args[1]) if len(args) > 1 else Path(tempfile.mkdtemp(prefix="nixi-scenes-"))
        out.mkdir(parents=True, exist_ok=True)
        scenes(out)
    else:
        sys.exit(__doc__)
