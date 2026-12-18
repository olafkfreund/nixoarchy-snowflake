---
status: approved
issue: 216
intent: intent/2026-12-18-216-quiet-held-text.md
---

# Spec: text held back during quiet must not expire unseen

## Design

Two kinds of quiet, one new helper in `app/static/index.html` next to `quietNow()`:

- `quietShow()`: `(SIT.meeting||SIT.phone_call)&&!SIT.dnd&&!SIT.locked&&!SIT.fullscreen`.
  Held text may be shown silently now.
- Otherwise `quietNow()` still means "hold everything until it ends".

`quietSound()` already marks queued items `quiet` (text only, no speech, no sfx) when quiet
starts and on arrival, so every path below reuses the existing text-only branch rather
than adding a new display.

### Agent summaries (O1, O4, O5): `agentIn` and `agentTick`

1. `agentIn`: before pushing, drop a queued entry with the same `from` (a newer summary
   from that agent replaces the older one). Raise the queue cap from 3 to 6.
2. `agentTick`, stale drop: skip entries with `quiet:true`. `AGENT_STALE` keeps applying
   to summaries that would be spoken, so behaviour outside quiet is unchanged.
3. `agentTick`, the two `quietNow()` early returns before a summary starts: let a `quiet`
   entry through when `quietShow()`. It then takes the existing text-only branch
   (`capShow(); himSet(text); capQuiet()`), which never calls `/api/agent-say/check`,
   `enqueue` or `sfx`.
4. Pacing: after a text-only show, set `agentNextAt = now + max(6000, text.length*60)`
   and do not start another summary before it, so a backlog is shown one at a time
   instead of overwriting itself every 250 ms tick.
5. When non-showing quiet ends (DND, lock, fullscreen), the backlog drains through the
   same text-only path because its entries are still marked `quiet`.

### Nudges (O2, O4, O5): `Nudge` in `app/server.py`

The server holds nudges itself: `Nudge.tick` returns while `Ambient.locked`, `dnd`,
`fullscreen`, `meeting` or `phone_call`, and deletes pending entries past their deadline
(600 s for most kinds) on every tick.

1. Stop holding for `meeting` and `phone_call`: the send path already sets
   `speak=False` for them, and the page marks the nudge `quiet` on arrival.
2. Pause the deadline while holding: record `held_since` when `tick` first returns for
   quiet, and when quiet ends shift every pending deadline by `t - held_since`. A nudge
   then has the same window after quiet as it had before it.
3. The existing guards stay: `at_break`, the 300 s `last_visual` gap (this is the O5
   flood guard for nudges), per-kind cooldowns, newest-wins per kind.
4. Page side, `nudgeDrain`: return only when `quietNow()&&!quietShow()`, and pass
   `remAllowed()` while `quietShow()` so the break and water chip can show in a meeting.

### Notifications (O3)

`notifyDrain` already runs during a meeting or call and shows silently (`ev.quiet`, and
the sfx guard at the arrival handler). Cards are never marked seen by the page, so the
shell shows them at 5 s. The gap is the locked screen: a non-card row is shown, marked
seen and so never handed back to the shell, while nobody can see it. Fix: add
`SIT.locked` to `notifyIdle()`; the row then ages out of `notifyQ` after 4 s and the
server gives it back to the shell, which keeps it in its notification history.

## Alternatives rejected

- **Show everything only when quiet ends.** Simpler, but the owner wants visual
  notifications in meetings, and an hour's backlog at the end is the flood O5 forbids.
- **Raise `AGENT_STALE` and the nudge deadline to an hour.** Still loses text after a
  long meeting, and would also make Nixi speak hour-old summaries outside quiet.
- **A new "while you were away" panel.** New UI for the same text the caption already
  shows; nothing asked for it.
- **Hold nudges on the page instead of the server.** The server already owns deadlines
  and cooldowns; moving them splits one rule across two places.

## Risks

- A summary shown during a meeting is on screen if the screen is shared. Accepted by the
  owner ("visual notifications are OK").
- Text-only shows could collide with a notification row in the caption. Pacing (step 4)
  and `notifyIdle()` keep them apart; the fit test checks it.
- Shifting nudge deadlines: a host that sleeps while locked gets a large shift. Harmless,
  because the deadline only drops stale nudges and newest-wins still applies.
- Locked-screen notifications move from Nixi to the shell. That is today's behaviour for
  cards already.
- All hosts (p620, razer, p510) after a nixos_config bump; p510 needs the owner's OK.

## Verification

- O1: extend `tests/meeting_quiet_fit.mjs` (run by `tests/test_meeting_quiet_fit.py`,
  headless Chromium with `--disable-gpu`): queue a summary in a meeting, advance the clock
  60 minutes, assert its text is shown and that `__sayFetches`, `__ttsFetches` and
  `__oscStarts` stay 0; repeat under DND and assert it shows only after DND ends.
- O2: `tests/test_nudge.py`: a nudge offered during a meeting is sent with `speak=False`;
  one offered under DND survives 60 minutes of DND and is sent after it ends; a newer one
  of the same kind replaces it. Page side in the fit test: a `quiet` nudge in a meeting
  shows text and the reminder chip, no sound.
- O3: `tests/notify_fit.mjs`: with `SIT.locked`, a row is not shown and `/api/notify/seen`
  is not posted; in a meeting it is shown and silent (pinned already by #215, kept).
- O4: the same fit runs assert no speech, tts or sfx for every held item, and an existing
  not-quiet case still speaks a fresh summary and drops one older than 120 s.
- O5: fit test: five summaries from four agents in a meeting show one at a time at least
  6 s apart, and the same agent's older summary is not shown. Nudges: `test_nudge.py`
  keeps the 300 s gap after quiet ends.
- Post-merge: owner desk check on p620 in a real meeting with a Claude Code session
  finishing a task.
