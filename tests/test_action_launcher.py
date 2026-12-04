"""Native desktop action launcher checks with isolated state and no display."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import test_window_token as native


ROOT = Path(__file__).resolve().parents[1]


class Launcher(unittest.TestCase):
    def test_early_guard(self):
        with tempfile.TemporaryDirectory() as temp:
            state = Path(temp) / "data"
            env = dict(os.environ, XDG_DATA_HOME=str(state), NIXI_COMPANION_BROWSER="1",
                       NIXI_COMPANION_APP=str(ROOT / "app"), NIXI_COMPANION_PYTHON=str(Path(temp) / "missing"))
            for args in [("--available",), ("mute",), ("unknown",), ("history", "extra")]:
                with self.subTest(args=args):
                    result = subprocess.run([ROOT / "bin/nixi-companion", "action", *args], env=env,
                                            capture_output=True, timeout=3)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(state.exists(), "action guard created state before returning")

    def test_probe_only(self):
        with tempfile.TemporaryDirectory() as temp:
            probe = Path(temp) / "python"
            probe.write_text('#!/usr/bin/env bash\n[[ "$1" = -B && "$2" = -c && "$4" = action ]] || exit 2\nexit "$PROBE_RC"\n')
            probe.chmod(0o700)
            state = Path(temp) / "data"
            for args, probe_rc, expected in [(("--available",), 0, 0), (("--available",), 1, 1),
                                             (("mute",), 1, 1), (("unknown",), 0, 2), ((), 0, 2)]:
                env = dict(os.environ, XDG_DATA_HOME=str(state), NIXI_COMPANION_BROWSER="0",
                           NIXI_COMPANION_APP=str(ROOT / "app"), NIXI_COMPANION_PYTHON=str(probe),
                           PROBE_RC=str(probe_rc))
                result = subprocess.run([ROOT / "bin/nixi-companion", "action", *args], env=env,
                                        capture_output=True, timeout=3)
                self.assertEqual(result.returncode, expected, result.stderr)
                self.assertFalse(state.exists())


class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        native.setUpModule()
        cls.addClassCleanup(native.tearDownModule)

    def test_send_requires_ack_without_starting_another_window(self):
        w = native.window
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(w, "SOCK", temp + "/sock"), \
                socket.socket(socket.AF_UNIX) as srv, mock.patch.object(w, "NixiWindow") as constructor:
            srv.bind(w.SOCK)
            srv.listen()
            for reply in (b"", None, b"1"):
                received = []
                def serve():
                    with srv.accept()[0] as peer:
                        received.append(peer.recv(64))
                        if reply is None:
                            peer.recv(1)  # wait for the client timeout
                        else:
                            peer.sendall(reply)
                t = threading.Thread(target=serve, daemon=True)
                t.start()
                with mock.patch.object(sys, "argv", ["window.py", native.URL, "action:mute"]):
                    if reply == b"1":
                        w.main()
                    else:
                        with self.assertRaisesRegex(SystemExit, "acknowledge"):
                            w.main()
                t.join(2)
                self.assertFalse(t.is_alive())
                self.assertEqual(received, [b"action:mute"])
                constructor.assert_not_called()

    def test_dispatch_once_on_ready(self):
        w = native.window
        win = w.NixiWindow.__new__(w.NixiWindow)
        win.view, win.url = mock.Mock(), native.URL
        win._hand_token = win._tell_page = win._push_zoom = win._send_corner = mock.Mock()
        win.actions_pending = False
        win.win = mock.Mock()
        win.win.get_visible.return_value = False
        win.show, win._js = mock.Mock(), mock.Mock()
        win._start_page()
        changed = dict(call.args for call in win.view.connect.call_args_list)["load-changed"]
        conn = mock.MagicMock()
        win._accept_action("action:mute", conn)
        conn.sendall.assert_called_once_with(b"1")
        win._js.assert_not_called()
        for _ in range(2):
            changed(win.view, w.WebKit2.LoadEvent.FINISHED)
        win.show.assert_called_once_with(announce=False)
        win._js.assert_called_once_with('window.nixiCmd&&nixiCmd("action:mute")')
        win.cmd("listen")
        self.assertEqual(win.show.call_args, mock.call(announce=True))


if __name__ == "__main__":
    unittest.main()
