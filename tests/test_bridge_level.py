"""The level reported by the live bridge and permission cards owned by one turn (#264)."""
import json
import queue
import threading
import time
from unittest import mock

from nixi_env import TurnLines
from test_grant_reader import FakeBridgeTest


class LevelTest(FakeBridgeTest):
    def setUp(self):
        super().setUp()
        self.local = self.dir / "nixi.json"
        self.shared = dict(agent="codex", model="sample", trust="mechanic", permissionMode="yolo")
        self.local.with_name("nixi-shared.json").write_text(json.dumps(self.shared))
        self.enterContext(mock.patch.object(self.server, "NIXI_CONF", self.local))

    def test_missing_follows_shared(self):
        self.start(ready=dict(trust="guide", permissionMode="permission"))
        self.assertEqual(self.server.nixi_conf(), self.shared)
        self.assertFalse(self.local.exists())

    def test_broken_uses_live_level(self):
        ready = dict(trust="guide", permissionMode="yolo")
        changed = dict(trust="mechanic", permissionMode="permission")
        changes = [dict(type="settings", **changed), dict(type="settings", trust="guide", permissionMode=[])]
        self.local.write_text("{")
        p = self.start(ready=ready, on={"change": [changes[0]], "bad": [changes[1]]})
        with self.subTest(source="ready"):
            self.assertEqual(self.server.nixi_conf(), {**self.shared, **ready})
        for msg, event in zip(("change", "bad"), changes):
            self.bridge.send({"type": msg})
            self.assertEqual(p.q.get(timeout=1), event)
            with self.subTest(source=msg):
                self.assertEqual(self.server.nixi_conf(), {**self.shared, **changed})
        self.bridge.close()
        for content in ("{", "[]", "link", None):
            with self.subTest(content=content):
                if content is None:
                    self.local.unlink()
                    self.local.mkdir()        # read_text raises even for a privileged test runner
                elif content == "link":
                    self.local.unlink()
                    self.local.symlink_to(self.dir / "gone.json")
                else:
                    self.local.write_text(content)
                self.assertEqual(self.server.nixi_conf(), {**self.shared, "trust": "guide", "permissionMode": "permission"})
                if content not in ("link", None):
                    self.assertEqual(self.local.read_text(), content)


