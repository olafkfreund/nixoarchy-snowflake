import io
import json
import queue
from unittest import mock

from test_speakable import _ServerEnv


REFUSAL = "Guide · not run: bash"


class OfferMechanicTest(_ServerEnv):
    def setUp(self):
        self.s = self.server
        self.bridge = self.enterContext(mock.patch.object(self.s, "BRIDGE"))
        self.enterContext(mock.patch.object(self.s, "BRIDGED", True))
        self.enterContext(mock.patch.object(self.s, "stages_on", return_value=False))

    def bridge_output(self, *messages):
        q = queue.Queue()                                    # run_bridge reads the reader's queue; None = stdout ended (#253)
        self.bridge.start.return_value.q = q                 # the answer arrives once the prompt is sent (stale lines are drained first)

        def send(msg):
            for m in (*messages, None):
                q.put(m)
            return True
        self.bridge.send.side_effect = send

    def run_turn(self, *messages):
        self.bridge_output(*messages, {"type": "done"})
        events = []
        with mock.patch.object(self.s, "location", return_value={"chosen": False}), \
                mock.patch.dict(self.s.CFG, {"answer_stages": False}):
            self.s.run_bridge("Run bash", lambda **event: events.append(event))
        return [event for event in events if event["t"] not in ("result", "steering")]   # (the turn-start steering flag, #196)

    def test_guide_refusal_status(self):
        self.assertEqual(self.run_turn({"type": "status", "text": REFUSAL}),
                         [{"t": "guide_refused", "text": REFUSAL}])

    def test_other_messages_keep_their_event_types(self):
        self.assertEqual(self.run_turn(
            {"type": "notice", "text": REFUSAL},
            {"type": "status", "text": "Thinking…"},
            {"type": "status", "text": f"Previously: {REFUSAL}"},
            {"type": "text", "text": REFUSAL},
        ), [
            {"t": "status", "text": REFUSAL},
            {"t": "status", "text": "Thinking…"},
            {"t": "status", "text": f"Previously: {REFUSAL}"},
            {"t": "delta", "text": REFUSAL},
        ])

    def post_mechanic(self):
        handler = self.s.Handler.__new__(self.s.Handler)
        handler.path = "/api/ask"
        body = b'{"prompt": "/mechanic", "you": "/mechanic"}'
        handler.headers = {"Host": "localhost", "X-Nixi-Token": self.s.TOKEN, "Content-Length": str(len(body))}
        handler.rfile, handler.wfile = io.BytesIO(body), io.BytesIO()
        handler.send_response, handler.send_header, handler.end_headers = mock.Mock(), mock.Mock(), mock.Mock()
        handler.do_POST()
        return handler.send_response.call_args.args[0], handler.wfile.getvalue()

    def assert_trust_reply(self, expected, reply, closed=False):
        self.bridge.reset_mock()
        self.bridge.ask_ack.return_value = reply             # the ack, a fatal dict or None (#253)
        status, body = self.post_mechanic()
        self.assertEqual(status, 200)
        self.assertEqual([json.loads(line[6:]) for line in body.splitlines() if line.startswith(b"data: ")], [
            {"t": "delta", "text": expected}, {"t": "result", "text": ""}, {"t": "done"},
        ])
        self.bridge.ask_ack.assert_called_once_with(self.bridge.start.return_value, "trust", {"type": "trust", "trust": "mechanic"})
        self.assertEqual(self.bridge.close.call_count, int(closed))
        self.assertFalse(self.s.ST.lock.locked())

    def test_mechanic_ack(self):
        self.assert_trust_reply("Trust set to Mechanic.", {"type": "ack", "of": "trust", "ok": True, "trust": "mechanic"})

    def test_mechanic_refused(self):
        self.assert_trust_reply("Switch refused.", {"type": "ack", "of": "trust", "ok": False, "message": "Switch refused."})

    def test_mechanic_busy(self):
        with self.s.ST.lock:
            status, body = self.post_mechanic()
        self.assertEqual(status, 409)
        self.assertEqual(json.loads(body), {"error": "still working on the last one"})
        self.bridge.start.assert_not_called()
        self.bridge.ask_ack.assert_not_called()

    def test_mechanic_bridge_exits_before_ack(self):
        for reply in (None, {"type": "fatal", "message": "Bridge failed."}):
            with self.subTest(reply=reply):
                self.assert_trust_reply("The nixi bridge stopped before it confirmed the trust level.",
                                        reply, closed=True)
