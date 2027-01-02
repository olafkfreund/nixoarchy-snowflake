"""#210: who receives your pictures. The record that decides whether a screenshot, camera frame or clipboard picture
may leave: computed receivers, consent.json, covered() and withdraw()."""

import io
import json
import os
import queue
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time
import types
from pathlib import Path
from unittest import mock

import nixi_env
import test_camera as cam
from test_speakable import REPO_ROOT, _ServerEnv

ELSEWHERE = ("ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")
ENV_PROVIDER = "the Claude provider set in your environment"


class _ConsentBase(_ServerEnv):
    """A throwaway data folder and screenshot folder; direct mode and a clean environment unless a test says otherwise."""

    def setUp(self):
        super().setUp()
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
                     '{"accepted": ["Anthropic", null]}', '{"at": 5}', "\udcff",
                     '{"accepted": ["Anthropic"]}', '{"accepted": ["Anthropic"], "at": null}',
                     '{"accepted": ["Anthropic"], "at": "2026-12-17"}', '{"accepted": ["Anthropic"], "at": true}',
                     '{"accepted": ["Anthropic"], "at": [1]}'):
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
        self.enterContext(mock.patch.dict(self.server.CLICK, claimed=True, spoiled=False))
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
        h.headers = {"X-Nixi-Token": s.TOKEN if token is None else token, "X-Nixi-Click": s.CLICK_KEY}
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


# ---------------------------------------------------------------------------------------------------------------------
# Step 4: the gate before every path that sends a picture.

FAKE_GRIM = """#!{exe} -I
import os, sys, time
out, d = sys.argv[-1], os.environ["NIXI_TEST_GRIM_DIR"]
first = False
if os.environ.get("NIXI_TEST_GRIM_HOLD_FIRST"):
    try:
        os.mkdir(os.path.join(d, "first"))
        first = True
    except FileExistsError:
        pass
while first and not os.path.exists(os.path.join(d, "go")):
    time.sleep(0.02)
with open(out, "wb") as f:
    f.write(b"png")
sys.exit(1 if first or os.environ.get("NIXI_TEST_GRIM_FAIL") else 0)
"""
SHOT_NAME = re.compile(r"nixi-\d{8}-\d{6}-[0-9a-f]{16}\.png")


class Held:
    """A place a test stops another thread at: wait for `inside`, look around, then `go`."""

    def __init__(self):
        self.inside, self.go = threading.Event(), threading.Event()

    def __call__(self, *a, **kw):
        self.inside.set()
        if not self.go.wait(15):
            raise AssertionError("never let go")


class FakeIn:
    def __init__(self, hold=None, when=lambda s: True):
        self.data, self.closed, self.hold, self.when = "", False, hold, when
        self.on_prompt = None

    def write(self, s):
        if self.hold and self.when(s):
            hold, self.hold = self.hold, None
            hold()
        self.data += s
        if self.on_prompt and is_prompt(s):
            answer, self.on_prompt = self.on_prompt, None
            answer()

    def flush(self):
        pass

    def close(self):
        self.closed = True


class FakeProc:
    """A sender's process: what reaches `stdin.data` was sent."""

    def __init__(self, lines=('{"type": "done"}\n',), agent="", hold=None, when=lambda s: True):
        self.stdin, self.stdout, self.stderr = FakeIn(hold, when), iter(lines), iter(())
        self.nixi_agent, self.pid, self.returncode, self.dead = agent, 4194000, 0, False
        self.on_poll, self.prompted = None, True      # (a bridge that has had its first question: start() returns it as it is)
        self.q = queue.Queue()                   # what the bridge reader hands run_bridge (#253): the lines, then the end,
        self.stdin.on_prompt = lambda: [self.q.put(o) for o in [*map(json.loads, lines), None]]   # once the prompt is written

    def poll(self):
        if self.on_poll:
            hook, self.on_poll = self.on_poll, None
            hook()
        return 0 if self.dead else None

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.dead = True


def is_prompt(s):
    return '"type": "prompt"' in s


