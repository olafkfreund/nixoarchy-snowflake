---
status: draft
issue: 216
spec: spec/2026-12-18-216-quiet-held-text.md
tiers:
  1: "heavy — privacy: changes when agent summaries reach the page during a meeting; a miss speaks into a call"
  2: "heavy — privacy: nudges now sent during meetings and calls; a miss speaks into a recorded call"
  3: "heavy — privacy: nudge chip and notification gates during quiet; a miss chimes into a call"
  4: "light — GUIDE text only"
reviewers:
  - codex (plan)    # agent-team default plan reviewer
  - codex (diff)    # agent-team diff reviewer: the manager (Claude) implements every step
files:
  - plan/2026-12-18-216-quiet-held-text.md
  - app/static/index.html
  - app/server.py
  - tests/meeting_quiet_fit.mjs
  - tests/test_meeting_quiet_fit.py   # only if the runner needs a longer timeout for new cases
  - tests/notify_fit.mjs
  - tests/test_nudge.py
  - docs/GUIDE.md
dependencies: []
---

# Plan: text held back during quiet must not expire unseen

Approved decisions (intent and spec, 2026-12-18):

- Two kinds of quiet. `quietShow()` = meeting or phone call, with no DND, lock or
  fullscreen: held text shows now, silently. Any other `quietNow()`: hold until it ends.
- Nothing held expires by time. Only a newer summary from the same agent, or a newer nudge
  of the same kind, replaces an older one.
- No speech, tts or sfx for anything held, during quiet or after. Outside quiet nothing
  changes (a fresh summary is still spoken; one older than 120 s is still dropped).
- Reuse the existing text-only paths (`c.e.quiet` in `agentTick`, `ev.quiet` in
  `nudgeDrain` and `notifyDrain`). No new UI, no new dependency.
- Nudges stay owned by the server: it stops holding them for meeting and call, and pauses
  their deadlines while it holds them for DND, lock or fullscreen.
- Locked screen: Nixi does not show notification rows, so the server hands them back to
  the shell's history.
- Accepted risk: text shown during a meeting is visible on a shared screen.

All steps stay with the manager: steps 1 and 3 edit the same page code in sequence, and
step 2 is about 20 lines, cheaper than a fresh agent's repository read.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 a summary arriving in a meeting or call shows as text while it lasts; under other quiet it shows when quiet ends, after any length (60 min tested); never spoken | tests/test_meeting_quiet_fit.py new agent cases (meeting, DND, 60 min clock) | pre-merge |
| O2 a nudge held by quiet shows as text (in a meeting or call during it, otherwise after), unless replaced, not deleted at 600 s | tests/test_nudge.py new hold cases; tests/test_meeting_quiet_fit.py nudge chip case | pre-merge |
| O3 a WhatsApp or missed-call notification during quiet is visible after quiet ends, not lost | tests/test_notify_fit.py locked case; existing meeting cases | pre-merge |
| O4 nothing held makes a sound or speaks; not-quiet behaviour unchanged | sound counters in every new fit case; the not-quiet speak and 120 s drop case | pre-merge |
| O5 a long quiet spell's backlog is shown a few at a time, none lost | fit case: five summaries from four agents, one at a time 6 s apart; test_nudge.py 300 s gap after quiet | pre-merge |

## Steps

1. app/static/index.html:3556-3596 (`agentIn`, `agentTick`) and :3866 (add `quietShow()`
   after `quietNow()`): in `agentIn` drop a queued entry with the same `from` before the
   push, and raise the cap from 3 to 6; in `agentTick` skip `quiet` entries in the
   `AGENT_STALE` drop; let a `quiet` entry past the two `quietNow()` checks (lines 3578,
   3582) when `quietShow()`, so it takes the text-only branch (line 3583); add
   `agentNextAt` and do not start a summary before it, set to
   `now+Math.max(6000,text.length*60)` after a text-only show. Tests in
   tests/meeting_quiet_fit.mjs: meeting summary shows with no `__sayFetches`,
   `__ttsFetches`, `__oscStarts`; DND summary waits 60 min (stub `performance.now`) and
   shows after DND ends; same-agent replacement; five summaries paced ≥ 6 s; not-quiet
   fresh summary still reaches `/api/agent-say/check`, and one 121 s old is dropped
   → verify by `python -m pytest tests/test_meeting_quiet_fit.py -q`
   Deps: none
   Traps: run the fit test under `nixi_env` with headless Chromium `--disable-gpu`, never a
   desktop browser; do the red run in a scratch `git worktree add --detach` (stash is
   denied); a red run must fail on the previous commit, rerun it yourself.
   Skills: none

2. app/server.py:3517-3570 (`Nudge.tick`): drop `Ambient.meeting` and
   `Ambient.phone_call` from the hold at line 3544 (line 3561 already sets `speak=False`
   for them); add class attribute `held_since=None`; when `tick` holds for lock, DND or
   fullscreen set `held_since=t` if unset, and on the first tick that no longer holds add
   `t-held_since` to every pending deadline that is not `None`, then clear it; the stale
   delete at line 3540 skips while held. Tests in tests/test_nudge.py: a nudge in a meeting
   is sent with `speak=False`; one under DND survives 3600 s of DND and is sent after it
   ends; a newer same-kind offer replaces it; the 300 s `last_visual` gap still holds
   after quiet → verify by `python -m pytest tests/test_nudge.py tests/test_meeting_quiet.py -q`
   Deps: none
   Traps: tests must not import server under the real HOME (use the test module's
   existing isolation); `tests/test_meeting_quiet.py` O8 case ("nothing replayed") must
   still pass: sent with `speak=False` is text, not a replay.
   Skills: none

3. app/static/index.html:3837 (`remAllowed`), :3847 (`nudgeDrain`), :3946
   (`notifyIdle`): `remAllowed` and `nudgeDrain` block on `quietNow()&&!quietShow()`
   instead of `quietNow()`; `notifyIdle` also returns false on `SIT.locked`. Tests: in
   tests/meeting_quiet_fit.mjs a `quiet` break nudge in a meeting shows its text and the
   chip with no sound; in tests/notify_fit.mjs with `SIT.locked` a row is not shown and
   `/api/notify/seen` is not posted, and after unlock a new row shows
   → verify by `python -m pytest tests/test_meeting_quiet_fit.py tests/test_notify_fit.py -q`
   Deps: 1
   Traps: as step 1; the existing #215 meeting cases in both fit files must stay green.
   Skills: none

4. docs/GUIDE.md:275: add one sentence: in a meeting or call, agent summaries, reminders
   and notifications still appear as text while it lasts; under do-not-disturb, a locked
   screen or fullscreen they wait and appear afterwards; none of them is spoken
   → verify by `markdownlint docs/GUIDE.md` (or the repo's pre-commit hook)
   Deps: 1, 2, 3
   Traps: none
   Skills: none

## Post-merge

1. Bump nixi in nixos_config and deploy to p620 and razer (razer via p620). p510 only with
   the owner's OK for this deploy.
2. Restart Nixi on p620 with the live Hyprland signature from /run/user/1000/hypr.
3. Owner desk check on p620: a real meeting while a Claude Code session finishes a task;
   the summary shows as text, silently; after the meeting nothing is spoken.

## Tests

```bash
python -m pytest tests/test_meeting_quiet_fit.py tests/test_notify_fit.py tests/test_nudge.py tests/test_meeting_quiet.py -q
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