class EndTest(FakeBridgeTest):
    def setUp(self):
        super().setUp()
        s = self.server
        self.ap = self.enterContext(mock.patch.object(s, "APPROVALS", s.Approvals()))
        self.cards, self.replies = queue.Queue(), queue.Queue()
        self.pub = self.enterContext(mock.patch.object(s.BUS, "pub", side_effect=lambda **e: self.cards.put(e)))
        self.real_stop = s.stop_proc
        self.stop = self.enterContext(mock.patch.object(s, "stop_proc"))

    def perm(self, i, reject=True):
        opts = [{"kind": "allow_once", "id": "yes"}]
        if reject:
            opts.append({"kind": "reject_once", "id": "no"})
        return dict(type="permission", id=i, title=str(i), options=opts, command="gog gmail send", confirm="click")

    def play(self, events):
        p = mock.Mock(q=TurnLines(json.dumps(e) for e in events))
        threads = []
        new_thread = threading.Thread

        def worker(**kw):
            t = new_thread(**kw)
            threads.append(t)
            return t

        def send(m):
            if m["type"] == "permission":
                self.replies.put(m)
            return True
        with mock.patch.object(self.bridge, "start", return_value=p), mock.patch.object(self.bridge, "proc", p), \
             mock.patch.object(self.bridge, "send", side_effect=send), mock.patch.object(threading, "Thread", worker):
            try:
                self.run_turn()
            finally:
                for t in threads:
                    t.join(1)
            self.assertFalse(any(t.is_alive() is True for t in threads))

    def two_cards(self, ended):
        def events():
            cards = []
            for i in (0, 1):
                yield self.perm(i)
                e = self.cards.get(timeout=1)
                self.assertEqual(e["t"], "approve")
                cards.append(e["id"])
            yield {"type": "permission_end", "id": ended}
            done = self.cards.get(timeout=1)
            self.assertEqual((done["t"], done["id"]), ("approve_done", cards[ended]))
            self.assertTrue(self.ap.answer(cards[1 - ended], "yes", keyed=True))
            reply = self.replies.get(timeout=1)
            self.assertEqual((reply["id"], reply["optionId"]), (1 - ended, "yes"))
            self.assertIs(reply.proc, self.bridge.proc)
            yield {"type": "done"}
        self.play(events())
        self.assertTrue(self.replies.empty())

    def test_visible_ends(self):
        self.two_cards(0)

    def test_queued_ends(self):
        self.two_cards(1)

    def interleave(self, click_first):
        registered, release = threading.Event(), threading.Event()
        def publish(**e):
            if e["t"] == "approve":
                registered.set()
                release.wait(3)
            self.cards.put(e)
        self.pub.side_effect = publish
        def events():
            try:
                yield self.perm(1)
                self.assertTrue(registered.wait(1))
                aid, = self.ap.pending
                if click_first:
                    self.assertTrue(self.ap.answer(aid, "yes", keyed=True))
                yield {"type": "permission_end", "id": 1}
                self.assertFalse(self.ap.answer(aid, "yes", keyed=True))
            finally:
                release.set()
            self.assertEqual([self.cards.get(timeout=1)["t"] for _ in range(2)], ["approve", "approve_done"])
            if click_first:
                self.assertEqual(self.replies.get(timeout=1)["optionId"], "yes")
            yield {"type": "done"}
        self.play(events())
        self.assertTrue(self.replies.empty())

    def test_click_first(self):
        self.interleave(True)

    def test_end_first(self):
        self.interleave(False)

    def late(self, stage, reject):
        s = self.server
        self.enterContext(mock.patch.object(s.ST, "stage_run", stage))
        with mock.patch.object(s.threading, "Thread") as worker:
            self.play([self.perm(1, reject), {"type": "done"}])
            job = worker.call_args.kwargs
        with mock.patch.object(self.bridge, "send") as send, mock.patch.object(self.bridge, "proc", self.bridge.turn.p), \
             mock.patch.object(s, "bridge_question", side_effect=AssertionError("ended worker prepared a card")):
            job["target"](*job["args"])
            send.assert_not_called()
            self.stop.assert_not_called()
            self.assertTrue(self.cards.empty())

    def test_late_card(self):
        self.late(None, True)

    def test_late_stage_reject(self):
        self.late("another command", True)

    def test_late_stage_stop(self):
        self.late("another command", False)

    def test_an_old_request_stops_only_its_own_turn(self):
        s, stop = self.server, self.real_stop
        for case in ("its own", "another turn", "finished", "ended", "another bridge"):
            with self.subTest(case=case):
                p = mock.Mock(poll=mock.Mock(return_value=None))
                rec, ask = s.Turn(p), s.Ask(p, 1)
                other = self.ap.pending["a"] = {"id": "a", "ans": None, "ev": threading.Event()}
                if case == "finished":
                    rec.finish()
                ask.ended = case == "ended"
                with mock.patch.multiple(self.bridge, turn=s.Turn(p) if case == "another turn" else rec,
                                         proc=mock.Mock() if case == "another bridge" else p), \
                        mock.patch.object(s.ST, "stopped", False), mock.patch.object(s, "_stop_bridge_turn") as follow, \
                        mock.patch.object(s, "BRIDGED", True):
                    stop(expected=rec, ask=ask)
                    for _ in range(100):
                        if follow.called or case != "its own":
                            break
                        time.sleep(0.01)
                    self.assertEqual((s.ST.stopped, follow.called, other["ans"]),
                                     (True, True, "no") if case == "its own" else (False, False, None))
