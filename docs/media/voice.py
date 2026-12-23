"""The promo narration (#238): each Voice cell of docs/media/promo/script.md, spoken by ElevenLabs, one MP3 each.

    python3 docs/media/voice.py OUT             # real: the key and voice Nixi uses (config.json), one attempt per line
    python3 docs/media/voice.py --test          # offline: a fake HTTP layer checks exactly what would be sent

Only the Voice cells and their emotion settings leave the machine. The key is read by app/eleven.py and never
printed. A failed line is not retried: run again to send only the lines that have no file yet."""
import json
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "app"))
import eleven  # noqa: E402

SCRIPT = REPO / "docs/media/promo/script.md"
MODEL = "eleven_v4_turbo"                                  # the model Nixi speaks with (app/eleven.py speak)

# promo-video's emotion settings per line (plan, "Voice"): stability / similarity_boost / style
WARM = {"stability": 0.65, "similarity_boost": 0.82, "style": 0.20}
CONFIDENT = {"stability": 0.60, "similarity_boost": 0.85, "style": 0.25}
NEUTRAL = {"stability": 0.70, "similarity_boost": 0.85, "style": 0.20}
DRAMATIC = {"stability": 0.45, "similarity_boost": 0.87, "style": 0.35}
SETTINGS = {
    "Hi. I'm Nixi.": WARM,
    "Ask me anything. I'll answer out loud, or quietly.": CONFIDENT,
    "On it.": CONFIDENT,
    "Switching your theme now.": CONFIDENT,
    "Your agents finished. One needs your OK.": NEUTRAL,
    "Clara says she's on her way.": WARM,
    "Your build is green.": DRAMATIC,
}


def lines(text=None):
    """The Voice cells in order, without "(none)"."""
    rows = [r.split("|")[1:-1] for r in (text or SCRIPT.read_text()).splitlines() if re.match(r"^\| *\d", r)]
    return [c[3].strip() for c in rows if c[3].strip() != "(none)"]


def body(line):
    return json.dumps({"text": line, "model_id": MODEL, "voice_settings": SETTINGS[line]}).encode()


def speak_all(out, voice_id):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if not eleven._VOICE_ID.fullmatch(voice_id):
        raise SystemExit("voice id: not a valid ElevenLabs id")
    for i, line in enumerate(lines(), 1):
        path = out / f"voice-{i}.mp3"
        if path.exists():
            continue
        request = eleven._api(f"/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128", body(line))
        print(f"voice-{i}.mp3 sent:", json.dumps(json.loads(request.data)))   # the log is the body, never the headers
        try:
            audio, _ = eleven._request(request, time.monotonic() + 30, retry=False)
        except eleven.ElevenError as exc:
            print(f"voice-{i}.mp3 failed: {exc.kind}{' (sent)' if exc.sent else ''}")
            continue
        path.write_bytes(audio)


def _cfg():
    """The key file and voice Nixi uses, from its config file (never the running companion)."""
    cfg = json.loads((Path.home() / ".config/nixi-companion/config.json").read_text())
    if cfg.get("eleven_key_file"):
        eleven.CFG["eleven_key_file"] = cfg["eleven_key_file"]
    return cfg.get("eleven_voice") or ""


def _self_test():
    sent = []

    class Fake:
        def __init__(self, req):
            sent.append((req.full_url, req.data))
            self.headers, self._left = {}, b"ID3fake"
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
    assert set(lines()) == set(SETTINGS), "every Voice cell needs its emotion settings, and no others"
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        speak_all(d, "TestVoice0123456789")
        assert len(list(Path(d).glob("voice-*.mp3"))) == len(lines())
        speak_all(d, "TestVoice0123456789")               # a rerun sends nothing for lines already spoken
    assert len(sent) == len(lines()), sent
    bodies = [json.loads(b) for _, b in sent]
    assert [b["text"] for b in bodies] == lines(), bodies    # exactly the Voice cells, in order
    assert all(b == {"text": b["text"], "model_id": MODEL, "voice_settings": SETTINGS[b["text"]]} for b in bodies), bodies
    assert all(u.startswith("https://api.elevenlabs.io/v1/text-to-speech/TestVoice0123456789?") for u, _ in sent), sent
    assert lines("| 0–7 | x | y | Hi. |\n| 7–9 | x | y | (none) |\n") == ["Hi."]
    print("voice self-test ok:", len(sent), "requests, bodies equal the Voice rows and their settings")


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        _self_test()
    elif len(sys.argv) == 2:
        vid = _cfg()
        print("voice id set:", bool(vid), "key present:", eleven.has_key())
        if vid and eleven.has_key():
            speak_all(sys.argv[1], vid)
    else:
        sys.exit(__doc__)
