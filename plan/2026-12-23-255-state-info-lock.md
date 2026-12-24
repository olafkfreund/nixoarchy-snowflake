---
status: approved
issue: 255
spec: spec/2026-12-23-255-state-info-lock.md
tiers:
  1: "standard — adds the regression, never-blocks, runtime-guard and AST tests to tests/test_lang.py and runs them red on the old code; they are the check for step 2"
  2: "heavy — concurrency: a lock-free published snapshot, eight publish placements (sites 1-6, 8 and the module-level call), seven of them inside _switch_lock holds, and one new lock acquisition (delete-shared); the critical invariant is checked by the step 1 tests"
  3: "light — runs the existing checks and greps, no edits beyond evidence"
  4: "light — documentation check, expected to change nothing"
reviewers:
  - claude (plan)  # stand-in for the plan review: a fresh Opus reviewer, read-only
  - codex (diff)   # diff reviewer, a provider other than the implementer
  - claude (diff)  # stand-in diff read, fresh Opus reviewer
files:
  - plan/2026-12-23-255-state-info-lock.md
  - app/server.py
  - tests/test_lang.py
coders: []   # none handed off: the steps are sequential, the manager does every one
dependencies: []
---

# Plan: state replies must not mix language values from two moments

`state_info()` (`app/server.py:12808`) reads `CFG["language"]`, `lang.active` and `lang_status` with no lock while the language switch changes them under `_switch_lock`, so a reply can carry a pair that never existed (for example `language=en`, `lang_active=en`, `lang_status="Switching to Polski: downloading voice…"` while a failed switch reverts). Decision (approved spec): one module global `_lang_snap = (language, active, status)`, an immutable tuple, rebuilt by `_publish_lang()` after each writer's last write while that writer holds `_switch_lock`; `state_info` reads the one reference with no lock. Locks added: none. One new acquisition: the delete-shared handler takes `_switch_lock` before its existing `_config_lock`, only for `key == "language"`. Line numbers are those of `app/server.py` at the head of branch `fix/255-state-info-lock`.

The spec's decisions, so a worker needs no other file:

- Helper (next to `lang_status = ""` at 4934), then one module-level call right after it:

  ```python
  _lang_snap = ("en", "en", "")

  def _publish_lang():
      """Rebuild the snapshot state_info reads. Call with _switch_lock held, after the last write of a state change."""
      global _lang_snap
      _lang_snap = (lang.norm(CFG.get("language")), lang.active, lang_status)

  def _publish_lang_request():
      # call with _switch_lock held, right after save_config(language=...) in the POST handler, and after CFG["language"] = SHARED["language"] in delete-shared
      global lang_status
      lang_status = ""      # a status from an older switch must not pair with the new language
      _publish_lang()
  ```

  No re-check loop (a loop proves nothing: both reads agree on a torn live state). The helper acquires nothing and does not assert the lock; the runtime guard test does.
- Reader: first statement of `state_info`, before `eleven_voices()` (12809): `lg, la, ls = _lang_snap` (no `with`, no `global`); `wl = lang.LANGS[la]["whisper"]` (12810); in the reply dict (12863) `"language": lg, "lang_active": la, "lang_status": ls, "date_locale": lang.LANGS[la]["date"], "lines": lang.lines(la)`.
- Out of scope, stays as is: `tts_engine(True)`, `engine_list()` (12784), `voice_ready`, the `voice_pinned` expression (12870, `lang.active == "en"`), the voice rows' `localize(v)` and `"stt"`.
- Rejected: reading under `_switch_lock` (the POST handler holds it across `mail_reset`, `Phone.start()`/`Hfp.start()` and `wa_switch()`, which has no timeout, so every `/api/state` poll would stall); a `_lang_lock` (inverts against `_config_lock`); reading under `_config_lock`; wrapping all of `state_info` in a lock; retry until two reads agree.

## Why

