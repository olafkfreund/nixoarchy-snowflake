---
status: draft
issue: 138
spec: spec/2026-11-30-138-wa-voice-notes.md
coders:
  1: claude   # manager: this task runs as a forked manager that cannot start a coder agent; the steps share one test file
  2: claude   # manager: safety-critical gating (lock, call, meeting, wake pause), easier to keep in one head
  3: claude   # manager: small page change bound to step 2's bus event
  4: claude   # manager: one Guide line
reviewers:
  - codex     # plan review (agent-team default)
  - codex     # diff review: a provider other than the implementer (Claude)
---

# Plan: play WhatsApp voice notes on Nixi

Decisions from the approved spec:

- A `wa_play` token is minted only for `kind == "audio"` messages in a direct `wa_thread`.
- `wa_play` checks the token, the direct jid and `wa_play_ok` (WhatsApp on, same boot, unlocked, same card, no
  meeting, no call) before and after the bridge download; the file goes to `<bridge run>/play` through `WA.fetch`
  (name regex, `O_NOFOLLOW`, regular file), is capped at 16 MB, and is always deleted.
- `WaVoice` plays one note: ffmpeg (`-t 600`) into `audio_player_cmd(24000)`, polls `wa_play_ok` every 0.2 s, kills
  both on failure or stop, unlinks the file, publishes `wa_voice` `playing: false`.
- While it plays, `Wake.should_run` is false; `/api/listen` stops it first; `wa_clear` stops it.
- `/api/wa/play` and `/api/wa/stop` need the click key. Page: **Play** / **Stop** with the trusted-pointer check.
- `wa.play`, `wa.stop` in en, nb, pl. Guide line 243 updated.

## Steps

1. `app/stages.py:509-513`: inside the media branch, when `msg.get("kind") == "audio"` and not
   `stage.get("is_group")`, mint `toks[t] = ("wa_play", {"jid": jid, "id": msg["id"]})` and `shown["play"] = t`.
   Test in `tests/test_whatsapp.py` next to `test_voice_note_card_has_download_without_filename` (`:415`): direct audio
   has `play`; a document has none; a group thread's audio has none.
   → verify: in `tests/`, `nix develop .. -c python3 -m unittest test_whatsapp`.
   Traps: none.

2. `app/server.py`:
   - after `wa_download` (`:8140-8162`): `wa_play_ok`, `wa_play`, `class WaVoice` as in the spec;
     `wa_play_ok` = `wa_live(gen, card) and Desk.locked() is False and not Ambient.meeting and not Ambient.phone_call
     and not Call.visible()`;
   - `Wake.should_run` (`:5019-5020`): `or WaVoice.playing()` in the first refusal;
   - `listen()` (`:11714`): `WaVoice.stop()` first;
   - `wa_clear` (`:7878`): `WaVoice.stop()`;
   - routes (`:10983`): add `/api/wa/play` (`wa_play(b.get("token"))`) and `/api/wa/stop` (`WaVoice.stop()`,
     `{"ok": True}`) to the click-key list.
   Tests (`tests/test_whatsapp.py`): `FakeWA.fetch` honours `dest_dir` (`:103-105`); `audio_player_cmd` and the
   ffmpeg path patched so nothing plays; cases: a group jid, a stale boot, `Desk.locked` true, `Ambient.meeting`,
   `Ambient.phone_call`, `Call.visible` each refuse and leave `dl/` and `play/` empty; a played note leaves `play/`
   empty and `fake.dest` (Downloads) absent; `Wake.should_run()` is false while `WaVoice.playing()`; `stop()` ends the
   thread; `/api/wa/play` without the click key is 403 (extend `test_click_endpoints_reject_missing_key`).
   → verify: `nix develop .. -c python3 -m unittest test_whatsapp` and
   `nix develop .. -c python3 -m unittest test_agent_approvals test_whatsapp`.
   Traps: tests never import server under the real HOME (#176) and use `nixi_env`; no real audio device is opened.

3. `app/static/index.html:3576-3587`: when `m.play`, a **Play** button (`pageLine('wa.play','Play')`) appended to
   `ab` before Download, trusted pointer only; click posts `/api/wa/play {token:m.play}`, then shows
   **Stop** (`wa.stop`) that posts `/api/wa/stop`; a `wa_voice` bus event with `playing:false` (wired where the page
   handles bus events) or a failed post resets it. `app/lang/en.json`, `nb.json`, `pl.json`: `wa.play`, `wa.stop`.
   `tests/stages_fit.mjs:734` fixture: one voice message with `play` and `download`.
   → verify: in `tests/`, `nix develop ..#ci -c python3 -m unittest test_stages_fit` (or the file that runs
   `stages_fit.mjs`), headless GPU-off Chromium only; the language test passes.
   Traps: never a GPU browser (memory: no GPU Chrome).

4. `docs/GUIDE.md:243`: replace the voice-note limit with: in a direct chat a voice message has **Play**; it plays
   on this computer only, is not saved or transcribed, he doesn't listen while it plays, and it stops when you lock,
   a call or meeting starts, or the card closes.
   → verify: read the rendered line.
   Traps: none.

## Tests

`test_whatsapp` alone and after `test_agent_approvals`; the stages fit test; the language tests. App code changes
under `app/`: read README "Working on it" and run the plugin sandbox tests if it requires them.

## Rollback

Revert the PR. No config or data migration.
