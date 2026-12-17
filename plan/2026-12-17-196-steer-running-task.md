---
status: approved
issue: 196
spec: spec/2026-12-17-196-steer-running-task.md
tiers:
  1: "heavy — concurrency: /api/steer writes to the bridge while a turn's reader owns its stdout; acks must reach only their own turn"
  2: "standard — new page logic in send(), the wake handler and the turn handler, with a new headless page test"
coders:
  1: codex   # small tricky logic → Codex (Team policy default routing); independent: no Deps, its own check
reviewers:
  - "codex (plan) — agent-team plan reviewer: step 1 is heavy"
  - "claude (diff) — agent-team diff reviewer: Codex implements step 1; a fresh Claude also reads step 2"
files:
  - plan/2026-12-17-196-steer-running-task.md
  - app/server.py
  - app/static/index.html
  - tests/test_steer_bridge.py   # new
  - tests/steer_fit.mjs          # new
  - tests/test_steer_fit.py      # new
dependencies: []
---

# Plan: Steer the running task instead of "one sec"

**Decisions carried from the approved intent and spec (including its review revision):**
- **Scope.**
  - In Nixi mode, typed or spoken plain text is sent as steering into the bridge turn that was running when it
    was entered.
  - Steering is allowed at Guide and at Mechanic (owner).
  - Words that can't be passed on are not queued (owner).
- **When the companion steers.**
  - Only when the bridge's `ready` says both `steeringSupported: true` and `steeringIdleSafe: true`. The second
    flag comes from olafkfreund/nixi-nixarchy#256: that bridge refuses a steer that would start a turn of its
    own, and echoes each steer's `id`.
  - On a bridge without those flags, nothing changes.
- **One turn, not the lock.**
  - A steer targets one bridge turn, recorded by `run_bridge` as `ST.steer_turn = {rid, proc, ids}`.
  - `ST.lock` alone is not a turn: `/api/memory` and `/mechanic`/`/guide` hold it too.
  - `/api/steer` never takes `ST.lock` and never reads the bridge's stdout.
- **Acks by id.**
  - Each steer has an id that the bridge echoes back.
  - A turn's reader maps only acks whose id is its own. Success is `ok is True` and `outcome == "injected"`.
- **What is never steered.**
  - A bare stop phrase, typed or spoken, stops the turn instead.
  - Pictures, the camera, stages, plugin actions and stage runs.
- **Acknowledgement** is a chip and a mood, never speech.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 words typed or said while he works join the running task | `tests/test_steer_bridge.py` and `tests/test_steer_fit.py` pre-merge. The owner's desk check on p620 | post-merge |
| O2 your words show as said and Nixi acknowledges them | `tests/test_steer_fit.py`: the words show, "Got it", then "✓ added" in either arrival order | pre-merge |
| O3 words that can't be passed on are reported and nothing runs twice | `tests/test_steer_bridge.py` refusals, stale and foreign acks; `tests/test_steer_fit.py` refusal, "not sure" and no-new-ask cases | pre-merge |
| O4 Esc, "stop" and the stop key still cancel; a stop is never steered | `tests/test_steer_fit.py`: typed and spoken bare stop phrases post `/api/stop`, never `/api/steer` | pre-merge |
| O5 outside Nixi mode or without steering, the busy reply is today's | `tests/test_steer_fit.py`: "one sec" and no post | pre-merge |

## Steps

