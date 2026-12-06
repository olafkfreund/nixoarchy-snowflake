"""#172: Light mode plus chosen connectors: the setting, the server list, the command and the endpoint."""
import json
import unittest
from unittest import mock

from test_speakable import _ServerEnv

RULE = ("connector_list",)


class ConnectorSettingTest(_ServerEnv):
    def setUp(self):
        p = mock.patch.object(self.server.quick, "projects", return_value={})     # (state_info reads the quick config)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.server.CFG.__setitem__, "connectors", list(self.server.CFG.get("connectors") or []))

    def post(self, body):
        s = self.server
        h = object.__new__(s.Handler)
        h.path = "/api/settings"
        h.headers = {"X-Nixi-Token": s.TOKEN}
        h._host_ok = lambda: True
        h._body = lambda: json.dumps(body).encode()
        h._json = mock.Mock()
        h.do_POST()
        return h._json.call_args.args[0]

    def test_default_is_empty_and_shared(self):
        s = self.server
        self.assertEqual(s.DEFAULTS["connectors"], [])
        self.assertIn("connectors", s.SHARED_OK)

    def test_validation(self):
        ok = self.server._shared_value
        self.assertTrue(ok(["claude.ai Spotify"], RULE))
        self.assertTrue(ok([], RULE))
        for bad in ("claude.ai Spotify", None, {"a": 1}, ["x"] * 21, ["a" * 65], ["a\nb"], [""], [3]):
            self.assertFalse(ok(bad, RULE), bad)

    def test_post_saves_and_state_returns_it(self):
        s = self.server
        info = self.post({"connectors": ["claude.ai Spotify"]})
        self.assertEqual(info["connectors"], ["claude.ai Spotify"])
        self.assertEqual(json.loads(s.CONF_PATH.read_text())["connectors"], ["claude.ai Spotify"])
        self.assertEqual(s.state_info()["connectors"], ["claude.ai Spotify"])

    def test_invalid_post_keeps_earlier_choice(self):
        s = self.server
        self.post({"connectors": ["claude.ai Spotify"]})
        for bad in ("claude.ai Spotify", ["a\nb"], ["x"] * 21):
            self.post({"connectors": bad})
            self.assertEqual(s.CFG["connectors"], ["claude.ai Spotify"])

    def test_bad_file_value_loads_as_empty(self):
        s = self.server
        saved = s.CONF_PATH.read_text() if s.CONF_PATH.exists() else None
        s.CONF_PATH.parent.mkdir(parents=True, exist_ok=True)     # (another class may have removed the temp HOME)
        try:
            s.CONF_PATH.write_text(json.dumps({"connectors": ["ok", "bad\x07"]}))
            self.assertEqual(s.load_config()["connectors"], [])
            s.CONF_PATH.write_text(json.dumps({"connectors": ["claude.ai Spotify"]}))
            self.assertEqual(s.load_config()["connectors"], ["claude.ai Spotify"])
        finally:
            if saved is None:
                s.CONF_PATH.unlink(missing_ok=True)
            else:
                s.CONF_PATH.write_text(saved)


LIST = """Checking MCP server health…

claude.ai Google Calendar: https://calendar.example/mcp - ✔ Connected
claude.ai Spotify: https://spotify.example/mcp - ✔ Connected
claude.ai Microsoft 365: https://m365.example/mcp - ! Needs authentication
plugin:pdf-viewer:pdf: node /x/y.js --stdio - ✔ Connected
semble: semble serve - ✘ Failed to connect
"""
NAMES = ["claude.ai Google Calendar", "claude.ai Spotify", "claude.ai Microsoft 365", "plugin:pdf-viewer:pdf", "semble"]


class _ConnectorBase(_ServerEnv):
    def setUp(self):
        s = self.server
        self.cwd = s.ST.cwd
        self.saved = {k: s.CFG.get(k) for k in ("connectors", "lean", "trust", "root_mode", "model")}
        s.CFG.update(lean=True, trust="ask", root_mode=False, model="sonnet", connectors=[])
        s.MCP.snap = (None, [], False, 0.0)
        for p in (mock.patch.object(s, "claude_bin", return_value="/bin/claude"),
                  self.__dict__.setdefault("mcp_bg", mock.patch.object(s, "mcp_refresh_bg")),   # no background threads in tests
                  mock.patch.object(s, "hooks_file", return_value="h.json"),
                  mock.patch.object(s, "send_hooks_file", return_value="s.json"),
                  mock.patch.object(s, "readonly_settings_file", return_value="r.json"),
                  mock.patch.object(s, "memory_prompt", return_value="")):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: (s.CFG.update(self.saved), setattr(s.MCP, "snap", (None, [], False, 0.0))))

    def run_list(self, out=LIST, code=0, exc=None):
        r = mock.Mock(returncode=code, stdout=out, stderr="")
        with mock.patch.object(self.server.subprocess, "run", side_effect=exc, return_value=r) as run:
            items = self.server.mcp_servers(self.cwd, refresh=True)
        return items, run

    def flags(self):
        c = self.server.build_cmd("/bin/claude", False)
        deny = c[c.index("--disallowedTools") + 1].split(",") if "--disallowedTools" in c else None
        return c, deny


