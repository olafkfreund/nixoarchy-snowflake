"""Two Nixis and one door on one computer (#298): p620 asks razer for each of the four commands. The programs are only written down."""
import json
import queue
import time
import unittest

import test_visit_two as two                    # (a module, so its test class is not collected here)


class TwoWithCommands(two.Two):
    peer = {"command_key_file": "{keys}/p620.command"}
    door_args = ("--commands", "p620=lock:allow,pause:allow,restart-nixi:ask,suspend:ask")

    def say(self, text):
        time.sleep(max(0, self.asked + 2.1 - time.monotonic()))              # (the door takes one command every two seconds)
        self.asked = time.monotonic()
        return json.loads(self.p620.post("/api/quick", {"text": text, "request_id": f"12345678-1234-4123-8123-123456789abc:{time.monotonic_ns() % 10 ** 15 + 1}"}).read())["visit"]["id"]

    def told(self, vid, secs=8):
        ev = self.p620.events.get(timeout=secs)
        self.assertEqual((ev["t"], ev["id"]), ("visit", vid))
        return ev.get("more", False), ev["case"], [x["text"] for x in ev["lines"]]

    def all_of(self, vid):
        """Every part until the last: a busy computer tells it in two."""
        said = []
        while True:
            more, case, lines = self.told(vid)
            self.assertEqual(case, "answer")
            said += lines
            if not more:
                return said

    def asks(self):
        ev = self.razer.events.get(timeout=5)
        self.assertEqual(ev["t"], "visit_ask")
        return ev

    def click(self, ev):
        key = json.loads(self.razer.post("/api/click-key").read())["key"] if not hasattr(self, "key") else self.key
        self.key = key
        self.assertTrue(json.loads(self.razer.post("/api/visit/allow", {"id": ev["id"], "answer": "allow"}, **{"X-Nixi-Click": key}).read())["ok"])

    def ran(self):
        return [json.loads(x) for x in self.razer.started.read_text().splitlines()]

    def test_the_four(self):
        razer, p620 = self.razer, self.p620
        # ---- allowed there: both sentences at once, and razer says who did it
        self.assertEqual(self.all_of(self.say("ask razer to lock its screen")), ["I'll lock the screen.", "The screen is locked."])
        self.assertEqual(razer.events.get(timeout=5)["line"], "P620 locked the screen.")
        self.assertEqual(self.all_of(self.say("pause the music on razer")), ["I'll pause what is playing.", "Nothing is playing now."])
        self.assertEqual(razer.events.get(timeout=5)["line"], "P620 paused what was playing.")
        self.assertEqual(self.ran(), [["loginctl", "lock-session"], ["playerctl", "-a", "pause"], ["playerctl", "-a", "status"]])
        razer.started.write_text("")

        # ---- a click after half a minute
        vid = self.say("put razer to sleep")
        self.assertEqual(self.told(vid), (True, "answer", ["Somebody has to click Allow here first."]))
        card = self.asks()
        self.assertEqual((card["q"], card["cmd"]), ("P620 asks: put this computer to sleep?", "suspend"))
        with self.assertRaises(queue.Empty):
            self.fail(p620.events.get(timeout=30))
        self.assertEqual(self.ran(), [])
        self.click(card)
        self.assertEqual(self.told(vid), (False, "answer", ["I'm going to sleep now."]))
        self.assertEqual(razer.events.get(timeout=5)["t"], "visit_ask_gone")
        end = time.monotonic() + 6
        while not self.ran() and time.monotonic() < end:
            time.sleep(0.05)
        self.assertEqual(self.ran(), [["systemctl", "suspend"]])
        razer.started.write_text("")

        # ---- stop, straight after a status request
        vid = self.say("suspend razer")
        self.assertEqual(self.told(vid), (True, "answer", ["Somebody has to click Allow here first."]))
        self.asks()
        time.sleep(2.05)
        p620.post("/api/mirror/off")
        self.assertEqual(p620.events.get(timeout=5)["t"], "visit_end")
        self.assertEqual(razer.events.get(timeout=3)["t"], "visit_ask_gone")

        # ---- a restart: the new Nixi finds it in its record
        vid = self.say("restart nixi on razer")
        self.assertEqual(self.told(vid), (True, "answer", ["Somebody has to click Allow here first."]))
        self.click(self.asks())
        self.assertEqual(self.told(vid), (True, "answer", ["I'll restart now."]))
        end = time.monotonic() + 6
        while not self.ran() and time.monotonic() < end:
            time.sleep(0.05)
        self.assertEqual(self.ran(), [["nixi-companion", "restart"]])
        razer.stop()
        razer.start()
        self.assertEqual(self.told(vid, 40), (False, "answer", ["I'm back."]))
        razer.ready()
        did = json.loads((razer.home / "data/nixi-companion/visit_commands.json").read_text())
        self.assertEqual([(x["cmd"], x["state"]) for x in did], [("lock", "done"), ("pause", "done"), ("suspend", "sleeping"), ("suspend", "withdrawn"), ("restart-nixi", "done")])


if __name__ == "__main__":
    unittest.main()
