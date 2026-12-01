---
status: draft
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
  - tests/test_look_character.py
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
2. In `app/static/index.html` near the character CSS at line 21, the registry at line 1473, the mood update at line 2368, and the frame loop at line 2525, implement the six signatures above. Use CSS for local transforms and opacity and the existing live state for their start and stop. Use the real ask state for Moth and Pocket Storm even when decorative reactions are off. Use the existing yawn fidget phase for the Diver, the sleepy-to-awake edge for the Ghost, and live talk state plus the eye rig's idle lid for Ember. Use a small surprise response through the shared squash for Wax Seal so the eyes and the body move together. Gate the new effects to the live body and active character, keep the gallery at rest, and disable new motion under reduced motion. Preserve normal notification and weather behavior and keep the status badge clear. Leave the generic reaction art table alone. Verify with the trigger, rest, and reduced-motion checks in step 3.
3. Extend `tests/test_look_character.py:14` to cover all six server IDs. Extend `tests/test_character_fit.py:126` and `tests/character_fit.mjs` near the per-character cases at line 115 and fit loop at line 332. Reuse registry, eye geometry, contrast, save/reload, and fit checks. Cover all six names in the gallery at 60% and 100%, including keyboard selection and focus restoration. Check live and gallery eye colors with the same custom look. Drive actual ask, yawn, sleepy-to-awake, talk, and surprise inputs, check the rendered change and return to rest, repeat with reduced motion, and confirm an active badge is visible and clear of moving art and eyes. Measure viewport bounds at rest and in motion for each face and each accessory it advertises. Step browser time or sample animations directly where using the old wall-clock wait for every new accessory would exceed the existing 1,800-second per-file limit. Leave the original characters' existing checks intact. Record the measured runtime.
4. In `docs/GUIDE.md` near the character table at line 390, add the six selectable names and IDs. Create a preview contact sheet outside the branch with all six rendered through the existing headless browser at the same companion scale on light and dark backgrounds. Use the existing CDP screenshot pattern in `tests/character_fit.mjs` and compose the captures with an available local image tool. Inspect the resting sheet and a frame of each signature motion for crowding, clipping, and legibility. Remove temporary capture hooks from the diff and link the sheet in the handoff.

## Tests

- `node --check tests/character_fit.mjs` and `git diff --check`.
- `python3 -B .github/ci/run_tests.py test_look_character.py test_character_voice.py test_react_art.py test_react_fit.py test_settings_fit.py`. All five pass, including the existing reaction budget and voice behavior.
- `python3 -B .github/ci/run_tests.py --deadline 1800 test_character_fit.py test_accessories_fit.py`. Both files pass with the six new faces exercised and the existing Snowflake pixel comparison intact. Use the repo's GPU-disabled headless browser.
- `graphify update .` after editing code. Verify that the preview contains all six faces on both backgrounds and that all signature frames were inspected.

## Rollback

Revert the implementation commits. Existing selections and voices keep working. The existing server fallback covers a face ID saved by the newer build when an older build reads it.

## Deviations

None yet.
