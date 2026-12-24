"""#253 step 7: the window's cancel key also takes control back, posting /api/mirror/off (the server's stop_all).

No display: gi is stubbed as in test_window_token.py. urlopen is mocked in every test (never a socket to a live companion)
and the token read is patched (never the live runtime.json). The command socket is a temp path."""
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import test_window_token as wt                  # (a module: its test classes are not collected here)

URL = "http://127.0.0.1:9/?native=1"             # (port 9, discard: even an unpatched post reaches no companion)
JS = "window.nixiCmd&&nixiCmd('cancel')"


def setUpModule():
    wt.setUpModule()


def tearDownModule():
    wt.tearDownModule()


class WindowCancelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        w = wt.window
        cls.tmp = tempfile.TemporaryDirectory()
        cls.sock = str(Path(cls.tmp.name) / "cmd.sock")
        cls.win = w.NixiWindow.__new__(w.NixiWindow)
        cls.win.url = URL
        cls.returns = []
        cls.patches = [mock.patch.object(w, "SOCK", cls.sock),
                       mock.patch.object(w.GLib, "idle_add", side_effect=lambda fn, *a: cls.returns.append(fn(*a)))]
        for p in cls.patches:
            p.start()
        threading.Thread(target=cls.win._serve, daemon=True).start()     # (blocks on accept for the rest of the run)
        end = time.monotonic() + 2
        while not Path(cls.sock).exists() and time.monotonic() < end:
            time.sleep(0.01)

    @classmethod
    def tearDownClass(cls):
        for p in reversed(cls.patches):
            p.stop()
        cls.tmp.cleanup()

    def setUp(self):
        self.win._js = mock.Mock(return_value=None)          # (as the real _js: evaluate_javascript returns nothing)
        self.win._token = mock.Mock(return_value="tok")
        self.returns.clear()
        # (window's own urllib.request: test_window_token's sys.modules patch may leave a different module object behind)
        self.urlopen = self.enterContext(mock.patch.object(wt.window.urllib.request, "urlopen"))
        self.log = self.enterContext(mock.patch.object(wt.window, "log"))

    def cancel(self):
        c = socket.socket(socket.AF_UNIX)
        c.connect(self.sock)
        c.sendall(b"cancel")
        c.close()
        end = time.monotonic() + 2
        while not self.returns and time.monotonic() < end:
            time.sleep(0.01)
        time.sleep(0.2)                                          # (the post runs on its own thread)

    def test_cancel_posts_mirror_off_and_runs_the_page_js(self):
        self.cancel()
        self.win._js.assert_called_once_with(JS)
        self.assertEqual(self.returns, [None])                   # a truthy return would make idle_add repeat the Stop
        self.win._token.assert_called_once_with(tries=1)
        req = self.urlopen.call_args.args[0]
        self.assertEqual(req.full_url, "http://127.0.0.1:9/api/mirror/off")
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.data, b"{}")
        self.assertEqual(req.get_header("X-nixi-token"), "tok")

    def test_failing_post_is_logged_by_class_name(self):
        self.urlopen.side_effect = OSError("SENTINEL refused")
        self.cancel()
        self.win._js.assert_called_once_with(JS)
        self.assertEqual(self.returns, [None])
        self.log.assert_called_once()
        self.assertIn("OSError", self.log.call_args.args[0])
        self.assertNotIn("SENTINEL", self.log.call_args.args[0])

    def test_no_token_posts_nothing(self):
        self.win._token.return_value = ""
        self.cancel()
        self.win._js.assert_called_once_with(JS)
        self.urlopen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
