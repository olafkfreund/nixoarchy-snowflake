"""Headless-Chromium page tests for Settings -> Voice turn_wait, stt_early, noise_escape and desktop timing (#198 steps 6, 10).

Stubs the server in-process so the page tests run independently of app/server.py. Starts headless Chromium only
through _browser.start_browser (--disable-gpu, #138/#184). Skipped without node and chromium."""
import http.server
import json
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

from _browser import start_browser

REPO = Path(__file__).resolve().parent.parent
PAGE = REPO / "app/static/index.html"
BROWSER = shutil.which("chromium") or shutil.which("chromium-browser")

_CDP_JS = r"""
const [port, url] = process.argv.slice(1);
const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(t.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let id = 0;
const pend = new Map();
ws.addEventListener("message", e => {
  const m = JSON.parse(e.data);
  if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
});
const send = (method, params = {}) => new Promise(r => {
  const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params }));
});
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async js => {
  const r = await send("Runtime.evaluate", { expression: `(async()=>{${js}})()`, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text);
  return r.result?.result?.value;
};
const view = (w, h) => send("Emulation.setDeviceMetricsOverride", {
  width: w, height: h, screenWidth: 1920, screenHeight: 1080, deviceScaleFactor: 1, mobile: false,
});

const exc = [];
ws.addEventListener("message", e => {
  const m = JSON.parse(e.data);
  if (m.method === "Runtime.exceptionThrown") {
    exc.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
  }
});

await send("Page.enable");
await send("Runtime.enable");
await view(700, 800);
await send("Page.navigate", { url });
let faint = "";                                      // the shared stylesheet arrives with the page (#301)
for (let i = 0; i < 40 && !faint; i++) { await sleep(100); faint = await ev("return getComputedStyle(document.documentElement).getPropertyValue('--faint').trim()").catch(() => ""); }
if (faint !== "#6e6e6e") throw new Error("style/nixi.css did not load: --faint is '" + faint + "'");

for (let i = 0; i < 60; i++) {
  const ready = await ev("return typeof settings==='function' && typeof send==='function' && !!(info && info.turn_wait)");
  if (ready) break;
  await sleep(100);
}

await ev("settings(true, 'voice'); return 1;");
await sleep(150);

const initial = await ev(`
  const row = document.querySelector('#turnWaitChips')?.closest('.row');
  const help = row?.querySelector('.h')?.textContent?.trim() || '';
  const chips = [...document.querySelectorAll('#turnWaitChips button')].map(b => [b.dataset.turnWait, b.textContent.trim(), b.classList.contains('on'), b.getAttribute('aria-pressed')]);
  const earlyRow = document.querySelector('#sttEarlyChips')?.closest('.row');
  const earlyHelp = earlyRow?.querySelector('.h')?.textContent?.trim() || '';
  const earlyChips = [...document.querySelectorAll('#sttEarlyChips button')].map(b => [b.dataset.sttEarly, b.textContent.trim(), b.classList.contains('on'), b.getAttribute('aria-pressed')]);
  const noiseEl = document.querySelector('#noiseEscapeSw');
  const noiseHelp = noiseEl?.closest('.tg')?.querySelector('small')?.textContent?.trim() || '';
  return { help, chips, earlyHelp, earlyChips, noiseExists: !!noiseEl, noiseChecked: !!noiseEl?.checked, noiseHelp };
`);

if (!initial.help) throw new Error("turn_wait row has no help line");
const expectedInit = [["relaxed", "Relaxed", false, "false"], ["normal", "Normal", true, "true"], ["quick", "Quick", false, "false"]];
if (JSON.stringify(initial.chips) !== JSON.stringify(expectedInit)) {
  throw new Error("unexpected initial turn_wait chips: " + JSON.stringify(initial.chips));
}
if (!initial.earlyHelp) throw new Error("stt_early row has no help line");
const expectedEarlyInit = [["auto", "Auto", true, "true"], ["on", "On", false, "false"], ["off", "Off", false, "false"]];
if (JSON.stringify(initial.earlyChips) !== JSON.stringify(expectedEarlyInit)) {
  throw new Error("unexpected initial stt_early chips: " + JSON.stringify(initial.earlyChips));
}
if (!initial.noiseExists) throw new Error("noise_escape switch missing");
if (initial.noiseChecked) throw new Error("noise_escape switch should start unchecked");
if (!initial.noiseHelp) throw new Error("noise_escape switch has no help line");

for (const val of ["relaxed", "quick", "normal"]) {
  await ev(`document.querySelector('#turnWaitChips button[data-turn-wait="${val}"]').click(); return 1;`);
  for (let i = 0; i < 40; i++) {
    const on = await ev(`return document.querySelector('#turnWaitChips button[data-turn-wait="${val}"]').classList.contains('on') && info.turn_wait === "${val}"`);
    if (on) break;
    await sleep(50);
  }
  const active = await ev(`return [...document.querySelectorAll('#turnWaitChips button.on')].map(b => b.dataset.turnWait)`);
  if (JSON.stringify(active) !== JSON.stringify([val])) {
    throw new Error(`expected active chip ${val}, got ${JSON.stringify(active)}`);
  }
}

for (const val of ["on", "off", "auto"]) {
  await ev(`document.querySelector('#sttEarlyChips button[data-stt-early="${val}"]').click(); return 1;`);
  for (let i = 0; i < 40; i++) {
    const on = await ev(`return document.querySelector('#sttEarlyChips button[data-stt-early="${val}"]').classList.contains('on') && info.stt_early === "${val}"`);
    if (on) break;
    await sleep(50);
  }
  const active = await ev(`return [...document.querySelectorAll('#sttEarlyChips button.on')].map(b => b.dataset.sttEarly)`);
  if (JSON.stringify(active) !== JSON.stringify([val])) {
    throw new Error(`expected active stt_early chip ${val}, got ${JSON.stringify(active)}`);
  }
}

for (const want of [true, false]) {
  await ev(`document.querySelector('#noiseEscapeSw').click(); return 1;`);
  for (let i = 0; i < 40; i++) {
    const ok = await ev(`return document.querySelector('#noiseEscapeSw').checked === ${want} && info.noise_escape === ${want}`);
    if (ok) break;
    await sleep(50);
  }
  const checked = await ev(`return document.querySelector('#noiseEscapeSw').checked`);
  if (checked !== want) {
    throw new Error(`expected noiseEscapeSw.checked=${want}, got ${checked}`);
  }
}

for (const [w, h] of [[440, 520], [700, 800]]) {
  await view(w, h);
  await sleep(100);
  const fit = await ev(`
    const bd = document.querySelector('#set .bd');
    const br = bd.getBoundingClientRect();
    const checks = ['#turnWaitChips', '#sttEarlyChips', '#noiseEscapeSw'].map(sel => {
      const el = document.querySelector(sel);
      const box = sel === '#noiseEscapeSw' ? el.closest('.row') : el;
      box.scrollIntoView({ block: 'nearest' });
      const r = box.getBoundingClientRect();
      return { sel, leftOk: r.left >= br.left - 1, rightOk: r.right <= br.right + 1, width: Math.round(r.width) };
    });
    return { overflow: bd.scrollWidth > bd.clientWidth + 1, checks };
  `);
  if (fit.overflow || fit.checks.some(c => !c.leftOk || !c.rightOk || c.width <= 0)) {
    throw new Error(`panel-voice fit failed at ${w}x${h}: ${JSON.stringify(fit)}`);
  }
}

await ev("settings(false); return 1;");
await ev("await send('no-desktop'); await timingWrite; return 1;");
await ev("await send('two-desktop'); await timingWrite; return 1;");

if (exc.length) throw new Error("uncaught page exceptions: " + exc.join(" | "));
ws.close();
"""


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
            time.sleep(0.2)
    return False


