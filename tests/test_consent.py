"""#210: who receives your pictures. The record that decides whether a screenshot, camera frame or clipboard picture
may leave: computed receivers, consent.json, covered() and withdraw()."""

import json
import os
import stat
import tempfile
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
