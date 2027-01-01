"""Contract between the window's POST actions and the click-key table."""
import ast
import inspect
import re
import textwrap
import time
from pathlib import Path
from unittest import mock

import test_click_lock
from test_speakable import _ServerEnv


class ClickTable(_ServerEnv):
    post = test_click_lock.ClickLock.post

    def setUp(self):
        s = self.server
        self.enterContext(mock.patch.dict(s.CLICK, claimed=False, spoiled=False))
        self.enterContext(mock.patch.object(s, "BRIDGED", False))
        for name in ("state_info", "plugins_act", "phone_pick_act", "consent_yes"):
            self.enterContext(mock.patch.object(s, name, return_value={"ok": True}))
        self.save = self.enterContext(mock.patch.object(s, "save_config"))
        self.enterContext(mock.patch.object(s.Wake, "ensure"))
        self.enterContext(mock.patch.object(s.Inbox, "call", return_value="ok"))
        self.key = self.post("/api/click-key")[0]["key"]

    def test_every_post_is_documented(self):
        handler = ast.parse(textwrap.dedent(inspect.getsource(self.server.Handler.do_POST)))
        routes = {n.value for n in ast.walk(handler) if isinstance(n, ast.Constant)
                  and isinstance(n.value, str) and n.value.startswith("/api/")}
        table = Path("docs/CLICKS.md").read_text()
        self.assertEqual(routes, set(re.findall(r'^\| `(/api/[\w/-]+)`', table, re.M)))

    def test_click_before_action(self):
        s = self.server
        self.enterContext(mock.patch.dict(s.Inbox.acts, n1=("rev", ["button"], time.monotonic())))
        effects = {path: getattr(s, fn) for path, fn in (
            ("consent", "consent_yes"), ("companion-plugins/consent", "plugins_act"),
            ("phone/ring", "phone_pick_act"), ("phone/share", "phone_pick_act"))}
        effects.update({"notify/act": s.Inbox.call, "settings": self.save,
                        "memory": self.enterContext(mock.patch.object(s, "mem_save")),
                        "history": self.enterContext(mock.patch.object(s, "HIST_PATH")).unlink})
        self.enterContext(mock.patch.object(s, "hist_load", return_value=[]))
        for path, body in (
            ("consent", {"nonce": "question"}), ("companion-plugins/consent", {}),
            ("phone/ring", {"id": "test"}), ("phone/share", {"id": "test", "what": "clip"}),
            ("notify/act", {"key": "n1", "how": "action", "rev": "rev", "i": 0}),
            ("settings", {"root": "yes", "size": 1.1}), ("settings", {"trust": "trust"}),
            ("settings", {"eleven_on": True, "confirm": "cloud"}),
            ("history", {"op": "clear"}), ("memory", {"op": "clear"}),
        ):
            for click in ("", "wrong", self.key):
                with self.subTest(path=path, body=body, valid=click == self.key):
                    effect = effects[path]
                    effect.reset_mock()
                    result = self.post("/api/" + path, body, click=click)
                    if click == self.key:
                        self.assertEqual(result[1], 200, result)
                        effect.assert_called_once()
                        if path == "notify/act":
                            self.assertTrue(result[0]["ok"])
                    else:
                        self.assertEqual(result, ({"ok": False, "need_click": True}, 403))
                        effect.assert_not_called()

    def test_locked_key_leaves_denials_stop_voice_and_cli_available(self):
        s = self.server
        self.assertEqual(self.post("/api/click-key")[1], 403)
        for name in ("withdraw", "consent_deny", "stop_all", "stop_proc"):
            self.enterContext(mock.patch.object(s, name, return_value={"ok": True}))
        self.enterContext(mock.patch.object(s.VISITS, "end"))
        for path, body in (("consent", {"deny": "q"}), ("consent", {"withdraw": True}),
                           ("settings", {"root": False}), ("settings", {"trust": "ask"}),
                           ("settings", {"eleven_on": False}), ("settings", {"size": 1.2}),
                           ("settings", {"card_text": 1.2}), ("mirror/off", {}),
                           ("stop", {}), ("visit/end", {"id": "test"})):
            with self.subTest(path=path, body=body):
                self.assertEqual(self.post("/api/" + path, body)[1], 200)
        self.assertEqual(self.post("/api/wa/stop", click=self.key)[1], 403)
        with mock.patch.object(s, "BRIDGED", True):
            self.assertEqual(self.post("/api/memory", {"op": "clear"}, click=self.key),
                             ({"error": "off in nixi mode"}, 403))
        with mock.patch.dict(s.CFG, phone_on=True), mock.patch.object(type(s.Phone), "connected", True), \
                mock.patch.object(s, "phone_choose", return_value=([{"id": "one"}], None)), \
                mock.patch.object(s, "phone_ring", return_value={"say": "ringing"}) as ring:
            self.assertEqual(self.post("/api/quick", {"text": "ring my phone"})[0]["say"], "ringing")
            ring.assert_called_once_with({"id": "one"})
