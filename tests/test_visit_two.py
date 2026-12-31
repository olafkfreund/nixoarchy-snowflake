"""Two Nixis and one door on one computer (#291): a whole visit, off for one machine, held, its Nixi stopped, everything stopped.

Each has its own home, runtime folder, port and socket folder, and voices that make no sound."""
import json
import os
import pwd
import queue
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

import nixi_env

REPO = Path(__file__).resolve().parent.parent
KEY = "a-key-for-these-two-0123456789"
# The real server, except: loopback counts as the tailnet, a file says when to hold, and a voice writes down what it was asked to say.
RUNNER = """
import io, ipaddress, json, os, sys, wave
from pathlib import Path
sys.path.insert(0, sys.argv.pop(1))
import peers
peers._RANGES = (ipaddress.ip_network("127.0.0.0/8"),)
import server
home = Path(os.environ["HOME"])
server.held_reason = lambda: "meeting" if (home / "hold").exists() else None
server.Desk.locked = staticmethod(lambda: "lock-session" in Path(os.environ["NIXI_COMMAND_LOG"]).read_text())      # (locked once it was asked to)
server.tts_engine = lambda local=False: "piper"
server.voice_ok = lambda name: True
def synth(text, engine=None, local=False, preset=None):
    with open(home / "spoken", "a") as f:
        f.write(json.dumps([text, preset and preset["label"]]) + "\\n")
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050); w.writeframes(b"\\0\\0" * 2205)
    return out.getvalue(), 1.0
server.synth = synth
server.main()
"""


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Nixi:
    def __init__(self, tmp, name, peers=(), **config):
        self.name, self.home, self.port, self.events = name, tmp / name, _free_port(), queue.Queue()
        for d in (".config/nixi-companion", "data", "state", "run/visit"):
            (self.home / d).mkdir(parents=True, mode=0o700)
        (self.home / ".config/nixi-companion/config.json").write_text(json.dumps(
            {"port": self.port, "update_check": False, "wake_word": False, "stt_prewarm": False, **config}))
        (self.home / ".config/nixi-companion/peers.json").write_text(json.dumps({"peers": list(peers)}))
        env = nixi_env.server_env(dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.home / ".config"), PYTHONDONTWRITEBYTECODE="1",
                                       XDG_DATA_HOME=str(self.home / "data"), XDG_STATE_HOME=str(self.home / "state")), self.home)
        self.env, self.started = env, Path(env["NIXI_COMMAND_LOG"])
        self.started.touch()
        self.start()

    def start(self):
        self.log = open(self.home / "log", "a")
        self.proc = subprocess.Popen([sys.executable, "-c", RUNNER, str(REPO / "app")], env=self.env, stdout=self.log, stderr=self.log)

    def ready(self):
        runtime, end = self.home / "data/nixi-companion/runtime.json", time.monotonic() + 40
        while time.monotonic() < end and self.proc.poll() is None:
            try:
                self.token = json.loads(runtime.read_text())["token"]
                stream = self.post("/api/events", timeout=None)
                break
            except (OSError, ValueError, KeyError):
                time.sleep(0.1)
        else:
            raise AssertionError(f"{self.name} did not start:\n" + (self.home / "log").read_text()[-2000:])

        def read():
            try:
                for line in stream:
                    if line.startswith(b"data:"):
                        ev = json.loads(line[5:])
                        if ev.get("t") in ("visit", "visited", "visit_end", "visit_ask", "visit_ask_gone"):
                            self.events.put(ev)
            except (OSError, ValueError, AttributeError):
                pass
        threading.Thread(target=read, daemon=True).start()

    def post(self, path, body=None, timeout=15, **headers):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", json.dumps(body or {}).encode(),
                                   {"Content-Type": "application/json", "X-Nixi-Token": self.token, **headers})
        return urllib.request.urlopen(r, timeout=timeout)

    def spoken(self):
        p = self.home / "spoken"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(8)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.log.close()


