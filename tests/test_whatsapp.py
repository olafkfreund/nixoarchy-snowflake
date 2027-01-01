"""WhatsApp server state and click boundaries, under a disposable HOME."""

import io
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import nixi_env

REAL_RUN = subprocess.run

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))


class FakeWA:
    def __init__(self, run):
        self.run = str(run)
        self.max_file = 1024
        self.boot = "boot-1"
        self.outcome = "sent"
        self.before_send = None
        self.calls = []
        self.news = []
        (run / "stage").mkdir(parents=True)
        (run / "dl").mkdir()

    def status(self):
        return {"state": "ready", "boot": self.boot}, self.boot

    def chats(self, q="", limit=20):
        rows = getattr(self, "chat_rows", [{"jid": "1@s.whatsapp.net", "name": "One"}])
        q = (q or "").lower()
        return [r for r in rows if not q or q in r.get("name", "").lower() or q in r.get("jid", "").lower()][:limit], self.boot

    def contacts(self, q=""):
        rows = getattr(self, "contact_rows", self.chats(q)[0])
        q = (q or "").lower()
        return [r for r in rows if not q or q in r.get("name", "").lower() or q in r.get("jid", "").lower()], self.boot

    def pair(self):
        return {"png": "data:image/png;base64,xx", "expires_at": 100}, self.boot

    def pair_cancel(self):
        return {"ok": True}, self.boot

    def thread(self, jid, limit=100, before=0):
        return [{"id": "m1", "text": "hello", "kind": "text"}], self.boot

    def new(self, after=0):
        return [row for row in self.news if row["seq"] > after], self.boot

    def latest(self):
        return {"seq": max((row["seq"] for row in self.news), default=0)}, self.boot

    def send(self, jid, text, boot):
        self.calls.append(("send", jid, text, boot))
        if self.before_send:
            self.before_send()
        if boot != self.boot or self.outcome == "not_sent":
            raise self.not_sent("stale", self.boot)
        if self.outcome == "unknown":
            raise self.unknown("lost", self.boot)
        return {"result": "sent"}, self.boot

    def send_file(self, jid, staged, caption, name, boot):
        self.calls.append(("file", jid, staged, name, boot))
        if self.before_send:
            self.before_send()
        if boot != self.boot or self.outcome == "not_sent":
            raise self.not_sent("stale", self.boot)
        if self.outcome == "unknown":
            raise self.unknown("lost", self.boot)
        (Path(self.run) / "stage" / staged).unlink()
        return {"result": "sent"}, self.boot

    def stage(self, stream, n):
        name = ("a" if not list((Path(self.run) / "stage").iterdir()) else "b") * 24
        with open(Path(self.run) / "stage" / name, "xb") as out:
            left = n
            while left:
                chunk = stream.read(min(left, 8))
                if not chunk:
                    raise ValueError("short upload")
                out.write(chunk)
                left -= len(chunk)
        return name

    def download(self, jid, id):
        self.downloads = getattr(self, "downloads", 0) + 1
        name = f"{self.downloads}-0123456789abcdef.bin"
        (Path(self.run) / "dl" / name).write_bytes(getattr(self, "payload", b"new"))
        if getattr(self, "on_download", None):
            self.on_download()
        return {"file": name, "name": "same.bin"}, self.boot

    def fetch(self, file, dest_dir=None, name=None, limit=None):
        from whatsapp import WhatsApp
        return WhatsApp(self.run).fetch(file, dest_dir=dest_dir or self.dest, name=name, limit=limit)

    def forget(self, boot):
        self.calls.append(("forget", boot))
        return {"ok": True}, self.boot


class WhatsAppServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old_env = os.environ.copy()
        live = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "nixi-companion" / "config.json"  # as server.py
        cls.home = Path(tempfile.mkdtemp(prefix="nixi-wa-test-"))
        for k, part in (("HOME", ""), ("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state")):
            path = cls.home / part
            path.mkdir(exist_ok=True)
            os.environ[k] = str(path)
        os.environ["XDG_RUNTIME_DIR"] = nixi_env.run_dir()
        import server
        cls.s = server
        nixi_env.check_floor_path(server.FLOOR.path)
        # another test file may have imported server first, so its CONF_PATH is that file's temp home: never the real one (#176)
        assert server.CONF_PATH.resolve() != live.resolve()
        cls.conf = mock.patch.object(server, "CONF_PATH", cls.home / ".config/nixi-companion/config.json")  # wa_forget saves config
        cls.conf.start()

    @classmethod
    def tearDownClass(cls):
        cls.conf.stop()
        os.environ.clear()
        os.environ.update(cls.old_env)
        shutil.rmtree(cls.home)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wa-case-", dir=self.home))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.fake = FakeWA(self.tmp / "run")
        self.fake.dest = self.tmp / "Downloads" / "WhatsApp"
        self.fake.not_sent = self.s.whatsapp.NotSent
        self.fake.unknown = self.s.whatsapp.Unknown
        self.patches = [mock.patch.object(self.s, "WA", self.fake),
                        mock.patch.object(self.s.Desk, "locked", return_value=False),
                        mock.patch.object(self.s.subprocess, "run"),
                        mock.patch.object(self.s, "WA_CONFIG", {"bridge": True, "unit": "nixi-whatsapp.service"})]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.s.CFG["whatsapp_on"] = True
        self.s.Ambient.locked = self.s.Ambient.meeting = self.s.Ambient.dnd = self.s.Ambient.phone_call = False
        self.s.STAGES.clear()
        self.s.wa_clear("boot-1")
        self.s.CFG["whatsapp_on"] = True

    def draft(self, file=False):
        self.assertTrue(self.s.wa_open()["ok"])
        token = self.s.STAGES.current()["rows"][0]["open"]
        self.assertTrue(self.s.wa_thread(token)["ok"])
        token = self.s.STAGES.current()["file" if file else "reply"]
        self.assertTrue(self.s.wa_draft(token, "wa_file" if file else "wa_draft")["ok"])
        return self.s.STAGES.current()["draft"]

    def test_text_rearm_unknown_and_stale_boot(self):
        d = self.draft()
        self.fake.outcome = "not_sent"
        self.assertEqual(self.s.wa_send(d, "hi", True)["result"], "not_sent")
        self.assertEqual(self.s.WA_DRAFT["id"], d)
        self.fake.outcome = "unknown"
        self.assertEqual(self.s.wa_send(d, "hi", True)["result"], "unknown")
        self.assertIsNone(self.s.WA_DRAFT)
        self.assertIn("May have been sent", self.s.STAGES.current()["error"])
        d = self.draft()
        self.fake.boot = "boot-2"
        self.assertEqual(self.s.wa_send(d, "hi", True)["result"], "not_sent")
        self.assertIsNone(self.s.WA_DRAFT)

    def test_file_stage_replace_expire_and_send(self):
        d = self.draft(file=True)
        self.assertTrue(self.s.wa_stage(d, io.BytesIO(b"abc"), 3, "a.txt")["ok"])
        staged = self.s.WA_FILE["staged"]
        self.assertTrue((Path(self.fake.run) / "stage" / staged).exists())
        self.assertTrue(self.s.wa_stage(d, io.BytesIO(b"four"), 4, "b.txt")["ok"])
        self.assertFalse((Path(self.fake.run) / "stage" / staged).exists())
        staged = self.s.WA_FILE["staged"]
        self.fake.outcome = "not_sent"
        self.assertEqual(self.s.wa_send(d, "", True, True)["result"], "not_sent")
        self.assertEqual(self.s.WA_DRAFT["id"], d)
        self.s.WA_DRAFT["made"] -= 601
        self.s.wa_sweep()
        self.assertFalse((Path(self.fake.run) / "stage" / staged).exists())
        d = self.draft(file=True)
        self.s.wa_stage(d, io.BytesIO(b"abc"), 3, "a.txt")
        self.s.wa_clear()
        self.assertFalse(list((Path(self.fake.run) / "stage").iterdir()))

    def test_file_unknown_and_lock_before_commit(self):
        d = self.draft(file=True)
        self.s.wa_stage(d, io.BytesIO(b"abc"), 3, "a.txt")
        self.fake.outcome = "unknown"
        self.assertEqual(self.s.wa_send(d, "", True, True)["result"], "unknown")
        self.assertIsNone(self.s.WA_DRAFT)
        self.assertFalse(list((Path(self.fake.run) / "stage").iterdir()))
        d = self.draft()
        before = len(self.fake.calls)
        with mock.patch.object(self.s.Desk, "locked", side_effect=[False, True]):
            self.assertFalse(self.s.wa_send(d, "hi", True)["ok"])
        self.assertEqual(len(self.fake.calls), before)

    def test_commit_and_generation(self):
        d = self.draft()
        self.s.wa_clear()
        self.assertFalse(self.s.wa_send(d, "hi", True)["ok"])
        self.assertFalse(self.fake.calls)
        self.s.CFG["whatsapp_on"] = True
        self.s.wa_clear("boot-1")
        d = self.draft()
        self.fake.before_send = lambda: self.s.wa_clear()
        self.assertTrue(self.s.wa_send(d, "hi", True)["ok"])
        self.assertEqual(self.fake.calls[-1][0], "send")

    def test_off_lock_and_restart_on_each_side_of_commit(self):
        for change in ("off", "lock", "restart"):
            for after_commit in (False, True):
                with self.subTest(change=change, after_commit=after_commit):
                    self.s.CFG["whatsapp_on"] = True
                    self.s.Ambient.locked = False
                    self.fake.boot = "boot-1"
                    self.s.wa_clear("boot-1")
                    d = self.draft()
                    before = len(self.fake.calls)

                    def move():
                        if change == "off":
                            self.s.CFG["whatsapp_on"] = False
                            self.s.wa_switch(False)
                        elif change == "lock":
                            self.s.Ambient.locked = True
                            self.s.wa_clear()
                        else:
                            self.fake.boot = "boot-2"
                            self.s.wa_boot("boot-2")

                    if after_commit:
                        self.fake.before_send = move
                        result = self.s.wa_send(d, "hello", True)
                        self.assertEqual(len(self.fake.calls), before + 1)
                        self.assertIn(result["result"], ("sent", "not_sent"))
                    else:
                        calls = 0

                        def locked():
                            nonlocal calls
                            calls += 1
                            if calls == 2:
                                move()
                            return False

                        with mock.patch.object(self.s.Desk, "locked", side_effect=locked):
                            self.assertFalse(self.s.wa_send(d, "hello", True)["ok"])
                        self.assertEqual(len(self.fake.calls), before)
                    self.fake.before_send = None

    def test_poll_cursor_quiet_and_off(self):
        self.fake.news = [{"seq": 1, "jid": "1@s.whatsapp.net", "is_group": False},
                          {"seq": 2, "jid": "g@g.us", "is_group": True, "mentions_me": False},
                          {"seq": 3, "jid": "g@g.us", "is_group": True, "mentions_me": True}]
        # a fresh cursor only catches up: the backlog never becomes cards
        self.assertEqual(self.s.wa_poll_once(0), 3)
        self.assertEqual(len(self.s.WA_PENDING), 0)
        self.fake.news = [{"seq": 4, "jid": "1@s.whatsapp.net", "is_group": False},
                          {"seq": 5, "jid": "g@g.us", "is_group": True, "mentions_me": False},
                          {"seq": 6, "jid": "g@g.us", "is_group": True, "mentions_me": True}]
        self.s.Ambient.dnd = True
        self.assertEqual(self.s.wa_poll_once(3), 6)
        self.assertEqual(len(self.s.WA_PENDING), 2)
        self.s.Ambient.dnd = False
        self.assertTrue(self.s.wa_show_pending())
        self.assertEqual(self.s.STAGES.current()["kind"], "wa_new")
        self.assertEqual(self.s.wa_poll_once(6), 6)
        self.assertEqual(len(self.s.WA_PENDING), 1)  # a visible wa_new is never replaced
        self.s.wa_switch(False)
        self.assertIsNone(self.s.STAGES.current())

    def test_boot_bootstrap_and_pre_send_error(self):
        self.s.wa_clear()
        generation = self.s.WA_GEN[0]
        self.assertTrue(self.s.wa_pair()["ok"])
        self.assertEqual(self.s.WA_GEN, (generation, "boot-1"))
        self.s.wa_clear()
        generation = self.s.WA_GEN[0]
        self.assertTrue(self.s.wa_search("Anna")["ok"])
        self.assertEqual(self.s.WA_GEN, (generation, "boot-1"))
        self.s.wa_clear()
        generation = self.s.WA_GEN[0]
        page = self.s.STAGES.put({"v": 1, "kind": "wa_chats", "rows": [{"jid": "1@s.whatsapp.net", "name": "Anna"}]})
        self.assertTrue(self.s.wa_thread(page["rows"][0]["open"])["ok"])
        self.assertEqual(self.s.WA_GEN, (generation, "boot-1"))
        self.s.wa_clear()
        generation = self.s.WA_GEN[0]
        self.assertTrue(self.s.wa_open()["ok"])
        self.assertEqual(self.s.WA_GEN, (generation, "boot-1"))
        d = self.draft()
        with mock.patch.object(self.fake, "send", side_effect=self.s.whatsapp.BridgeError("bad request", "boot-1")):
            self.assertEqual(self.s.wa_send(d, "hi", True)["result"], "not_sent")
        self.assertEqual(self.s.WA_DRAFT["id"], d)
        self.s.wa_boot("boot-2")
        self.assertEqual(self.s.WA_GEN[0], generation + 1)

    def test_poll_skips_more_than_one_page_and_filters_broadcast(self):
        self.fake.news = [{"seq": n, "jid": "1@s.whatsapp.net", "is_group": False} for n in range(1, 151)]
        with mock.patch.object(self.fake, "new", side_effect=AssertionError("backlog page read")):
            self.assertEqual(self.s.wa_poll_once(0), 150)
        self.assertFalse(self.s.WA_PENDING)
        self.fake.news.extend([
            {"seq": 151, "jid": "status@broadcast", "is_group": True, "mentions_me": True},
            {"seq": 152, "jid": "abc@newsletter", "is_group": True, "mentions_me": True},
            {"seq": 153, "jid": "1@s.whatsapp.net", "is_group": False, "sender_name": "Anna"},
        ])
        self.s.Ambient.dnd = True
        self.assertEqual(self.s.wa_poll_once(150), 153)
        self.assertEqual(list(self.s.WA_PENDING), [(self.s.WA_GEN, "1@s.whatsapp.net", "Anna")])

    def test_forget_failure_keeps_setting_and_unit(self):
        with mock.patch.object(self.fake, "forget", side_effect=self.s.whatsapp.BridgeError("refused", "boot-1")):
            self.assertEqual(self.s.wa_forget(), {"ok": False})
        self.assertTrue(self.s.CFG["whatsapp_on"])
        self.s.subprocess.run.assert_not_called()

    def test_nonexact_direct_reply_shows_pick_card(self):
        self.fake.chat_rows = [{"jid": "1@s.whatsapp.net", "name": "Annie"}]
        self.fake.contact_rows = self.fake.chat_rows
        self.s.wa_quick({"do": "reply", "name": "Anna", "text": "Hi"})
        self.assertEqual(self.s.STAGES.current()["kind"], "wa_chats")
        self.assertIsNone(self.s.WA_DRAFT)

    def test_broadcast_thread_cannot_open_draft(self):
        page = self.s.STAGES.put({"v": 1, "kind": "wa_chats", "rows": [{"jid": "status@broadcast", "name": "Status"}]})
        self.assertTrue(self.s.wa_thread(page["rows"][0]["open"])["ok"])
        self.assertTrue(self.s.STAGES.current()["is_group"])
        self.assertNotIn("reply", self.s.STAGES.current())

    def group_thread(self, open_thread=None):
        self.fake.chat_rows = [{"jid": "9@g.us", "name": "Family Example", "is_group": True}]
        page = self.s.STAGES.put({"v": 1, "kind": "wa_chats", "rows": [{"jid": "9@g.us", "name": "Family Example"}]})
        self.assertTrue((open_thread or self.s.wa_thread)(page["rows"][0]["open"])["ok"])
        return self.s.STAGES.current()

    def test_group_thread_mints_text_reply_only(self):
        cur = self.group_thread()
        self.assertTrue(cur["is_group"])
        self.assertIn("reply", cur)
        for action in ("file", "summary", "suggest"):
            self.assertNotIn(action, cur)

    def test_group_reply_is_text_only_and_goes_to_the_group(self):
        token = self.group_thread()["reply"]
        self.assertFalse(self.s.wa_draft(token, "wa_file")["ok"])          # while the token is still live
        self.assertIsNone(self.s.WA_DRAFT)
        self.assertTrue(self.s.wa_draft(token, "wa_draft")["ok"])
        cur = self.s.STAGES.current()
        self.assertEqual((cur["kind"], cur.get("group"), cur["name"]), ("wa_draft", True, "Family Example"))
        self.assertEqual(self.s.wa_send(cur["draft"], "hi all", True)["result"], "sent")
        self.assertEqual(self.fake.calls[-1][:3], ("send", "9@g.us", "hi all"))

    def test_group_draft_refused_without_a_name_or_after_a_change(self):
        token = self.group_thread()["reply"]
        self.fake.chat_rows = [{"jid": "9@g.us", "name": "", "is_group": True}]
        self.assertFalse(self.s.wa_draft(token, "wa_draft")["ok"])
        self.assertIsNone(self.s.WA_DRAFT)
        real = self.fake.chats
        def chats_then_switch(q="", limit=20):
            self.fake.chat_rows = [{"jid": "9@g.us", "name": "Family Example", "is_group": True}]
            res = real(q, limit)
            self.s.STAGES.put({"v": 1, "kind": "wa_chats", "rows": []})    # the user opened another card meanwhile
            return res
        with mock.patch.object(self.fake, "chats", side_effect=chats_then_switch):
            self.assertFalse(self.s.wa_draft(token, "wa_draft")["ok"])
        self.assertIsNone(self.s.WA_DRAFT)
        self.assertEqual(self.s.STAGES.current()["kind"], "wa_chats")

    def test_group_mention_draft_names_the_group_not_the_sender(self):
        self.fake.chat_rows = [{"jid": "9@g.us", "name": "Family Example", "is_group": True}]
        self.s.CFG["notify_details"] = False
        self.s.WA_PENDING.append((self.s.WA_GEN, "9@g.us", "Clara"))
        self.assertTrue(self.s.wa_show_pending())
        self.assertTrue(self.s.wa_thread(self.s.STAGES.current()["open"])["ok"])
        self.assertTrue(self.s.wa_draft(self.s.STAGES.current()["reply"], "wa_draft")["ok"])
        self.assertEqual(self.s.STAGES.current()["name"], "Family Example")

    def test_quick_reply_refuses_a_card_swapped_in_meanwhile(self):
        self.fake.chat_rows = [{"jid": "1@s.whatsapp.net", "name": "Anna", "is_group": False}]
        self.fake.contact_rows = self.fake.chat_rows
        real = self.s.wa_thread
        def swap(token):
            res = real(token)
            self.group_thread(real)         # a group thread comes up before the draft
            return res
        with mock.patch.object(self.s, "wa_thread", side_effect=swap):
            self.s.wa_quick({"do": "reply", "name": "Anna", "text": "Hi"})
        self.assertIsNone(self.s.WA_DRAFT)

    def test_memory_refuses_whatsapp_text(self):
        self.assertIsNone(self.s.mem_add("Remember my WhatsApp chat with Anna"))

    def test_stale_download_removes_bridge_file(self):
        page = self.s.STAGES.put({"v": 1, "kind": "wa_thread", "jid": "1@s.whatsapp.net",
                                  "messages": [{"id": "m1", "kind": "document"}]})
        token = page["messages"][0]["download"]
        original = self.fake.download
        def stale(*args):
            item = original(*args)
            self.s.wa_clear("boot-2")
            return item
        with mock.patch.object(self.fake, "download", side_effect=stale):
            self.assertFalse(self.s.wa_download(token)["ok"])
        self.assertEqual(list((Path(self.fake.run) / "dl").iterdir()), [])

    def test_pair_refresh_keeps_card_and_close_cancels(self):
        with mock.patch.object(self.fake, "pair_cancel", wraps=self.fake.pair_cancel) as cancel:
            result = self.s.wa_pair()
            self.assertTrue(result["ok"])
            self.assertEqual(result["png"], "data:image/png;base64,xx")
            card = self.s.STAGES.current()
            started = card["started"]
            card["refreshed"] -= 21
            self.s.wa_pair_tick()
            self.assertEqual(self.s.STAGES.current()["card"], card["card"])
            self.assertEqual(self.s.STAGES.current()["started"], started)
            self.s.stage_act(None, "close")
            cancel.assert_called()

    def test_each_quiet_rule_keeps_notification_queued(self):
        self.s.WA_PENDING.append((self.s.WA_GEN, "1@s.whatsapp.net", "One"))
        for field in ("meeting", "dnd", "phone_call"):
            setattr(self.s.Ambient, field, True)
            self.assertFalse(self.s.wa_show_pending(), field)
            setattr(self.s.Ambient, field, False)
        with mock.patch.object(self.s.Desk, "locked", return_value=True):
            self.assertFalse(self.s.wa_show_pending())
        with mock.patch.object(self.s.Call, "visible", return_value=True):
            self.assertFalse(self.s.wa_show_pending())
        self.draft()
        self.assertFalse(self.s.wa_show_pending())
        self.s.STAGES.close()
        self.assertTrue(self.s.wa_show_pending())

    def test_whatsapp_waits_for_fullscreen_to_end(self):
        s = self.s
        for proactive in (True, False):
            with self.subTest(proactive=proactive), mock.patch.dict(s.CFG, {"proactive": proactive}), \
                    mock.patch.object(s.Desk, "fullscreen", proactive), mock.patch.object(s.Desk, "ask") as ask:
                s.STAGES.clear()
                queued = (s.WA_GEN, "1@s.whatsapp.net", "One")
                s.WA_PENDING.append(queued)
                ask.return_value = {"fullscreen": 2}
                self.assertFalse(s.wa_show_pending())
                self.assertEqual(list(s.WA_PENDING), [queued])
                self.assertIsNone(s.STAGES.current())
                s.Desk.fullscreen = False
                ask.return_value = {"fullscreen": 0}
                self.assertTrue(s.wa_show_pending())
                self.assertEqual(s.STAGES.current()["kind"], "wa_new")
                self.assertFalse(s.WA_PENDING)
                s.STAGES.clear()
                self.assertFalse(s.wa_show_pending())

    def test_lock_discards_whatsapp_queued_during_fullscreen(self):
        s = self.s
        with mock.patch.dict(s.CFG, {"proactive": False}), mock.patch.object(s.Desk, "ask") as ask:
            ask.return_value = {"fullscreen": 2}
            s.Ambient.sense(mono=1000)
            with self.subTest(check="fullscreen entry"):
                self.assertTrue(s.Ambient.fullscreen)
            s.WA_PENDING.append((s.WA_GEN, "1@s.whatsapp.net", "One"))
            s.Desk.locked.return_value = True
            s.Ambient.sense(mono=1001)
            self.assertTrue(s.Ambient.locked)
            self.assertFalse(s.WA_PENDING)
            ask.return_value = {"fullscreen": 0}
            s.Desk.locked.return_value = False
            s.Ambient.sense(mono=1002)
            self.assertFalse(s.Ambient.locked)
            self.assertFalse(s.wa_show_pending())
            self.assertIsNone(s.STAGES.current())

    def test_off_removes_staged_file_and_calls_systemctl(self):
        d = self.draft(file=True)
        self.s.wa_stage(d, io.BytesIO(b"abc"), 3, "a.txt")
        path = Path(self.fake.run) / "stage" / self.s.WA_FILE["staged"]
        self.assertTrue(path.exists())
        self.assertTrue(self.s.wa_switch(False))
        self.assertIsNone(self.s.STAGES.current())
        self.assertFalse(path.exists())
        self.s.subprocess.run.assert_called_with(
            ["systemctl", "--user", "stop", "nixi-whatsapp.service"], check=False,
            stdout=self.s.subprocess.DEVNULL, stderr=self.s.subprocess.DEVNULL)

    def test_unlink_forgets_then_turns_off(self):
        self.draft()
        self.assertTrue(self.s.wa_forget()["ok"])
        self.assertIn(("forget", "boot-1"), self.fake.calls)
        self.assertFalse(self.s.CFG["whatsapp_on"])
        self.assertIsNone(self.s.STAGES.current())

    def test_download_never_overwrites(self):
        d = self.draft()
        self.s.STAGES.put({"v": 1, "kind": "wa_thread", "card": "thread", "jid": "1@s.whatsapp.net",
                           "messages": [{"id": "m1", "kind": "document", "file_name": "same.bin"}]})
        token = self.s.STAGES.current()["messages"][0]["download"]
        self.fake.dest.mkdir(parents=True)
        (self.fake.dest / "same.bin").write_bytes(b"old")
        self.assertTrue(self.s.wa_download(token)["ok"])
        self.assertEqual((self.fake.dest / "same.bin").read_bytes(), b"old")
        self.assertEqual((self.fake.dest / "same-1.bin").read_bytes(), b"new")

    def test_voice_note_card_has_download_without_filename(self):
        page = self.s.STAGES.put({"v": 1, "kind": "wa_thread", "card": "voice", "jid": "1@s.whatsapp.net",
                                  "messages": [{"id": "voice", "kind": "audio", "file_name": ""}]})
        self.assertEqual(page["messages"][0]["kind"], "voice message")
        self.assertIn("download", page["messages"][0])

    LONG = ([sys.executable, "-c", "import time; time.sleep(30)"], [sys.executable, "-c", "import sys; sys.stdin.buffer.read()"])
    SHORT = ([sys.executable, "-c", "pass"], LONG[1])

    def voice(self, cmds=None, jid="1@s.whatsapp.net"):
        """A visible direct thread with one voice note; nothing ever reaches a sound device."""
        p = mock.patch.object(self.s.WaVoice, "cmds", return_value=cmds or self.LONG)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.s.WaVoice.stop, wait=True)
        page = self.s.STAGES.put({"v": 1, "kind": "wa_thread", "card": "voice", "jid": jid,
                                  "messages": [{"id": "v", "kind": "audio"}]})
        self.s.STAGES.set_visible(True)
        return page["messages"][0]["play"]

    def left(self):
        run = Path(self.fake.run)
        return [p.name for d in ("dl", "play") if (run / d).exists() for p in (run / d).iterdir()]

    def test_play_uses_run_folder_and_removes_the_note(self):
        token = self.voice(self.SHORT)
        self.assertTrue(self.s.wa_play(token)["ok"])
        self.s.WaVoice.worker.join(5)
        self.assertFalse(self.s.WaVoice.playing())
        self.assertEqual(self.left(), [])
        self.assertFalse(self.fake.dest.exists())          # never ~/Downloads

    def test_play_refused_when_it_must_not_play(self):
        cases = {
            "locked": lambda: mock.patch.object(self.s.Desk, "locked", return_value=True),
            "meeting": lambda: mock.patch.object(self.s.Ambient, "meeting", True),
            "meeting mode": lambda: mock.patch.object(self.s, "phone_meeting_now", return_value=True),
            "call": lambda: mock.patch.object(self.s.Ambient, "phone_call", True),
            "flux call": lambda: mock.patch.object(type(self.s.Phone), "call_active", new_callable=mock.PropertyMock, return_value=True),
            "hfp call": lambda: mock.patch.object(self.s.Hfp, "any_call", return_value=True),
            "handset": lambda: mock.patch.object(self.s.Call, "visible", return_value=True),
            "whatsapp off": lambda: mock.patch.dict(self.s.CFG, {"whatsapp_on": False}),
        }
        for name, patch in cases.items():
            token = self.voice()
            with patch():
                self.assertFalse(self.s.wa_play(token)["ok"], name)
            self.assertFalse(self.s.WaVoice.playing(), name)
            self.assertEqual(self.left(), [], name)
        token = self.voice()
        with self.s.Listen.lock:
            self.assertFalse(self.s.wa_play(token)["ok"])
        token = self.voice()
        self.s.STAGES.set_visible(False)
        self.assertFalse(self.s.wa_play(token)["ok"])
        token = self.voice()
        self.s.STAGES.close()
        self.assertFalse(self.s.wa_play(token)["ok"])
        token = self.voice()
        self.s.wa_clear("boot-1")
        self.assertFalse(self.s.wa_play(token)["ok"])
        self.assertFalse(self.s.wa_play(self.voice(jid="1@g.us"))["ok"])
        with mock.patch.object(self.s, "WA_PLAY_MAX", 2):
            self.assertFalse(self.s.wa_play(self.voice())["ok"])
        self.assertFalse(self.s.WaVoice.playing())
        self.assertEqual(self.left(), [])

    def test_lock_during_playback_stops_it(self):
        self.assertTrue(self.s.wa_play(self.voice())["ok"])
        self.assertTrue(self.s.WaVoice.playing())
        self.s.Ambient.locked = True
        self.s.WaVoice.worker.join(5)
        self.assertFalse(self.s.WaVoice.playing())
        self.assertEqual(self.left(), [])

    def test_newer_request_or_stop_wins_over_a_slow_download(self):
        for newer in (self.s.WaVoice.take, self.s.WaVoice.stop):
            token = self.voice()
            self.fake.on_download = newer
            self.assertFalse(self.s.wa_play(token)["ok"])
            self.assertFalse(self.s.WaVoice.playing())
            self.assertEqual(self.left(), [])
        self.fake.on_download = None
        self.assertTrue(self.s.wa_play(self.voice())["ok"])

    def test_note_never_reaches_the_wake_listener(self):
        before = time.monotonic()
        self.assertTrue(self.s.wa_play(self.voice())["ok"])
        self.assertFalse(self.s.Wake.should_run())
        self.assertTrue(self.s.WaVoice.overlaps(before))
        with mock.patch.object(self.s, "speech_seconds") as speech:
            self.s.Wake.hand(b"\0\0" * 16000, before)
            speech.assert_not_called()
        self.s.WaVoice.stop(wait=True)
        self.assertFalse(self.s.WaVoice.playing())
        self.assertTrue(self.s.WaVoice.overlaps(before))           # began before the note ended: it heard the note
        self.assertFalse(self.s.WaVoice.overlaps(time.monotonic() + 1))

    def test_decoder_reads_only_the_note(self):
        with mock.patch.object(self.s.shutil, "which", return_value="/bin/ffmpeg"), \
             mock.patch.object(self.s, "audio_player_cmd", return_value=["paplay"]):
            decoder, _ = self.s.WaVoice.cmds()
        self.assertEqual(decoder[decoder.index("-protocol_whitelist") + 1], "pipe")
        self.assertEqual(decoder[decoder.index("-i") + 1], "pipe:0")
        self.assertIn("-format_whitelist", decoder)

    def test_no_player_or_big_note_downloads_nothing(self):
        token = self.voice()
        with mock.patch.object(self.s.WaVoice, "cmds", return_value=None):
            self.assertFalse(self.s.wa_play(token)["ok"])
        self.assertFalse(getattr(self.fake, "downloads", 0))
        page = self.s.STAGES.put({"v": 1, "kind": "wa_thread", "card": "big", "jid": "1@s.whatsapp.net",
                                  "messages": [{"id": "v", "kind": "audio", "size": self.s.stages.PLAY_MAX + 1}]})
        self.assertNotIn("play", page["messages"][0])

    def test_stop_waits_until_nothing_plays(self):
        self.assertTrue(self.s.wa_play(self.voice())["ok"])
        self.assertTrue(self.s.WaVoice.stop(wait=True))
        self.assertFalse(self.s.WaVoice.playing())

    def test_startup_sweeps_leftover_notes(self):
        play = Path(self.fake.run) / "play"
        play.mkdir(exist_ok=True)
        (play / "1-0123456789abcdef.bin").write_bytes(b"x")
        self.s.wa_start_cleanup()
        self.assertEqual(list(play.iterdir()), [])

    def test_play_only_for_direct_voice_notes(self):
        page = self.s.STAGES.put({"v": 1, "kind": "wa_thread", "card": "voice", "jid": "1@s.whatsapp.net",
                                  "messages": [{"id": "v", "kind": "audio"}, {"id": "d", "kind": "document"}]})
        self.assertIn("play", page["messages"][0])
        self.assertNotIn("play", page["messages"][1])
        page = self.s.STAGES.put({"v": 1, "kind": "wa_thread", "card": "group", "jid": "1@g.us", "is_group": True,
                                  "messages": [{"id": "v", "kind": "audio"}]})
        self.assertNotIn("play", page["messages"][0])

    def test_click_endpoints_reject_missing_key(self):
        d = self.draft(file=True)
        srv = self.s.ThreadingHTTPServer(("127.0.0.1", 0), self.s.Handler)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        for path in ("/api/wa/send", "/api/wa/send-file", "/api/wa/download", "/api/wa/forget", "/api/wa/summary",
                     "/api/wa/play", "/api/wa/stop", "/api/wa/stage?draft=" + d):
            conn = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=3)
            body = b"abc" if "stage" in path else b"{}"
            conn.request("POST", path, body, {"X-Nixi-Token": self.s.TOKEN,
                                                "Content-Length": str(len(body)),
                                                "X-Nixi-File-Name": "a.txt"})
            res = conn.getresponse()
            res.read()
            self.assertEqual(res.status, 403, path)
            conn.close()
        self.assertFalse(self.fake.calls)
        with mock.patch.dict(self.s.CLICK, {"claimed": True, "spoiled": False}):
            conn = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=3)
            conn.request("POST", "/api/wa/stage?draft=" + d, b"abc",
                         {"X-Nixi-Token": self.s.TOKEN, "X-Nixi-Click": self.s.CLICK_KEY,
                          "X-Nixi-File-Name": "a.txt", "Content-Length": "3"})
            res = conn.getresponse()
            self.assertTrue(json.loads(res.read())["ok"])
            conn.close()
            self.assertEqual(self.s.WA_FILE["name"], "a.txt")
            conn = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=3)
            conn.request("POST", "/api/wa/stage?draft=" + d, b"abc",
                         {"X-Nixi-Token": self.s.TOKEN, "X-Nixi-Click": self.s.CLICK_KEY,
                          "X-Nixi-File-Name": "za%C5%BC%C3%B3%C5%82%C4%87.txt", "Content-Length": "3"})
            self.assertTrue(json.loads(conn.getresponse().read())["ok"])
            conn.close()
            self.assertEqual(self.s.WA_FILE["name"], "zażółć.txt")

    def test_mentions_and_quick_phrases_and_dispatch(self):
        w = self.s.whatsapp
        for loc in ("en", "nb", "pl"):
            self.assertTrue(w.mentions("check my WhatsApp please", loc))
            self.assertTrue(w.mentions("open whats app now", loc))
            self.assertFalse(w.mentions("wa is short and water is wet", loc))
            self.assertFalse(w.mentions("what's happening in washington", loc))
        self.assertTrue(w.mentions("przeczytaj mojego whatsappa", "pl"))
        self.assertTrue(w.mentions("napisz na whatsappie", "pl"))
        self.assertTrue(w.mentions("les whatsappen min", "nb"))

        q = self.s.quick
        self.assertEqual(q.handle("read my WhatsApp"), {"whatsapp": {"do": "read"}})
        self.assertEqual(q.handle("my WhatsApp messages"), {"whatsapp": {"do": "read"}})
        self.assertEqual(q.handle("WhatsApp chats"), {"whatsapp": {"do": "read"}})
        self.assertEqual(q.handle("WhatsApp Anna"), {"whatsapp": {"do": "open", "name": "anna"}})
        self.assertEqual(q.handle("open WhatsApp with Anna"), {"whatsapp": {"do": "open", "name": "anna"}})
        self.assertEqual(q.handle("reply to Anna on WhatsApp saying See you at 5"),
                         {"whatsapp": {"do": "reply", "name": "Anna", "text": "See you at 5"}})
        self.assertEqual(q.handle("reply to Anna on WhatsApp"),
                         {"whatsapp": {"do": "reply", "name": "Anna", "text": ""}})
        self.assertEqual(q.handle("send a file to Anna on WhatsApp"),
                         {"whatsapp": {"do": "file", "name": "anna"}})
        self.assertEqual(q.handle("summarise my WhatsApp with Anna"),
                         {"whatsapp": {"do": "summary", "name": "anna"}})
        with mock.patch.object(self.s.lang, "active", "nb"):
            self.assertEqual(q.handle("les whatsapp-meldingene mine"), {"whatsapp": {"do": "read"}})
            self.assertEqual(q.handle("åpne whatsapp med Anna"), {"whatsapp": {"do": "open", "name": "anna"}})
            self.assertEqual(q.handle("svar Anna på whatsapp: Kommer snart"),
                             {"whatsapp": {"do": "reply", "name": "Anna", "text": "Kommer snart"}})
            self.assertEqual(q.handle("send melding til Anna på WhatsApp og si Hei"),
                             {"whatsapp": {"do": "reply", "name": "Anna", "text": "Hei"}})
            self.assertEqual(q.handle("send en fil til Anna på whatsapp"),
                             {"whatsapp": {"do": "file", "name": "anna"}})
            self.assertEqual(q.handle("oppsummer whatsapp med Anna"),
                             {"whatsapp": {"do": "summary", "name": "anna"}})
        with mock.patch.object(self.s.lang, "active", "pl"):
            self.assertEqual(q.handle("przeczytaj mojego whatsappa"), {"whatsapp": {"do": "read"}})
            self.assertEqual(q.handle("otwórz whatsappa z Anną"), {"whatsapp": {"do": "open", "name": "anną"}})
            self.assertEqual(q.handle("odpowiedz Annie na whatsappie: Zaraz będę"),
                             {"whatsapp": {"do": "reply", "name": "Anna", "text": "Zaraz będę"}})
            self.assertEqual(q.handle("wyślij plik do Anny na whatsappie"),
                             {"whatsapp": {"do": "file", "name": "anny"}})
            self.assertEqual(q.handle("podsumuj mojego whatsappa z Anną"),
                             {"whatsapp": {"do": "summary", "name": "anną"}})

        self.fake.chat_rows = [{"jid": "1@s.whatsapp.net", "name": "Anna", "is_group": False}]
        self.fake.contact_rows = [{"jid": "1@s.whatsapp.net", "name": "Anna"}]
        self.assertEqual(q.handle("Whats App Anna"), {"whatsapp": {"do": "open", "name": "anna"}})
        # summary only opens the chat; spoken line never includes name or text
        res = self.s.wa_quick(q.handle("summarise my WhatsApp with Anna")["whatsapp"])
        self.assertEqual(self.s.STAGES.current()["kind"], "wa_thread")
        self.assertNotIn("Anna", res["say"])
        self.assertNotIn("hello", res["say"])
        # Polish inflected name matches Anna and opens draft with text
        with mock.patch.object(self.s.lang, "active", "pl"):
            self.assertEqual(q.handle("napisz do Anny na WhatsAppie mówiąc Cześć"),
                             {"whatsapp": {"do": "reply", "name": "Anna", "text": "Cześć"}})
            res = self.s.wa_quick(q.handle("odpowiedz Annie na whatsappie: Cześć")["whatsapp"])
            self.assertEqual(self.s.STAGES.current()["kind"], "wa_draft")
            self.assertEqual(self.s.STAGES.current()["text"], "Cześć")
            self.assertNotIn("Anna", res["say"])
            self.assertNotIn("Cześć", res["say"])
        # ambiguous name -> pick card
        self.fake.chat_rows = [{"jid": "1@s.whatsapp.net", "name": "Anna One"},
                               {"jid": "2@s.whatsapp.net", "name": "Anna Two"}]
        self.fake.contact_rows = self.fake.chat_rows
        res = self.s.wa_quick(q.handle("WhatsApp Anna")["whatsapp"])
        self.assertEqual(self.s.STAGES.current()["kind"], "wa_chats")
        self.assertNotIn("Anna", res["say"])
        # unpaired -> local pair card
        with mock.patch.object(self.fake, "status", return_value=({"state": "unpaired", "boot": "boot-1"}, "boot-1")):
            res = self.s.wa_quick(q.handle("read my WhatsApp")["whatsapp"])
            self.assertEqual(self.s.STAGES.current()["kind"], "wa_pair")
        # off -> local answer card, never None
        self.s.CFG["whatsapp_on"] = False
        res = self.s.wa_quick(q.handle("read my WhatsApp")["whatsapp"])
        self.assertIsNotNone(res)
        self.assertEqual(self.s.STAGES.current()["state"], "off")

    def post(self, path, body):
        srv = self.s.ThreadingHTTPServer(("127.0.0.1", 0), self.s.Handler)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        conn = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=3)
        conn.request("POST", path, json.dumps(body), {"X-Nixi-Token": self.s.TOKEN,
                                                  **({"X-Nixi-Click": self.s.CLICK_KEY} if path == "/api/wa/summary" else {})})
        response = conn.getresponse()
        data = response.read()
        conn.close()
        return response.status, json.loads(data) if path != "/api/ask" else data.decode()

    def test_model_boundary_never_builds_a_whatsapp_prompt(self):
        self.fake.chat_rows = [{"jid": "1@s.whatsapp.net", "name": "Anna"}]
        with mock.patch.object(self.s, "attach_prompt", side_effect=AssertionError("prompt built")), \
             mock.patch.object(self.s.Plug, "match", side_effect=AssertionError("plugin dispatched")), \
             mock.patch.object(self.s.ST, "save", side_effect=AssertionError("history saved")), \
             mock.patch.object(self.s.recall, "answer", side_effect=AssertionError("memory read")):
            for path, body in (("/api/quick", {"text": "WhatsApp Anna"}),
                               ("/api/ask", {"prompt": "WhatsApp Anna", "attach": [{"kind": "clip", "text": "private"}]}),
                               ("/api/ask", {"prompt": "WhatsApp Anna", "opts": {"claude": True}})):
                status, result = self.post(path, body)
                self.assertEqual(status, 200)
                self.assertEqual(self.s.STAGES.current()["kind"], "wa_thread")
                self.assertNotIn("private", str(result))
            with mock.patch.object(self.s.quick, "handle", return_value=None):
                self.assertEqual(self.post("/api/quick", {"text": "WhatsApp maybe"})[1]["handled"], True)
            for state in ("unpaired", "off", "ambiguous"):
                self.s.STAGES.clear()
                self.s.CFG["whatsapp_on"] = state != "off"
                self.fake.chat_rows = ([{"jid": "1@s.whatsapp.net", "name": "Anna One"},
                                        {"jid": "2@s.whatsapp.net", "name": "Anna Two"}] if state == "ambiguous" else
                                       [{"jid": "1@s.whatsapp.net", "name": "Anna"}])
                with mock.patch.object(self.fake, "status", return_value=({"state": "unpaired", "boot": "boot-1"}, "boot-1")) if state == "unpaired" else mock.patch.object(self.fake, "status", wraps=self.fake.status):
                    status, _ = self.post("/api/ask", {"prompt": "WhatsApp Anna", "attach": [{"kind": "clip", "text": "private"}]})
                self.assertEqual(status, 200)
                self.assertTrue(self.s.STAGES.current()["kind"].startswith("wa_"))

    def test_summary_uses_isolated_cli_and_drops_stale_result(self):
        self.assertTrue(self.s.wa_open()["ok"])
        self.assertTrue(self.s.wa_thread(self.s.STAGES.current()["rows"][0]["open"])["ok"])
        self.s.STAGES.set_visible(True)
        cur = self.s.STAGES.current()
        cur["messages"] = [{"from_me": i % 2 == 0, "text": "x" * 200, "sender_name": "SECRET"} for i in range(60)]
        log = self.tmp / "cli.json"
        script = self.tmp / "claude"
        script.write_text("#!" + sys.executable + "\nimport json, os, sys\n"
                          "if '--help' in sys.argv:\n print('--safe-mode'); sys.exit()\n"
                          "open(os.environ['WA_CLI_LOG'], 'w').write(json.dumps({'argv': sys.argv[1:], 'input': sys.stdin.read(), 'cwd': os.getcwd()}))\n"
                          "print('Suggested reply')\n")
        script.chmod(0o700)
        self.s._ONESHOT_BIN = ...
        with mock.patch.dict(os.environ, {"NIXI_CLAUDE": str(script), "WA_CLI_LOG": str(log)}), \
             mock.patch.object(self.s, "BRIDGED", True), \
             mock.patch.object(self.s.subprocess, "run", side_effect=REAL_RUN):
            self.assertTrue(self.s.wa_summary(cur["suggest"], "suggest")["ok"])
            call = json.loads(log.read_text())
            self.assertEqual(call["argv"], ["-p", "--safe-mode", "--model", "haiku", "--tools", "", "--no-session-persistence",
                                            "--strict-mcp-config", "--disable-slash-commands", "--exclude-dynamic-system-prompt-sections",
                                            "--system-prompt", self.s._WA_SUMMARY_PROMPT + " Draft the reply."])
            self.assertNotEqual(call["cwd"], os.getcwd())
            self.assertFalse(Path(call["cwd"]).exists())
            rows = json.loads(call["input"])
            self.assertEqual(len(rows), 40)
            self.assertEqual(sum(len(r["text"]) for r in rows), 8000)
            self.assertEqual(rows[0], {"from": "me", "text": "x" * 200})
            self.assertTrue(all(set(r) == {"from", "text"} for r in rows))
            page = self.s.STAGES.current()
            self.assertEqual(page["kind"], "wa_summary")
            self.assertEqual(page["text"], "Suggested reply")
            self.assertTrue(self.s.wa_draft(page["reply"])["ok"])
            self.assertEqual(self.s.STAGES.current()["text"], "Suggested reply")
            thread = self.s.STAGES.put({"v": 1, "kind": "wa_thread", "card": "second", "jid": "1@s.whatsapp.net",
                                        "messages": [{"from_me": False, "text": f"{i:02d}" + "y" * 98} for i in range(60)]})
            self.s.STAGES.set_visible(True)
            with mock.patch.dict(self.s.CLICK, {"claimed": True, "spoiled": False}):
                self.assertEqual(self.post("/api/wa/summary", {"card": thread["summary"], "mode": "summary"})[1], {"ok": True})
            rows = json.loads(json.loads(log.read_text())["input"])
            self.assertEqual(len(rows), 50)
            self.assertEqual([r["text"][:2] for r in rows], [f"{i:02d}" for i in range(50)])
            self.assertEqual(self.s.STAGES.current()["kind"], "wa_summary")

        self.s._ONESHOT_BIN = ...
        script.write_text("#!" + sys.executable + "\nimport sys\nprint('no safe option')\n")
        with mock.patch.dict(os.environ, {"NIXI_CLAUDE": str(script)}), \
             mock.patch.object(self.s.subprocess, "run", side_effect=REAL_RUN):
            self.s.STAGES.put({"v": 1, "kind": "wa_thread", "card": "again", "jid": "1@s.whatsapp.net", "messages": []})
            self.s.STAGES.set_visible(True)
            self.assertTrue(self.s.wa_summary(self.s.STAGES.current()["summary"], "summary")["ok"])
            self.assertEqual(self.s.STAGES.current()["text"], self.s.lang.t("wa.summaries_need_claude"))
        self.s._ONESHOT_BIN = ...

    def test_summary_lock_drops_output(self):
        self.assertTrue(self.s.wa_open()["ok"])
        self.assertTrue(self.s.wa_thread(self.s.STAGES.current()["rows"][0]["open"])["ok"])
        token = self.s.STAGES.current()["summary"]
        self.assertFalse(self.s.wa_summary(token, "summary")["ok"])  # collapsed card
        self.s.STAGES.set_visible(True)
        self.s._ONESHOT_BIN = "/fake/claude"
        def lock_during_call(*args, **kwargs):
            self.s.Ambient.locked = True
            return subprocess.CompletedProcess(args, 0, "secret summary", "")
        with mock.patch.object(self.s.subprocess, "run", side_effect=lock_during_call):
            self.assertFalse(self.s.wa_summary(token, "summary")["ok"])
        self.assertEqual(self.s.STAGES.current()["kind"], "wa_thread")
        self.s._ONESHOT_BIN = ...

    def test_capture_blocks_whatsapp_and_discards_racing_image(self):
        self.s.STAGES.put({"v": 1, "kind": "wa_thread", "card": "blocked", "jid": "1@s.whatsapp.net", "messages": []})
        with mock.patch.object(self.s, "BRIDGED", False), mock.patch.object(self.s, "capture", side_effect=AssertionError("captured")):
            self.assertEqual(self.post("/api/capture", {"kind": "screen"})[0], 403)
        self.s.STAGES.clear()
        def shot(cmd, **kwargs):
            Path(cmd[-1]).write_bytes(b"image")
            self.s.STAGES.put({"v": 1, "kind": "wa_thread", "card": "raced", "jid": "1@s.whatsapp.net", "messages": []})
            return subprocess.CompletedProcess(cmd, 0, b"", b"")
        with mock.patch.object(self.s, "SHOTS", self.tmp), mock.patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-1", "HYPRLAND_INSTANCE_SIGNATURE": ""}), \
             mock.patch.object(self.s.Desk, "instance", return_value=None), mock.patch.object(self.s.shutil, "which", side_effect=lambda x: "/bin/" + x if x == "grim" else None), \
             mock.patch.object(self.s, "_run", side_effect=shot):
            with self.assertRaisesRegex(RuntimeError, "phone messages"):
                self.s.capture("screen")
        self.assertFalse(list(self.tmp.glob("nixi-*.png")))