1. **Server**, `app/server.py`.
   - **`Bridge`** (`:7568-7647`):
     - Add `self.steering = False`.
     - In `start()`, on `ready` (`:7609-7611`), set it to
       `o.get("steeringSupported") is True and o.get("steeringIdleSafe") is True`.
     - `close()` clears it.
   - **`/api/state`** (`:11602`): add `"steering": BRIDGED and BRIDGE.steering`.
   - **`run_bridge(prompt, emit, images=None, expect=None, rid=None)`** (`:7896`):
     - `/api/ask` passes `rid=request_id(body)` (`:12943`).
     - After `BRIDGE.start()`, emit `t="steering", on=BRIDGE.steering`.
     - Only when the prompt write succeeds (`BRIDGE.send(...)` returns true at `:7959`) and `rid` is a valid
       request id (a non-empty string from `request_id()`), set
       `ST.steer_turn = {"rid": rid, "proc": p, "ids": set()}` under a new `STEER_LOCK`.
       - A failed prompt write emits `t="error"` and returns, and registers nothing.
       - A turn without a valid id still runs, but can't be steered.
     - Clear it, only if it is still this turn's, on every way out: done, error, fatal, stdout end and
       exceptions. Use `try/finally`.
     - The reader (`:7961-8007`) handles `ack` with `of == "steer"`. When its `id` is in this turn's `ids`, it
       removes the id and emits
       `t="steered", id=…, ok=(o.get("ok") is True and o.get("outcome") == "injected"), text=str(o.get("message") or "")`.
       Any other steer ack is ignored.
   - **`POST /api/steer {text, request_id}`**, beside `/api/stop` (`:12029`).
     - Under `STEER_LOCK` it requires all of these:
       - `BRIDGED`;
       - a valid (non-null) `request_id(body)`;
       - `ST.steer_turn` set, with `rid == request_id(body)` and `proc is BRIDGE.proc`;
       - `BRIDGE.alive()` and `BRIDGE.steering`;
       - `not ST.stopped` and `ST.stage_run is None`;
       - stripped text of 1-2000 characters.
     - Then it makes `id = secrets.token_hex(8)`, adds it to `ids`, and calls
       `BRIDGE.send({"type": "steer", "id": id, "text": text})`.
     - A true return answers `{"sent": True, "id": id}`. A false return removes the id and answers 409.
     - Every refusal answers 409 `{"sent": False, "error": <short reason>}`.
     - It never touches `ST.lock` or `BRIDGE.proc.stdout`.
   - **New `tests/test_steer_bridge.py`**, built like `tests/test_memory_bridge.py` (`_ServerEnv`, a mocked
     `BRIDGE`, a handler built with `Handler.__new__`):
     - (a) Success. Replace `ST.lock` with a double whose `locked()` returns true and whose acquire, release
       and context entry raise. Make `BRIDGE.proc.stdout` raise on any access. With a matching
       `ST.steer_turn`, there is one send of exactly `{"type":"steer","id":…,"text":…}` (text stripped), the
       answer is `sent` with that id, and the id is in `ids`.
     - (b) Each precondition refusal gives 409 and no send. The cases:
       - not bridged;
       - steering off;
       - no `steer_turn`, but the lock is held, as during a remember;
       - `rid` mismatch;
       - `proc` replaced;
       - dead bridge;
       - stopped;
       - a stage run;
       - empty text;
       - 2001 characters;
       - a missing or malformed `request_id`, while a turn that had no id runs.
     - (c) `send` returning false: exactly one attempted send, a 409, and the id removed.
     - (d) `run_bridge` with a stubbed stdout and rid. The cases:
       - an own-id `injected` ack gives `steered ok=True` with that id;
       - `ok: true` with `startedNewTurn`, `ok: false`, no outcome, and `ok: "false"` with `injected` each
         give `ok=False`;
       - an ack with an unknown id, or none, gives no event;
       - `steering` is emitted first;
       - `steer_turn` is cleared after done, error, fatal and stdout end, and is not cleared when it belongs
         to a newer turn;
       - a failed prompt write with a live process: `run_bridge` emits an error and returns,
         `steer_turn` stays unset, and a following `/api/steer` gets 409 with no steer written;
       - `rid=None`: the turn runs and nothing is registered.
     - (e) `Bridge.start` sets `steering` only when both flags are true, and `close()` clears it.
   → verify by `nix develop -c python3 -B tests/test_steer_bridge.py` and
   `nix develop -c python3 -B -m unittest discover -s tests -p 'test_*bridge*.py'`.
   Red runs:
   - with the `steer_turn` check replaced by `ST.lock.locked()`, (b) "no steer_turn" fails;
   - with the id check removed from the reader, (d) "unknown id" fails.
   Deps: none
   Traps:
   - Import the server only under `nixi_env` / `_ServerEnv`, never with the real HOME (memory: tests once
     overwrote the live config).
   - `Bridge.send` takes `Bridge.lock`, not `ST.lock`. Never route through `bridge_trust`-style helpers that
     read stdout.
   - `steered` and `steering` reach the page only through the turn's SSE stream: no new endpoint.
   Skills: none
