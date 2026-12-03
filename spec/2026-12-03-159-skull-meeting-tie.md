---
status: approved
issue: 159
intent: intent/2026-12-03-159-skull-meeting-tie.md
---

# Skull meeting tie design

## Design

Give Skull's meeting tie its own placement in the existing accessory renderer in `app/static/index.html`. Place the knot immediately beneath the jaw with a small visible gap. Keep the existing red tie silhouette and shorten it at this placement, using the rendered fit to choose the size. The tie should still read as a tie at normal companion size, and its tip should remain inside the window while the character moves.

Keep the tie's existing meeting trigger, fade, and motion behavior. Keep the scarf on the shared neck anchor and preserve the existing tie placement on other characters. The tie placement applies whenever Skull wears it, including with halo or rain, and needs no change to weather, calendar, or status cue placement. It should compose with the overlay spacing work in #153.

## Alternatives rejected

- Moving Skull's shared neck anchor would also move its scarf.
- Turning off the tie on Skull would remove a visible meeting cue.
- Moving the full-size tie down would consume more of the limited space beneath the jaw and could clip its tip during motion.

## Risks

- The knot may clear the teeth in the resting pose and still cross the jaw when the face moves. Check the tie and jaw in the same animation samples, including painted stroke clearance.
- Over-shortening could make the tie hard to recognize. Inspect rendered previews at normal companion size.
- A placement tied to rain or a skin would leave the defect in other meeting states. Exercise Skull both on its own and with halo and rain active.

## Verification

- Extend the existing software-rendered Chromium fit tests to drive the real meeting state. Check Skull with the tie alone and with halo and rain active. At rest and through representative motion, require a visibly drawn tie, a clear gap to the jaw and tooth row, and the full tie inside the viewport. Verify the new check fails on the original renderer and passes on the fix.
- Check that the tie clears when the meeting ends. Preserve Skull's scarf placement and another character's meeting tie. Exercise reduced motion and inspect the normal-size Skull preview with the same cue combination as the report.
