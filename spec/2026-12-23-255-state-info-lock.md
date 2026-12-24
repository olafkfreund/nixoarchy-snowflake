---
status: approved
issue: 255
intent: intent/2026-12-23-255-state-info-lock.md
---

# Spec: state replies must not mix language values from two moments

Line numbers are those of `app/server.py` at the head of branch `fix/255-state-info-lock`
(`state_info` is at 12808). The intent was amended on 2026-12-23: the reader takes no lock
and never waits for a writer (O4).

## Design

Decision: one module global `_lang_snap = (language, active, status)`, an immutable tuple.
One helper rebuilds it from the live values; every writer calls the helper after its writes,
**while holding `_switch_lock`**. Every writer of `language`, `lang.active` or `lang_status`
holds `_switch_lock`, so publishes are serialized and the live values are whole at each
publish. `state_info` reads the one reference, with no lock, and uses it for `language`,
`lang_active`, `lang_status`, `date_locale`, `wl` and `lang.lines()`. One rebind is atomic
under the GIL, so a reader sees either the old whole tuple or the new whole tuple. No writer
changes order, no reader waits. The one new acquisition is in the delete-shared handler
(site 8), in the existing order.

### The helper (next to `lang_status = ""`, 4934)

```python
_lang_snap = ("en", "en", "")

def _publish_lang():
    """Rebuild the snapshot state_info reads. Call with _switch_lock held, after the last write of a state change."""
    global _lang_snap
    _lang_snap = (lang.norm(CFG.get("language")), lang.active, lang_status)
```

No re-check loop. Review finding: with the loop, a publisher outside `_switch_lock` (the
delete-shared handler, 13343) could read the torn live state of a `prepare` thread (between
`save_config(language=old)` at 5607 and 5608, or between 5592-5598 and 5599) and publish
the forbidden `(old, old, "downloading voice…")`; both loop reads agree on a torn live
state, so the loop proves nothing. The fix is to remove the unlocked publisher: all
language writers hold `_switch_lock`, which makes the live state whole at every publish.
The helper does not enforce this (an `RLock` cannot be asserted owned without a private
call); the runtime guard in Risks does.

The helper is also called once at module level right after `lang_status = ""` (4934) so
the first reply is correct (`lang.active` is set at 476 and `CFG` is loaded by then;
import is single-threaded).

### Write sites, each publishes after its write

Every site is listed with the proof that the snapshot goes from one whole state to the next.

| # | Site | Writes | Lock held | Publish placement |
| - | ---- | ------ | --------- | ----------------- |
| 1 | `request_language`, same-language early return, 5551 | `lang_status = ""` | `_switch_lock` | `_publish_lang()` after the assignment, before `return`, inside the `with` |
| 2 | `request_language`, 5556 | `lang_status = "Switching…"` or `"Loading speech model…"` | `_switch_lock` | `_publish_lang()` after the assignment, last line of the `with` (language already written by the POST handler's `save_config` at 13557's hold, before `request_language`) |
| 3 | `prepare`, 5580 | `lang_status = "…downloading voice…"` | `_switch_lock` | `_publish_lang()` after the assignment, inside `if generation == sg`, inside the `with` |
| 4 | `prepare` success, 5596 and 5599 | `lang.active = code` (5596), then `save_config(lang_good=...)`, then `lang_status = ""` (5599) | `_switch_lock` (and `_whisper_lock`, `_config_lock` for 5596 only) | one `_publish_lang()` after 5599, in the same `_switch_lock` hold. The snapshot goes from `(code, old, "Switching…")` straight to `(code, code, "")`; the intermediate (active new, status still "Switching") is never published |
| 5 | `prepare` revert, 5605 or `save_config(language=...)` (writes `CFG["language"]`), then 5608 `lang_status = str(e)[:200]` | `CFG["language"]`, `lang_status` | `_switch_lock` | one `_publish_lang()` after 5608, last statement of the `if generation == sg:` block. It goes from `(code, old, "…downloading voice…")` to `(old, old, "<error>")`; the torn `(old, old, "downloading voice…")` is never published. This is the #255 tear. |

