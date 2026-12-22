"""The promo narration (#238): each Voice cell of docs/media/promo/script.md, spoken by ElevenLabs, one WAV each.

    python3 docs/media/voice.py OUT VOICE_ID    # real: needs the ElevenLabs key Nixi uses
    python3 docs/media/voice.py --test          # offline: a fake HTTP layer checks exactly what would be sent

Only the Voice cells leave the machine. The key is read by app/eleven.py and never printed."""
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "app"))
import eleven  # noqa: E402

SCRIPT = REPO / "docs/media/promo/script.md"


def lines(text=None):
    """The Voice cells in order, without "(none)"."""
    rows = [r.split("|")[1:-1] for r in (text or SCRIPT.read_text()).splitlines() if re.match(r"^\| *\d", r)]
    return [c[3].strip() for c in rows if c[3].strip() != "(none)"]


def speak_all(out, voice_id):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for i, line in enumerate(lines(), 1):
        (out / f"voice-{i}.wav").write_bytes(eleven.speak(line, voice_id, checked=True))
        print(f"voice-{i}.wav:", line)                # the log is the spoken lines, nothing else


def _self_test():
    sent = []

    class Fake:
        def __init__(self, req):
            sent.append((req.full_url, req.data))
            self.headers, self._left = {}, b"\0\0" * 100
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def getcode(self):
            return 200
        def read(self, n):
            chunk, self._left = self._left[:n], self._left[n:]
            return chunk

    eleven.urlopen = lambda req, timeout=None: Fake(req)
    eleven._key = lambda: "test-key"
    eleven.shutil.which = lambda name: None             # raw PCM back: no ffmpeg decode of the fake bytes
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        speak_all(d, "TestVoice0123456789")
        assert len(list(Path(d).glob("voice-*.wav"))) == len(lines())
    bodies = [json.loads(b)["text"] for _, b in sent]
    assert bodies == lines(), bodies                     # exactly the Voice cells, in order
    assert all(u.startswith("https://api.elevenlabs.io/v1/text-to-speech/TestVoice0123456789?") for u, _ in sent), sent
    assert lines("| 0–7 | x | y | Hi. |\n| 7–9 | x | y | (none) |\n") == ["Hi."]
    print("voice self-test ok:", len(sent), "requests, bodies equal the Voice rows")


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        _self_test()
    elif len(sys.argv) == 3:
        speak_all(sys.argv[1], sys.argv[2])
    else:
        sys.exit(__doc__)
