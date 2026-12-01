---
status: approved
issue: 155
intent: intent/2026-12-01-155-six-nixi-faces.md
---

# Design for six new Nixi faces

## Design

Add six built-in characters to Settings → Look in the order below. Draw the art as original SVG in the character registry in `app/static/index.html`, using the existing body, paint, and foreground/background layers. Render the same art in the live companion and gallery. Use fixed palettes for the illustrated bodies and eye surrounds, with the existing live and gallery eye-color controls still applied to the eyes. Keep the current defaults, saved choices, and per-character voice behavior. Register the six IDs in `app/server.py` so they survive saving and reload.

| Face and ID | Art direction | Live motion |
| --- | --- | --- |
| Moth, `moth` | Soft charcoal head, folded wings with broad ivory markings, cream eye surrounds, and two short antennae | One small wing twitch at intervals when idle. The antennae perk up when Nixi asks for attention. |
| Deep-Sea Diver, `deep-sea-diver` | Round brass helmet with a blue-green porthole, oversized eyes, and a few broad scuffs and rivets | One bubble rises from the collar during the existing yawn fidget. |
| Pocket Storm, `pocket-storm` | Low slate cloud, pale eyes, and a single amber lightning seam below the eye line | The seam gives one brief brightness pulse when Nixi asks for attention. |
| Porcelain Ghost, `porcelain-ghost` | Ivory sheet silhouette with a scalloped hem, ink-dark eye surrounds, and a cool blue rim | The hem lifts once when the face leaves the sleepy state. |
| Ember, `ember` | Angular charcoal coal with a split orange seam and soft upper lids at rest | The seam grows brighter while Nixi speaks and settles when speech ends. |
| Wax Seal, `wax-seal` | Burgundy wax with an uneven pressed edge, a recessed inner ring, and inset eyes | The seal briefly compresses and springs back on surprise, using the shared facial and body motion. |

Keep expressive eye movement, blinking, speech, and gaze on the shared eye rig. Use eye surrounds, the porthole, or the pressed ring to define each face without covering the eyes in animated states. Use broad shapes and a visible rim on light and dark backgrounds. Give each face its own tested accessory fit list and anchor positions in the registry.

Use existing attention, mood, yawn, and speech state to drive the signature motions. Keep the motions in the live renderer. Gallery tiles use the resting art. Under reduced motion, keep stable art and retain the ordinary alert badges. Leave room for those badges and keep the companion's regular notification and weather behavior. Do not expand the generic reaction art table to enumerate the new faces' idle and speech effects.

## Alternatives rejected

- Raster images would duplicate the live and gallery art and make it harder to animate the existing eye rig.
- A single themed silhouette with different colors would be hard to distinguish at companion size.
- Separate per-face controls would add settings for behavior the existing Look and reduced-motion controls cover.

## Risks

- Eye surrounds, glass rims, antennae, and the bubble can crowd gaze extremes, the window edge, or a badge. The geometry checks need to include moving states and only advertise accessories that fit.
- Character-specific eye treatment could obscure user colors or look different in the gallery. Compare live and gallery rendering with custom eye colors and the default look.
- Six more tiles can make the Look panel harder to navigate at small sizes. Check that the last tile is reachable by keyboard and visible when scrolled into view.
- Six full fit runs could overrun CI's existing budget. Reuse the character harness and check its runtime before deciding how to group the cases.

## Verification

- Use the repo's software-rendered headless harness. For each face, select it from Look, confirm it appears in the live renderer and survives reload, and check eye clearance and viewport fit in representative expressions, gaze extremes, talking, and its signature motion. Check every advertised accessory against the face geometry.
- Trigger each signature motion in isolation and verify it settles or pauses as designed. Repeat with reduced motion enabled. Check that an active status badge remains visible and clear of the eyes and animated art.
- Check the Look gallery at 60% and 100%, including keyboard access to all six additions and the existing selection and save behavior.
- Run the existing character, settings, and reaction checks. Verify the existing Snowflake still matches the baseline rendering and the new IDs are accepted by the server.
- Capture a headless contact sheet of all six faces at actual companion scale on light and dark backgrounds. Inspect the resting art, then inspect a frame of each signature motion for fit and readability.
