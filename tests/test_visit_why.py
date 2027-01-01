"""A question lives only on this desk, and only a click starts the writer."""
import http.client
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import visit_commands
import visit_why
import visit_serve
import visits

CID = "a" * 32
READINGS = {"cpu_pct": 80, "fans": [3210], "programs": [{"name": "build", "pct": 31}]}


class FactsTest(unittest.TestCase):
    """The real reader, which every other test replaces."""
    def read(self, body):
        with tempfile.TemporaryDirectory() as d:
            reader = Path(d) / "reader.py"
            reader.write_text(body)
            with mock.patch.object(visit_why, "__file__", str(reader)):
                start = time.monotonic()
                return visit_why.facts(), time.monotonic() - start

    def test_this_machine(self):
        self.assertGreater(visit_why.facts()["mem_pct"], 0)

    def test_a_sensor_that_hangs_keeps_the_last_whole_reading(self):
        got, took = self.read("import time\nprint('{\"cpu_pct\": 5}\\n{\"cpu_pct\": 7}\\n{\"cpu_', end='', flush=True)\ntime.sleep(30)")
        self.assertEqual(got, {"cpu_pct": 7})
        self.assertLess(took, 5)

    def test_a_reader_that_fails(self):
        self.assertEqual(self.read("raise SystemExit(1)")[0], {})


