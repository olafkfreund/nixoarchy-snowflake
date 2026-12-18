---
status: approved
issue: 215
spec: spec/2026-12-18-215-meeting-quiet.md
coders:
  1: codex   # the owner asked for Codex and agy; another provider named
  2: codex   # same; it continues step 1's session (Deps: 1)
  3: agy     # the owner asked for Codex and agy; independent: the page test stubs situation events and needs no server step
  4: agy     # docs only
tiers:
  1: "heavy — privacy: what counts as quiet; a new poller thread; fail-quiet per signal"
  2: "heavy — privacy: every server sound path and the edge stop; a miss speaks into a recorded call"
  3: "heavy — privacy: every page sound path; a miss chimes into a call"
  4: "light — GUIDE and README text only"
reviewers:
  - codex (plan)    # agent-team default plan reviewer
  - claude (diff)   # agent-team diff reviewer: Codex and agy implement, so a third provider reviews
files:
  - plan/2026-12-18-215-meeting-quiet.md
  - app/server.py
  - app/meetingai.py
  - app/static/index.html
  - tests/test_meeting_quiet.py       # new
  - tests/meeting_quiet_fit.mjs       # new (pattern: tests/camera_fit.mjs)
  - tests/test_meeting_quiet_fit.py   # new (pattern: tests/test_camera_fit.py)
  - tests/test_meetingai.py           # the calendar-ongoing expectation changes (meeting now true)
  - tests/test_situation.py           # the legacy flag with proactive off now counts
  - tests/test_phone.py               # no ring announcement during a call
  - docs/GUIDE.md
  - README.md
dependencies: []
---

# Plan: quiet in meetings, calls and MeetingAI recordings

The approved spec's decisions are summarised below, so this plan can be followed without opening the intent or the
spec. Line numbers are against `origin/main` c58f53c.

**Decisions** (spec revision 2)

- **A dedicated quiet loop.** `Quiet.loop`, a daemon thread, runs `Quiet.poll_once()` every 1 s until the
  `Quiet.stop` Event is set. `poll_once()` does nothing slow; it reads only:
  - the meeting-mode file;
  - the cached `Ambient.recording`;
  - `Ambient.cal_items` in memory, through `calendar_meeting_now`;
  - `Ambient.phone_call`.

  It sets `Ambient.meeting` and `Ambient.quiet`, runs `quiet_edge()` on a `None` → reason change, and publishes
  `situation` on any change. `Ambient.sense()` stops setting `meeting` (`:2825`, `:2951`), so a stalled calendar
  fetch or `playerctl` cannot delay quiet.
- **One input.** `meeting` comes from four sources, with **no `proactive` gate**:
  1. `$XDG_RUNTIME_DIR/meeting-mode.json` with `"active": true`. It counts only when all of these hold: `pid` is an
     int greater than 1 and not a bool; `os.kill(pid, 0)` succeeds; and `/proc/<pid>/cmdline` contains `quickshell`
     or `qs`. The legacy `~/.local/state/meeting-mode/active` file is still honoured.
  2. `Ambient.recording`, the cached MeetingAI flag.
  3. `calendar_meeting_now(now) is not None` (`:10473`). It already requires `ambient_calendar` and spans one minute
     before the start to the end.
  4. `Ambient.phone_call` stays separate, set by `phone_call_sync` (`:10368`).
- **`Ambient.quiet`** is `"call"` if `phone_call`, else `"recording"`, else `"meeting"`, else `None`. It is added to
  `situation()` (`:2814`). `Ambient.meeting` stays a bool, so every existing reader is unchanged.
- **Fail quiet.** A source that can't be read counts as false for that source only. An invalid meeting-mode file
  never masks a recording or a calendar meeting.
- **The digest keeps its old trigger.** `Ambient.digest_meeting_now` is `proactive` and (the legacy flag or a
  calendar item a minute away), computed in `sense()`. It replaces `meeting` at the digest's own reads (`:2827` and
  `finish_digest`'s caller near `:2957`; the skip at `:4249`).
