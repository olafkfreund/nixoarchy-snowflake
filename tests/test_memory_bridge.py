import json
import time
import unittest
from unittest import mock

from test_speakable import _ServerEnv


# made-up values only (#279)
SECRET = (
    "my door PIN is 4821", "my PIN is four eight two one", "the PIN for my bank card is 4821", "my password is hunter2",
    "the wifi password is correct horse battery", "password: hunter2", "my wifi password hunter2",
    "the password for the router is admin", "my passcode is 112233", "the alarm code is 9911", "hunter2 is my password",
    "4821 is my card PIN", "4821 is the PIN for the garage", "my Visa is 4111 1111 1111 1111",
    "card 4111-1111-1111-1111 expires in May", "amex 378282246310005", "my key is sk-abcdefghijklmnop1234", "token=abc123",
    "https://user:pw@example.com/x", "https://example.com/a?token=abc", "ghp_abcdefghijklmnopqrstuvwxyz0123",
    "the CVV is 123", "my key is aB3aB3aB3aB3aB3aB3aB3aB3aB3aB3aB3aB3aB3aB3aB3", "AKIAIOSFODNN7EXAMPLE",
    "my passphrase was open sesame", "my card is 4111 1111 1111 1111 05/30", "4111 1111 1111 1111 05 30 123",
    "my password is not-a-real-one", "my PIN was changed to 4821", "my PIN's 4821", "my password's hunter2",
    "my password is: hunter2", "my PIN = 4821", "the code for the front door is 4821", "the code to my safe is 4821",
    "use 4821 as my PIN", "my pin code is 48 21", "my pin-code: 4821", "the passwords are hunter2 and hunter3",
    "my password is now hunter2", "my password was reset to hunter2", "my PIN 4821 project /tmp",
    "my login is bob and my password is hunter2", "my PIN number is 4821", "The alarm code's 9911", "my CVC is 123",
    "my Mastercard is 5555-5555-5555-4444", "4821 is my PIN?", "hunter2 is my password?", "my PIN four eight two one",
    "my PIN: four eight two one", "my JCB is 3530 0000 0000 0000 003",
    "my key is aB3/xY9+aB3/xY9+aB3/xY9+aB3/xY9+aB3/xY9+aB3/xY9+", "my key is wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
    "my key is AB/cD4cD4cD4cD4cD4cD4cD4cD4cD4cD4cD4cD4cD4cD4",
)
ORDINARY = (
    "my password manager is Bitwarden", "the PIN pad is next to the door", "Bitwarden is my password manager",
    "my password is in Bitwarden", "my password is stored in 1Password", "I pin tabs in Firefox",
    "pin the terminal on workspace 2", "my sister's birthday is 12 May 1984", "my phone number is +47 912 34 567",
    "the meeting is at 10:30 on 2026-12-30",
    "my notes are in ~/Documents/work/customers/northern-region/2026/meeting-notes",
    "the board is at https://example.com/projects/platform-engineering/boards/quarterly-planning-2026",
    "the repo is github.com/example-organisation/platform-engineering-handbook-and-notes",
    "the fix is commit 0123456789abcdef0123456789abcdef01234567", "I use tabs not spaces", "my blog is in ~/code/blog",
    "the order number is 1234567890123", "the ISBN is 9780306406157", "IMEI 490154203237518", "door code changes in May",
    "the zip code is 0150", "the area code is 212", "my badge is at the front desk", "the code is blue horse",
    "I like passing the time with chess", "tokens are cheaper at night", "the password is due in May",
    "my password is out of date", "my password is locked",
    "my notes are in ./examples/long-demonstration-folder-with-a-descriptive-filename",
    "my password is not in the vault yet", "I pin 3 tabs in Firefox", "the pin is bent", "my lapel pin is from Oslo",
    "my passwords are in Bitwarden", "my password was changed in May", "the password's in Bitwarden",
    "the alarm code is on the fridge", "my PIN is stored in 1Password", "I like the colour code for the charts",
    "my order is 4111 2222 3333 4445", "my bank account ends in 4821", "the bowling pin is by the door",
    "my standup is at 9 and lunch is at 12", "use tabs as my default indentation", "Anna's flight is SK 4821 on 12 May",
    "the code review is due on Friday", "my file is src/components/navigation/sidebar-with-collapsible-sections",
    "the notes are in \"~/Documents/customers/northern-region/2026/meeting-notes\"",
    "see Documents/customers/northern-region/2026/meeting-notes", "I have a pin one two metres long",
)