class ConnectorCommandTest(_ConnectorBase):
    def test_parse_keeps_only_names_and_statuses(self):
        items, run = self.run_list()
        self.assertEqual([i["name"] for i in items], NAMES)
        self.assertEqual([i["status"] for i in items], ["connected", "connected", "needs_auth", "connected", "failed"])
        self.assertTrue(all(set(i) == {"name", "status"} for i in items))
        self.assertNotIn("example", repr(items))
        items, _ = self.run_list(out=LIST + "Checking MCP server health x: https://a - ✔ Connected\n")
        self.assertEqual(items[-1]["name"], "Checking MCP server health x")   # (a header-like name is a server, never skipped)
        args, kw = run.call_args
        self.assertEqual(args[0], ["/bin/claude", "mcp", "list"])
        self.assertEqual((kw["cwd"], kw["timeout"]), (self.cwd, 30))
        self.assertFalse(kw.get("shell"))

    def test_failures_clear_the_list_and_fail_closed(self):
        import subprocess
        self.server.CFG["connectors"] = ["claude.ai Spotify"]
        for bad in ({"out": LIST + "this line has no status\n"}, {"code": 1}, {"exc": subprocess.TimeoutExpired("claude", 30)},
                    {"exc": OSError("gone")}, {"out": "Checking MCP server health…\n\n"}, {"out": LIST + "bad\x07name: x - ✔ Connected\n"},
                    {"out": LIST + "Error talking to https://x.example/a: timeout - retry\n"},
                    {"out": LIST.replace("Checking MCP server health…\n", "")},
                    {"out": LIST + "new: https://a - ⏸ Pending\n"}):
            self.run_list()
            self.assertTrue(self.server.MCP.snap[2])
            items, _ = self.run_list(**bad)
            self.assertEqual(items, [], bad)
            self.assertFalse(self.server.MCP.snap[2], bad)
            c, deny = self.flags()
            self.assertIn("--strict-mcp-config", c, bad)
            self.assertIsNone(deny, bad)

    def test_spotify_picked_denies_every_other_server(self):
        s = self.server
        self.run_list()
        s.CFG["connectors"] = ["claude.ai Spotify", "gone since"]      # a picked name no longer listed is ignored
        c, deny = self.flags()
        self.assertNotIn("--strict-mcp-config", c)
        self.assertEqual(deny, ["mcp__claude_ai_Google_Calendar", "mcp__claude_ai_Microsoft_365",
                                "mcp__plugin_pdf-viewer_pdf", "mcp__semble"])
        for keep in ("--tools", s.LEAN_TOOLS, "--disable-slash-commands", "--exclude-dynamic-system-prompt-sections"):
            self.assertIn(keep, c)

    def test_nothing_picked_is_todays_command(self):
        s = self.server
        self.run_list()
        c, deny = self.flags()
        i = c.index("--tools")
        self.assertEqual(c[i:i + 5], ["--tools", s.LEAN_TOOLS, "--disable-slash-commands", "--strict-mcp-config",
                                      "--exclude-dynamic-system-prompt-sections"])
        self.assertIsNone(deny)

    def test_list_for_another_folder_is_strict_and_refreshes(self):
        s = self.server
        self.run_list()
        s.CFG["connectors"] = ["claude.ai Spotify"]
        s.MCP.snap = ("/elsewhere",) + s.MCP.snap[1:]
        c, deny = self.flags()
        self.assertIn("--strict-mcp-config", c)
        self.assertIsNone(deny)
        s.mcp_refresh_bg.assert_called_with(s.ST.cwd)

    def test_old_list_still_used_but_refreshed(self):
        s = self.server
        self.run_list()
        s.CFG["connectors"] = ["claude.ai Spotify"]
        s.MCP.snap = s.MCP.snap[:3] + (s.MCP.snap[3] - 3700,)
        c, deny = self.flags()
        self.assertIsNotNone(deny)
        s.mcp_refresh_bg.assert_called_with(s.ST.cwd)

    def test_guide_in_light_mode_is_strict(self):
        s = self.server
        self.run_list()
        s.CFG.update(connectors=["claude.ai Spotify"], trust="readonly")
        c, deny = self.flags()
        self.assertIn("--strict-mcp-config", c)
        self.assertIsNone(deny)

    def test_light_mode_off_is_unchanged(self):
        s = self.server
        self.run_list()
        for tr in ("readonly", "ask", "trust"):
            s.CFG.update(lean=False, trust=tr, connectors=[])
            before = s.build_cmd("/bin/claude", False)
            s.CFG["connectors"] = ["claude.ai Spotify"]
            after = s.build_cmd("/bin/claude", False)
            self.assertEqual(before, after, tr)
            for flag in ("--strict-mcp-config", "--disallowedTools", "--tools"):
                self.assertNotIn(flag, after)

    def test_folder_is_read_once_for_check_and_launch(self):
        s = self.server
        self.run_list()
        s.CFG["connectors"] = ["claude.ai Spotify"]
        c = s.build_cmd("/bin/claude", False, "/other")              # the list is for ST.cwd, the launch is elsewhere
        self.assertIn("--strict-mcp-config", c)
        seen = {}

        def build(binary, partial, folder=None):
            seen["folder"] = folder
            s.ST.cwd = "/changed"                                     # a folder change lands mid-launch
            return ["x"]

        def popen(argv, cwd=None, **kw):
            seen["cwd"] = cwd
            raise OSError("stop here")
        with mock.patch.object(s, "build_cmd", side_effect=build), mock.patch.object(s.subprocess, "Popen", side_effect=popen), \
                mock.patch.object(s.ST, "cwd", self.cwd):
            with self.assertRaises(OSError):
                s.run_claude("hi", lambda **k: None, False)
        self.assertEqual((seen["folder"], seen["cwd"]), (self.cwd, self.cwd))

    def test_one_background_refresh_at_a_time(self):
        s = self.server
        self.mcp_bg.stop()
        started = []
        with mock.patch.object(s.threading, "Thread", side_effect=lambda **kw: started.append(kw) or mock.Mock()):
            s.MCP.pending = False
            s.mcp_refresh_bg("/a")
            s.mcp_refresh_bg("/a")
        s.MCP.pending = False
        self.assertEqual(len(started), 1)

    def test_mapping(self):
        m = self.server._mcp_tool_prefix
        self.assertEqual(m("claude.ai Google Calendar"), "mcp__claude_ai_Google_Calendar")
        self.assertEqual(m("plugin:pdf-viewer:pdf"), "mcp__plugin_pdf-viewer_pdf")
        self.assertEqual(m("semble"), "mcp__semble")


