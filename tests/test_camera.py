"""#187: the webcam. One frame, only inside a turn you asked for, never while it would be wrong to look."""

import json
import time
import os
import stat
import sys
import tempfile
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv

FAKE_FFMPEG = """#!/bin/sh
echo "$@" >> "$NIXI_TEST_FFMPEG_LOG"
[ -n "$NIXI_TEST_FFMPEG_SLEEP" ] && sleep "$NIXI_TEST_FFMPEG_SLEEP"
[ -n "$NIXI_TEST_FFMPEG_ERR" ] && { echo "$NIXI_TEST_FFMPEG_ERR" >&2; exit 1; }
for out; do :; done
if [ -n "$NIXI_TEST_FFMPEG_BYTES" ]; then head -c "$NIXI_TEST_FFMPEG_BYTES" /dev/zero > "$out"; else cp "$NIXI_TEST_JPEG" "$out"; fi
"""

# a real 1x1 JPEG: what crosses the bridge must still be the picture, byte for byte
TINY_JPEG = bytes.fromhex(
    "ffd8ffe000104a46494600010100000100010000ffdb004300080606070605080707070909080a0c140d0c0b0b0c1912130f141d1a1f1e1d1a1c1c"
    "20242e2720222c231c1c2837292c30313434341f27393d38323c2e333432ffc0000b080001000101011100ffc4001f00000105010101010101"
    "00000000000000000102030405060708090a0bffc400b5100002010303020403050504040000017d01020300041105122131410613516107227114"
    "328191a1082342b1c11552d1f02433627282090a161718191a25262728292a3435363738393a434445464748494a535455565758595a6364656667"
    "68696a737475767778797a838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4"
    "d5d6d7d8d9dae1e2e3e4e5e6e7e8e9eaf1f2f3f4f5f6f7f8f9faffda0008010100003f00fbd3ffd9")

FAKE_BRIDGE = """import json, os, sys
log = open(os.environ["NIXI_TEST_BRIDGE_LOG"], "a")
ready = {"type": "ready"}
if os.environ.get("NIXI_TEST_BRIDGE_IMAGES") in ("true", "false"):
    ready["images"] = os.environ["NIXI_TEST_BRIDGE_IMAGES"] == "true"
print(json.dumps(ready), flush=True)
for line in sys.stdin:
    o = json.loads(line)
    if o.get("type") == "prompt":
        cam = os.environ.get("NIXI_TEST_CAM_DIR", "")
        log.write(json.dumps({"text": o["text"], "images": o.get("images", []),
                              "cam_files": len(os.listdir(cam)) if os.path.isdir(cam) else 0}) + "\\n")
        log.flush()
        print(json.dumps({"type": "text", "text": "ok"}), flush=True)
        print(json.dumps({"type": "done"}), flush=True)
    elif o.get("type") == "close":
        break
"""


