---
status: approved
issue: 255
author: olafkfreund
---

# Intent: state replies must not mix language values from two moments

## Problem

`state_info()` (`app/server.py`, around lines 12863) reads three values that
belong together: `CFG["language"]`, `lang.active` and `lang_status`. It reads
them with no lock, one after another, while the language switch changes them
under `_switch_lock` (`request_language` ~5548, `prepare` ~5578-5608). A reply
can therefore carry a pair that never existed, for example `language=en` with
`lang_status="Switching to Polski: downloading voice…"`.

Reproduced at unit level (scratch test, since deleted): one thread runs
`state_info()` and is held after it passed `user_settings()` (line ~12814, which
takes `_config_lock`) but before it reads `language`. Another thread does what
the POST handler does (`save_config(language="pl")`, `request_language("pl")`)
with the voice download failing, so `prepare` reverts the language. The reply
was `language=en`, `lang_active=en`, `lang_status='Switching to Polski:
downloading voice…'`. It settled to `'download failed'` afterwards.

The window is narrow (the config file write, milliseconds). It only catches a
`state_info` that is already past line ~12814 when the revert starts, which is
why the #254 forcing hooks, placed after `CFG.update`, missed it. A second tear
exists on the success path (`lang.active` set, then `save_config(lang_good)`,
then `lang_status=""`); it was reasoned from the code, not reproduced.

User-visible effect: a wrong language chip in Settings until the next refresh
(about 2 s). Nothing is persisted wrongly. The POST reply also uses
`state_info()`, so it can show the torn pair too.

## Proposed outcome

- **O1.** A `state_info()` reply never carries a `language`, `lang_active` and `lang_status` combination that did not exist at one moment, including while a failed switch reverts the language. Allowed tuples are the ones the writers produce: (a) settled, `language == lang_active`, status `""` or an error text; (b) mid-switch, `language` is the requested code, `lang_active` is the old one, status is "Switching…", "Loading speech model…" or "…downloading voice…". Forbidden: status "Switching…" or "Loading…" with `language == lang_active` (the torn pair seen in #255), and a revert error text with `language != lang_active`. The test asserts exactly this rule.
- **O2.** `date_locale`, the `wl` language and `lang.lines()` in the same reply use the snapshot's `lang.active`. The helpers `tts_engine(True)`, `engine_list()` (12784), `voice_ready` and the `voice_pinned` expression (12870) also read the global `lang.active`; they are out of scope (they decide engine and voice, not the language chip) and stay as they are. `lang.lines(code)` already takes a code, so it gets the snapshot value.
- **O3.** A regression test, run through the CI runner, fails on the old code and passes on the fix.
- **O4.** The reader's lock hold is bounded: three plain reads, nothing acquired while held, no file I/O. The reader may wait for a writer that already holds `_switch_lock` (see the constraint below); that wait is accepted, not removed.

## Affected users and systems

Anyone switching the speech language in Settings; the Settings chip and every
caller that returns `state_info()` (POST `/api/settings` and about ten other
handlers; not all were inspected, the fix does not change their signature).
`app/server.py` and one test added to the existing `tests/test_lang.py`
(`LangServerTest`, which already uses `_ServerEnv`). No other hosts.

## Constraints

- No lock-order inversion. Existing order is `_switch_lock` then `_whisper_lock`, and `_switch_lock` then `_config_lock`. Never take `_config_lock` and then `_switch_lock`.
- Do not wrap all of `state_info` in `_switch_lock`: writers hold it across file writes (`prepare` 5586-5599, POST handler 13534 with `_config_lock`), and `prepare` waits on `_whisper_lock` inside it, which `whisper()` (5001) holds for the whole faster_whisper import and model load. Only the three-value read takes it, so the reader's own hold is short. The reader can still queue behind a writer, so a reply during a switch can wait up to a model load (seconds, rare: it needs a switch finishing while `whisper()` loads). This is accepted; see open question 1.
- The snapshot takes only `_switch_lock` (an `RLock`). It does not take `_config_lock`: `CFG.get("language")` is a plain dict read.
- The slow part of `state_info` (`user_settings()`, which takes `_config_lock` and reads the file) stays outside the lock.
- Tests run through the CI runner (`nix develop .#ci -c python3 -B .github/ci/run_tests.py <basename>`), with `nixi_env` and a temp HOME, never the live config or XDG_RUNTIME_DIR. Use `threading.Event().wait()`, not `time.sleep` (`_ServerEnv` stubs it).

## Verified from the code (no longer open)

- Every write of `lang_status` (5551, 5556, 5580, 5599, 5608) and of `lang.active` (5596) is already under `_switch_lock`. On success `lang.active = code` and `lang_status = ""` are in the same hold; on revert `save_config(language=...)` and `lang_status = str(e)` are in the same hold. Writers are atomic, so only the reader needs fixing and no writer moves.
- The SHARED `CFG["language"]` write in the revert path is under `_switch_lock` too.

## Open questions

1. Reader strategy (owner decision). Recommended: `with _switch_lock: lg, la, ls = lang.norm(CFG.get("language")), lang.active, lang_status`, locals used for the dict, `date_locale`, `wl` and `lang.lines(la)`. It is three lines and matches the issue's "read both under the lock". It can wait on a writer (see Constraints). The alternative is a writer-published immutable `(language, active, status)` tuple read without a lock (one assignment is atomic under the GIL), which makes "no slower" literally true but adds a shared variable and touches about six write sites (five `lang_status`/`lang.active` sites plus the POST handler's `language` write), each of which must keep it in step. Not recommended for a flicker of about 2 s.
2. Scope of the reproduction test. Recommended: cover the revert tear (reproduced) only. The success path is already atomic on the writer side, so a reader snapshot fixes it and needs no separate test.
3. Reproduction seam. Recommended: no production hook. Patch `server.user_settings` in the test with a function that sets an `Event` and then blocks on a second `threading.Event().wait()`, so `state_info` is held after `user_settings()` and before the language read. A second thread then does `save_config(language="pl")` and `request_language("pl")` with `fetch_voice_sync` patched to return `(False, "download failed")` (not a `time.sleep`). Assert the O1 rule on the reply. With the fix the snapshot is taken before or after the whole switch step, so the reply obeys the rule either way.
4. Process path (owner decision). Issue #255 says "heavy tier under the artifact workflow", and the managed policy counts concurrency as heavy, so a single-file plan is not allowed (CI rejects one with a heavy tier). Recommended: keep this intent, then write a short spec (the decisions above are the spec's content), then the plan. The earlier recommendation to skip the spec is withdrawn unless the owner explicitly waives it.
