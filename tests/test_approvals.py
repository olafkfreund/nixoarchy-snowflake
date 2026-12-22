"""Click-only commands (herdr writes, gog sends): the card, "always", Trust/Root, sends.log and the Bash-only hook."""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import nixi_env

REPO_ROOT = Path(__file__).resolve().parent.parent

COUNT = ["flux `printf sms` send 1 hi", "unset X; VERB=ring; fl${X}ux $VERB", "gog send x", "gog gmail send-later x", "gog --gmail-no-send gmail list", "gog gmail send --to a@b", "gog mail send", "gog gmail reply 123", "gog gmail reply-all 1",
         "gog gmail replyall 1", "gog gmail forward 1", "gog gmail fwd 1", "gog gmail autoreply", "gog gmail drafts send 9",
         "gog gmail drafts post 9", "gog chat messages send s", "gog chat messages create s", "gog chat messages post s",
         "gog api POST /x", 'g""og gmail send', "g\\og gmail send", "gog gmail drafts create x; gog gmail send y",
         "gog gmail \\\nsend --to a@b", "herdr agent prompt 1-1 hi", 'her""dr agent prompt 1 x',
         ["gog", "gmail", "send"], ["gog", "api", "x"],
         "flux-cli send f", "flux-cli clip", "flux-cli url https://x", "flux sms send 1 hi", "flux ring",
         "echo x | nc -U /run/user/1000/flux/fluxd.sock", '"flux-cli" status', "${X:-flux-cli} send f",
         'fl""ux-cli status', "fl${X:-ux-cli} send f", "flux --json sms send 1 hi", "flux dnd on",
         "flux/*.sock", "fluxd.so?k", "/bin/flux-c[l]i status", "flux $VERB", "flux {sms,dnd}", "flux ?ms"]
NOT = ["gog gmail list", "gog gmail search x", "gog chat spaces list", "gog gmail drafts create", "gog gmail drafts reply",
       "gog gmail drafts forward", "gog gmail drafts update", "blog send", "echo gogs", "ls -la", ["gog", "gmail", "list"],
       "fluxcd get all"]
SEND = "gog gmail send --to me@example.com --subject topsecret-subject --body topsecret-body"


class ApprovalsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_env = os.environ.copy()
        cls.tmp = tempfile.mkdtemp(prefix="nixi-approvals-test-")
        for k, d in (("HOME", ""), ("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state")):
            os.environ[k] = os.path.join(cls.tmp, d)
            os.makedirs(os.environ[k], exist_ok=True)
        sys.path.insert(0, str(REPO_ROOT / "app"))
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": nixi_env.run_dir()}):
            import server
        cls.s = server

    @classmethod
    def tearDownClass(cls):
        os.environ.clear()
        os.environ.update(cls._orig_env)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        s = self.s
        self.data = Path(tempfile.mkdtemp(dir=self.tmp))
        for patch in (mock.patch.object(s, "DATA_DIR", self.data), mock.patch.object(s, "SEND_HOOKS_PATH", self.data / "h.json"),
                      mock.patch.object(s, "HOOKS_PATH", self.data / "a.json"),
                      mock.patch.object(s, "READONLY_SETTINGS_PATH", self.data / "readonly-settings.json"),
                      mock.patch.object(s, "_SENDS_LOG_FIXED", False)):
            patch.start()
            self.addCleanup(patch.stop)
        self.events = []
        self.answer = "yes"
        self.keyed = True
        self.answer_results = []
        self.ap = s.Approvals()

        def pub(**kw):
            self.events.append(kw)
            if kw.get("t") == "approve" and self.answer is not None:
                accepted = self.ap.answer(kw["id"], self.answer, self.keyed)
                item = self.ap.pending[kw["id"]]
                self.answer_results.append((accepted, item["ans"], item["ev"].is_set()))
        p = mock.patch.object(s.BUS, "pub", side_effect=pub)
        p.start()
        self.addCleanup(p.stop)
        self.mode("ask")

    def tearDown(self):
        self.assertTrue(all(x["decision"] in {"allow", "deny", "timeout"} for x in self.log()))

    def mode(self, m):
        p = mock.patch.object(self.s, "trust", return_value=m)
        p.start()
        self.addCleanup(p.stop)

    def asks(self):
        return [e for e in self.events if e.get("t") == "approve"]

    def log(self):
        f = self.data / "sends.log"
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []

    def test_click_only_table(self):
        for c in COUNT:
            self.assertTrue(self.s.click_only(c), c)
        for c in NOT:
            self.assertFalse(self.s.click_only(c), c)

    def test_detail_never_keeps_flag_looking_text(self):
        for cmd in ('gog gmail send --to a@b --body "--bcc=private body"', 'gog gmail send --to a@b --body "--to=confidential"',
                    "gog gmail send --to a@b --subject --cc secret", 'gog gmail send "--to=private words here"'):
            self.assertNotRegex(json.dumps(self.s.send_detail(cmd)), "private|confidential|secret", cmd)

    def test_global_flags_and_new_forms(self):
        d = self.s.send_detail
        self.assertEqual(d('gog -a "me@x.y" --no-input gmail send --to a@b --body hi'),
                         {"kind": "gog", "command": "gmail send", "to": "a@b"})
        self.assertEqual(d("gog --account=me@x.y -j chat dm send a@b --text hi"),
                         {"kind": "gog", "command": "chat dm send", "to": "a@b"})
        for cmd in ("g$'o'g gmail send x", "g${X}og gmail send x", "gog calendar respond c e", "gog calendar rsvp c e"):
            self.assertTrue(self.s.click_only(cmd), cmd)

    def test_expansion_and_word_boundaries(self):
        self.assertTrue(self.s.click_only('echo "${UNSET:-$(gog gmail send --to a@b --body hello)}"'))
        self.assertTrue(self.s.click_only('gog gmail "${UNSET:-se}nd" --to a@b --body hello'))
        self.assertTrue(self.s.click_only("gog gmail `echo send` --to a@b"))
        self.assertTrue(self.s.click_only("g${UNSET:-o}g gmail send --to a@b --body hello"))
        self.assertEqual(self.s.send_detail("gog gmail send --to actual@example.com --body-file <(printf %s --bcc=secret@example.com)")["to"], "")
        for cmd in ("gog gmail s{e..e}nd --to a@b", "gog gmail {se,x}nd --to a@b", "gog gmail s?nd --to a@b", "gog gmail s[e]nd --to a@b"):
            self.assertTrue(self.s.click_only(cmd), cmd)
        self.assertEqual(self.s.send_detail("gog gmail send --to actual@example.com --body=$(printf %s --bcc=secret@example.com)")["to"], "")
        self.assertEqual(self.s.send_detail("gog gmail send --to actual@example.com --body-file - <<'EOF'\n--bcc=secret@example.com\nEOF")["to"], "")
        d = self.s.send_detail('gog gmail send --to actual@example.com --body="private "--bcc=secret@example.com')
        self.assertNotIn("secret", json.dumps(d))

    def test_detail(self):
        d = self.s.send_detail
        self.assertEqual(d("gog gmail send --to=a@b --cc c@d"), {"kind": "gog", "command": "gmail send", "to": "a@b,c@d"})
        self.assertEqual(d("gog gmail reply 123 --body hi")["to"], "123")
        self.assertEqual(d("gog gmail reply --body hi")["to"], "")
        self.assertEqual(d("herdr --session s agent prompt 1-2 secret"), {"kind": "herdr", "pane": "1-2"})
        self.assertEqual(d("gog frob send")["command"], "unknown")
        for c in ("--body topsecret", "--body=topsecret", "--body-html topsecret", "--body-file topsecret",
                  "--raw-file topsecret", "--subject topsecret", "--body 'a send reply topsecret'"):
            self.assertNotIn("topsecret", json.dumps(d(f"gog gmail send --to a@b {c}")), c)

    def test_ask_click_only(self):
        self.answer = "always"
        self.ap.always.add("Bash:" + SEND)                      # a stored entry must not match
        self.assertFalse(self.ap.ask("Bash", {"command": SEND}, timeout=.01)["ok"])
        a = self.asks()[0]
        self.assertEqual(a["confirm"], "click")
        self.assertFalse(a["always"])
        self.assertEqual(self.answer_results[-1], (False, None, False))
        self.assertEqual(self.log()[-1]["decision"], "timeout")
        self.assertEqual(self.ap.always, {"Bash:" + SEND})
        self.ap.ask("Bash", {"command": SEND}, timeout=.01)
        self.assertEqual(len(self.asks()), 2)

    def test_gog_send_requires_key_for_yes(self):
        for ans, keyed, allowed, decision in (("yes", False, False, "timeout"),
                                              ("yes", True, True, "allow"),
                                              ("no", False, False, "deny"),
                                              ("always", False, False, "timeout"),
                                              ("always", True, False, "timeout")):
            with self.subTest(ans=ans, keyed=keyed):
                self.answer, self.keyed = ans, keyed
                result = self.ap.ask("Bash", {"command": SEND}, timeout=.01)
                self.assertEqual(result["ok"], allowed)
                self.assertEqual(self.log()[-1]["decision"], decision)
                self.assertEqual(self.answer_results[-1],
                                 (decision in {"allow", "deny"}, ans if decision in {"allow", "deny"} else None,
                                  decision in {"allow", "deny"}))
                self.assertEqual(self.asks()[-1]["confirm"], "click")

    def test_bridge_click_requires_key_for_yes(self):
        options = [{"id": "once", "kind": "allow_once"}, {"id": "forever", "kind": "allow_always"},
                   {"id": "reject", "kind": "reject_once"}]
        for ans, keyed, expected, accepted in (("yes", False, "reject", False),
                                               ("yes", True, "once", True),
                                               ("no", False, "reject", True),
                                               ("always", False, "reject", False),
                                               ("always", True, "reject", False)):
            with self.subTest(ans=ans, keyed=keyed):
                self.answer, self.keyed = ans, keyed
                self.assertEqual(self.ap.ask_bridge("send", options, timeout=.01, confirm="click"), expected)
                self.assertFalse(self.asks()[-1]["always"])
                self.assertEqual(self.answer_results[-1],
                                 (accepted, ans if accepted else None, accepted))

    def test_reaches_out(self):
        """#224: the label "This may reach beyond your computer." (a label, never a gate)."""
        for cmd in ("curl x", "cd a && git -C b push", "X=1 /usr/bin/ssh h", "ls; gh pr list", "sudo -E rsync a b:c",
                    "git -c a=b push origin", "true\nwget x", "(scp a b:)", "echo $(curl x)", "nohup nc h 1",
                    "gog gmail send --to a@b", "'unclosed curl", "ls # note\ncurl x", "cu\\\nrl x", "cat < in > out; ssh h", "2>/dev/null curl x", "sudo -u root curl x", "2>&1 curl x", "/usr/bin/sudo ssh h", "echo '>' && curl x", "bash <(curl https://example.org)"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.s.reaches_out("Bash", {"command": cmd}))
        for cmd in ("echo 'x; curl'", "ls # curl", "git -C push status", "git pushy", "curly", "ls -la", "echo gh",
                    "git log --grep push", "", "'unclosed ls", "echo x > curl", "ls 2> ssh"):
            with self.subTest(cmd=cmd):
                self.assertFalse(self.s.reaches_out("Bash", {"command": cmd}))
        self.assertTrue(self.s.reaches_out("WebFetch", {"url": "https://example.org"}))
        self.assertTrue(self.s.reaches_out("WebSearch", {"query": "x"}))
        self.assertFalse(self.s.reaches_out("Edit", {"file_path": "/tmp/x"}))
        self.assertFalse(self.s.reaches_out("Bash", None))

    def test_beyond_on_the_card_and_aloud(self):
        line = "This may reach beyond your computer."
        self.ap.ask("Bash", {"command": "curl https://example.org"})
        self.ap.ask("Bash", {"command": "ls"})
        self.ap.ask("Edit", {"file_path": str(self.data / "notes" / "a.txt"), "old_string": "a", "new_string": "b"})
        curl, ls, edit = self.asks()
        self.assertEqual((curl["beyond"], curl["beyond_text"]), (True, line))
        self.assertTrue(curl["say"].startswith(line + " "))
        self.assertEqual((ls["beyond"], ls["beyond_text"]), (False, ""))
        self.assertFalse(ls["say"].startswith(line))
        self.assertEqual(edit["project"], "notes")
        self.assertNotIn("project", curl)
        self.answer, self.keyed = "no", False
        self.ap.ask_bridge("Run curl", [{"id": "r", "kind": "reject_once"}], "curl x", timeout=.01, command="curl x")
        self.ap.ask_bridge("Read a file", [{"id": "r", "kind": "reject_once"}], "curl in the text", timeout=.01)
        self.ap.ask_bridge("send", [{"id": "r", "kind": "reject_once"}], timeout=.01, confirm="click")
        bc, bt, bs = self.asks()[3:]
        self.assertEqual([bc["beyond"], bt["beyond"], bs["beyond"]], [True, False, True])
        self.assertTrue(bc["q"] == "Run curl" or bc["q"].startswith("Run curl"))
        self.assertTrue(bc["say"].startswith(line + " "))

    def test_plain_command_unchanged(self):
        self.answer = "always"
        self.ap.ask("Bash", {"command": "ls"})
        self.assertIsNone(self.asks()[0]["confirm"])
        self.assertTrue(self.asks()[0]["always"])
        self.assertIn("Bash:ls", self.ap.always)
        self.ap.ask("Bash", {"command": "ls"})
        self.assertEqual(len(self.asks()), 1)
        self.assertEqual(self.log(), [])
        self.answer, self.keyed = "yes", False
        self.assertEqual(self.ap.ask("Bash", {"command": "pwd"}), {"ok": True})
        self.assertEqual(self.answer_results[-1], (True, "yes", True))

    def test_answer_endpoint_passes_click_key_and_normalizes_unknown(self):
        s = self.s
        def post(aid, ans, click=""):
            h = object.__new__(s.Handler)
            h.path = "/api/approve/answer"
            h.headers = {"X-Nixi-Token": s.TOKEN, "X-Nixi-Click": click}
            h._host_ok = lambda: True
            h._body = lambda: json.dumps({"id": aid, "ans": ans}).encode()
            h._json = mock.Mock()
            h.do_POST()
            return h._json.call_args.args[0]["ok"]

        def answer_card(**card):
            if card.get("t") != "approve":
                return
            aid = card["id"]
            self.assertFalse(post(aid, "yes"))
            self.assertIsNone(self.ap.pending[aid]["ans"])
            self.assertTrue(post(aid, "yes", s.CLICK_KEY))

        with s.CLICK_LOCK:
            old_click = dict(s.CLICK)
            s.CLICK.update(claimed=True, spoiled=False)
        def restore_click():
            with s.CLICK_LOCK:
                s.CLICK.update(old_click)
        self.addCleanup(restore_click)
        with mock.patch.object(s, "APPROVALS", self.ap), mock.patch.object(s.BUS, "pub", side_effect=answer_card):
            self.assertEqual(self.ap.ask("Bash", {"command": SEND}, timeout=.01), {"ok": True})

        self.answer = None
        with mock.patch.object(s, "APPROVALS", self.ap):
            aid = "unknown-answer"
            item = {"ans": None, "ev": threading.Event()}
            self.ap.pending[aid] = item
            self.assertTrue(post(aid, "unexpected"))
            self.assertEqual(item["ans"], "no")
            self.ap.pending.pop(aid)

    def test_trust_and_root(self):
        for m in ("trust", "root"):
            self.mode(m)
            self.events.clear()
            self.assertEqual(self.ap.ask("Bash", {"command": "ls"}), {"ok": True})
            self.assertEqual(self.ap.ask("WebFetch", {"url": "http://x"}), {"ok": True})
            self.assertEqual(self.asks(), [])
            self.ap.ask("Bash", {"command": SEND})
            self.assertEqual(self.asks()[0]["confirm"], "click")

    def test_sends_log(self):
        for ans in ("yes", "no", None):
            self.answer = ans
            self.ap.ask("Bash", {"command": SEND}, timeout=0.05)
        log = self.log()
        self.assertEqual([x["decision"] for x in log], ["allow", "deny", "timeout"])
        self.assertTrue(all(x["to"] == "me@example.com" and x["command"] == "gmail send" and "ts" in x for x in log))
        raw = (self.data / "sends.log").read_text()
        self.assertNotIn("topsecret", raw)
        self.assertNotIn("--body", raw)
        self.assertEqual((self.data / "sends.log").stat().st_mode & 0o777, 0o600)

    def test_existing_log_is_chmoded(self):
        f = self.data / "sends.log"
        f.write_text("")
        f.chmod(0o644)
        self.ap.ask("Bash", {"command": SEND})
        self.assertEqual(f.stat().st_mode & 0o777, 0o600)

    def test_send_hooks_file_names_bash_only(self):
        d = json.loads(Path(self.s.send_hooks_file()).read_text())
        pre = d["hooks"]["PreToolUse"]
        self.assertEqual([h["matcher"] for h in pre], ["Bash"])
        self.assertIn("approve.py", pre[0]["hooks"][0]["command"])

    def test_build_cmd_adds_settings_in_trust_and_root(self):
        for m, has in (("trust", True), ("root", True), ("ask", False)):
            self.mode(m)
            c = self.s.build_cmd("claude", False)
            self.assertEqual(str(self.data / "h.json") in c, has, m)
            self.assertEqual("bypassPermissions" in c, m != "ask")

    def test_whatsapp_click_guard_checks_all_command_forms(self):
        for cmd in ("cat ~/Downloads/WhatsApp/a.txt", 'cat whats""app/a.txt', "cat ${X:-messages.db}",
                    "cat runtime.json", "ls nixi-w*", "cat ~/.local/state/nixi/x", "cat $XDG_RUNTIME_DIR/*"):
            self.assertTrue(self.s.click_only(cmd), cmd)
            self.assertEqual(self.s.send_detail(cmd), {"kind": "whatsapp"})
        self.assertEqual(self.s.send_detail("herdr agent prompt 1 whatsapp"), {"kind": "whatsapp"})

    def test_whatsapp_denials_in_all_settings_modes(self):
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": ""}):
            self.assertIn(f"Read(//run/user/{os.getuid()}/nixi-whatsapp/**)", self.s.wa_deny()["permissions"]["deny"])
        runtime = "//" + nixi_env.run_dir().lstrip("/") + "/nixi-whatsapp/**"
        expected = {f"{tool}({path})" for tool in ("Read", "Grep", "Glob", "Edit", "MultiEdit", "Write", "NotebookEdit")
                    for path in ("~/.local/state/nixi-whatsapp/**", "~/Downloads/WhatsApp/**", runtime)}
        expected |= {f"{tool}(~/.local/share/nixi-companion/runtime.json)" for tool in ("Read", "Grep", "Glob")}
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": nixi_env.run_dir()}):
            for make in (self.s.hooks_file, self.s.send_hooks_file, self.s.readonly_settings_file):
                data = json.loads(Path(make()).read_text())
                self.assertEqual(set(data["permissions"]["deny"]), expected)
            self.mode("readonly")
            cmd = self.s.build_cmd("claude", False)
            self.assertEqual(cmd[cmd.index("--settings") + 1], str(self.s.READONLY_SETTINGS_PATH))


if __name__ == "__main__":
    unittest.main()
