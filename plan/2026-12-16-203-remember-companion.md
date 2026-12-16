---
status: approved
issue: 203
spec: spec/2026-12-16-203-remember-companion.md
coders:
  1: codex   # independent: server.py and its Python test pass on their own while step 2 runs
  2: agy     # independent: the page and its page test stub /api/memory, so they pass without step 1; owner asked for Codex and agy in parallel
tiers:
  1: "heavy — concurrency: the request takes the lock that owns the bridge's shared stdout; a missed release stalls every turn"
  2: "standard — one guard and reply change in send(), with a new page test"
reviewers:
  - codex (plan)    # agent-team plan reviewer
  - claude (diff)   # agent-team diff reviewer: Codex and agy implement
files:
  - intent/2026-12-16-203-remember-companion.md
  - spec/2026-12-16-203-remember-companion.md
  - plan/2026-12-16-203-remember-companion.md
  - app/server.py
  - app/static/index.html
  - tests/test_memory_bridge.py
  - tests/remember_fit.mjs
  - tests/test_remember_fit.py
dependencies: []
---

# Plan: "Remember that…" works in Nixi mode (companion half)

The approved spec, made self-contained. The bridge side is merged (olafkfreund/nixi-nixarchy#252):
`{"type":"remember","text":…}` gets `{"type":"ack","of":"remember","ok":true}`, or `ok:false` with a `message`.
It needs no turn or session and works at any trust level.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 In Nixi mode, at Guide and at Mechanic, "Remember that I use Thunderbird" saves the fact through the bridge, and Nixi says he will remember it | `tests/test_memory_bridge.py` and `tests/remember_fit.mjs` pre-merge; desk check on p620 (LEARNED.md gains the line, a new chat recalls it) | post-merge |
| O2 When the fact can't be saved, Nixi says why instead of claiming he already had it | `tests/test_memory_bridge.py` (400, 409, failed ack, fatal, EOF, lock free after each) and `tests/remember_fit.mjs` (error said with the sad face, count kept) | pre-merge |
| O3 A question never saves anything | `tests/remember_fit.mjs` (two questions post `/api/ask`, never an add) pre-merge; desk check on p620 | post-merge |
| O4 Outside Nixi mode, "remember that…" works exactly as today and writes `memory.json` | `tests/test_memory_bridge.py` (not bridged), `tests/test_whatsapp.py`, `tests/remember_fit.mjs` (not bridged: new and duplicate) | pre-merge |

## Steps

1. `app/server.py`: `bridge_remember(text)` and the bridged `/api/memory` branch, plus `tests/test_memory_bridge.py`.
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_memory_bridge.py test_whatsapp.py`, and
   show `test_memory_bridge.py` red without the server change.
   - **`bridge_remember(text)`**, directly after `bridge_trust` (`server.py:11088-11111`), copying its shape:
     - `p = BRIDGE.start()`; an `OSError` returns `(False, f"Couldn't start the nixi bridge: {e}")`.
     - `BRIDGE.send({"type": "remember", "text": text})`; `timer = threading.Timer(10, p.kill)`; `timer.start()`.
     - `for line in p.stdout`: skip non-JSON and non-dicts. Then, in this order, as `bridge_trust` does
       (`server.py:11101-11109`): `type == "ack"` and `of == "remember"` → `timer.cancel()`, return `(True, "")` if
       `ok`, else `(False, str(o.get("message") or "Couldn't save that."))`; `type == "fatal"` → `break` (a later
       ack is never read); anything else → next line.
     - After the loop (fatal or EOF): `timer.cancel()`, `BRIDGE.close()`,
       `return (False, "The nixi bridge stopped before it saved that.")`.
     - It never takes `ST.lock`; the caller holds it.
   - **`/api/memory`** (`server.py:12478`): first thing inside `if p == "/api/memory":`, after `b` and `op` are read,
     `if BRIDGED:`
     - `op == "add"`: `text = " ".join(str(b.get("text", "")).split())`.
       Empty, or `text.rstrip(".!").lower()` in `{"that", "this", "it"}` →
       `self._json({"added": False, "error": "What should I remember?"}, 400)` (the page's `MEM_ADD` turns a bare
       "Remember that." into the fact `"that"`).
       `whatsapp.mentions(text, lang.active)` → `self._json({"added": False, "error": "I don't keep notes about your WhatsApp contacts."}, 400)`.
       `if not ST.lock.acquire(timeout=0)` → `self._json({"added": False, "error": "still working on the last one"}, 409)`.
       Else `try: ok, err = bridge_remember(text)` / `finally: ST.lock.release()`; return
       `{"added": ok}` plus `"error": err` when not `ok`.
     - Any other op → `self._json({"error": "off in nixi mode"}, 403)`.
     - Not bridged: the existing code, untouched.
   - **`tests/test_memory_bridge.py`** on `test_speakable._ServerEnv` (throwaway HOME). Call the handler as
     `tests/test_media_phrases.py:12-19` does (`Handler.__new__`, `Host` and `X-Nixi-Token` headers, `_body`,
     `_json` mock, `do_POST()`), with `path = "/api/memory"`. Patch `server.BRIDGED`, and `server.BRIDGE` with a mock
     whose `start()` returns an object with `stdout` = an iterator of JSON lines and `kill` a mock; record `send`
     calls. The mock's `start`, `send` and its stdout iterator each assert `server.ST.lock.locked()`, so a handler that
     releases the lock before reading fails. Cases, each asserting `ST.lock.acquire(timeout=0)` succeeds afterwards
     (then release):
     - ok ack: exactly one send, `{"type": "remember", "text": "I use Thunderbird"}`; reply `{"added": True}`;
       `MEM_PATH` does not exist.
     - a `status` line, a non-JSON line and a `trust` ack before the `remember` ack: still `{"added": True}`.
     - failed ack with `message: "LEARNED.md is a link, so nothing was saved"`: `added` False, that error.
     - `fatal`, and plain EOF: the "stopped before it saved that" error, `BRIDGE.close` called.
     - `fatal` followed by an ok `remember` ack: still the "stopped" error, `BRIDGE.close` called.
     - `BRIDGE.start` raising `OSError`: "Couldn't start the nixi bridge" error, lock free.
     - empty or whitespace text, `"that"`, `"This."` and `"it!"`: 400 "What should I remember?", nothing sent.
     - a WhatsApp-contact text (the fixture `tests/test_whatsapp.py:408` uses): 400, nothing sent.
     - lock already held by the test: 409, nothing sent (release it after).
     - `del`, `clear`, `list`: 403.
     - not bridged: add writes `MEM_PATH` and the reply has `items`.
   Deps: none
   Traps: import server only under `_ServerEnv`, never the real HOME (#176); release `ST.lock` in `finally`; do not
   refactor `bridge_trust`; `tests/test_offer_mechanic.py` and `tests/test_capture_nixi.py` are not on `main`, so
   use `test_media_phrases.py` as the model.
   Skills: none
2. `app/static/index.html:4859-4861`: the `MEM_ADD` handler, plus `tests/remember_fit.mjs` and
   `tests/test_remember_fit.py`. → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_remember_fit.py test_browser.py test_request_timing.py`,
   and show `test_remember_fit.py` red without the page change.
   - Remove `!info.bridge` from the `MEM_ADD` guard; keep `!question`.
   - After `if(!current()) return;`: `if(Array.isArray(r.items)) info.memory_count=r.items.length;` then
     `capShow(); setYou(text);` and: `r.error` → `replyLocal(r.error); poke('sad',1300);` else today's
     `replyLocal(r.added?"Got it — I'll remember that.":'I already had that one!'); poke('wink',1300);`. Return.
   - `MEM_DEL` (line 4862) and `MEM_SHOW` (line 4872) unchanged.
   - Test, modelled on `tests/camera_fit.mjs` and `tests/test_camera_fit.py` (server env from `nixi_env.server_env`,
     Chromium only through `_browser.start_browser`). A fetch stub records posts, answers `/api/quick` with
     `{}` (unhandled), and answers `/api/memory` and `/api/ask` per case. Observe the reply by replacing `say`, as
     `tests/camera_fit.mjs:25` does (`replyLocal` is local to `send()` and cannot be spied on), and spy on `poke`
     (a top-level function). Cases:
     - bridged, "Remember that I use Thunderbird": posts `/api/memory` `{op:"add",text:"I use Thunderbird"}`; says
       "Got it — I'll remember that."
     - bridged, stub answers `{"added":false,"error":"still working on the last one"}`, `info.memory_count` seeded
       to 3: says that error, `poke('sad',1300)` called, count still 3, never "I already had that one!".
     - bridged, "Remember that.": posts `/api/memory` `{op:"add",text:"that"}`; the stub answers
       `{"added":false,"error":"What should I remember?"}`; says that, with `poke('sad',1300)`.
     - bridged, "Remember what I use?" and "Remember that I use Thunderbird?": post `/api/ask`, no `/api/memory` add.
     - not bridged, stub answers `{"added":{"id":"a"},"items":[1,2]}`: the confirmation, count 2.
     - not bridged, stub answers `{"added":null,"items":[1]}`: "I already had that one!" with `poke('wink',1300)`.
   Deps: none
   Traps: headless Chromium with `--disable-gpu` only, through `start_browser` (test_browser.py enforces it); create
   the temp folder with `ignore_cleanup_errors=True` (Chromium writes late, #200); no new helper inside the
   `let lastTiming=` … `async function send(` slice that `tests/test_request_timing.py` runs.
   Skills: none

## Post-merge

1. nixos_config: bump `nixi-companion` (with `nixi`, if it is not already at #252's merge), open the PR, wait for
   CI, merge.
2. Deploy p620 from a clean worktree, with the uncommitted `~/.config/nixos` `nixarchy-theme.nix` copied in.
   Announce on the agent bus before and after.
3. Desk checks on p620 in Nixi mode:
   - **O1**, at Guide and at Mechanic: "Remember that I use Thunderbird" → he confirms, and
     `~/.local/share/nixi/LEARNED.md` gains the line. In a new Nixi chat, "What mail client do I use?" → Thunderbird.
   - **O3**: "Remember what I use?" → goes to the agent as a question; `LEARNED.md` unchanged.
4. Tick O1 and O3 here. On nixi-nixarchy#248, tick O1–O3 with these results and O4 with
   `bridge/learned.test.js` (#252) plus this PR's `test_memory_bridge.py`; close both issues. razer follows via p620;
   p510 needs the owner's OK.

## Tests

- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_memory_bridge.py test_whatsapp.py test_remember_fit.py test_browser.py test_request_timing.py`
- CI's main job: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py`
- The fit job: the three excluded tests with `--deadline 1800`.

## Rollback

Revert the PR. The bridge's `remember` message stays unused; nothing else depends on it.

## Deviations

None yet.

## Evidence

- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_memory_bridge.py test_whatsapp.py test_remember_fit.py test_browser.py test_request_timing.py` → 5/5 files passed
- 1 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_memory_bridge.py` with app/server.py from HEAD → 0/1 files passed (18 failures; the standalone case passed)
- 1 (diff review r1): `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_memory_bridge.py` → 1/1 files passed; with BRIDGE.close() before the success return, or without timer.cancel() → 0/1 files passed
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_memory_bridge.py test_whatsapp.py test_remember_fit.py test_browser.py test_request_timing.py` → 5/5 files passed
- 2 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_remember_fit.py` with app/static/index.html from HEAD → 0/1 files passed (3 bridged cases cut)
- full: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py` → 113/115 files passed (test_react_fit.py and test_stage_focus_fit.py missed animation timing while other page tests ran on the machine)
- full rerun: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_react_fit.py test_stage_focus_fit.py` → 2/2 files passed
- fit: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_character_fit.py test_accessories_fit.py test_new_character_fit.py --deadline 1800` → 3/3 files passed
- O2: tests/test_memory_bridge.py
- O2: tests/remember_fit.mjs
- O4: tests/test_memory_bridge.py
- O4: tests/remember_fit.mjs
- O1: tests/test_memory_bridge.py
- O3: tests/remember_fit.mjs

## Review triage

- codex-plan r1: 7 findings
- codex-plan r1 F1 [blocker] the bridged add skips mem_add's WhatsApp-contact refusal => fixed (intent constraint, spec §2, step 1 check and test)
- codex-plan r1 F2 [blocker] taking the bridge stdout lock is a concurrency change, so step 1 is heavy and the task needs intent and spec => fixed (task moved to intent, spec and plan; step 1 heavy; lock-free-after-each-outcome and skipped-ack tests)
- codex-plan r1 F3 [blocker] closeout ticks #248 O3 without its desk check and O4 without evidence => fixed (Post-merge 3 adds the O3 check; 4 names O4's evidence)
- codex-plan r1 F4 O3 promised that anything ending in ? never reaches /api/memory, but MEM_SHOW lists => fixed (O3 is about saving; the test stubs /api/quick as unhandled)
- codex-plan r1 F5 page test missed the sad face, the kept count and the standalone duplicate => fixed (step 2 cases)
- codex-plan r1 F6 the handler-test models test_offer_mechanic.py and test_capture_nixi.py are not on main => fixed (step 1 uses test_media_phrases.py)
- codex-plan r1 F7 the lock estimate left out the 30 s cold start => fixed (spec Risks: up to 40 s)
- codex-plan r2: 4 findings
- codex-plan r2 F1 [blocker] a bare "Remember that." reaches the bridge as the fact "that" and is saved => fixed (spec §2 and step 1: a pointing word alone gets 400 "What should I remember?"; server and page cases)
- codex-plan r2 F2 [blocker] the reader's order of fatal and the ack was ambiguous and untested => fixed (step 1 fixes the order as bridge_trust; fatal-then-ack test)
- codex-plan r2 F3 the heavy step never checked the lock is held while the bridge is read => fixed (the mocked start, send and stdout assert ST.lock.locked())
- codex-plan r2 F4 replyLocal is local to send() and cannot be spied on => fixed (step 2 replaces say, as camera_fit.mjs does)
- claude-diff r1: 3 findings
- claude-diff r1 F1 [blocker] the step-1 tests pass if a successful save closes the bridge or leaves the 10 s kill timer armed, either of which ends his chat => fixed (tests/test_memory_bridge.py: assert_bridge_kept after every answered save; both mutations now fail)
- claude-diff r1 F2 in Nixi mode the memory panel shows the local count, lists nothing (403) and its add box ignores 400/409 => deferred: #204
- claude-diff r1 F3 the Nixi-mode fact has no length cap before the bridge => rejected: the bridge normalises and cuts every fact to 300 characters (bridge/learned.js, nixi-nixarchy#252), and the length does not lengthen the lock
