---
status: draft
issue: 216
spec: spec/2026-12-18-216-quiet-held-text.md
tiers:
  1: "heavy — privacy: agent summaries now accepted during every hold; a miss speaks into a call"
  2: "heavy — privacy: page summary queue during quiet; a miss speaks or chimes into a call"
  3: "heavy — privacy: nudges sent during meetings, deadlines removed while held; a miss speaks after DND"
  4: "heavy — privacy: nudge and notification gates on the page; a miss marks a row seen nobody saw, or chimes"
  5: "standard — tests that WhatsApp and missed-call holds survive; a fix only if they are pruned"
  6: "light — GUIDE text only"
reviewers:
  - codex (plan)    # agent-team default plan reviewer
  - codex (diff)    # agent-team diff reviewer: the manager (Claude) implements every step
files:
  - plan/2026-12-18-216-quiet-held-text.md
  - app/server.py
  - app/static/index.html
  - tests/test_agent_voice.py
  - tests/meeting_quiet_fit.mjs
  - tests/test_meeting_quiet_fit.py   # only if the runner needs a longer timeout for new cases
  - tests/agent_voice_fit.mjs         # only if a held-only change needs a fixture tweak; its assertions stay
  - tests/test_nudge.py
  - tests/test_meeting_quiet.py
  - tests/notify_fit.mjs
  - tests/test_inbox.py
  - tests/test_whatsapp.py
  - tests/test_phone.py
  - docs/GUIDE.md
dependencies: []
---

# Plan: text held back during quiet must not expire unseen

Approved decisions (intent, and spec revision 2, 2026-12-18):

- A hold is any `quietNow()` reason (page) or `held()` (server: meeting, call, DND, locked,
  fullscreen). In a meeting or call with no other reason (`quietShow()`), held text shows
  now, silently. Under DND, lock or fullscreen it waits until that ends.
- An item that arrives during a hold, or is queued when one starts, is held for good:
  text only, never spoken, never a chime, also after the hold.
- Nothing held expires by time. Only a newer summary from the same agent, or a newer nudge
  of the same kind, replaces an older one. A workout's own time window still applies.
- Agent summaries: `/ready` answers `speak: true` plus `held` during a hold, so the
  deployed `agent-say` still writes them; `/api/agent-say` publishes `quiet: true`; the
  page shows them through the existing text-only branch, paced by the shared `notifyAt`.
  `/check` is unchanged and never reached by a held summary. Ordinary summaries keep
  today's contract (cap 3, 120 s stale, no replacement).
- Nudges: the server stops holding for meeting and call, keeps holding for DND, lock and
  fullscreen, and removes default deadlines while held. The 300 s gap stays.
- Notifications: under DND and lock the page neither shows nor marks rows seen, so the
  server hands them to the shell's history. Native WhatsApp and missed calls keep being
  held through every hold, meeting included (owner-confirmed exception), and are staged
  after it.
- Out of scope: hiding Nixi still drops summaries (hidden means off).
- Accepted risk: text shown during a meeting is visible on a shared screen.

All steps stay with the manager: page steps 2 and 4 edit the same code in sequence, and
the server steps are short next to a fresh agent's repository read.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 a summary arriving in a meeting or call shows as text while it lasts; under other quiet it shows when quiet ends, after any length (60 min tested); never spoken | tests/test_agent_voice.py hold cases; tests/test_meeting_quiet_fit.py held summary cases | pre-merge |
| O2 a nudge held by quiet shows as text (in a meeting or call during it, otherwise after), unless replaced, not deleted at 600 s | tests/test_nudge.py hold cases; tests/test_meeting_quiet_fit.py nudge chip case | pre-merge |
| O3 a WhatsApp or missed-call notification during quiet is visible after quiet ends, not lost | tests/test_notify_fit.py lock and DND cases; tests/test_inbox.py showKey; tests/test_whatsapp.py and tests/test_phone.py hold cases | pre-merge |
| O4 nothing held makes a sound or speaks; not-quiet behaviour unchanged | speech and sound counters in every new fit case; tests/test_agent_voice_fit.py green; not-quiet speak and 120 s drop case | pre-merge |
| O5 a long quiet spell's backlog is shown a few at a time, none lost | fit pacing case with claude, codex, agy; tests/test_nudge.py three kinds after a hold | pre-merge |

## Steps

