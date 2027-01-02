"""Showcase recordings (#238): staged scenes of the real page, in a throwaway home with a headless, GPU-off Chromium.

    nix develop .#ci -c python3 docs/media/showcase.py scenes [OUT]
    nix develop .#ci -c python3 docs/media/showcase.py clip     # the README's clip, docs/media/clip.gif
    python3 docs/media/showcase.py desktop [OUT]      # Nixi on a disposable headless sway desktop

Writes the six character stills README lacks to docs/media/ and the eight scene videos to OUT (default: a new
temporary folder, printed): the videos are raw material for the promo, not repository files. Each scene checks
what it shows before it records; a failed check stops the run. Never the live desktop or the real config."""
import json
import pwd
import re
import signal
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from capture import LIVE, REPO, free_port, nixi_env, start_browser, wait  # noqa: E402
import os  # noqa: E402

SCENES = ["faces", "heynixi", "agents", "day", "quiet", "look", "plugins", "stop"]
FRAME_SCENES = ["coldopen", *SCENES, "incontrol", "fullcontrol"]   # revision 2/3: 2x, see-through, frame by frame


def scenes(out, only=""):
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
        frames = not only and os.environ.get("SHOWCASE_FRAMES") == "1"
        if frames:   # two made-up Omarchy themes the server's real theme hook can read (Nord values from the owner's theme)
            (home / "bin").mkdir()
            for name, pal in (("nord-v2", owner_palette()), ("dusk", DUSK)):
                d = home / ".config/omarchy/themes" / name
                d.mkdir(parents=True)
                (d / "colors.toml").write_text("".join(f'{k} = "{v}"\n' for k, v in pal.items()) + 'mode = "dark"\n')
            (home / "theme-name").write_text("nord-v2")
            (home / "bin/omarchy").write_text(f"#!/bin/sh\n[ \"$1 $2\" = 'theme current' ] && cat {home}/theme-name\n")
            (home / "bin/omarchy").chmod(0o755)
            env["PATH"] = f"{home}/bin:{env['PATH']}"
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
        rtj = json.loads(rt.read_text())
        url = f"http://127.0.0.1:{port}/#t={rtj['token']}"
        node_env = {**env, "SHOWCASE_ONLY": only, "SHOWCASE_FRAMES": "1" if frames else "", "SHOWCASE_PORT": str(port),
                    "SHOWCASE_TOOL_TOKEN": rtj["tool_token"], "SHOWCASE_THEME_FILE": str(home / "theme-name")}
        subprocess.run(["node", str(Path(__file__).with_name("showcase.mjs")), str(cdp), url,
                        str(Path(__file__).parent), str(out)], check=True, env=node_env)
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        shutil.rmtree(home, ignore_errors=True)
    missing = [s for s in ([only] if only else FRAME_SCENES if frames else SCENES) if not (out / f"{s}.{'webm' if frames else 'mp4'}").exists()]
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


def clip():
    """The README's clip: one scene, as a GIF (GitHub shows no video file from the repository in a README)."""
    with tempfile.TemporaryDirectory(prefix="nixi-clip-") as tmp:
        scenes(Path(tmp), "clip")
        gif = Path(__file__).with_name("clip.gif")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{tmp}/clip.mp4", "-vf", "fps=10,scale=600:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=64:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle",
                        str(gif)], check=True)
        print("wrote", gif, f"{gif.stat().st_size / 1e6:.1f} MB")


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


# ---------------------------------------------------------------- revision 2: the themed desktop (plan step 8)
HEXRE = re.compile(r"#[0-9a-f]{6}")
THEME_KEYS2 = ("accent", "background", "darker_background", "lighter_background", "foreground", "bright_foreground",
               "muted", "selection", "dark_foreground", "blue", "cyan", "red", "green", "yellow", "magenta")
