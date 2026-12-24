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

- **O1.** A `state_info()` reply never carries a `language`, `lang_active` and `lang_status` combination that did not exist at one moment, including while a failed switch reverts the language. Allowed tuples are the ones the writers produce: (a) settled, `language == lang_active`, status `""` or an error text; (b) mid-switch, `language` is the requested code, `lang_active` is the old one, status is "Switching…", "Loading speech model…" or "…downloading voice…"; (c) request saved, switch not started: `language != lang_active`, status `""`. Forbidden: status "Switching…" or "Loading…" with `language == lang_active` (the torn pair seen in #255), and a revert error text with `language != lang_active`. The test asserts exactly this rule.
- **O2.** `date_locale`, the `wl` language and `lang.lines()` in the same reply use the snapshot's `lang.active`. The helpers `tts_engine(True)`, `engine_list()` (12784), `voice_ready` and the `voice_pinned` expression (12870) also read the global `lang.active`; they are out of scope (they decide engine and voice, not the language chip; the same holds for the voice rows' `localize(v)` and `"stt"`) and stay as they are. `lang.lines(code)` already takes a code, so it gets the snapshot value.
- **O3.** A regression test, run through the CI runner, fails on the old code and passes on the fix.
- **O4.** `state_info` takes no lock for these values and never waits for a writer.

## Affected users and systems

Anyone switching the speech language in Settings; the Settings chip and every
caller that returns `state_info()` (POST `/api/settings` and about ten other
handlers; not all were inspected, the fix does not change their signature).
`app/server.py` and one test added to the existing `tests/test_lang.py`
(`LangServerTest`, which already uses `_ServerEnv`). No other hosts.

## Constraints

- No lock-order inversion. Existing order is `_switch_lock` then `_whisper_lock`, and `_switch_lock` then `_config_lock`. Never take `_config_lock` and then `_switch_lock`.
- Do not wrap all of `state_info` in `_switch_lock`: writers hold it across file writes (`prepare` 5586-5599, POST handler 13534 with `_config_lock`), and `prepare` waits on `_whisper_lock` inside it, which `whisper()` (5001) holds for the whole faster_whisper import and model load. The reader takes no lock at all: it reads one writer-published immutable snapshot, so it never queues behind a writer (a `_switch_lock` read could wait on `wa_switch`, `Phone.start/stop` or `Hfp.start` under the POST handler's hold). See open question 1.
- The reader takes neither `_switch_lock` nor `_config_lock`: it reads one module global (the published snapshot). Writers rebuild it with one helper after each write; no writer changes order and no lock is added.
- The slow part of `state_info` (`user_settings()`, which takes `_config_lock` and reads the file) stays outside the lock.
- Tests run through the CI runner (`nix develop .#ci -c python3 -B .github/ci/run_tests.py <basename>`), with `nixi_env` and a temp HOME, never the live config or XDG_RUNTIME_DIR. Use `threading.Event().wait()`, not `time.sleep` (`_ServerEnv` stubs it).

## Verified from the code (no longer open)

- (Review fix: delete-shared of `language` (13343) is under `_config_lock` only, and the POST `save_config(**upd)` (13550) publishes late. The spec puts both under `_switch_lock` and publishes there.) Every write of `lang_status` (5551, 5556, 5580, 5599, 5608) and of `lang.active` (5596) is already under `_switch_lock`. On success `lang.active = code` and `lang_status = ""` are in the same hold; on revert `save_config(language=...)` and `lang_status = str(e)` are in the same hold. Writers are atomic, so only the reader needs fixing and no writer moves.
- The SHARED `CFG["language"]` write in the revert path is under `_switch_lock` too.

## Open questions

1. Reader strategy (decided, amended): a writer-published immutable `(language, active, status)` snapshot, read by `state_info` without a lock (one rebind is atomic under the GIL); its locals feed the dict, `date_locale`, `wl` and `lang.lines(la)`. A `_switch_lock` read was rejected: it could wait on `wa_switch`, `Phone` or `Hfp` under the POST handler's hold.
2. Scope of the reproduction test. Recommended: cover the revert tear (reproduced) only. The success path is already atomic on the writer side, so a reader snapshot fixes it and needs no separate test.
3. Reproduction seam (settled in the spec). Recommended: no production hook. Patch `server.save_config` with a wrapper that, for the revert call from the `prepare` thread, sets an `Event` and parks on a second `threading.Event().wait()`; `fetch_voice_sync` returns `(False, "download failed")`. Start the reader only after the park and assert the O1 rule on its reply (old code: the torn `(en, en, "downloading voice…")`; fix: the whole `(pl, en, "downloading voice…")`). The earlier `user_settings` seam is dropped.
4. Process path (owner decision). Issue #255 says "heavy tier under the artifact workflow", and the managed policy counts concurrency as heavy, so a single-file plan is not allowed (CI rejects one with a heavy tier). Recommended: keep this intent, then write a short spec (the decisions above are the spec's content), then the plan. The earlier recommendation to skip the spec is withdrawn unless the owner explicitly waives it.

Amended 2026-12-23 (manager, owner's standing pre-approval): published snapshot instead of a read under _switch_lock, because that read could wait on wa_switch/Phone/Hfp under the POST handler's hold.
