"""#261: notes for one app join a turn only when that app is focused, or the user's own words name it."""
import contextlib
import io
import json
import os
import unittest
from unittest import mock

from test_speakable import _ServerEnv

HEAD = "Notes the user saved for GIMP (only for that app):"
NOTE = "I export with Ctrl+Shift+E"
TITLE = "secret-window-title-xyzzy"


def win(cls, n, title=TITLE, **more):
    return {"class": cls, "initialClass": cls, "focusHistoryID": n, "mapped": True, "title": title, **more}


class AppNotesTest(_ServerEnv):
    def setUp(self):
        s = self.server
        s.MEM_PATH.unlink(missing_ok=True)
        self.addCleanup(lambda: s.MEM_PATH.unlink(missing_ok=True))
        self.windows = [win("Gimp", 0)]
        which = s.shutil.which
        entries = {"gimp": {"id": "gimp", "wmclass": "gimp"}}
        self.enterContext(mock.patch.dict(os.environ, {"HYPRLAND_INSTANCE_SIGNATURE": "test"}))
        self.enterContext(mock.patch.object(s.shutil, "which",
                                            side_effect=lambda n, *a, **kw: "/x/hyprctl" if n == "hyprctl" else which(n, *a, **kw)))
        self.run_mock = self.enterContext(mock.patch.object(s, "_run", side_effect=lambda cmd, **kw: mock.Mock(
            returncode=0, stdout=json.dumps(self.windows).encode())))
        self.enterContext(mock.patch.object(s.Icons, "desktop_for", side_effect=lambda a, b: entries.get(a.lower())))

    def save(self, text=NOTE, app="gimp", label="GIMP"):
        return self.server.mem_add(text, app, label)

    def test_focused_match(self):
        self.save()
        self.assertEqual(self.server.app_notes("how do I export?"), f"{HEAD}\n- {NOTE}")

    def test_nixi_and_unmapped_windows_are_skipped(self):
        self.save()
        self.windows = [win("Nixi", 0), win("foot", 1, mapped=False), win("Gimp", 2), win("foot", -1)]
        self.assertIn(NOTE, self.server.app_notes(""))

    def test_another_app_gets_nothing(self):
        self.save()
        self.windows = [win("foot", 0), win("Gimp", 1)]
        self.assertEqual(self.server.app_notes("how do I export?"), "")

    def test_focused_whatsapp_web_app_gives_nothing(self):
        cls = "chrome-web.whatsapp.com__-Default"
        self.save("x", cls.lower(), "web")
        self.windows = [win(cls, 0), win("Gimp", 1)]
        self.save()
        self.assertEqual(self.server.app_notes(""), "")

    def test_focused_native_whatsapp_client_gives_nothing(self):
        cls = "com.github.eneshecan.WhatsAppForLinux"   # the word runs on: \bwhatsapp\b would miss it
        self.save("x", cls.lower(), "WhatsAppForLinux")
        self.windows = [win(cls, 0), win("Gimp", 1)]
        self.assertEqual(self.server.app_notes(""), "")

    def test_named_in_own_words(self):
        self.save()
        self.windows = [win("foot", 0)]
        self.assertIn(NOTE, self.server.app_notes("In gimp, how do I export?"))
        self.assertEqual(self.server.app_notes("the gimpy one"), "")

    def test_newest_ten(self):
        for i in range(12):
            self.save(f"fact {i}")
        lines = self.server.app_notes("").splitlines()[1:]
        self.assertEqual(lines, [f"- fact {i}" for i in range(11, 1, -1)])

    def test_no_notes_no_hyprctl(self):
        self.server.mem_add("a global fact")
        self.assertEqual(self.server.app_notes("GIMP"), "")
        self.run_mock.assert_not_called()

    def test_memory_prompt_omits_app_notes(self):
        self.save()
        self.server.mem_add("a global fact")
        text = self.server.memory_prompt(False)
        self.assertIn("a global fact", text)
        self.assertNotIn(NOTE, text)

    def ask(self, body, bridged=False):
        s = self.server
        seen, out = {}, io.StringIO()

        def run(prompt, emit, partial):
            seen["prompt"] = prompt
            return "done"

        h = s.Handler.__new__(s.Handler)
        h.path, h.headers, h.wfile = "/api/ask", {"Host": "localhost", "X-Nixi-Token": s.TOKEN}, io.BytesIO()
        with mock.patch.object(s, "BRIDGED", bridged), mock.patch.object(s, "stages_on", return_value=False), \
             mock.patch.object(s, "presence_line", return_value=""), mock.patch.object(s, "pick_auto", return_value=None), \
             mock.patch.object(s, "follow_prompt", side_effect=lambda said: "FOLLOW:" + said), \
             mock.patch.object(s, "hist_add") as hist, mock.patch.object(s.recall, "add"), mock.patch.object(s, "auto_compact"), \
             mock.patch.object(s, "run_claude", side_effect=run), mock.patch.object(s, "run_bridge", side_effect=lambda prompt, emit, partial, *a, **kw: run(prompt, emit, partial)), \
             mock.patch.object(h, "_body", return_value=json.dumps(body).encode()), mock.patch.object(h, "_json"), \
             mock.patch.object(h, "send_response"), mock.patch.object(h, "send_header"), mock.patch.object(h, "end_headers"), \
             contextlib.redirect_stderr(out), contextlib.redirect_stdout(out):
            h.ask()
        self.log = out.getvalue() + str(hist.call_args_list)
        return seen.get("prompt", "")

    def test_ask_adds_the_note_in_both_modes(self):
        self.save()
        for bridged in (False, True):
            with self.subTest(bridged=bridged):
                prompt = self.ask({"prompt": "how do I export?", "you": "how do I export?"}, bridged)
                self.assertTrue(prompt.endswith(f"{HEAD}\n- {NOTE}"), prompt)

    def test_attachment_text_and_summary_output_never_trigger(self):
        self.save()
        self.windows = [win("foot", 0)]
        for bridged in (False, True):
            with self.subTest(bridged=bridged):
                prompt = self.ask({"prompt": "Summarise: GIMP crashed twice", "you": "what happened?"}, bridged)
                self.assertNotIn(NOTE, prompt)
                with mock.patch.object(self.server, "attach_prompt", return_value="GIMP menu text"), \
                     mock.patch.object(self.server, "consent_ask", return_value=None), \
                     mock.patch.object(self.server, "consent_still", return_value=True):
                    prompt = self.ask({"prompt": "what is this?", "you": "what is this?",
                                       "attach": [{"kind": "clipboard"}]}, bridged)
                self.assertIn("GIMP menu text", prompt)
                self.assertNotIn(NOTE, prompt)

    def test_stage_run_and_follow_up_get_none(self):
        self.save()
        prompt = self.ask({"prompt": "and in GIMP?", "you": "and in GIMP?", "follow": True})
        self.assertTrue(prompt.startswith("FOLLOW:"))
        self.assertNotIn(NOTE, prompt)
        s = self.server
        with mock.patch.object(s, "stages_on", return_value=True), \
             mock.patch.object(s.STAGES, "get", return_value=("command", {"cmd": "gimp --version"})), \
             mock.patch.object(s, "BRIDGED", True):
            h_body = {"prompt": "run", "you": "GIMP", "stage": "t", "act": "run"}
            seen = {}
            h = s.Handler.__new__(s.Handler)
            h.path, h.headers, h.wfile = "/api/ask", {"Host": "localhost", "X-Nixi-Token": s.TOKEN}, io.BytesIO()
            with mock.patch.object(h, "_body", return_value=json.dumps(h_body).encode()), mock.patch.object(h, "_json"), \
                 mock.patch.object(h, "send_response"), mock.patch.object(h, "send_header"), \
                 mock.patch.object(h, "end_headers"), mock.patch.object(s, "hist_add"), mock.patch.object(s.recall, "add"), \
                 mock.patch.object(s, "auto_compact"), \
                 mock.patch.object(s, "run_bridge", side_effect=lambda prompt, *a, **kw: seen.update(prompt=prompt) or "done"):
                h.ask()
        self.assertIn("gimp --version", seen["prompt"])
        self.assertNotIn(NOTE, seen["prompt"])

    def test_title_never_leaves(self):
        out = io.StringIO()
        with contextlib.redirect_stderr(out), contextlib.redirect_stdout(out):
            scope = self.server.app_scope("remember x", "this app")
            scope = self.server.app_scope(NOTE, "this app")
            self.server.mem_add(scope["text"], scope["app"], scope["label"])
        prompt = self.ask({"prompt": "export?", "you": "export?"})
        self.assertIn(NOTE, prompt)
        for text in (prompt, self.server.MEM_PATH.read_text(), out.getvalue(), self.log):
            self.assertNotIn(TITLE, text)


if __name__ == "__main__":
    unittest.main()
