---
status: approved
issue: 153
spec: spec/2026-12-01-153-ambient-overlay-clutter.md
coders:
  1: codex # Adjust the existing rain renderer.
  2: codex # Tie the badge position to the same renderer state.
  3: codex # Extend the existing headless regression harness.
reviewers:
  - agy # Review the draft and independently review the Codex diff for geometry and state transitions.
files:
  - app/static/index.html
  - tests/weather_fit.mjs
  - plan/2026-12-01-153-ambient-overlay-clutter.md # Record any implementation deviations.
dependencies: []
---

# Plan for the Skull, halo, and rain layout

Keep the Skull, centered halo, and meeting tie. With rain and the halo on the Skull, draw one compact rain cloud on the left, including in heavy rain, with drops below it and away from the eyes. Give the visible calendar badge a separate upper-right position. Preserve calendar click behavior, badge priority, weather settings, and reduced motion. Restore ordinary positions as soon as the corresponding active combination ends.

## Steps

1. In `app/static/index.html` near lines 2417, 2458, and 2738, derive the compact state from the active ambient focus, effective Skull character, worn halo, and settled rain. Feed that state into the existing weather frame and reduced-motion cache key. Use one rain cloud at about 0.60 scale and a center near x = −91, constrain its existing sway to the left lane, and compute the drops under the compact cloud so the full footprint stays in the viewport. Keep the existing weather eligibility, weather fades, and heavy rain coloring. Skip extra clouds only in this compact presentation alongside the existing low-effects and active-mark rules. Verify with the bounds, heavy rain, and reduced-motion checks in step 3.
2. In the same file near lines 938, 2738, and 3011, update the existing cue group's SVG transform from the same active state. Use its existing x = 8, y = −110 position by default and a trial x = 62, y = −110 when a calendar cue is visible in the compact state. Write the transform only when it changes. Leave its hit shape, listener, and priority untouched. Verify with the calendar hit and restoration checks in step 3.
3. In `tests/weather_fit.mjs` near the weather fixture at line 22 and the existing rain and reduced-motion checks near lines 72 and 90, extend the fixture to hold the meeting state and set the Skull, halo, and calendar cue. Drive the real layout. Disable the transient meeting reaction in the fixture so the tie and settled layout can be measured on their own. Sample visible bounds for the cloud and drops, halo, calendar hit circle, and tie at rest and while the weather and character move. Require positive-area bounds inside the viewport and separation between the cloud, halo, and badge. Use a browser pointer click at the badge center and assert that the existing calendar chip shows the fixture event. Check that clearing rain or removing the halo restores the ordinary badge position. Check that heavy rain uses one compact cloud with the badge visible and again with the badge hidden and `wxOn` false, since the ordinary layout already suppresses extra clouds when a badge is present. In reduced motion, check `wxSnap()` stability, three visible drops, and an unchanged compact `#cue` transform attribute across two frames. Reuse the fixture's stepped weather clock and keep fidgets disabled so samples are repeatable. The weather and the face live under different transform groups, so compare viewport rectangles for fit and separation and allow for SVG strokes. Verify that the new test catches the original layout.

## Tests

- `node --check tests/weather_fit.mjs` and `git diff --check` pass.
- Run `python3 -B .github/ci/run_tests.py --deadline 900 test_weather_fit.py test_accessories_fit.py`. Both files must run and pass, including the existing ordinary weather and accessory cases. Use the repo's headless software-rendered browser.
- Capture the settled combined state at 340 × 460 using the weather fixture and CDP `Page.captureScreenshot` in a temporary test hook, with the transient meeting reaction disabled. Save the preview outside the branch and remove the hook before committing. Inspect the preview for crowding and clipping.

## Rollback

Revert the implementation commit. The changes are limited to rendering and its regression check. The layout adds no stored settings or migration.

## Deviations

None yet.