- **`phone_meeting_now()`** (`:10478-10480`) uses the same meeting-mode reader.
- **MeetingAI.**
  - `app/meetingai.py` gets `recording()`. It calls `_read("state.get")` after `state.get` is added to the
    allow-list (`:19-21`). It returns `True` only for `data.recording is True`; any error is `False`.
  - A daemon thread started beside `Ambient.start` (`:13569`), only when `shutil.which("nixarchy-meetingai")`, polls
    it every 3 s into `Ambient.recording`. `sense()` never runs the subprocess.
- **The edge.**
  - `quiet_edge()` holds the three stop calls now inside `phone_call_sync` (`:10375-10379`): `Speaker.stop()`,
    `Wake.end_follow("cancel")` and stopping a live `Listen`. Both `phone_call_sync` and `sense()` call it when
    `quiet` goes from `None` to a reason.
  - It also clears `spoken` on every pending `Nudge` (`Nudge.pending` values are `(text, spoken, deadline, peer)`;
    `:3349`). `Nudge.offer` (`:3345`) stores `spoken=False` while quiet. Either way nothing held back is spoken
    afterwards.
- **Server gates** (`quiet()` = `Ambient.meeting or Ambient.phone_call`):
  - **`Speaker.say`** (`:6764`): when quiet, `BUS.pub(t="spk_skip", id=sid)` and return.
  - **The playback loop** (`:6964-7023`): check quiet when an item is popped, again after the floor wait and before
    the player opens, and before every PCM chunk `_write` (`:6924`). A dropped item releases the floor.
  - **`/api/say`** (`:12336-12342`): the `follow: false`-only condition goes, because `Speaker.say` gates.
  - **`/api/tts`** (`:12296`): check before synthesis and after it. When quiet, return
    `409 {"error":"quiet","reason":Ambient.quiet}`.
  - **`phone_may_announce()`** (`:10384`): add `and not Ambient.phone_call`.
  - **`notify()`** (`:1958`): when quiet, add `-h boolean:suppress-sound:true`.
- **Page gates** (`quietSound()` = `SIT.meeting||SIT.phone_call||!!SIT.quiet`):
  - **`sfx()`** (`index.html:3413`) returns early when quiet. It also tracks its scheduled nodes in a set.
  - **`enqueue()`** (`:3301`): quiet joins the mute branch, `if(muted||quietSound()||...)`, which still shows the
    caption through `karaNow`. Never an early return before it.
  - **`previewEleven()`** (`:6276`) returns early with "Quiet during your meeting". A preview token is checked
    after the fetch and blob, before `play()`.
  - **The edge** (a `situation` event whose `quiet` turns non-null, beside `:3658-3660`): `shush()`, then pause
    `prevAudio` and bump the preview token, then stop every scheduled `sfx` node.
  - **The queues:** items arriving in `agentQ`, `nudgeQ` (`:3832`) or `notifyQ` (`:3875`) while quiet are stamped
    `quiet: true`, and the items already queued are stamped on the edge. A stamped item drains as text only, with no
    `enqueue` and no `sfx`.
  - While `SIT.quiet` is set, `#chip` and `#barPill` show "Quiet: call", "Quiet: recording" or "Quiet: meeting".
- **Out of scope:** a manual quiet switch, PipeWire mic detection, muting the system audio, and music the user
  starts on purpose (`mpv`).

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 while meeting mode is active, no sound within 5 s | tests/test_meeting_quiet.py meeting-mode cases and a poll_once with sense() stalled | pre-merge |
| O2 while MeetingAI records, paused or not, no sound | tests/test_meeting_quiet.py fake nixarchy-meetingai cases | pre-merge |
| O3 while a calendar meeting is in progress, no sound | tests/test_meeting_quiet.py calendar cases | pre-merge |
| O4 during a phone or HFP call, no sound; no ring announcement during a meeting or recording | tests/test_meeting_quiet.py call cases | pre-merge |
| O5 quiet whether or not the Desktop companion opt-in is on | tests/test_meeting_quiet.py proactive-false cases | pre-merge |
| O6 speech playing or queued at the edge stops at once | tests/test_meeting_quiet.py edge cases; tests/test_meeting_quiet_fit.py shush on situation | pre-merge |
| O7 everything still appears as text, and the page shows why he is quiet | tests/test_meeting_quiet_fit.py | pre-merge |
| O8 nothing held back is replayed afterwards | tests/test_meeting_quiet.py nudge case | pre-merge |

