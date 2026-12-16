"""Regression test: /api/capture returns 403 in Nixi mode at Guide and Mechanic."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import nixi_env

REPO_ROOT = Path(__file__).resolve().parent.parent


class CaptureNixiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_env = os.environ.copy()
        cls.tmp = tempfile.mkdtemp(prefix="nixi-capture-test-")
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

    def test_capture_403_in_nixi_mode_guide_and_mechanic(self):
        s = self.s
        for label, tok in (("guide", s.TOOL_TOKEN), ("mechanic", s.TOKEN)):
            with self.subTest(trust=label), mock.patch.object(s, "BRIDGED", True), \
                    mock.patch.object(s, "trust_nixi", return_value=label), mock.patch.object(s, "capture") as cap:
                h = object.__new__(s.Handler)
                h.path = "/api/capture"
                h.headers = {"X-Nixi-Token": tok}
                h._host_ok = lambda: True
                h._body = lambda: json.dumps({"kind": "screen"}).encode()
                h._json = mock.Mock()
                h.do_POST()
                h._json.assert_called_once_with({"error": "off in nixi mode"}, 403)
                cap.assert_not_called()