class _GateBase(_ApiBase, cam._CamBase):
    """Direct mode, no record, a fake camera and a fake screenshot tool; turns go through the real /api/ask."""

    ask = cam.CameraTurnTest.ask
    cam_files = cam.CameraTurnTest.cam_files
    bridged = cam.CameraTurnTest.bridged
    bridge_prompts = cam.CameraTurnTest.bridge_prompts

    def setUp(self):
        super().setUp()
        s = self.server
        for patch in (mock.patch.object(s, "hist_add"), mock.patch.object(s.recall, "add"),
                      mock.patch.object(s, "stages_on", return_value=False), mock.patch.object(s, "auto_compact"),
                      mock.patch.object(s.BUS, "pub"), mock.patch.object(s, "mail_on_screen", return_value=False),
                      mock.patch.object(s, "presence_line", return_value="")):
            patch.start()
            self.addCleanup(patch.stop)
        self.pub = s.BUS.pub
        s.ST.stopped = False
        self.addCleanup(setattr, s.ST, "stopped", False)
        self.record.unlink(missing_ok=True)
        self.shots.mkdir(parents=True, exist_ok=True)

    # -- helpers ------------------------------------------------------------------------------------------------------
    def accept(self, *names):
        self.server.consent_store(list(names) or self.server.picture_receivers())

    def cards(self):
        return [c.kwargs for c in self.pub.call_args_list if c.kwargs.get("t") == "consent"]

    def wait_card(self, n=1):
        end = time.monotonic() + 10
        while len(self.cards()) < n:
            self.assertLess(time.monotonic(), end, "no card was shown")
            time.sleep(0.01)
        return self.cards()[n - 1]

    def bg(self, fn, *a):
        out = {}
        th = threading.Thread(target=lambda: out.update(got=fn(*a)), daemon=True)
        th.start()
        self.addCleanup(th.join, 10)
        return th, out

    def done(self, th, out):
        th.join(15)
        self.assertFalse(th.is_alive(), "still waiting")
        return out["got"]

    def shoot(self, kind="screen", token=None, **body):
        s = self.server
        h = object.__new__(s.Handler)
        h.path = "/api/capture"
        h.headers = {"X-Nixi-Token": s.TOKEN if token is None else token}
        h._host_ok = lambda: True
        h._body = lambda: json.dumps({"kind": kind, **body}).encode()
        h._json = mock.Mock()
        h.do_POST()
        h._json.assert_called_once()
        a = h._json.call_args.args
        return a[0], (a[1] if len(a) > 1 else 200)

    def fake_capture(self, hold=None):
        """`capture` replaced: writes a picture into the screenshot folder and returns it."""
        def shot(kind, **_):
            if hold:
                hold()
            out = self.shots / f"nixi-fake-{len(list(self.shots.iterdir()))}.png"
            out.write_bytes(b"png")
            return {"kind": kind, "path": str(out), "label": "screenshot"}
        patch = mock.patch.object(self.server, "capture", side_effect=shot)
        self.addCleanup(patch.stop)
        return patch.start()

    def grim(self, **env):
        """The real capture() with a fake screenshot tool as the only program on PATH."""
        tool = self.bin / "grim"
        tool.write_text(FAKE_GRIM.format(exe=sys.executable))
        tool.chmod(0o755)
        self.gdir = Path(tempfile.mkdtemp(prefix="grim-", dir=self.dir))
        patch = mock.patch.dict(os.environ, {"PATH": str(self.bin), "WAYLAND_DISPLAY": "wayland-test",
                                             "HYPRLAND_INSTANCE_SIGNATURE": "", "NIXI_TEST_GRIM_DIR": str(self.gdir), **env})
        for patch in (patch, mock.patch.object(self.server.Desk, "instance", return_value=None)):    # (not Hyprland: #265)
            patch.start()
            self.addCleanup(patch.stop)

    def picture(self):
        f = self.dir / "attached.png"
        f.write_bytes(b"png")
        return {"kind": "screen", "path": str(f), "label": "screenshot"}

    def agent(self, *results):
        """A fake in place of run_claude and of run_bridge: records each call, answers `results` in turn (default: done)."""
        calls, todo = [], list(results)
        def run(prompt, emit, *a):
            calls.append(prompt)
            r = todo.pop(0) if todo else "done"
            if callable(r):
                r = r()
            if r == "done":
                emit(t="result", text="ok", is_error=False)
            return r
        for name in ("run_claude", "run_bridge"):
            patch = mock.patch.object(self.server, name, side_effect=run)
            patch.start()
            self.addCleanup(patch.stop)
        return calls

    def nothing_sent(self, events):
        self.assertTrue(any(e.get("t") == "error" and "Nothing was sent" in e.get("text", "") for e in events), events)

    def live_bridge(self, proc, images=True):
        s = self.server
        for patch in (mock.patch.object(s, "BRIDGED", True), mock.patch.object(s, "nixi_conf", return_value={}),
                      mock.patch.object(s.BRIDGE, "proc", proc), mock.patch.object(s.BRIDGE, "images", images),
                      mock.patch.object(s, "location", return_value={"chosen": False})):
            patch.start()
            self.addCleanup(patch.stop)

    def emits(self):
        got = []
        return got, lambda **kw: got.append(kw)


class CaptureGateTest(_GateBase):
    def test_capture_asks_first_and_takes_nothing(self):
        s, cap = self.server, self.fake_capture()
        for kind in ("screen", "window", "region", "clipboard"):
            with self.subTest(kind=kind):
                got, code = self.shoot(kind)
                cap.assert_not_called()
                self.assertEqual(sorted(got), ["consent"], "capture is not called: the answer is the card")
                self.assertEqual(code, 409)
                self.assertEqual(sorted(got["consent"]), ["new", "nonce", "receivers"])
                self.assertEqual((got["consent"]["receivers"], got["consent"]["new"]), (["Anthropic"], ["Anthropic"]))
        self.assertEqual(len({c["nonce"] for c in self.cards()}), 1, "one question, however often it is asked")
        self.assertEqual(self.cards()[0], {"t": "consent", **got["consent"]}, "the same goes out on the bus")
        self.assertEqual(list(self.shots.iterdir()), [])

    def test_after_yes_the_capture_runs_and_is_not_asked_again(self):
        cap = self.fake_capture()
        q = self.shoot()[0]["consent"]
        self.assertEqual(self.post({"nonce": q["nonce"]}), ({"ok": True}, 200))
        for _ in range(2):
            got, code = self.shoot()
            self.assertEqual(code, 200)
            self.assertTrue(Path(got["path"]).is_file())
        self.assertEqual(cap.call_count, 2)
        self.assertEqual(len(self.cards()), 1, "no second card")

    def test_a_second_server_on_the_same_data_folder_does_not_ask(self):
        s = self.server
        home = Path(tempfile.mkdtemp(prefix="second-", dir=self.dir))
        env = {k: v for k, v in os.environ.items() if k not in ELSEWHERE}
        for k, d in (("HOME", ""), ("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state")):
            env[k] = str(home / d)
            os.makedirs(env[k], exist_ok=True)
        env.pop("XDG_CACHE_HOME", None)
        code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import server; "
                "print('GOT', json.dumps([server.covered(), server.consent_ask(), str(server.CONSENT_PATH)]))")
        def second():
            r = subprocess.run([sys.executable, "-B", "-c", code, str(REPO_ROOT / "app")], env=nixi_env.server_env(env, home),
                               capture_output=True, text=True, timeout=120)
            line = [l for l in r.stdout.splitlines() if l.startswith("GOT ")]
            self.assertTrue(line, r.stderr[-2000:])
            return json.loads(line[-1][4:])
        there = home / "data" / "nixi-companion" / "consent.json"
        with mock.patch.object(s, "CONSENT_PATH", there):
            self.fake_capture()
            q = self.shoot()[0]["consent"]
            covered, asked, path = second()
            self.assertEqual((covered, asked["receivers"], path), (False, ["Anthropic"], str(there)), "before the yes it asks too")
            self.post({"nonce": q["nonce"]})
            self.assertIn("path", self.shoot()[0])
        self.assertEqual(second()[:2], [True, None], "the yes outlives the server that took it")

    def test_the_existing_refusals_still_come_first(self):
        s, cap = self.server, self.fake_capture()
        cases = (("camera", {}, s.TOKEN, "forbidden"),
                 ("screen", {"BRIDGED": True}, s.TOKEN, "off in nixi mode"),
                 ("screen", {"mail_on_screen": mock.Mock(return_value=True)}, s.TOKEN, "mail is on screen"),
                 ("screen", {"phone_on_screen": mock.Mock(return_value=True)}, s.TOKEN, "phone messages are on screen"),
                 ("clipboard", {}, s.TOOL_TOKEN, "forbidden"))
        for kind, patches, tok, why in cases:
            with self.subTest(why=why, kind=kind), mock.patch.multiple(s, **patches) if patches else mock.patch.dict({}):
                self.assertEqual(self.shoot(kind, tok), ({"error": why}, 403))
        cap.assert_not_called()
        self.assertEqual(self.cards(), [], "a refused capture asks nothing")
        self.assertIsNone(s.CONSENT["nonce"])

    def test_an_agent_started_capture_is_told_to_ask_the_user(self):
        s, cap = self.server, self.fake_capture()
        got, code = self.shoot("screen", s.TOOL_TOKEN)
        cap.assert_not_called()
        self.assertEqual(code, 403)
        self.assertEqual(sorted(got), ["error"])
        self.assertIn("ask them", got["error"])
        self.assertEqual(len(self.cards()), 1, "the card still appears")
        self.assertNotIn(self.cards()[0]["nonce"], json.dumps(got), "the agent never holds the nonce")
        self.post({"nonce": self.cards()[0]["nonce"]})
        got, code = self.shoot("screen", s.TOOL_TOKEN)
        self.assertEqual((code, got["kind"]), (200, "screen"))
        self.pub.assert_any_call(t="saw", kind="screen")

    def test_the_tool_token_cannot_ask_as_you(self):
        s, cap = self.server, self.fake_capture()
        self.accept()
        h = lambda tok, by: self.shoot("screen", tok, by=by)
        h(s.TOOL_TOKEN, "user")
        cap.assert_called_with("screen", by="claude")
        h(s.TOKEN, "claude")
        cap.assert_called_with("screen", by="claude")
        h(s.TOKEN, "user")
        cap.assert_called_with("screen", by="user")

    def test_a_capture_error_is_still_the_answer_when_nothing_was_taken_back(self):
        self.accept()
        with mock.patch.object(self.server, "capture", side_effect=RuntimeError("no screenshot tool")):
            self.assertEqual(self.shoot(), ({"error": "no screenshot tool"}, 400))

    def test_a_take_back_wins_over_a_capture_in_flight(self):
        hold = Held()
        self.accept()
        self.fake_capture(hold)
        th, out = self.bg(self.shoot)
        self.assertTrue(hold.inside.wait(10))                 # past the gate, before it writes
        self.assertEqual(self.post({"withdraw": True}), ({"ok": True}, 200))
        hold.go.set()
        got, code = self.done(th, out)
        self.assertEqual(list(self.shots.iterdir()), [], "the screenshot folder is empty")
        self.assertEqual((sorted(got), code), (["consent"], 409), "the requester gets the consent answer, not a path")
        self.assertEqual(got["consent"]["receivers"], ["Anthropic"])