def _start_stub():
    page_bytes = PAGE.read_bytes()
    lock = threading.Lock()
    state = {
        "turn_wait": "normal",
        "stt_early": "auto",
        "noise_escape": False,
        "idle_mode": "off",
        "update_check": False,
        "tts_choice": "off",
        "voices": [],
        "whisper_model": "auto",
        "language": "en",
        "lang_active": "en",
        "size": 0.75,
        "bridge": True,
        "trust": "mechanic",
        "look": {},
    }
    settings_posts = []
    timing_posts = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, body, ctype="application/json", headers=None):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _json_body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n).decode()) if n else {}

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                return self._send(200, page_bytes, "text/html; charset=utf-8")
            if path == "/style/nixi.css":
                return self._send(200, (REPO / "app/static/style/nixi.css").read_bytes(), "text/css; charset=utf-8")
            if path == "/api/state":
                with lock:
                    return self._send(200, dict(state))
            if path == "/api/heard":
                return self._send(200, {"totals": {}})
            if path == "/api/location":
                return self._send(200, {"ok": False})
            if path == "/api/companion-plugins":
                return self._send(200, {"items": []})
            if path == "/api/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                return
            self._send(200, {})

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            body = self._json_body()
            if path == "/api/settings":
                with lock:
                    settings_posts.append(body)
                    state.update(body)
                    return self._send(200, dict(state))
            if path == "/api/request-timing":
                with lock:
                    timing_posts.append(body)
                return self._send(200, {"ok": True})
            if path == "/api/quick":
                return self._send(200, {"handled": False})
            if path == "/api/devices":
                return self._send(200, {"mics": []})
            if path == "/api/ask":
                prompt = body.get("prompt", "")
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("X-Nixi-Route", "claude")
                self.end_headers()

                def emit(ev):
                    self.wfile.write(f"data: {json.dumps(ev)}\n\n".encode())
                    self.wfile.flush()

                if prompt == "no-desktop":
                    emit({"t": "tool", "name": "click", "desktop": True, "status": "pending"})
                    emit({"t": "tool", "name": "click", "desktop": True, "status": "failed"})
                    emit({"t": "result", "text": "done"})
                elif prompt == "two-desktop":
                    emit({"t": "tool", "name": "click", "desktop": True, "status": "pending"})
                    time.sleep(0.03)
                    emit({"t": "tool", "name": "click", "desktop": True, "status": "completed"})
                    time.sleep(0.08)
                    emit({"t": "tool", "name": "type", "desktop": True, "status": "completed"})
                    emit({"t": "result", "text": "done"})
                else:
                    emit({"t": "result", "text": "ok"})
                return
            self._send(200, {})

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    return srv, settings_posts, timing_posts


