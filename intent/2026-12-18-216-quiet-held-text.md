---
status: approved
issue: 216
author: olafkfreund
---

# Intent: text held back in meetings and calls must not expire unseen

Revision 2 (2026-12-18): narrowed to meetings and calls by the owner after two Codex
plan reviews. Do-not-disturb, locked screen, fullscreen, WhatsApp and missed calls moved
to #221.

## Problem

While Nixi is quiet for a meeting or a phone call, he holds back what he would have said
or shown, and some of it is lost before the meeting ends:

- Agent summaries are refused outright: `agent_say_ready` in `app/server.py` answers
  "don't speak" in a meeting or call, so `agent-say` never writes one. Summaries already
  on the page wait in `agentQ`, and `agentTick` drops any older than `AGENT_STALE`
  (120 s).
- Nudges: the server holds them while `Ambient.meeting` or `Ambient.phone_call`, and
  deletes them at their deadline (600 s for most kinds).

#215 made "meeting" cover much more time (MeetingAI recordings, calendar meetings in
progress, no Desktop companion opt-in needed), so hour-long meetings now hit this often.
Losing an agent's "done, tests pass" summary is the worst case: it shows up nowhere else
in Nixi.

## Proposed outcome

- **O1.** An agent summary that finishes during a meeting or call is shown as text while
  it lasts, however long it lasts (tested with 60 minutes), and is never spoken, then or
  after.
- **O2.** A nudge offered or pending during a meeting or call is shown as text while it
  lasts, unless a newer one of the same kind replaces it, instead of being deleted at
  its 600 s deadline. It is never spoken.
- **O3.** Nothing held makes a sound or speaks. Outside meetings and calls, including
  do-not-disturb, a locked screen and fullscreen, behaviour is exactly as today.
- **O4.** A backlog is shown one item at a time, at a readable pace, without one item
  overwriting another.

## Affected users and systems

- `app/server.py`: `agent_say_ready`, `agent_say_accept`, `/api/agent-say/check`, `Nudge`.
- `app/static/index.html`: `agentIn`, `agentTick`, the replay path, `nudgeDrain`,
  `remAllowed`, the situation handler.
- All hosts running Nixi (p620, razer, p510) after a nixos_config bump. Owner desk check
  needs a real meeting on p620.

## Constraints

- Never speak or play a sound in a meeting or call (the #215 rule).
- `/api/agent-say/check` stays the last guard before speech and must still refuse in a
  meeting or call.
- Summaries outside meetings and calls keep their spoken behaviour and limits.
- No new dependency, no change to the external `agent-say` tool. Tests run under
  `nixi_env`, never the real HOME or runtime dir.
- p510 deploy needs the owner's OK.

## Open questions

None. Decided by the owner on 2026-12-18:

1. In a meeting or call, held text shows silently while it lasts: visuals are fine,
   sound is not.
2. Only meetings and calls are in scope; the other holds are #221.
3. Nothing held expires by time. A newer summary from the same agent replaces its older
   one; a newer nudge of the same kind replaces the older one.
