---
status: draft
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
  - tests/test_meetingai.py           # only if the allow-list test pins the old list
  - docs/GUIDE.md
  - README.md
dependencies: []
---

# Plan: quiet in meetings, calls and MeetingAI recordings

The approved spec's decisions are summarised below, so this plan can be followed without opening the intent or the
spec. Line numbers are against `origin/main` c58f53c.

**Decisions**

- **One input.** `Ambient.sense()` (`app/server.py:2817-2825`) sets `meeting` from four sources, with **no
  `proactive` gate**:
  1. `$XDG_RUNTIME_DIR/meeting-mode.json`, `"active": true`, honoured only while its `pid` is alive
     (`os.kill(pid, 0)`). The legacy `~/.local/state/meeting-mode/active` file is still honoured.
  2. `Ambient.recording`, the cached MeetingAI flag.
  3. `calendar_meeting_now(now) is not None` (`:10473`). It already requires `ambient_calendar` and spans one minute
     before the start to the end.
  4. `Ambient.phone_call` stays separate, set by `phone_call_sync` (`:10368`).
- **`Ambient.quiet`** is `"call"` if `phone_call`, else `"recording"`, else `"meeting"`, else `None`. It is added to
  `situation()` (`:2814`). `Ambient.meeting` stays a bool, so every existing reader is unchanged.
- **Fail quiet.** A source that can't be read counts as false for that source only.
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
  - It also clears `spoken` on every pending `Nudge` (`Nudge.pending` values are `(text, spoken, deadline, ...)`;
    `:3533`), so nothing held back is spoken afterwards.
- **Server gates** (`quiet()` = `Ambient.meeting or Ambient.phone_call`):
  - **`Speaker.say`** (`:6764`): when quiet, `BUS.pub(t="spk_skip", id=sid)` and return.
  - **The playback loop** (`:6964-7023`): drop an item when quiet.
  - **`/api/say`** (`:12336-12342`): the `follow: false`-only condition goes, because `Speaker.say` gates.
  - **`/api/tts`** (`:12296`): when quiet, return `409 {"error":"quiet","reason":Ambient.quiet}`.
  - **`phone_may_announce()`** (`:10384`): add `and not Ambient.phone_call`.
  - **`notify()`** (`:1958`): when quiet, add `-h boolean:suppress-sound:true`.
- **Page gates** (`quietSound()` = `SIT.meeting||SIT.phone_call||!!SIT.quiet`):
  - The first line of `sfx()` (`index.html:3413`), `enqueue()` (`:3301`) and `previewEleven()` (`:6276`) returns
    early when quiet. `previewEleven` shows "Quiet during your meeting" instead.
  - A `situation` event whose `quiet` turns non-null calls `shush()` (`:3466`), as `phone_call` does at
    `:3658-3660`.
  - While `SIT.quiet` is set, `#chip` and `#barPill` show "Quiet: call", "Quiet: recording" or "Quiet: meeting".
- **Out of scope:** a manual quiet switch, PipeWire mic detection, muting the system audio, and music the user
  starts on purpose (`mpv`).

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 while meeting mode is active, no sound within 5 s | tests/test_meeting_quiet.py meeting-mode cases; desk check on p620 in a real call | pre-merge |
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
     - Add `Ambient.quiet` and `Ambient.recording` (class attributes near `:2387`), and put `quiet` in
       `situation()` (`:2814`).
     - Add a `meeting_mode_active()` helper: read the JSON, check the pid, keep the legacy file. Use it in `sense()`
       and in `phone_meeting_now()` (`:10478-10480`).
     - Add the MeetingAI poller thread, started beside `Ambient.start` (`:13569`).
   - New `tests/test_meeting_quiet.py`, under `nixi_env` with a temp HOME and `XDG_RUNTIME_DIR`, covering:
     - O1's file cases: `active` with a live pid; a dead pid, bad JSON and a missing file each count as not quiet;
       the legacy file still counts;
     - O2 with a fake `nixarchy-meetingai` on `PATH` printing `recording` true and false, exiting 1, and hanging
       past the budget;
     - O3 with an item in progress, with `ambient_calendar` on and off;
     - O5, all of the above with `proactive: false`;
     - the `quiet` precedence: call, then recording, then meeting.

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
     - `/api/say` with follow true and false gives `spk_skip` and an empty `Speaker.todo`;
     - `/api/tts` gives 409;
     - `Speaker.say` from the "Sorry." path, mail and the ring is dropped;
     - an item already queued at the edge never reaches the player (a stub);
     - `Wake.end_follow` is called on the edge;
     - `phone_may_announce()` is False during a call;
     - `notify` argv carries the hint;
     - O8: a nudge offered with `spoken=True` during quiet is delivered afterwards with `speak: false`.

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
     - `shush()` runs on the edge;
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

None yet.

## Evidence

## Review triage
