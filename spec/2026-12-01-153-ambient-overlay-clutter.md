---
status: approved
issue: 153
intent: intent/2026-12-01-153-ambient-overlay-clutter.md
---

# Spec for the Skull, halo, and rain layout

## Design

The screenshot shows the Skull with its halo, a calendar badge, rain, and a meeting tie. In `app/static/index.html`, the halo occupies the center above the face, the calendar badge uses the shared `#cue` position close to that center, and the rain cloud uses the full-size left slot for headwear. The cloud's right edge reaches into the halo's horizontal span.

When the Skull wears the halo and rain is active, use a compact rain cloud in the left slot. Keep its drops below the cloud and clear of the eyes. When the calendar badge is also visible, place it to the upper right of the halo and inside the companion window. The halo stays centered and the meeting tie keeps its existing position. Layout changes follow the current state and restore the ordinary badge position when the combination ends.

Use the existing weather group and clickable calendar badge. Preserve calendar click behavior, badge priority, weather settings, and reduced-motion behavior. Apply the compact presentation to this Skull and halo combination only.

## Alternatives rejected

- Hiding rain entirely would remove a weather cue that can fit at a smaller size.
- Moving the full-size cloud farther left would put it closer to the window edge and increase clipping risk.
- Redesigning the skull or halo would change the appearance the user chose.

## Risks

Cloud and face elements use different transform groups. Their separation needs checking in viewport coordinates while the character moves. Heavy rain needs to stay in the same compact footprint. A relocated badge must keep its full hit area within the window.

## Verification

- Extend the existing headless weather harness in `tests/weather_fit.mjs` with the Skull, halo, rain, calendar, and meeting state. Sample settled frames and moving frames. Check that the cloud, halo, and badge are visible, separated, and inside the viewport, and that the tie is visible.
- Check that the relocated calendar badge still responds to clicks and that its normal position returns when the combination clears. Exercise heavy rain and reduced motion in the same harness.
- Run the existing weather and accessory fit tests. Capture a headless preview of the combined state for visual review.
