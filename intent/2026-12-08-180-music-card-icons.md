---
status: approved
issue: 180
author: olafkfreund
---

# Intent: Icon buttons on the music card

## Problem

The music card has five text buttons: Pause/Play, Next, Quieter, Louder and Lyrics (`app/static/index.html:1044`).
The card is narrow, so they wrap onto two rows. That makes the card taller than it needs to be, and it covers more of
the desktop and of Nixi.

## Proposed outcome

- **One row:** the five controls are icons and fit on a single row in the card.
- **The same behaviour:**
  - Pause still turns into Play, now as an icon.
  - Lyrics still opens and closes the lyrics.
- **Still clear to everyone:** each button keeps its name, both for screen readers (`aria-label`) and as a tooltip on
  hover.

## Affected users and systems

- The music card in `app/static/index.html`: its markup, its CSS (`#musCard .mbs`, `:587`) and the Play/Pause swap
  (`:2371-2372`).
- The tests that click these buttons by text, if any.
- Everyone who uses Nixi's music card, on both hosts, after a release and deploy.

## Constraints

- **Accessibility isn't cut:**
  - every button keeps an accessible name and a visible tooltip;
  - the keyboard focus stays visible;
  - the hit area is no smaller than today's.
- **No new dependency** and no icon font. Small inline SVGs drawn in `currentColor`, so they follow the theme.
- **The look matches the card:** the same button style and colours.

## Open questions

- **Icons or text with icons?** The choice is icons only, or icon plus a short label. I lean towards icons only, with
  the name in a tooltip: a label brings back the wrapping.
- **The lyrics icon:** a speech-bubble or a "text lines" icon. I lean towards text lines, because a speech bubble reads
  as chat.
