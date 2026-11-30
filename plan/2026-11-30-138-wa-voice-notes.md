---
status: approved
issue: 138
spec: spec/2026-11-30-138-wa-voice-notes.md
coders:
  1: claude   # manager: this task runs as a forked manager that cannot start a coder agent; the steps share one test file
  2: claude   # manager: safety-critical gating (lock, call, meeting, wake and push-to-talk handoff), kept in one head
  3: claude   # manager: small page change bound to step 2's bus event
  4: claude   # manager: one Guide line
reviewers:
  - codex     # plan review (agent-team default)
  - codex     # diff review: a provider other than the implementer (Claude)
---

# Plan: play WhatsApp voice notes on Nixi

Decisions from the approved spec, as refined by the plan review (see Review):

- A `wa_play` token is minted only for `kind == "audio"` messages in a direct `wa_thread`, and it carries the card id
  it was issued on.
- `wa_play` needs that card to be the current **and visible** stage, a direct jid, and `wa_play_ok`: WhatsApp on, same
  boot, `Ambient.locked` false, `Desk.locked() is False`, and none of `Ambient.meeting`, `phone_meeting_now()`,
  `Ambient.phone_call`, `Phone.call_active`, `Hfp.any_call()`, `Call.visible()` (the same set `wa_show_pending` uses,
  `app/server.py:8242`), and the mic not in use (`Listen.lock` free).
- The file goes to `<bridge run>/play` through `WA.fetch(..., limit=16 MB)`: name regex, `O_NOFOLLOW`, regular file,
  and a bounded copy (over the limit: nothing kept, source unlinked). Always deleted afterwards; leftovers swept at
  start like `stage/`.
- `WaVoice` owns playback with a generation number. Each accepted Play takes a new generation; Stop, `wa_clear`,
  `/api/listen` and a newer Play bump it. A request launches audio only if its generation is still current, under
  `WaVoice.lock`, after a last `wa_play_ok` check. ffmpeg (`-t 600`) pipes into `audio_player_cmd(24000)`; the
  worker polls every 0.2 s and kills and reaps both children on stop or a failed check; `finally` unlinks the file
  and publishes `wa_voice` with `playing: false` and its `id`.
- The note can't reach Nixi: `Wake.should_run` is false while playing, and `Wake.check` drops any capture that
  overlaps playback (`WaVoice.overlaps(started)`, next to the `FLOOR.floor_overlaps` check at `:5123`), so a
  wake utterance already in progress is never transcribed. `/api/listen` takes `Listen.lock`, then stops playback and
  waits for the worker to exit before it opens the mic; Play refuses while `Listen.lock` is held.
- `/api/wa/play` and `/api/wa/stop` need the click key. Page: **Play** / **Stop** with the trusted-pointer check; the
  play response and the bus event carry an `id`, and stale events are ignored.
- `wa.play`, `wa.stop` in en, nb, pl. Guide line 243 updated.

## Steps

1. `app/stages.py:509-514`: in the media branch, when `msg.get("kind") == "audio"` and not `stage.get("is_group")`,
   mint `toks[t] = ("wa_play", {"jid": jid, "id": msg["id"], "card": stage.get("card")})` and `shown["play"] = t`.
   Test in `tests/test_whatsapp.py` next to `test_voice_note_card_has_download_without_filename` (`:415`): direct audio
   has `play`; a document has none; a group thread's audio has none.
   → verify: in `tests/`, `nix develop .. -c python3 -m unittest test_whatsapp`.
   Traps: none.