class CaptureFileTest(_GateBase):
    def test_each_capture_has_its_own_file(self):
        s = self.server
        self.grim()
        with mock.patch.object(s.time, "strftime", return_value="20261217-101500"):
            a, b = s.capture("screen")["path"], s.capture("screen")["path"]
        self.assertNotEqual(a, b)
        for path in (a, b):
            self.assertRegex(Path(path).name, SHOT_NAME, "16 hex characters")
            self.assertTrue(Path(path).is_file())

    def test_capture_cleans_up_when_it_fails(self):
        s = self.server
        self.grim(NIXI_TEST_GRIM_FAIL="1")                    # the tool writes its file, then exits non-zero
        with self.assertRaises(RuntimeError) as cm:
            s.capture("screen")
        self.assertIn("screenshot failed", str(cm.exception))
        self.assertEqual(list(self.shots.iterdir()), [], "the file is gone")

    def test_capture_cleans_up_when_the_phone_shows_up(self):
        s = self.server
        self.grim()
        with mock.patch.object(s, "phone_on_screen", return_value=True), self.assertRaises(RuntimeError):
            s.capture("screen")
        self.assertEqual(list(self.shots.iterdir()), [])

    def test_a_capture_that_fails_after_a_take_back_spares_the_newer_picture(self):
        self.grim(NIXI_TEST_GRIM_HOLD_FIRST="1")              # the first screenshot command waits, then writes and fails
        self.accept()
        old, old_out = self.bg(self.shoot)
        end = time.monotonic() + 10
        while not (self.gdir / "first").exists():
            self.assertLess(time.monotonic(), end)
            time.sleep(0.01)
        self.assertEqual(self.post({"withdraw": True})[1], 200)
        self.assertEqual(list(self.shots.iterdir()), [])
        q = self.shoot()[0]["consent"]                        # a new question, a new yes, a second capture to its end
        self.assertEqual(self.post({"nonce": q["nonce"]})[1], 200)
        new, code = self.shoot()
        self.assertEqual(code, 200)
        self.assertRegex(Path(new["path"]).name, SHOT_NAME)
        (self.gdir / "go").write_text("")                     # now the old command writes its file and exits non-zero
        got, code = self.done(old, old_out)
        self.assertEqual((sorted(got), code), (["consent"], 409), "the old requester gets the consent answer, not a path or the error")
        self.assertEqual([p.name for p in self.shots.iterdir()], [Path(new["path"]).name], "nothing of the old capture is left")
        self.assertEqual(Path(new["path"]).read_bytes(), b"png")