2. **Page**, `app/static/index.html`.
   - **`send()` entry** (`:4939`): decide before any await whether this input is for a running steerable turn.
     It is when all of these hold:
     - `busy`;
     - `info.bridge && info.steering`;
     - plain text, meaning no `opts.stage`, `opts.action`, `opts.attach`, `atts`, camera words or live camera.

     Then note `const steerRid = turnTiming?.id`, otherwise `null`. Later changes to `busy` or `info.steering`
     don't undo this decision.
   - **The steerable branch.** After `/api/quick` (`:4977-4980`), when `steerRid` is set:
     - a bare stop phrase `^\s*(stop|cancel|never ?mind|forget it)[\s.!]*$` (case-insensitive) calls
       `stopTurn()` when its turn is still running, else nothing;
     - other text calls `steerNow(text, steerRid)` and returns;
     - it never falls through to `/api/ask`, even if the turn ended during the quick wait.
   - **Everything else** keeps today's path, including the `if(busy)` tick (`:4981`).
   - **`steerNow(text, rid)`.**
     - It refuses at once, with the refusal tick, when `turnTiming?.id !== rid`.
     - Otherwise it shows the words with `setYou(text)` and posts `/api/steer {text, request_id: rid}`.
     - It keeps per-turn state `steers = Map(id → {answered, ok})`.
     - On `sent`, if the `steered` event for that id already arrived, it shows its result. Otherwise it ticks
       "Got it — adding that." and `poke('happy',900)`.
     - On a refusal, it ticks "Couldn't pass that on — say it again when I'm done." with the bad style.
     - A response whose turn has already ended ticks "I'm not sure that reached me in time — say it again if I
       missed it."
     - All lines go through `pageLine` keys.
   - **`handle`** (`:5002-5015`):
     - `case 'steering'`: `info.steering = !!ev.on`.
     - `case 'steered'`: mark that id answered. `ev.ok` ticks "✓ added", else the refusal line.
   - **After `readSSE`** (`:5021-5024`): any sent-but-unanswered id ticks the "not sure" line. Then the turn's
     map is dropped.
   - **Wake handler** (`:3585`): while busy, a one-word transcript matching the stop phrase calls `stopTurn()`
     instead of the "one sec" tick. Two or more words keep going through `send()`.
   - **New `tests/steer_fit.mjs` and `tests/test_steer_fit.py`**, built like `tests/camera_fit.mjs` and
     `tests/test_camera_fit.py`. The `/api/ask` stream, `/api/quick` and `/api/steer` are stubbed.
     - (a) Busy with steering learned from the stream's `steering` event, with the state fixture saying false:
       typed words post `/api/steer` with the text and the turn's request id, show as said, and the chip says
       "Got it".
     - (b) `steered` ok after the response gives "✓ added". `steered` ok before the response also gives
       "✓ added", never followed by "Got it". A not-ok answer gives the refusal.
     - (c) A 409 gives the refusal, and no `/api/ask` or `/api/steer` follows when the turn ends.
     - (d) A turn ending with an unanswered steer gives "not sure". So does a response arriving after the
       turn ended.
     - (e) `/api/quick` is held while the turn ends: on release there is no `/api/ask`, and a refusal tick.
       The same holds when a new turn started meanwhile: nothing goes to the new turn. It also holds when a
       state refresh switches steering off during the wait: a refusal, and zero new asks.
     - (f) Each bare stop alternative, typed, posts `/api/stop` and never `/api/steer`. "stop using Chrome"
       is steered.
     - (g) A spoken one-word "stop" while busy, through the wake handler, posts `/api/stop`. A spoken
       two-word correction is steered.
     - (h) Nothing is steered with an attachment from `atts`, an `opts.attach`, the camera, `opts.stage` or
       `opts.action`.
     - (i) With `info.bridge` false, or steering off: requests counted by endpoint show the one `/api/quick`
       lookup, today's "one sec" tick, zero `/api/steer` and zero new `/api/ask`.
     - The Python wrapper fails, not skips, when the browser case didn't run under `NIXI_REQUIRE_FIT=1`. Use
       that variable in the check.
   → verify by `NIXI_REQUIRE_FIT=1 nix develop -c python3 -B tests/test_steer_fit.py`.
   Red runs:
   - with the `steerRid` turn check removed, (e) fails;
   - with the wake handler's stop branch removed, (g) fails.
   Deps: 1 (the API, event names and fields)
   Traps:
   - Headless Chromium only, with `--disable-gpu` (memory: GPU Chrome previews crashed Hyprland twice).
   - Read how `camera_fit.mjs` serves the page and stubs `post`/`readSSE` before writing the test.
   - Quick commands and "remember…" still run before the busy check. Keep that order.
   - If `test_camera_fit.py` has no skip-to-fail switch, add `NIXI_REQUIRE_FIT` only to the new wrapper.
   Skills: none