1. app/server.py:2054-2097 (`agent_say_ready`, `agent_say_accept`): in `agent_say_ready`
   the meeting, call, DND, locked and fullscreen branches return
   `{"speak": True, "held": "<reason>"}` instead of refusing; bad agent, muted agent and
   `Wake.asleep` still refuse. `agent_say_accept` adds `quiet=True` to the `agent_say`
   publish when `r.get("held")`. Leave `/api/agent-say/check` (:13174) alone. Tests in
   tests/test_agent_voice.py: for each hold reason `/ready` gives speak true plus held, and
   accept publishes `quiet: true`; not held publishes no `quiet`; bad, muted and hidden
   still refuse; `/check` still refuses in a meeting; update any existing case that
   expects a refusal for a hold reason
   → verify by `python -m pytest tests/test_agent_voice.py -q`
   Deps: none
   Traps: tests must not import server under the real HOME (use the module's existing
   isolation, `nixi_env`); do the red run in a scratch `git worktree add --detach` (stash
   is denied) and rerun red yourself on the previous commit.
   Skills: none

2. app/static/index.html:3556-3596 (`agentIn`, `agentTick`), :3866 (add
   `quietShow()=()=>(SIT.meeting||SIT.phone_call)&&!SIT.dnd&&!SIT.locked&&!SIT.fullscreen`
   after `quietNow()`), :3878-3888 (`onSituation`): `agentIn` sets
   `quiet: !!ev.quiet||quietNow()||quietSound()`; a held entry first removes a queued held
   entry with the same `from`, and held entries do not count toward the cap of 3 (one per
   agent, so at most 3 more). `agentTick`: the `AGENT_STALE` drop skips held entries; a
   held entry passes the `quietNow()` checks (:3578, :3582) when `quietShow()` or no hold,
   but only when `ts>=notifyAt&&notifyIdle()`; after its text-only show (:3583) set
   `notifyAt=now+Math.max(6000,text.length*60)`. `onSituation` marks `agentQ`, `nudgeQ` and
   `notifyQ` entries `quiet` on entry into any `quietNow()` reason, not only the
   `quietSound()` or call edge. Tests in tests/meeting_quiet_fit.mjs (count
   `/api/agent-say/check` calls, `__sayFetches`, `__ttsFetches`, `__oscStarts`, audio
   plays): held summary shows in a meeting and in a call; under DND, lock and
   meeting-plus-lock it waits 60 min (stub `performance.now`) and shows after; an entry
   queued before DND starts is held; claude, codex, agy plus a second claude in a meeting
   show one at a time ≥ 6 s apart and the first claude never; not quiet, a fresh summary
   calls `/check` once and speaks, one 121 s old is dropped
   → verify by `python -m pytest tests/test_meeting_quiet_fit.py tests/test_agent_voice_fit.py -q`
   Deps: none (the fit test injects `agent_say` events with and without `quiet`)
   Traps: headless Chromium with `--disable-gpu` under `nixi_env`, never a desktop
   browser; red run as step 1; the #215 cases in the fit file stay green.
   Skills: none

3. app/server.py:3349-3356 (`Nudge.offer`), :3522-3548 (`Nudge._tick`), :10431 (add
   `held()` after `quiet()`): `held()` = `quiet() or Ambient.dnd or Ambient.locked or
   Ambient.fullscreen`. `offer` records kinds offered with the default deadline in a class
   set `default_ttl` (discard on an explicit `until`), and uses `spoken and not held()`;
   when `held()`, it stores deadline `None` for a default-deadline kind. `_tick`, before
   the stale delete (:3540): when `held()`, rewrite every pending entry to `spoken=False`
   and, for kinds in `default_ttl`, deadline `None`. The hold at :3544 drops
   `Ambient.meeting` and `Ambient.phone_call`. Tests in tests/test_nudge.py: meeting and
   call send with `speak=False`; a nudge offered under DND and one pending when DND starts
   survive 3600 s and are sent after with `speak=False`, with speech on and its cooldown
   clear; a newer same-kind offer replaces it; a workout past its window still expires;
   three kinds pending at release are all delivered across the 300 s gaps. Update
   `test_speech_budget_and_meeting` (:113-125) and
   `test_quiet_cues_hold_until_next_breakpoint` (:142) so a meeting no longer holds.
   Check tests/test_meeting_quiet.py's nudge case (:449) still passes
   → verify by `python -m pytest tests/test_nudge.py tests/test_meeting_quiet.py -q`
   Deps: none
   Traps: as step 1; `quiet()` keeps its meaning (other callers use it).
   Skills: none

4. app/static/index.html:3660 (nudge arrival), :3837 (`remAllowed`), :3846-3847
   (`nudgeDrain`), :3946 (`notifyIdle`), :3947-3955 (`notifyIn`): nudge arrival marks
   `ev.quiet` with `quietNow()||quietSound()`; `remAllowed` and `nudgeDrain` block on
   `quietNow()&&!quietShow()` instead of `quietNow()`; `notifyIdle` also returns false on
   `SIT.locked||SIT.dnd`; the same-key update (:3950) and third-of-a-burst coalesce (:3953)
   paths, which post `/api/notify/seen`, are skipped while `SIT.locked||SIT.dnd`, and
   `notifyIn` marks `ev.quiet` with `quietNow()||quietSound()`. Tests: in
   tests/meeting_quiet_fit.mjs a held break nudge in a meeting shows its text and the chip
   with no sound; in tests/notify_fit.mjs under lock and under DND a new row, a same-key
   update and a third burst arrival post no `/api/notify/seen` and show nothing, and after
   unlock a new row shows; in tests/test_inbox.py an unseen key reaches `showKey` after
   5 s (keep or extend the case at :189)
   → verify by `python -m pytest tests/test_meeting_quiet_fit.py tests/test_notify_fit.py tests/test_inbox.py -q`
   Deps: 2 (same file; uses `quietShow()`)
   Traps: as step 2; the #215 meeting cases in notify_fit.mjs (:283, :313) stay green.
   Skills: none

