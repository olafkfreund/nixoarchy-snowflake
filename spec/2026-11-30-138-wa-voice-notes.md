---
status: approved
issue: 138
intent: intent/2026-11-30-138-wa-voice-notes.md
---

# Spec: play WhatsApp voice notes on Nixi

## Design

**Token.** `app/stages.py:509-513` already mints a `wa_download` token for each media message of a `wa_thread`. For a
message with `kind == "audio"` in a thread that is not a group (`stage.get("is_group")` false), it also mints a
`wa_play` token (`("wa_play", {"jid", "id"})`) and sets `shown["play"]`. Groups get no Play, like the other card
actions (`stages.py:499-500`).

**Server** (`app/server.py`, next to `wa_download` at `:8140`):

- `wa_play_ok(gen, card)`: `wa_live(gen, card)` (WhatsApp on, same bridge boot, not `Ambient.locked`, the same card
  still open, `:7922`) and `Desk.locked() is False` and not `Ambient.meeting` and not `Ambient.phone_call` and not
  `Call.visible()`.
- `wa_play(token)`: the token must be `wa_play` and its jid direct (`endswith(("@s.whatsapp.net", "@lid"))`, as
  `wa_draft` checks at `:8033`); `wa_play_ok` before and after `wa_call("download", jid, id)`. A stale result deletes
  the bridge file as `wa_download` does (`:8152-8154`). Then `WA.fetch(file, dest_dir=Path(WA.run) / "play")`: the
  same name regex, `O_NOFOLLOW` and regular-file checks (`app/whatsapp.py:199-208`), into a 0700 folder inside the
  bridge's run folder, never `~/Downloads`. A file over 16 MB is deleted and refused. Then `WaVoice.start(path, gen,
  card)` and `{"ok": True}`.
- `class WaVoice`: one note at a time. `start` stops any note already playing and runs a thread:
  `ffmpeg -nostdin -loglevel error -t 600 -i <path> -ac 1 -ar 24000 -f s16le pipe:1` piped into
  `audio_player_cmd(24000)` (`:6085`), both with `pdeathsig_preexec`. Every 0.2 s it checks `wa_play_ok`; if that
  fails, or `stop()` was called, both processes are killed. In `finally` the file is unlinked and
  `BUS.pub(t="wa_voice", playing=False)` tells the page. No ffmpeg or no player: refused before playing, file deleted.
- `WaVoice.playing()` is true from `start` until the thread ends. `Wake.should_run` (`:5019`) returns false while it
  is playing: the wake word, barge-in and follow-up listen nothing. `/api/listen` (`:11714`, push-to-talk and the
  listen button) calls `WaVoice.stop()` first, so your voice wins and the mic never records the note.
- `wa_clear` (WhatsApp off, a new boot, `:7878`) calls `WaVoice.stop()`.
- Routes: `/api/wa/play` and `/api/wa/stop` join the click-key list at `:10983` (403 without `X-Nixi-Click`).

**Page** (`app/static/index.html:3576-3587`): a message with `m.play` gets a **Play** button next to **Download**,
with the same trusted-pointer check. While playing it reads **Stop** and posts `/api/wa/stop`; the `wa_voice` bus
event or a failed post turns it back to **Play**.

**Language**: `wa.play` and `wa.stop` in `app/lang/en.json`, `nb.json`, `pl.json`.

**Guide** (`docs/GUIDE.md:243`): voice notes have **Play** in direct chats; they play on this computer only, are
never saved or transcribed, and stop when you lock, a call or meeting starts, or the card closes; he does not listen
while one plays.

## Alternatives rejected

- Play in the page (`<audio>`): depends on WebKitGTK's GStreamer Opus support, and the file would have to be served
  over HTTP.
- Hold `Listen.lock` while playing to pause the wake word: the call and lock handlers would then stop a stale
  `Listen.current`.
- Group chats: the v1 card actions are direct only; out of scope.

## Risks

- The note plays aloud: it never starts while locked, in a call or a meeting, and stops when any of those begin.
- Untrusted audio is decoded by ffmpeg: size and time caps; ffmpeg runs without a shell, on a file name we chose.
- Nixi might speak over a note: harmless, not handled.

## Verification

`tests/test_whatsapp.py`: Play token only for direct audio; `wa_play` refuses a group jid, a stale boot, a lock, a
call and a meeting, and deletes the file; a played note's file is gone afterwards and nothing lands in Downloads;
`Wake.should_run` is false while playing; the click key is required. `tests/stages_fit.mjs` still passes with a Play
button in the fixture.