class AskGateTest(_GateBase):
    def test_an_ask_with_attachments_answers_409_and_starts_no_stream(self):
        calls = self.agent()
        events, got = self.ask({"prompt": "what is this?", "attach": [self.picture()]})
        self.assertEqual(calls, [], "the sender was not called")
        self.assertEqual(got.get("code"), 409)
        self.assertEqual(sorted(got["obj"]), ["consent"])
        self.assertEqual(got["obj"]["consent"]["receivers"], ["Anthropic"])
        self.assertEqual(events, [], "no stream")
        self.assertFalse(self.server.ST.lock.locked())
        self.assertEqual(self.cards(), [{"t": "consent", **got["obj"]["consent"]}])

    def test_clipboard_text_asks_too(self):
        calls = self.agent()
        _, got = self.ask({"prompt": "fix this", "attach": [{"kind": "clip", "text": "some copied words"}]})
        self.assertEqual((got.get("code"), calls), (409, []))

    def test_after_yes_the_same_ask_is_sent_with_its_attachment(self):
        calls = self.agent()
        body = {"prompt": "what is this?", "attach": [self.picture()]}
        _, got = self.ask(body)
        self.post({"nonce": got["obj"]["consent"]["nonce"]})
        events, got = self.ask(body)
        self.assertEqual(got, {})
        self.assertEqual(len(calls), 1)
        self.assertIn(body["attach"][0]["path"], calls[0])
        self.assertEqual(len(self.cards()), 1)

    def test_a_text_prompt_needs_no_record(self):
        calls = self.agent()
        events, got = self.ask({"prompt": "hello"})
        self.assertEqual((calls, got), (["hello"], {}))
        with mock.patch.object(self.server, "BRIDGED", True):
            self.ask({"prompt": "hello again"})
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.cards(), [])
        self.assertFalse(self.record.exists())

    def test_a_text_prompt_is_written_by_the_real_senders_with_no_record(self):
        s = self.server
        proc = FakeProc(lines=('{"type": "result", "result": "ok"}\n',))
        with mock.patch.object(s, "claude_bin", return_value="/fake/claude"), mock.patch.object(s, "build_cmd", return_value=["/fake/claude"]), \
                mock.patch.object(s.subprocess, "Popen", return_value=proc):
            got, emit = self.emits()
            self.assertEqual(s.run_claude("hello", emit, False), "done")
        self.assertEqual((proc.stdin.data, proc.stdin.closed), ("hello", True))
        bridge = FakeProc()
        self.live_bridge(bridge)
        got, emit = self.emits()
        s.run_bridge("hello", emit)
        self.assertEqual(bridge.stdin.data.count('"type": "prompt"'), 1, got)

    # -- before every sender, with a fake in place of run_claude and of run_bridge -------------------------------------
    def take_back_before_the_sender(self, bridged):
        s = self.server
        calls = self.agent()
        self.accept()
        take_back = lambda: self.post({"withdraw": True}) and ""        # after the prompt was built, before the send
        with mock.patch.object(s, "BRIDGED", bridged), mock.patch.object(s, "nixi_conf", return_value={}), \
                mock.patch.object(s, "presence_line", side_effect=take_back):
            events, got = self.ask({"prompt": "what is this?", "attach": [self.picture()]})
        self.assertEqual(calls, [], "the sender was not called")
        self.nothing_sent(events)
        self.assertEqual(events[-1], {"t": "done"})
        self.assertFalse(s.ST.holds)

    def test_taken_back_before_the_send_in_direct_mode(self):
        self.take_back_before_the_sender(False)

    def test_taken_back_before_the_send_in_nixi_mode(self):
        self.take_back_before_the_sender(True)

    def take_back_before_the_retry(self, bridged):
        s = self.server
        def first():
            self.post({"withdraw": True})
            return "retry_fresh"
        calls = self.agent(first)
        self.accept()
        with mock.patch.object(s, "BRIDGED", bridged), mock.patch.object(s, "nixi_conf", return_value={}), \
                mock.patch.object(s.ST, "save"), mock.patch.object(s.APPROVALS, "reset"):
            events, _ = self.ask({"prompt": "what is this?", "attach": [self.picture()]})
        self.assertEqual(len(calls), 1, "the fake receives nothing more")
        self.nothing_sent(events)

    def test_taken_back_before_the_retry_in_direct_mode(self):
        self.take_back_before_the_retry(False)

    def test_taken_back_before_the_retry_in_nixi_mode(self):
        self.take_back_before_the_retry(True)

    def take_back_then_yes(self):
        self.post({"withdraw": True})
        q = self.server.consent_ask()
        self.assertEqual(self.post({"nonce": q["nonce"]}), ({"ok": True}, 200))
        self.assertTrue(self.server.covered())

    def test_a_fresh_yes_does_not_revive_a_frame_that_was_taken_back(self):
        s = self.server
        calls = self.agent()
        self.accept()
        real = s.camera_prompt
        def after_the_frame(frame, inline):                    # the frame exists; the sender has not been called yet
            self.take_back_then_yes()
            return real(frame, inline)
        with mock.patch.object(s, "camera_prompt", side_effect=after_the_frame):
            events, _ = self.ask({"prompt": "how do I look?", "attach": [{"kind": "camera"}]})
        self.assertEqual(len(self.calls()), 1, "the frame was taken")
        self.assertEqual(calls, [], "the old frame is not sent")
        self.nothing_sent(events)
        self.assertEqual(self.cam_files(), [])

    def test_a_fresh_yes_does_not_revive_a_retry(self):
        def first():
            self.take_back_then_yes()
            return "retry_fresh"
        calls = self.agent(first)
        self.accept()
        with mock.patch.object(self.server.ST, "save"), mock.patch.object(self.server.APPROVALS, "reset"):
            events, _ = self.ask({"prompt": "fix this", "attach": [{"kind": "clip", "text": "copied words"}]})
        self.assertEqual(len(calls), 1, "no retry with the old material")
        self.nothing_sent(events)

    def test_a_changed_receiver_before_the_sender_brings_the_card(self):
        s = self.server
        calls = self.agent()
        self.accept("Anthropic")
        conf = {"agent": "claude"}
        def switch():                                          # after the gate passed for Claude, the agent setting changes
            conf["agent"] = "codex"
            return ""
        with mock.patch.object(s, "BRIDGED", True), mock.patch.object(s, "nixi_conf", side_effect=lambda: dict(conf)), \
                mock.patch.object(s.BRIDGE, "proc", None), mock.patch.object(s, "presence_line", side_effect=switch):
            events, _ = self.ask({"prompt": "what is this?", "attach": [self.picture()]})
        self.assertEqual(calls, [])
        self.nothing_sent(events)
        self.assertEqual([(c["receivers"], c["new"]) for c in self.cards()], [(["OpenAI"], ["OpenAI"])],
                         "the card names the receiver that would get it")

    def test_a_retry_with_the_yes_in_place_is_sent_again(self):
        calls = self.agent("retry_fresh")
        self.accept()
        with mock.patch.object(self.server.ST, "save"), mock.patch.object(self.server.APPROVALS, "reset"):
            self.ask({"prompt": "what is this?", "attach": [self.picture()]})
        self.assertEqual(len(calls), 2)


