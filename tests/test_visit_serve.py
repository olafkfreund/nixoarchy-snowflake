"""The door for visits (#291): who gets in, what is asked, how long it takes, and what comes back."""
import contextlib
import http.client
import io
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "app"))
import visit_serve  # noqa: E402
import visit_wire as wire  # noqa: E402

KEYS = {f"127.0.0.{i}": (f"host{i}", f"key-of-host-{i}-0123456789".encode()) for i in range(1, 7)}
ANSWER = {"state": "answer", "look": {"character": "skull", "voice": "british"}, "readings": {"cpu_pct": 4.0, "mem": {"total": 32, "available": 20}}}


class DoorTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp, self.desk, self.asked = Path(tmp.name), Path(tmp.name, "nixi.sock"), []
        self.door = visit_serve.Door(("127.0.0.1", 0), KEYS, self.desk, os.getuid())
        t = threading.Thread(target=self.door.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        t.start()
        self.addCleanup(lambda: (self.door.shutdown(), self.door.server_close(), t.join(3)))

    def nixi(self, answer=ANSWER):
        """A desktop's Nixi. `answer`: what it sends (bytes as they are), or a function of the connection."""
        s = socket.socket(socket.AF_UNIX)
        s.bind(str(self.desk))
        s.listen(8)
        self.addCleanup(s.close)

        def run():
            while True:
                try:
                    c, _ = s.accept()
                except OSError:
                    return
                threading.Thread(target=one, args=(c,), daemon=True).start()

        def one(c):
            with c, contextlib.suppress(OSError):
                self.asked.append(json.loads(c.makefile("rb").readline()))
                if callable(answer):
                    answer(c)
                else:
                    c.sendall(answer if isinstance(answer, bytes) else json.dumps(answer).encode() + b"\n")
        threading.Thread(target=run, daemon=True).start()

    def ask(self, body=None, source="127.0.0.1", key=None, method="POST", path="/v1/visit", headers=None, soon=False):
        if not soon:
            self.door.last.clear()
        body = {"q": "load", "look": {}} if body is None else body
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        c = http.client.HTTPConnection("127.0.0.1", self.door.server_port, timeout=5, source_address=(source, 0))
        key = KEYS.get(source, ("", b""))[1] if key is None else key
        try:
            c.request(method, path, body=body, headers={"Authorization": b"Bearer " + key, **(headers or {})})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    # ---- who
    def test_an_answer(self):
        self.nixi()
        code, body = self.ask({"q": "load", "look": {"character": "plug:mine", "body": "#aabbcc", "secret": "x"}}, source="127.0.0.2")
        self.assertEqual(code, 200)
        got = json.loads(body)
        self.assertEqual((got["state"], got["readings"], got["look"]["character"], got["look"]["voice"]), ("answer", ANSWER["readings"], "skull", "british"))
        self.assertEqual(self.asked[0]["from"], "host2")                                   # from the list, by address
        self.assertEqual((self.asked[0]["look"]["character"], self.asked[0]["look"]["body"]), ("snowflake", "#aabbcc"))
        self.assertNotIn("secret", self.asked[0]["look"])

    def test_strangers_get_nothing(self):
        self.nixi()
        with self.assertRaises((OSError, http.client.HTTPException)):
            self.ask(source="127.0.0.99", key=KEYS["127.0.0.1"][1])
        self.assertEqual(self.asked, [])

    def test_strangers_take_no_place(self):
        self.nixi()
        idle = [socket.create_connection(("127.0.0.1", self.door.server_port), source_address=(f"127.0.0.{n}", 0)) for n in range(90, 95)]
        try:
            time.sleep(0.1)
            self.assertEqual(self.ask()[0], 200)
        finally:
            for s in idle:
                s.close()

    def test_keys(self):
        self.nixi()
        for key in (b"", b"wrong", KEYS["127.0.0.2"][1], KEYS["127.0.0.1"][1] + b"x", KEYS["127.0.0.1"][1][:-1]):
            with self.subTest(key=key):
                self.assertEqual(self.ask(key=key), (403, visit_serve.REFUSED))
        self.assertEqual(self.asked, [])

    # ---- what
    def test_other_requests(self):
        self.nixi()
        for kw in ({"path": "/"}, {"path": "/v1/status"}, {"path": "/v1/visit?q=load"}, {"method": "GET"}, {"method": "PUT"}, {"method": "OPTIONS"}):
            with self.subTest(**kw):
                self.assertEqual(self.ask(**kw)[0], 404)
        look = {}
        for body in ({"q": "shell", "look": look}, {"q": ["load"], "look": look}, {"q": "load"}, {"look": look}, {"q": "load", "look": "x"}, {"q": "load", "look": look, "from": "p510"},
                     [], b"nope", b"[" * 1000, b"", b'{"q":"load","look":{"a":"' + b"x" * 1200 + b'"}}'):
            with self.subTest(body=body):
                self.assertEqual(self.ask(body)[0], 400)
        for h in ({"Content-Length": "+20"}, {"Content-Length": "-1"}, {"Content-Length": "99999"}, {"Transfer-Encoding": "chunked"}, {"Transfer-Encoding": "chunked", "Content-Length": "25"}):
            with self.subTest(**h):
                self.assertEqual(self.ask(headers=h)[0], 400)
        self.assertEqual(self.asked, [])

    # ---- how often, how long
    def test_too_soon(self):
        self.nixi()
        self.assertEqual([self.ask(soon=True)[0], self.ask(soon=True)[0], self.ask(soon=True, source="127.0.0.2")[0]], [200, 429, 200])
        self.door.last["host1"] -= 2
        self.assertEqual(self.ask(soon=True)[0], 200)

    def trickle(self, text, source="127.0.0.1", pause=0.15):
        """Send text a byte at a time → how long until the door hangs up."""
        t0 = time.monotonic()
        with socket.create_connection(("127.0.0.1", self.door.server_port), timeout=6, source_address=(source, 0)) as s, contextlib.suppress(OSError):
            for b in text:
                s.sendall(bytes([b]))
                s.settimeout(pause)
                try:
                    if s.recv(1) == b"":
                        break
                except TimeoutError:
                    pass
                if time.monotonic() - t0 > 5:
                    break
        return time.monotonic() - t0

    def test_a_slow_sender_is_cut_off_and_its_place_is_free(self):
        self.nixi()
        head = b"POST /v1/visit HTTP/1.1\r\nAuthorization: Bearer " + KEYS["127.0.0.1"][1] + b"\r\nContent-Length: 900\r\n\r\n"
        sends = [b"P" * 200, b"POST /v1/visit HTTP/1.1\r\n" + b"X-A: b\r\n" * 40]
        took = [None] * 4

        def body_only():
            t0 = time.monotonic()
            with socket.create_connection(("127.0.0.1", self.door.server_port), timeout=6, source_address=("127.0.0.3", 0)) as s, contextlib.suppress(OSError):
                s.sendall(head.replace(KEYS["127.0.0.1"][1], KEYS["127.0.0.3"][1]))
                while time.monotonic() - t0 < 5:
                    s.sendall(b" ")
                    s.settimeout(0.15)
                    try:
                        if s.recv(1) == b"":
                            break
                    except TimeoutError:
                        pass
            took[2] = time.monotonic() - t0

        def nothing():
            t0 = time.monotonic()
            with socket.create_connection(("127.0.0.1", self.door.server_port), timeout=6, source_address=("127.0.0.4", 0)) as s:
                s.recv(1)
            took[3] = time.monotonic() - t0
        ts = [threading.Thread(target=lambda i=i: took.__setitem__(i, self.trickle(sends[i], f"127.0.0.{i + 1}"))) for i in (0, 1)]
        ts += [threading.Thread(target=body_only), threading.Thread(target=nothing)]
        for t in ts:
            t.start()
        time.sleep(0.5)                                            # all four places are taken: a fifth caller is dropped
        with self.assertRaises((OSError, http.client.HTTPException)):
            self.ask(source="127.0.0.5")
        for t in ts:
            t.join(8)
        for t in took:
            self.assertTrue(1.5 < t < 3.2, took)
        time.sleep(0.1)
        self.assertEqual(self.ask(source="127.0.0.5")[0], 200)

    # ---- the desktop
    def state(self, **kw):
        code, body = self.ask(**kw)
        self.assertEqual(code, 200)
        got = json.loads(body)
        self.assertEqual(set(got), {"state"})
        return got["state"]

    def test_nobody_home(self):
        self.assertEqual(self.state(), "away")
        with socket.socket(socket.AF_UNIX) as s:                   # left behind by a Nixi that died
            s.bind(str(self.desk))
        self.assertEqual(self.state(), "away")

    def test_a_socket_out_of_reach(self):
        with mock.patch.object(visit_serve.socket.socket, "connect", side_effect=PermissionError):
            self.assertEqual(visit_serve.ask_desk(self.desk, os.getuid(), "p620", "load", {}), {"state": "slow"})

    def test_another_users_socket(self):
        self.nixi()
        self.door.uid = os.getuid() + 1
        self.assertEqual(self.state(), "slow")                     # ("away" would let the other side ask nixi-status instead)
        time.sleep(0.05)
        self.assertEqual(self.asked, [])

    def test_no_and_busy(self):
        for state in ("no", "busy"):
            with self.subTest(state):
                self.nixi({"state": state})
                self.assertEqual(self.state(), state)
                self.desk.unlink()

    def test_there_but_no_usable_answer(self):
        def hangs(c):
            time.sleep(1.6)

        def drips(c):
            for _ in range(20):
                c.sendall(b" ")
                time.sleep(0.1)
        bad = [hangs, drips, b"", b"nope\n", b"[]\n", b"x" * 5000 + b"\n", b'{"state":"no"}' + b" " * 5000 + b"\n", b"[" * 3000 + b"\n", {"state": "root"}, {"state": "no", "say": "hello"}, {**ANSWER, "say": "hello"},
               {**ANSWER, "readings": {**ANSWER["readings"], "host": "x"}}, {**ANSWER, "readings": {"cpu_pct": -1, "mem": None}},
               {**ANSWER, "readings": {"cpu_pct": True, "mem": None}}, b'{"state":"answer","look":{},"readings":{"cpu_pct":NaN,"mem":null}}\n']
        for answer in bad:
            with self.subTest(answer=answer):
                self.nixi(answer)
                t0 = time.monotonic()
                self.assertEqual(self.state(), "slow")
                self.assertLess(time.monotonic() - t0, 1.5)
                self.desk.unlink()

    # ---- starting
    def start(self, callers, keys):
        for name, key in keys.items():
            (self.tmp / name).write_bytes(key)
        return visit_serve.read_callers(callers, self.tmp)

    def test_callers(self):
        a, b = b"a" * 32, b"b" * 32
        self.assertEqual(self.start(["p620=100.64.0.1", "p510=100.64.0.2"], {"p620": a + b"\n", "p510": b}), {"100.64.0.1": ("p620", a), "100.64.0.2": ("p510", b)})
        for callers, keys in ((["p620=100.64.0.1"], {"p620": b"\n"}), (["p620=100.64.0.1"], {"p620": b"short"}), (["gone=100.64.0.1"], {}), (["../x=100.64.0.1"], {}),
                              (["p620=here"], {"p620": a}), (["p620=100.64.0.1", "p510=100.64.0.1"], {"p620": a, "p510": b}),
                              (["p620=100.64.0.1", "p510=100.64.0.2"], {"p620": a, "p510": a}), (["p620=100.64.0.1", "p620=100.64.0.2"], {"p620": a})):
            with self.subTest(callers=callers, keys=keys), self.assertRaises((ValueError, OSError)):
                self.start(callers, keys)

    def test_it_does_not_start_without_keys(self):
        with mock.patch.dict(os.environ, CREDENTIALS_DIRECTORY=str(self.tmp)), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            visit_serve.main(["--address", "127.0.0.1", "--port", "1", "--caller", "nokey=100.64.0.1", "--user", "root"])


ID, OTHER = "0123456789abcdef" * 2, "f" * 32
LISTED = {"host1": (b"command-key-of-host1-0123", {"lock": "allow", "suspend": "ask"}), "host2": (b"command-key-of-host2-0123", {"pause": "ask"})}


class CommandDoorTest(DoorTest):
    """The second kind of request (#298). As a subclass, it also runs every visit test above on a door with commands."""

    def setUp(self):
        super().setUp()
        self.door.commands = LISTED

    def command(self, cmd="lock", source="127.0.0.1", key=None, path="/v1/command", soon=False, **body):
        if path == "/v1/command":
            body = {"cmd": cmd, "id": ID, "look": {}, **body}
        name = KEYS[source][0]
        return self.ask(body, source=source, key=LISTED.get(name, (b"none",))[0] if key is None else key, path=path, soon=soon)

    def status(self, cancel=False, **kw):
        return self.command(path="/v1/command/status", id=kw.pop("id", ID), cancel=cancel, **kw)

    def test_a_listed_command_with_its_policy(self):
        self.nixi({"state": "asking", "look": {"character": "plug:x"}})
        code, body = self.command("suspend", look={"character": "skull", "x": 1})
        self.assertEqual((code, json.loads(body)["state"], json.loads(body)["look"]["character"]), (200, "asking", "snowflake"))
        self.assertEqual({k: v for k, v in self.asked[0].items() if k != "look"}, {"from": "host1", "cmd": "suspend", "id": ID, "policy": "ask"})
        self.assertEqual(self.asked[0]["look"], wire.clean_look({"character": "skull"}))
        self.assertEqual(self.command("lock")[0], 200)
        self.assertEqual(self.asked[1]["policy"], "allow")
        self.assertEqual(self.status(cancel=True)[0], 200)
        self.assertEqual(self.asked[2], {"from": "host1", "id": ID, "cancel": True})

    def test_what_is_not_on_the_list(self):
        self.nixi({"state": "done"})
        for kw in ({"cmd": "pause"}, {"cmd": "restart-nixi"}, {"cmd": "lock", "source": "127.0.0.2"}, {"cmd": "lock", "source": "127.0.0.3"}):
            with self.subTest(**kw):
                self.assertEqual(self.command(**kw), (403, visit_serve.REFUSED))
        self.assertEqual(self.status(source="127.0.0.3")[0], 403)
        self.assertEqual(self.asked, [])

    def test_no_commands_at_all(self):
        self.nixi({"state": "done"})
        self.door.commands = {}
        for key in (KEYS["127.0.0.1"][1], LISTED["host1"][0], b"", b"none"):
            with self.subTest(key=key):
                self.assertEqual((self.command(key=key)[0], self.status(key=key)[0]), (403, 403))
        self.assertEqual(self.asked, [])

    def test_each_key_opens_its_own_requests_only(self):
        self.nixi({"state": "done"})
        visit, cmd = KEYS["127.0.0.1"][1], LISTED["host1"][0]
        self.assertEqual((self.command(key=visit)[0], self.status(key=visit)[0], self.ask(key=cmd)[0], self.command(key=LISTED["host2"][0])[0]), (403,) * 4)
        self.assertEqual(self.asked, [])
        self.assertEqual(self.command()[0], 200)

    def test_bad_command_bodies(self):
        self.nixi({"state": "done"})
        for kw in ({"cmd": "rm"}, {"cmd": ["lock"]}, {"id": "x"}, {"id": ID.upper()}, {"id": ID + "\n"}, {"id": 5}, {"look": "x"}, {"policy": "allow"}, {"args": ["-x"]}):
            with self.subTest(**kw):
                self.assertEqual(self.command(**kw)[0], 400)
        for kw in ({"cancel": 1}, {"cancel": "yes"}, {"id": "../x"}, {"cmd2": "x"}):
            with self.subTest(**kw):
                self.assertEqual(self.ask({"id": ID, "cancel": False, **kw}, key=LISTED["host1"][0], path="/v1/command/status")[0], 400)
        self.assertEqual(self.asked, [])

    def test_how_often(self):
        self.nixi({"state": "asking"})
        self.door.last.clear()
        soon = {"soon": True}
        self.assertEqual([self.command(**soon)[0], self.command(**soon)[0]], [200, 429])
        self.assertEqual([self.status(**soon)[0], self.status(**soon)[0]], [200, 429])
        self.assertEqual([self.status(cancel=True, **soon)[0], self.status(cancel=True, **soon)[0]], [200, 200])        # stop always gets through
        self.assertEqual(self.ask(source="127.0.0.2", soon=True)[0], 200)

    def test_the_desktops_word(self):
        for answer, want in (({"state": "foreign"}, (403, None)), ({"state": "done"}, (200, "done")), ({"state": "root"}, (200, "slow")), ({"state": "done", "say": "x"}, (200, "slow")),
                             ({"state": "answer", "look": {}, "readings": {}}, (200, "slow"))):
            with self.subTest(answer=answer):
                self.nixi(answer)
                code, body = self.status()
                self.assertEqual((code, json.loads(body)["state"] if code == 200 else None), want)
                self.desk.unlink()
        self.assertEqual(json.loads(self.command()[1]), {"state": "away"})

    def test_why_key_fields_and_limits(self):
        order = {"q": "fan", "id": ID, "lang": "nb", "look": {}}
        status = {"id": ID, "cancel": False}
        path = "/v1/why"
        self.nixi({"state": "asking"})
        with self.assertRaises((OSError, http.client.HTTPException)):
            self.ask(order, source="127.0.0.99", path=path)
        for key in (b"", LISTED["host1"][0]):
            self.assertEqual(self.ask(order, key=key, path=path)[0], 403)
        for change in ({"q": "other"}, {"lang": "no"}, {"lang": []}, {"id": 1}, {"look": []}, {"text": "x"}):
            self.assertEqual(self.ask({**order, **change}, path=path)[0], 400)
        self.assertEqual(self.ask(b"x" * 1025, path=path)[0], 400)
        self.assertEqual(self.ask({**status, "cancel": 1}, path=path + "/status")[0], 400)
        self.assertFalse(self.asked)
        self.assertEqual(self.ask(order, path=path), (200, b'{"state":"asking"}'))
        self.assertEqual(self.asked[-1], {"from": "host1", "why": "fan", "lang": "nb", "id": ID, "look": wire.clean_look({})})
        self.door.last[("host1", path)] -= 59
        self.assertEqual(self.ask(order, path=path, soon=True)[0], 429)
        for cancel, code in ((False, 200), (False, 429), (True, 200)):
            self.assertEqual(self.ask({**status, "cancel": cancel}, path=path + "/status", soon=True)[0], code)
        self.assertEqual(self.asked[-1], {"from": "host1", "why_status": True, "id": ID, "cancel": True})

    def test_why_on_an_old_desktop(self):
        def old(c):
            body = {k: v for k, v in self.asked[-1].items() if k != "from"}
            # The old desktop tries its command/status parser on a line with an id.
            try:
                wire.clean_status(body)
            except ValueError:
                return
            c.sendall(b'{"state":"running"}\n')
        self.nixi(old)
        for path, body in (("/v1/why", {"q": "fan", "lang": "pl", "look": {}, "id": ID}), ("/v1/why/status", {"id": ID, "cancel": False})):
            self.assertEqual(self.ask(body, path=path), (200, b'{"state":"slow"}'))

    def test_why_replies(self):
        readings = {"fans": [4321]}
        answer = {"state": "answer", "text": "Hot\x00.\nWait.", "look": {}, "readings": readings, "age_s": 1}
        for reply, code, state in ((answer, 200, "answer"), ({**answer, "age_s": 121}, 200, "slow"),
                                   ({**answer, "text": "ø" * 513}, 200, "slow"), ({"state": "foreign"}, 403, None),
                                   ({"state": "running", "readings": readings}, 200, "slow")):
            self.nixi(reply)
            got, body = self.ask({"id": ID, "cancel": False}, path="/v1/why/status")
            self.assertEqual(got, code)
            if state:
                self.assertEqual(json.loads(body)["state"], state)
            self.assertEqual(b"4321" in body, state == "answer")
            if state == "answer":
                self.assertEqual(json.loads(body)["text"], "Hot.\nWait.")
            self.desk.unlink()

    def test_reading_the_list(self):
        callers, key = {"100.64.0.1": ("p620", b"v" * 32), "100.64.0.2": ("razer", b"w" * 32)}, self.tmp / "p620.command"
        key.write_bytes(b"c" * 32 + b"\n")
        (self.tmp / "razer.command").write_bytes(b"c" * 32)
        read = lambda *pairs: visit_serve.read_commands(pairs, callers, self.tmp)  # noqa: E731
        self.assertEqual(read(), {})
        self.assertEqual(read("p620=lock:allow,suspend:ask"), {"p620": (b"c" * 32, {"lock": "allow", "suspend": "ask"})})
        for pairs in (["p620=suspend:allow"], ["p620=restart-nixi:allow"], ["p620=rm:ask"], ["p620=lock"], ["p620="], ["p620=lock:yes"], ["p510=lock:ask"],
                      ["p620=lock:ask", "p620=pause:ask"], ["p620=lock:ask", "razer=lock:ask"]):
            with self.subTest(pairs=pairs), self.assertRaises(ValueError):
                read(*pairs)
        for bad in (b"short", b"v" * 32, b"w" * 32):
            key.write_bytes(bad)
            with self.subTest(key=bad), self.assertRaises(ValueError):
                read("p620=lock:ask")
        key.unlink()
        with self.assertRaises(OSError):
            read("p620=lock:ask")


class WireTest(unittest.TestCase):
    def test_the_names_are_nixis_own(self):
        server = (REPO / "app/server.py").read_text()
        self.assertEqual(wire.CHARACTERS, tuple(re.findall(r'"([a-z-]+)"', re.search(r"^CHARACTERS = \((.*?)\)", server, re.M | re.S).group(1))))
        self.assertEqual(wire.VOICES, tuple(re.findall(r'^    "(\w+)":', re.search(r"^VOICES = \{(.*?)^\}", server, re.M | re.S).group(1), re.M)))
        self.assertEqual(wire.SKINS, tuple(re.findall(r'"(\w+)"', re.search(r"^SKINS = \[(.*?)\]", server, re.M).group(1))))

    def test_looks(self):
        self.assertEqual(wire.clean_look("x"), wire.clean_look({}))
        got = wire.clean_look({"character": ["skull"], "body": "red;}", "pupL": "#ABCDEF", "skin": "plug:x", "voice": "elevenlabs", "follow_theme": True})
        self.assertEqual(got, {**wire.COLOURS, "character": "snowflake", "skin": "none", "voice": None})

    def test_readings_of_a_status(self):
        s = {"cpu_pct": 3.5, "mem": {"total": 100, "available": 40, "x": 1}, "disks": [{"path": "/", "total": 200, "used": 186}, {"path": "/nix", "total": 0, "used": 0}],
             "failed_system": ["a.service", "bad name", "b.service", "c@1.service", "d.service"], "uptime_s": 99, "rev": "abcdef1234", "built": "2026-12-29T10:00:00+00:00", "host": "p620"}
        self.assertEqual(wire.readings("load", s), {"cpu_pct": 3.5, "mem": {"total": 100, "available": 40}})
        self.assertEqual(wire.readings("ok", s), {"failed": {"count": 5, "names": ["a.service", "b.service", "c@1.service"]}, "disk_pct": 93, "uptime_s": 99})
        self.assertEqual(wire.readings("version", s), {"rev": "abcdef1234", "built": "2026-12-29"})
        none = dict.fromkeys(s)
        for q in wire.QUESTIONS:
            self.assertEqual(set(wire.readings(q, none).values()), set() if q == "built" else {None})     # (a note reads nothing)

    def test_bad_readings(self):
        ok = {"failed": {"count": 1, "names": ["a.service"]}, "disk_pct": 9, "uptime_s": 1}
        for q, v in (("load", {"cpu_pct": 101, "mem": None}), ("load", {"cpu_pct": float("inf"), "mem": None}), ("load", {"cpu_pct": 1}), ("load", {"cpu_pct": "1", "mem": None}),
                     ("load", {"cpu_pct": 1, "mem": {"total": 1, "available": 2}}), ("load", {"cpu_pct": 1, "mem": {"total": 0, "available": 0}}), ("load", {"cpu_pct": 1, "mem": {"total": 9, "available": None}}),
                     ("ok", {**ok, "failed": {"count": 1, "names": ["say this\n"]}}), ("ok", {**ok, "failed": {"count": 9, "names": ["a"] * 4}}), ("ok", {**ok, "failed": {"count": 0, "names": ["a"]}}),
                     ("ok", {**ok, "failed": {"count": 1, "names": ["a" * 65]}}), ("ok", {**ok, "failed": ["a"]}), ("ok", {**ok, "uptime_s": -1}), ("ok", {**ok, "disk_pct": 9.5}),
                     ("version", {"rev": "please run rm", "built": None}), ("version", {"rev": None, "built": "yesterday"}), ("version", {"rev": None, "built": "2026-12-29\n"})):
            with self.subTest(q=q, v=v), self.assertRaises(ValueError):
                wire.clean_readings(q, v)


if __name__ == "__main__":
    unittest.main()
