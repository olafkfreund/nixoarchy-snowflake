---
status: draft
issue: 272
author: olafkfreund
---

# Intent: Nixi mode's screen look is as strict as screenshots

## Problem

#265 made direct-mode screenshots (`capture`) refuse in two cases that Nixi mode's screen look (`capture_screen`)
still lets through:

- **Different sessions.** The window list, the lock check and the picture come from three separate lookups. With two
  Hyprland sessions running, or a leftover setting, they can be about different sessions. The look can then approve
  one screen and photograph another.
- **Unclear lock state.** When Hyprland answers but does not say whether the screen is locked, the look treats it as
  unlocked. It already refuses when Hyprland does not answer at all.

Found by reading the code during #265; not reproduced on a running Nixi. Both need an unusual setup.

## Proposed outcome

- **O1.** A screen look is refused, and no picture is taken, when Nixi cannot confirm that the window list, the lock
  check and the picture are about the same Hyprland session.
- **O2.** A screen look is refused when Hyprland's answer does not say whether the screen is locked.
- **O3.** On an ordinary single Hyprland session with nothing private on screen, the screen look works as it does today.

## Affected users and systems

- People who use Nixi in Nixi mode and ask him to look at the screen.
- `app/server.py` (`capture_screen`, `_screen_check`), `tests/test_screen_look.py`, `tests/test_capture_privacy.py` and
  `docs/GUIDE.md`.
- p620 passes both checks today: one live session whose socket matches, and both monitors report their lock state
  (Hyprland 0.57.0, checked 2026-12-30). razer was not reachable and is not checked.

## Constraints

- Reuse the checks `capture` already has; no second version of them.
- Direct-mode screenshots, the consent card and the camera stay as they are.
- A refusal never names a window title or an app.
- The repository is public: this branch is pushed only together with the fix.

## Open questions

1. **Hyprland versions that never report the lock state.** With O2 every screen look is refused there, as direct-mode
   screenshots already are. Proposed: accept that, and say so in the guide. The alternative is to keep allowing the
   look on those versions, which leaves the gap open for them.
