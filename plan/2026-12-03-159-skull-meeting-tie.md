---
status: approved
issue: 159
spec: spec/2026-12-03-159-skull-meeting-tie.md
coders:
  1: codex # Manager implements the renderer and its regression in the two existing files.
tiers:
  1: "standard — placement and transform changes checked in the live renderer"
  2: "light — existing browser checks and a headless capture, with no code edits"
reviewers:
  plan: agy # Check that the renderer and verification cover the approved fit.
  diff: claude # Check the finished diff against the plan and verify the geometry.
files:
  - app/static/index.html
  - tests/character_fit.mjs
  - plan/2026-12-03-159-skull-meeting-tie.md
dependencies: []
---

# Keep Skull's meeting tie below the jaw

Keep the visible red tie and its existing meeting trigger, fade, and motion. Only Skull gets a shorter tie with its knot just beneath the jaw. It applies with any skin and weather. The shared scarf anchor, other characters' ties, and rain, calendar, and status cues keep their current behavior.

## Steps

1. In `tests/character_fit.mjs` around the accessory cases at line 541, reuse the existing software-rendered Chromium fixture to activate the real meeting cue. Extend the Skull case to exercise the tie by itself and with halo and rain. Wait for the cue's settled visible state and sample the tie and jaw together at rest and during a representative bounce. Check jaw and tooth clearance in a common coordinate space and full painted tie bounds in viewport coordinates, allowing for SVG strokes. Require samples with a distinctly visible knot and blade, and a small positive gap below the jaw. In the halo and rain case verify both cues are active. Verify the tie fades when the meeting clears, and exercise reduced motion with one visible tie case. Keep the existing scarf and other-character checks. Run the Skull test first with the original renderer and record the overlap failure. Then, in `app/static/index.html` near `applyAnchors` at line 2189, give only Skull's tie a static outer transform around its existing knot pivot at y=58. Start with the pivot at y=92 below the jaw edge at y=88 and scale the red tie to about two thirds. Tune to the rendered clearance and keep the blade visibly recognizable at normal size. Retain the shared neck anchor for the scarf and let the inner animation keep its existing pivot and fade. The existing character-change code reapplies anchors, so switching out of Skull must restore the ordinary tie transform. Verify with the green Skull browser test, the Snowflake browser test, and the existing accessory suite.
2. Capture the finished Skull at normal size using the existing headless browser, with tie, halo, and rain active. Inspect the teeth, knot, tip, and the space around the cues. Keep the capture outside the worktree and link it at handoff. Record the red and green commands, compatibility checks, and capture in the PR. Run `graphify update .` after editing code where the repo graph exists.

## Tests

- `PYTHONPATH=tests:app python3 -B -m unittest -v test_character_fit.CharacterFit.test_skull` fails on the old tie placement and passes with the fix.
- `PYTHONPATH=tests:app python3 -B -m unittest -v test_character_fit.CharacterFit.test_snowflake` passes, including the ordinary tie fit.
- `python3 -B .github/ci/run_tests.py --deadline 1800 test_accessories_fit.py` passes with zero skips, including meeting and scarf behavior.
- `node --check tests/character_fit.mjs` and `git diff --check` pass.

## Rollback

Revert the renderer and test commit. The change adds no settings or stored data.

## Deviations

None yet.
