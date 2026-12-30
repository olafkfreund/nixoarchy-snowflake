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
            self.assertEqual(set(wire.readings(q, none).values()), {None})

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
