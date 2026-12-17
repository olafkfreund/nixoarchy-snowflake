---
status: draft
issue: 196
spec: spec/2026-12-17-196-steer-running-task.md
tiers:
  1: "heavy — concurrency: /api/steer writes to the bridge while the turn's reader holds ST.lock and its stdout"
  2: "standard — new page logic in send() and the turn handler, with a new headless page test"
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

**Decisions carried from the approved intent and spec:**
- In Nixi mode, while a turn runs, typed or spoken plain text is sent into that turn as steering.
- Steering is allowed at Guide and Mechanic (owner). Words that can't be passed on are not queued (owner).
- The companion steers only when the bridge's `ready` says both `steeringSupported: true` and
  `steeringIdleSafe: true`. The second flag comes from olafkfreund/nixi-nixarchy#256, which makes the bridge
  refuse a steer that would start a turn of its own. Until a host runs that bridge, nothing changes there.
- `/api/steer` never takes `ST.lock` and never reads the bridge's stdout. It writes one line through
  `Bridge.send`, which locks stdin. The answer comes back through the running turn's reader.
- Only an ack with `ok: true` and `outcome: "injected"` is success.
- A bare stop phrase while busy stops the turn and is never steered. Esc and the stop key are unchanged.
- Pictures, the camera, stages, plugin actions and stage runs are never steered.
- Acknowledgement is a chip and a mood, never speech.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 words typed or said while he works join the running task | `tests/test_steer_bridge.py` (send with the lock held, ack mapping). Post-merge: the owner's desk check on p620 | post-merge |
| O2 your words show as said and Nixi acknowledges them | `tests/test_steer_fit.py`: the words show, "Got it", then "✓ added" | pre-merge |
| O3 words that can't be passed on are reported and nothing runs twice | `tests/test_steer_bridge.py` refusals and not-injected acks; `tests/test_steer_fit.py` refusal and "not sure" lines | pre-merge |
| O4 Esc, "stop" and the stop key still cancel; a stop is never steered | `tests/test_steer_fit.py`: a bare "stop" posts `/api/stop`, never `/api/steer` | pre-merge |
| O5 outside Nixi mode or without steering, the busy reply is today's | `tests/test_steer_fit.py`: "one sec" and no post | pre-merge |

## Steps

1. **Server**, `app/server.py`.
   - **`Bridge`** (`:7568-7647`): add `self.steering = False`. In `start()`, on `ready` (`:7609-7611`), set it
     to `o.get("steeringSupported") is True and o.get("steeringIdleSafe") is True`. `close()` clears it.
   - **`/api/state`** (`:11602`): add `"steering": BRIDGED and BRIDGE.steering`.
   - **`POST /api/steer {text}`**, beside `/api/stop` (`:12029`).
     - It sends only when all of these hold: `BRIDGED`, `ST.lock.locked()`, `not ST.stopped`,
       `ST.stage_run is None`, `BRIDGE.alive()`, `BRIDGE.steering`, and the stripped text is 1-2000
       characters.
     - Then `BRIDGE.send({"type": "steer", "text": text})`. A true return answers `{"sent": True}`.
     - Otherwise it answers 409 `{"sent": False, "error": <short reason>}`.
     - Never acquire or release `ST.lock` here.
   - **`run_bridge`'s reader** (`:7961-8007`): `elif ty == "ack" and o.get("of") == "steer":`
     `emit(t="steered", ok=bool(o.get("ok")) and o.get("outcome") == "injected", text=str(o.get("message") or ""))`.
   - **New `tests/test_steer_bridge.py`**, built like `tests/test_memory_bridge.py` (`_ServerEnv`, a mocked
     `BRIDGE`, a handler built with `Handler.__new__`):
     - (a) with `ST.lock` held by the test and steering on: one send of exactly `{"type":"steer","text":…}`
       (text stripped), the answer `sent`, and the lock still held by the test afterwards;
     - (b) each refusal gives 409 and no send: not bridged, steering off, lock free, stopped, a stage run,
       empty text, 2001 characters, a dead bridge, `send` returning false;
     - (c) `run_bridge` with a stubbed stdout: an `injected` ack gives `steered ok=True`; `ok: true` with
       `startedNewTurn`, `ok: false`, and no outcome each give `ok=False`; other acks give no event;
     - (d) `Bridge.start` sets `steering` only when both flags are true, and `close()` clears it.
   → verify by `nix develop -c python3 -B tests/test_steer_bridge.py` and
   `nix develop -c python3 -B -m unittest discover -s tests -p 'test_*bridge*.py'`.
   Red runs:
   - with the `ST.lock.locked()` check removed, (b) fails;
   - with the outcome check removed, (c) fails.
   Deps: none
   Traps:
   - Tests import the server only under `nixi_env` / `_ServerEnv`, never the real HOME (memory: tests once
     overwrote the live config).
   - `Bridge.send` takes `Bridge.lock`, not `ST.lock`. Do not route through `bridge_trust`-style helpers that
     read stdout.
   - `steered` reaches the page only through the turn's SSE stream: no new endpoint for it.
   Skills: none
