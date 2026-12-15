---
status: approved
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

- **Camera off.** With `info.camera` off, not a follow-up, no attachment, and a camera request or `CAMLIVE_ON`
  matching, `send()` answers
  locally "My camera is off. Turn it on in Settings → Camera." Nothing goes to the agent and no picture is taken.
  `LOOK_THIS` ("look at this" = the screen) and `CAMLIVE_OFF` are left out, and a request with an attachment goes
  on as today.
- **Longer requests.** A new builder `CAM_START` lets "look at me", "how do i look" and "what am i
  (wearing|holding)" start a longer request. The phrase must be followed by punctuation that is itself followed by
  a space or the end (`, . ! ? ; : — – -`), or by "and", "today", "now", "right now" or "honestly" followed by a
  space, punctuation or the end. "read this", `LOOK_THIS`, `CAMLIVE_ON` and `CAMLIVE_OFF` stay whole-request
  (`CAM_SAY`). The whole text goes to the agent with the picture, as today.
- **Old matches kept (spec r2).** A camera request is the old whole-request `LOOK_CAM` (all four phrases) or the
  new longer-request match, so "look at me please" still counts.
- **Follow-ups (spec r2).** With `opts.follow` (speech right after he answered, no "hey Nixi"), only the
  whole-request match opens the camera, as today, and the camera-off reply is not given: the request goes to the
  agent, which may ignore it.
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
   - After `CAM_SAY` (`:4693`), add (spec r2):
     ```js
     const CAM_START=(p)=>new RegExp('^(?:hey\\s+nixi[,\\s]+)?(?:(?:please|can you|could you|nixi)[,\\s]+)*(?:'+p+')'
       +'(?:\\s*[,.!?;:\\u2014\\u2013-](?=\\s|$)|\\s+(?:and|today|now|right now|honestly)(?=[\\s,.!?;:]|$))','i');
     const LOOK_CAM_START=CAM_START('look at me|how do i look|what am i (?:wearing|holding)');
     const lookCam=(t,follow)=>LOOK_CAM.test(t)||(!follow&&LOOK_CAM_START.test(t));   // a follow-up: whole request only
     ```
     `LOOK_CAM` (`:4694`) stays as it is.
   - In `send()`, before the `LIVE_ON` line (`:4855`):
     ```js
     if(!info.camera && !opts.follow && !atts.length && (lookCam(text,false)||CAMLIVE_ON.test(text))){ capShow(); setYou(text);
       replyLocal(pageLine('page.cam_off',"My camera is off. Turn it on in Settings → Camera.")); poke('wink',1000); return; }
     ```
   - `:4863`: `LOOK_CAM.test(text)` becomes `lookCam(text,opts.follow)`.
   - `app/lang/en.json`: `"page.cam_off": "My camera is off. Turn it on in Settings → Camera."` next to
     `page.live_wasnt`.
   - `tests/camera_fit.mjs`:
     - The stub records `say` calls into `window.__said` (cleared by `reset()`).
     - Part 1, camera on, takes a picture and sends the whole text: "look at me and tell me what you think of my
       shirt", "how do I look today, honestly?", "what am I wearing? be honest", "Hey Nixi, look at me, what do you
       think?". Check one camera attachment and `__ask[0].prompt` equal to the text said.
     - Part 1 picture list adds "look at me please" and "what am I holding Nixi?" (old matches kept).
     - Part 1 text list adds: "how do I look for large files?", "look at me later", "what am I wearing out
       tonight", "look at me.txt in the project", "how do I look today's orders up?". The check stays "no camera":
       "look at this stack trace" still shoots the window as today, and that case asserts the full `attach` is
       exactly the window shot.
     - Follow-ups: with `{follow:true}`, Camera on, "look at me and tell me about my shirt" sends no camera and
       "look at me" sends one; Camera off, "look at me" goes to the agent (`__ask.length` 1) with no local reply.
     - Part 2, camera off: "look at me", "how do I look?", "read this", "watch me" and "look at me and tell me
       about my shirt" each give `__ask.length` 0, `__cap.length` 0 and one `__said` line containing "camera is
       off" and "Settings → Camera". "look at this" still shoots the window (existing case). "read this" with one attachment in `atts`
       goes to the agent (`__ask.length` 1) with exactly that attachment and no camera. Replaces the existing `r2` case, which expected "look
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