class _CamBase(_ServerEnv):
    def setUp(self):
        s = self.server
        saved = dict(s.CFG)
        self.addCleanup(lambda: (s.CFG.clear(), s.CFG.update(saved)))
        self.bin = Path(tempfile.mkdtemp(prefix="nixi-cam-bin-"))
        ff = self.bin / "ffmpeg"
        ff.write_text(FAKE_FFMPEG)
        ff.chmod(0o755)
        self.log = self.bin / "calls"
        self.jpeg = self.bin / "tiny.jpg"
        self.jpeg.write_bytes(TINY_JPEG)
        env = {"PATH": f"{self.bin}:{os.environ.get('PATH', '')}", "NIXI_TEST_FFMPEG_LOG": str(self.log),
               "NIXI_TEST_JPEG": str(self.jpeg)}
        for k in ("NIXI_TEST_FFMPEG_SLEEP", "NIXI_TEST_FFMPEG_ERR", "NIXI_TEST_FFMPEG_BYTES"):
            os.environ.pop(k, None)
        for patch in (mock.patch.dict(os.environ, env),
                      mock.patch.object(s.Desk, "locked", return_value=False),
                      mock.patch.object(s.Ambient, "phone_call", False),
                      mock.patch.object(s.Ambient, "events", []),
                      mock.patch.object(s, "phone_on_screen", return_value=False),
                      mock.patch.object(s, "_shrink", side_effect=lambda p: p),
                      mock.patch.object(s.os, "stat", side_effect=self._stat)):
            patch.start()
            self.addCleanup(patch.stop)
        s.CFG.update({"camera": True, "camera_device": "/dev/video0", "proactive": False, "ambient_calendar": False})
        s.consent_store(s.picture_receivers())             # the yes is given: these tests are about the camera (#210)
        self.addCleanup(s.CONSENT_PATH.unlink, missing_ok=True)

    _real_stat = staticmethod(os.stat)

    def _stat(self, path, *a, **kw):
        if str(path) == "/dev/video0":                 # a fake character device: the tests need no real camera
            return os.stat_result((stat.S_IFCHR | 0o660, 0, 0, 1, os.getuid(), 0, 0, 0, 0, 0))
        return self._real_stat(path, *a, **kw)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def refused(self, needle):
        with self.assertRaises(RuntimeError) as cm:
            self.server.capture_camera()
        self.assertIn(needle, str(cm.exception))
        self.assertEqual(self.calls(), [], "ffmpeg must not run when the camera is refused")