## Post-merge

1. Merge olafkfreund/nixi-nixarchy#256's PR first, then this one.
2. Bump `nixi` and `nixi-companion` in nixos_config, then deploy p620 with the owner's OK. razer deploys
   through p620.
3. Desk check on p620 for O1: ask for a long task, type "use Firefox instead" while he works, and he carries on
   in Firefox. Tick O1 on #196.

## Tests

- `nix develop -c python3 -B tests/test_steer_bridge.py` → OK.
- `NIXI_REQUIRE_FIT=1 nix develop -c python3 -B tests/test_steer_fit.py` → OK, with the browser case run.
- `nix develop -c python3 -B -m unittest discover -s tests` → no new failures.

## Rollback

Revert the PR. A host whose bridge lacks `steeringIdleSafe` already behaves as before.

## Deviations

- Step 1: `tests/test_offer_mechanic.py` and `tests/test_stage_actions.py` are outside `files:`. Their fixtures
  had to follow two step 1 changes:
  - the turn now starts with a `steering` event, which `run_turn` filters like `result`;
  - a failed prompt write now ends the turn, so the `BRIDGE.send` doubles return `True`, as the real one does.
    `tests/test_show_agent.py` gets the same one-line fix, found by the per-module full run.
- Step 2: `app/lang/en.json`, `nb.json` and `pl.json` are outside `files:`. They gain the four `page.steer_*`
  lines, because `pageLine` keys need all three languages (`tests/test_lang.py`).
- Step 2: page case (e) waits at most 1.5 s for the corrected `send()`. A wrong new `/api/ask` would never end,
  so without the bound the red run hangs instead of failing.
- Step 2, after Codex's PR review (P1 on #207): the bare-stop branch now runs right after `steerRid` is decided, before every local handler and `/api/quick`. `app/quick.py`'s music matcher claims a bare "stop" as pause, so typed "stop" never reached the old branch and the task kept running. Same turn-id guard. The page test's `/api/quick` stub now claims a bare "stop" the same way, so case (f) covers it.

## Evidence

- 1: `cd tests && python3 -B -m unittest test_steer_bridge` (in `nix develop`) → 11 tests OK
- 1: `cd tests && python3 -B -m unittest test_offer_mechanic test_stage_actions test_steer_bridge test_memory_bridge test_lang` (in `nix develop`) → 120 tests OK
- 1 red: `cd tests && python3 -B -m unittest test_steer_bridge` with the turn check replaced by `ST.lock.locked()` → FAILED (failures=4): test_no_steer_turn, test_failed_prompt_write, test_refusals
- 1 red: `cd tests && python3 -B -m unittest test_steer_bridge` with the reader's id check removed → FAILED (failures=2): test_unknown_id (foreign id, no id)
- 2: `NIXI_REQUIRE_FIT=1 nix develop -c python3 -B tests/test_steer_fit.py` → OK (browser case ran)
- 2 red: `NIXI_REQUIRE_FIT=1 nix develop -c python3 -B tests/test_steer_fit.py` with `if(busy&&steerRid)` → CUT (e) turn ends / steering off during the quick wait: asks 1
- 2 red: `NIXI_REQUIRE_FIT=1 nix develop -c python3 -B tests/test_steer_fit.py` with the wake stop branch removed → CUT (g) spoken “stop” while busy stops
- 1: `cd tests && for f in test_*.py; do timeout 300 python3 -B -m unittest ${f%.py}; done` (in `nix develop`) → 121 of 125 modules OK. `test_show_agent` failed on its `send` double; it is fixed and `python3 -B -m unittest test_show_agent` → OK. The three slow page modules ran past 300 s; CI runs them in their own job (`.github/workflows/ci.yml:53`)
- O2: `NIXI_REQUIRE_FIT=1 nix develop -c python3 -B tests/test_steer_fit.py` → OK, cases (a) and (b)
- O3: `cd tests && python3 -B -m unittest test_steer_bridge` → OK; `tests/test_steer_fit.py` cases (c), (d) and (e) OK
- O4: `NIXI_REQUIRE_FIT=1 nix develop -c python3 -B tests/test_steer_fit.py` → OK, cases (f) and (g)
- O5: `NIXI_REQUIRE_FIT=1 nix develop -c python3 -B tests/test_steer_fit.py` → OK, case (i)
- 2: `NIXI_REQUIRE_FIT=1 nix develop -c python3 -B tests/test_steer_fit.py` → OK, with the quick stub claiming bare "stop" (after the stop branch moved)
- 2 red: `NIXI_REQUIRE_FIT=1 nix develop -c python3 -B tests/test_steer_fit.py` → 3 CUT: (f) typed "stop", "Stop." and "  STOP  " → {"stop":0,"steer":0} (stop branch after /api/quick)