Writers of `language` that do not go through `lang_status`/`lang.active` (all under `_switch_lock` after this change):

| # | Site | Lock held | Why safe | Publish |
| - | ---- | --------- | -------- | ------- |
| 6 | POST `/api/settings`, `save_config(**upd)` (13534-13550), writes `CFG["language"]` | `_switch_lock`, then `_config_lock` | `request_language` (13558) runs only after `mail_reset()`, `Phone.start()`/`Hfp.start()` and `wa_switch()` (a `subprocess.run` with no timeout, 9625), so waiting for it would leave the chip on the old language for that long, and for good if one of them raises. This site publishes itself | in the same `_switch_lock` hold, right after `save_config(**upd)`, when `"language" in upd`: `_publish_lang_request()` (below). It publishes `(new, old, "")`, a state that really existed: language saved, switch not started. `request_language` then publishes at site 1 or 2 as before |
| 7 | `change_look_preset`, `CFG.update` at 7670 | `_config_lock` only | **not a site**: it writes only `LOOK_PRESETS` keys (`presence`, `hover`, `PRESET_LOOK`) and `look_preset_undo`, never `language` (an earlier draft listed it; removed) | none |
| 8 | delete-shared, `CFG[key] = SHARED[key]` at 13343 (inside `with _config_lock` at 13322) | now `_switch_lock`, then `_config_lock`, only when `key == "language"` | the handler wraps the existing `with _config_lock` in `with _switch_lock if key == "language" else contextlib.nullcontext():` (same order as 13534; no inversion with `prepare`'s `_switch_lock` -> `_whisper_lock` -> `_config_lock`). Other keys take nothing new, so they never wait on a switch | `if key == "language": _publish_lang_request()` after the assignment, inside both holds (not plain `_publish_lang()`: `language` is not in `LIVE_SHARED_SETTINGS` (7588), so `request_language` never runs there and a stale error status would publish `(shared, active, "download failed")`). It cannot see a torn `prepare` state, because `prepare` holds `_switch_lock` for the whole of 5586-5599 and 5601-5608. Cost: a delete of the shared `language` waits for a running switch hold (a cold model load, or `wa_switch`); a rare settings action on its own request thread, not the state poll |
| 9 | startup, 14461-14462 | none; before the server threads serve requests | `request_language` publishes | none |
| 10 | first-run seed, 467-468 and `lang.active =` at 476 | import time, single thread | before the helper exists | the module-level call after 4934 |

`_publish_lang_request()` (sites 6 and 8, next to the helper):

```python
def _publish_lang_request():
    # call with _switch_lock held, right after save_config(language=...) in the POST handler, and after CFG["language"] = SHARED["language"] in delete-shared
    global lang_status
    lang_status = ""      # a status from an older switch must not pair with the new language
    _publish_lang()
```

`request_language` sets the status itself a moment later and bumps `sg`, so clearing here
loses nothing. Without the clear, a leftover error text would publish as `(new, old,
"download failed")`, which O1 forbids. The POST handler needs no `global`; this function does.

`lang.active` is assigned at exactly two places (476 import, 5596); `lang_status` at six
(4934 init, then 5551, 5556, 5580, 5599, 5608). The test in Risks keeps that true.

Why a reader sees only whole states: every publish happens inside a `_switch_lock` hold,
after the last write of that unit (sites 1-5, 6 and 8). Every language writer holds that
lock, so no writer's writes interleave with another's and the live values are whole when
`_publish_lang` reads them. A reader that loads `_lang_snap` gets a tuple built from values
read together at the end of a unit. Between a writer's first write and its publish, readers
see the previous tuple, which was whole. The only unlocked writer is the import-time init
(single thread).

### The reader (`state_info`, 12808)

1. First statement, before `eleven_voices()` (12809): `lg, la, ls = _lang_snap`. No `with`,
   no `global`.
2. `wl = lang.LANGS[la]["whisper"]` (12810).
3. Reply dict (12863): `"language": lg, "lang_active": la, "lang_status": ls,
   "date_locale": lang.LANGS[la]["date"], "lines": lang.lines(la)`. `lang.lines(code)`
   already takes a code (intent O2).
4. Untouched, by the intent: `tts_engine(True)`, `engine_list()` (12784), `voice_ready(v)`
   and the `voice_pinned` expression (`lang.active == "en"`). They decide engine and voice,
   not the chip.

### Lock order

No new lock. One new acquisition: delete-shared of `language` takes `_switch_lock` before
its existing `_config_lock` (site 8), the order of 13534-13535. The helper acquires nothing,
so it adds no edge (`_switch_lock` -> `_whisper_lock` -> `_config_lock` at 5586-5592 stays).
The reader holds nothing and waits for nothing.

## Alternatives rejected

- **Read `language`, `lang.active` and `lang_status` under `_switch_lock`** (the first
  design, in the approved intent before the amendment). Rejected on evidence: the POST
  `/api/settings` handler holds `_switch_lock` from 13534 across `save_config`,
  `mail_reset`, `Phone.start()`/`Hfp.start()` and `wa_switch()`. `wa_switch` runs
  `subprocess.run(["systemctl", "--user", "start"/"stop", ...])` with no timeout (9625),
  up to the unit's stop timeout (typically 90 s); `Phone.start()` joins its threads with no
  timeout (phone.py 73) and `Phone.stop()` likewise (96); `prepare` waits on `_whisper_lock`
  inside `_switch_lock`, which `whisper()` holds across a cold model load (5001, 4989).
  `ThreadingHTTPServer` (14495) has no thread cap and every `/api/state` poll (about every
  2 s per client) would block and pile up handler threads. `state_info` never waited on
  `_switch_lock` before, so this replaces a 2 s chip flicker with a stall of every state
  reply while WhatsApp or Phone is toggled. A regression worse than the bug.
- **A dedicated `_lang_lock` guarding the three values.** Rejected: lock-order inversion
  with `_config_lock`. The revert branch holds `_switch_lock` and writes `language` through
  `save_config`, which takes `_config_lock`, so `_lang_lock` around that write sits
  between them (`_switch_lock` -> `_lang_lock` -> `_config_lock`), while the single-key
  writers (7670, 13343) already hold `_config_lock` and would take `_lang_lock` inside it
  (`_config_lock` -> `_lang_lock`). Two opposite orders: a deadlock between a switch and a
  settings write. One rebind of an immutable tuple needs no lock.
- **Reading under `_config_lock`.** Rejected: it does not exclude the `lang_status` and
  `lang.active` writers (5551, 5556, 5580, 5599, 5608 are outside it), and nesting
  `_switch_lock` inside it inverts 5586-5592 and 13534-13535.
- **Wrapping all of `state_info` in a lock.** Rejected (intent): `state_info` makes file
  reads and many calls; the hold would be long.
- **Retry until two reads agree.** Rejected: not a proof (ABA across a whole switch).
- **A `property` on `lang` or a setter for `lang_status`.** Considered for the Risks
  mitigation below; the test is smaller and does not touch `lang.py`.

## Risks

- **A missed write site gives a stale snapshot; a publish in the wrong place gives a torn
  one.** A later edit that assigns `lang_status` or `lang.active` and forgets the publish
  leaves the chip stale; a publish placed straight after `lang.active = code` (5596) or
  outside the `_switch_lock` hold publishes a torn tuple. Mitigation, two tests in
  `tests/test_lang.py`:
  1. A runtime guard (the real check): wrap `server._publish_lang` to record every
     `_lang_snap` it assigns. Drive the success, revert, voice-download and
     `whisper_model`-force switches (`request_language` and its `prepare` thread), a
     delete-shared of `language`, and the site-6 path (the handler if `_ServerEnv` can drive
     it, else `save_config(language=...)` then `_publish_lang_request()` under
     `_switch_lock`). Assert the O1 rule on every recorded tuple. It also catches a torn live
     state at publish time.
  2. An AST tripwire, presence only: every assignment to `lang_status` and `lang.active`,
     and every `CFG["language"]` assignment or `save_config(language=...)` /
     `save_config(**upd)` call, has a `_publish_lang` or `_publish_lang_request` call
     after it in the same function (allow-list: the init at 4934 and 476). It does not
     check placement, so it backs up item 1 and proves nothing alone.
- **Existing tests that set `lang.active` or `lang_status` directly** (for example
  `tests/test_character_voice.py`, `tests/test_whisper_switch.py`) bypass the helper. They
  read `state_info()` only for fields that do not use the snapshot (`voice_pinned`,
  `voice_by_character`, `mirror`, `weather`, `plugin_props`), so none breaks. A new test
  that asserts a snapshot field after a direct assignment must call `_publish_lang()`.
- **Snapshot older than a writer's in-flight state.** Between a writer's first write and
  its publish a reply shows the previous whole state. For the POST handler that window is
  now `save_config(**upd)` to the publish right after it (site 6); it no longer spans
  `mail_reset`, `Phone`/`Hfp` and `wa_switch`. (An earlier draft said "microseconds" for a
  window that included `wa_switch`, which has no timeout: wrong.) Inside `prepare` it is a
  few statements under `_switch_lock`.
- **Other live readers in the same reply** can still differ from the snapshot for one
  reply during a switch: `tts_engine(True)`, `engine_list`, `voice_ready`, `voice_pinned`,
  the voice rows (`localize(v)` once per row reads `lang.active` itself, so a reply can
  pair `lang_active=X` with rows localized for Y) and `"stt"` (`_whisper`/`_whisper_err`).
  They decide engine, voice and STT readiness, not the language chip. Accepted; passing
  `la` to `localize` would be a one-token follow-up.
- **Success-path tear** (`lang.active` set, `lang_status` not yet cleared) was reasoned,
  not reproduced. It is fixed by the same snapshot (site 4 publishes after 5599), with no
  separate test, per the intent.
- Hosts: none. `app/server.py` and `tests/test_lang.py` only; no deploy, no migration.

## Verification

All commands run through the CI runner with a temp HOME and `nixi_env`:
`nix develop .#ci -c python3 -B .github/ci/run_tests.py test_lang`. Never the live
config or `XDG_RUNTIME_DIR`. Use `threading.Event().wait()` and `Thread.join`,
never `time.sleep` (`_ServerEnv` stubs it).

- O1: the deterministic regression test, one test in `LangServerTest` (`tests/test_lang.py`
  line 75; the class already restores `CFG`, `SHARED` and `lang.active` in `setUp`; add
  `lang_status`, and `_lang_snap` only behind `hasattr(server, "_lang_snap")`: on the
  parent code the name does not exist, and an unguarded restore or a direct
  `_publish_lang()` call raises `AttributeError`, so the test would go red for the wrong
  reason (O3). The test reads the snapshot through `state_info()` only. The runner runs
  each test file in its own child process, so `test_stt_serial` and `test_whisper_switch`
  cannot leak a changed `_lang_snap` into this class). It parks `prepare` inside the revert
  window and checks the reader:
  1. Setup. Clear `SHARED["language"]` (so the revert at 5604 goes through `save_config`,
     not the `CFG[...]` branch). Patch `server.fetch_voice_sync` to return `(False,
     "download failed")`, `server._load` to a stub model, `server._gpu_ok` to `False`,
     `server.tts_mode` to `"piper"`, `server.piper_bin` to a truthy value. Assert the
     preconditions: `server.lang_voice_name("pl")` is truthy and
     `server.voice_file(name).exists()` is false in the temp HOME (else 5580 never sets
     "downloading voice…"). Patch `server.save_config` with a wrapper that calls the real
     one and, when it is the revert (`language == "en"`, from the `prepare` thread), sets
     event `reverted` and waits on event `go`. At that point `CFG["language"]` is already
     reverted, `_switch_lock` is held by `prepare`, `lang_status` is still "Switching to
     Polski: downloading voice…" and the snapshot has not been republished (it still holds
     the site-3 tuple, a whole state).
  2. Main does what the POST handler does: `save_config(language="pl")` (the wrapper
     passes it through) and `request_language("pl")`, then waits on `reverted`.
  3. Start the reader R (`state_info()`, reply stored) only after `reverted`, in its own
     thread. It does not wait for anything; R's `join` returns while `prepare` is still
     parked.
  4. While `prepare` is parked: R's reply must already be one whole old state, and must
     satisfy the O1 rule. Expected on the fix: `language == "pl"`, `lang_active == "en"`,
     `lang_status` "Switching to Polski: downloading voice…" (the snapshot published at
     site 3, before the revert began) and never `en`/`en`/"Switching…". Expected on the old code: `en`, `en`,
     "Switching to Polski: downloading voice…" (the torn tuple).
  5. Main sets `go`, joins `prepare` (captured by patching `threading.Thread`, or
     `threading.enumerate()`; the plan picks), reads `state_info()` again and asserts the
     settled whole state: `language == "en"`, `lang_active == "en"`, `lang_status ==
     "download failed"`.
  6. Assert the rule on every reply: forbidden are "Switching ... downloading voice" with
     `language == lang_active`, and an error text with `language != lang_active`. Allowed
     too (O1c): `language != lang_active` with status `""`, the tuple site 6 publishes.
     ("Loading speech model..." with `language == lang_active` is legal:
     `request_language(force=True)` for a `whisper_model` change sets it at 5556.)
  7. `addCleanup` sets `go` so a failing run cannot hang the suite.