2. `app/whatsapp.py` `fetch` (`:195-240`): optional `limit`; with it, refuse when `fstat` size is over the limit and
   copy at most `limit + 1` bytes, raising `ValueError` if more came (the existing `finally` unlinks the source, the
   existing except removes the partial copy).
   `app/server.py`:
   - after `wa_download` (`:8140-8162`): `wa_play_ok(gen, card)`, `wa_play(token)`, `class WaVoice` as above;
   - `Wake.should_run` (`:5019-5020`): `or WaVoice.playing()` in the first refusal; `Wake.check` (`:5123`):
     `or WaVoice.overlaps(started)`;
   - `listen()` (`:11714`): after `Listen.lock` is acquired, `WaVoice.stop(wait=True)`;
   - `wa_clear` (`:7878`): `WaVoice.stop()`;
   - `wa_start_cleanup` (`:8441`): also unlink every file in `play/`;
   - routes (`:10983`): `/api/wa/play` (`wa_play(b.get("token"))`) and `/api/wa/stop` (`WaVoice.stop()`,
     `{"ok": True}`) in the click-key list.
   Tests (`tests/test_whatsapp.py`): `FakeWA.fetch` honours `dest_dir` and `limit` and `FakeWA.download` writes a new
   name per call (`:98-105`); ffmpeg and the player are replaced by a harmless long-running command so nothing
   plays. Cases: a group jid, a stale boot, a closed, replaced or hidden card, `Desk.locked`, `Ambient.meeting`,
   `phone_meeting_now`, `Ambient.phone_call`, `Phone.call_active`, `Hfp.any_call`, `Call.visible`, a held
   `Listen.lock` each refuse and leave `dl/` and `play/` empty; a lock during playback stops it; over 16 MB is
   refused; delayed A then B plays only B; delayed A then Stop plays nothing; a played note leaves `play/` empty and
   no Downloads folder; `Wake.should_run()` false and `Wake.overlaps` true while playing; a leftover in `play/` is
   swept by `wa_start_cleanup`; both routes are 403 without the click key (extend
   `test_click_endpoints_reject_missing_key`, `:428`).
   → verify: `nix develop .. -c python3 -m unittest test_whatsapp` and
   `nix develop .. -c python3 -m unittest test_agent_approvals test_whatsapp`.
   Traps: tests never import server under the real HOME (#176) and use `nixi_env`; no real audio device is opened.
   Accepted limit: `Desk.locked()` can take up to its socket timeout, so a stop on lock may take about a second;
   `Ambient.locked` is checked first.

3. `app/static/index.html:3576-3587`: when `m.play`, a **Play** button (`pageLine('wa.play','Play')`) in `ab` before
   Download, trusted pointer only; click posts `/api/wa/play {token:m.play}` and, on `ok`, shows **Stop**
   (`wa.stop`) bound to the returned `id`, which posts `/api/wa/stop`. In `onEvent` (beside `stage_close`,
   `:3151-3155`), `t==='wa_voice'` with `playing:false` and the same `id` turns it back to **Play**; a failed post
   does too. `app/lang/en.json`, `nb.json`, `pl.json`: `wa.play`, `wa.stop`.
   `tests/stages_fit.mjs`: the voice row (`:738`) gets `play`; the direct case's expected buttons
   (`:765-776`) become `Download,Play,Download`; the group case drops `play` from its voice row; trusted and
   synthetic Play clicks through the existing POST recorder (`:839`).
   → verify: in `tests/`, the test that runs `stages_fit.mjs` under `nix develop ..#ci`, headless GPU-off Chromium
   only; the language tests pass.
   Traps: never a GPU browser (memory: no GPU Chrome).

4. `docs/GUIDE.md:243`: replace the voice-note limit with: in a direct chat a voice message has **Play**; it plays on
   this computer only, is not saved or transcribed, he doesn't listen while it plays (push-to-talk stops it), and it
   stops when you lock, a call or meeting starts, or the card closes.
   → verify: read the line.
   Traps: none.

## Tests

`test_whatsapp` alone and after `test_agent_approvals`; the stages fit test; the language tests. App code changes
under `app/`: read README "Working on it" and run the plugin sandbox tests if it requires them.

## Review

Codex (gpt-6.2-astra) plan review, 2026-11-30, all findings checked against the code and folded in:

- Wake utterance in progress continues into playback (`server.py:5055`): confirmed; `Wake.check` now drops
  captures that overlap playback.
- Push-to-talk and Play overlap: confirmed (`listen()` holds `Listen.lock`, `:11716-11736`); Play refuses while it
  is held, `listen()` stops and waits for playback, generations stop a delayed Play.
- Call and meeting checks too narrow: confirmed against `wa_show_pending` (`:8242`); the same set is used.
- Token outlives its card / hidden card: confirmed (`wa_live(gen, None)` skips the card check, `STAGES.visible()`
  exists); the token carries its card and Play needs it current and visible.
- Stop and replacement ordering: confirmed; playback generations.
- 16 MB check after an unbounded copy; no `play/` sweep: confirmed (`whatsapp.py:224-238`, `server.py:8441-8446`);
  bounded copy and a startup sweep.
- Stale `playing:false` events: confirmed; events carry an id.
- Fixture assertions and line refs: confirmed; step 3 lists them; `/api/listen` dispatch is `:11116`, handler
  `:11714`.

Deviation in step 3: the `id` in the play response and the `wa_voice` event is the playback generation, not the
message id, so playing the same note twice never confuses an old end event with the new play.

Codex (gpt-6.2-astra) diff review, 2026-11-30, all six findings checked and fixed in the same commit as this note:

- ffmpeg probed the note with every format and protocol (a playlist could open other files): confirmed; the note is
  fed on stdin with `-protocol_whitelist pipe` and `-format_whitelist ogg,mp3,mov,aac,wav,matroska,flac`, and a
  playlist is refused (checked by hand with ffmpeg).
- `join(5)` could time out and the mic open over a live note: confirmed; `stop(wait=True)` reports whether playback
  really ended, `/api/listen` answers "mic busy" when not, and a new Play refuses while the old worker lives.
- The 16 MB cap applied only after the bridge downloaded the media: confirmed; no Play token is minted for a note whose
  known size is over `stages.PLAY_MAX`; an unknown size still meets the bounded fetch.
- No ffmpeg or player looked like a successful play: confirmed; `wa_play` refuses before downloading.
- A failed Stop post reset the button: confirmed; it resets only when the server took the Stop.
- A note ending while the event stream was away left Stop showing: confirmed; `/api/events` sends a `wa_voice`
  snapshot on connect, as it does for the handset.

CI on the PR, 2026-11-30: `tests/test_call.py` `test_sse_current_is_gated` lists the exact events a new page gets;
the reconnect `wa_voice` event (diff review fix) is now in that list. The `flux_id` check still looks at the `call`
event. Fixed by the manager in the same commit as this note.

## Rollback

Revert the PR. No config or data migration.
