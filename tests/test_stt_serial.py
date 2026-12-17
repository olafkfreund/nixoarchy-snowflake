"""#198 step 7: serialize recognition without blocking language switches."""

import threading
from concurrent.futures import Future
from types import SimpleNamespace
from unittest import mock

from test_speakable import _ServerEnv
from turn_clips import FakeClock


PCM = b"\x01\x00" * 6000


class STTSerialTest(_ServerEnv):
    def setUp(self):
        self.s = self.server
        self.entered = threading.Event()
        self.release = threading.Event()
        self.threads = []
        model = SimpleNamespace(transcribe=lambda pcm, **kw: (self.segments(kw), None))
        self.enterContext(mock.patch.multiple(self.s, _stt=(model, "en", "cpu"), _whisper=model))
        self.enterContext(mock.patch.object(self.s, "pcm_audio", side_effect=lambda pcm: pcm))
        self.enterContext(mock.patch.object(self.s, "stt_names", return_value=[]))

    def finish_threads(self):
        self.release.set()
        for thread in self.threads:
            thread.join(5)
            self.assertFalse(thread.is_alive(), f"{thread.name} did not finish")

    def start(self, target):
        result = Future()

        def run():
            try:
                result.set_result(target())
            except Exception as error:
                result.set_exception(error)

        thread = threading.Thread(target=run, name=target.__name__, daemon=True)
        self.threads.append(thread)
        thread.start()
        return result

    def segments(self, _options):
        self.entered.set()
        self.assertTrue(self.release.wait(5), "Listen was never released")
        yield SimpleNamespace(text="listen result")

    def test_wake_waits_behind_listen_without_overlap(self):
        reached = threading.Event()
        calls = []
        clock = FakeClock()
        lock = getattr(self.s, "_stt_run", threading.Lock())

        class ObservedLock:
            def __enter__(self):
                if not lock.acquire(blocking=False):
                    reached.set()
                    if not lock.acquire(timeout=5):
                        raise TimeoutError("Wake never acquired the transcription lock")

            def __exit__(self, *_):
                lock.release()

        listen_segments = self.segments

        def record(options):
            if options["beam_size"] == 1:
                calls.append("wake entered")
                reached.set()  # On the parent, Wake reaches the model before Listen is released.
                yield SimpleNamespace(text="wake result")
                calls.append("wake exited")
            else:
                calls.append("listen entered")
                yield from listen_segments(options)
                calls.append("listen exited")

        def wake():
            started = clock.monotonic()
            text = self.s.transcribe_pcm(PCM, beam=1, hint="Hey Nixi.")
            return text, round((clock.monotonic() - started) * 1000)

        self.segments = record
        self.enterContext(mock.patch.object(self.s, "_stt_run", ObservedLock(), create=True))
        self.addCleanup(self.finish_threads)
        listen = self.start(lambda: self.s.transcribe_pcm(PCM, beam=5))
        self.assertTrue(self.entered.wait(5), "Listen never entered the model")
        queued = self.start(wake)
        self.assertTrue(reached.wait(5), "Wake never reached the lock or the model")
        self.assertEqual(calls, ["listen entered"], "the two calls overlapped")
        clock.advance(0.300)
        self.release.set()
        self.assertEqual(listen.result(timeout=5), "listen result")
        self.assertEqual(queued.result(timeout=5), ("wake result", 300))
        self.assertEqual(calls, ["listen entered", "listen exited", "wake entered", "wake exited"])

    def test_language_switch_finishes_while_listen_is_inside_model(self):
        model = SimpleNamespace(transcribe=lambda pcm, **kw: ([SimpleNamespace(text="nowy model")], None))
        self.enterContext(mock.patch.multiple(
            self.s, _load=mock.Mock(return_value=model), _gpu_ok=lambda: False,
            lang_voice_name=lambda code: None, voice_ready_for=lambda code: True,
            restore_voice=mock.Mock(), save_config=mock.Mock(), sg=0, lang_status="",
        ))
        self.enterContext(mock.patch.object(self.s.lang, "active", "en"))
        self.enterContext(mock.patch.object(self.s.BUS, "pub"))
        self.addCleanup(self.finish_threads)
        listen = self.start(lambda: self.s.transcribe_pcm(PCM))
        self.assertTrue(self.entered.wait(5), "Listen never entered the model")

        def switch():
            with mock.patch.object(self.s, "threading", SimpleNamespace(Thread=prepare_thread)):
                self.s.request_language("pl")

        def prepare_thread(target, daemon):
            thread = threading.Thread(target=target, daemon=daemon, name="language switch")
            self.threads.append(thread)
            return thread

        self.start(switch).result(timeout=5)
        prepare = self.threads[-1]
        prepare.join(5)
        self.assertFalse(prepare.is_alive(), "Language switch waited for Listen")
        self.assertEqual(self.s._stt, (model, "pl", "cpu"), self.s.lang_status)
        self.assertFalse(listen.done(), "Listen finished before the language switch")
        self.release.set()
        self.assertEqual(listen.result(timeout=5), "listen result")
        self.assertEqual(self.s.transcribe_pcm(PCM), "nowy model")
