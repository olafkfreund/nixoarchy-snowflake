---
status: approved
issue: 179
author: olafkfreund
---

# Intent: Make the character fit checks deterministic

## Problem

The `fit-slow` CI job (`tests/test_character_fit.py` → `tests/character_fit.mjs`) goes red now and then on pull
requests that didn't cause it, and on main itself. Five of the last 30 CI runs failed. On 2026-12-07, four different
checks failed:

- **Pixels vs origin/main** (`character_fit.mjs:94`):
  - devil on main 13ffd45, a version-only commit;
  - snowflake on PR #178, which had no `app/` change.

  The pages were byte-identical to the base worktree, yet thousands of pixels differed, worst by 230 of 255.
- **einstein: eyes clear of `.avoid`, gaze down** (`:244`): the eyes overlapped the cheek accent once.
- **skull: meeting tie clears the jaw** (`:628`): it measured a gap of 0.06, against a minimum of 1.

Each failure passed on another run. A red job no longer tells anyone whether their change broke a character. So
people re-run, or merge over red, as happened with PR #178, and a real regression could slip through the same way.

## Proposed outcome

- **The same code gives the same result:** run against unchanged code, `fit-slow` passes every time. It fails only
  when a character's drawing or contract really changes.
- **No fault slips through:** each of the four checks still catches the fault it was written for.

## Affected users and systems

- `tests/character_fit.mjs`, and possibly its page setup in `tests/test_character_fit.py`.
- The CI `fit-slow` job.
- Contributors and agents, who read its result.
- No host or app change is expected, unless the cause turns out to be in the page.

## Constraints

- **No retries, re-run loops or blanket tolerances.** Like #146, each check's own source of variation is found and
  removed, or bounded with a stated reason.
- **Real faults still fail.** For each check, a deliberately broken drawing still fails.
- **The #176 rule:** tests never import the server under the real HOME.
- **Browsers:** headless `--disable-gpu` only.

## Open questions

- **Which approach?** Should the spec cover all four checks at once, or the pixel comparison first? The pixel
  comparison gives most of the failures, and it fails even with no change at all. I lean towards doing all four,
  because the einstein and skull failures probably share #146's cause: springs stepping in the checked frame.
- **How to prove the fix?** The failures are rare, so proving it means repeated runs. Is a local loop of N runs
  (N = 10) acceptable evidence alongside one green CI run?
