"""#210: who receives your pictures. The record that decides whether a screenshot, camera frame or clipboard picture
may leave: computed receivers, consent.json, covered() and withdraw()."""

import json
import os
import stat
import tempfile
import threading
import time
import types
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv

ELSEWHERE = ("ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")
ENV_PROVIDER = "the Claude provider set in your environment"


class _ConsentBase(_ServerEnv):
    """A throwaway data folder and screenshot folder; direct mode and a clean environment unless a test says otherwise."""

    def setUp(self):
        s = self.server
        self.receivers = s.picture_receivers
        self.dir = Path(tempfile.mkdtemp(prefix="nixi-consent-", dir=self.tmp))
        self.record = self.dir / "data" / "consent.json"
        self.shots = self.dir / "shots"
        for patch in (mock.patch.object(s, "CONSENT_PATH", self.record), mock.patch.object(s, "SHOTS", self.shots),
                      mock.patch.object(s, "BRIDGED", False), mock.patch.dict(os.environ)):
            patch.start()
            self.addCleanup(patch.stop)
        for k in ELSEWHERE:
            os.environ.pop(k, None)

    def nixi(self, agent=None, live=None):
        """Nixi mode with this agent setting; `live` is the agent the running bridge was started with (None: no bridge)."""
        s = self.server
        proc = None if live is None else types.SimpleNamespace(nixi_agent=live, poll=lambda: None)
        for patch in (mock.patch.object(s, "BRIDGED", True),
                      mock.patch.object(s, "nixi_conf", return_value={} if agent is None else {"agent": agent}),
                      mock.patch.object(s.BRIDGE, "proc", proc)):
            patch.start()
            self.addCleanup(patch.stop)

    def seed(self, text):
        self.record.parent.mkdir(parents=True, exist_ok=True)
        self.record.write_text(text, encoding="utf-8")


class ReceiversTest(_ConsentBase):
    def test_direct_mode_is_anthropic(self):
        self.assertEqual(self.receivers(), ["Anthropic"])

    def test_direct_mode_ignores_the_nixi_agent_setting(self):
        with mock.patch.object(self.server, "nixi_conf", return_value={"agent": "codex"}):
            self.assertEqual(self.receivers(), ["Anthropic"])

    def test_nixi_mode_by_agent(self):
        for agent, want in ((None, "Anthropic"), ("", "Anthropic"), ("claude", "Anthropic"), ("codex", "OpenAI"),
                            ("opencode", "the provider set in OpenCode"), ("goose", "the agent 'goose' and its provider")):
            with self.subTest(agent=agent):
                with mock.patch.object(self.server, "BRIDGED", True), \
                        mock.patch.object(self.server, "nixi_conf", return_value={} if agent is None else {"agent": agent}), \
                        mock.patch.object(self.server.BRIDGE, "proc", None):
                    self.assertEqual(self.receivers(), [want])

    def test_a_claude_provider_from_the_environment_replaces_anthropic(self):
        for k in ELSEWHERE:
            with self.subTest(var=k, mode="direct"), mock.patch.dict(os.environ, {k: "1"}):
                self.assertEqual(self.receivers(), [ENV_PROVIDER])
        self.nixi("claude")
        with mock.patch.dict(os.environ, {"ANTHROPIC_BASE_URL": "http://127.0.0.1:1"}):
            self.assertEqual(self.receivers(), [ENV_PROVIDER], "a local provider is named too")

    def test_the_environment_does_not_rename_another_agent(self):
        self.nixi("codex")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_USE_BEDROCK": "1"}):
            self.assertEqual(self.receivers(), ["OpenAI"])

    def test_nothing_is_cached(self):
        self.assertEqual(self.receivers(), ["Anthropic"])
        os.environ["CLAUDE_CODE_USE_VERTEX"] = "1"
        self.assertEqual(self.receivers(), [ENV_PROVIDER])
        del os.environ["CLAUDE_CODE_USE_VERTEX"]
        conf = {"agent": "codex"}
        with mock.patch.object(self.server, "BRIDGED", True), mock.patch.object(self.server.BRIDGE, "proc", None), \
                mock.patch.object(self.server, "nixi_conf", side_effect=lambda: dict(conf)):
            self.assertEqual(self.receivers(), ["OpenAI"])
            conf["agent"] = "claude"
            self.assertEqual(self.receivers(), ["Anthropic"])

    def test_the_live_bridge_decides_not_the_setting(self):
        self.nixi("claude", live="codex")
        self.assertEqual(self.receivers(), ["OpenAI"])

    def test_a_live_bridge_started_with_no_agent_is_anthropic(self):
        self.nixi("codex", live="")
        self.assertEqual(self.receivers(), ["Anthropic"])

    def test_a_dead_bridge_does_not_decide(self):
        self.nixi("claude", live="codex")
        self.server.BRIDGE.proc.poll = lambda: 0
        self.assertEqual(self.receivers(), ["Anthropic"])

    def test_the_process_handed_in_decides(self):
        self.nixi("claude", live="codex")
        handed = types.SimpleNamespace(nixi_agent="opencode", poll=lambda: None)
        self.assertEqual(self.receivers(handed), ["the provider set in OpenCode"])


