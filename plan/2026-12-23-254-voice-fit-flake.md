---
status: approved
issue: 254
tiers:
  1: "light — one test file, one wrapper of about 12 lines replaced, checked by the test itself and a 20-run loop"
reviewers:
  - codex (plan)    # agent-team default: not obtained (codex quota exhausted); see Review triage
  - claude (plan)   # stand-in for the plan review: a fresh Opus reviewer, read-only
  - codex (diff)    # fresh read of the finished diff by a provider other than the implementer
  - claude (diff)   # second diff read, fresh Opus reviewer, read-only
files:
  - plan/2026-12-23-254-voice-fit-flake.md
  - tests/voice_fit.mjs
dependencies: []
---

# Plan: voice_fit Polski chip flake (#254): stop the first language click reaching the real server

## Why

`test_voice_fit` fails now and then in CI with two checks together: `tests/voice_fit.mjs:592` (the
Polski chip never turned on, message `[{"language":"pl"}]`, so the post was recorded) and `:593` (the
status line holds `No module named 'faster_whisper'` instead of "Switching to Polski").

One cause. The first Polski click in the test (`voice_fit.mjs:322-337`) wraps `fetch` but still
forwards `/api/settings` to the real `app/server.py` that `tests/test_voice_fit.py` starts, and the
page's `/api/state` reads stay real too.

- The real switch runs and fails on purpose in CI: `request_language()` (defined `app/server.py:5545`, called
  at `:13558` under the POST handler's `_switch_lock`) starts the `prepare()` thread (`:5561`), which calls `_load()` and does
  `from faster_whisper import WhisperModel` (`:4985`). CI has no `faster_whisper`, so it raises.
- The thread's `except` branch (`:5600-5608`) reverts the language (with a config write when the
  language is not shared) and sets `lang_status` to the import error.
- `state_info()` (`:12863`) reads `language`, then `lang_status`, without the lock. If the thread runs
  between the two reads (during its `save_config` write) the reply is torn: `language='en'` with
  `lang_status='Switching to Polski…'`.
- The test wrapper (`:330`) patches the reply only when `lang_status` is NOT "Switching". A torn reply
  passes through with `language='en'`, so the chip never gets `on`. The page's own 2 s refresh
  (`index.html:6673`) then pulls the real state, which shows the error. The test waits its full 3 s
  (`:324-326`) and reads the error text. Both checks fail.

The page is fine: the Polski chip handler (`index.html:6566`) and `syncLangUI` (`:5818-5821`) behave
correctly. The #63 wait loop is not enough, because the state it waits on is itself torn.

Evidence: a direct repro (real server in a temp HOME via `nixi_env`, POST `{language:'pl'}` 200 times,
count torn replies) gave `torn(en+Switching)=2 error-already=198`, about 1%; the final state was
`language='en'`, `lang_status="No module named 'faster_whisper'"`. The rate depends on how long the
thread's config write takes, so a slow CI disk raises it. Through the CI runner I could not reproduce
the failure: 1 serial run passed, and 6 parallel runs on a 128-core box passed. At about 1% per POST the
CI-runner test almost never goes red by itself, so the proof is a deterministic red/green pair that
widens the torn window with an injected delay (Step 1), not a repeat count.

The sibling sections of this file already stub `/api/settings` and `/api/state` fully (`:357-366`,
`:403-417`, `:462-475`). Only this first section forwards to the server. #179 (`814693c`) fixed two
other flakes the same way: take real-server state out of the page under test.

## Proposed outcome

- **O1.** The Polski chip check (`:592`) and the status check (`:593`) of `test_voice_fit` cannot fail
  from a real server switch: the first language click never reaches `/api/settings` or `/api/state` on
  the server, so no `faster_whisper` import, no thread, no torn reply.
- **O2.** With the torn window forced open (a 200 ms sleep in `save_config` when `language` is in `kw`,
  uncommitted), the old wrapper fails `:592` and `:593` and the new wrapper passes the same run.
- **O3.** (watch, not a gate) No `test_voice_fit` failure on the Polski chip or status checks in the next
  10 CI runs on main.

## Design

Tests only; the page and server do not change. Replace the forwarding wrapper at
`tests/voice_fit.mjs:322-337` with a canned one, like the sibling sections:

- `/api/settings`: parse the body, `posted.push(body)`, return a 200 JSON of
  `{...info, language: body.language, lang_active: 'en', lang_status: 'Switching to Polski: downloading the speech model and voice…'}`.
  The `lang_status` text is the one the old patch already used, so `:593` (`/Switching to Polski/i`)
  and the chip-on check keep their meaning.
- `/api/state`: return the same object, so the page's own refresh agrees with the reply instead of
  pulling real server state.
- Any other URL still goes to `origFetch`. `posted` stays, so `:592` is unchanged.

The canned object is a local variable initialised from a copy of `info` (never `undefined`, and it keeps
`cwd` so `index.html:6854` accepts it), then replaced by the settings branch, so a `/api/state` before the
click is valid and the refresh keeps answering "Switching" for the rest of the wait window. Not covered: a
real `refresh()` that started before the wrapper was installed can still land late and overwrite `info`;
that is unlikely and unchanged by this fix. The wrapper is still restored in `finally`.

Rejected: a longer wait or a retry (the torn state is wrong, not late); patching more torn shapes in
the old wrapper (still races a real thread and a real config write); installing a `faster_whisper`
stub in `test_voice_fit.py` (the switch would still run for real, and a real install would try a model
download). Optional server hardening, reading `language` and `lang_status` together under
`_switch_lock` in `state_info`, would fix the torn reply in the real UI too. It is a user-visible flicker (heals within 2 s). It is out of scope here (a
concurrency change in the app, so a heavy tier and a spec of its own); the follow-up issue is opened now
(Post-merge 3 records its number).

Risks: the test no longer exercises the real server switch path at this click. That path is covered by
the server tests (`tests/test_settings_176.py` and the language tests), not by this layout test. A
separate set of flakes exists in the ElevenLabs sections (`:69-285`: fixed delays under heavy CPU
load); not part of #254, see Post-merge.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 the first language click never reaches the server | the wrapper at `tests/voice_fit.mjs` no longer calls `origFetch` for `/api/settings` or `/api/state` (grep), and `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_voice_fit.py` passes | pre-merge |
| O2 the fix beats the forced torn window | with the temporary `save_config` delay (Step 1) the old wrapper fails `:592`/`:593` and the new one passes, same hook; plus one clean CI-runner pass without the hook | pre-merge |
| O3 (watch, not a gate) no Polski chip or status failure on main | the next 10 `test` runs after the merge have no failure at `voice_fit.mjs` lines 592-593 (`clicking Polski chip did not post` or `status line not shown while switching`); `cmd: gh run list -R olafkfreund/nixoarchy-snowflake --branch main --workflow ci --limit 10 --json conclusion` | post-merge |

## Steps

