"""Phrase matching and quick-route dispatch for phone screen commands (#242)."""

import json
import unittest
from unittest import mock

from test_speakable import _ServerEnv


class PhoneScreenTest(_ServerEnv):
    def test_screen_phrases(self):
        cases = (
            ({"do": "screen_open", "app": "google maps"},
             "open Google Maps on my phone", "åpne Google Maps på telefonen", "otwórz Google Maps na telefonie"),
            ({"do": "screen_open", "app": "spotify"},
             "open Spotify on my tablet", "åpne Spotify på nettbrettet", "otwórz Spotify na tablecie"),
            ({"do": "screen_read"},
             "what's on my phone screen", "hva står på telefonskjermen", "co jest na ekranie telefonu"),
            ({"do": "screen_key", "key": "home"},
             "go home on my phone", "gå til startskjermen på telefonen", "przejdź do ekranu głównego na telefonie"),
            ({"do": "screen_key", "key": "back"},
             "go back on my phone", "gå tilbake på telefonen", "cofnij na telefonie"),
            ({"do": "screen_scroll", "direction": "down"},
             "scroll down on my phone", "rull ned på telefonen", "przewiń w dół na telefonie"),
            ({"do": "screen_scroll", "direction": "up"},
             "scroll up on my phone", "rull opp på telefonen", "przewiń w górę na telefonie"),
            ({"do": "screen_locked"},
             "is my phone locked", "er telefonen låst", "czy telefon jest zablokowany"),
            ({"do": "screen_front"},
             "what's open on my phone", "hva er åpent på telefonen", "co jest otwarte na telefonie"),
        )
        s = self.server
        for expected, *phrases in cases:
            for code, phrase in zip(("en", "nb", "pl"), phrases):
                with self.subTest(code=code, phrase=phrase), mock.patch.object(s.lang, "active", code):
                    self.assertEqual(s.quick.handle(phrase + "?"), {"phone": expected})
                    self.assertEqual(s.quick.handle(phrases[0]), {"phone": expected})

    def test_bare_moves_are_not_phone_actions(self):
        s = self.server
        for code, phrase in (("en", "scroll up"), ("nb", "rull opp"), ("pl", "przewiń w górę"), ("en", "go back"), ("en", "go home")):
            with self.subTest(code=code, phrase=phrase), mock.patch.object(s.lang, "active", code):
                self.assertNotIn("phone", s.quick.handle(phrase) or {})

    def test_open_passes_colon_to_phone_quick_for_refusal(self):
        s = self.server
        with mock.patch.object(s.lang, "active", "en"):
            self.assertEqual(s.quick.handle("open tel:123 on my phone"),
                             {"phone": {"do": "screen_open", "app": "tel:123"}})

    def test_existing_phone_phrases(self):
        s = self.server
        cases = (
            ({"do": "read"}, "read my texts", "les meldingene mine", "przeczytaj moje wiadomości"),
            ({"do": "ring", "name": None, "generic": True},
             "find my phone", "finn telefonen min", "znajdź mój telefon"),
            ({"do": "status", "name": None}, "phone status", "telefonstatus", "status telefonu"),
        )
        for expected, *phrases in cases:
            for code, phrase in zip(("en", "nb", "pl"), phrases):
                with self.subTest(code=code, phrase=phrase), mock.patch.object(s.lang, "active", code):
                    self.assertEqual(s.quick.handle(phrase), {"phone": expected})

    def test_call_and_ring_collisions(self):
        s = self.server
        with mock.patch.object(s.lang, "active", "nb"), mock.patch.object(s.quick, "phone_device_name") as known:
            known.return_value = False
            self.assertEqual(s.quick.handle("ring Anna"), {"phone": {"do": "call", "target": "anna"}})
            known.return_value = True
            self.assertEqual(s.quick.handle("ring Anna"), {"phone": {"do": "ring", "name": "anna"}})
        with mock.patch.object(s.lang, "active", "pl"):
            self.assertEqual(s.quick.handle("zadzwoń do Anny"), {"phone": {"do": "call", "target": "anny"}})
            self.assertEqual(s.quick.handle("zadzwoń na Pixela"), {"phone": {"do": "ring", "name": "pixela"}})

    def test_whatsapp_diversion(self):
        s = self.server
        handler = mock.Mock(path="/api/quick", headers={"Host": "127.0.0.1", "X-Nixi-Token": s.TOKEN})
        handler._host_ok = lambda: s.Handler._host_ok(handler)
        handler._body.return_value = json.dumps({"text": "open WhatsApp on my phone"}).encode()
        with (mock.patch.object(s.lang, "active", "en"),
              mock.patch.object(s, "phone_quick", return_value={"say": "Phone stub"}) as phone_quick,
              mock.patch.object(s, "wa_quick", return_value={"say": "WhatsApp stub"}) as wa_quick,
              mock.patch.object(s, "BRIDGED", False),
              mock.patch.object(s.recall, "answer", return_value=None)):
            s.Handler.do_POST(handler)
            phone_quick.assert_called_once_with({"do": "screen_open", "app": "whatsapp"})
            wa_quick.assert_not_called()
            handler._json.assert_called_once_with({"handled": True, "say": "Phone stub"})

            handler._json.reset_mock()
            handler._body.return_value = json.dumps({"text": "open WhatsApp"}).encode()
            s.Handler.do_POST(handler)
            wa_quick.assert_called_once_with({"do": "read"})
            self.assertEqual(phone_quick.call_count, 1)
            handler._json.assert_called_once_with({"handled": True, "say": "WhatsApp stub"})


if __name__ == "__main__":
    unittest.main()
