"""The promo's paid sounds (#238): the one ElevenLabs Music call and at most six sound effects.

    python3 docs/media/music.py --credits         # read the account's credits (nothing generated)
    python3 docs/media/music.py --music OUT       # the one music request; refuses if OUT already logged one
    python3 docs/media/music.py --sfx OUT         # each effect prompt once; prompts already attempted are skipped
    python3 docs/media/music.py --test            # offline: a fake HTTP layer checks what would be sent

Every attempt is logged to OUT/sent.jsonl before it is sent and counts even when it fails or times out: there
is no retry. The log holds the path and the body, never the headers. The key is read by app/eleven.py."""
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "app"))
import eleven  # noqa: E402

MUSIC_PROMPT = ("Modern, warm, minimal electronic instrumental for a short product video. 96 BPM, soft synth plucks, "
                "clean sub bass, light crisp percussion, a gentle build around 30 seconds, a confident lift at 50 seconds, "
                "resolving cleanly at the end. No vocals.")
MUSIC = {"prompt": MUSIC_PROMPT, "music_length_ms": 89000, "force_instrumental": True}
SFX = ["soft clean UI click, very short, no reverb", "smooth airy whoosh, 0.6 seconds, modern",
       "warm two-note confirmation chime, short", "subtle low soft impact, short", "quick light swipe, short",
       "small playful bone clack, a cartoon skull's jaw, short"]


def _attempts(out):
    log = Path(out) / "sent.jsonl"
    return [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []


def _send(out, path, payload, wait):
    """One attempt, logged first; returns the bytes or None. Not eleven._request: its 1.5 s wait for the
    response headers would fail a long generation after it was billed."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "sent.jsonl", "a") as log:
        log.write(json.dumps({"path": path, "body": payload}) + "\n")
    request = eleven._api(path, json.dumps(payload).encode())
    try:
        with eleven._open(request, wait) as response:
            if response.getcode() != 200:
                raise eleven.ElevenError(eleven._kind(response.getcode()), response.getcode())
            return eleven._read(response, time.monotonic() + wait)
    except eleven.urllib.error.HTTPError as exc:
        exc.close()
        print(f"{path}: failed {exc.code}")
    except eleven.ElevenError as exc:
        print(f"{path}: failed {exc.kind}")
    except Exception as exc:                                       # timeouts and network errors: still the one attempt
        print(f"{path}: failed {type(exc).__name__}")
    return None


def music(out):
    if any(a["path"].startswith("/v1/music") for a in _attempts(out)):
        sys.exit("music: already attempted once; no retry without the owner")
    audio = _send(out, "/v1/music?output_format=mp3_44100_128", MUSIC, 600)
    if audio:
        (Path(out) / "music.mp3").write_bytes(audio)
        print("music.mp3:", len(audio), "bytes")


def sfx(out):
    done = {a["body"]["text"] for a in _attempts(out) if a["path"].startswith("/v1/sound-generation")}
    for i, prompt in enumerate(SFX, 1):
        if prompt in done:
            continue
        audio = _send(out, "/v1/sound-generation?output_format=mp3_44100_128", {"text": prompt}, 120)
        if audio:
            (Path(out) / f"sfx-{i}.mp3").write_bytes(audio)
            print(f"sfx-{i}.mp3:", prompt)


def credits():
    raw, _ = eleven._request(eleven._api("/v1/user/subscription"), time.monotonic() + 10)
    sub = json.loads(raw)
    print("tier:", sub.get("tier"), "used:", sub.get("character_count"), "limit:", sub.get("character_limit"))


def _cfg():
    cfg = json.loads((Path.home() / ".config/nixi-companion/config.json").read_text())
    if cfg.get("eleven_key_file"):
        eleven.CFG["eleven_key_file"] = cfg["eleven_key_file"]


def _self_test():
    import socket
    import tempfile
    sent, fail = [], {}

    class Fake:
        def __init__(self, req):
            sent.append((req.full_url, json.loads(req.data)))
            what = fail.get(json.loads(req.data).get("text"))
            if what == "timeout":
                raise socket.timeout("timed out")
            self.code, self.headers, self._left = (503 if what == "503" else 200), {}, b"ID3fake"
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def getcode(self):
            return self.code
        def read(self, n):
            chunk, self._left = self._left[:n], self._left[n:]
            return chunk

    eleven.urlopen = lambda req, timeout=None: Fake(req)
    eleven._key = lambda: "test-key"
    with tempfile.TemporaryDirectory() as d:
        music(d)
        try:
            music(d)
            raise AssertionError("a second music request was allowed")
        except SystemExit:
            pass
        assert sent == [("https://api.elevenlabs.io/v1/music?output_format=mp3_44100_128", MUSIC)], sent
        assert (Path(d) / "music.mp3").exists()
    sent.clear()
    fail.update({SFX[1]: "timeout", SFX[3]: "503"})
    with tempfile.TemporaryDirectory() as d:
        sfx(d)
        sfx(d)                                                   # a rerun re-sends nothing, failed prompts included
        assert [b["text"] for _, b in sent] == SFX, sent         # each prompt exactly once, as written
        assert all(u == "https://api.elevenlabs.io/v1/sound-generation?output_format=mp3_44100_128" and b == {"text": b["text"]}
                   for u, b in sent), sent
        assert sorted(p.name for p in Path(d).glob("sfx-*.mp3")) == ["sfx-1.mp3", "sfx-3.mp3", "sfx-5.mp3", "sfx-6.mp3"]
        assert len(_attempts(d)) == 6
    print("music self-test ok: one music POST with the literal payload; six effect attempts, a timeout and a 503 each counted once")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--test"]:
        _self_test()
    elif args == ["--credits"]:
        _cfg()
        credits()
    elif len(args) == 2 and args[0] in ("--music", "--sfx"):
        _cfg()
        (music if args[0] == "--music" else sfx)(args[1])
    else:
        sys.exit(__doc__)