2. **Page**, `app/static/index.html`.
   - **`send()` busy branch** (`:4981`):
     - With `info.bridge && info.steering`, plain text (no `opts.stage`, `opts.action`, attachments or `cam`),
       a bare stop phrase `^\s*(stop|cancel|never ?mind|forget it)[\s.!]*$` (case-insensitive) calls
       `stopTurn()`.
     - Other text calls `steerNow(text)`.
     - Everything else keeps today's tick.
   - **`steerNow(text)`:**
     - It shows the words with `setYou(text)` and posts `/api/steer`.
     - On `sent`: `steerPending++`, then tick "Got it — adding that." and `poke('happy',900)`.
     - Otherwise it ticks "Couldn't pass that on — say it again when I'm done." with the bad style.
     - The lines go through `pageLine` keys, as the other page lines do.
   - **`handle`** (`:5002-5015`) gets `case 'steered'`: `steerPending--`; `ev.ok` ticks "✓ added", else the
     refusal line.
   - **After `readSSE`** (`:5021-5024`): if `steerPending > 0`, tick "I'm not sure that reached me in time —
     say it again if I missed it." Then reset to 0.
   - **New `tests/steer_fit.mjs` and `tests/test_steer_fit.py`**, built like `tests/camera_fit.mjs` and
     `tests/test_camera_fit.py`:
     - (a) busy with steering on: typed words post `/api/steer` with the text, show as said, and the chip says
       "Got it";
     - (b) a `steered` ok event ticks "✓ added", and a not-ok one ticks the refusal;
     - (c) a 409 ticks the refusal and is not queued: nothing is posted after the turn ends;
     - (d) a turn ending with a pending steer ticks "not sure";
     - (e) a bare "stop" posts `/api/stop`, never `/api/steer`, and "stop using Chrome" is steered;
     - (f) with `info.bridge` false, or `info.steering` false, today's "one sec" tick and no post.
   → verify by `nix develop -c python3 -B tests/test_steer_fit.py`.
   Red run: with the `info.steering` condition removed, (f) fails.
   Deps: 1 (the API and event names)
   Traps:
   - Headless Chromium only, with `--disable-gpu` (memory: GPU Chrome previews crashed Hyprland twice).
   - Read how `camera_fit.mjs` serves the page and stubs `post`/`readSSE` before writing the test.
   - Quick commands and "remember…" run before the busy check today. Keep that order.
   Skills: none

## Post-merge

1. Merge olafkfreund/nixi-nixarchy#256's PR first, then this one.
2. Bump `nixi` and `nixi-companion` in nixos_config, then deploy p620 (with the owner's OK; razer through p620).
3. Desk check on p620 for O1: ask for a long task, type "use Firefox instead" while he works, and he carries on
   in Firefox. Tick O1 on #196.

## Tests

- `nix develop -c python3 -B tests/test_steer_bridge.py` → OK.
- `nix develop -c python3 -B tests/test_steer_fit.py` → OK.
- `nix develop -c python3 -B -m unittest discover -s tests` → no new failures.

## Rollback

Revert the PR. A host whose bridge lacks `steeringIdleSafe` already behaves as before.

## Deviations

None yet.

## Evidence

## Review triage
