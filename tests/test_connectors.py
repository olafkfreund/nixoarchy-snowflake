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
        self.real_find_claude = s.find_claude
        for p in (mock.patch.object(s, "claude_bin", return_value="/bin/claude"),
                  mock.patch.object(s, "find_claude", return_value="/bin/claude"),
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

    def test_old_list_is_strict_and_refreshed(self):
        s = self.server
        self.run_list()
        s.CFG["connectors"] = ["claude.ai Spotify"]
        s.MCP.snap = s.MCP.snap[:3] + (s.MCP.snap[3] - 3700,)
        c, deny = self.flags()
        self.assertIn("--strict-mcp-config", c)            # (#175: a server added since could load unpicked)
        self.assertIsNone(deny)
        s.mcp_refresh_bg.assert_called_with(s.ST.cwd)

    def test_standalone_still_denies_ai_mirror(self):
        s = self.server
        self.run_list(out=LIST + "ai-mirror: ai-mirror mcp - ✔ Connected\n")
        s.CFG["connectors"] = ["claude.ai Spotify"]
        c, deny = self.flags()
        self.assertIn("mcp__ai-mirror", deny)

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


class NixiModeLightTest(_ConnectorBase):
    """#175: Light mode in Nixi mode: the setting and what Bridge.env() hands the bridge."""
    def setUp(self):
        super().setUp()
        s = self.server
        self.saved["nixi_lean"] = s.CFG.get("nixi_lean")
        s.CFG["nixi_lean"] = True
        self.conf = {"agent": "", "trust": "mechanic"}
        for p in (mock.patch.object(s, "BRIDGED", True),
                  mock.patch.object(s, "nixi_conf", side_effect=lambda: dict(self.conf)),
                  mock.patch.dict(s.os.environ, {}, clear=False)):
            p.start()
            self.addCleanup(p.stop)
        s.os.environ.pop("NIXI_CWD", None)
        self.folder = s.bridge_folder()
        self.cwd = self.folder                                 # (run_list lists the bridge's folder)

    def env(self):
        return self.server.Bridge().env()

    def test_off_sets_nothing_and_drops_stale_values(self):
        s = self.server
        s.CFG["nixi_lean"] = False
        s.os.environ.update(NIXI_LEAN="1", NIXI_LEAN_DENY='["mcp__x"]')
        e = self.env()
        self.assertNotIn("NIXI_LEAN", e)
        self.assertNotIn("NIXI_LEAN_DENY", e)
        self.assertNotIn("NIXI_CWD", e)

    def test_other_agents_get_nothing(self):
        for agent in ("codex", "opencode"):
            self.conf["agent"] = agent
            self.assertNotIn("NIXI_LEAN", self.env(), agent)
        for agent in ("claude", ""):
            self.conf["agent"] = agent
            self.assertEqual(self.env()["NIXI_LEAN"], "1", agent)

    def test_strict_cases_leave_the_deny_list_unset(self):
        s = self.server
        e = self.env()                                         # nothing picked
        self.assertEqual((e["NIXI_LEAN"], e["NIXI_CWD"]), ("1", self.folder))
        self.assertNotIn("NIXI_LEAN_DENY", e)
        s.CFG["connectors"] = ["claude.ai Spotify"]
        self.assertNotIn("NIXI_LEAN_DENY", self.env())         # no list yet
        s.mcp_refresh_bg.assert_called_with(self.folder)
        self.run_list()
        self.conf["trust"] = "guide"
        self.assertNotIn("NIXI_LEAN_DENY", self.env())         # Guide
        self.conf["trust"] = "mechanic"
        s.MCP.snap = s.MCP.snap[:3] + (s.MCP.snap[3] - 3700,)
        self.assertNotIn("NIXI_LEAN_DENY", self.env())         # over an hour old
        s.MCP.snap = ("/elsewhere",) + s.MCP.snap[1:3] + (s.time.time(),)
        self.assertNotIn("NIXI_LEAN_DENY", self.env())         # another folder

    def test_spotify_only_and_all_picked(self):
        s = self.server
        self.run_list(out=LIST + "ai-mirror: ai-mirror mcp - ✔ Connected\n")
        s.CFG["connectors"] = ["claude.ai Spotify"]
        deny = json.loads(self.env()["NIXI_LEAN_DENY"])
        self.assertEqual(deny, [s._mcp_tool_prefix(n) for n in NAMES if n != "claude.ai Spotify"])
        self.assertNotIn("mcp__ai-mirror", deny)               # nixi's own server, never denied in Nixi mode
        s.CFG["connectors"] = list(NAMES)
        self.assertEqual(self.env()["NIXI_LEAN_DENY"], "[]")   # all picked: deny none

    def test_folder_follows_the_bridge(self):
        s = self.server
        home = s.Path.home()
        (home / ".config").mkdir(parents=True, exist_ok=True)
        nixi = home / ".config" / "nixi"
        if nixi.is_dir():
            nixi.rmdir()
        self.assertEqual(s.bridge_folder(), str(home))
        nixi.write_text("a file still counts, as existsSync does")
        try:
            self.assertEqual(s.bridge_folder(), str(nixi))
        finally:
            nixi.unlink()
        s.os.environ["NIXI_CWD"] = "rel/dir"
        self.assertEqual(s.bridge_folder(), s.os.path.join(s.ST.cwd, "rel/dir"))
        s.os.environ["NIXI_CWD"] = "/abs/dir"
        self.assertEqual(self.env()["NIXI_CWD"], "/abs/dir")

    def test_setting_is_a_json_bool_only(self):
        s = self.server
        self.assertIs(s.DEFAULTS["nixi_lean"], False)
        self.assertIn("nixi_lean", s.SHARED_OK)
        h = object.__new__(s.Handler)
        h.path, h.headers, h._host_ok, h._json = "/api/settings", {"X-Nixi-Token": s.TOKEN}, (lambda: True), mock.Mock()
        with mock.patch.object(s.quick, "projects", return_value={}):
            for body, want in (({"nixi_lean": False}, False), ({"nixi_lean": "true"}, False), ({"nixi_lean": 1}, False),
                               ({"nixi_lean": True}, True), ({"nixi_lean": "false"}, True)):
                h._body = lambda b=body: json.dumps(b).encode()
                h.do_POST()
                self.assertIs(s.CFG["nixi_lean"], want, body)
                self.assertIs(s.state_info()["nixi_lean"], want)
        saved = s.CONF_PATH.read_text() if s.CONF_PATH.exists() else None
        s.CONF_PATH.parent.mkdir(parents=True, exist_ok=True)
        try:
            for bad in ("false", 1, None):
                s.CONF_PATH.write_text(json.dumps({"nixi_lean": bad}))
                self.assertIs(s.load_config()["nixi_lean"], False, bad)
        finally:
            s.CONF_PATH.unlink(missing_ok=True) if saved is None else s.CONF_PATH.write_text(saved)

    def test_discovery_finds_claude_in_nixi_mode(self):
        s = self.server
        stub = s.Path.home() / "claude-stub"
        stub.parent.mkdir(parents=True, exist_ok=True)
        stub.write_text("#!/bin/sh\nexit 0\n")
        stub.chmod(0o700)
        self.addCleanup(stub.unlink)
        self.saved["claude_bin"] = s.CFG.get("claude_bin")
        s.CFG["claude_bin"] = str(stub)
        with mock.patch.object(s, "claude_bin", wraps=lambda: None), \
                mock.patch.object(s, "find_claude", self.real_find_claude):   # (the real lookup; launches stay guarded)
            r = mock.Mock(returncode=0, stdout=LIST, stderr="")
            with mock.patch.object(s.subprocess, "run", return_value=r) as run:
                items = s.mcp_servers(self.folder, refresh=True)
        self.assertEqual(run.call_args.args[0], [str(stub), "mcp", "list"])
        self.assertEqual([i["name"] for i in items], NAMES)

    def test_untrusted_folder_rows_are_listed(self):
        # The bridge's folder is one Claude was never run in: local servers show "Not checked" there (live, #175).
        out = LIST + "ai-mirror: ai-mirror mcp - - Not checked (folder not trusted; run `claude` here)\n" \
                     "nixos: /nix/store/x/bin/mcp-nixos - - Not checked (folder not trusted; run `claude` here)\n"
        items, _ = self.run_list(out=out)
        self.assertEqual([i["name"] for i in items], NAMES + ["ai-mirror", "nixos"])
        self.assertEqual([i["status"] for i in items[-2:]], ["unchecked", "unchecked"])
        self.server.CFG["connectors"] = ["claude.ai Spotify"]
        self.assertIn("mcp__nixos", json.loads(self.env()["NIXI_LEAN_DENY"]))   # unpicked, so denied
        items, _ = self.run_list(out=LIST + "nixos: x - - Checked later\n")
        self.assertEqual(items, [])                          # (any other dash status still fails closed)

    def test_only_ai_mirror_picked_is_strict(self):
        s = self.server
        self.run_list(out="Checking MCP server health…\n\nai-mirror: ai-mirror mcp - ✔ Connected\n")
        s.CFG["connectors"] = ["ai-mirror"]
        self.assertNotIn("NIXI_LEAN_DENY", self.env())       # nothing the user can see is picked

    def test_one_agent_reading_per_launch(self):
        s = self.server
        reads = iter([{"agent": "claude", "trust": "mechanic"}, {"agent": "codex", "trust": "mechanic"}] * 3)
        with mock.patch.object(s, "nixi_conf", side_effect=lambda: next(reads)):
            e = self.env()
        self.assertEqual((e.get("NIXI_AGENT"), e.get("NIXI_LEAN")), ("claude", "1"))

    def test_endpoint_lists_the_bridge_folder_without_ai_mirror(self):
        s = self.server
        self.run_list(out=LIST + "ai-mirror: ai-mirror mcp - ✔ Connected\n")
        s.CFG["connectors"] = ["ai-mirror", "claude.ai Spotify"]
        (body,) = ConnectorEndpointTest.get(self, "/api/connectors")
        self.assertEqual([i["name"] for i in body["items"]], NAMES)
        self.assertIs(body["ok"], True)
        self.assertIs(body["lean"], True)
        self.assertEqual(body["picked"], ["claude.ai Spotify"])


if __name__ == "__main__":
    unittest.main()