@unittest.skipUnless(shutil.which("node") and BROWSER, "needs node and chromium")
class TurnSettingsFitTest(unittest.TestCase):
    def test_turn_wait_control_and_desktop_timing_stage(self):
        home = Path(tempfile.mkdtemp(prefix="nixi-turnfit-"))
        srv, settings_posts, timing_posts = _start_stub()
        port = srv.server_address[1]
        cdp = _free_port()
        browser = None
        try:
            browser = start_browser(BROWSER, cdp, home / "chromium")
            self.assertTrue(_wait(f"http://127.0.0.1:{cdp}/json/version"), "chromium did not start")
            r = subprocess.run(
                ["node", "--input-type=module", "-e", _CDP_JS, str(cdp), f"http://127.0.0.1:{port}/?native=1#t=stub"],
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

            turn_waits = [p["turn_wait"] for p in settings_posts if "turn_wait" in p]
            self.assertEqual(turn_waits, ["relaxed", "quick", "normal"])
            stt_earlies = [p["stt_early"] for p in settings_posts if "stt_early" in p]
            self.assertEqual(stt_earlies, ["on", "off", "auto"])
            noise_escapes = [p["noise_escape"] for p in settings_posts if "noise_escape" in p]
            self.assertEqual(noise_escapes, [True, False])

            by_req = {}
            for sample in timing_posts:
                by_req.setdefault(sample["request_id"], []).append(sample)
            self.assertEqual(len(by_req), 2, f"expected 2 timed requests, got {by_req}")
            req_ids = list(by_req.keys())
            first_samples, second_samples = by_req[req_ids[0]], by_req[req_ids[1]]

            self.assertTrue(all("desktop" not in s for s in first_samples),
                            f"pending/failed desktop events must not set desktop: {first_samples}")

            desktop_vals = [s["desktop"] for s in second_samples if "desktop" in s]
            self.assertTrue(desktop_vals, f"completed desktop event must publish desktop: {second_samples}")
            self.assertEqual(len(set(desktop_vals)), 1,
                             f"second completed desktop event must keep first time: {desktop_vals}")
            self.assertIsInstance(desktop_vals[0], int)
            self.assertGreaterEqual(desktop_vals[0], 0)
            self.assertNotIn("desktop", second_samples[0],
                             "begin sample must not include desktop before it is set")
        finally:
            if browser is not None:
                browser.terminate()
                try:
                    browser.wait(5)
                except subprocess.TimeoutExpired:
                    browser.kill()
            srv.shutdown()
            srv.server_close()
            shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