class MemoryBridgeTest(_ServerEnv):
    fact = "I use Thunderbird"
    ack = {"type": "ack", "of": "remember", "ok": True}

    def setUp(self):
        s = self.server
        s.MEM_PATH.unlink(missing_ok=True)
        self.enterContext(mock.patch.object(s, "BRIDGED", True))
        self.bridge = self.enterContext(mock.patch.object(s, "BRIDGE"))
        self.reply = None                    # what Bridge.ask_ack returns: the ack, a fatal dict or None (#253)
        self.start_error = None
        self.proc = mock.Mock()

        def start():
            self.assertTrue(s.ST.lock.locked())
            if self.start_error:
                raise self.start_error
            return self.proc

        def ask_ack(p, of, msg):
            self.assertTrue(s.ST.lock.locked())
            return self.reply

        self.bridge.start.side_effect = start
        self.bridge.ask_ack.side_effect = ask_ack

    def post(self, op="add", text=fact, door="/api/memory", **more):
        s = self.server
        h = s.Handler.__new__(s.Handler)
        h.path, h.headers = door, {"Host": "127.0.0.1", "X-Nixi-Token": s.TOKEN}
        h._body = lambda: json.dumps({"op": op, "text": text, **more}).encode()
        h._json = mock.Mock()
        h.do_POST()
        return h._json

    def assert_lock_free(self):
        self.assertTrue(self.server.ST.lock.acquire(timeout=0))
        self.server.ST.lock.release()

    def assert_bridge_kept(self):
        """An answered save leaves the bridge running: closing it ends his chat."""
        self.bridge.close.assert_not_called()

    def test_ack(self):
        self.reply = self.ack
        self.post(text=" I use  Thunderbird ").assert_called_once_with({"added": True})
        self.bridge.ask_ack.assert_called_once_with(self.proc, "remember", {"type": "remember", "text": self.fact})
        self.assertFalse(self.server.MEM_PATH.exists())
        self.assert_lock_free()
        self.assert_bridge_kept()

    def test_failed_ack(self):
        reason = "LEARNED.md is a link, so nothing was saved"
        for message in (reason, ""):
            with self.subTest(message=message):
                self.reply = dict(self.ack, ok=False, message=message)
                self.post().assert_called_once_with({"added": False, "error": message or "Couldn't save that."})
                self.assert_lock_free()
                self.assert_bridge_kept()

    def test_stopped(self):
        for reply in ({"type": "fatal"}, None):
            with self.subTest(reply=reply):
                self.reply = reply
                self.post().assert_called_once_with({"added": False, "error": "The nixi bridge stopped before it saved that."})
                self.bridge.close.assert_called_once_with(only=self.proc)
                self.bridge.close.reset_mock()
                self.assert_lock_free()

    def test_start_error(self):
        self.start_error = OSError("broken")
        self.post().assert_called_once_with({"added": False, "error": "Couldn't start the nixi bridge: broken"})
        self.assert_lock_free()

    def test_invalid_text(self):
        for text in ("", "   ", "that", "This.", "it!"):
            with self.subTest(text=text):
                self.post(text=text).assert_called_once_with({"added": False, "error": "What should I remember?"}, 400)
                self.bridge.ask_ack.assert_not_called()
                self.assert_lock_free()

    def test_whatsapp_contact(self):
        self.post(text="Remember my WhatsApp chat with Anna").assert_called_once_with(
            {"added": False, "error": "I don't keep notes about your WhatsApp contacts."}, 400)
        self.bridge.ask_ack.assert_not_called()
        self.assert_lock_free()

    refusal = {"added": False, "error": "I don't keep passwords, keys or card numbers. A password manager is the place for those."}

    def test_secrets_are_refused(self):
        self.apps()
        self.reply = self.ack
        for text in SECRET:
            for bridged in (True, False):
                for more in ({}, {"app": "GIMP"}):
                    with self.subTest(text=text, bridged=bridged, more=more), mock.patch.object(self.server, "BRIDGED", bridged):
                        self.server.MEM_PATH.unlink(missing_ok=True)
                        self.bridge.reset_mock()
                        self.post(text=text, **more).assert_called_once_with(self.refusal, 400)
                        self.assertEqual(self.server.mem_load(), [])
                        self.bridge.start.assert_not_called()
                        self.bridge.ask_ack.assert_not_called()
                        self.assert_lock_free()

    def test_secret_app_name_is_refused_before_the_lookup(self):
        with mock.patch.object(self.server, "app_scope") as scope:
            for app, text in (("my PIN is 4821", "to call mum"), ("4821 is my PIN", "to call mum"), ("my PIN", "4821")):
                with self.subTest(app=app):
                    self.post(text=text, app=app).assert_called_once_with(self.refusal, 400)
        scope.assert_not_called()

    def test_secret_project_name_is_refused(self):
        s = self.server
        with mock.patch.object(s, "BRIDGED", False), mock.patch.object(s.quick, "add_project", return_value=("blog", "/tmp")) as add, \
                mock.patch.object(s.quick, "projects", return_value={"blog": "/tmp"}):
            for name, path in (("my PIN 4821", "/tmp"), ("4821 is my PIN", "/tmp"), ("my blog", "/tmp/my PIN is 4821")):
                with self.subTest(name=name, path=path):
                    self.post(door="/api/projects", name=name, path=path).assert_called_once_with(self.refusal, 400)
            add.assert_not_called()
            self.post(door="/api/projects", name="my blog", path="/tmp").assert_called_once_with({"projects": {"blog": "/tmp"}})
            add.assert_called_once_with("my blog", "/tmp")

    def test_ordinary_notes_are_kept(self):
        self.apps()
        self.reply = self.ack
        for text in ORDINARY:
            with self.subTest(text=text):
                self.server.MEM_PATH.unlink(missing_ok=True)
                self.bridge.reset_mock()
                self.post(text=text).assert_called_once_with({"added": True})
                self.bridge.ask_ack.assert_called_once_with(self.proc, "remember", {"type": "remember", "text": text})
                with mock.patch.object(self.server, "BRIDGED", False):
                    self.post(text=text)
                self.assertEqual(self.items(), [(text, None, None)])

    def test_long_notes_are_quick(self):
        began = time.perf_counter()
        for text in ("1" * 4000, "a/" * 2000, "1 " * 2000, "password for " + "a " * 2000, "ab" * 2000 + "/!", "a1/" * 1300 + "!"):
            self.server.secret_note(text)
        self.assertLess(time.perf_counter() - began, 1)

    def test_busy(self):
        with self.server.ST.lock:
            self.post().assert_called_once_with({"added": False, "error": "still working on the last one"}, 409)
            self.bridge.ask_ack.assert_not_called()
        self.assert_lock_free()

    def test_other_ops(self):
        self.post("clear").assert_called_once_with({"error": "off in nixi mode"}, 403)
        self.bridge.ask_ack.assert_not_called()
        self.assert_lock_free()

    def apps(self, *classes):
        """Installed: GIMP and VS Code (id `code`). Open windows: `classes`, the first one focused."""
        s = self.server
        entries = {"gimp": {"id": "gimp", "wmclass": "gimp"}, "code": {"id": "code", "wmclass": "code"}}
        self.enterContext(mock.patch.object(s.Icons, "desktop_for", side_effect=lambda a, b: entries.get(a.lower())))
        wins = [(n, c, c) for n, c in enumerate(classes)]
        self.enterContext(mock.patch.object(s, "_windows", return_value=wins))

    def items(self):
        return [(i["text"], i.get("app"), i.get("label")) for i in self.server.mem_load()]

    def assert_saved_app(self, reply, text, app, label):
        got = reply.call_args.args[0]
        self.assertEqual((got["added"]["text"], got["added"]["app"], got["added"]["label"]), (text, app, label))
        self.assertEqual(got["items"], [i for i in self.server.mem_load() if i.get("app")])
        self.bridge.ask_ack.assert_not_called()
        self.assert_lock_free()

    def test_app_add_skips_the_bridge(self):
        self.apps()
        for text, more, fact in (("I export with Ctrl+Shift+E", {"app": "GIMP"}, "I export with Ctrl+Shift+E"),
                                 ("in GIMP, I use layers", {}, "I use layers"),
                                 ("in the GIMP I crop first", {}, "I crop first")):
            with self.subTest(text=text):
                self.assert_saved_app(self.post(text=text, **more), fact, "gimp", "GIMP")

    def test_duplicate_app_note(self):
        self.apps()
        self.post(text="x y z", app="GIMP")
        self.post(text="x y z", app="GIMP").assert_called_once_with(
            {"added": False, "error": "I already had that one."})

    def test_this_app_is_the_focused_window(self):
        self.apps("Nixi", "org.gnome.Nautilus")
        self.assert_saved_app(self.post(text="I sort by date", app="this app"),
                              "I sort by date", "org.gnome.nautilus", "Nautilus")

    def test_an_open_window_resolves_a_name(self):
        self.apps("com.obsproject.Studio")
        self.assert_saved_app(self.post(text="I record in mkv", app="Studio"),
                              "I record in mkv", "com.obsproject.studio", "Studio")

    def test_common_word_app_name_is_named_in_the_reply(self):
        self.apps()
        self.assert_saved_app(self.post(text="for code I use 2 spaces"), "I use 2 spaces", "code", "code")

    def test_unresolved_text_form_stays_global(self):
        self.apps()
        self.reply = self.ack
        for text in ("in code reviews I prefer small diffs", "in the evening I read"):
            with self.subTest(text=text):
                self.post(text=text).assert_called_once_with({"added": True})
                self.bridge.ask_ack.assert_called_with(self.proc, "remember", {"type": "remember", "text": text})
        self.assertEqual(self.items(), [])

    def test_unresolved_explicit_app(self):
        self.apps()
        self.post(text="to call mum", app="five minutes").assert_called_once_with(
            {"added": False, "unresolved": True})
        self.bridge.ask_ack.assert_not_called()
        self.assertEqual(self.items(), [])

    def test_app_whatsapp_and_empty_refused(self):
        self.apps("chrome-web.whatsapp.com__-Default")
        wa = {"added": False, "error": "I don't keep notes about your WhatsApp contacts."}
        for text, more in (("x", {"app": "this app"}), ("for this app, x", {}), ("x", {"app": "WhatsApp"}),
                           ("in WhatsApp, remember x", {})):
            with self.subTest(text=text, more=more):
                self.post(text=text, **more).assert_called_once_with(wa, 400)
        self.post(text="that", app="GIMP").assert_called_once_with(
            {"added": False, "error": "What should I remember?"}, 400)
        self.bridge.ask_ack.assert_not_called()
        self.assertEqual(self.items(), [])

    def test_this_app_with_no_window(self):
        self.apps("Nixi")
        self.post(text="x", app="this app").assert_called_once_with(
            {"added": False, "error": "I can't tell which app you're using."}, 400)
        self.assertEqual(self.items(), [])

    def test_nixi_mode_lists_and_deletes_app_notes_only(self):
        s = self.server
        s.mem_add("a global fact")
        note = s.mem_add("I export", "gimp", "GIMP")
        glob = s.mem_load()[0]
        self.post("list").assert_called_once_with({"items": [note]})
        for more in ({"id": glob["id"]}, {"match": "fact"}, {"match": "export"}):
            with self.subTest(more=more):
                self.post("del", **more).assert_called_once_with({"removed": 0, "items": [note]})
        self.post("del", id=note["id"]).assert_called_once_with({"removed": 1, "items": []})
        self.assertEqual(s.mem_load(), [glob])
        self.assert_lock_free()

    def test_standalone(self):
        with mock.patch.object(self.server, "BRIDGED", False):
            reply = self.post().call_args.args[0]
        self.assertEqual(reply["added"]["text"], self.fact)
        self.assertEqual(reply["items"], [reply["added"]])
        self.assertTrue(self.server.MEM_PATH.exists())
        self.bridge.ask_ack.assert_not_called()
        self.assert_lock_free()

    def test_state_memory_count(self):
        s = self.server
        s.MEM_PATH.write_text(json.dumps([{"id": "1", "text": self.fact}]))
        with mock.patch.object(s.quick, "projects", return_value={}):
            self.assertEqual(s.state_info()["memory_count"], 0)
            with mock.patch.object(s, "BRIDGED", False):
                self.assertEqual(s.state_info()["memory_count"], 1)
            s.mem_add("I export", "gimp", "GIMP")
            self.assertEqual(s.state_info()["memory_count"], 1)          # (nixi mode counts app notes)


if __name__ == "__main__":
    unittest.main()
