---
status: draft
issue: 203
coders:
  1: codex   # independent: server.py and its Python test pass on their own; small tricky subprocess and lock logic
  2: agy     # independent: the page change and its page test stub /api/memory, so they pass without step 1; owner asked for Codex and agy in parallel
tiers:
  1: "standard — new bridge_remember() and a bridged /api/memory branch, copying bridge_trust's lock and read pattern, with a regression test"
  2: "standard — one guard and reply change in send(), with a new page test"
reviewers:
  - codex (plan)    # agent-team plan reviewer: steps are standard
  - claude (diff)   # agent-team diff reviewer: Codex and agy implement
files:
  - plan/2026-12-16-203-remember-companion.md
  - app/server.py
  - app/static/index.html
  - tests/test_memory_bridge.py
  - tests/remember_fit.mjs
  - tests/test_remember_fit.py
dependencies: []
---

# Plan: "Remember that…" works in Nixi mode (companion half)

The companion half of olafkfreund/nixi-nixarchy#248, from that issue's approved spec
(`spec/2026-12-16-248-remember-in-nixi-mode.md` in nixi-nixarchy, sections 3 and 4). The bridge half, a `remember`
message answered with an ack, merged in olafkfreund/nixi-nixarchy#252.

## Why

In Nixi mode the page skips its "remember that…" handler (`app/static/index.html:4859`, `!info.bridge`), so the
phrase goes to the agent as a plain request and nothing is saved. The bridge can now save one fact to `LEARNED.md`
on request; the companion has to send it there.

## Proposed outcome

- **O1.** In Nixi mode, "Remember that I use Thunderbird" saves the fact through the bridge, and Nixi says he will
  remember it.
- **O2.** When the fact can't be saved (empty, the bridge busy, or the bridge refuses), Nixi says why instead of
  claiming he already had it.
- **O3.** Questions still go to the agent as questions: "Remember what I use?" and anything ending in `?` never
  reach `/api/memory`.
- **O4.** Outside Nixi mode, "remember that…" works exactly as today and writes `memory.json`.

## Design

From the approved spec, sections 3 and 4.

**Server (`app/server.py`).**
- `bridge_remember(text)` beside `bridge_trust` (`server.py:11088-11111`), the same pattern:
  - `BRIDGE.start()` (an `OSError` returns `(False, "Couldn't start the nixi bridge: …")`), then
    `BRIDGE.send({"type": "remember", "text": text})`.
  - Read `p.stdout` under a 10 s `threading.Timer(10, p.kill)` until an `ack` with `of == "remember"`, a `fatal`,
    or EOF. Skip lines that aren't JSON, as `bridge_trust` does.
  - Return `(True, "")` on an ok ack, `(False, message or "Couldn't save that.")` on a failed ack, and
    `(False, "The nixi bridge stopped before it saved that.")` on `fatal` or EOF (then `BRIDGE.close()`, as
    `bridge_trust` does).
- `/api/memory` (`server.py:12478-12489`) when `BRIDGED`:
  - `op == "add"`: an empty text after `strip()` returns 400 `{"added": False, "error": "nothing to remember"}`.
    Otherwise take `ST.lock` without blocking, as the trust pass-through does (`server.py:12690`): the turn's reader
    owns the bridge's stdout. A busy lock returns 409 `{"added": False, "error": "still working on the last one"}`.
    Else call `bridge_remember`, release the lock in `finally`, and return `{"added": ok}` plus `"error"` when it
    failed. `memory.json` is never touched.
  - Any other op (`del`, `clear`, `list`) returns 403 `{"error": "off in nixi mode"}`, like `/api/capture`.
- Not bridged: unchanged.

**Page (`app/static/index.html:4859-4861`).**
- Drop `!info.bridge` from the `MEM_ADD` guard. Keep `!question` (line 4855), so `?`, "remember what…" and
  "do you…" still go to `/api/ask`.
- The reply: set `info.memory_count` only when `Array.isArray(r.items)` (the standalone case). When `r.error` is
  set, say `r.error` with `poke('sad',1300)`. Otherwise keep today's reply ("Got it — I'll remember that." or
  "I already had that one!", with a wink).
- `MEM_DEL` (line 4862) keeps `!info.bridge`, and `MEM_SHOW` is unchanged: "forget…" and "what do you remember" need
  structured read and delete, which is a follow-up.

**Rejected.** Writing `LEARNED.md` from the companion directly: the bridge owns that file, its modes, its symlink
refusal and its write queue. Sending the fact as an agent turn: slow, costs tokens, and at Guide the agent's own
`LEARNED:` lines are blocked by design.