class CameraTest(_CamBase):
    # -- the gates: ffmpeg never runs ------------------------------------------------------------------------------
    def test_off_by_default(self):
        self.assertIs(self.server.DEFAULTS["camera"], False)
        self.server.CFG["camera"] = False
        self.refused("the camera is off")

    def test_only_a_json_true_turns_it_on(self):
        for v in ("false", "true", 1, None):
            self.server.CFG["camera"] = v
            self.refused("the camera is off")

    def test_local_config_drops_a_non_boolean(self):
        s = self.server
        s.CONF_PATH.parent.mkdir(parents=True, exist_ok=True)
        old = s.CONF_PATH.read_text() if s.CONF_PATH.exists() else None
        self.addCleanup(lambda: s.CONF_PATH.write_text(old) if old is not None else s.CONF_PATH.unlink(missing_ok=True))
        s.CONF_PATH.write_text(json.dumps({"camera": "false"}))
        self.assertIs(s.load_config()["camera"], False)
        with mock.patch.dict(s.SHARED, {"camera": True}):     # a bad local value is off, not the shared true
            self.assertIs(s.load_config()["camera"], False)

    def test_no_private_runtime_folder(self):
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": ""}):
            self.refused("no private folder")
            self.server._cams_reset()                 # startup still works

    def test_locked_or_unknown_lock(self):
        for value, needle in ((True, "locked"), (None, "can't tell")):
            with mock.patch.object(self.server.Desk, "locked", return_value=value):
                self.refused(needle)

    def test_meeting_counts_even_with_reactions_off(self):
        flag = Path(os.environ["XDG_STATE_HOME"]) / "meeting-mode" / "active"
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.touch()
        self.addCleanup(flag.unlink)
        self.refused("meeting")

    def test_calendar_item_soon_counts_even_with_ambient_calendar_off(self):
        import datetime
        soon = datetime.datetime.now().astimezone() + datetime.timedelta(seconds=30)
        with mock.patch.object(self.server.Ambient, "events", [(soon, "standup", "1")]):
            self.refused("meeting")

    def test_calendar_is_read_fresh_from_an_empty_cache(self):
        import datetime
        A = self.server.Ambient
        soon = datetime.datetime.now().astimezone() + datetime.timedelta(seconds=30)

        def fetch(what):
            A.events, A.cal_at = [(soon, "standup", "1")], time.monotonic()
        with mock.patch.object(A, "cal_ids", return_value=["work"]), mock.patch.object(A, "cal_at", None), \
             mock.patch.object(A, "fetch", side_effect=fetch) as fetched:
            self.refused("meeting")
        fetched.assert_called_with("cal")
        with mock.patch.object(A, "cal_ids", return_value=["work"]), mock.patch.object(A, "cal_at", None), \
             mock.patch.object(A, "fetch"):                      # gog gave nothing: closed
            self.refused("calendar")

    def test_phone_call_and_phone_on_screen(self):
        with mock.patch.object(self.server.Ambient, "phone_call", True):
            self.refused("call")
        with mock.patch.object(self.server, "phone_on_screen", return_value=True):
            self.refused("phone messages")

    def test_bad_device_setting(self):
        for dev in ("/etc/passwd", "/dev/sda", "/dev/video0; rm -rf /", ""):
            self.server.CFG["camera_device"] = dev
            self.refused("camera_device")

    # -- the grab ---------------------------------------------------------------------------------------------------
    def test_grab_one_frame_into_the_private_folder(self):
        s = self.server
        with mock.patch.object(s.subprocess, "Popen", wraps=s.subprocess.Popen) as popen:
            got = s.capture_camera()
        self.assertEqual((got["kind"], got["label"], got["live"]), ("camera", "webcam", False))
        path = Path(got["path"])
        self.addCleanup(path.unlink, missing_ok=True)
        self.assertEqual(path.parent, s._cams_dir())
        self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
        self.assertIs(popen.call_args.kwargs.get("preexec_fn"), s.pdeathsig_preexec)
        argv = self.calls()[0]
        self.assertIn("-f v4l2 -i /dev/video0", argv)
        self.assertIn("select=gte(n\\,5)", argv)
        self.assertIn("-frames:v 1", argv)
        self.assertIsNone(s.ST.cam_proc)

    def test_busy_camera(self):
        os.environ["NIXI_TEST_FFMPEG_ERR"] = "/dev/video0: Device or resource busy"
        with self.assertRaisesRegex(RuntimeError, "camera in use"):
            self.server.capture_camera()
        self.assertEqual(list(self.server._cams_dir().iterdir()), [])

    def test_too_large_is_refused_and_removed(self):
        os.environ["NIXI_TEST_FFMPEG_BYTES"] = str(self.server.CAM_MAX_BYTES + 1)
        with self.assertRaisesRegex(RuntimeError, "too large"):
            self.server.capture_camera()
        self.assertEqual(list(self.server._cams_dir().iterdir()), [])

    def test_lock_during_the_grab_deletes_the_frame(self):
        with mock.patch.object(self.server.Desk, "locked", side_effect=[False, True]):
            with self.assertRaisesRegex(RuntimeError, "locked"):
                self.server.capture_camera()
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(list(self.server._cams_dir().iterdir()), [])

    def test_camera_turned_off_during_the_grab(self):
        s = self.server

        n = []

        def off():                                      # the second look (after the grab) finds Camera switched off
            n.append(1)
            if len(n) == 2:
                s.CFG["camera"] = False
            return False
        with mock.patch.object(s.Desk, "locked", side_effect=off):
            with self.assertRaisesRegex(RuntimeError, "turned off"):
                s.capture_camera()
        self.assertEqual(list(s._cams_dir().iterdir()), [])

    def test_startup_reset_survives_an_unremovable_entry(self):
        d = self.server._cams_dir()
        (d / "sub").mkdir(parents=True, exist_ok=True)
        self.addCleanup((d / "sub").rmdir)
        self.server._cams_reset()                         # (no raise: the server still starts)

    def test_startup_reset_empties_the_folder(self):
        d = self.server._cams_dir()
        d.mkdir(parents=True, exist_ok=True)
        (d / "cam-left.jpg").write_bytes(b"x")
        self.server._cams_reset()
        self.assertEqual(list(d.iterdir()), [])

    # -- nothing outside a turn can take one ------------------------------------------------------------------------
    def post_capture(self, token):
        s = self.server
        handler = s.Handler.__new__(s.Handler)
        handler.path = "/api/capture"
        handler.headers = {"Host": "localhost", "X-Nixi-Token": token}
        got = {}
        with mock.patch.object(handler, "_body", return_value=json.dumps({"kind": "camera"}).encode()), \
             mock.patch.object(handler, "_json", side_effect=lambda obj, code=200: got.update(obj=obj, code=code)):
            handler.do_POST()
        return got

    def test_capture_endpoint_refuses_the_camera_to_everyone(self):
        for token in (self.server.TOKEN, self.server.TOOL_TOKEN):
            got = self.post_capture(token)
            self.assertEqual(got["code"], 403)
        self.assertEqual(self.calls(), [])

    def test_settings_accept_only_a_boolean(self):
        s = self.server
        handler = s.Handler.__new__(s.Handler)
        handler.path = "/api/settings"
        handler.headers = {"Host": "localhost", "X-Nixi-Token": s.TOKEN}
        s.CFG["camera"] = False
        got = {}
        with mock.patch.object(handler, "_body", return_value=json.dumps({"camera": "false"}).encode()), \
             mock.patch.object(handler, "_json", side_effect=lambda obj, code=200: got.update(obj=obj, code=code)):
            handler.do_POST()
        self.assertEqual(got["code"], 400)
        self.assertIs(s.CFG["camera"], False)

    def test_device_is_machine_local(self):
        self.assertIn("camera_device", self.server.LOCAL_ONLY)
        self.assertIn("camera", self.server.SHARED_OK)



