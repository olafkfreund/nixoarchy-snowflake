---
status: approved
issue: 221
author: olafkfreund
---

# Intent: text held back during do-not-disturb, a locked screen and fullscreen

## Problem

#216 made held text survive meetings and calls. The other three holds still lose it or
leak it:

- Agent summaries finished during do-not-disturb, a locked screen or fullscreen are
  refused (`agent_say_ready`), so the user never sees them.
- Items queued during those holds are not marked silent (`quiet()` / `quietSound()` cover
  meeting and call only), so they can be spoken or chime once the hold ends.
- Nudge deadlines keep running while held, on the server and in the page queue, so a
  nudge can expire before the user could see it.
- Delegated notification rows are shown, and marked seen, on a locked screen.
- WhatsApp and missed-call cards are consumed during fullscreen (neither path checks it).
  Locking clears pending WhatsApp cards: a deliberate privacy cleanup that must stay.

## Proposed outcome

- **O1.** An agent summary finished during do-not-disturb, a locked screen or fullscreen
  is shown as text once the last hold ends, however long it lasted; a newer summary from
  the same agent replaces the older one.
- **O2.** Nothing queued during any of these holds is spoken, voiced or chimes, during the
  hold or after it ends.
- **O3.** A nudge with the default lifetime survives the hold; a newer nudge of the same
  kind still replaces it and a workout's explicit window still applies.
- **O4.** On a locked screen Nixi neither shows nor marks seen a delegated notification
  row; a row already showing is removed when the screen locks.
- **O5.** WhatsApp and missed-call cards wait through fullscreen and show once after it;
  locking still discards pending WhatsApp cards and their senders.

## Affected users and systems

The companion only: `app/server.py`, `app/static/index.html`, their tests, `docs/GUIDE.md`.
Every desktop running Nixi. No bridge change.

## Constraints

- Privacy first: nothing shows on a locked screen; lock keeps clearing `WA_PENDING`.
- Meeting and call behaviour from #216 stays as it is (text shown now, never sound).
- No new setting.

## Open questions

Settled: do-not-disturb and fullscreen hold text until they end (the issue's title and the
#216 split); the owner pre-approved this wave's intent, spec and plan on 2026-12-21.