The p620 desk check for O1 (a real call and a real MeetingAI recording) is post-merge step 2.

## Steps

1. **Detection.**
   - `app/meetingai.py:19-21`: add `state.get` to the allow-list, and add `recording()`.
   - `app/server.py`:
     - `Ambient.sense()` (`:2817-2825`): compute `meeting` from the four sources, without `proactive`.
     - Add `Ambient.quiet`, `Ambient.recording` and `Ambient.digest_meeting_now` (class attributes near `:2387`), and
       put `quiet` in `situation()` (`:2814`).
     - Add the `Quiet` class: `poll_once()`, `loop()` and a `stop` Event. Start it beside `Ambient.start`
       (`:13569`). `sense()` stops setting `meeting` and sets `digest_meeting_now` instead, and the digest reads use
       it.
     - Add a `meeting_mode_active()` helper: read the JSON, check the pid, keep the legacy file. Use it in `sense()`
       and in `phone_meeting_now()` (`:10478-10480`).
     - Add the MeetingAI poller: `Quiet.poll_recording_once()`, plus a thread that runs it every 3 s until
       `Quiet.stop` is set, started only when `shutil.which("nixarchy-meetingai")`. It logs once when the binary is
       missing.
   - New `tests/test_meeting_quiet.py`, under `nixi_env` with a temp HOME and `XDG_RUNTIME_DIR`, covering:
     - O1's file cases: `active` with a live pid; a dead pid, bad JSON and a missing file each count as not quiet;
       the legacy file still counts;
     - O2 with a fake `nixarchy-meetingai` on `PATH` printing the real envelope `{"ok":true,"data":{"recording":
       true}}` and `false`, exiting 1, and hanging past the budget. Drive true → hang → true through
       `poll_recording_once()`: the hung child is killed, and the flag recovers;
     - O1's bound: with `Ambient.sense` patched to block, `Quiet.poll_once()` still sets quiet;
     - pid validation: `pid` of `true`, `0`, `1`, a dead pid, and a live pid whose cmdline isn't Quickshell. Each
       counts as false, and an invalid file does not mask a recording;
     - the digest: with `meetingai_on` and a MeetingAI recording but `proactive` off, `digest_meeting_now` stays
       false, and an ordinary notification body reaches `BUS`;
     - O3 with an item in progress, with `ambient_calendar` on and off;
     - O5, all of the above with `proactive: false`;
     - the `quiet` precedence: call, then recording, then meeting.

   - Update the expectations that change on purpose:
     - `tests/test_situation.py:66`: the legacy flag now counts with `proactive` off. Use `cal_items` for its
       calendar case.
     - `tests/test_meetingai.py:80`: an ongoing calendar event now makes `meeting` true.
     - Each changed assertion gets a one-line comment naming #215.

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet.py test_meetingai.py
   test_situation.py test_ambient_senses.py`.
   Red first: the new tests fail on the unchanged code.
   Deps: none
   Traps:
   - Never import `server` under the real HOME. Use `nixi_env`; XDG_RUNTIME_DIR reaches the live voice lock.
   - The p620 runtime dir has a real `meeting-mode.json` and MeetingAI socket. Tests must use their own temp
     `XDG_RUNTIME_DIR` and a fake binary first on `PATH`.
   - A test's fake is bound at setUp. Replace the module attribute directly.
   - Never use `unittest discover`.
   Skills: none

2. **Server gates and the edge.**
   - Factor `quiet_edge()` out of `phone_call_sync` (`:10368-10380`), and call it from `sense()` on the `None` →
     reason edge. It also clears `spoken` in the pending `Nudge` items.
   - Gate `Speaker.say` (`:6764`) and the playback loop (`:6964-7023`).
   - Simplify the `/api/say` condition (`:12339`).
   - Gate `/api/tts` (`:12296`) with a 409.
   - Add `not Ambient.phone_call` to `phone_may_announce` (`:10384`).
   - Add the suppress-sound hint to `notify` (`:1958`).
   - Extend `tests/test_meeting_quiet.py`:
     - `/api/say` with a fake working engine, compared both ways: with quiet off, `follow: true` queues; with quiet
       on, `follow: true` gives `spk_skip` and an empty `Speaker.todo`;
     - `/api/tts` gives 409 when quiet at entry, and when quiet starts during a synthesis delayed across the edge;
     - the player race: pause the player after it pops an item, start quiet while it waits for the floor, then
       release it. Assert 0 PCM bytes written and the floor released. An active local stream stops within one
       chunk;
     - `Speaker.say` from the "Sorry." path, mail and the ring is dropped;
     - an item already queued at the edge never reaches the player (a stub);
     - `Wake.end_follow` is called on the edge;
     - `phone_may_announce()` is False during a call;
     - `notify` argv carries the hint;
     - O8, both orders: a nudge offered before the edge, and one offered during quiet, are each delivered afterwards
       with `speak: false`.
   - Update `tests/test_phone.py:770`: no ring announcement during a call, with a comment naming #215.

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet.py test_quiet_speech.py
   test_call.py test_phone.py test_nudge.py test_agent_voice.py test_floor.py test_beat.py`.
   Red first: the new step-2 tests fail before the gates.
   Deps: 1
   Traps:
   - `phone_on_call`'s docstring says the ring is "the one speech the call quiet lets through". Update it.
   - Nothing may drop text: only sound. The `BUS` text events are unchanged.
   - Same test traps as step 1.
   Skills: none