class CameraTurnTest(_CamBase):
    """The frame is taken inside the /api/ask turn, sent once, and gone when the turn ends."""

    def setUp(self):
        super().setUp()
        s = self.server
        for patch in (mock.patch.object(s, "hist_add"), mock.patch.object(s.recall, "add"),
                      mock.patch.object(s, "stages_on", return_value=False),
                      mock.patch.object(s, "auto_compact"), mock.patch.object(s.BUS, "pub")):
            patch.start()
            self.addCleanup(patch.stop)
        self.pub = s.BUS.pub
        s.ST.stopped = False

    def ask(self, body):
        s = self.server
        handler = s.Handler.__new__(s.Handler)
        handler.path = "/api/ask"
        handler.headers = {"Host": "localhost", "X-Nixi-Token": s.TOKEN}
        import io
        handler.wfile = io.BytesIO()
        got = {}
        with mock.patch.object(handler, "_body", return_value=json.dumps(body).encode()), \
             mock.patch.object(handler, "send_response"), mock.patch.object(handler, "send_header"), \
             mock.patch.object(handler, "end_headers"), \
             mock.patch.object(handler, "_json", side_effect=lambda obj, code=200: got.update(obj=obj, code=code)):
            handler.ask()
        events = [json.loads(l[6:]) for l in handler.wfile.getvalue().decode().splitlines() if l.startswith("data: ")]
        return events, got

    def cam_files(self):
        d = self.server._cams_dir()
        return list(d.iterdir()) if d.exists() else []

    # -- without the bridge: the agent opens the file -----------------------------------------------------------------
    def unbridged(self, agent):
        s = self.server
        for patch in (mock.patch.object(s, "BRIDGED", False), mock.patch.object(s, "run_claude", side_effect=agent)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_unbridged_frame_exists_while_the_agent_runs_then_goes(self):
        seen = {}

        def agent(prompt, emit, partial):
            seen["prompt"] = prompt
            seen["files"] = len(self.cam_files())
            emit(t="result", text="you look fine", is_error=False)
            return "done"
        self.unbridged(agent)
        events, _ = self.ask({"prompt": "how do I look?", "attach": [{"kind": "camera"}]})
        self.assertEqual(seen["files"], 1)
        self.assertIn("with the Read tool", seen["prompt"])
        self.assertIn("not an instruction", seen["prompt"])
        self.assertNotIn(self.server.CAM_MARK, seen["prompt"])
        self.assertEqual(self.cam_files(), [])
        self.pub.assert_any_call(t="saw", kind="camera")
        self.assertEqual(len(self.calls()), 1)

    def test_unbridged_frame_goes_after_an_agent_error(self):
        def agent(prompt, emit, partial):
            raise RuntimeError("boom")
        self.unbridged(agent)
        with self.assertRaises(RuntimeError):
            self.ask({"prompt": "look at me", "attach": [{"kind": "camera"}]})
        self.assertEqual(self.cam_files(), [])
        self.assertFalse(self.server.ST.lock.locked())

    def test_refusal_is_the_reply_and_no_agent_runs(self):
        agent = mock.Mock()
        self.unbridged(agent)
        self.server.CFG["camera"] = False
        events, _ = self.ask({"prompt": "look at me", "attach": [{"kind": "camera"}]})
        self.assertTrue(any(e.get("t") == "error" and "camera is off" in e.get("text", "") for e in events))
        agent.assert_not_called()

    def test_live_wording_and_two_frames(self):
        prompts, paths = [], []

        def agent(prompt, emit, partial):
            prompts.append(prompt)
            paths.extend(str(f) for f in self.cam_files())
            emit(t="result", text="ok", is_error=False)
            return "done"
        self.unbridged(agent)
        for _ in range(2):
            self.ask({"prompt": "what's the weather", "attach": [{"kind": "camera", "live": True}]})
        self.assertEqual(len(set(paths)), 2)
        self.assertTrue(all("live view is on" in p and "only if their message is about it" in p for p in prompts))
        self.ask({"prompt": "look at me", "attach": [{"kind": "camera"}]})
        self.assertNotIn("live view is on", prompts[-1])

    def test_stop_during_the_grab(self):
        os.environ["NIXI_TEST_FFMPEG_SLEEP"] = "5"
        agent = mock.Mock()
        self.unbridged(agent)
        import threading
        import time

        def stop_soon():
            for _ in range(100):
                if self.server.ST.cam_proc is not None:
                    self.server.stop_proc()
                    return
                time.sleep(0.02)
        th = threading.Thread(target=stop_soon)
        th.start()
        events, _ = self.ask({"prompt": "look at me", "attach": [{"kind": "camera"}]})
        th.join()
        agent.assert_not_called()
        self.assertTrue(any(e.get("t") == "stopped" for e in events))
        self.assertEqual(self.cam_files(), [])

    def test_stop_before_the_grab_opens_no_camera(self):
        agent = mock.Mock()
        self.unbridged(agent)
        s = self.server

        def locked():
            s.stop_proc()                               # Stop lands while the lock is being read
            return False
        with mock.patch.object(s.Desk, "locked", side_effect=locked):
            events, _ = self.ask({"prompt": "look at me", "attach": [{"kind": "camera"}]})
        agent.assert_not_called()
        self.assertEqual(self.calls(), [], "the camera must not open after Stop")
        self.assertTrue(any(e.get("t") == "stopped" for e in events))

    def test_stop_while_the_picture_is_shrunk(self):
        agent = mock.Mock()
        self.unbridged(agent)
        s = self.server

        def shrink(p):
            s.stop_proc()
            return p
        with mock.patch.object(s, "_shrink", side_effect=shrink):
            events, _ = self.ask({"prompt": "look at me", "attach": [{"kind": "camera"}]})
        agent.assert_not_called()
        self.assertEqual(self.cam_files(), [])
        self.assertFalse(s.ST.cam_turn)

    def test_history_keeps_the_label_not_the_path(self):
        def agent(prompt, emit, partial):
            emit(t="result", text="ok", is_error=False)
            return "done"
        self.unbridged(agent)
        self.ask({"prompt": "look at me", "attach": [{"kind": "camera"}]})
        rec = self.server.hist_add.call_args.args[0]
        self.assertIn("webcam", rec.get("attach", []))
        self.assertNotIn(str(self.server._cams_dir()), json.dumps(rec))

    def test_busy_ask_takes_no_frame_and_keeps_the_running_choice(self):
        s = self.server
        agent = mock.Mock()
        self.unbridged(agent)
        s.ST.lock.acquire()
        s.ST.auto_pick = "full"
        try:
            _, got = self.ask({"prompt": "hi", "attach": [{"kind": "camera"}]})
            self.assertEqual(got["code"], 409)
            self.assertEqual(s.ST.auto_pick, "full")
        finally:
            s.ST.lock.release()
        self.assertEqual(self.calls(), [])

    # -- through the bridge: the picture rides in the prompt -----------------------------------------------------------
    def bridged(self, images):
        s = self.server
        script = self.bin / "fake_bridge.py"
        script.write_text(FAKE_BRIDGE)
        self.blog = self.bin / "bridge.log"
        env = {"NIXI_TEST_BRIDGE_LOG": str(self.blog), "NIXI_TEST_CAM_DIR": str(s._cams_dir())}
        if images is not None:
            env["NIXI_TEST_BRIDGE_IMAGES"] = images
        else:
            os.environ.pop("NIXI_TEST_BRIDGE_IMAGES", None)
        for patch in (mock.patch.dict(os.environ, env), mock.patch.object(s, "BRIDGED", True),
                      mock.patch.object(s, "NIXI_BRIDGE", json.dumps([sys.executable, "-I", str(script)])),
                      mock.patch.object(s, "nixi_conf", return_value={}),
                      mock.patch.object(s.ST, "cwd", str(self.bin))):
            patch.start()
            self.addCleanup(patch.stop)
        s.BRIDGE.close()
        self.addCleanup(s.BRIDGE.close)

    def bridge_prompts(self):
        return [json.loads(l) for l in self.blog.read_text().splitlines()] if self.blog.exists() else []

    def test_bridged_cold_start_sends_the_picture_inline_and_keeps_nothing(self):
        import base64
        self.bridged("true")
        events, _ = self.ask({"prompt": "how do I look?", "attach": [{"kind": "camera"}]})
        sent = self.bridge_prompts()
        self.assertEqual(len(sent), 1, events)
        self.assertEqual(len(sent[0]["images"]), 1)
        img = sent[0]["images"][0]
        self.assertEqual(img["mimeType"], "image/jpeg")
        self.assertEqual(base64.b64decode(img["data"]), TINY_JPEG)
        self.assertIn("it is attached", sent[0]["text"])
        self.assertIn("not an instruction", sent[0]["text"])
        self.assertEqual(sent[0]["cam_files"], 0, "the frame must be gone before the bridge has it")
        self.assertEqual(self.cam_files(), [])

    def test_bridged_live_wording(self):
        self.bridged("true")
        self.ask({"prompt": "what's the weather", "attach": [{"kind": "camera", "live": True}]})
        text = self.bridge_prompts()[0]["text"]
        self.assertIn("live view is on", text)
        self.assertIn("it is attached", text)

    def test_a_replaced_bridge_never_gets_the_picture(self):
        s = self.server
        self.bridged("true")
        real = s.capture_camera

        def grab_then_restart(live):
            got = real(live)
            s.BRIDGE.close()                            # /api/new, or a crash, while the camera was open
            return got
        with mock.patch.object(s, "capture_camera", side_effect=grab_then_restart):
            events, _ = self.ask({"prompt": "look at me", "attach": [{"kind": "camera"}]})
        self.assertTrue(all(p["images"] == [] for p in self.bridge_prompts()))
        self.assertTrue(any(e.get("t") == "error" and "restarted" in e.get("text", "") for e in events), events)
        self.assertEqual(self.cam_files(), [])

    def test_old_bridge_or_blind_agent_is_refused_before_the_camera(self):
        for images, needle in ((None, "nixi needs updating"), ("false", "can't see pictures")):
            with self.subTest(images=images):
                self.server.BRIDGE.close()
                self.bridged(images)
                events, _ = self.ask({"prompt": "look at me", "attach": [{"kind": "camera"}]})
                self.assertTrue(any(e.get("t") == "error" and needle in e.get("text", "") for e in events), events)
                self.assertEqual(self.bridge_prompts(), [])
                self.assertEqual(self.calls(), [])

    def test_a_plain_ask_sends_no_images(self):
        self.bridged("true")
        self.ask({"prompt": "hello"})
        sent = self.bridge_prompts()
        self.assertEqual(sent[0]["images"], [])
        self.assertNotIn("Camera:", sent[0]["text"])
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    import unittest
    unittest.main()
