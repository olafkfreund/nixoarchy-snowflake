"""The fixed build note through the normal visit door."""
import time
from unittest import mock

from test_visit_two import Two
from test_visits import Pair, visit_serve, visits, wait_for


class Note(Pair):
    def test_held_note_survives_an_ordinary_visit(self):
        self.hold = "meeting"
        with mock.patch.object(visits, "collect", side_effect=AssertionError("note collected readings")):
            self.assertEqual(self.ask("built")["case"], "answer")
        self.assertEqual(visits.ask(self.peer, "built", {})["case"], "busy")
        self.assertEqual(self.ask("built")["case"], "answer")
        self.assertEqual(self.ask("load")["case"], "answer")
        self.assertTrue(wait_for(lambda: self.desk.kept))
        self.hold = None
        self.assertTrue(wait_for(lambda: len(self.shown) == 2, 7))
        self.assertEqual(self.shown[0]["q"], "built")
        self.assertEqual([e["q"] for e in self.shown[1]["lines"]], ["load"])

    def test_note_compatibility(self):
        with mock.patch.object(visits.wire, "QUESTIONS", ("load", "ok", "version")):
            self.assertEqual(self.ask("built")["case"], "old")
            self.assertEqual(self.ask("load")["case"], "answer")
        with mock.patch.object(visits.wire, "clean_ask", side_effect=[("built", {}), ValueError("unknown question")]):
            self.assertEqual(self.ask("built")["case"], "unsure")
        with mock.patch.object(visit_serve, "ask_desk", side_effect=ConnectionResetError) as desk:
            self.assertEqual(self.ask("built")["case"], "unsure")
            desk.assert_called_once()
        for case in ("hung", "slow", "unreadable", "away"):
            with mock.patch.object(visits, "_post", return_value=(case, None)) as post:
                self.assertEqual(self.ask("built")["case"], "away" if case == "away" else "unsure")
                post.assert_called_once()
        self.assertEqual(self.status_asked, 0)


class NoteDesks(Two):
    def test_note_is_separate_from_recent_visits_and_kept_visits(self):
        razer = self.razer
        self.visit("is razer ok")
        razer.events.get(timeout=4)
        razer.post("/api/settings", {"visit_scene": False})
        (razer.home / "hold").touch()
        ack = self.visit("tell razer the build is done")
        self.assertEqual(ack["lines"], [{"who": "guest", "text": "I'll put it on the desk."}])
        self.assertNotIn("card", ack)
        self.visit("is razer ok")
        self.nothing(razer)
        (razer.home / "hold").unlink()
        self.assertEqual(razer.events.get(timeout=8), {"t": "visited", "line": "P620 says the build is done.", "note": True})
        self.assertIn("P620 asked if all is well here.", razer.events.get(timeout=2)["line"])
        time.sleep(3)
        self.assertEqual(self.visit("tell razer the build is done")["lines"], ack["lines"])
        self.nothing(razer)
        self.assertFalse(any("build is done" in text for text, _ in razer.spoken()))