class WhyTest(_ServerEnv):
    def setUp(self):
        self.now, self.hold, self.on = 100, None, True
        self.events, self.inputs = [], []
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.commands = visit_commands.Commands(self.folder, lambda _: True, lambda: None, self.events.append, {"pause": lambda: True})
        self.w = visit_why.Why(lambda _: self.on, lambda: self.hold, self.events.append, self.run_writer, lambda: self.now,
                               commands=self.commands, available=lambda: True)
        self.addCleanup(setattr, self, "now", self.now + 1000)
        self.addCleanup(self.w.dismiss)
        self.enterContext(mock.patch.object(visit_why, "facts", return_value=READINGS))

    def run_writer(self, language, readings, started):
        self.inputs.append((language, readings))
        return "A busy build.\x00"

    def until(self, check):
        end = time.monotonic() + 3
        while not check():
            self.assertLess(time.monotonic(), end)
            time.sleep(.01)

    def order(self):
        return self.w.order("razer", "fan", CID, "pl", {})

    def card(self):
        self.assertEqual(self.order()["state"], "asking")
        self.until(self.w.card)
        return self.w.card()["ask"]

    def test_click_input_answer_and_forgetting(self):
        card = self.card()
        self.assertNotEqual(card, CID)
        self.assertFalse(self.w.answer(CID, True))
        self.assertEqual(self.inputs, [])
        self.assertEqual(self.w.card()["rows"], visit_why.words(READINGS))
        self.assertEqual(self.w.status("other", CID, True), {"state": "foreign"})
        self.assertTrue(self.w.answer(card, True))
        self.assertFalse(self.w.answer(card, True))
        self.until(lambda: self.w.status("razer", CID)["state"] == "answer")
        self.assertEqual(self.inputs, [("pl", READINGS)])
        self.assertEqual(self.w.status("razer", CID), {"state": "answer", "text": "A busy build.", "readings": READINGS, "age_s": 0})
        self.now += 61
        self.assertEqual(self.w.status("razer", CID), {"state": "unknown"})

    def test_preparation_cancel_and_both_reservations(self):
        gate, inside = threading.Event(), threading.Event()
        self.w.available = lambda: (inside.set(), gate.wait(3))[1]
        self.order()
        self.assertTrue(inside.wait(1))
        self.assertEqual(self.commands.order("razer", "pause", "b"*32, {}, "ask"), "busy")
        self.assertEqual(self.w.status("razer", CID, True), {"state": "withdrawn"})
        gate.set()
        self.assertFalse(self.w.card())
        self.assertEqual(self.commands.order("razer", "pause", "c"*32, {}, "ask"), "asking")
        self.assertEqual(self.w.order("razer", "fan", "d"*32, "en", {}), {"state": "busy"})
        self.commands.dismiss()

    def test_no_claude_no_card(self):
        self.w.available = lambda: False
        self.order()
        self.until(lambda: self.w.status("razer", CID)["state"] == "unavailable")
        self.assertFalse(self.events)

    def test_no_readings_no_card(self):
        with mock.patch.object(visit_why, "facts", return_value={}):
            self.order()
            self.until(lambda: self.w.status("razer", CID)["state"] == "unavailable")
        self.assertFalse(self.events)

    def test_a_watcher_stuck_on_a_sensor_frees_the_place(self):
        for other in ("question", "command"):
            with self.subTest(other):
                gate = threading.Event()
                self.addCleanup(gate.set)
                first, second = ("a" if other == "question" else "b") * 32, ("c" if other == "question" else "d") * 32
                with mock.patch.object(visit_why, "facts", side_effect=lambda: gate.wait(20) and READINGS):
                    self.assertEqual(self.w.order("p620", "fan", first, "en", {})["state"], "asking")
                    ask = (lambda: self.w.order("p620", "fan", second, "en", {})["state"]) if other == "question" else (
                        lambda: self.commands.order("p620", "pause", second, {}, "ask"))
                    self.assertEqual(self.w.status("p620", first)["state"], "asking")
                    self.now += 100
                    self.assertEqual(ask(), "asking")
                    self.assertEqual(self.w.status("p620", first)["state"], "expired")
                    gate.set()
                self.w.dismiss()
                self.commands.dismiss()

    def test_late_click(self):
        card = self.card()
        self.now += 7
        self.assertFalse(self.w.answer(card, True))
        self.assertEqual(self.w.status("razer", CID), {"state": "withdrawn"})
        self.assertFalse(self.inputs)

    def test_writer_boundary(self):
        binary = Path(self.tmp, "stand-in")
        init = {"type": "system", "subtype": "init", "tools": [], "mcp_servers": []}
        hook = {"type": "system", "subtype": "hook_started"}           # the real program reports the hooks of the machine's policy before it says what it has
        for first, want in ((init, "ok"), ([hook, hook, init], "ok"), ([hook, {**init, "tools": ["Read"]}], ""), ([hook], ""), ({**init, "tools": ["Read"]}, ""), ({**init, "mcp_servers": ["desk"]}, ""), ({}, "")):
            binary.write_text("#!" + sys.executable + "\nimport os,sys,json\n"
                              "assert not os.listdir('.') and 'PRIVATE_TEST' not in os.environ\n"
                              "assert '--safe-mode' in sys.argv and sys.argv[sys.argv.index('--tools')+1] == ''\n"
                              f"assert json.load(sys.stdin) == {READINGS!r}\n"
                              + "".join(f"print({json.dumps(x)!r})\n" for x in (first if isinstance(first, list) else [first])) +
                              "print(json.dumps({'type':'result','subtype':'success','result':'ok'}))\n")
            binary.chmod(0o700)
            with mock.patch.object(self.server, "_ONESHOT_BIN", str(binary)), mock.patch.dict(os.environ, PRIVATE_TEST="dummy", NIXI_CLAUDE=str(binary)):
                self.assertEqual(self.server.oneshot("question", READINGS, 2, 65536, lambda stop: None), want)

    def test_real_door_while_lookup_or_sensors_wait(self):
        desk = visits.Desk(self.folder, lambda _: True, lambda: {}, lambda: None, lambda ev: None, self.commands)
        desk.why = self.w
        desk.start()
        self.addCleanup(desk.stop)
        self.until(lambda: desk.sock)
        key = b"test-question-key"
        door = visit_serve.Door(("127.0.0.1", 0), {"127.0.0.1": ("razer", key)}, desk.path, os.getuid())
        threading.Thread(target=door.serve_forever, kwargs={"poll_interval": .02}, daemon=True).start()
        self.addCleanup(door.server_close)
        self.addCleanup(door.shutdown)

        def post(path, data):
            conn = http.client.HTTPConnection("127.0.0.1", door.server_port, timeout=2)
            try:
                conn.request("POST", path, json.dumps(data), {"Authorization": b"Bearer " + key})
                r = conn.getresponse()
                self.assertEqual(r.status, 200)
                return json.loads(r.read())["state"]
            finally:
                conn.close()

        for i, slow in enumerate(("lookup", "sensors")):
            cid = f"{i:032x}"
            gate, entered = threading.Event(), threading.Event()
            def wait():
                entered.set()
                gate.wait(3)
                return READINGS
            self.w.available = wait if slow == "lookup" else lambda: True
            door.last.clear()
            with mock.patch.object(visit_why, "facts", side_effect=wait):
                self.assertEqual(post("/v1/why", {"q": "fan", "id": cid, "lang": "pl", "look": {}}), "asking")
                self.assertTrue(entered.wait(1))
                self.assertEqual(post("/v1/why/status", {"id": cid, "cancel": True}), "withdrawn")
                gate.set()
        self.assertFalse(self.events)

    def test_expiry_switch_off_hold_and_stale_click(self):
        for reason in ("expired", "no", "locked", "meeting", "refused"):
            card = self.card()
            if reason == "expired":
                self.now += 60
            elif reason == "no":
                self.on = False
            elif reason != "refused":
                self.hold = reason
            self.assertEqual(self.w.answer(card, reason != "refused"), reason == "refused")
            state = "held" if self.hold else reason
            self.assertEqual(self.w.status("razer", CID), {"state": state})
            self.now += 61
            self.on, self.hold = True, None
            self.assertFalse(self.w.answer(card, True))
        new = self.card()
        self.assertNotEqual(new, card)
        self.assertFalse(self.w.answer(card, True))
        self.assertFalse(self.inputs)

    def test_hold_before_card_and_after_answer(self):
        self.hold = "meeting"
        self.order()
        self.until(lambda: self.w.status("razer", CID)["state"] == "held")
        self.assertFalse(self.events)
        self.now += 61
        self.hold = None
        self.w.answer(self.card(), True)
        self.until(lambda: self.w.status("razer", CID)["state"] == "answer")
        self.hold = "locked"
        self.assertEqual(self.w.status("razer", CID), {"state": "held"})

    def test_stop_and_silence_kill_writer_and_child_holding_stdout(self):
        for silent in (False, True):
            binary, record = self.folder / "writer", self.folder / "pids"
            binary.write_text("#!" + sys.executable + "\nimport os, time\n"
                              "child = os.fork()\nif child:\n"
                              f" open({str(record)!r}, 'w').write(f'{{os.getpid()}} {{child}}')\n"
                              "time.sleep(30)\n")
            binary.chmod(0o700)
            self.w.run = self.server.visit_write
            with mock.patch.object(self.server, "_ONESHOT_BIN", str(binary)), mock.patch.dict(os.environ, NIXI_CLAUDE=str(binary)):
                self.w.answer(self.card(), True)
                self.until(lambda: record.exists() and record.read_text())
                if silent:
                    self.now += 6
                else:
                    self.w.dismiss()
                def exited(pid):
                    stat = Path(f"/proc/{pid}/stat")
                    try:
                        return stat.read_text().rsplit(")", 1)[1].split()[0] == "Z"
                    except FileNotFoundError:
                        return True
                self.until(lambda: all(exited(pid) for pid in record.read_text().split()))
                self.assertEqual(self.w.status("razer", CID), {"state": "withdrawn"})
            record.unlink()
            self.now += 61

    def test_writer_timeout_failure_and_excess_output(self):
        for body in ("import time;time.sleep(10)", "raise SystemExit(1)", "print('a'*100000)"):
            binary = self.folder / "writer"
            binary.write_text("#!" + sys.executable + "\n" + body)
            binary.chmod(0o700)
            with mock.patch.object(self.server, "_ONESHOT_BIN", str(binary)), mock.patch.dict(os.environ, NIXI_CLAUDE=str(binary)):
                self.assertEqual(self.server.oneshot("question", {}, .5, 1024, lambda stop: None), "")

    def test_program_names_and_missing_sensors(self):
        for pid, name in enumerate(("build", "bad name", "x"*16, "bad)name")):
            folder = self.folder / str(pid)
            folder.mkdir()
            (folder / "stat").write_text(f"{pid} ({name}) S " + "1 " * 20)
        proc = visit_why.Path
        with mock.patch.object(visit_why, "Path", side_effect=lambda path: self.folder if path == "/proc" else proc(path)):
            self.assertEqual(list(visit_why._processes(time.monotonic()+1).values()), [2])
        with mock.patch.object(visit_why, "Path", return_value=self.folder), mock.patch.object(visit_why.plugins, "_cpu", return_value=None), \
             mock.patch.object(visit_why.plugins, "_mem", return_value=None):
            self.assertEqual(list(visit_why._collect()), [{}])

    def test_receiver_requires_a_known_unlocked_desktop(self):
        for state in (None, True, False):
            with mock.patch.object(self.server.Desk, "locked", return_value=state), mock.patch.object(self.server, "visit_hold", return_value=None):
                self.assertEqual(bool(self.server.visit_why_hold()), state is not False)

    def test_stop_during_start_discards_late_answer(self):
        inside, release, killed, done = (threading.Event() for _ in range(4))
        def writer(language, readings, started):
            inside.set()
            release.wait(2)
            started(killed.set)
            done.set()
            return "late"
        self.w.run = writer
        self.w.answer(self.card(), True)
        self.assertTrue(inside.wait(1))
        self.w.dismiss()
        release.set()
        self.assertTrue(done.wait(1))
        self.assertTrue(killed.is_set())
        self.assertEqual(self.w.status("razer", CID), {"state": "withdrawn"})

    def test_hold_and_visits_off_end_the_writer_without_a_poll(self):
        for reason in ("meeting", "locked", "off"):
            inside, stopped = threading.Event(), threading.Event()
            def writer(language, readings, started):
                started(stopped.set)
                inside.set()
                stopped.wait(3)
                return "late"
            self.w.run = writer
            self.w.answer(self.card(), True)
            self.assertTrue(inside.wait(1))
            self.hold = None if reason == "off" else reason
            self.on = reason != "off"
            self.now += 1
            self.assertTrue(stopped.wait(2))
            self.assertEqual(self.w.status("razer", CID), {"state": "held" if self.on else "no"})
            self.on, self.hold = True, None
            self.now += 61

    def test_sensor_values_and_whole_machine_shares(self):
        for index, driver in enumerate(("amdgpu", "coretemp", "other")):
            chip = self.folder / f"hwmon{index}"
            chip.mkdir()
            for fname, value in (("name", driver), ("temp1_input", "40000"), ("temp2_input", str(50000+index*1000)), ("fan1_input", "1234"), ("fan2_input", "broken")):
                (chip / fname).write_text(value)
        first = {(str(i), "start", n): 0 for i, n in enumerate(("cc", "cc", "load", "shell", "small"))}
        last = dict(zip(first, (12, 8, 30, 5, 1)))
        with mock.patch.object(visit_why, "Path", return_value=self.folder), mock.patch.object(visit_why, "_processes", side_effect=[first, last]), \
             mock.patch.object(visit_why.plugins, "_mem", return_value={"total": 100, "available": 40}), mock.patch.object(visit_why.plugins, "_cpu", side_effect=[(10,100),(90,300)]):
            self.assertEqual(list(visit_why._collect())[-1], {"mem_pct": 60, "cpu_pct": 40, "gpu_c": 50, "cpu_c": 51, "fans": [1234]*3,
                                                              "programs": [{"name":"load","pct":15}, {"name":"cc","pct":10}, {"name":"shell","pct":2.5}]})