class ConnectorEndpointTest(_ConnectorBase):
    def get(self, path, token=None):
        s = self.server
        h = object.__new__(s.Handler)
        h.path = path
        h.headers = {"X-Nixi-Token": s.TOKEN if token is None else token}
        h._host_ok = lambda: True
        h._json = mock.Mock()
        h.do_GET()
        return h._json.call_args.args

    def test_no_token_is_refused_without_running_the_list(self):
        with mock.patch.object(self.server, "mcp_servers") as ms:
            for tok in ("", "wrong"):
                body, code = self.get("/api/connectors?refresh=1", tok)
                self.assertEqual(code, 403)
                self.assertNotIn("items", body)
            ms.assert_not_called()

    def test_with_token_names_statuses_and_picked(self):
        s = self.server
        s.CFG["connectors"] = ["claude.ai Spotify"]
        self.run_list()
        with mock.patch.object(s.subprocess, "run") as run:
            (body,) = self.get("/api/connectors")
            run.assert_not_called()                           # (cached for this folder: no new run)
        self.assertEqual([i["name"] for i in body["items"]], NAMES)
        self.assertEqual(body["picked"], ["claude.ai Spotify"])
        self.assertIs(body["ok"], True)
        self.assertIs(body["lean"], True)
        self.assertNotIn("example", json.dumps(body))
        self.assertNotIn("/x/y.js", json.dumps(body))
        r = mock.Mock(returncode=1, stdout="", stderr="")
        with mock.patch.object(s.subprocess, "run", return_value=r) as run:
            (body,) = self.get("/api/connectors?refresh=1")
            run.assert_called_once()
        self.assertEqual((body["items"], body["ok"]), ([], False))


if __name__ == "__main__":
    unittest.main()
