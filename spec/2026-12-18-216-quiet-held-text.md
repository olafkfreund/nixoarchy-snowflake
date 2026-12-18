---
status: approved
issue: 216
intent: intent/2026-12-18-216-quiet-held-text.md
---

# Spec: text held back during quiet must not expire unseen

Revision 2, after the Codex plan review (r1, recorded in the plan's Review triage). The
first approved revision assumed summaries reached the page during quiet; they do not.

## Design

Two kinds of quiet. `quietNow()` (page) and a new `held()` (server, `quiet()` plus DND,
lock and fullscreen) mean "something is held"; within that:

- **show now, silently**: meeting or phone call, with no DND, lock or fullscreen. Page
  helper `quietShow()` next to `quietNow()` in `app/static/index.html`.
- **wait**: DND, lock or fullscreen. Shown when that ends.

An item that arrives during a hold, or is queued when a hold starts, is marked held
(`quiet`) for good: it is shown as text only, never spoken, never chimes, also after the
hold ends. Today the page marks items with `quietSound()` (meeting, call) and the server
with `quiet()` (meeting, call), so DND, lock and fullscreen items lose the mark. Both
switch to the full set.

### Agent summaries (O1, O4, O5)

Server, `app/server.py`:

1. `agent_say_ready` (:2054): meeting, call, DND, locked and fullscreen no longer refuse.
   They answer `{"speak": true, "held": "<reason>"}`, so `agent-say` (external, its
   `nixi_ready` only checks `speak is True`) still writes and posts the summary. Bad agent,
   muted agent and hidden (`Wake.asleep`) still refuse as today.
2. `agent_say_accept` (:2084): publishes `quiet: true` on the `agent_say` event when
   `agent_say_ready` gave `held`.
3. `/api/agent-say/check` (:13174) is unchanged: it is the last guard before speech, and
   held summaries never reach it.

Page, `agentIn` and `agentTick`:

4. `agentIn`: `quiet: ev.quiet || quietNow() || quietSound()`.
5. A held entry replaces a queued held entry from the same agent (`from`: only `claude`,
   `codex`, `agy` are accepted, so at most three). Ordinary entries keep today's contract:
   cap 3, `AGENT_STALE` 120 s, no replacement (`tests/agent_voice_fit.mjs` stays green).
6. `agentTick`: held entries skip the `AGENT_STALE` drop; they pass the `quietNow()`
   early returns when `quietShow()` or no hold is active, and take the existing text-only
   branch (`capShow(); himSet(text); capQuiet()`), which never calls `/check`, `enqueue`
   or `sfx`.
7. Pacing shares the notification gate: a held entry shows only when `ts >= notifyAt` and
   `notifyIdle()`, and sets `notifyAt = ts + max(6000, text.length*60)`. Notifications and
   nudges already wait on `notifyAt`, so the three never overwrite each other.
8. The situation handler (:3880) marks every queue `quiet` on entry into any `quietNow()`
   reason, not only on a `quietSound()` or call edge.

Not covered: hiding Nixi (`nixiHidden`, `Wake.asleep`) still drops summaries. Hiding means
off (GUIDE: "fully off"), which is not quiet.

### Nudges (O2, O4, O5): `Nudge` in `app/server.py`

1. `offer` (:3349): `spoken and not held()` instead of `not quiet()`. The hold-entry edge
   that clears `spoken` on pending nudges (:10442) runs for every `held()` reason.
2. Nothing held expires by time (intent decision 3): a nudge offered during a hold, or
   pending when one starts, has its default 600 s deadline removed (`None`). Explicit
   deadlines (`until=`, the workout time window, :3457) are kept: a workout slot that
   passed is over, not held. `pending` is one entry per kind with newest-wins, so it stays
   bounded.
3. `_tick` (:3544) no longer holds for meeting or call; it still holds for lock, DND and
   fullscreen. The send path already sets `speak=False` in a meeting or call (:3561).
4. The existing guards stay: `at_break`, the 300 s `last_visual` gap (the O5 flood guard),
   per-kind cooldowns.
5. Page, `nudgeDrain` (:3846) and `remAllowed` (:3837): block on `quietNow()&&!quietShow()`
   instead of `quietNow()`; nudge arrival marks `ev.quiet` with `quietNow()||quietSound()`.
   The server sends `wait: null` for held nudges, so the page's stale delete keeps them.

### Notifications (O3)

Three paths:

1. **Delegated shell rows** (`Inbox`, :4232). The server hands any row the page has not
   marked seen back to the shell after 5 s (`showKey`, :4242); in a meeting with the
   digest on, rows are held in Omarchy's history (:4254). The gap is DND and lock: the page
   shows the row and marks it seen while nobody is looking. Page fix: `notifyIdle()` also
   returns false on `SIT.locked` and `SIT.dnd`, and the two `notifyIn` paths that post
   `/api/notify/seen` before `notifyDrain` (same-key update :3950, third-of-a-burst
   coalesce :3953) skip while either holds. Such rows age out of `notifyQ` and go back to
   the shell, which keeps them in its history.
2. **Native WhatsApp** (`WA_PENDING`, `wa_show_pending` :9384) and
3. **missed calls** (`PHONE_MISSED`, `phone_tick` :9901): the server already holds these
   through every hold, meeting included, and stages them when it ends. They are
   interactive stages (reply drafting) that take over the caption, so they keep waiting
   through a meeting: an exception to "shows during a meeting" for the owner to confirm.
   The plan proves they survive a 60-minute hold and are staged after it; if either is
   pruned while held, that is fixed in the plan.

## Alternatives rejected

- **Show everything only when quiet ends.** The owner wants visual notifications in
  meetings, and an hour's backlog at the end is the flood O5 forbids.
- **Raise `AGENT_STALE` and the nudge deadline to an hour.** Still loses text after a
  long hold, and makes Nixi speak hour-old summaries outside quiet.
- **Shift nudge deadlines by the hold's length.** Over-credits a nudge offered late in
  the hold and still expires several nudges queued behind the 300 s gap.
- **A new `/ready` field that `agent-say` must learn.** Needs a release of the external
  tool; `speak: true` plus `held` works with the deployed one.
- **A "while you were away" panel.** New UI for text the caption already shows.

## Risks

- Text shown during a meeting is visible on a shared screen. Accepted by the owner.
- `agent-say` now summarises during quiet (a model call it skipped before). Cost only.
- If an older `agent-say` ever spoke on its own after `accepted`, a held summary could
  sound. The deployed one returns `go` and stops (`deliver`, agent_say.py:472); the plan
  pins that with a test of the HTTP contract.
- DND rows move from Nixi to the shell, as cards and fullscreen rows already do.
- All hosts (p620, razer, p510) after a nixos_config bump; p510 needs the owner's OK.

## Verification

- O1: `tests/test_agent_voice.py`: `/ready` and `/api/agent-say` for each hold reason
  (meeting, call, DND, locked, fullscreen) answer `speak: true` and publish `quiet: true`;
  bad agent, muted and hidden still refuse; `/check` still refuses in a meeting. Fit
  (`tests/meeting_quiet_fit.mjs`): a held summary shows in a meeting and in a call; under
  DND, lock, and meeting-plus-lock it waits 60 min (stubbed clock) and shows after;
  entries queued before a DND hold starts are marked held.
- O2: `tests/test_nudge.py`: a nudge in a meeting or call is sent with `speak=false`; one
  offered under DND, and one pending when DND starts, survive 3600 s and are sent after,
  with `speak=false` even when speech is enabled and its cooldown clear; a newer same-kind
  offer replaces it; a workout past its window still expires. Update the two cases that
  expect a meeting to hold a nudge (:121, :142). Fit: a held break nudge shows text and
  the chip in a meeting, no sound.
- O3: `tests/notify_fit.mjs`: under lock and under DND, a new row, a same-key update and a
  third burst arrival post no `/api/notify/seen` and are not shown. `tests/test_inbox.py`:
  that unseen key reaches `showKey`. `tests/test_whatsapp*.py` / `tests/test_phone.py`: a
  `WA_PENDING` message and a `PHONE_MISSED` record survive a 60-minute meeting and a DND
  hold and are staged after.
- O4: every fit case counts `/api/agent-say/check` calls, `__sayFetches`, `__ttsFetches`,
  `__oscStarts` and audio plays: zero for held items; the not-quiet case still calls
  `/check` once and speaks, and a 121 s old ordinary summary is still dropped;
  `tests/test_agent_voice_fit.py` stays green.
- O5: fit: summaries from `claude`, `codex` and `agy` plus a second from `claude` during a
  meeting show one at a time at least 6 s apart, the older `claude` one never; a
  notification arriving mid-caption waits for `notifyAt`. Nudges: the 300 s gap after a
  hold, with three kinds pending, delivers all three.
- Post-merge: owner desk check on p620 in a real meeting while a Claude Code session
  finishes a task.