1. tests/voice_fit.mjs:322-337 (the `origFetch` wrapper of the Polski click): replace the body with the
   canned wrapper from Design (`/api/settings` records and answers, `/api/state` answers the same
   object, other URLs go to `origFetch`); keep `posted`, the wait loop at `:323-326` and the `finally`
   restore → verify with a deterministic red/green pair on the real path: temporarily add
   `if "language" in kw: time.sleep(0.2)` at the top of `save_config` (`app/server.py:7603`; do not commit
   it). Red: with the OLD `tests/voice_fit.mjs`, `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_voice_fit.py`
   fails `:592` and `:593` (repeat up to 5 times; expect nearly every run). Green: with the new wrapper
   and the same hook the same command passes 5 of 5. Then `git checkout app/server.py`, confirm
   `git diff --stat` shows only `tests/voice_fit.mjs`, and run the command once more without the hook.
   Paste the red and green output in Evidence, with the 200-POST repro command and its counts inline
   (the scratchpad script is not durable, so do not cite its path)
   Deps: none
   Traps: tests run only through the CI runner, which gives each file its own HOME; any test server
   uses `nixi_env` (a temp HOME alone leaks `XDG_RUNTIME_DIR` to the live desktop); never import the
   server under the real HOME (#176); preview only in headless Chromium with `--disable-gpu`, never
   in a desktop browser; the later sections reset `info` themselves (`:353`), so the canned object
   must be a copy and not mutate `info`
   Skills: none

## Post-merge

1. Watch the next 10 `test` runs on main for the two checks (one `gh run list`, no polling loop).
   Tick O3 on #254 when there is no failure (a watch, not a merge gate).
2. Open a follow-up issue for the ElevenLabs-section fixed-delay flakes (`voice_fit.mjs:69-285`: with
   6 parallel runs pinned to 2 cores and 4 busy loops, 6 of 6 failed on `eleven_on without confirm`,
   `invalid cap 400 error`, `engine chip`, `hint line`, `preview blob`, one at `:22`). That load is far
   heavier than CI; the issue is for the owner to rank.

3. Open the follow-up issue now (before approval) for the torn `state_info` read: read `language` and
   `lang_status` together under `_switch_lock`. Opened as #255.

## Tests

- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_voice_fit.py` → passes.
- Forced-window pair (Step 1): old wrapper + 200 ms `save_config` delay → fails `:592`/`:593`; new wrapper
  + same delay → passes 5/5; hook removed, one more pass.
- The 200-POST direct repro is diagnosis only (it stays red after the fix, because it talks to the server
  directly); its command and counts go inline in Evidence.
- This repo has no `scripts/check_artifact_approvals.py` or `check_plan_evidence.py`; approval is a
  hand-flipped `status: approved` in its own commit.

## Rollback

Revert the commit: the change is one test file, so nothing in the app, config or deploy moves.

## Deviations

- Step 1 red hook (manager): the plan's hook (a sleep in `save_config` after `CFG.update`) never went red, because it runs while `_config_lock` is held, so `state_info` waits in `user_settings()` and the window closes. A debugging agent found the torn window runs from `CFG.update` to `lang_status = str(e)` in `prepare()`'s except branch, outside the lock. The red uses a 0.5 s sleep between `save_config(language=lang.active)` and `lang_status = str(e)[:200]` instead. The fix itself is as planned.

## Evidence

- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_voice_fit.py` (3 runs, no hook) → 1/1 files passed each time
- 1: same command with the 0.5 s hook in `prepare()`'s except branch, new wrapper (5 runs) → 1/1 files passed each time
- 1 red: same command with the same hook and the old `tests/voice_fit.mjs` (2 runs) → 0/1 files passed; failed: test_voice_fit.py (the CI CUT lines; the debugging agent saw 0/5)
- 1 red: rerun → `CUT  clicking Polski chip did not post language='pl'  → [{"language":"pl"}]` and `CUT  status line not shown while switching  → No module named 'faster_whisper'`, 0/1 files passed
- O1: tests/voice_fit.mjs
- O1: `grep -c origFetch tests/voice_fit.mjs` → the Polski wrapper calls it only for other URLs
- O2: `run_tests.py test_voice_fit.py` with the hook in `prepare()`'s except branch → old wrapper 0/1 (2 runs), new wrapper 1/1 (5 runs); see the Step 1 deviation for the hook's place

## Review triage

- codex-plan r1: not obtained (codex quota exhausted; a fresh Opus reviewer stood in)
- claude-plan r1: 6 findings
- claude-plan r1 F1 Step 1 red was a repro the fix never touches => fixed (1eeac2c): deterministic red/green via a temporary 200 ms `save_config` delay, old vs new wrapper
- claude-plan r1 F2 O2/O3 and 20-of-20 cannot discriminate => fixed (1eeac2c): O2 is now the forced-window pair, O3 demoted to a post-merge watch
- claude-plan r1 F3 repro.py in a non-durable scratchpad => fixed (1eeac2c): repro command and counts go inline in Evidence, path dropped
- claude-plan r1 F4 canned object undefined before first POST => fixed (1eeac2c): initialised from a copy of `info`; uncovered late-refresh race stated
- claude-plan r1 F5 wrong cited lines => fixed (1eeac2c): 5545 def, 13558 call, 5561 prepare, 5600-5608 except (checked against app/server.py)
- claude-plan r1 F6 follow-up issue "if wanted" => fixed (1eeac2c): Post-merge 3 opens it now
- codex-diff r1: not obtained (codex quota exhausted; a fresh Opus reviewer stood in)
- claude-diff r1: 1 finding
- claude-diff r1 F1 red evidence did not show which checks failed => fixed (red rerun lines in Evidence, this commit)