FONT = "JetBrainsMono Nerd Font"                       # the nixarchy tree's terminal font (config/foot)
DUSK = {"accent": "#e0a458", "background": "#2a1f22", "darker_background": "#1b1416", "lighter_background": "#3a2a2a",
        "foreground": "#f2e9e1", "bright_foreground": "#fff8f0", "muted": "#6b5552", "selection": "#4a3634",
        "dark_foreground": "#d1708a", "blue": "#c99a6b", "cyan": "#e0a458", "red": "#d1708a", "green": "#b8c47a",
        "yellow": "#f0c674", "magenta": "#c48ab0"}       # made up for the theme switch


def owner_palette():
    """Only validated #rrggbb values from the owner's current Omarchy theme: no file is copied (plan step 8)."""
    import tomllib
    name = subprocess.run(["omarchy", "theme", "current"], capture_output=True, text=True, timeout=5).stdout.strip()
    name = name.lower().replace(" ", "-")
    if not re.fullmatch(r"[a-z0-9-]{1,40}", name):
        sys.exit("theme name not usable")
    t = tomllib.loads((Path.home() / ".config/omarchy/themes" / name / "colors.toml").read_text())
    pal = {k: str(t[k]).lower() for k in THEME_KEYS2 if isinstance(t.get(k), str) and HEXRE.fullmatch(str(t[k]).lower())}
    if set(pal) != set(THEME_KEYS2):
        sys.exit(f"theme lacks {sorted(set(THEME_KEYS2) - set(pal))}")
    return pal


def bar_css(c):
    return (f"* {{ font-family: '{FONT}'; font-size: 13px; min-height: 0; }}\n"
            f"window#waybar {{ background: {c['darker_background']}; color: {c['foreground']}; }}\n"
            f"#workspaces button {{ color: {c['muted']}; padding: 0 6px; border: none; border-radius: 0; }}\n"
            f"#workspaces button.focused {{ color: {c['bright_foreground']}; background: {c['lighter_background']}; }}\n"
            f"#clock {{ color: {c['foreground']}; }}\n"
            f"#custom-icons {{ color: {c['foreground']}; padding: 0 10px; }}\n")


def foot_colors(c):
    pairs = [c["darker_background"], c["red"], c["green"], c["yellow"], c["blue"], c["magenta"], c["cyan"], c["foreground"]]
    out = f"alpha=0.88\nbackground={c['background'][1:]}\nforeground={c['foreground'][1:]}\n"
    out += "".join(f"regular{i}={v[1:]}\nbright{i}={v[1:]}\n" for i, v in enumerate(pairs))
    return out


def sway_colors(c):
    return [f"client.focused {c['accent']} {c['accent']} {c['darker_background']} {c['accent']} {c['accent']}",
            f"client.unfocused {c['muted']} {c['background']} {c['foreground']} {c['muted']} {c['muted']}",
            f"client.focused_inactive {c['muted']} {c['background']} {c['foreground']} {c['muted']} {c['muted']}"]


def _safe(path, home):
    """Generated inputs only: no CSS import, no url(), no absolute path outside the throwaway home (Codex r3 F1)."""
    text = Path(path).read_text()
    if re.search(r"@import|url\(", text):
        sys.exit(f"{path}: an import or url() in a staged input")
    if any(not m.startswith(str(home)) for m in re.findall(r"(?:^|(?<=[\s\"'=(:]))/[A-Za-z][^\s\"');]*", text, re.M)):
        sys.exit(f"{path}: an absolute path outside the throwaway home in a staged input")


