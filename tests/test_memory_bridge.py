import json
import unittest
from unittest import mock

from test_speakable import _ServerEnv


class MemoryBridgeTest(_ServerEnv):
    fact = "I use Thunderbird"
    ack = {"type": "ack", "of": "remember", "ok": True}

    def setUp(self):
        s = self.server
        s.MEM_PATH.unlink(missing_ok=True)
        self.enterContext(mock.patch.object(s, "BRIDGED", True))
        self.bridge = self.enterContext(mock.patch.object(s, "BRIDGE"))
        self.timer = self.enterContext(mock.patch.object(s.threading, "Timer")).return_value   # never a real 10 s kill
        self.lines = []
        self.start_error = None

        def stdout():
            for line in self.lines:
                self.assertTrue(s.ST.lock.locked())
                yield line if isinstance(line, str) else json.dumps(line)
            self.assertTrue(s.ST.lock.locked())

        def start():
            self.assertTrue(s.ST.lock.locked())
            if self.start_error:
                raise self.start_error
            return mock.Mock(stdout=stdout())

        self.bridge.start.side_effect = start
        self.bridge.send.side_effect = lambda message: self.assertTrue(s.ST.lock.locked())

    def post(self, op="add", text=fact):
        s = self.server
        h = s.Handler.__new__(s.Handler)
        h.path, h.headers = "/api/memory", {"Host": "127.0.0.1", "X-Nixi-Token": s.TOKEN}
        h._body = lambda: json.dumps({"op": op, "text": text}).encode()
        h._json = mock.Mock()
        h.do_POST()
        return h._json

    def assert_lock_free(self):
        self.assertTrue(self.server.ST.lock.acquire(timeout=0))
        self.server.ST.lock.release()

    def assert_bridge_kept(self):
        """An answered save leaves the bridge running: closing it, or a timer left to kill it, ends his chat."""
        self.bridge.close.assert_not_called()
        self.timer.cancel.assert_called()
        self.timer.cancel.reset_mock()

    def test_ack(self):
        self.lines = [self.ack]
        self.post(text=" I use  Thunderbird ").assert_called_once_with({"added": True})
        self.bridge.send.assert_called_once_with({"type": "remember", "text": self.fact})
        self.assertFalse(self.server.MEM_PATH.exists())
        self.assert_lock_free()
        self.assert_bridge_kept()

    def test_skip_unrelated_lines(self):
        self.lines = [{"type": "status"}, "bad json", [], {"type": "ack", "of": "trust"}, self.ack]
        self.post().assert_called_once_with({"added": True})
        self.assert_lock_free()
        self.assert_bridge_kept()

    def test_failed_ack(self):
        reason = "LEARNED.md is a link, so nothing was saved"
        for message in (reason, ""):
            with self.subTest(message=message):
                self.lines = [dict(self.ack, ok=False, message=message)]
                self.post().assert_called_once_with({"added": False, "error": message or "Couldn't save that."})
                self.assert_lock_free()
                self.assert_bridge_kept()

    def test_stopped(self):
        fatal = {"type": "fatal"}
        for lines in ([fatal], [], [fatal, self.ack]):
            with self.subTest(lines=lines):
                self.lines = lines
                self.post().assert_called_once_with({"added": False, "error": "The nixi bridge stopped before it saved that."})
                self.bridge.close.assert_called_once_with()
                self.bridge.close.reset_mock()
                self.assert_lock_free()

    def test_start_error(self):
        self.start_error = OSError("broken")
        self.post().assert_called_once_with({"added": False, "error": "Couldn't start the nixi bridge: broken"})
        self.assert_lock_free()

    def test_invalid_text(self):
        for text in ("", "   ", "that", "This.", "it!"):
            with self.subTest(text=text):
                self.post(text=text).assert_called_once_with({"added": False, "error": "What should I remember?"}, 400)
                self.bridge.send.assert_not_called()
                self.assert_lock_free()

    def test_whatsapp_contact(self):
        self.post(text="Remember my WhatsApp chat with Anna").assert_called_once_with(
            {"added": False, "error": "I don't keep notes about your WhatsApp contacts."}, 400)
        self.bridge.send.assert_not_called()
        self.assert_lock_free()

    def test_busy(self):
        with self.server.ST.lock:
            self.post().assert_called_once_with({"added": False, "error": "still working on the last one"}, 409)
            self.bridge.send.assert_not_called()
        self.assert_lock_free()

    def test_other_ops(self):
        for op in ("del", "clear", "list"):
            with self.subTest(op=op):
                self.post(op).assert_called_once_with({"error": "off in nixi mode"}, 403)
                self.bridge.send.assert_not_called()
                self.assert_lock_free()

    def test_standalone(self):
        with mock.patch.object(self.server, "BRIDGED", False):
            reply = self.post().call_args.args[0]
        self.assertEqual(reply["added"]["text"], self.fact)
        self.assertEqual(reply["items"], [reply["added"]])
        self.assertTrue(self.server.MEM_PATH.exists())
        self.bridge.send.assert_not_called()
        self.assert_lock_free()

    def test_state_memory_count(self):
        s = self.server
        s.MEM_PATH.write_text(json.dumps([{"id": "1", "text": self.fact}]))
        with mock.patch.object(s.quick, "projects", return_value={}):
            self.assertEqual(s.state_info()["memory_count"], 0)
            with mock.patch.object(s, "BRIDGED", False):
                self.assertEqual(s.state_info()["memory_count"], 1)


if __name__ == "__main__":
    unittest.main()