5. tests/test_whatsapp.py and tests/test_phone.py: a `WA_PENDING` message and a
   `PHONE_MISSED` record survive a 60-minute meeting and a 60-minute DND hold
   (`wa_show_pending` :9384 returns False while held) and are staged once the hold ends.
   If either is pruned while held, fix the pruning in app/server.py (record it under
   Deviations)
   → verify by `python -m pytest tests/test_whatsapp.py tests/test_phone.py -q`
   Deps: none
   Traps: as step 1.
   Skills: none

6. docs/GUIDE.md:275: add: in a meeting or call, agent summaries, reminders and
   notifications still appear as text while it lasts; under do-not-disturb, a locked
   screen or fullscreen they wait and appear afterwards (notifications go to the
   notification history); WhatsApp messages and missed calls wait until any quiet ends;
   none of them is spoken
   → verify by `markdownlint docs/GUIDE.md`
   Deps: 1, 2, 3, 4, 5
   Traps: none
   Skills: none

## Post-merge

1. Bump nixi in nixos_config (root input `nixi_2`) and deploy to p620 and razer (razer via
   p620). p510 only with the owner's OK for this deploy.
2. Restart Nixi on p620 with the live Hyprland signature from /run/user/1000/hypr.
3. Owner desk check on p620: a real meeting while a Claude Code session finishes a task;
   the summary shows as text, silently; after the meeting nothing is spoken.

## Tests

```bash
python -m pytest tests/test_agent_voice.py tests/test_meeting_quiet_fit.py tests/test_agent_voice_fit.py tests/test_nudge.py tests/test_meeting_quiet.py tests/test_notify_fit.py tests/test_inbox.py tests/test_whatsapp.py tests/test_phone.py -q
python -m pytest -q
```

All pass; the fit tests need headless Chromium and node, as in CI.

## Rollback

Revert the merge commit in this repo and bump nixos_config back to the previous nixi rev.
No state, config or data format changes.

## Deviations

None yet.

## Evidence

## Review triage

- codex-plan r1: 7 findings
- codex-plan r1 F1 [blocker] agent_say_ready refuses every hold reason, so no summary reaches the page during quiet => fixed (spec revision 2: /ready answers speak plus held, accept publishes quiet)
- codex-plan r1 F2 [blocker] the held mark is lost for DND, lock and fullscreen on page (quietSound) and server (quiet) => fixed (spec revision 2: full hold set on both sides, marked on entry)
- codex-plan r1 F3 [blocker] O3 tested a new row, not the native WhatsApp and missed-call paths => fixed (spec revision 2: three notification paths, each verified)
- codex-plan r1 F4 notifyIn same-key and burst paths post seen before notifyDrain; DND still delivers => fixed (spec revision 2: both paths skip under lock and DND)
- codex-plan r1 F5 shifting deadlines over-credits late offers and still expires nudges behind the 300 s gap => fixed (spec revision 2: held nudges lose their default deadline)
- codex-plan r1 F6 agentStop on hide, ordinary queue contract, four agents not feasible, notify vs pacing => fixed (spec revision 2: held-only replacement, shared notifyAt gate, three real agents; hide stays out of scope)
- codex-plan r1 F7 conflicting nudge tests, uncounted /check, missing call and mixed cases => fixed (spec revision 2 Verification)
- codex-plan r2: 7 findings
- codex-plan r2 F1 [blocker] /check gates speech on agent_say_ready speak, so a held summary could speak => deferred: #216
- codex-plan r2 F2 [blocker] a nudge already in the page queue with a finite wait still expires when DND starts => deferred: #216
- codex-plan r2 F3 [blocker] a hold that starts and ends between server ticks keeps deadline and speech; existing test expects finite waits => deferred: #216
- codex-plan r2 F4 [blocker] native WhatsApp and missed calls are consumed under fullscreen, and lock clears WA_PENDING => deferred: #216
- codex-plan r2 F5 server-only fullscreen (proactive off) has no release the page can see => deferred: #216
- codex-plan r2 F6 replay and hold conversion bypass held marking, replacement and cap => deferred: #216
- codex-plan r2 F7 a notification arriving mid-caption ages out of the page queue before notifyAt => deferred: #216