## Review triage

- codex-plan r1: 6 findings
- codex-plan r1 F1 [blocker] A held ST.lock does not identify a running bridge turn (memory and trust hold it too) => fixed (spec revision 1; steer_turn with rid and proc; test (b) no steer_turn)
- codex-plan r1 F2 [blocker] A busy correction can become a new /api/ask when the turn ends during the /api/quick wait => fixed (spec revision 4; steerRid; test (e))
- codex-plan r1 F3 [blocker] Acks can arrive before the response or land in another turn => fixed (spec revisions 2-3; ids echoed by the bridge, matched per turn; tests (d) and page (b), (d))
- codex-plan r1 F4 The concurrency test can hang or pass despite a forbidden stdout read; send-false is mixed with refusals => fixed (lock double and stdout that raise, test (a); separate test (c))
- codex-plan r1 F5 The page checks omit excluded inputs and spoken entry points => fixed (spec revision 6; tests (f), (g), (h))
- codex-plan r1 F6 First-turn steering discovery lacks a check; ok must be JSON true => fixed (spec revision 5, steering event, page test (a); `is True` and the "false" string case in (d))
- codex-plan r2: 4 findings
- codex-plan r2 F1 [blocker] A failed prompt write can register a steerable turn => fixed (register only after a successful prompt write; test (d) failed write)
- codex-plan r2 F2 [blocker] Two missing or malformed request ids match => fixed (a valid non-null id to register and to target; tests (b) and (d))
- codex-plan r2 F3 [blocker] A correction can still become a new /api/ask when steering turns off during the quick wait => fixed (the steerable decision is made before any await; page test (e))
- codex-plan r2 F4 The fallback test forbids the required /api/quick lookup => fixed (requests counted by endpoint, page test (i))
- claude-diff r1: 3 findings
- claude-diff r1 F1 /api/steer writes to the bridge while holding STEER_LOCK, which the turn's reader needs for an ack: a full stdin pipe could hang the turn => rejected: a steer is at most 2000 characters and the bridge reads stdin asynchronously (Node readline), so the pipe can't fill; holding the lock is what keeps a steer from reaching a different turn (the plan sends under STEER_LOCK)
- claude-diff r1 F2 A steer answered just before its turn ends, with the HTTP response after, says "not sure" instead of the known result => rejected: the plan sets this; it is wrong in the safe direction and rare
- claude-diff r1 F3 Spoken one-word "stop" while busy now cancels in every mode, not only Nixi mode => rejected: spec revision 6 asks for exactly this; raised with the owner in the PR
- claude-diff r1: 5 findings
- claude-diff r1 F1 The plan's full-suite check "no new failures" is not shown => fixed (a per-module run of all 125 modules; it found test_show_agent's send double, now fixed; see Evidence)
- claude-diff r1 F2 BRIDGE.send runs under STEER_LOCK, so a full stdin pipe could stall the reader's acks => rejected: the plan asks for it, text is capped at 2000 characters, and the bridge reads stdin continuously
- claude-diff r1 F3 The proc check and the write in Bridge.send are not atomic => rejected: an observation; a close in between makes send fail, which gives a 409
- claude-diff r1 F4 A steer answered before its response, with the turn ending in between, ticks "not sure" although its outcome is known => rejected: plan step 2 says so, and it errs on the honest side
- claude-diff r1 F5 A spoken one-word "stop" while busy now stops the turn in every mode => rejected: spec revision 6 asks for it; the PR says so
