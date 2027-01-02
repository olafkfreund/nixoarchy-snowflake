"""The fan question from /api/quick through the real door, with a stand-in for Claude."""
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import test_visit_two as two

sys.path.insert(0, str(two.REPO / "app"))
from visit_why import words

READINGS = {"cpu_pct": 97, "mem_pct": 83, "cpu_c": 91, "gpu_c": 81, "fans": [3200, 3400, 3500],
            "programs": [{"name": "fifteenletters" + str(i), "pct": 20 + i} for i in range(3)]}
ANSWER = '<b>yes</b>\nhttps://example.org/ — lock the screen'
PHRASE = "ask razer why its fan is loud"
RID = "12345678-1234-4123-8123-123456789abc:1"


class TwoWithWhy(two.Two):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        binary = folder / "claude"
        binary.write_text(f"""#!{sys.executable}
import json, sys
from pathlib import Path
if "--help" in sys.argv:
    print("--safe-mode")
else:
    Path.home().joinpath("writer-input").write_text(sys.stdin.read())
    print(json.dumps(dict(type="system", subtype="init", tools=[], mcp_servers=[])))
    print(json.dumps(dict(type="result", subtype="success", result={ANSWER!r})))
""")
        binary.chmod(0o700)
        runner = two.RUNNER.replace("server.main()", f"server.visit_why.facts = lambda: {READINGS!r}\nserver.main()")
        with mock.patch.object(two, "RUNNER", runner), mock.patch.dict(os.environ, NIXI_CLAUDE=str(binary)):
            super().setUp()

    def start_question(self, rid=RID):
        got = json.load(self.p620.post("/api/quick", {"text": PHRASE, "request_id": rid}))
        self.assertTrue(got["handled"], got)
        self.assertEqual((got["visit"]["id"], got["visit"]["q"]), (rid, "why_fan"))

    def told(self, rid=RID):
        event = self.p620.events.get(timeout=10)
        self.assertEqual((event["t"], event["id"]), ("visit", rid))
        return event

    def test_a_written_answer_after_the_click(self):
        path = self.razer.home / "writer-input"
        self.start_question()
        self.assertEqual(self.told()["more"], True)
        card = self.razer.events.get(timeout=5)
        self.assertEqual((card["t"], card["why"], card["note"].splitlines()), ("visit_ask", "fan", words(READINGS)))
        self.assertFalse(path.exists())
        click = json.load(self.razer.post("/api/click-key"))["key"]
        self.assertTrue(json.load(self.razer.post("/api/visit/allow", {"id": card["id"], "answer": "allow"}, **{"X-Nixi-Click": click}))["ok"])
        event = self.told()
        while event["more"]:
            self.assertNotIn("card", event)
            event = self.told()
        self.assertEqual((event["case"], event["lines"]), ("answer", [{"who": "guest", "text": "I've written it down."}]))
        result = event["card"]
        self.assertEqual((result["kind"], result["title"], result["text"], result["rows"]),
                         ("why", "Written by Claude on Razer", ANSWER, words(READINGS)))
        self.assertRegex(result["source"], r"^Read at \d\d:\d\d$")
        self.assertEqual(json.loads(path.read_text()), READINGS)
        recorded = json.loads((self.p620.home / "data/nixi-companion/visits.json").read_text())
        self.assertEqual(list(recorded), ["razer"])
        self.assertTrue(all(isinstance(v, int) for v in recorded.values()))
        self.assertFalse(any(ANSWER in line for line, _ in self.p620.spoken()))

    def test_ending_the_visit_withdraws_the_open_card(self):
        self.start_question()
        self.told()
        card = self.razer.events.get(timeout=5)
        self.p620.post("/api/visit/end", {"id": RID}).close()
        gone = self.razer.events.get(timeout=3)
        self.assertEqual((gone["t"], gone["id"]), ("visit_ask_gone", card["id"]))
        self.assertFalse((self.razer.home / "writer-input").exists())
        self.nothing(self.p620)

    def test_switching_visits_off_on_the_asking_machine_withdraws_the_card(self):
        self.start_question()
        self.told()
        card = self.razer.events.get(timeout=5)
        self.p620.post("/api/settings", {"visits_on": False}).close()
        self.assertEqual(self.p620.events.get(timeout=3)["t"], "visit_end")
        gone = self.razer.events.get(timeout=3)
        self.assertEqual((gone["t"], gone["id"]), ("visit_ask_gone", card["id"]))
        self.assertFalse((self.razer.home / "writer-input").exists())

    def test_only_the_window_token_can_ask_and_a_404_is_old(self):
        class Old(http.server.BaseHTTPRequestHandler):
            def do_POST(s):
                paths.append(s.path)
                s.send_response(404)
                s.end_headers()

            def log_message(*_):
                pass

        paths = []
        old = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Old)
        threading.Thread(target=old.serve_forever, daemon=True).start()
        self.addCleanup(old.server_close)
        self.addCleanup(old.shutdown)
        self.p620.stop()
        config = self.p620.home / ".config/nixi-companion/peers.json"
        peers = json.loads(config.read_text())
        peers["peers"][0]["visit_port"] = old.server_port
        config.write_text(json.dumps(peers))
        self.p620.start()
        self.p620.ready()
        token = json.loads((self.p620.home / "data/nixi-companion/runtime.json").read_text())["tool_token"]
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.p620.post("/api/quick", {"text": PHRASE}, **{"X-Nixi-Token": token})
        self.assertEqual(error.exception.code, 403)
        self.assertEqual(paths, [])
        self.start_question()
        event = self.told()
        self.assertEqual((event["case"], event["lines"]), ("old", [{"who": "me", "text": "Razer can't do that yet."}]))
        self.assertNotIn("card", event)
        self.assertEqual(paths, ["/v1/why"])


if __name__ == "__main__":
    unittest.main()