def themed(out, take):
    nixi = _tool("path:" + str(REPO))
    tools = {t: _tool(f"nixpkgs#{t}") for t in ("sway", "foot", "waybar", "wf-recorder", "libfaketime", "dbus", "bat", "git")}
    walls = Path(__file__).resolve().parent / "promo" / "wallpapers"
    nord = owner_palette()
    root = Path(tempfile.mkdtemp(prefix="nixi-themed-"))
    home, run = root / "home", root / "run"
    sample = home / "work/sample-app"
    for d in (home / ".config/nixi-companion", home / ".config/foot", home / ".local/share/applications", home / "bin", sample, run):
        d.mkdir(parents=True, exist_ok=True)
    run.chmod(0o700)
    for name, pal in (("nord-v2", nord), ("dusk", DUSK)):          # two themes the stub `omarchy` resolves
        d = home / ".config/omarchy/themes" / name
        d.mkdir(parents=True)
        (d / "colors.toml").write_text("".join(f'{k} = "{v}"\n' for k, v in pal.items()) + 'mode = "dark"\n')
        (home / f"bar-{name}.css").write_text(bar_css(pal))
    (home / "theme-name").write_text("nord-v2")
    (home / "bin/omarchy").write_text(f"#!/bin/sh\n# stub: the throwaway home's two made-up themes\n"
                                      f"case \"$1 $2\" in 'theme current') cat {home}/theme-name;;"
                                      f" 'theme dir') echo {home}/.config/omarchy/themes/$3;; esac\n")
    (home / "bin/omarchy").chmod(0o755)
    (home / "waybar.css").write_text(bar_css(nord))
    (home / "waybar.json").write_text(json.dumps({"layer": "top", "position": "top", "height": 26, "reload_style_on_change": True,
        "modules-left": ["sway/workspaces"], "modules-center": ["clock"], "modules-right": ["custom/icons"],
        "clock": {"format": "{:%A %H:%M}"}, "custom/icons": {"format": "\uf293  \uf1eb  \uf028  \uf240"},
        "sway/workspaces": {"persistent-workspaces": {"1": [], "2": [], "3": [], "4": [], "5": []}}}))
    bar = home / "bar.sh"
    bar.write_text(f"#!/bin/sh\nexport LD_PRELOAD={tools['libfaketime']}/lib/libfaketime.so.1 FAKETIME='@2026-12-22 10:00:00'\n"
                   f"exec {tools['waybar']}/bin/waybar -c {home}/waybar.json -s {home}/waybar.css\n")
    bar.chmod(0o755)
    (home / ".config/foot/foot.ini").write_text(f"font={FONT}:size=15\npad=22x18\n[colors-dark]\n{foot_colors(nord)}"
                                                f"[colors-light]\n{foot_colors(DUSK)}")
    for f in ("waybar.css", "bar-nord-v2.css", "bar-dusk.css", ".config/foot/foot.ini"):
        _safe(home / f, home)
    files = {"README.md": "# sample-app\n\nA small demo service.\n",
             "app.py": "from dataclasses import dataclass\nfrom datetime import date\n\n\n@dataclass\nclass Booking:\n"
                       "    guest: str\n    day: date\n    nights: int = 1\n\n    def checkout(self) -> date:\n"
                       "        return date.fromordinal(self.day.toordinal() + self.nights)\n\n\n"
                       "def parse_day(text: str) -> date:\n    \"\"\"Accepts 2026-12-24 and 24.12.2026.\"\"\"\n"
                       "    if \".\" in text:\n        d, m, y = text.split(\".\")\n        return date(int(y), int(m), int(d))\n"
                       "    return date.fromisoformat(text)\n",
             "test_app.py": "from app import Booking, parse_day\n\n\ndef test_dotted():\n    assert parse_day('24.12.2026').day == 24\n"}
    for f, body in files.items():
        (sample / f).write_text(body)
    genv = {"HOME": str(home), "GIT_AUTHOR_NAME": "demo", "GIT_AUTHOR_EMAIL": "demo@example.invalid",
            "GIT_COMMITTER_NAME": "demo", "GIT_COMMITTER_EMAIL": "demo@example.invalid", "PATH": tools["git"] + "/bin",
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_DATE": "2026-12-22T09:00:00", "GIT_COMMITTER_DATE": "2026-12-22T09:00:00"}
    git = lambda *a: subprocess.run(["git", "-C", str(sample), *a], env=genv, check=True, capture_output=True)
    git("init", "-q", "-b", "main")
    for msg in ("first cut of the booking service", "parse dotted dates", "checkout date from nights", "tests for parse_day"):
        git("add", "-A"); git("commit", "-q", "--allow-empty", "-m", msg)
    (home / "shrc").write_text("PS1='demo@nixarchy ~/sample-app ❯ '\n")
    (home / "tests.txt").write_text("demo@nixarchy ~/sample-app ❯ pytest -q\n........                                   [100%]\n"
                                    "8 passed in 0.41s\ndemo@nixarchy ~/sample-app ❯ nix flake check\nall checks passed\n")
    (home / ".local/share/applications/terminal.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Terminal\n"
        f"Exec={tools['foot']}/bin/foot --app-id demo-terminal -D {sample} env ENV={home}/shrc sh -i\n")
    look = {"character": "skull"}
    (home / ".config/nixi-companion/config.json").write_text(json.dumps({"port": free_port(), "update_check": False,
        "wake_word": False, "listen_on_show": False, "barge_in": False, "follow_up": 0, "stt_prewarm": False, "tts": "off",
        "look": look}))
    foot = tools["foot"] + "/bin/foot"
    conf = [f"output HEADLESS-1 resolution 1920x1080 bg {walls / 'nord.png'} fill",
            f"font pango:{FONT} 10", "default_border pixel 2", "default_floating_border pixel 2", "gaps inner 14", "gaps outer 28",
            *sway_colors(nord), "bar {", f"    swaybar_command {bar}", "}", "workspace 1",
            'for_window [app_id="demo-notes"] floating enable, resize set 1000 560, move position center',
            'for_window [app_id="demo-terminal"] floating enable, resize set 900 520, move position 140 420']
    (home / "windows.json").write_text(json.dumps({
        "editor": f"{foot} --app-id demo-editor -D {sample} sh -c '{tools['bat']}/bin/bat --theme=ansi --paging=never"
                  f" --style=numbers,header app.py; exec sleep 3600'",
        "tests": f"{foot} --app-id demo-tests -D {sample} env ENV={home}/shrc sh -i -c 'cat {home}/tests.txt; exec env ENV={home}/shrc sh -i'",
        "log": f"{foot} --app-id demo-log -D {sample} sh -c '{tools['git']}/bin/git -c color.ui=always log --graph"
               f" --oneline --decorate; exec sleep 3600'"}))
    (home / "sway.conf").write_text("\n".join(conf) + "\n")
    env = {"PATH": f"{home}/bin:" + ":".join(f"{t}/bin" for t in tools.values()) + ":/run/current-system/sw/bin",
           "HOME": str(home), "USER": "demo", "LANG": "C.UTF-8", "XDG_RUNTIME_DIR": str(run),
           "XDG_CONFIG_HOME": str(home / ".config"), "XDG_DATA_HOME": str(home / ".local/share"),
           "XDG_STATE_HOME": str(home / ".local/state"), "XDG_CACHE_HOME": str(home / ".cache"),
           "WLR_BACKENDS": "headless", "WLR_RENDERER": "pixman", "WLR_LIBINPUT_NO_DEVICES": "1"}
    try:
        owner_bus = os.environ.get("DBUS_SESSION_BUS_ADDRESS", "") or "none"   # compared, never used
        subprocess.run(["dbus-run-session", "--", sys.executable, "-I", __file__, "_themed", str(out), take, nixi,
                        str(home / "sway.conf"), owner_bus, str(walls)], env=env, check=True,
                       executable=tools["dbus"] + "/bin/dbus-run-session")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print(f"{take} take in", out / f"{take}.mp4")


def _themed(out, take, nixi, conf, owner_bus, walls):
    """Under the private bus: sway, the isolation checks, then the take's timeline, logged to <take>.beats.json."""
    owner = [pwd.getpwuid(os.getuid()).pw_dir, f"/run/user/{os.getuid()}"]
    env = dict(os.environ)
    home = Path(env["HOME"])
    out = Path(out)
    procs = [subprocess.Popen(["sway", "-c", conf], env=env, stdout=subprocess.DEVNULL, stderr=open(out / f"{take}.sway.log", "w"))]
    run = Path(env["XDG_RUNTIME_DIR"])
    beats, t0 = [], None

    def beat(name, **kw):
        beats.append({"t": round(time.monotonic() - t0, 2), "beat": name, **kw})
        print(f"  {beats[-1]['t']:6.2f}s {name}")

    def sway(*cmd):
        return subprocess.run(["swaymsg", *cmd], env=env, capture_output=True, text=True)

    def tree_ids():
        t = json.loads(sway("-t", "get_tree").stdout or "{}")
        ids, stack = [], [t]
        while stack:
            n = stack.pop()
            if n.get("app_id"):
                ids.append(n["app_id"])
            stack += n.get("nodes", []) + n.get("floating_nodes", [])
        return ids

    def foots(sig):
        for pid in subprocess.run(["pgrep", "-x", "foot"], capture_output=True, text=True).stdout.split():
            if Path(f"/proc/{pid}/environ").exists() and str(run).encode() in Path(f"/proc/{pid}/environ").read_bytes():
                os.kill(int(pid), sig)                   # only this desktop's terminals

    def theme(name, pal_css, wall, colors):
        (home / "theme-name").write_text(name)
        (home / "waybar.css").write_text((home / pal_css).read_text())
        sway("output", "*", "bg", f"{walls}/{wall}", "fill")
        for line in colors:
            sway(*line.split())
        foots(signal.SIGUSR2 if name == "dusk" else signal.SIGUSR1)
        subprocess.run(["nixi-companion", "theme-changed"], env=env, capture_output=True, timeout=10)

    try:
        for _ in range(60):
            socks = [p.name for p in run.glob("wayland-*") if not p.name.endswith(".lock")]
            if socks and list(run.glob("sway-ipc.*.sock")):
                break
            time.sleep(0.25)
        else:
            sys.exit("sway did not start")
        env.update(WAYLAND_DISPLAY=socks[0], SWAYSOCK=str(next(run.glob("sway-ipc.*.sock"))))
        bad = [k for k, v in env.items() if any(o in v for o in owner) and k != "PATH"]
        if bad or "DISPLAY" in env or "HYPRLAND_INSTANCE_SIGNATURE" in env:
            sys.exit(f"owner session leaks into the desktop: {bad}")
        if any(o in env["WAYLAND_DISPLAY"] + env["SWAYSOCK"] for o in owner):
            sys.exit("not the new compositor")
        addr = env.get("DBUS_SESSION_BUS_ADDRESS", "")
        if not addr.startswith("unix:path=/tmp/dbus-") or addr == owner_bus or any(o in addr for o in owner):
            sys.exit("not the private bus")
        print("isolation ok:", env["WAYLAND_DISPLAY"])
        nixi_bin = Path(nixi) / "bin"
        env["PATH"] = f"{nixi_bin}:{env['PATH']}"
        dusk_colors, nord_colors = sway_colors(DUSK), sway_colors(_pal(home, "nord-v2"))
        win = json.loads((home / "windows.json").read_text())

        def wait_app(app):
            for _ in range(40):
                if app in tree_ids():
                    return
                time.sleep(0.25)
            sys.exit(f"{app} did not map")
        sway("exec", win["editor"]); wait_app("demo-editor")
        sway("splith"); sway("exec", win["tests"]); wait_app("demo-tests")
        sway("[app_id=\"demo-tests\"]", "splitv"); sway("exec", win["log"]); wait_app("demo-log")
        sway("[app_id=\"demo-editor\"]", "resize", "set", "width", "56", "ppt")
        if take == "native":
            procs.append(subprocess.Popen(["nixi-companion", "show"], env={**env, "GDK_BACKEND": "wayland"},
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            time.sleep(18)
            (out / "native.tree.json").write_text(json.dumps(tree_ids()))
        else:
            time.sleep(9)                                # waybar is up before the first frame
        rec = subprocess.Popen(["wf-recorder", "-y", "-D", "-o", "HEADLESS-1", "-r", "30", "-f", str(out / f"{take}.mp4")],
                               env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.0)
        t0 = time.monotonic()
        beat("start")
        if take == "native":
            nid = next((a for a in tree_ids() if "nixi" in a.lower()), None)
            beat("nixi", app_id=nid)
            for x, y in ((1300, 560), (1340, 540), (1380, 560), (1360, 600), (1320, 580)):
                if nid:
                    sway(f"[app_id=\"{nid}\"]", "move", "position", str(x), str(y))
                time.sleep(1.6)
            rt = json.loads((home / ".local/share/nixi-companion/runtime.json").read_text())
            req = urllib.request.Request(f"http://127.0.0.1:{rt['port']}/api/quick", data=json.dumps({"text": "open the terminal"}).encode(),
                                         headers={"Content-Type": "application/json", "X-Nixi-Token": rt["token"]})
            r = json.loads(urllib.request.urlopen(req, timeout=10).read() or b"{}")
            beat("open the terminal", opened=r.get("opened") is True)
            if r.get("opened") is not True:
                sys.exit(f"the quick path did not open it: {sorted(r)}")
            for _ in range(40):
                if "demo-terminal" in tree_ids():
                    break
                time.sleep(0.25)
            else:
                sys.exit("no demo-terminal window mapped")
            beat("terminal mapped")
            time.sleep(6)
            theme("dusk", "bar-dusk.css", "dusk.png", dusk_colors)
            beat("theme dusk")
            time.sleep(8)
            theme("nord-v2", "bar-nord-v2.css", "nord.png", nord_colors)
            beat("theme nord")
            time.sleep(6)
        else:
            time.sleep(10)
            sway("exec", f"foot -o colors-dark.alpha=0.97 -o colors-light.alpha=0.97 --app-id demo-notes -D {home}/work/sample-app sh -c 'cat README.md; exec env ENV={home}/shrc sh -i'")
            beat("agent opens an app")
            time.sleep(4)
            sway("[app_id=\"demo-notes\"]", "move", "position", "260", "380")
            beat("agent moves a window")
            time.sleep(4)
            theme("dusk", "bar-dusk.css", "dusk.png", dusk_colors)
            beat("agent switches the theme")
            time.sleep(6)
            sway("gaps", "inner", "all", "set", "20")
            beat("agent flips a setting (gaps)")
            time.sleep(5)
            sway("gaps", "inner", "all", "set", "8")
            theme("nord-v2", "bar-nord-v2.css", "nord.png", nord_colors)
            beat("control back")
            time.sleep(10)
        beat("end")
        rec.send_signal(2)
        rec.wait(180)                                    # pixman: the encoder catches up after the take
        (out / f"{take}.beats.json").write_text(json.dumps(beats, indent=1))
    finally:
        for p in reversed(procs):
            p.terminate()
        for p in procs:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()


def _pal(home, name):
    import tomllib
    return {k: v for k, v in tomllib.loads((home / ".config/omarchy/themes" / name / "colors.toml").read_text()).items()
            if k != "mode"}


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["_inside"]:
        _inside(*args[1:])
    elif args[:1] == ["_themed"]:
        _themed(*args[1:])
    elif args[:1] == ["themed"]:
        out = Path(args[2]) if len(args) > 2 else Path(tempfile.mkdtemp(prefix="nixi-themed-out-"))
        out.mkdir(parents=True, exist_ok=True)
        themed(out, args[1])
    elif args[:1] == ["desktop"]:
        out = Path(args[1]) if len(args) > 1 else Path(tempfile.mkdtemp(prefix="nixi-desktop-out-"))
        out.mkdir(parents=True, exist_ok=True)
        desktop(out)
    elif args[:1] == ["clip"]:
        clip()
    elif args[:1] == ["scenes"]:
        out = Path(args[1]) if len(args) > 1 else Path(tempfile.mkdtemp(prefix="nixi-scenes-"))
        out.mkdir(parents=True, exist_ok=True)
        scenes(out)
    else:
        sys.exit(__doc__)
