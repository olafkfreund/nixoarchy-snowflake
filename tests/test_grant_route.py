"""#253 step 5: POST /api/grant. Only the window's token reaches it, Allow needs the real-click key, and no voice path does."""

import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import test_grant_reader as gr                   # (a module, so its test classes are not collected here)


class GrantRouteTest(gr.FakeBridgeTest):
    """A real HTTP server on the in-process Handler (temp HOME and runtime folder) and the fake bridge with real pipes."""

    def setUp(self):
        super().setUp()
        s = self.server
        s.GRANTS.__init__()
        self.addCleanup(s.GRANTS.__init__)
        self.enterContext(mock.patch.object(s, "held_reason", return_value=None))
        self.enterContext(mock.patch.object(s.Wake, "asleep", False))
        self.enterContext(mock.patch.dict(s.CLICK, claimed=False, spoiled=False))   # one click key per server: claimed below
        self.http = s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.log = self.dir / "stdin.log"
        self.q = self.bus()

    def post(self, path, body, token=None, click=None):
        s = self.server
        headers = {"Content-Type": "application/json", "X-Nixi-Token": s.TOKEN if token is None else token}
        if click is not None:
            headers["X-Nixi-Click"] = click
        req = urllib.request.Request(f"http://127.0.0.1:{self.http.server_port}{path}", data=json.dumps(body).encode(), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def key(self):
        code, body = self.post("/api/click-key", {})
        self.assertEqual(code, 200)
        return body["key"]

    def card(self, gid="g1", **req):
        """A grants bridge with one open card; returns its proc once the card event is out."""
        p = self.start(grants=True, log=str(self.log), idle=[{"type": "grant_request", "id": gid, "scope": "foreground", **req}])
        end = time.monotonic() + 2
        while time.monotonic() < end:
            ev = self.q.get(timeout=2)
            if ev.get("t") == "grant" and ev["id"] == gid:
                return p, ev
        self.fail("no grant card")

    def written(self, timeout=1.0):
        """The grant messages the fake read on its stdin."""
        end = time.monotonic() + timeout
        while True:
            lines = [json.loads(l) for l in self.log.read_text().splitlines()] if self.log.exists() else []
            grants = [o for o in lines if o.get("type") == "grant"]
            if grants or time.monotonic() >= end:
                return grants
            time.sleep(0.02)

    def test_keyed_allow_is_written_once(self):
        _, ev = self.card()
        self.assertEqual(ev["agent"], "An agent")               # no `agent` in the request
        key = self.key()
        self.assertEqual(self.post("/api/grant", {"id": "g1", "answer": "allow"}, click=key), (200, {"ok": True}))
        self.assertEqual(self.written(), [{"type": "grant", "id": "g1", "answer": "allow"}])
        self.assertEqual(self.post("/api/grant", {"id": "g1", "answer": "allow"}, click=key), (200, {"ok": False, "gone": True}))
        self.assertEqual(len(self.written()), 1)

    def test_deny_needs_no_key(self):
        self.card()
        self.assertEqual(self.post("/api/grant", {"id": "g1", "answer": "deny"}), (200, {"ok": True}))
        self.assertEqual(self.written(), [{"type": "grant", "id": "g1", "answer": "deny"}])

    def test_allow_for_an_unknown_scope_is_refused_by_the_server(self):
        _, ev = self.card(scope="weird")                        # (review F3: not only the page hides Allow)
        self.assertFalse(ev["allow"])
        key = self.key()
        self.assertEqual(self.post("/api/grant", {"id": "g1", "answer": "allow"}, click=key), (403, {"ok": False}))
        self.assertEqual(self.written(0.3), [])
        self.assertIn("g1", self.server.GRANTS.cards)            # the card stays, for Deny
        self.assertEqual(self.post("/api/grant", {"id": "g1", "answer": "deny"}), (200, {"ok": True}))
        self.assertEqual(self.written(), [{"type": "grant", "id": "g1", "answer": "deny"}])

    def test_tool_token_is_refused(self):
        self.card()
        for answer in ("allow", "deny"):
            self.assertEqual(self.post("/api/grant", {"id": "g1", "answer": answer}, token=self.server.TOOL_TOKEN)[0], 403)
        self.assertEqual(self.written(0.3), [])
        self.assertNotIn("/api/grant", self.server.TOOL_PATHS)

    def test_allow_without_the_real_click_key_is_refused(self):
        self.card()
        key = self.key()
        for click in (None, "", key + "x", "wrong"):
            with self.subTest(click=click):
                self.assertEqual(self.post("/api/grant", {"id": "g1", "answer": "allow"}, click=click), (403, {"ok": False}))
        self.assertEqual(self.written(0.3), [])
        self.assertIn("g1", self.server.GRANTS.cards)            # the card stays answerable

    def test_bad_bodies_are_400(self):
        self.card()
        for body in ({"id": "g1", "answer": "yes"}, {"id": "g1", "answer": True}, {"id": 1, "answer": "deny"}, {"answer": "deny"},
                     {"id": "g1", "answer": ["allow"]}, ["g1"]):
            with self.subTest(body=body):
                self.assertEqual(self.post("/api/grant", body)[0], 400)
        self.assertEqual(self.written(0.3), [])

    def test_unknown_id_is_gone(self):
        self.card()
        key = self.key()
        for answer, click in (("allow", key), ("deny", None)):
            self.assertEqual(self.post("/api/grant", {"id": "nope", "answer": answer}, click=click), (200, {"ok": False, "gone": True}))

    def test_card_of_a_retired_bridge_is_lost(self):
        s = self.server
        self.card()
        with self.bridge.lock:
            self.bridge.proc = None                              # retired: nothing may reach it now
        self.assertEqual(self.post("/api/grant", {"id": "g1", "answer": "deny"}), (200, {"ok": False, "gone": True}))
        done, end = [], time.monotonic() + 1
        while time.monotonic() < end and not done:
            ev = self.q.get(timeout=1)
            if ev.get("t") == "grant_done":
                done.append(ev)
        self.assertEqual(done, [{"t": "grant_done", "id": "g1", "why": "lost"}])
        self.assertEqual(self.written(0.3), [])
        self.assertNotIn("g1", s.GRANTS.cards)

    def test_click_ok_mutant_accepts_an_unkeyed_allow(self):
        # the key check is the only gate: with click_ok always true the unkeyed Allow goes through
        self.card()
        with mock.patch.object(self.server, "click_ok", return_value=True):
            self.assertEqual(self.post("/api/grant", {"id": "g1", "answer": "allow"}), (200, {"ok": True}))

    def test_a_second_key_claim_spoils_the_key(self):
        s = self.server
        self.card()
        key = self.key()
        with mock.patch.object(s.AGENT_APPROVALS, "release_all") as release:
            self.assertEqual(self.post("/api/click-key", {})[0], 403)
        release.assert_called_once_with()
        self.assertEqual(self.post("/api/grant", {"id": "g1", "answer": "allow"}, click=key), (403, {"ok": False}))

    def test_no_voice_path_reaches_the_grant(self):
        s = self.server
        self.card()
        self.assertNotIn("grant", Path(s.quick.__file__).read_text().lower())
        phrases = ("yes", "allow it", "grant", "let it", "go ahead", "approve", "allow", "grant it",
                   "show me what you're doing", "show me the agent desktop", "hide it", "hide the agent desktop", "i'm done")   # (#195)
        with mock.patch.object(s.GRANTS, "answer", side_effect=AssertionError("a voice path reached the grant")) as answer, \
                mock.patch.object(s.Speaker, "say"), mock.patch.object(s, "stages_on", return_value=False):
            for phrase in phrases:
                with self.subTest(phrase=phrase):
                    s.quick.handle(phrase)
                    self.assertEqual(self.post("/api/quick", {"text": phrase})[0], 200)
                    self.assertEqual(self.post("/api/say", {"text": phrase})[0], 200)
        answer.assert_not_called()
        self.assertEqual(self.written(0.3), [])
        self.assertIn("g1", s.GRANTS.cards)