class DirectWriteTest(_GateBase):
    """run_claude's own write, with a fake process in place of Claude Code."""

    def setUp(self):
        super().setUp()
        s = self.server
        self.real_popen = subprocess.Popen
        self.before = None                                     # called when run_claude starts its process
        self.proc = FakeProc(lines=('{"type": "result", "result": "ok"}\n',))
        def popen(cmd, *a, **kw):
            if cmd != ["/fake/claude"]:
                return self.real_popen(cmd, *a, **kw)
            if self.before:
                self.before()
            return self.proc
        for patch in (mock.patch.object(s, "claude_bin", return_value="/fake/claude"),
                      mock.patch.object(s, "build_cmd", return_value=["/fake/claude"]),
                      mock.patch.object(s.subprocess, "Popen", side_effect=popen), mock.patch.object(s.os, "killpg")):
            patch.start()
            self.addCleanup(patch.stop)
        self.killpg = s.os.killpg
        self.body = {"prompt": "what is this?", "attach": [self.picture()]}
        self.accept()

    def test_with_the_yes_the_prompt_is_written_once(self):
        events, _ = self.ask(self.body)
        self.assertEqual(self.proc.stdin.data.count("what is this?"), 1)
        self.assertIn(self.body["attach"][0]["path"], self.proc.stdin.data)
        self.assertTrue(self.proc.stdin.closed)
        self.killpg.assert_not_called()

    def test_taken_back_before_the_final_check(self):
        self.before = hold = Held()                            # after run_claude's entry, before its write
        th, out = self.bg(self.ask, self.body)
        self.assertTrue(hold.inside.wait(10))
        self.assertEqual(self.post({"withdraw": True}), ({"ok": True}, 200))
        hold.go.set()
        events, _ = self.done(th, out)
        self.assertEqual(self.proc.stdin.data, "", "the fake input received nothing")
        self.assertTrue(self.proc.stdin.closed)
        self.nothing_sent(events)
        self.killpg.assert_called_once_with(self.proc.pid, mock.ANY)
        self.assertIsNone(self.server.ST.proc)

    def test_a_take_back_never_waits_for_a_stalled_write(self):
        s = self.server
        hold = self.proc.stdin.hold = Held()                   # Claude Code is alive but has stopped reading: never let go
        self.addCleanup(hold.go.set)
        th, out = self.bg(self.ask, self.body)
        self.assertTrue(hold.inside.wait(10))
        wd, wd_out = self.bg(self.post, {"withdraw": True})
        wd.join(1.5)
        self.assertFalse(wd.is_alive(), "withdraw answered while the write is stalled")
        self.assertEqual(wd_out["got"], ({"ok": True}, 200))
        self.assertFalse(self.record.exists())
        first, self.proc = self.proc, FakeProc()               # a send started after the take-back is refused
        got, emit = self.emits()
        self.assertEqual(s.run_claude("what is this?", emit, False), "done")
        self.assertEqual(self.proc.stdin.data, "", "nothing more is written")
        self.nothing_sent(got)
        hold.go.set()                                          # the write that had started counts as sent before it
        self.done(th, out)
        self.assertEqual(first.stdin.data.count("what is this?"), 1)

    # -- F3: a later yes does not revive what was taken back ------------------------------------------------------------
    def yes_again(self):
        q = self.server.consent_ask()
        self.assertEqual(self.post({"nonce": q["nonce"]}), ({"ok": True}, 200))
        self.assertTrue(self.server.covered())

    def test_a_fresh_yes_does_not_revive_a_prompt_that_was_taken_back(self):
        self.body = {"prompt": "fix this", "attach": [{"kind": "clip", "text": "copied before the take-back"}]}
        self.before = hold = Held()
        th, out = self.bg(self.ask, self.body)
        self.assertTrue(hold.inside.wait(10))                 # the clipboard text is in the prompt, nothing is written yet
        self.assertEqual(self.post({"withdraw": True}), ({"ok": True}, 200))
        self.yes_again()
        hold.go.set()
        events, _ = self.done(th, out)
        self.assertEqual(self.proc.stdin.data, "", "the old prompt is not sent")
        self.nothing_sent(events)
        self.killpg.assert_called_once_with(self.proc.pid, mock.ANY)


