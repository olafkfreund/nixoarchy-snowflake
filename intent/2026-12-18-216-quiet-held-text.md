---
status: draft
issue: 216
author: olafkfreund
---

# Intent: text held back during quiet must not expire unseen

## Problem

While Nixi is quiet (`quietNow()` in `app/static/index.html`: meeting, phone call,
do-not-disturb, locked screen or fullscreen), he holds back what he would have said or
shown. Some of it then expires before quiet ends, and the user never sees it:

- Agent summaries wait in `agentQ`. `agentTick` drops any older than `AGENT_STALE`
  (120 s), and returns early while `quietNow()`, so a quiet spell longer than two minutes
  loses every summary queued in it. The queue also keeps only the last 3.
- Server nudges carry a deadline (600 s for most kinds, `Nudge` in `app/server.py`).
  `nudgeDrain` deletes them once it passes, and does not run while `quietNow()`.
- Notification cards (WhatsApp, missed calls) wait in `notifyQ` and are dropped after
  4 s for the shell to show at 5 s. Whether a card held through quiet reaches the user
  is not confirmed yet.

This predates #215. But #215 made "meeting" cover much more time (MeetingAI recordings,
calendar meetings in progress, no Desktop companion opt-in needed), so hour-long quiet
spells now hit it often. Losing an agent's "done, tests pass" summary is the worst case:
the user has no other place it shows up in Nixi.

## Proposed outcome

- **O1.** An agent summary that arrives during quiet is still visible to the user, as
  text, after a quiet spell of any length (tested with 60 minutes), and is never spoken
  aloud for having been held.
- **O2.** A nudge held during quiet is shown as text when quiet ends, unless it was
  dismissed or replaced in the meantime, instead of being deleted at its 600 s deadline.
- **O3.** A WhatsApp or missed-call notification that arrives during quiet is visible to
  the user after quiet ends (from Nixi or the shell), not lost.
- **O4.** Nothing held back makes a sound or speaks, during quiet or when it ends. What
  is not quiet today (no meeting, no call) behaves exactly as now.
- **O5.** When many items pile up in a long quiet spell, the user is not flooded when it
  ends: they are shown at most a few at a time or summed up, and none of them is lost.

## Affected users and systems

- `app/static/index.html`: `agentIn`, `agentTick`, `nudgeDrain`, `notifyDrain`, the
  situation handler that marks queues `quiet`.
- `app/server.py`: `Nudge` deadlines, and the shell hand-back for notifications if O3
  needs it.
- All hosts running Nixi (p620, razer, p510) after a nixos_config bump. Owner desk check
  needs a real meeting on p620.

## Constraints

- Never speak or play a sound for held text (the #215 rule: quiet means silent).
- Agent summaries that arrive while not quiet keep their current spoken behaviour.
- Keep the existing turn-taking guards (`agentBusy`, `/api/agent-say/check`).
- No new dependency. Tests run under `nixi_env`, never the real HOME or runtime dir.
- p510 deploy needs the owner's OK.

## Open questions

1. When should held text show: during quiet, silently in the caption or a badge, or
   only when quiet ends? (The issue allows either. Showing it during a meeting puts text
   on a screen that may be shared.)
2. Which quiet reasons does this cover: only meeting and phone call, or also DND, locked
   screen and fullscreen? (Locked screen: nobody sees text shown then, so it must wait.)
3. Is there an upper bound after which held items may expire, e.g. a summary from an
   agent turn that a newer turn of the same agent already superseded?