class Two(unittest.TestCase):
    peer, door_args = {}, ()                  # what test_visit_two_commands adds to both sides

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nixi-two-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        keys, door = self.tmp / "keys", _free_port()
        keys.mkdir()
        (keys / "p620").write_text(KEY)
        (keys / "p620.command").write_text(KEY[::-1])
        razer = {"name": "razer", "address": "127.0.0.1", "port": _free_port(), "visit_port": door, "visit_key_file": str(keys / "p620"), **{k: v.format(keys=keys) for k, v in self.peer.items()}}
        self.razer = Nixi(self.tmp, "razer", visits_on=True, look={"character": "skull", "pupL": "#ff7a3d"})
        self.addCleanup(self.razer.stop)
        self.p620 = Nixi(self.tmp, "p620", [razer], visits_on=True, look={"character": "moth"})
        self.addCleanup(self.p620.stop)
        self.door = subprocess.Popen([sys.executable, "-B", str(REPO / "app/visit_serve.py"), "--address", "127.0.0.1", "--port", str(door), "--caller", "p620=127.0.0.1",
                                      "--user", pwd.getpwuid(os.getuid()).pw_name, "--desk", str(self.razer.home / "run/visit"), *self.door_args],
                                     env=dict(os.environ, CREDENTIALS_DIRECTORY=str(keys)), stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (self.door.terminate(), self.door.wait()))
        self.razer.ready()
        self.p620.ready()
        end = time.monotonic() + 10
        while not (self.razer.home / "run/visit/nixi.sock").exists() and time.monotonic() < end:
            time.sleep(0.05)
        self.asked = 0.0

    def visit(self, text):
        time.sleep(max(0, self.asked + 2.1 - time.monotonic()))              # (the door takes one question every two seconds)
        self.asked, vid = time.monotonic(), f"v{time.monotonic_ns()}"
        r = json.loads(self.p620.post("/api/quick", {"text": text, "request_id": vid}).read())
        self.assertEqual((r["visit"]["machine"], r["visit"]["call"], "say" in r), ("razer", "Razer?", False))
        ev = self.p620.events.get(timeout=6)
        self.assertEqual((ev["t"], ev["id"]), ("visit", r["visit"]["id"]))
        return ev

    def nothing(self, nixi, secs=0.6):
        with self.assertRaises(queue.Empty):
            self.fail(nixi.events.get(timeout=secs))


class TwoNixis(Two):
    def test_a_day_of_visits(self):
        p620, razer = self.p620, self.razer
        # ---- a whole visit: razer's face and numbers, its sentence in another voice, and razer sees who asked
        ev = self.visit("ask razer what the load is")
        self.assertEqual((ev["case"], ev["look"]["character"], ev["look"]["pupL"]), ("answer", "skull", "#ff7a3d"))
        text = ev["lines"][0]["text"]
        self.assertEqual(ev["lines"], [{"who": "guest", "text": text}])
        self.assertRegex(text, r"^\d+ percent processor use, and \d+ of \d+ gigabytes of memory are free\.$|^\d+ of \d+ gigabytes")
        self.assertEqual(ev["card"]["kind"], "gauges")
        seen = razer.events.get(timeout=5)
        self.assertEqual((seen["t"], seen["line"], seen["look"]["character"]), ("visited", "P620 asked how busy this machine is.", "moth"))
        self.assertEqual(p620.post("/api/tts", {"text": text, "visit": ev["id"]}).status, 200)
        self.assertEqual(p620.post("/api/tts", {"text": "Razer?"}).status, 200)
        spoken = dict(p620.spoken())                                           # (with what the server says to itself to warm up)
        self.assertIsNone(spoken["Razer?"])
        self.assertTrue(spoken[text])                                          # (a voice of its own; which one is test_visit_voice's)
        self.assertFalse([t for t, _v in razer.spoken() if t in (text, seen["line"])])

        # ---- ended: its words are no longer spoken; and razer shows a machine once a minute
        p620.post("/api/visit/end", {"id": ev["id"]})
        self.assertEqual(p620.post("/api/tts", {"text": text, "visit": ev["id"]}).status, 204)
        self.assertEqual(self.visit("is razer ok")["case"], "answer")
        self.nothing(razer)

        # ---- off for this machine: no, without numbers, and nothing on razer
        razer.post("/api/settings", {"visits_off": ["p620"]})
        ev = self.visit("ask razer what the load is")
        self.assertEqual((ev["case"], "card" in ev, ev["lines"]), ("no", False, [{"who": "me", "text": "Razer isn't taking visits from this machine."}]))
        self.nothing(razer)
        razer.post("/api/settings", {"visits_off": []})

        # ---- held: it answers, and says so in one line when the meeting is over
        (razer.home / "hold").touch()
        self.assertEqual(self.visit("which version is razer on")["case"], "answer")
        self.nothing(razer)
        (razer.home / "hold").unlink()
        seen = razer.events.get(timeout=9)
        self.assertRegex(seen["line"], r"^\d\d:\d\d P620 asked which version runs here\.$")
        self.assertNotIn("look", seen)

        # ---- stop everything reaches the page
        p620.post("/api/mirror/off")
        self.assertEqual(p620.events.get(timeout=5)["t"], "visit_end")

        # ---- its Nixi stopped, then the door too: said, never pretended
        razer.stop()
        for gone in ("its Nixi", "the door"):
            with self.subTest(gone):
                ev = self.visit("ask razer what the load is")
                self.assertEqual((ev["case"], "look" in ev, "card" in ev), ("away", False, False))
                self.assertEqual(ev["lines"], [{"who": "me", "text": "Razer is on, but its Nixi isn't running."}])
            self.door.terminate()
            self.door.wait()


if __name__ == "__main__":
    unittest.main()