class BridgeWriteTest(_GateBase):
    """run_bridge's own write and the bridge's live process, with fake processes."""

    def setUp(self):
        super().setUp()
        # these fakes are live bridges whose stdout ends after their lines: the reader (#253) would retire them at that end
        self.enterContext(mock.patch.object(self.server.Bridge, "_read"))

    def run_turn(self, proc, hold=None, images=None):
        """One run_bridge turn on another thread; `hold` stops it in location(), between its entry check and its send."""
        s = self.server
        got, emit = self.emits()
        if hold:
            s.location.side_effect = lambda: hold() or {"chosen": False}
        th, out = self.bg(lambda: s.run_bridge("look at this", emit, images, proc if images else None))
        return th, out, got

    def test_with_the_yes_the_picture_is_written_once(self):
        proc = FakeProc()
        self.live_bridge(proc)
        self.accept()
        th, out, got = self.run_turn(proc, images=[{"mimeType": "image/jpeg", "data": "QUJD"}])
        self.done(th, out)
        self.assertEqual(proc.stdin.data.count('"type": "prompt"'), 1, got)
        self.assertIn("QUJD", proc.stdin.data)

    def test_no_yes_no_picture_at_the_entry_check(self):
        proc = FakeProc()
        self.live_bridge(proc)
        th, out, got = self.run_turn(proc, images=[{"mimeType": "image/jpeg", "data": "QUJD"}])
        self.done(th, out)
        self.assertEqual(proc.stdin.data, "", "the fake bridge received no picture")
        self.nothing_sent(got)
        self.server.location.assert_not_called()

    def test_the_turn_flag_is_checked_like_a_picture(self):
        s = self.server
        proc = FakeProc()
        self.live_bridge(proc)
        with mock.patch.object(s.ST, "holds", s.consent_mark()):
            th, out, got = self.run_turn(proc)
            self.done(th, out)
        self.assertEqual(proc.stdin.data, "")
        self.nothing_sent(got)

    def test_taken_back_before_the_final_check(self):
        proc, hold = FakeProc(), Held()
        self.live_bridge(proc)
        self.accept()
        th, out, got = self.run_turn(proc, hold, images=[{"mimeType": "image/jpeg", "data": "QUJD"}])
        self.assertTrue(hold.inside.wait(10))
        self.assertEqual(self.post({"withdraw": True}), ({"ok": True}, 200))
        hold.go.set()
        self.done(th, out)
        self.assertEqual(proc.stdin.data, "", "the fake input received nothing")
        self.nothing_sent(got)

    PIC = [{"mimeType": "image/jpeg", "data": "QUJD"}]

    def test_a_take_back_never_waits_for_a_stalled_write(self):
        hold = Held()                                          # the bridge is alive but has stopped reading: never let go
        self.addCleanup(hold.go.set)
        proc = FakeProc(hold=hold, when=is_prompt)
        self.live_bridge(proc)
        self.accept()
        th, out, got = self.run_turn(proc, images=self.PIC)
        self.assertTrue(hold.inside.wait(10))
        self.assertTrue(self.server.BRIDGE.lock.locked())
        wd, wd_out = self.bg(self.post, {"withdraw": True})
        wd.join(1.5)
        self.assertFalse(wd.is_alive(), "withdraw answered while the bridge's write is stalled")
        self.assertEqual(wd_out["got"], ({"ok": True}, 200))
        self.assertFalse(self.record.exists())
        th2, out2, got2 = self.run_turn(proc, images=self.PIC)  # a send started after the take-back is refused
        self.done(th2, out2)
        self.nothing_sent(got2)
        hold.go.set()                                          # the write that had started counts as sent before it
        self.done(th, out)
        self.assertEqual(proc.stdin.data.count('"type": "prompt"'), 1)

    def test_a_take_back_does_not_wait_for_an_unrelated_send(self):
        s = self.server
        hold = Held()
        self.addCleanup(hold.go.set)
        proc = FakeProc(hold=hold)
        self.live_bridge(proc)
        self.accept()
        self.bg(s.BRIDGE.send, {"type": "cancel"})             # some other message holds the bridge's write lock
        self.assertTrue(hold.inside.wait(10))
        th, out, got = self.run_turn(proc, images=self.PIC)    # a picture turn queues up behind it
        th.join(0.5)
        self.assertTrue(th.is_alive())
        wd, wd_out = self.bg(self.post, {"withdraw": True})
        wd.join(1.5)
        self.assertFalse(wd.is_alive(), "withdraw answered while the bridge's write lock is held")
        self.assertFalse(self.record.exists())
        hold.go.set()
        self.done(th, out)
        self.assertNotIn('"type": "prompt"', proc.stdin.data, "the queued picture's check ran after the take-back")
        self.nothing_sent(got)

    def test_the_check_runs_inside_the_write_lock_just_before_the_write(self):
        s = self.server
        proc = FakeProc()
        self.live_bridge(proc)
        seen = []
        msg = s.ForProc({"type": "prompt", "text": "look"})
        msg.proc = proc
        msg.ok = lambda: seen.append(s.BRIDGE.lock.locked()) or False
        self.assertIsNone(s.BRIDGE.send(msg), "refused by its check: neither sent nor a failed write")
        self.assertEqual((seen, proc.stdin.data), ([True], ""))
        msg.ok = lambda: True
        self.assertIs(s.BRIDGE.send(msg), True)

    def test_a_fresh_yes_does_not_revive_a_picture_that_was_taken_back(self):
        s = self.server
        proc, hold = FakeProc(), Held()
        self.live_bridge(proc)
        self.accept()
        with mock.patch.object(s.ST, "holds", s.consent_mark()):   # the frame was gathered under this yes
            th, out, got = self.run_turn(proc, hold, images=self.PIC)
            self.assertTrue(hold.inside.wait(10))
            self.assertEqual(self.post({"withdraw": True}), ({"ok": True}, 200))
            q = s.consent_ask(proc)
            self.assertEqual(self.post({"nonce": q["nonce"]}), ({"ok": True}, 200))
            self.assertTrue(s.covered(proc))
            hold.go.set()
            self.done(th, out)
        self.assertEqual(proc.stdin.data, "", "the old picture is not sent")
        self.nothing_sent(got)

    # -- F4: a refusal for a receiver nobody said yes to shows the card ------------------------------------------------
    def test_a_bridge_started_for_another_agent_brings_the_card(self):
        s = self.server
        proc = FakeProc(agent="codex")                         # the bridge that came up runs codex
        self.live_bridge(proc)
        self.accept("Anthropic")
        with mock.patch.object(s.ST, "holds", s.consent_mark()):
            th, out, got = self.run_turn(proc)
            self.done(th, out)
        self.assertEqual(proc.stdin.data, "")
        self.nothing_sent(got)
        self.assertEqual([(c["receivers"], c["new"]) for c in self.cards()], [(["OpenAI"], ["OpenAI"])],
                         "the bus event names the receiver that would get it")

    def test_a_replaced_bridge_gets_no_prompt_and_neither_does_the_old_one(self):
        s = self.server
        first, second, hold = FakeProc(), FakeProc(), Held()
        self.live_bridge(first)
        th, out, got = self.run_turn(first, hold)              # a text prompt: this holds for every prompt send
        self.assertTrue(hold.inside.wait(10))
        s.BRIDGE.proc = second                                 # replaced between the entry check and the send
        hold.go.set()
        self.done(th, out)
        self.assertEqual((first.stdin.data, second.stdin.data), ("", ""), "neither process receives the prompt")
        self.assertTrue(any(e.get("t") == "error" and "bridge restarted" in e.get("text", "") for e in got), got)

    # -- retiring and publishing against the write, both orders forced -------------------------------------------------
    def prompt_for(self, proc):
        m = self.server.ForProc({"type": "prompt", "text": "look"})
        m.proc = proc
        return m

    def test_write_first_then_retire(self):
        s = self.server
        hold = Held()
        proc = FakeProc(hold=hold, when=is_prompt)
        self.live_bridge(proc)
        th, out = self.bg(s.BRIDGE.send, self.prompt_for(proc))
        self.assertTrue(hold.inside.wait(10))                  # the write of the prompt is held
        cl, cl_out = self.bg(s.BRIDGE.close)
        cl.join(0.3)
        self.assertTrue(cl.is_alive(), "close() has not returned while the write is held")
        self.assertIs(s.BRIDGE.proc, proc, "and the process is not retired yet")
        hold.go.set()
        self.assertIs(self.done(th, out), True)
        self.done(cl, cl_out)
        self.assertEqual(proc.stdin.data, json.dumps({"type": "prompt", "text": "look"}) + "\n" + '{"type":"close"}\n',
                         "the whole prompt, then the close line")

    def test_retire_first_then_no_write(self):
        s = self.server
        hold, proc = Held(), FakeProc()
        self.live_bridge(proc)
        proc.on_poll = hold                                    # close() asks poll() just after it cleared the live process
        cl, cl_out = self.bg(s.BRIDGE.close)
        self.assertTrue(hold.inside.wait(10))
        self.assertIsNone(s.BRIDGE.proc)
        self.assertTrue(s.BRIDGE.lock.locked(), "the process is retired inside the write lock")
        th, out = self.bg(s.BRIDGE.send, self.prompt_for(proc))
        th.join(0.3)
        self.assertTrue(th.is_alive(), "the prompt send waits")
        hold.go.set()
        self.done(cl, cl_out)
        self.assertIs(self.done(th, out), False, "the send reports that nothing was written")
        self.assertEqual(proc.stdin.data, '{"type":"close"}\n', "no prompt after the close line")

    def second_bridge(self):
        second = FakeProc(lines=('{"type": "ready", "images": true}\n',), agent=None)
        del second.nixi_agent
        patch = mock.patch.object(self.server.subprocess, "Popen", return_value=second)
        patch.start()
        self.addCleanup(patch.stop)
        return second

    def test_write_first_then_a_new_bridge_is_published(self):
        s = self.server
        hold = Held()
        first, second = FakeProc(hold=hold, when=is_prompt), self.second_bridge()
        self.live_bridge(first)
        th, out = self.bg(s.BRIDGE.send, self.prompt_for(first))
        self.assertTrue(hold.inside.wait(10))
        first.dead = True                                      # it died; the next start() brings up another
        st, st_out = self.bg(s.BRIDGE.start)
        st.join(0.3)
        self.assertIs(s.BRIDGE.proc, first, "the new process is not published while the write is held")
        hold.go.set()
        self.assertIs(self.done(th, out), True)
        self.assertIs(self.done(st, st_out), second)
        self.assertIs(s.BRIDGE.proc, second)
        self.assertEqual(first.stdin.data, json.dumps({"type": "prompt", "text": "look"}) + "\n", "whole, to the first")
        self.assertEqual(second.stdin.data, "", "never to the second")

    def test_a_new_bridge_first_then_no_write(self):
        s = self.server
        first, second = FakeProc(), self.second_bridge()
        self.live_bridge(first)
        first.dead = True
        hold, real = Held(), s.BRIDGE.lock

        class Publishing:                                      # stops start() inside the lock, just after it published
            def __enter__(self_):
                real.acquire()

            def __exit__(self_, *a):
                try:
                    if s.BRIDGE.proc is second:
                        hold()
                finally:
                    real.release()

            locked = real.locked
        with mock.patch.object(s.BRIDGE, "lock", Publishing()):
            st, st_out = self.bg(s.BRIDGE.start)
            self.assertTrue(hold.inside.wait(10))
            self.assertTrue(real.locked())
            th, out = self.bg(s.BRIDGE.send, self.prompt_for(first))
            th.join(0.3)
            self.assertTrue(th.is_alive(), "the prompt send waits")
            hold.go.set()
            self.assertIs(self.done(st, st_out), second)
            self.assertIs(self.done(th, out), False)
        self.assertEqual((first.stdin.data, second.stdin.data), ("", ""), "to neither")

    def test_start_remembers_the_agent_it_started_with(self):
        s = self.server
        for conf, want in (({"agent": "codex"}, "codex"), ({}, ""), ({"agent": "claude"}, "claude")):
            with self.subTest(conf=conf):
                proc = FakeProc(lines=('{"type": "ready"}\n',))
                del proc.nixi_agent
                with mock.patch.object(s, "nixi_conf", return_value=conf), mock.patch.object(s.BRIDGE, "proc", None), \
                        mock.patch.object(s, "NIXI_BRIDGE", json.dumps(["/fake/bridge"])), \
                        mock.patch.object(s.subprocess, "Popen", return_value=proc):
                    self.assertIs(s.BRIDGE.start(), proc)
                    self.assertEqual(proc.nixi_agent, want)


