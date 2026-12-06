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


if __name__ == "__main__":
    unittest.main()
