import os
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
LAUNCHER = REPO_ROOT / "bin" / "nixi-companion"


class CancelLauncherTest(unittest.TestCase):
    """`nixi-companion cancel` against temp runtime/home dirs and a recording stub."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.runtime_dir = root / "run"
        self.runtime_dir.mkdir()
        self.home_dir = root / "home"
        self.home_dir.mkdir()
        self.app_dir = root / "app"
        self.app_dir.mkdir()
        self.sock_path = self.runtime_dir / f"nixi-companion-{os.getuid()}.sock"
        self.stub_log = root / "stub_calls.log"
        self.stub_py = root / "stub_python.sh"
        self.stub_py.write_text(
            f"#!/usr/bin/env bash\n"
            f"printf '%s\\n' \"$*\" >> {str(self.stub_log)!r}\n"
            f"exec {sys.executable!r} \"$@\"\n"
        )
        self.stub_py.chmod(0o755)
        self.env = dict(
            os.environ,
            HOME=str(self.home_dir),
            XDG_RUNTIME_DIR=str(self.runtime_dir),
            NIXI_COMPANION_APP=str(self.app_dir),
            NIXI_COMPANION_PYTHON=str(self.stub_py),
        )

    def tearDown(self):
        self.tmp.cleanup()

    def run_cancel(self):
        return subprocess.run(
            ["bash", str(LAUNCHER), "cancel"],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_no_socket_exits_zero_silently_without_starting_server(self):
        r = self.run_cancel()
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")
        calls = self.stub_log.read_text() if self.stub_log.exists() else ""
        self.assertNotIn("server.py", calls)

    def test_listening_socket_receives_cancel(self):
        received = []
        ready = threading.Event()

        def serve():
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as srv:
                srv.bind(str(self.sock_path))
                srv.listen(1)
                ready.set()
                conn, _ = srv.accept()
                with conn:
                    received.append(conn.recv(1024))

        t = threading.Thread(target=serve, daemon=True)
        t.start()
        self.assertTrue(ready.wait(timeout=2))

        r = self.run_cancel()
        t.join(timeout=2)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")
        self.assertEqual(received, [b"cancel"])

    def test_stale_socket_exits_zero_silently_without_starting_server(self):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.bind(str(self.sock_path))
        self.assertTrue(self.sock_path.exists())

        r = self.run_cancel()
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")
        calls = self.stub_log.read_text() if self.stub_log.exists() else ""
        self.assertNotIn("server.py", calls)


if __name__ == "__main__":
    unittest.main()