- O2: in the same test, assert `reply["date_locale"] == lang.LANGS[reply["lang_active"]]["date"]`
  and `reply["lines"] == lang.lines(reply["lang_active"])`. `wl` is local and not in the
  reply; checked by review of the diff (one use of `la`).
- O3: the O1 test must fail on the old code and pass on the fix. Run it twice and record
  both in the plan's `## Evidence`: once on the parent commit's `app/server.py` (only
  `tests/test_lang.py` changed) expecting the O1 assertion to fail with `lang_status`
  "Switching to Polski…" and `language == lang_active`, and once on the fix expecting it to
  pass. The heavy step needs the `red:` line (`- <n> red:`). Then the full runner for the
  file, and the other test files that import server (`test_mirror`, `test_character_voice`,
  `test_whisper_switch`, `test_stt_serial`), to catch signature or key changes.
- O4: two checks.
  - A test that the reader never blocks while another thread holds `_switch_lock`: a helper
    thread acquires `server._switch_lock` and parks on an event (so the lock is held
    across the whole check); main starts R (`state_info()`), joins it with a generous
    timeout used only as a hang guard, and asserts R finished (`not R.is_alive()`) and
    returned a reply while the lock is still held. It fails on a `_switch_lock` read and
    passes on the snapshot. The helper releases on `go`; `addCleanup` sets `go`.
  - The runtime guard and the AST tripwire from Risks (the guard asserts the O1 rule on
    every recorded publish), plus a grep
    in the plan's step that `state_info` contains no `_switch_lock`, `_config_lock` or
    `with` before the reply dict.

Amended 2026-12-23 (plan review r2 F3, manager, owner's standing pre-approval): site 8 uses _publish_lang_request().
