---
status: approved
issue: 265
author: olafkfreund
---

# Intent: Private windows stay out of direct-mode screenshots

## Problem

Nixi has two ways to take a picture of the screen.

- **Nixi mode's screen look** (`capture_screen`, #197) checks for private windows before and after the shot: password
  managers, credential prompts, private browsing, one-time codes and banking pages. It also refuses when the screen is
  locked, or when a meeting, a call or an unknown overlay is in the way.
- **Direct mode's capture** (`capture`, behind `/api/capture`) checks only for mail and phone messages. A password
  manager or a private browser window that is visible ends up in the picture, and the picture goes to the model.

Direct mode's capture runs when you share a window, an area or the whole screen, and when Claude runs
`nixi-companion see` during a task. In the second case you may not be looking at what is on screen. The one-time consent
(#210) covers who receives pictures, not what is in them.

Nixi mode refuses `/api/capture`, so it is not affected there.

Found by reading the code during the Hyprfall review; not reproduced on a running Nixi.

## Proposed outcome

- **O1.** In direct mode, a window, area or full-screen picture that would show a private window is refused, whether you or
  Claude asked for it.
- **O2.** A private window that appears while the picture is being taken and is still visible right after it
  also leads to a refusal, and no picture file is left. (Changed by the owner, 2026-12-28.)
- **O3.** The refusal says what kind of window is in the way, never its title or app name.
- **O4.** When Nixi cannot tell what is on screen under Hyprland, it refuses.
- **O5.** With nothing private on screen, direct-mode pictures work as they do today.

## Affected users and systems

- People who use Nixi in direct mode.
- `app/server.py` (`capture`, `_capture`, `/api/capture`), `app/privacy.py`, their tests, and `docs/GUIDE.md`.
- "Send a screenshot to my phone", which uses the same function (question 2).

## Constraints

- Reuse the lists and checks in `app/privacy.py`; no second list.
- No weakening of the consent card, the mail and phone checks, or Nixi mode's screen look.
- Clipboard sharing stays as it is.
- The check matches window class and title, so it misses things. The docs must not promise more.
- Blacking out private windows instead of refusing is a separate, later item (H9 in #199).
- The repository is public: this branch is pushed only together with the fix.

## Decisions

Settled by the owner on 2026-12-28:

1. **Other desktops** (KDE, GNOME, Sway, X11), where Nixi cannot list the windows: allowed when you ask, with a note that
   private windows are not checked; refused when Claude asks.
2. **Your own phone:** a screenshot sent to your own phone gets the same check.
3. **Locked screen, meetings and calls:** when Claude asks, refuse in all of them; when you ask, refuse only on a locked
   screen.
