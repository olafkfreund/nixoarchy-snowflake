---
status: approved
issue: 216
intent: intent/2026-12-18-216-quiet-held-text.md
---

# Spec: text held back in meetings and calls must not expire unseen

Revision 3 (amended once, see design 3), for the narrowed intent (meetings and calls only; the other holds are #221).
It keeps the parts of revision 2 that apply and closes the round-2 findings that fall in
this scope: `/check` (F1), page-side nudge expiry (F2), holds between server ticks (F3),
replay (F6) and the notification/caption timing (F7).

## Design

"Meeting quiet" means `Ambient.meeting or Ambient.phone_call` on the server (`quiet()`,
`app/server.py:10431`) and `quietSound()` on the page (`app/static/index.html:3867`),
which already marks queued items `quiet` on its edge (:3880-3886). DND, lock and
fullscreen keep today's behaviour everywhere, also when they coincide with a meeting.

New page helper next to `quietNow()`: `quietShow()` =
`(SIT.meeting||SIT.phone_call)&&!SIT.dnd&&!SIT.locked&&!SIT.fullscreen`.

### Agent summaries (O1, O3, O4)

Server:

1. `agent_say_ready` (:2054): move the DND, locked and fullscreen refusals ahead of the
   meeting and call checks, so they keep refusing as today whatever else is true. Then a
   meeting or call answers `{"speak": True, "held": "meeting"|"call"}` instead of
   refusing; the deployed `agent-say` only checks `speak is True`
   (`agent_say.py:115`), so it writes and posts the summary. Bad agent, muted agent and
   hidden still refuse.
2. `agent_say_accept` (:2080): adds `quiet=True` to the `agent_say` publish when the
   answer has `held`.
3. `/api/agent-say/check` (:13174): `go` needs `speak` true **and** no `held`, so it
   still refuses in a meeting or call (r2 F1).
   Amendment (owner, 2026-12-18, after r3 F1): `/check` also takes `"text": true`. Then
   it answers `{"go": r["speak"]}` from `agent_say_ready` (held allowed), never runs
   `agent-say held` and never leads to speech. It carries today's DND, locked,
   fullscreen (with its direct desk lookup when proactive is off) and hidden refusals to
   held text, which the page cannot see for itself.

Page:

4. One insert helper used by `agentIn` (:3558) and by replay (:6409): an entry is held
   when `ev.quiet||quietSound()`. A held entry replaces a queued held entry with the same
   `from` (only `claude`, `codex`, `agy` are accepted, so at most three held entries) and
   does not count toward the ordinary cap of 3. Ordinary entries keep today's rules: cap
   3, `AGENT_STALE` 120 s, no replacement. Replay marks the copy held only when
   `quietSound()`: a replay asked for outside a meeting is spoken as today (r2 F6).
5. `agentTick` (:3567): held entries skip the `AGENT_STALE` drop. A held entry may start
   when `quietShow()` or when `!quietNow()`; under DND, lock or fullscreen it waits as
   today. Before showing, it asks `/check` with `"text": true`; on anything but `go` it
   stays queued and is asked again later. It then takes the existing text-only branch
   (:3583: `capShow(); himSet(text); capQuiet()`), which never calls `enqueue` or `sfx`;
   the speech `/check` is never asked for it.
6. Pacing (O4): a held entry starts only when `ts>=notifyAt&&notifyIdle()` and sets
   `notifyAt=ts+Math.max(6000,text.length*60)`, the same gate nudges and notification rows
   use, so none overwrites another. A notification row that arrives while a summary is
   up waits as it does behind any busy moment today: after 4 s the page gives it up and
   the server hands it to the shell after 5 s (`Inbox.tick` `showKey`, :4242), or in a
   meeting with the digest on it is already in Omarchy's history (:4254). It is not lost
   (r2 F7).

Not covered: hiding Nixi still drops summaries (hidden means off).

### Nudges (O2, O3, O4): `Nudge` in `app/server.py`

7. `Nudge.offer` (:3349): records kinds offered with the default deadline in a class set
   `default_ttl` (an explicit `until` removes the kind). When `quiet()`, a default-deadline
   offer stores deadline `None` (spoken is already cleared by `not quiet()`).
8. `quiet_edge` (:10435), which runs on entry into a meeting or call before any tick: as
   well as clearing `spoken`, sets deadline `None` on every pending kind in
   `default_ttl`. A hold that starts and ends between ticks is covered (r2 F3). The
   workout window and other explicit deadlines are kept.
9. `_tick` (:3544): no longer holds for `Ambient.meeting` or `Ambient.phone_call`; it
   still holds for lock, DND and fullscreen. The send path already sends `speak=False`
   in a meeting or call (:3561). `at_break`, the 300 s gap and cooldowns stay. The event
   adds `keep: True` for a kind in `default_ttl`.
10. Page: nudge arrival (:3660) marks `ev.quiet` as today (`quietSound()`). On the
    meeting-quiet edge (:3880-3886) entries in `nudgeQ` with `keep` get
    `until=Infinity`, so a nudge already on the page does not expire during the meeting
    (r2 F2). `nudgeDrain` (:3846) and `remAllowed` (:3837) block on
    `quietNow()&&!quietShow()` instead of `quietNow()`, so a held nudge and its chip show
    in a meeting, silently (`sayAside` needs `!ev.quiet`, :3861).

## Alternatives rejected

- **Show summaries only after the meeting.** The owner wants visual notifications in
  meetings, and an hour's backlog at the end is a flood.
- **Raise `AGENT_STALE` and the nudge deadline.** Still loses text after a long
  meeting and makes Nixi speak old summaries outside one.
- **A new `/ready` field `agent-say` must learn.** Needs a release of the external tool.
- **Cover DND, lock and fullscreen now.** Two reviews showed it touches native WhatsApp,
  the lock-time privacy cleanup and server-only fullscreen detection: #221.

## Risks

- Text shown during a meeting is visible on a shared screen. Accepted by the owner.
- `agent-say` now summarises during meetings (a model call it skipped before). Cost only.
- A server change that let `/check` say go in a meeting would speak into a call; step 3
  and its test exist for that.
- All hosts (p620, razer, p510) after a nixos_config bump; p510 needs the owner's OK.

## Verification

- O1: `tests/test_agent_voice.py`: `/ready` gives speak plus held in a meeting and in a
  call, and still refuses for DND, locked, fullscreen, meeting plus DND, bad agent, muted
  and hidden; accept publishes `quiet: true` only when held; `/check` gives `go: false`
  in a meeting and a call with the external `held` command mocked successful.
  Fit (`tests/meeting_quiet_fit.mjs`): a held summary shows as text in a meeting and in a
  call, also 60 minutes after it arrived (stubbed clock); one queued before the meeting
  starts is held; under meeting plus DND it waits.
- O2: `tests/test_nudge.py`: in a meeting and in a call a nudge is sent with
  `speak=False`, `wait=None` and `keep`; one pending when a meeting starts and ends with
  no tick in between keeps no deadline and is sent with `speak=False`; a newer same-kind
  offer replaces it; a workout past its window still expires; DND, lock and fullscreen
  still hold as today. Update `test_speech_budget_and_meeting` (:113),
  `test_quiet_cues_hold_until_next_breakpoint` (:142) and the finite-wait expectation in
  `tests/test_meeting_quiet.py` (:449). Fit: a `keep` nudge already in `nudgeQ` when a
  meeting starts is shown with its chip after the stubbed clock passes its wait.
- O3: every fit case counts `/api/agent-say/check` calls, `__sayFetches`,
  `__ttsFetches`, `__oscStarts`, `__bufStarts` and audio plays: zero for held items.
  Not in a meeting: a fresh summary calls `/check` once and speaks, a 121 s old one is
  dropped, a replay is spoken. `tests/test_agent_voice_fit.py` and the #215 cases stay
  green.
- O4: fit: summaries from `claude`, `codex`, `agy` and a second from `claude` during a
  meeting show one at a time at least 6 s apart and the first `claude` one never; a
  notification row arriving mid-summary is not drawn over it.
- Post-merge: owner desk check on p620 in a real meeting while a Claude Code session
  finishes a task.
