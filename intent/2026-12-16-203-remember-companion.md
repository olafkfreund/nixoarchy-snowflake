---
status: approved
issue: 203
author: olafkfreund
---

# Intent: "Remember that…" works in Nixi mode (companion half)

The companion half of olafkfreund/nixi-nixarchy#248. That issue's intent and spec are approved
(`intent/` and `spec/2026-12-16-248-remember-in-nixi-mode.md` in nixi-nixarchy). Its bridge half, a `remember`
message that writes one fact to `LEARNED.md` and answers with an ack, merged in olafkfreund/nixi-nixarchy#252.

## Problem

In Nixi mode the page skips its "remember that…" handler (`app/static/index.html:4859`, `!info.bridge`). The
phrase goes to the agent as an ordinary request, so nothing is reliably saved, and at Guide the agent's own
`LEARNED:` lines are blocked by design. The bridge can now save a fact on request, but nothing in the companion
sends it there.

## Proposed outcome

- **O1.** In Nixi mode, at Guide and at Mechanic, "Remember that I use Thunderbird" saves the fact through the
  bridge, and Nixi says he will remember it.
- **O2.** When the fact can't be saved (nothing to save, the bridge busy or refusing, or text the companion
  never stores), Nixi says why instead of claiming he already had it.
- **O3.** A question never saves anything: "Remember what I use?" and "Remember that I use Thunderbird?" go to
  the agent as questions.
- **O4.** Outside Nixi mode, "remember that…" works exactly as today and writes `memory.json`.

## Affected users and systems

- `app/server.py` (`/api/memory` and a new bridge call) and `app/static/index.html` (the `MEM_ADD` handler).
- Users in Nixi mode on p620 and razer; p510 only with the owner's OK.
- The bridge's `LEARNED.md` (`~/.local/share/nixi/`), which every later Nixi chat reads.

## Constraints

- Keep every refusal the standalone path has: text that mentions a WhatsApp contact (`whatsapp.mentions`,
  `app/server.py:650`) is never stored, in either mode.
- The request must not break a running turn: the turn's reader owns the bridge's stdout, so the memory request
  may read it only while holding that same lock, and must give it back on every path.
- No change to the bridge, to standalone memory, or to "forget…" and "what do you remember" (a later follow-up,
  as #248's spec says).
- Tests run under a throwaway HOME (`nixi_env`), never the real one.

## Open questions

None.