- **Step 1, `app/lang/nb.json` and `app/lang/pl.json`.** `tests/test_lang.py:369` requires every English key in
  every language file, so English alone (as planned) fails it. Both get a translated `page.cam_off` line, in the
  style of their `phone.off` lines.
- **Diff review, the matcher.** After "how do I look" only `.`, `!` or `?` followed by a space or the end counts as
  the phrase's end (not a comma or dash), so "How do I look, without sudo, for …" stays text. An em or en dash
  counts directly after "look at me", "what am I …" and the continuation words, with no space needed. "how do I
  look, honestly?" no longer takes a picture; it fails safe.
- **Owner request (2026-12-15, "How do I look" or "read what I'm holding" should work).**
  - After "how do I look", a comma counts when at most 4 more words follow ("how do I look, honestly?"). "How do I
    look, without sudo, for files owned by root?" (7 words) stays text.
  - New camera-only phrases that may stand alone or start a longer request: "read / look at what I'm holding (up)",
    "read / look at what I'm showing you", "look at what I'm wearing" (I'm, Im, I’m or I am). They reach the
    camera-off reply too, through `lookCam`.
  - GUIDE's first row lists them.
- **Diff review, camera off.** The camera-off reply also needs no `opts.attach`, so a camera quick action goes on
  to the server's camera check as before.
- **Diff review, GUIDE.** The follow-up sentence says "outside camera live view", and that live view sends a
  picture with everything said.

## Evidence

- 1 red: new cases on the old page → `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_camera_fit.py` → FAILED, 9 CUT lines (the 4 longer requests, the 5 camera-off replies)
- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_camera_fit.py test_lang.py test_camera.py` → 3/3 files passed
- 2: docs/GUIDE.md (## Camera: camera-off line, longer requests in the first row, whole-request note on the second, follow-up note; read back)
- review red: the review's cases on 28a57d6 → `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_camera_fit.py` → 0/1 files passed, 4 CUT lines (2 dash requests, the sudo question, the quick action)
- review: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_camera_fit.py test_lang.py test_camera.py` → 3/3 files passed
- suite: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py` on e7d0f82 → 113/113 files passed
- owner red: the new phrase cases on e7d0f82 → `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_camera_fit.py` → 7 CUT lines
- owner: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_camera_fit.py test_lang.py test_camera.py` → 3/3 files passed
- O1: tests/camera_fit.mjs (camera off: 5 local replies naming Settings → Camera; attached "read this" keeps its attachment; follow-up goes to the agent)
- O2: tests/camera_fit.mjs (4 longer requests: one camera attachment, whole text as the prompt)
- O3: tests/camera_fit.mjs (12 text cases incl. "look at me.txt in the project", "how do I look today's orders up?"; follow-up longer request; "look at this stack trace" carries only the window shot)

## Review triage

- codex r1: 5 findings
- codex r1 F1 [blocker] "look at me.txt in the project" and "how do I look today's orders up?" match the proposed CAM_START => fixed (spec r2 and plan: punctuation and words must be followed by a space, punctuation or the end; both in the text list)
- codex r1 F2 [blocker] a follow-up heard without "hey Nixi" can open the camera before the agent can answer [ignore] => fixed (spec r2 and plan: follow-ups use the whole-request match only and get no camera-off reply; follow-up tests)
- codex r1 F3 "look at me please" and "what am I holding Nixi?" stop matching => fixed (spec r2 and plan: LOOK_CAM kept, the longer match only adds)
- codex r1 F4 "look at this stack trace" still sends a screen shot, so "stays text" is ambiguous => fixed (spec r2: O3 means no camera; the case asserts the full attach is the window shot)
- codex r1 F5 two O1 assertions pass with behaviour missing => fixed (plan: the reply must name Settings → Camera; the attached ask must keep exactly its attachment)
- codex-diff r1: 4 findings
- codex-diff r1 F1 [blocker] "How do I look, without sudo, for files owned by root?" takes a picture => fixed (only a sentence end after "how do I look"; negative case)
- codex-diff r1 F2 a camera quick action whose prompt is "read this" gets the camera-off reply => fixed (guard also checks opts.attach; quick-action case)
- codex-diff r1 F3 GUIDE's follow-up promise ignores camera live view => fixed (qualified "outside camera live view")
- codex-diff r1 F4 a dash after a continuation word or the phrase isn't accepted => fixed (em and en dash accepted; two positive cases)

