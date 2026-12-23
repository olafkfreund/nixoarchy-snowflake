---
status: approved
issue: 239
tiers:
  1: "light — one test file, under 10 changed lines, checked by the test itself run in a loop under load"
reviewers:
  - claude     # fresh Opus diff review (agent-team on); no plan review: the only step is light and has a check
files:
  - plan/2026-12-22-239-code-trail-flake.md
  - tests/code_trail_fit.mjs
dependencies: []
---

# Plan: test_code_trail_fit — a focused card through the page's own focus

## Why

`test_code_trail_fit` failed once in CI on "a focused card takes the sheet's place" (PR #237, run
51030157799) and passed on rerun. Check (f) in `tests/code_trail_fit.mjs:51` sets
`document.body.dataset.focus='answer'` by hand and calls `CP.sync()`. But the page's frame loop
calls `focusSync()` (`app/static/index.html:3005`), which recomputes the focus from
`stageFocus()` (`index.html:2366`) on every frame and calls `CP.sync()` again when it differs.
With no real card open, the next frame puts the focus back to `work` and the sheet shows again.
The check passes only when its 60 ms poll lands before that frame, which is usually true on an idle
machine and not always under CI load. A scout suggested the 400 ms `stageVisSync` interval; it
only posts the stage region and does not touch the focus.

## Proposed outcome

- **O1.** Check (f) drives the focus through the page's own rule, so no frame can undo it, and
  the test passes 50 times in a row under CPU load.

## Design

In check (f), hold an event focus with the page's own `evHold(4000)` (`index.html:2365`):
`stageFocus()` then returns `event` until it ends, and `CP.sync()` hides the sheet for `event`
as for `answer` (`index.html:7198`). To bring the sheet back, end the hold with
`evUntil=0`. The checks and their wording stay as they are. The page does not change.

Rejected: stubbing `focusSync` or `stageVisSync` (tests a page that does not exist); a longer
wait (does not remove the race).

Risk: an event-focus reaction or a stage could also react to the hold; none is open at this
point of the test.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 check (f) uses the page's focus rule and passes 50 times under load | `nix develop .#ci -c python3 -B tests/test_code_trail_fit.py` 50 times while `stress-ng --cpu 0` (or a parallel test loop) runs: 50/50 pass; before the change, the same loop under load fails at least once (red), or the frame-loop reset is shown by reading `document.body.dataset.focus` 100 ms after the hand-set value | pre-merge |

## Steps

1. `tests/code_trail_fit.mjs:51-53`: replace `document.body.dataset.focus='answer'; CP.sync()`
   with `evHold(4000)`, and `delete document.body.dataset.focus; CP.sync()` with `evUntil=0`. →
   verify by the O1 loop.
   Deps: none. Traps: tests use `nixi_env` and headless Chromium with `--disable-gpu`, as the
   test file already does. Skills: none.

## Post-merge

None.

## Tests

`nix develop .#ci -c python3 -B tests/test_code_trail_fit.py` → OK, 50 times under load.

## Rollback

Revert the commit.

## Deviations

- Step 1 holds the focus with `evHold(8000)`, not 4000: as long as `waitFor`'s 8 s limit, so a
  stalled poll cannot land after the hold ends (Opus diff review r1 F1).

## Evidence

- 1: `nix develop .#ci -c python3 -B tests/test_code_trail_fit.py` 50 times with 32 `yes` processes on 64 cores → pass=50 fail=0
- 1 red: the same loop with origin/main's tests/code_trail_fit.mjs, 30 times under the same load → pass=28 fail=2
- O1: `tests/code_trail_fit.mjs` check (f) uses `evHold(4000)` / `evUntil=0` → 50/50 under load

## Review triage

- claude-diff r1: 2 findings
- claude-diff r1 F1 the 4 s hold is shorter than waitFor's 8 s, so a long stall can still race => fixed (evHold(8000), Deviations)
- claude-diff r1 F2 the check now drives event focus while its wording says a card => fixed (the comment says CP.sync treats event focus as a card's; answer focus stays covered by tests/stage_focus_fit.mjs)
