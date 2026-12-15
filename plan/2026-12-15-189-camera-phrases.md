---
status: draft
issue: 189
spec: spec/2026-12-15-189-camera-phrases.md
tiers:
  1: "standard — new phrase logic on the page in three files, pinned by the existing headless page test"
  2: "light — a GUIDE table and two sentences, checked by reading the rendered section"
reviewers:
  - codex        # plan review (agent-team on; step 1 is standard)
  - codex-diff   # diff review after the last step; Claude implements, so Codex reviews
files:
  - app/static/index.html
  - app/lang/en.json
  - tests/camera_fit.mjs
  - docs/GUIDE.md
  - plan/2026-12-15-189-camera-phrases.md
dependencies: []
---

# Plan: Camera: say when it's off, and accept a camera phrase at the start of a longer request

All changes are on the page. The server, its camera checks and nixi do not change. Both steps are done by the
manager in this session (sequential, small; no `coders:`).

Approved decisions:

- **Camera off.** With `info.camera` off, no attachment, and `LOOK_CAM` or `CAMLIVE_ON` matching, `send()` answers
  locally "My camera is off. Turn it on in Settings → Camera." Nothing goes to the agent and no picture is taken.
  `LOOK_THIS` ("look at this" = the screen) and `CAMLIVE_OFF` are left out, and a request with an attachment goes
  on as today.
- **Longer requests.** A new builder `CAM_START` lets "look at me", "how do i look" and "what am i
  (wearing|holding)" start a longer request. The phrase must be followed by the end, punctuation (`, . ! ? ; : — –
  -`), or the word "and", "today", "now", "right now" or "honestly". "read this", `LOOK_THIS`, `CAMLIVE_ON` and
  `CAMLIVE_OFF` stay whole-request (`CAM_SAY`). The whole text goes to the agent with the picture, as today.
- The reply line goes through `pageLine('page.cam_off', …)` with the key added to `app/lang/en.json`; other
  languages fall back to English (`tests/test_lang.py:440`).

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 with Camera off a camera phrase gets a local camera-off reply, nothing to the agent, no picture; "look at this" still the screen | tests/test_camera_fit.py (camera_fit.mjs part 2) | pre-merge |
| O2 with Camera on the three camera-only phrases take a picture when they start a longer request, and the whole text goes along | tests/test_camera_fit.py (camera_fit.mjs part 1) | pre-merge |
| O3 look-alike requests stay text | tests/test_camera_fit.py (camera_fit.mjs part 1, the text list) | pre-merge |
| O4 on p620 a longer request gets a reply about the picture, and Camera off gets the camera-off reply | desk check by the owner after deploy | post-merge |

## Steps

1. `app/static/index.html:4691-4697` and `:4853-4855`, `app/lang/en.json`, `tests/camera_fit.mjs`: the phrases and
   the camera-off reply → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_camera_fit.py`
   (red first: the new test cases on the old page).
   Deps: none
   Traps: Chromium headless with `--disable-gpu` only, never a desktop browser (#138); the test stubs every
   `/api/*` call, so nothing reaches an agent; `CAM_SAY` and `CAM_START` sources are joined with `|` at top level,
   so each part must keep its own `^` anchor; `say` is stubbed to a no-op in the test, so read the reply from a
   stub that records it.
   Skills: none
   - Comment at `:4692`: which phrases may start a longer request, and why "read this" may not.
   - After `CAM_SAY` (`:4693`), add:
     ```js
     const CAM_START=(p)=>new RegExp('^(?:hey\\s+nixi[,\\s]+)?(?:(?:please|can you|could you|nixi)[,\\s]+)*(?:'+p+')'
       +'(?:\\s*$|\\s*[,.!?;:\\u2014\\u2013-]|\\s+(?:and|today|now|right now|honestly)\\b)','i');
     ```
   - Replace `LOOK_CAM` (`:4694`) with
     `new RegExp(CAM_START('look at me|how do i look|what am i (?:wearing|holding)').source+'|'+CAM_SAY('read this').source,'i')`.
   - In `send()`, before the `LIVE_ON` line (`:4855`):
     ```js
     if(!info.camera && !atts.length && (LOOK_CAM.test(text)||CAMLIVE_ON.test(text))){ capShow(); setYou(text);
       replyLocal(pageLine('page.cam_off',"My camera is off. Turn it on in Settings → Camera.")); poke('wink',1000); return; }
     ```
   - `app/lang/en.json`: `"page.cam_off": "My camera is off. Turn it on in Settings → Camera."` next to
     `page.live_wasnt`.
   - `tests/camera_fit.mjs`:
     - The stub records `say` calls into `window.__said` (cleared by `reset()`).
     - Part 1, camera on, takes a picture and sends the whole text: "look at me and tell me what you think of my
       shirt", "how do I look today, honestly?", "what am I wearing? be honest", "Hey Nixi, look at me, what do you
       think?". Check one camera attachment and `__ask[0].prompt` equal to the text said.
     - Part 1 text list adds: "how do I look for large files?", "look at me later", "what am I wearing out
       tonight".
     - Part 2, camera off: "look at me", "how do I look?", "read this", "watch me" and "look at me and tell me
       about my shirt" each give `__ask.length` 0, `__cap.length` 0 and one `__said` line containing "camera is
       off". "look at this" still shoots the window (existing case). "read this" with one attachment in `atts`
       goes to the agent (`__ask.length` 1) with no camera. Replaces the existing `r2` case, which expected "look
       at me" to go to the agent.
2. `docs/GUIDE.md:69-90` (## Camera): the first row says the phrases may start a longer request ("look at me and
   tell me …"); the "read this · look at this" row says they must be the whole request; one line under "Turn it
   on": with Camera off, he says so and where to turn it on → verify by reading the section.
   Deps: 1
   Traps: none
   Skills: none

## Post-merge

1. Bump `nixi-companion` in nixos_config (PR, CI), deploy p620 from a clean worktree at origin/main with the bus
   announced, restart Nixi with the live Hyprland signature.
2. O4 at the desk: Camera on, "look at me and tell me what you think of my shirt"; Camera off, "look at me".
   Tick on #189 and close it.

## Tests

- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_camera_fit.py` → OK.
- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_lang.py test_camera.py` → OK (unchanged behaviour).
- Full suite before the PR: `nix develop .#ci -c python3 -B .github/ci/run_tests.py` → all files pass.

## Rollback

Revert the merge commit and bump nixos_config again; the server never depended on the new phrases.

## Deviations

None yet.

## Evidence

## Review triage