class RecordTest(_ConsentBase):
    def test_no_record_is_not_accepted(self):
        s = self.server
        self.assertEqual(s.consent_record(), {"accepted": [], "at": None})
        self.assertFalse(s.covered())

    def test_a_malformed_record_is_not_accepted(self):
        s = self.server
        for text in ("", "{", "[]", '"Anthropic"', '{"accepted": "Anthropic"}', '{"accepted": [1]}',
                     '{"accepted": ["Anthropic", null]}', '{"at": 5}', "\udcff"):
            with self.subTest(text=text):
                self.record.parent.mkdir(parents=True, exist_ok=True)
                self.record.write_bytes(text.encode("utf-8", "surrogateescape"))
                self.assertEqual(s.consent_record()["accepted"], [])
                self.assertFalse(s.covered())

    def test_an_unreadable_record_is_not_accepted(self):
        s = self.server
        self.record.mkdir(parents=True)                     # a folder where the file should be: unreadable for root too
        self.assertEqual(s.consent_record(), {"accepted": [], "at": None})
        self.assertFalse(s.covered())

    def test_store_then_read(self):
        s = self.server
        with mock.patch.object(s.time, "time", return_value=1797500000.9):
            s.consent_store(["Anthropic"])
        self.assertEqual(json.loads(self.record.read_text(encoding="utf-8")), {"accepted": ["Anthropic"], "at": 1797500000})
        self.assertEqual(s.consent_record(), {"accepted": ["Anthropic"], "at": 1797500000})
        self.assertTrue(s.covered())

    def test_the_record_is_private_and_leaves_no_temp_file(self):
        s = self.server
        old = os.umask(0)                                   # the mode must come from the open, not from a kind umask
        self.addCleanup(os.umask, old)
        s.consent_store(["Anthropic"])
        s.consent_store(["Anthropic", "OpenAI"])            # replacing an existing record keeps both properties
        self.assertEqual(stat.S_IMODE(self.record.stat().st_mode), 0o600)
        self.assertEqual([p.name for p in self.record.parent.iterdir()], ["consent.json"])

    def test_an_unwritable_folder_fails_loudly(self):
        s = self.server
        self.record.parent.mkdir(parents=True)
        self.record.parent.chmod(0o500)
        self.addCleanup(self.record.parent.chmod, 0o700)
        with self.assertRaises(OSError):
            s.consent_store(["Anthropic"])
        self.assertFalse(self.record.exists())
        self.assertFalse(s.covered())

    def test_a_failed_replace_fails_loudly_and_leaves_no_temp_file(self):
        s = self.server
        self.seed('{"accepted": ["Anthropic"], "at": 1}')
        with mock.patch.object(s.os, "replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
            s.consent_store(["Anthropic", "OpenAI"])
        self.assertEqual([p.name for p in self.record.parent.iterdir()], ["consent.json"])
        self.assertEqual(s.consent_record()["accepted"], ["Anthropic"], "the old record is whole")

    def test_covered_needs_every_current_receiver(self):
        s = self.server
        s.consent_store(["Anthropic"])
        self.assertTrue(s.covered())
        self.nixi("codex")
        self.assertFalse(s.covered(), "a yes for Anthropic does not cover OpenAI")
        s.consent_store(["Anthropic", "OpenAI"])
        self.assertTrue(s.covered())
        with mock.patch.object(s, "nixi_conf", return_value={"agent": "claude"}):
            self.assertTrue(s.covered())
            with mock.patch.dict(os.environ, {"ANTHROPIC_BASE_URL": "https://example.invalid"}):
                self.assertFalse(s.covered(), "a changed environment is a new receiver")

    def test_covered_asks_about_the_process_handed_in(self):
        s = self.server
        s.consent_store(["Anthropic"])
        self.nixi("claude")
        self.assertTrue(s.covered())
        self.assertFalse(s.covered(types.SimpleNamespace(nixi_agent="codex", poll=lambda: None)))

    def test_the_settings_file_cannot_accept(self):
        s = self.server
        self.assertNotIn("consent", " ".join(s.DEFAULTS).lower())
        with mock.patch.dict(s.CFG, {"consent": {"accepted": ["Anthropic"]}, "accepted": ["Anthropic"]}):
            self.assertFalse(s.covered())


class WithdrawTest(_ConsentBase):
    def test_withdraw_removes_the_record_and_the_screenshots(self):
        s = self.server
        s.consent_store(["Anthropic"])
        self.shots.mkdir(parents=True)
        for name in ("nixi-20261217-101500-0123456789abcdef.png", "clip.txt"):
            (self.shots / name).write_bytes(b"x")
        self.assertTrue(s.covered())
        s.withdraw()
        self.assertFalse(self.record.exists())
        self.assertEqual(list(self.shots.iterdir()), [])
        self.assertFalse(s.covered())

    def test_withdraw_with_nothing_to_remove(self):
        self.server.withdraw()                              # no record, no folder: nothing to do, and no error
        self.assertFalse(self.record.exists())
        self.assertFalse(self.shots.exists())


class _ApiBase(_ConsentBase):
    """The endpoints, through the real dispatcher: POST /api/consent (yes, deny, withdraw) and GET /api/consent."""

    def setUp(self):
        super().setUp()
        self.addCleanup(self.forget)

    def forget(self):
        ask = getattr(self.server, "CONSENT", None)
        if ask is not None:
            with self.server.CONSENT_LOCK:
                ask.update(nonce=None, receivers=[], until=0.0)

    def call(self, method, body=None, token=None):
        s = self.server
        h = object.__new__(s.Handler)
        h.path = "/api/consent"
        h.headers = {"X-Nixi-Token": s.TOKEN if token is None else token}
        h._host_ok = lambda: True
        h._body = lambda: json.dumps(body or {}).encode()
        h._json = mock.Mock()
        getattr(h, "do_" + method)()
        h._json.assert_called_once()
        a = h._json.call_args.args
        return a[0], (a[1] if len(a) > 1 else 200)

    def post(self, body, token=None):
        return self.call("POST", body, token)

    def accepted(self):
        return self.server.consent_record()["accepted"]

    def refused(self, nonce, why):
        got, code = self.post({"nonce": nonce})
        self.assertEqual((got.get("ok"), code), (False, 403), why)


class SettingsApiTest(_ApiBase):
    def test_get_names_the_receivers_and_the_yes(self):
        s = self.server
        self.assertEqual(self.call("GET"), ({"receivers": ["Anthropic"], "accepted": [], "when": None}, 200))
        with mock.patch.object(s.time, "time", return_value=1797500000):
            s.consent_store(["Anthropic"])
        self.nixi("codex")
        self.assertEqual(self.call("GET"), ({"receivers": ["OpenAI"], "accepted": ["Anthropic"], "when": 1797500000}, 200))

    def test_get_needs_the_page_token(self):
        for tok in (self.server.TOOL_TOKEN, "", "x"):
            with self.subTest(token=tok):
                got, code = self.call("GET", token=tok)
                self.assertEqual(code, 403)
                self.assertNotIn("receivers", got)

    def test_withdraw_through_the_handler(self):
        s = self.server
        s.consent_store(["Anthropic"])
        self.shots.mkdir(parents=True)
        (self.shots / "nixi-20261217-101500-0123456789abcdef.png").write_bytes(b"x")
        got, code = self.post({"withdraw": True})
        self.assertFalse(self.record.exists(), "withdraw removes the record")
        self.assertEqual((got, code), ({"ok": True}, 200))
        self.assertEqual(list(self.shots.iterdir()), [])
        self.assertFalse(s.covered())
        self.assertIsNotNone(s.consent_ask(), "the next capture asks")

    def test_withdraw_needs_the_page_token(self):
        s = self.server
        s.consent_store(["Anthropic"])
        got, code = self.post({"withdraw": True}, token=s.TOOL_TOKEN)
        self.assertEqual((got, code), ({"error": "forbidden"}, 403))
        self.assertEqual(self.accepted(), ["Anthropic"])

    def test_a_failed_withdraw_answers_an_error(self):
        s = self.server
        s.consent_store(["Anthropic"])
        with mock.patch.object(s.Path, "unlink", side_effect=OSError("read-only")):
            got, code = self.post({"withdraw": True})
        self.assertEqual((got.get("ok"), code), (False, 500))


class YesTest(_ApiBase):
    def test_a_yes_stores_the_issued_receivers(self):
        s = self.server
        q = s.consent_ask()
        self.assertEqual((q["receivers"], q["new"]), (["Anthropic"], ["Anthropic"]))
        self.assertEqual(self.post({"nonce": q["nonce"]}), ({"ok": True}, 200))
        self.assertEqual(self.accepted(), ["Anthropic"], "the record holds the issued receivers")
        self.assertTrue(s.covered())
        self.assertIsNone(s.consent_ask(), "covered: nothing to ask")

    def test_a_yes_keeps_what_was_accepted_before(self):
        s = self.server
        s.consent_store(["Anthropic"])
        self.nixi("codex")
        q = s.consent_ask()
        self.assertEqual((q["receivers"], q["new"]), (["OpenAI"], ["OpenAI"]))
        self.assertEqual(self.post({"nonce": q["nonce"]})[1], 200)
        self.assertEqual(self.accepted(), ["Anthropic", "OpenAI"])

    def test_the_tool_token_is_refused(self):
        s = self.server
        self.assertNotIn("/api/consent", s.TOOL_PATHS)
        q = s.consent_ask()
        for tok in (s.TOOL_TOKEN, "", "x"):
            with self.subTest(token=tok):
                self.assertEqual(self.post({"nonce": q["nonce"]}, token=tok), ({"error": "forbidden"}, 403))
                self.assertEqual(self.post({"deny": True}, token=tok), ({"error": "forbidden"}, 403))
        self.assertEqual(self.accepted(), [])
        self.assertEqual(self.post({"nonce": q["nonce"]})[1], 200, "the refused tries did not use the nonce up")

    def test_a_nonce_works_once(self):
        q = self.server.consent_ask()
        self.assertEqual(self.post({"nonce": q["nonce"]})[1], 200)
        self.record.unlink()
        self.refused(q["nonce"], "used")
        self.assertEqual(self.accepted(), [])

    def test_an_unknown_or_missing_nonce_is_refused(self):
        q = self.server.consent_ask()
        for bad in ("nope", "", None, 5, ["x"], {"a": 1}, q["nonce"] + "x", q["nonce"][:-1], "é"):
            with self.subTest(nonce=bad):
                self.refused(bad, "unknown")
        self.assertEqual(self.accepted(), [])

    def test_a_yes_with_no_question_open_is_refused(self):
        self.refused("", "nothing was asked")
        self.refused(None, "nothing was asked")
        self.assertEqual(self.accepted(), [])

    def test_a_nonce_lapses_after_60_seconds(self):
        s = self.server
        q = s.consent_ask()
        now = time.monotonic()
        with mock.patch.object(s.time, "monotonic", return_value=now + 59):
            self.assertEqual(s.consent_ask()["nonce"], q["nonce"], "still the same question")
        with mock.patch.object(s.time, "monotonic", return_value=now + 61):
            self.refused(q["nonce"], "lapsed")
        self.refused(q["nonce"], "a lapsed nonce stays dead")
        self.assertEqual(self.accepted(), [])
        self.assertNotEqual(s.consent_ask()["nonce"], q["nonce"])

    def test_names_in_the_body_are_ignored(self):
        s = self.server
        q = s.consent_ask()
        got, code = self.post({"nonce": q["nonce"], "receivers": ["OpenAI"], "accepted": ["OpenAI"], "new": ["OpenAI"]})
        self.assertEqual(code, 200)
        self.assertEqual(self.accepted(), ["Anthropic"])

    def test_the_server_stores_what_it_asked_about_not_what_is_current_now(self):
        s = self.server
        q = s.consent_ask()                                  # asked about Anthropic
        with mock.patch.dict(os.environ, {"ANTHROPIC_BASE_URL": "https://example.invalid"}):
            self.assertEqual(self.post({"nonce": q["nonce"]})[1], 200)
            self.assertEqual(self.accepted(), ["Anthropic"])
            self.assertFalse(s.covered(), "the new receiver was never shown, so it is not covered")

    def test_a_failed_write_answers_an_error_and_stores_nothing(self):
        s = self.server
        q = s.consent_ask()
        with mock.patch.object(s.os, "replace", side_effect=OSError("disk full")):
            got, code = self.post({"nonce": q["nonce"]})
        self.assertEqual((got.get("ok"), code), (False, 500))
        self.assertEqual(self.accepted(), [])
        self.assertFalse(s.covered())
        self.refused(q["nonce"], "the nonce was used up before the write")

    def test_deny_kills_the_question_and_stores_nothing(self):
        s = self.server
        q = s.consent_ask()
        self.assertEqual(self.post({"deny": True}), ({"ok": True}, 200))
        self.refused(q["nonce"], "denied")
        self.assertEqual(self.accepted(), [])
        self.assertNotEqual(s.consent_ask()["nonce"], q["nonce"], "asking again is a new question")

    def test_deny_for_an_older_card_leaves_the_open_question(self):
        s = self.server
        old = s.consent_ask()["nonce"]
        self.nixi("codex")
        new = s.consent_ask()["nonce"]
        self.assertEqual(self.post({"deny": old})[1], 200)
        self.assertEqual(self.post({"nonce": new}), ({"ok": True}, 200))

    def test_deny_wins_over_a_nonce_in_the_same_body(self):
        q = self.server.consent_ask()
        self.post({"deny": True, "nonce": q["nonce"]})
        self.assertEqual(self.accepted(), [])

    def test_withdraw_kills_a_pending_nonce(self):
        q = self.server.consent_ask()
        self.assertEqual(self.post({"withdraw": True}), ({"ok": True}, 200))
        self.refused(q["nonce"], "withdrawn")
        self.assertEqual(self.accepted(), [])

    def test_withdraw_raises_the_counter(self):
        s = self.server
        before = s.CONSENT["withdrawn"]
        self.post({"withdraw": True})
        self.assertEqual(s.CONSENT["withdrawn"], before + 1)

    def test_a_body_that_is_not_an_object_is_refused(self):
        s = self.server
        s.consent_store(["Anthropic"])
        got, code = self.post(["withdraw"])
        self.assertEqual(code, 400)
        self.assertEqual(self.accepted(), ["Anthropic"])

    def test_eleven_on_still_needs_its_own_confirm(self):
        s = self.server
        s.consent_store(["Anthropic"])                       # a yes for pictures says nothing about the cloud voice
        with mock.patch.dict(s.CFG, {"eleven_on": False}), mock.patch.object(s, "save_config"):
            h = object.__new__(s.Handler)
            h.path = "/api/settings"
            h.headers = {"X-Nixi-Token": s.TOKEN}
            h._host_ok = lambda: True
            h._body = lambda: json.dumps({"eleven_on": True}).encode()
            h._json = mock.Mock()
            h.do_POST()
            self.assertIsNot(s.CFG.get("eleven_on"), True)
            self.assertGreaterEqual(h._json.call_args.args[1], 400)


class OneQuestionTest(_ApiBase):
    def test_requests_at_the_same_time_get_one_nonce(self):
        s = self.server
        gate, got = threading.Barrier(8), []
        def ask():
            gate.wait(5)
            got.append(s.consent_ask())
        ts = [threading.Thread(target=ask) for _ in range(8)]
        [t.start() for t in ts]
        [t.join(10) for t in ts]
        self.assertEqual(len(got), 8)
        self.assertEqual(len({q["nonce"] for q in got}), 1)
        self.assertEqual(self.post({"nonce": got[0]["nonce"]})[1], 200)

    def test_the_same_question_keeps_its_deadline(self):
        s = self.server
        now = time.monotonic()
        with mock.patch.object(s.time, "monotonic", return_value=now):
            q = s.consent_ask()
        with mock.patch.object(s.time, "monotonic", return_value=now + 40):
            self.assertEqual(s.consent_ask()["nonce"], q["nonce"])
        with mock.patch.object(s.time, "monotonic", return_value=now + 61):
            self.refused(q["nonce"], "asking again did not push the 60 seconds out")

    def test_other_receivers_replace_the_question(self):
        s = self.server
        old = s.consent_ask()
        self.nixi("codex")
        new = s.consent_ask()
        self.assertNotEqual(new["nonce"], old["nonce"])
        self.assertEqual(new["receivers"], ["OpenAI"])
        self.refused(old["nonce"], "replaced")
        self.assertEqual(self.post({"nonce": new["nonce"]})[1], 200)
        self.assertEqual(self.accepted(), ["OpenAI"], "the replaced question's receivers were not accepted")

    def test_the_question_names_what_is_new(self):
        s = self.server
        s.consent_store(["Anthropic"])
        self.nixi("codex")
        q = s.consent_ask()
        self.assertEqual(sorted(q), ["new", "nonce", "receivers"])
        self.assertEqual((q["receivers"], q["new"]), (["OpenAI"], ["OpenAI"]))
        self.assertGreaterEqual(len(q["nonce"]), 22)


class YesAgainstWithdrawTest(_ApiBase):
    """Both lock orders for one issued nonce, each forced from inside the lock."""

    def run_bg(self, body):
        out = {}
        t = threading.Thread(target=lambda: out.update(got=self.post(body)), daemon=True)
        t.start()
        return t, out

    def hold(self, name, target):
        """Wrap `target.name` so its first call says it is inside and then waits to be let go."""
        inside, go, real = threading.Event(), threading.Event(), getattr(target, name)
        def held(*a, **kw):
            inside.set()
            self.assertTrue(go.wait(10))
            return real(*a, **kw)
        patch = mock.patch.object(target, name, side_effect=held)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(go.set)
        return inside, go

    def test_yes_first_then_withdraw(self):
        s = self.server
        q = s.consent_ask()
        inside, go = self.hold("consent_store", s)           # the yes is writing the record, inside the lock
        yes, yes_out = self.run_bg({"nonce": q["nonce"]})
        self.assertTrue(inside.wait(10))
        wd, wd_out = self.run_bg({"withdraw": True})
        wd.join(0.3)
        self.assertTrue(wd.is_alive(), "withdraw waits for the yes")
        self.assertTrue(s.CONSENT_LOCK.locked())
        go.set()
        yes.join(10)
        wd.join(10)
        self.assertEqual(yes_out["got"], ({"ok": True}, 200), "the record was written")
        self.assertEqual(wd_out["got"], ({"ok": True}, 200))
        self.assertFalse(self.record.exists(), "then withdraw deleted it")
        self.refused(q["nonce"], "used")

    def test_withdraw_first_then_yes(self):
        s = self.server
        s.consent_store(["OpenAI"])
        q = s.consent_ask()
        inside, go = self.hold("consent_forget", s)          # withdraw is deleting, inside the lock
        wd, wd_out = self.run_bg({"withdraw": True})
        self.assertTrue(inside.wait(10))
        yes, yes_out = self.run_bg({"nonce": q["nonce"]})
        yes.join(0.3)
        self.assertTrue(yes.is_alive(), "the yes waits for withdraw")
        self.assertTrue(s.CONSENT_LOCK.locked())
        go.set()
        wd.join(10)
        yes.join(10)
        self.assertEqual(wd_out["got"], ({"ok": True}, 200))
        self.assertEqual(yes_out["got"][1], 403, "the yes is refused")
        self.assertFalse(self.record.exists())
        self.refused(q["nonce"], "dead")