class WebcamGateTest(_GateBase):
    """The webcam turn waits on the server for the card; the frame is taken only after yes."""

    CAM = {"prompt": "how do I look?", "attach": [{"kind": "camera"}]}

    def waiting_turn(self):
        calls = self.agent()
        th, out = self.bg(self.ask, self.CAM)
        q = self.wait_card()
        self.assertEqual((q["receivers"], q["new"]), (["Anthropic"], ["Anthropic"]))
        self.assertEqual(self.calls(), [], "capture_camera is not called before the yes")
        self.assertEqual(calls, [])
        return th, out, q, calls

    def ended_with_nothing(self, th, out, calls):
        events, _ = self.done(th, out)
        self.assertEqual((self.calls(), calls, self.cam_files()), ([], [], []), "zero captures and zero sends")
        self.assertEqual(events[-1], {"t": "done"})
        self.assertFalse(self.server.ST.lock.locked())
        return events

    def test_after_yes_one_frame_and_one_send(self):
        th, out, q, calls = self.waiting_turn()
        _, busy = self.ask(self.CAM)                           # the page repeating it does not start a second turn
        self.assertEqual(busy.get("code"), 409)
        self.assertEqual(busy["obj"], {"error": "still working on the last one"})
        self.assertEqual(self.post({"nonce": q["nonce"]}), ({"ok": True}, 200))
        events, _ = self.done(th, out)
        self.assertEqual((len(self.calls()), len(calls)), (1, 1), "exactly one capture_camera call and one send")
        self.assertEqual(self.cam_files(), [])
        self.pub.assert_any_call(t="saw", kind="camera")

    def test_after_no_nothing(self):
        th, out, q, calls = self.waiting_turn()
        self.post({"deny": q["nonce"]})
        self.nothing_sent(self.ended_with_nothing(th, out, calls))

    def test_after_60_seconds_nothing(self):
        with mock.patch.object(self.server, "CONSENT_WAIT", 0.4):
            th, out, q, calls = self.waiting_turn()
            self.nothing_sent(self.ended_with_nothing(th, out, calls))
        self.refused(q["nonce"], "lapsed")

    def test_after_stop_nothing(self):
        th, out, q, calls = self.waiting_turn()
        self.server.stop_proc()
        events = self.ended_with_nothing(th, out, calls)
        self.assertIn({"t": "stopped"}, events)

    def test_after_a_take_back_nothing(self):
        th, out, q, calls = self.waiting_turn()
        self.post({"withdraw": True})
        self.nothing_sent(self.ended_with_nothing(th, out, calls))

    def test_with_the_yes_in_place_no_card(self):
        calls = self.agent()
        self.accept()
        self.ask(self.CAM)
        self.assertEqual((len(self.calls()), len(calls), self.cards()), (1, 1, []))

    def test_a_take_back_wins_over_a_frame_in_flight(self):
        s = self.server
        calls, hold, real = self.agent(), Held(), s.capture_camera
        self.accept()
        def grab(live):
            hold()
            return real(live)
        with mock.patch.object(s, "capture_camera", side_effect=grab):
            th, out = self.bg(self.ask, self.CAM)
            self.assertTrue(hold.inside.wait(10))             # past the gate, before the camera opens
            self.assertEqual(self.post({"withdraw": True}), ({"ok": True}, 200))
            hold.go.set()
            q = self.wait_card()                               # the requester gets the consent answer, not a frame
            self.assertEqual(self.cam_files(), [], "the frame is gone")
            self.assertEqual(calls, [])
            self.post({"deny": q["nonce"]})
            self.nothing_sent(self.done(th, out)[0])
        self.assertEqual((calls, self.cam_files()), ([], []))

    # -- two kinds of request on one nonce -------------------------------------------------------------------------------
    def both(self, webcam_first):
        cap = self.fake_capture()
        if webcam_first:
            th, out, q, calls = self.waiting_turn()
            page = self.shoot()[0]["consent"]
        else:
            page = self.shoot()[0]["consent"]
            calls = self.agent()
            th, out = self.bg(self.ask, self.CAM)
            q = self.wait_card(2)
        self.assertEqual(page["nonce"], q["nonce"], "both get the same nonce")
        cap.assert_not_called()
        self.assertEqual(self.calls(), [])
        return th, out, q, calls, cap

    def test_one_nonce_for_both_then_yes(self):
        for webcam_first in (True, False):
            with self.subTest(webcam_first=webcam_first):
                self.record.unlink(missing_ok=True)
                self.forget()
                self.pub.reset_mock()
                self.log.unlink(missing_ok=True)
                th, out, q, calls, cap = self.both(webcam_first)
                self.assertEqual(self.post({"nonce": q["nonce"]}), ({"ok": True}, 200))
                self.done(th, out)
                self.assertEqual((len(self.calls()), len(calls)), (1, 1), "the webcam turn: one frame, one send")
                self.assertIn("path", self.shoot()[0], "the repeated /api/capture returns a path")
                self.assertEqual(cap.call_count, 1)

    def test_one_nonce_for_both_then_no(self):
        for webcam_first in (True, False):
            with self.subTest(webcam_first=webcam_first):
                self.forget()
                self.pub.reset_mock()
                th, out, q, calls, cap = self.both(webcam_first)
                self.post({"deny": q["nonce"]})
                self.nothing_sent(self.ended_with_nothing(th, out, calls))
                again = self.shoot()[0]
                self.assertEqual(sorted(again), ["consent"], "a repeated /api/capture asks again")
                self.assertNotEqual(again["consent"]["nonce"], q["nonce"], "with a new nonce")
                cap.assert_not_called()


