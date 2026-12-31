"""Photograph every surface of Nixi with made-up data, on this tree and on another one (#301).

    nix develop .#ci -c python3 -B app/static/style/gallery.py <out-folder> [--base origin/main] [--same] [surface ...]

Writes <out>/after/*.png, <out>/before/*.png and <out>/index.html, the pairs side by side. Exit 1 when a pair is missing,
or with --same when a picture differs.
A throwaway home and headless Chromium without a GPU, like the tests: never the live Nixi, never the desktop."""
import argparse
import contextlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "tests"))
import nixi_env  # noqa: E402
from _browser import start_browser  # noqa: E402

LIVE = {"WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "HYPRLAND_INSTANCE_SIGNATURE"}   # the owner's session
THEMES = ("dark", "light")
SPLIT = min(4, max(1, (os.cpu_count() or 1) // 12))          # browsers for each tree and theme, at once


def _port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait(url, secs=40):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        with contextlib.suppress(OSError):
            urllib.request.urlopen(url, timeout=1).read()
            return
        time.sleep(0.2)
    raise RuntimeError("chromium or the server did not start")


@contextlib.contextmanager
def page(tree=REPO):
    """Nixi's server from `tree` and a browser; yields the browser's port and the page's address."""
    home, procs = Path(tempfile.mkdtemp(prefix="nixi-style-")), []
    try:
        cdp, port = _port(), _port()
        env = {k: v for k, v in os.environ.items() if k not in LIVE}
        env.update(HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"), XDG_DATA_HOME=str(home / "data"),
                   XDG_STATE_HOME=str(home / "state"), XDG_CACHE_HOME=str(home / "cache"))
        for d in (".config/nixi-companion", "data", "state", "cache"):
            (home / d).mkdir(parents=True, exist_ok=True)
        (home / ".config/nixi-companion/config.json").write_text(json.dumps(
            {"port": port, "update_check": False, "wake_word": False, "listen_on_show": False, "barge_in": False,
             "follow_up": 0, "stt_prewarm": False, "tts": "off", "idle_mode": "off"}))
        env = nixi_env.server_env(env, home)
        procs.append(start_browser(shutil.which("chromium") or shutil.which("chromium-browser"), cdp, home / "chromium", env=env))
        procs.append(subprocess.Popen([sys.executable, str(tree / "app/server.py")], env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        _wait(f"http://127.0.0.1:{cdp}/json/version")
        _wait(f"http://127.0.0.1:{port}/")
        rt = home / "data/nixi-companion/runtime.json"       # this throwaway server's own token
        for _ in range(40):
            if rt.exists():
                break
            time.sleep(0.25)
        yield cdp, f"http://127.0.0.1:{port}/#t={json.loads(rt.read_text())['token']}"
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        shutil.rmtree(home, ignore_errors=True)


def shoot(tree, out, theme, names):
    out.mkdir(parents=True, exist_ok=True)
    with page(tree) as (cdp, url):
        r = subprocess.run(["node", str(HERE / "gallery.mjs"), str(cdp), url, str(out), theme, *names],
                           capture_output=True, text=True, timeout=300)
    return r.stdout + r.stderr


def pixels(path):
    """(width, height, bytes) of a screenshot: an 8-bit PNG without interlacing, which is all Chromium writes."""
    data, at, idat = path.read_bytes(), 8, b""
    while at < len(data):
        n, kind = int.from_bytes(data[at:at + 4]), data[at + 4:at + 8]
        body, at = data[at + 8:at + 8 + n], at + 12 + n
        if kind == b"IHDR":
            w, h, bpp = int.from_bytes(body[:4]), int.from_bytes(body[4:8]), {2: 3, 6: 4}[body[9]]
        elif kind == b"IDAT":
            idat += body
    raw, line, out = zlib.decompress(idat), w * bpp, bytearray()
    prev = bytearray(line)
    for y in range(h):
        f, row = raw[y * (line + 1)], bytearray(raw[y * (line + 1) + 1:(y + 1) * (line + 1)])
        for i in range(line) if f else ():
            a, b, c = row[i - bpp] if i >= bpp else 0, prev[i], prev[i - bpp] if i >= bpp else 0
            row[i] = (row[i] + (0, a, b, (a + b) // 2, min((abs(b - c), 0, a), (abs(a - c), 1, b), (abs(a + b - 2 * c), 2, c))[2])[f]) & 255
        out += row
        prev = row
    return w, h, bytes(out)


def same(a, b):
    """The same picture: no colour differs by more than 8 of 255, as in the character tests. Drawing is not exact to the level."""
    if a.read_bytes() == b.read_bytes():
        return True
    (w, h, x), (w2, h2, y) = pixels(a), pixels(b)
    return (w, h, len(x)) == (w2, h2, len(y)) and all(abs(p - q) <= 8 for p, q in zip(x, y))


def sheet(out):
    """index.html with the pairs; returns (pairs that differ, pictures without a partner)."""
    old, new = ({p.name for p in (out / d).glob("*.png")} for d in ("before", "after"))
    changed = sorted(n for n in old & new if not same(out / "before" / n, out / "after" / n))
    alone = sorted(old ^ new)
    rows = [f"<h2>{n[:-4]}{'' if n in changed or n in alone else ' (the same)'}</h2><div>" + "".join(
        f'<figure><img src="{d}/{n}"><figcaption>{d}</figcaption></figure>' for d, have in (("before", old), ("after", new)) if n in have)
        + "</div>" for n in [*changed, *alone, *sorted((old & new) - set(changed))]]
    (out / "index.html").write_text('<!doctype html><meta charset="utf-8"><title>Nixi: before and after</title><style>body{font:14px sans-serif;'
                                    'margin:24px}div{display:flex;gap:16px;align-items:start}figure{margin:0}</style>' + "\n".join(rows))
    return changed, alone


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--same", action="store_true", help="nothing may look different")
    ap.add_argument("names", nargs="*", metavar="surface")
    a = ap.parse_args()
    known = json.loads(subprocess.run(["node", "--input-type=module", "-e", f"import {{SURFACES}} from {json.dumps((HERE / 'gallery.mjs').as_uri())}; "
                                       "console.log(JSON.stringify(Object.fromEntries(Object.entries(SURFACES).map(([k,s])=>[k,!!s.new]))))"],
                                      check=True, capture_output=True, text=True).stdout)
    names = a.names or list(known)
    for d in ("before", "after"):                            # old pictures would hide a missing one
        for p in (a.out / d).glob("*.png"):
            p.unlink()
    with tempfile.TemporaryDirectory(prefix="nixi-style-base-") as t, ThreadPoolExecutor(4 * SPLIT) as pool:
        tar = subprocess.run(["git", "archive", a.base, "app"], cwd=REPO, check=True, capture_output=True).stdout
        subprocess.run(["tar", "x", "-C", t], input=tar, check=True)
        logs = list(pool.map(lambda j: shoot(*j), [
            (tree, a.out / d, th, names[i::SPLIT]) for tree, d in ((Path(t), "before"), (REPO, "after"))
            for th in THEMES for i in range(SPLIT) if names[i::SPLIT]]))
    print("".join(logs), end="")
    changed, alone = sheet(a.out)
    print(f"{len(list((a.out / 'after').glob('*.png')))} pictures, {len(changed)} changed: {', '.join(n[:-4] for n in changed) or 'none'}")
    want = {f"{n}-{th}.png" for n in names for th in THEMES}
    lost = sorted(want - {p.name for p in (a.out / "after").glob("*.png")} | {n for n in alone if not known[n.rsplit('-', 1)[0]]})
    if lost:
        print("no pair:", ", ".join(lost))
    return 1 if lost or (a.same and changed) else 0


if __name__ == "__main__":
    sys.exit(main())
