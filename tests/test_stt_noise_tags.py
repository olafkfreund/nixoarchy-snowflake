"""#198 step 4: a transcript that is only noise tags starts no turn (O7)."""

from types import SimpleNamespace
from unittest import mock

from test_speakable import _ServerEnv


class NoiseTagTest(_ServerEnv):
    def setUp(self):
        s = self.server
        saved = s._stt
        self.addCleanup(lambda: setattr(s, "_stt", saved))
        for patch in (mock.patch.object(s, "whisper"), mock.patch.object(s, "stt_names", return_value=[])):
            patch.start()
            self.addCleanup(patch.stop)

    def heard(self, *segments, code="en"):
        """What run_whisper gives when the model 'hears' these segments."""
        s = self.server
        model = SimpleNamespace(transcribe=lambda audio, **kw: ([SimpleNamespace(text=t) for t in segments], None))
        s._stt = (model, code, "gpu")
        return s.run_whisper(b"")

    def test_only_noise_tags_gives_nothing(self):
        for text in ("[BLANK_AUDIO]", "(music)", "♪ ♪", "*coughs*", "[ Silence ]", "(music) ♪ [BLANK_AUDIO]",
                     "♪♪♪", "[music] ... (applause)!", "*sighs* ."):
            self.assertEqual(self.heard(text), "", text)
        self.assertEqual(self.heard("[BLANK_AUDIO]", "(music)"), "")

    def test_tags_are_removed_and_the_words_stay(self):
        self.assertEqual(self.heard("(music) open Firefox"), "open Firefox")
        self.assertEqual(self.heard("open [noise] Firefox ♪"), "open Firefox")
        self.assertEqual(self.heard("*coughs* what time is it?"), "what time is it?")
        self.assertEqual(self.heard("[music]", "open Firefox"), "open Firefox")

    def test_speech_without_tags_is_untouched(self):
        for text in ("open Firefox", "What's 2 * 3?", "2 * 3 * 4", "a, b and c.", "7"):
            self.assertEqual(self.heard(text), text)

    def test_the_phrase_filter_still_runs_after_the_tags(self):
        self.assertEqual(self.heard("[music] Thank you."), "")              # English filler, once the tag is gone
        self.assertEqual(self.heard("(musikk) Teksting av Nicolai Winther", code="nb"), "")
        self.assertEqual(self.heard("thank you"), "")                       # unchanged behaviour

    def test_other_languages(self):
        self.assertEqual(self.heard("[muzyka]", code="pl"), "")
        self.assertEqual(self.heard("(musikk) åpne Firefox", code="nb"), "åpne Firefox")