class BridgedCameraTest(_GateBase):
    """Through a real fake-bridge process: the bridge that will send decides who is named."""

    CAM = {"prompt": "how do I look?", "attach": [{"kind": "camera"}]}

    def pictures(self):
        return [p for p in self.bridge_prompts() if p["images"]]

    def turn_with_card(self, n):
        th, out = self.bg(self.ask, self.CAM)
        q = self.wait_card(n)
        self.assertEqual(self.calls()[n - 1:], [], "no frame before the yes")
        return th, out, q

    def test_taken_back_between_the_frame_and_the_send(self):
        s = self.server
        self.bridged("true")
        self.accept()
        hold = Held()
        patch = mock.patch.object(s, "location", side_effect=lambda: hold() or {"chosen": False})
        patch.start()
        self.addCleanup(patch.stop)
        th, out = self.bg(self.ask, self.CAM)
        self.assertTrue(hold.inside.wait(10))                 # the frame is taken, run_bridge is past its entry check
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(self.post({"withdraw": True}), ({"ok": True}, 200))
        hold.go.set()
        events, _ = self.done(th, out)
        self.assertEqual(self.bridge_prompts(), [], "the fake bridge received no picture")
        self.nothing_sent(events)
        self.assertEqual(self.cam_files(), [])

    def test_the_bridge_that_will_send_is_the_one_named(self):
        s = self.server
        self.bridged("true")
        s.nixi_conf.return_value = {"agent": "codex"}
        s.BRIDGE.start()                                       # a bridge started for codex, still alive
        self.assertEqual(s.BRIDGE.proc.nixi_agent, "codex")
        s.BRIDGE.proc.prompted = True                          # it had a question, so it keeps its agent (#282)
        s.nixi_conf.return_value = {"agent": "claude"}        # the setting changes; the process does not
        self.accept("Anthropic")
        th, out, q = self.turn_with_card(1)
        self.assertEqual((q["receivers"], q["new"]), (["OpenAI"], ["OpenAI"]), "the card names the live bridge's agent")
        self.assertEqual(self.bridge_prompts(), [], "the fake bridge receives no picture")
        self.assertEqual(self.post({"nonce": q["nonce"]}), ({"ok": True}, 200))
        self.done(th, out)
        self.assertEqual(len(self.pictures()), 1, "after that yes it is sent")
        s.BRIDGE.close()                                       # with no live bridge the configured agent is named
        s.nixi_conf.return_value = {"agent": "opencode"}
        self.assertEqual(s.consent_ask()["receivers"], ["the provider set in OpenCode"])

    def test_a_grown_receiver_set_asks_once_and_names_what_is_new(self):
        s = self.server
        self.bridged("true")
        s.nixi_conf.return_value = {"agent": "claude"}
        th, out, q = self.turn_with_card(1)
        self.assertEqual(q["new"], ["Anthropic"])
        self.post({"nonce": q["nonce"]})
        self.done(th, out)
        self.assertEqual(len(self.pictures()), 1)
        s.BRIDGE.close()
        s.nixi_conf.return_value = {"agent": "codex"}         # switch to codex: the card returns once
        th, out, q = self.turn_with_card(2)
        self.assertEqual((q["receivers"], q["new"]), (["OpenAI"], ["OpenAI"]))
        self.post({"nonce": q["nonce"]})
        self.done(th, out)
        self.assertEqual(self.accepted(), ["Anthropic", "OpenAI"])
        self.ask(self.CAM)                                     # codex again: no card
        s.BRIDGE.close()
        s.nixi_conf.return_value = {"agent": "claude"}
        self.ask(self.CAM)                                     # and claude again: no card
        self.assertEqual(len(self.pictures()), 4)
        self.assertEqual(len(self.cards()), 2, "asked once per receiver, never again")