3. **Page gates and the indicator.** In `app/static/index.html`:
   - Add `quietSound()`, and make it the first check in `sfx()` (`:3413`), `enqueue()` (`:3301`) and
     `previewEleven()` (`:6276`).
   - Call `shush()` when `situation.quiet` turns non-null (`:3658-3660`).
   - Show the chip and bar-pill label while `SIT.quiet` is set.
   - New `tests/meeting_quiet_fit.mjs` and `tests/test_meeting_quiet_fit.py`, patterned on `camera_fit.mjs` and
     `test_camera_fit.py`, with a headless `--disable-gpu` browser and a stubbed `AudioContext`, `Audio` and `fetch`:
     - with a `situation` event `{meeting: true, quiet: "meeting"}`: `sfx('wake')`, `sfx('ok')` and `sfx('remind')`
       make no oscillator or buffer start; `enqueue('hello')` makes no `/api/tts` or `/api/say` fetch, and the reply
       text still renders through `send()`'s path; `previewEleven` makes no `Audio.play`;
     - on the edge, `shush()` runs, a playing preview is paused, and a preview whose fetch resolves after the edge
       never plays;
     - a scheduled `sfx` node is stopped at the edge;
     - a captioned `enqueue(text,{cap:true})` during quiet still shows its words through `karaNow`;
     - a notification and an agent summary that arrive during quiet, and one queued before the edge, each drain
       after quiet ends as text with no sound;
     - the chip shows "Quiet: meeting", then "Quiet: recording" and "Quiet: call" for the other reasons;
     - after `{quiet: null}`, `sfx('ok')` plays again.

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet_fit.py
   test_settings_fit.py`.
   Red first: the fit test fails on the unchanged page.
   Deps: none (stubbed events)
   Traps:
   - Never use a visible Chrome or the GPU.
   - `test_settings_fit.py` was flaky once in CI; rerun it once before blaming the change.
   - Do not edit `app/server.py`: step 1 is under way in parallel.
   Skills: none

4. **Docs.**
   - `docs/GUIDE.md`: a "Quiet in meetings and calls" section. It covers the four signals, that only sound stops
     (text stays), the chip, the wake word pausing while push-to-talk still works, nothing replayed afterwards, and
     meeting mode's hand-on toggle for a meeting nothing detects.
   - `README.md`: one line.

   → verify by reading the sections back; there is no test.
   Deps: 1, 2, 3
   Traps: none
   Skills: none

## Post-merge

1. Ship in the next nixos_config bump. Deploying to p620 needs the owner's OK.
2. Desk check on p620:
   - During a real Teams or Zoom call with meeting mode on, ask by push-to-talk. The reply comes in text, with no
     voice and no chime, and the chip says "Quiet: meeting".
   - Repeat during a MeetingAI recording: "Quiet: recording".
   - After the call ends, a new event speaks again, and nothing from the call is replayed.

## Tests

- The step commands above.
- The full suite through the CI runner, with the three slow character files run on their own with `--deadline 1800`
  (README "Working on it").
- No plugin sandbox change, so the sandbox tests are not needed.

## Rollback

Revert the merge commit. Nothing is stored; quiet is computed from live signals.

## Deviations

- Step 3: agy's fit test called a new `onSituation` directly, so its red run only showed the function missing. The manager drove the events through the existing `onEvent({t:'situation'})` instead, which makes the test fail on the old page for the real reason.

- Step 1: Codex matched the producer's process name against an exact list. On p620 Quickshell runs as `.quickshell-wrapped_`, which that list rejects, so meeting mode would never have counted. The manager changed the check to "contains `quickshell`" (as the plan says) and added that name to the test.
- Step 2: Codex also updated the Flux reconnect ring test in tests/test_phone.py (a ring during a call stays silent, and its callback stays deduplicated), and made `Nudge.lock` an RLock held at every `Nudge.pending` write, so the edge's flag clear cannot race the Ambient thread.
- Step 4: the manager also updated three older GUIDE lines (the quiet list, and the tie row in Settings and in the config table) that described the narrower old meeting signal.
- Review fixes (claude-diff r1): MeetingAI's recording flag now holds through two failed or unknown polls, and an explicit `false` still ends it at once. This changes the spec's "a failed read is false" for this one signal: a single slow reply must not end quiet mid-recording. `meetingai.recording()` returns `None` when the state is unknown. While quiet, short chip messages (errors, refusals, attention) still show for their few seconds; then the Quiet label comes back (claude-diff r2 F1). The bar pill keeps the label throughout. The "sense blocked" test now runs the real calendar fetch path.
- Ring (owner decision on claude-diff r1 F1/F2, "announce only if free"): a phone that is only ringing no longer counts as a call (`phone_call_in_progress()`: a Flux call that is not plain ringing or is waiting, or an HFP call that is neither incoming nor disconnected). So a ring is announced and its tone plays when you're free. In a meeting, a recording or an answered call, both stay silent, and a playing ring tone stops when quiet starts. Codex also updated tests/test_call.py for this.
- Codex PR review P2: workChip's quiet branch ran before its chipT guard, so a short chip message was still cut; the branch now sits after the guard.

## Evidence

- 1: tests/test_meeting_quiet.py
- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet.py test_meetingai.py test_situation.py test_ambient_senses.py test_phone.py test_call.py test_nudge.py test_quiet_speech.py` → 8/8 files passed
- 1 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet.py` (the new test on 522b96d's server) → FAILED (errors=18)
- O1: tests/test_meeting_quiet.py
- O2: tests/test_meeting_quiet.py
- O3: tests/test_meeting_quiet.py
- O5: tests/test_meeting_quiet.py
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet.py test_quiet_speech.py test_call.py test_phone.py test_nudge.py test_agent_voice.py test_floor.py test_beat.py test_meetingai.py test_situation.py test_ambient_senses.py test_meeting_quiet_fit.py` → 12/12 files passed
- 2 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet.py` (the new test on c7f10ba's server) → FAILED (failures=11)
- O4: tests/test_meeting_quiet.py
- O6: tests/test_meeting_quiet.py
- O8: tests/test_meeting_quiet.py
- 4: docs/GUIDE.md
- 3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet_fit.py test_settings_fit.py` → 2/2 files passed (after the Codex PR P2 fix)
- 3 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet_fit.py` (the P2 test on 92deb51's page) → FAIL 1 (a short chip message still shows during quiet)
- 3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet_fit.py` → ok (after the claude-diff r2 F1 fix)
- 3 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet_fit.py` (the r2 test on 201f3b5's page) → FAIL 2 (attention text and a short chip message hidden during quiet)
- O4: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet.py test_meeting_quiet_fit.py test_quiet_speech.py test_call.py test_phone.py test_nudge.py test_agent_voice.py test_floor.py test_beat.py test_meetingai.py test_situation.py test_ambient_senses.py` → 12/12 files passed (after the ring change)
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet.py test_meeting_quiet_fit.py test_quiet_speech.py test_call.py test_phone.py test_nudge.py test_agent_voice.py test_floor.py test_beat.py test_meetingai.py test_situation.py test_ambient_senses.py test_settings_fit.py` → 13/13 files passed (after the claude-diff r1 fixes)
- 2 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet.py test_meeting_quiet_fit.py` (the r1 tests on ec8523f) → FAILED (failures=5, errors=2); FAIL 3 (chip cases)
- 3: 1f1d0cd
- 3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet_fit.py test_settings_fit.py` → 2/2 files passed
- 3 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet_fit.py` (the new test on e47daf4's page) → FAIL 13 (sfx, enqueue, preview, chip, edge and queue cases)
- O7: tests/test_meeting_quiet_fit.py

## Review triage

- codex-plan r1: 9 findings
- codex-plan r1 F1 [blocker] the 5 s bound fails, because quiet sits inside a slow sense() loop => fixed (spec r2: a dedicated Quiet loop; step 1 stalled-sense test; Done-when O1 no longer lists the post-merge desk check)
- codex-plan r1 F2 [blocker] an enqueue early return drops captions, and the widened meeting starts the digest => fixed (spec r2: quiet joins the mute branch; digest_meeting_now keeps the old trigger; tests in steps 1 and 3)
- codex-plan r1 F3 [blocker] the page edge leaves the preview and scheduled sfx alive => fixed (spec r2: preview token, prevAudio paused, sfx nodes tracked and stopped; step 3 tests)
- codex-plan r1 F4 [blocker] one clear at the edge cannot deliver O8 (offers during quiet, page queues) => fixed (spec r2: Nudge.offer stamps silent while quiet; page queue items stamped; tests for both orders)
- codex-plan r1 F5 the playback test can pass without the race, and /api/tts is checked only at entry => fixed (checks at pop, after the floor wait and per chunk; /api/tts before and after synthesis; race tests in step 2)
- codex-plan r1 F6 three existing tests pin the old behaviour => fixed (test_situation, test_meetingai and test_phone are in files and steps)
- codex-plan r1 F7 the poller has no lifetime or recovery check; the deployed PATH is unverified => fixed (Quiet.stop and poll_recording_once; a true-hang-true test; the PATH risk in spec r2, logged once and checked at the desk)
- codex-plan r1 F8 pid liveness is partial => fixed (int > 1, not a bool, live, Quickshell cmdline; meeting mode stopping while its shell survives is an accepted risk in spec r2)
- codex-plan r1 F9 the launcher's notify-send bypasses notify() => rejected: a rare startup-failure popup, shown before the server can know the quiet state (spec r2 Risks)
- claude-diff r1: 9 findings
- claude-diff r1 F1 phone_may_announce's quiet() gate blocks every ring announcement, because a ringing phone already counts as phone_call => fixed (owner chose "announce only if free", O4: ring announced unless in a meeting, a recording or an answered call)
- claude-diff r1 F2 the Ring tone ignores phone_call, so call waiting rings during a call => fixed (same owner decision: the tone is silent during a meeting, a recording or an answered call)
- claude-diff r1 F3 Quiet.loop has no try/except; one exception ends quiet detection => fixed (loops log and continue; test)
- claude-diff r1 F4 one failed MeetingAI poll ends quiet mid-recording => fixed (the last true holds through two failed polls; an explicit false ends it at once)
- claude-diff r1 F5 a call starting during meeting quiet no longer stops a live Listen => fixed (the call edge always stops Listen and the wake follow)
- claude-diff r1 F6 text deferred during quiet can expire (agent summaries 120 s, nudges 600 s) now that meeting is wider => deferred: #216
- claude-diff r1 F7 fit test case 5 passes without the fix => fixed (rewritten through onEvent; shown failing without the ev.quiet checks)
- claude-diff r1 F8 the sense-blocked test cannot fail => fixed (replaced or removed; see Deviations)
- claude-diff r1 F9 agent-work chip writes wipe the Quiet label => fixed (quietIndicator re-applied; fit test)
- claude-diff r2: 3 findings
- claude-diff r2 F1 tick() calling quietIndicator() hides every short chip message, errors included, during quiet => fixed (tick owns the chip for its timeout; workChip puts the label back; fit test)
- claude-diff r2 F2 deferred text expiring during long quiet (r1 F6) => deferred: #216
- claude-diff r2 F3 while a phone only rings, other speech can start and the ring tone waits for Speaker.idle() => rejected: the owner's "announce only if free" treats a ringing phone as free. Unlike before #215, the ring no longer cuts speech already playing, so the tone can wait for it to finish; raised with the owner in the PR