A language switch changes `CFG["language"]`, `lang.active` and `lang_status` at different moments under `_switch_lock`, and `state_info()` reads them with no lock. In a narrow window (the config file write, milliseconds) a reply carries a pair that never existed: reproduced at unit level as `language=en`, `lang_active=en`, `lang_status="Switching to Polski: downloading voice…"` while a failed voice download reverts the switch. The user sees a wrong language chip in Settings for about 2 s (until the next poll); nothing is persisted wrongly. The POST `/api/settings` reply uses `state_info()` too.

## Proposed outcome

- **O1.** A `state_info()` reply never carries a `language`, `lang_active` and `lang_status` combination that did not exist at one moment, including while a failed switch reverts the language. Allowed: (a) settled, `language == lang_active`, status `""` or an error text; (b) mid-switch, `language` is the requested code, `lang_active` the old one, status "Switching…", "Loading speech model…" or "…downloading voice…"; (c) request saved, switch not started, `language != lang_active`, status `""`. Forbidden: status "Switching…" with `language == lang_active` (the #255 tear), and a revert error text with `language != lang_active`. "Loading speech model…" with `language == lang_active` is legal (`request_language(force=True)` for a `whisper_model` change, 5556).
- **O2.** `date_locale`, the `wl` language and `lang.lines()` in the same reply use the snapshot's `lang.active`. The other readers of the global `lang.active` named above are out of scope.
- **O3.** A regression test, run through the CI runner, fails on the old code and passes on the fix.
- **O4.** `state_info` takes no lock for these values and never waits for a writer.

## Design

As in the summary above and the table in Step 2: every writer of `language`, `lang.active` or `lang_status` holds `_switch_lock` (after step 2 that includes the POST handler's `save_config(**upd)` and the delete-shared handler), so publishes are serialized and the live values are whole at each publish. The reader loads one tuple reference (atomic under the GIL), so it sees the old whole state or the new whole state and never waits. Between a writer's first write and its publish a reply shows the previous whole state: inside `prepare` that is a few statements; for the POST handler it is `save_config(**upd)` to the publish right after it (site 6), no longer the `mail_reset`/`Phone`/`Hfp`/`wa_switch` span. Risks: a missed write site leaves a stale chip, a publish in the wrong place publishes a torn tuple (both caught by the step 1 runtime guard and AST tripwire); tests that set `lang.active` or `lang_status` directly bypass the helper (checked: they read only fields that do not use the snapshot); other live readers in the reply can differ from the snapshot for one reply during a switch (accepted; passing `la` to `localize` is a one-token follow-up); the success-path tear was reasoned, not reproduced, and is fixed by the site 4 publish with no separate test. Hosts: none; no deploy, no migration.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 A `state_info()` reply never carries a `language`, `lang_active` and `lang_status` combination that did not exist at one moment, including while a failed switch reverts the language | the revert-window test and the runtime-guard test (every recorded publish satisfies the rule), in `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_lang`: red on the old code in step 1, green after step 2 | pre-merge |
| O2 `date_locale`, the `wl` language and `lang.lines()` in the same reply use the snapshot's `lang.active` | the same revert-window test asserts `date_locale == lang.LANGS[lang_active]["date"]` and `lines == lang.lines(lang_active)`; the diff shows one use of `la` for `wl` (review) | pre-merge |
| O3 A regression test, run through the CI runner, fails on the old code and passes on the fix | the red run on the parent `app/server.py` (step 1) and the green run (step 2), both recorded in `## Evidence` | pre-merge |
| O4 `state_info` takes no lock for these values and never waits for a writer | the never-blocks test (reader returns while a helper thread holds `_switch_lock`), plus the grep in step 3 that `state_info` has no `_switch_lock`, `_config_lock` or `with` before the reply dict | pre-merge |

## Steps

1. tests/test_lang.py (class `LangServerTest`, line 75; `setUp` at 76-80): write the tests first and run them red on the old code → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_lang` (expected red now: the revert-window, runtime-guard and AST tests fail; never-blocks passes on old code too, it is the guard against a `_switch_lock` read).
   Change:
   - `setUp`: also save and restore `lang.active`, `lang_status`, `_stt`, `_whisper` and `_whisper_err` with `addCleanup`s (as `keep_lang_state`, tests/test_shared_settings.py:305-307), and `_lang_snap` only behind `hasattr(server, "_lang_snap")` (the name does not exist on the old code, and an unguarded restore or a direct `_publish_lang()` call would go red for the wrong reason, O3). Read the snapshot only through `state_info()`.
   - Revert-window test (O1, O2). Clear `SHARED["language"]` (so the revert at 5604 goes through `save_config`, not the `CFG[...]` branch). Patch `server.fetch_voice_sync` to return `(False, "download failed")`, `server._load` to a stub model, `server._gpu_ok` to `False`, `server.tts_mode` to `"piper"`, `server.piper_bin` to a truthy value. Assert the preconditions: `server.lang_voice_name("pl")` is truthy and `server.voice_file(name).exists()` is false in the temp HOME (else 5580 never sets "downloading voice…"). Patch `server.save_config` with a wrapper that calls the real one and, when it is the revert (`language == "en"`, called from the `prepare` thread), sets event `reverted` and waits on event `go` (`threading.Event().wait()`, never `time.sleep`, which `_ServerEnv` stubs). Main does what the POST handler does: `save_config(language="pl")` (the wrapper passes it through) and `request_language("pl")`, then waits on `reverted`. Start the reader R (`state_info()`, reply stored) in its own thread only after `reverted`; R's `join` must return while `prepare` is still parked. While parked R's reply must be one whole old state: on the fix `language == "pl"`, `lang_active == "en"`, `lang_status` "Switching to Polski: downloading voice…" (the site 3 snapshot); on the old code `en`, `en`, "Switching to Polski: downloading voice…" (the torn tuple). Then set `go`, join `prepare` (capture it by patching `server.threading` for the `request_language` call with `SimpleNamespace(Thread=capture)`, as tests/test_stt_serial.py:111-118, never `threading.Thread` globally), read `state_info()` again and assert the settled state `en`, `en`, `"download failed"`. Assert the O1 rule on every reply: forbidden are "Switching…" or "downloading voice" with `language == lang_active`, and an error text with `language != lang_active`; allowed are `language != lang_active` with status `""` (site 6's tuple) and "Loading speech model…" with `language == lang_active` (legal, see O1). O2: assert `reply["date_locale"] == lang.LANGS[reply["lang_active"]]["date"]` and `reply["lines"] == lang.lines(reply["lang_active"])`. The `addCleanup` sets `go`, then joins the captured prepare thread, so a failing run cannot hang the suite or leak a thread into the next test.
   - Never-blocks test (O4). A helper thread acquires `server._switch_lock` and parks on an event, so the lock is held across the whole check; main starts R (`state_info()`), joins it with a generous timeout used only as a hang guard, and asserts `not R.is_alive()` and that it returned a reply while the lock is still held. `addCleanup` sets the event.
   - Runtime guard (the real check). Assert `hasattr(server, "_publish_lang")` first (so it is red on the old code), then wrap `server._publish_lang` to record every `_lang_snap` it assigns and assert the O1 rule on every recorded tuple. Every path is driven for real, none through a hand-built call, and each is bracketed so a failure cannot leak a thread: the prepare thread of `request_language` is captured by patching `server.threading` (as above) and joined. The stubs per driven path, all patched with `mock.patch.object(server, ...)` in the temp HOME (`save_config` and `restore_voice` run for real and write only the temp `config.json`):
     - success switch, `request_language("pl")`: `_gpu_ok` to `False`, `_load` to a stub model, `lang_voice_name` to `None` (no download), `voice_ready_for` to `True`, `BUS.pub` (5554, `changed` is true).
     - force switch, `request_language(lang.active, force=True)` (the `whisper_model` case): the same stubs; `changed` is false, so `BUS.pub` is not reached but is patched anyway.
     - revert (the voice-download switch that fails): the revert-window test above, with `fetch_voice_sync`, `_load`, `_gpu_ok`, `tts_mode`, `piper_bin` and `BUS.pub`; `voice_ready_for` is never reached (the fetch raises first).
     - site 6, POST `/api/settings` with body `{"language": "pl"}` over HTTP: the fixture of `ResetSharedSettingsTest` (tests/test_shared_settings.py:85-100: `ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)` served from a daemon thread, `server_close` and `shutdown` cleanups, the `X-Nixi-Token: server.TOKEN` header). The handler runs `save_config(**upd)`, the site 6 publish and then `request_language`, so it needs the success-switch stubs (`_gpu_ok`, `_load`, `lang_voice_name`, `voice_ready_for`, `BUS.pub`); the reply's `state_info()` runs under the same patches. If the handler reaches a `threading.*` name other than `Thread` while `server.threading` is patched, copy that name into the namespace.
     - site 8, delete-shared, POST `/api/settings/reset` with `{"key": "language"}` over the same HTTP fixture, with `server.SHARED["language"] = "pl"` (`mock.patch.dict`), `server.subprocess.Popen` patched (the handler reaches `subprocess.Popen([_launcher(), "restart"], ...)` at 13356-13358, and `language` is not in `LIVE_SHARED_SETTINGS`, so it always restarts), exactly as `ResetSharedSettingsTest` does (`self.popen = mock.patch.object(self.s.subprocess, "Popen").start()`). No model stubs: `request_language` is not called on this path. Stale-status case: set `lang_status = "download failed"` with `CFG["language"] == lang.active == "en"` first, post the reset and assert the published tuple is `("pl", "en", "")`, not `("pl", "en", "download failed")` (the O1-forbidden error text with `language != lang_active`). No "locked body" fallback: if the HTTP path cannot be driven, the step is blocked and goes back to the owner.
     The guard also catches a torn live state at publish time.
   - AST tripwire (presence only, backs up the guard): parse `app/server.py`; every assignment to `lang_status` and `lang.active`, every `CFG["language"]` assignment and every `save_config(language=...)` / `save_config(**upd)` call has a `_publish_lang` or `_publish_lang_request` call after it in the same function. Allow-list: the module-level init at 4934 and the import-time `lang.active =` at 476. It does not check placement. It cannot see site 8, which writes `CFG[key] = SHARED[key]`, not `CFG["language"]`; site 8 is covered by the runtime guard (the stale-status case) only.
   Red run: record the failing output on the unchanged `app/server.py` for `- 1 red:` (the revert-window failure shows `lang_status` "Switching to Polski…" with `language == lang_active`).
   Deps: none
   Traps: tests use `_ServerEnv` with `nixi_env` and a temp HOME, never the real HOME, the live `config.json` or `XDG_RUNTIME_DIR`; run only through the CI runner, whose argument is the file's basename (`test_lang`, not a path); the runner runs each test file in its own child process, so `test_stt_serial` and `test_whisper_switch` cannot leak a changed `_lang_snap` into this class; do not import `server` under the real HOME; no `time.sleep`; no production hook in `app/server.py` for the seam.
   Skills: python-development:python-testing-patterns

2. app/server.py: add the snapshot, the two helpers, eight publish placements (sites 1-6, 8, module-level), one lock acquisition and the reader → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_lang` (green), the step 1 tests now pass.
   Change (line numbers are the pre-edit ones; edit bottom-up or re-grep, since earlier insertions shift later lines):
   - Imports: add `import contextlib` (not imported today; site 8 needs `contextlib.nullcontext()`), between `import collections` (line 14) and `import contextvars` (line 15).
   - 4934 (`lang_status = ""`): add `_lang_snap`, `_publish_lang()` and `_publish_lang_request()` as in the summary, then one module-level `_publish_lang()` call right after the definitions (`lang.active` is set at 476 and `CFG` is loaded by then; import is single-threaded).
   - Site 1, `request_language` same-language early return, 5551: `_publish_lang()` after `lang_status = ""`, before `return`, inside the `with _switch_lock`.
   - Site 2, 5556-5557: `_publish_lang()` after the `lang_status = (...)` assignment, last line of the `with` (language is already written by the POST handler's `save_config` at its own hold).
   - Site 3, `prepare`, 5580: `_publish_lang()` after the assignment, inside `if generation == sg and not voice_file(name).exists():`, inside the `with`.
   - Site 4, `prepare` success, 5596-5599: ONE `_publish_lang()` after `lang_status = ""` (5599), in the same `_switch_lock` hold, not after `lang.active = code` (5596). The snapshot goes straight from `(code, old, "Switching…")` to `(code, code, "")`.
   - Site 5, `prepare` revert, 5603-5608: ONE `_publish_lang()` after `lang_status = str(e)[:200]` (5608), the last statement of the `if generation == sg:` block, inside the `with _switch_lock`. Goes from `(code, old, "…downloading voice…")` to `(old, old, "<error>")`; the torn `(old, old, "downloading voice…")` is never published. This is the #255 tear.
   - Site 6, POST `/api/settings`, 13534-13550: inside the existing `with _switch_lock:` (13534), right after `save_config(**upd)` (13550), when `"language" in upd`: `_publish_lang_request()`. Place it after the inner `with _config_lock:` block (13535) ends, at that `with`'s indent, so the publish is outside the file-write hold and still precedes `if mail_changed:` (13551); it stays inside `with _switch_lock:`. It publishes `(new, old, "")` (language saved, switch not started), a state that really existed; `request_language` (13558) then publishes at site 1 or 2 as before. The handler needs no `global`.
   - Site 8 (follows the spec as amended 2026-12-23, plan review r2 F3), delete-shared, 13322 and 13343: change `with _config_lock:` (13322) to `with _switch_lock if key == "language" else contextlib.nullcontext(), _config_lock:` (lock order `_switch_lock` then `_config_lock`, the order of 13534-13535, no inversion with `prepare`'s `_switch_lock` -> `_whisper_lock` -> `_config_lock`; other keys take nothing new), and after `CFG[key] = SHARED[key]` (13343) add `if key == "language": _publish_lang_request()`, inside both holds. Not plain `_publish_lang()`: `language` is not in `LIVE_SHARED_SETTINGS`, so the handler never calls `request_language` and nothing else clears a stale error `lang_status`; without the clear a failed earlier switch would publish `(shared, active, "download failed")` with `language != lang_active`, which O1 forbids. The restart that follows makes the cleared status harmless. Cost: a delete of the shared `language` waits for a running switch hold; a rare settings action on its own request thread, not the state poll.
   - Not sites (no edit): 7 `change_look_preset`, `CFG.update` at 7670 (writes only `LOOK_PRESETS` keys and `look_preset_undo`, never `language`); 9 startup `request_language` at 14462 (it publishes itself, before the server threads serve); 10 first-run seed (467-468) and `lang.active =` at 476 (import time, covered by the module-level call after 4934). `lang.active` is assigned at exactly two places (476, 5596) and `lang_status` at six (4934, 5551, 5556, 5580, 5599, 5608); the AST tripwire keeps that true.
   - Reader, `state_info` (12808): first statement, before `eleven_voices()` (12809): `lg, la, ls = _lang_snap`. 12810: `wl = lang.LANGS[la]["whisper"]`. Reply dict (12863): `"language": lg, "lang_active": la, "lang_status": ls, "date_locale": lang.LANGS[la]["date"], "lines": lang.lines(la)`. Leave 12784, 12870 and the voice rows untouched.
   Deps: 1 (the red run must be recorded first)
   Traps: lock order is `_switch_lock` then `_whisper_lock` then `_config_lock` and `_switch_lock` then `_config_lock`; never take `_config_lock` and then `_switch_lock`; every publish is inside a `_switch_lock` hold and after the unit's last write; no lock in the reader and no `with` before the reply dict; no writer changes order; no re-check loop in the helper; do not edit `lang.py`. Tests of this step use `nixi_env` and a temp HOME, never the real HOME or the live config; run through the CI runner only.
   Skills: nixos-standards

3. Full checks, no edits → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_lang test_mirror test_character_voice test_whisper_switch test_stt_serial test_shared_settings test_early_stt test_phone_flux_more` (all files pass; the last three call `request_language` or set `lang.active`, so they run the changed code), then, with the line numbers re-resolved after step 2 (`S=$(grep -n '^def state_info' app/server.py | cut -d: -f1)`, `E=$(awk -v s=$S 'NR>s && /"language": lg/ {print NR; exit}' app/server.py)`): `sed -n "${S},${E}p" app/server.py | grep -n "_switch_lock\|_config_lock\|^\s*with "`, which must print nothing. Then `graphify update .` (project rule after code changes; `graphify-out/` is not tracked).
   Deps: 2
   Traps: the other seven files import `server` and set `lang.active` or `lang_status` directly; they read only fields that do not use the snapshot, so none should change. If one fails, find the cause before editing; a test that asserts a snapshot field after a direct assignment must call `_publish_lang()`. Same temp HOME and CI runner rules; never the real HOME.
   Skills: none

4. README.md, AGENTS.md, docs/: documentation check → verify by `grep -rn "lang_status\|lang_active\|state_info" README.md AGENTS.md docs` shows no text that describes how the language chip, `lang_status` or the state reply is built. Checked while planning: README.md matches only an unrelated screenshot line, AGENTS.md does not match. Expected result: no doc describes the behaviour, so no doc edit. If a match does describe it, update that text in this step and add the file to `files:` with a re-approval.
   Deps: 2
   Traps: none
   Skills: none

## Post-merge

1. None required. No host, deploy or migration; the app change takes effect on the next normal deploy through the owner's flow. No plugin folder changes, so no folder plugin copy needs refreshing.

## Tests

- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_lang` → before step 2: the revert-window, runtime-guard and AST tests fail; after step 2: all pass.
- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_lang test_mirror test_character_voice test_whisper_switch test_stt_serial test_shared_settings test_early_stt test_phone_flux_more` → every file passes.
- The grep from step 3: `state_info` holds no `_switch_lock`, `_config_lock` or `with` before the reply dict.

## Rollback

Revert the commit. The app goes back to the unlocked three-value read; nothing is persisted differently, so no data or config cleanup is needed.

## Deviations

- Step 2 (manager): `_lang_snap` has no separate initial literal; the module-level `_publish_lang()` right after the helpers creates it at import (CFG and lang.active are set by line 477).
- Step 3 (manager): `graphify update .` was not run: this worktree has no graphify-out/ (it is not tracked).
- Step 1 (manager): the tests are a new class `StateSnapshotTest` in tests/test_lang.py rather than added to `LangServerTest`, so its setUp (snapshot, BUS and state_info stubs) does not touch the existing tests. The revert-window test patches `lang_voice_name` to a test voice name instead of making the real one truthy through `tts_mode` and `piper_bin`; the precondition it asserts is the one that matters, that the voice file is absent in the temp HOME.

## Evidence

- 1: tests/test_lang.py (`StateSnapshotTest`: revert window, never-blocks, runtime guard, AST tripwire)
- 1 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_lang.py` on the unchanged app/server.py → FAILED (failures=3): `torn: en en 'Switching to Polski: downloading voice…'`, `no _publish_lang`, and the tripwire listing request_language:5556 and the other unpublished writes; never-blocks passes, as planned
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_lang.py` with the fix → ok, 34 tests, 1/1 files passed
- 3: `run_tests.py test_lang.py test_mirror.py test_character_voice.py test_whisper_switch.py test_stt_serial.py test_shared_settings.py test_early_stt.py test_phone_flux_more.py` → 8/8 files passed
- 3: `sed -n "${S},${E}p" app/server.py | grep -n "_switch_lock\|_config_lock\|^\s*with "` over state_info (12830-12886) → prints nothing
- 4: `grep -rn "lang_status\|lang_active\|state_info" README.md AGENTS.md docs` → no match, so no doc describes the behaviour and nothing changed
- 1: diff review fixes → `run_tests.py test_lang.py` → ok, 34 tests in 2.7 s (was 12.4 s with the leaked wake thread); the same file against origin/main's app/server.py → FAILED (failures=3), the same three reds
- 3: full suite `run_tests.py --deadline 1800` on 5dfe214 → 147/149 files passed; test_weather_fit.py timed out at 600 s under the parallel load, and test_voice_fit.py failed its STT-refusal check (`chipTxtOnOk` held an ElevenLabs status), a check the language snapshot does not feed
- 3: after merging origin/main (ba71a10, #254's fix), each alone → test_voice_fit.py 1/1 passed 3 of 3 runs; test_weather_fit.py ok in 169.3 s
- O1: tests/test_lang.py (revert window and runtime guard, green after step 2)
- O2: `assertWhole` checks date_locale and lines against lang_active on every reply; app/server.py state_info uses `la` for wl
- O3: the step 1 red and the step 2 green above
- O4: the never-blocks test and the step 3 grep

## Review triage

- codex-plan r1: not obtained (codex quota exhausted; a fresh Opus reviewer stood in)
- claude-plan r1: 6 findings
- claude-plan r1 F1 site 8 can publish `(shared, active, stale error)` => fixed (3664178): site 8 now calls `_publish_lang_request()`; step 1 gets a stale-status case
- claude-plan r1 F2 step 3 skips tests that run the changed code => fixed (3664178): added test_shared_settings, test_early_stt, test_phone_flux_more to step 3 and Tests
- claude-plan r1 F3 AST tripwire cannot see site 8 => fixed (3664178): the plan says the runtime guard alone covers it
- claude-plan r1 F4 site 6 placement ambiguous => fixed (3664178): after the inner `with _config_lock:` block, before `if mail_changed:`
- claude-plan r1 F5 frontmatter format => fixed (3664178): removed the unobtained codex (plan) reviewer, added `coders: []`; the red evidence is recorded as `- 1 red:` in `## Evidence` when it exists
- claude-plan r1 F6 step 3 grep not mechanical, imports imprecise => fixed (3664178): sed/grep pipeline with re-resolved lines; contextlib goes between collections and contextvars
- claude-plan r2: 6 findings
- claude-plan r2 F1 "Loading…" wrongly forbidden in O1 and step 1 => fixed (1c30aa4): dropped from the forbidden lists; "Loading speech model…" with `language == lang_active` is stated legal (5556)
- claude-plan r2 F2 runtime guard did not say how delete-shared is driven => fixed (1c30aa4): HTTP like ResetSharedSettingsTest with `subprocess.Popen` patched, "locked body" fallback removed, stubs listed per driven path
- claude-plan r2 F3 spec said site 8 calls `_publish_lang()` => fixed (6cd09ca): the spec is amended (site 8 uses `_publish_lang_request()`); Deviations stays "None yet."
- claude-plan r2 F4 test state not restored, prepare thread not joined => fixed (1c30aa4): `_stt`, `_whisper`, `_whisper_err` saved and restored; cleanup sets `go` then joins prepare
- claude-plan r2 F5 line numbers and placement count => fixed (1c30aa4): re-grepped (`state_info` 12808, `eleven_voices()` 12809, `wl` 12810, reply dict 12863 all still correct); tier text now says eight placements (sites 1-6, 8, module-level)
- claude-plan r2 F6 `threading.Thread` patched globally => fixed (1c30aa4): `server.threading` patched with `SimpleNamespace(Thread=capture)` as test_stt_serial.py:111-118
- codex-diff r1: not obtained (codex quota exhausted; a fresh Opus reviewer stood in)
- claude-diff r1: 5 findings
- claude-diff r1 F1 the runtime guard's POST started a real Wake.loop through the patched threading, and join_all did not notice => fixed (60bb115): Wake.ensure patched, join_all asserts each thread ended
- claude-diff r1 F2 mock.Mock instead of SimpleNamespace for server.threading hid unlisted names => fixed (60bb115)
- claude-diff r1 F3 the parked reply was checked only for wholeness, not for the exact pre-revert tuple => fixed (60bb115)
- claude-diff r1 F4 a save_config that raises leaves the snapshot stale until the next publish => rejected: only on a failed config write (disk full), where save_config already raises to the caller; the next publish corrects it, and a try/finally would publish a CFG the file never got
- claude-diff r1 F5 the initial `_lang_snap` literal is missing and not in Deviations => fixed (60bb115): recorded in Deviations; the import-time publish creates it