**Risks.** The add holds `ST.lock` for up to 10 s while the bridge answers; a turn started meanwhile gets the
existing "still working" reply. p620 needs both the bridge (#252) and this change deployed before the desk checks.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 In Nixi mode, "Remember that I use Thunderbird" saves the fact through the bridge, and Nixi says he will remember it | `tests/test_memory_bridge.py` (the `remember` message is sent, `{"added": true}`, no `memory.json`) and `tests/remember_fit.mjs` (bridged phrase posts `/api/memory` and says the confirmation); desk check on p620 | post-merge |
| O2 When the fact can't be saved, Nixi says why instead of claiming he already had it | `tests/test_memory_bridge.py` (400 empty, 409 busy lock, failed ack, EOF) and `tests/remember_fit.mjs` (an error reply is said with the sad face) | pre-merge |
| O3 Questions still go to the agent as questions | `tests/remember_fit.mjs`: "Remember what I use?" and "Remember that I use Thunderbird?" in Nixi mode post `/api/ask`, never `/api/memory` | pre-merge |
| O4 Outside Nixi mode, "remember that…" works exactly as today and writes `memory.json` | `tests/test_memory_bridge.py` (not bridged: add writes `memory.json` and returns `items`) and `tests/remember_fit.mjs` (not bridged: the reply and `memory_count` as today) | pre-merge |

## Steps

1. `app/server.py:11088-11111` and `12478-12489`: add `bridge_remember(text)` and the bridged `/api/memory` branch,
   as in Design. Add `tests/test_memory_bridge.py` on `tests/test_speakable.py`'s `_ServerEnv` (throwaway HOME),
   calling the handler the way `tests/test_offer_mechanic.py` and `tests/test_capture_nixi.py` do, with `BRIDGE`
   mocked (`start()` returns an object whose `stdout` yields JSON lines, `send` records messages) and `BRIDGED`
   patched. Cases: ok ack (the message sent is `{"type": "remember", "text": "I use Thunderbird"}`, the reply is
   `{"added": true}`, `MEM_PATH` does not exist); failed ack with a message; `fatal`; EOF; empty text → 400 and nothing
   sent; `ST.lock` already held → 409 and nothing sent; `del`, `clear` and `list` → 403; not bridged: add writes
   `MEM_PATH` and returns `items`. → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_memory_bridge.py`, and show it red without the
   server change.
   Deps: none
   Traps: tests import server only under `_ServerEnv`, never the real HOME (#176); release `ST.lock` in `finally`;
   `bridge_trust` is the pattern, do not refactor it.
   Skills: none
2. `app/static/index.html:4859-4861`: the guard and reply change from Design. Add `tests/remember_fit.mjs` and
   `tests/test_remember_fit.py`, modelled on `tests/camera_fit.mjs` and `tests/test_camera_fit.py` (server env from
   `nixi_env.server_env`, Chromium only through `_browser.start_browser`, a fetch stub that records posts and answers
   `/api/memory` and `/api/ask` without reaching an agent). Cases: bridged "Remember that I use Thunderbird" posts
   `/api/memory` `{op:"add",text:"I use Thunderbird"}` and says "Got it — I'll remember that."; bridged with the stub
   answering `{"added":false,"error":"still working on the last one"}` says that error, not "I already had that
   one!"; bridged "Remember what I use?" and "Remember that I use Thunderbird?" post `/api/ask` and never
   `/api/memory`; not bridged, the stub answering `{"added":{...},"items":[1,2]}` says the confirmation and sets
   `info.memory_count` to 2. → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_remember_fit.py test_browser.py`, and show it red
   without the page change.
   Deps: none
   Traps: headless Chromium with `--disable-gpu` only, through `start_browser` (test_browser.py enforces it); temp
   folder removed with errors ignored (Chromium writes late); keep any new page helper outside the
   `let lastTiming=` … `async function send(` slice that `tests/test_request_timing.py` runs.
   Skills: none

## Post-merge

1. nixos_config: bump `nixi-companion` (and `nixi`, if not already at #252's merge), open the PR, wait for CI,
   merge.
2. Deploy p620 from a clean worktree, with the uncommitted `nixarchy-theme.nix` copied in. Announce on the agent
   bus before and after.
3. Desk checks on p620 in Nixi mode, at Guide and at Mechanic:
   - **O1:** say "Remember that I use Thunderbird". He confirms, and `~/.local/share/nixi/LEARNED.md` gains the line.
   - In a new Nixi chat, ask "What mail client do I use?". He answers Thunderbird (nixi-nixarchy#248 O2).
4. Tick O1 here and O1–O3 on nixi-nixarchy#248, then close both issues.

## Tests

- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_memory_bridge.py test_remember_fit.py test_browser.py test_request_timing.py`
- CI's main job and the character-fit job.

## Rollback

Revert the PR. The bridge's `remember` message stays unused; nothing else depends on it.

## Deviations

None yet.

## Evidence

## Review triage
