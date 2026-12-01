---
status: approved
issue: 155
spec: spec/2026-12-01-155-six-nixi-faces.md
coders:
  1: codex # Draw and fit the six silhouettes in the existing SVG registry.
  2: codex # Wire the signatures to genuine live states and reduced motion.
  3: codex # Cover the new entries through the existing browser and server tests.
reviewers:
  plan: claude # Check the layout contracts, event triggers, and test runtime before approval.
  diff: claude # Check the finished Codex diff against this plan.
files:
  - app/static/index.html
  - app/server.py
  - tests/character_fit.mjs
  - tests/test_character_fit.py
  - tests/test_new_character_fit.py
  - tests/test_look_character.py
  - .github/workflows/ci.yml
  - docs/GUIDE.md
  - plan/2026-12-01-155-six-nixi-faces.md
dependencies: []
---

# Implementation plan for six new Nixi faces

Add the following built-in faces in this gallery order. Draw each in original SVG using fixed body and surround colors and the ordinary customizable Nixi eyes. Each face has a quiet resting silhouette and a recognizable live motion.

| ID and label | Body and eye surrounds | Live signature |
| --- | --- | --- |
| `moth`, Moth | Charcoal head, folded wings with broad ivory markings, cream eye surrounds, and short antennae | Small wing twitch at intervals in idle. Antennae perk up on an attention ask. |
| `deep-sea-diver`, Deep-Sea Diver | Scuffed brass helmet and broad blue-green porthole around large eyes | One bubble rises from the collar on the existing yawn fidget. |
| `pocket-storm`, Pocket Storm | Low slate cloud, pale eye framing, and a single amber lightning seam below the eyes | The seam gives one short brightness pulse on an attention ask. |
| `porcelain-ghost`, Porcelain Ghost | Ivory sheet with a scalloped hem, ink-dark eye surrounds, and a faint blue rim | The hem lifts once on leaving the sleepy state. |
| `ember`, Ember | Angular charcoal coal, orange split, and soft upper lids in idle | The seam brightens while speaking and settles when speech ends. |
| `wax-seal`, Wax Seal | Burgundy wax, an uneven stamped edge, a pressed ring, and inset eyes | A brief compression and spring back on surprise, synchronized with the existing face and body. |

## Steps

1. In `app/static/index.html` near lines 1438–1510 and 2111, add the six records and their SVG art using the existing `ball`, `paint`, `back`, and `front` fields. Extend `app/server.py:448` with the same IDs. Use the existing gallery and voice selectors, which derive from the registry. Give each face explicit anchors, a suitable `faceBox`, and a conservative accessory fit list that will be tested in step 3. Keep the ink inside the established character envelope and check fixed accents against their outlines. Put eye surrounds beneath the shared eyes. Mark solid foreground leaf art that has to clear the eyes with `.avoid`. Preserve customized pupil and sclera colors, plugin fallback behavior, and existing saved settings. Verify with the server whitelist test and the registry, contrast, eye-clearance, and persistence cases in step 3.
2. In `app/static/index.html` near the character CSS at line 21, the registry at line 1473, the mood update at line 2368, and the frame loop at line 2525, implement the six signatures above. Use CSS for local transforms and opacity and the existing live state for their start and stop.
   - Run the Moth wing twitch from a slow CSS keyframe with a short active phase, scoped to the live body in `.m-idle`. Pause it under `body.still`, and disable it under reduced motion. Use the initial 700 ms of a fresh `attnPend.at` for both antennae and the Storm seam. Trigger from the actual attention event independently of decorative reactions or the general pleading mood. Both settle after the pulse even when the ask badge remains.
   - Use the existing yawn fidget phase for the Diver and the sleepy-to-awake edge for the Ghost. The bubble is hidden outside the yawn. The hem starts at rest, lifts once, and returns to rest.
   - Use live talk state for Ember's seam. Set a small Ember-specific idle lid value in the shared eye rig and reuse that resting value in `miniNixi` with the existing eye path logic. Preserve the other moods and other faces' eye geometry, and keep eye-color controls wired to the resulting paths.
   - Add a small Wax Seal-only impulse to the existing surprise squash, gated by reduced motion, so the body and eyes move together and the normal surprise behavior remains intact.
   - Scope new motion to the live body, keep gallery art at rest, and reset transient effects on character change. Under reduced motion retain the resting art and normal badge behavior. Preserve notification and weather logic and leave the generic reaction art table alone. Verify all effects with step 3.
3. Extend `tests/test_look_character.py:14` to cover all six server IDs. Extract just the reusable browser/server fixture from `tests/test_character_fit.py` and keep the original test cases in place. Add `tests/test_new_character_fit.py` to run all six IDs through `tests/character_fit.mjs`, with a missing registry ID treated as a failure. In `.github/workflows/ci.yml` at the fast and slow runner commands, exclude the new file from the fast run and add it to the existing slow run with its own 1,800-second per-file limit. The previous slow runner took 36m49s for its existing two files, so giving the new cases a separate file leaves room within the 75-minute job without raising either limit. Record all three file runtimes. Use focused frame sampling for the new checks if they approach the deadline.
   - Reuse the registry, eye geometry, contrast, save/reload, and fit checks in `tests/character_fit.mjs` near lines 115 and 332. Click the existing companion size controls for 60% and 100%. Send real CDP keyboard input to reach and activate a tile, check focus restoration after save, and verify the gallery shows all six names and both renderers honor the same custom eyes. Check the Ember lid in live idle and in its gallery tile.
   - Drive fresh ask events with decorative reactions disabled, check the Moth twitch at idle, and trigger yawn, sleepy-to-awake, talk, and surprise through the existing inputs. Sample before, during, and after each change. Under reduced motion verify the CSS effects, bubble, and Ghost hem stay at rest and the Wax Seal does not receive its extra impulse. Require a visible active badge with separation from eyes and animated art.
   - Measure screen-coordinate bounds at rest and in motion for each face and for every accessory in its fit list. Keep the old cases and bounds. Exercise the ordinary weather presentation and include a representative fixture when a face advertises a plugin prop.
4. In `docs/GUIDE.md` near the character table at line 390, add the six selectable names and IDs. Create a preview contact sheet outside the branch with all six rendered through the existing headless browser at the same companion scale on light and dark backgrounds. Use the existing CDP screenshot pattern in `tests/character_fit.mjs` and compose the captures with an available local image tool. Inspect the resting sheet and a frame of each signature motion for crowding, clipping, and legibility. Remove temporary capture hooks from the diff and link the sheet in the handoff.

## Tests

- `node --check tests/character_fit.mjs` and `git diff --check`.
- `python3 -B .github/ci/run_tests.py test_look_character.py test_character_voice.py test_react_art.py test_react_fit.py test_settings_fit.py`. All five pass, including the existing reaction budget and voice behavior.
- `python3 -B .github/ci/run_tests.py --deadline 1800 test_character_fit.py test_accessories_fit.py test_new_character_fit.py`. All three pass, with all six new faces exercised and zero skips for them. Keep the existing Snowflake pixel comparison intact. Use the repo's GPU-disabled headless browser.
- `graphify update .` after editing code. Verify that the preview contains all six faces on both backgrounds and that all signature frames were inspected.

## Rollback

Revert the implementation commits. Existing selections and voices keep working. The existing server fallback covers a face ID saved by the newer build when an older build reads it.

## Deviations

Moth's ask badge is centered higher and drawn slightly smaller to give its antennae room. It keeps the same attention behavior, including in reduced motion.
