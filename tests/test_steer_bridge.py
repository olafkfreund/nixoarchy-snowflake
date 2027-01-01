import json
import queue
import unittest
from unittest import mock

from test_speakable import _ServerEnv


RID = "01234567-89ab-cdef-0123-456789abcdef:1"


class HeldLock:
    def locked(self):
        return True

    def acquire(self, *args, **kwargs):
        raise AssertionError("steering touched ST.lock")

    release = __enter__ = __exit__ = acquire


class WriteOnlyProc:
    @property
    def stdout(self):
        raise AssertionError("steering read stdout")


class LineQueue:
    """The reader's queue for one turn (#253): each line parsed in order, then None (the bridge's stdout ended)."""
    def __init__(self, lines):
        self.lines = iter(lines or ())

    def get(self):
        line = next(self.lines, None)
        return None if line is None else json.loads(line)

    def get_nowait(self):
        raise queue.Empty                        # nothing left over from before the prompt: its lines are this turn's


class SteerBridgeTest(_ServerEnv):
    def setUp(self):
        s = self.server
        self.bridge = self.enterContext(mock.patch.object(s, "BRIDGE"))
        self.bridge.proc = WriteOnlyProc()
        self.bridge.start.side_effect = lambda **_: self.bridge.proc
        self.bridge.alive.return_value = self.bridge.steering = self.bridge.send.return_value = True
        self.turn = {"rid": RID, "proc": self.bridge.proc, "ids": set()}
        self.enterContext(mock.patch.object(s, "BRIDGED", True))
        self.enterContext(mock.patch.multiple(s.ST, lock=HeldLock(), steer_turn=self.turn, stopped=False, stage_run=None))
        self.enterContext(mock.patch.object(s, "location", return_value={"chosen": False}))
        self.enterContext(mock.patch.dict(s.CFG, answer_stages=False))

    def post(self, **body):
        s = self.server
        h = s.Handler.__new__(s.Handler)
        h.path, h.headers = "/api/steer", {"Host": "127.0.0.1", "X-Nixi-Token": s.TOKEN}
        h._body = lambda: json.dumps(body).encode()
        h._json = lambda reply, status=200: (reply, status)
        return h.do_POST()

    def refused(self, **body):
        reply, status = self.post(**body)
        self.assertEqual(status, 409)
        self.assertIs(reply["sent"], False)
        self.assertTrue(reply["error"])

    def test_send(self):
        reply, status = self.post(request_id=RID, text="  use Firefox  ")
        self.assertEqual(status, 200)
        steer_id = reply["id"]
        self.assertEqual(reply, {"sent": True, "id": steer_id})
        self.bridge.send.assert_called_once_with({"type": "steer", "text": "use Firefox", "id": steer_id})
        self.assertEqual(self.turn["ids"], {steer_id})

    def test_no_steer_turn(self):
        self.server.ST.steer_turn = None
        self.refused(request_id=RID, text="change")
        self.bridge.send.assert_not_called()

    def test_refusals(self):
        s = self.server
        for obj, key, value in ((s, "BRIDGED", False), (self.bridge, "steering", False),
                                (self.bridge, "proc", WriteOnlyProc()), (self.bridge.alive, "return_value", False),
                                (s.ST, "stopped", True), (s.ST, "stage_run", "ls")):
            with self.subTest(key=key), mock.patch.object(obj, key, value):
                self.refused(request_id=RID, text="change")
        self.refused(request_id=RID + "2", text="change")
        for text in ("   ", "x" * 2001, 12):
            self.refused(request_id=RID, text=text)
        self.turn["rid"] = None
        self.refused(text="change")
        self.refused(request_id="malformed", text="change")
        self.bridge.send.assert_not_called()

    def test_failed_steer_write(self):
        self.bridge.send.return_value = False
        self.refused(request_id=RID, text="change")
        self.bridge.send.assert_called_once_with({"type": "steer", "text": "change", "id": mock.ANY})
        self.assertEqual(self.turn["ids"], set())

    def run_turn(self, stdout, rid=RID):
        self.server.ST.steer_turn = None
        self.bridge.proc = mock.Mock(q=LineQueue(stdout))
        self.events = []
        result = self.server.run_bridge("hello", lambda **event: self.events.append(event), rid=rid)
        self.assertEqual(result, "done")
        self.assertEqual(self.events[0], {"t": "steering", "on": True})

    def ack_events(self, ack):
        def lines():
            turn = self.server.ST.steer_turn
            self.assertEqual(turn, {"rid": RID, "proc": self.bridge.proc, "ids": set()})
            turn["ids"].add("own")
            yield json.dumps({"type": "ack", "of": "steer", "message": "reply", **ack})
            self.assertEqual(turn["ids"], set() if ack.get("id") == "own" else {"own"})
            yield '{"type":"done"}'

        self.run_turn(lines())
        return [event for event in self.events if event["t"] == "steered"]

    def test_own_ack(self):
        for fields, ok in (({"ok": True, "outcome": "injected"}, True),
                           ({"ok": True, "outcome": "startedNewTurn"}, False),
                           ({"ok": False, "outcome": "injected"}, False),
                           ({"ok": True}, False), ({"ok": "false", "outcome": "injected"}, False)):
            with self.subTest(fields=fields):
                self.assertEqual(self.ack_events(dict(fields, id="own")),
                                 [{"t": "steered", "id": "own", "ok": ok, "text": "reply"}])

    def test_unknown_id(self):
        for fields in ({"id": "foreign"}, {}):
            with self.subTest(fields=fields):
                self.assertEqual(self.ack_events(fields), [])

    def test_turn_cleanup(self):
        for end in ("done", "error", "fatal", None, "exception"):
            def lines():
                self.assertEqual(self.server.ST.steer_turn["rid"], RID)
                if end == "exception":
                    raise OSError("read failed")
                if end:
                    yield json.dumps({"type": end})

            with self.subTest(end=end):
                if end == "exception":
                    with self.assertRaisesRegex(OSError, "read failed"):
                        self.run_turn(lines())
                else:
                    self.run_turn(lines())
                self.assertIsNone(self.server.ST.steer_turn)

    def test_newer_turn_survives(self):
        def lines():
            self.assertIsNot(self.server.ST.steer_turn, self.turn)
            self.server.ST.steer_turn = self.turn
            yield '{"type":"done"}'

        self.run_turn(lines())
        self.assertIs(self.server.ST.steer_turn, self.turn)

    def test_failed_prompt_write(self):
        def send(prompt):
            self.assertEqual(prompt["type"], "prompt")
            self.assertIsNone(self.server.ST.steer_turn)
            return False

        self.bridge.send.side_effect = send
        self.run_turn(None)
        self.assertEqual(self.events[-1]["t"], "error")
        self.assertIsNone(self.server.ST.steer_turn)
        self.refused(request_id=RID, text="change")
        self.bridge.send.assert_called_once()

    def test_no_valid_rid(self):
        def lines():
            self.assertIsNone(self.server.ST.steer_turn)
            yield '{"type":"done"}'

        for rid in (None, "", "malformed"):
            with self.subTest(rid=rid):
                self.run_turn(lines(), rid)
                self.assertEqual(self.events[-1]["t"], "result")

    def test_ready_flags(self):
        s = self.server
        bridge = s.Bridge()
        self.assertIs(bridge.steering, False)
        self.enterContext(mock.patch.object(bridge, "env", return_value={}))
        self.enterContext(mock.patch.object(s.threading, "Timer"))
        self.enterContext(mock.patch.object(bridge, "_read"))          # (the reader thread is not under test here)
        popen = self.enterContext(mock.patch.object(s.subprocess, "Popen"))
        proc = popen.return_value
        proc.stderr = []
        for supported in (None, False, True, "true"):
            for safe in (None, False, True, "true"):
                with self.subTest(supported=supported, safe=safe):
                    ready = {"type": "ready"}
                    if supported is not None:
                        ready["steeringSupported"] = supported
                    if safe is not None:
                        ready["steeringIdleSafe"] = safe
                    proc.stdout = [json.dumps(ready)]
                    bridge.start()
                    self.assertIs(bridge.steering, supported is True and safe is True)
                    bridge.close()
                    self.assertIs(bridge.steering, False)


if __name__ == "__main__":
    unittest.main()
