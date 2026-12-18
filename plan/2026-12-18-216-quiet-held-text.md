---
status: approved
issue: 216
spec: spec/2026-12-18-216-quiet-held-text.md
tiers:
  1: "heavy — privacy: summaries now accepted in meetings and calls; a /check miss speaks into a call"
  2: "heavy — privacy: nudges sent in meetings and calls, deadlines removed; a miss speaks into a call"
  3: "heavy — privacy: page summary queue and replay in a meeting; a miss speaks or chimes into a call"
  4: "heavy — privacy: page nudge gates in a meeting; a miss speaks into a call"
  5: "light — GUIDE text only"
reviewers:
  - codex (plan)    # agent-team default plan reviewer
  - codex (diff)    # agent-team diff reviewer: the manager (Claude) implements every step
files:
  - plan/2026-12-18-216-quiet-held-text.md
  - app/server.py
  - app/static/index.html
  - tests/test_agent_voice.py
  - tests/test_nudge.py
  - tests/test_meeting_quiet.py
  - tests/meeting_quiet_fit.mjs
  - tests/test_meeting_quiet_fit.py   # only if the runner needs a longer timeout for new cases
  - docs/GUIDE.md
dependencies: []
---

# Plan: text held back in meetings and calls must not expire unseen

Approved decisions (intent revision 2, spec revision 3, 2026-12-18):

- Scope is meeting quiet only: `quiet()` on the server (`Ambient.meeting or
  Ambient.phone_call`), `quietSound()` on the page. DND, lock and fullscreen behave as
  today, also during a meeting. The rest is #221.
- In a meeting or call held text shows now, as text only (`quietShow()` on the page).
  Never speech, tts or sfx for it, then or after.
- Nothing held expires by time. A newer summary from the same agent, or a newer nudge of
  the same kind, replaces the older one. A workout's explicit window still applies.
- Summaries: `/ready` answers `speak: True, held: <reason>` in a meeting or call (after
  the DND, lock and fullscreen refusals), `/api/agent-say` publishes `quiet: True`,
  `/check` refuses whenever `held` is set. `/check` with `"text": true` answers `go` from
  `speak` alone (held allowed), never runs `agent-say held`; the page asks it before
  showing held text, so the server's DND, lock, fullscreen and hidden checks still apply
  (owner amendment after codex-plan r3 F1). The deployed `agent-say` needs no change.
- Page summary queue: one insert helper for `agentIn` and replay; held entries replace a
  held entry from the same agent and sit outside the ordinary cap of 3; ordinary entries
  keep cap 3, 120 s stale and no replacement. Replay is held only in a meeting. When a
  meeting starts, queued entries become held and only the newest per agent is kept.
- Held text (summaries and nudges) is only taken off its queue when the caption is
  visible: not while `body` matches `.bar,.pnl,.appr,.peek`. In idle peek it calls
  `restore()` first and shows on a later tick.
- Pacing: a held summary waits for `notifyAt` and `notifyIdle()` and sets
  `notifyAt=ts+max(6000,len*60)`. A row behind it goes to the shell as any row does today.
- Nudges: the server stops holding for meeting and call; default deadlines are removed on
  offer during a meeting and in `quiet_edge`; events carry `keep`; the page sets
  `until=Infinity` for `keep` entries on the meeting edge; `nudgeDrain` and `remAllowed`
  allow `quietShow()`.
- Out of scope: hiding Nixi still drops summaries.
- Accepted risk: text shown during a meeting is visible on a shared screen.

All steps stay with the manager: each server step is short next to a fresh agent's
repository read, and the page steps edit the same code in sequence.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 a summary finishing in a meeting or call shows as text while it lasts (60 min tested), never spoken | tests/test_agent_voice.py ready, accept and check cases; tests/test_meeting_quiet_fit.py held summary cases | pre-merge |
| O2 a nudge offered or pending in a meeting or call shows as text while it lasts unless replaced, not deleted at 600 s, never spoken | tests/test_nudge.py meeting cases; tests/test_meeting_quiet_fit.py keep nudge case | pre-merge |
| O3 nothing held makes a sound; outside meetings and calls (DND, lock, fullscreen included) behaviour is as today | sound and /check counters in every new fit case; not-quiet speak, 120 s drop and replay cases; DND, lock and fullscreen refusal and hold cases; tests/test_agent_voice_fit.py green | pre-merge |
| O4 a backlog shows one item at a time, none overwriting another | fit pacing case with claude, codex, agy and a second claude; row mid-summary case | pre-merge |

## Steps

1. app/server.py:2054-2078 (`agent_say_ready`): move the `Ambient.dnd` refusal and the
   locked and fullscreen block (:2066-2078) ahead of the meeting and call checks
   (:2062-2065); the meeting and call checks then return
   `{"speak": True, "held": "meeting"}` / `{"speak": True, "held": "call"}`.
   app/server.py:2090-2096 (`agent_say_accept`): add `quiet=True` to the publish when
   `r.get("held")`. app/server.py:13174-13177 (`/api/agent-say/check`): `ok` needs
   `r["speak"] and not r.get("held")`; with `b.get("text") is True` it returns
   `{"go": bool(r["speak"])}` without calling `agent_say_run`. Tests in
   tests/test_agent_voice.py: `/ready` in a
   meeting and in a call gives speak plus held; DND, locked, fullscreen, meeting plus DND,
   meeting plus locked, bad agent, muted and hidden refuse; accept publishes `quiet: True`
   only when held; `/check` gives `go: False` in a meeting and in a call with
   `agent_say_run` mocked to succeed (extend the case near :247); `/check` with
   `text: true` gives `go: True` in a meeting and a call, `go: False` under DND, locked,
   fullscreen (also proactive off with a fullscreen active window from `Desk.ask`) and
   hidden, and never calls `agent_say_run`; update any case that expects a refusal in a
   meeting or call, and `test_agent_say_quiet_reasons_keep_priority` in
   tests/test_nudge.py (:191), which pins the old order (meeting first) that this step
   changes to DND, locked, fullscreen first
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_agent_voice.py test_nudge.py`
   Deps: none
   Traps: tests must not import server under the real HOME (the module's existing
   isolation, `tests/nixi_env.py`); red run in a scratch `git worktree add --detach`
   (stash is denied) on the previous commit, rerun by the manager.
   Skills: none

2. app/server.py:3349-3356 (`Nudge.offer`): add class set `default_ttl`; a default-until
   offer adds the kind, an explicit `until` discards it; when `quiet()` a default-until
   offer stores deadline `None`. app/server.py:10435-10445 (`quiet_edge`): in the same
   `Nudge.lock` block, also set deadline `None` for kinds in `Nudge.default_ttl`.
   app/server.py:3536-3544 (`_tick`, under `Nudge.lock`): before the stale delete
   (:3540), when `quiet()`, set deadline `None` for pending kinds in `default_ttl` (so a
   tick that sees `Ambient.meeting` before `quiet_edge` takes the lock cannot expire
   them, codex-plan r3 F2); drop `Ambient.meeting` and `Ambient.phone_call` from the
   hold at :3544; the event (:3564) adds `keep=True` when the kind is in `default_ttl`
   and `held=True` when `quiet()` at publish time, so the page knows even if the
   `situation` event comes after it (codex-plan r4 F4). Tests in
   tests/test_nudge.py: in a meeting and in a call a nudge is sent with `speak=False`,
   `wait=None`, `keep=True`; a nudge pending when `quiet_edge` runs keeps no deadline and
   is sent after the meeting ends with no tick during it, `speak=False`; a nudge whose
   600 s deadline passes just after `Ambient.meeting` is set, with a tick run before
   `quiet_edge`, survives; a newer
   same-kind offer replaces it; a workout past its window still expires; DND, lock and
   fullscreen still hold. Update `test_speech_budget_and_meeting` (:113-125),
   `test_quiet_cues_hold_until_next_breakpoint` (:142), and the finite-wait expectation
   in tests/test_meeting_quiet.py (:449)
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_nudge.py test_meeting_quiet.py`
   Deps: none
   Traps: as step 1; `quiet()` keeps its meaning for its other callers.
   Skills: none

3. app/static/index.html:3866 (add
   `function quietShow(){ return (SIT.meeting||SIT.phone_call)&&!SIT.dnd&&!SIT.locked&&!SIT.fullscreen; }`
   after `quietNow()`); :3556-3566
   (`agentIn`): move the queue insert into a helper `agentPush(e)`: `e.quiet` is
   `!!ev.quiet||quietSound()`; a held entry first removes a queued held entry with the
   same `from`, then is pushed; the cap of 3 counts and trims only ordinary entries.
   :6409 (replay): build the copy with `quiet: quietSound()` and pass it to `agentPush`
   at the front instead of `agentQ.unshift` plus its own trim. :3567-3596 (`agentTick`):
   the `AGENT_STALE` drop (:3577) skips held entries. A helper `heldReady()` is
   `(quietShow()||!quietNow())&&performance.now()>=notifyAt&&notifyIdle()&&!document.body.matches('.bar,.pnl,.appr,.peek')`.
   When the first queued entry is held: if only `.peek` stands in the way, call
   `restore(15000,false)` and return; otherwise, when `heldReady()`, pick the first held
   entry whose `retryAt` (default 0) has passed, so one refused agent never blocks the
   others (codex-plan r4 F3); post `/api/agent-say/check` with `{from, text: true}`
   under the existing `agentCheck` guard; on anything but `go: true` set
   `retryAt=performance.now()+5000` and leave it queued. After the answer, show it only
   if it is still in `agentQ` (same object) and `heldReady()` still holds; otherwise
   leave it queued (codex-plan r4 F1). On showing: remove it from `agentQ`, take the
   text-only branch (:3583), and set
   `notifyAt=performance.now()+Math.max(6000,e.text.length*60)` from that moment.
   Ordinary entries keep today's checks. :3880-3886 (`onSituation`, the meeting-quiet
   edge): after marking `agentQ` entries held, keep only the newest held entry per
   `from` (codex-plan r3 F3). Tests in tests/meeting_quiet_fit.mjs (count
   `/api/agent-say/check`, `__sayFetches`, `__ttsFetches`, `__oscStarts`, `__bufStarts`,
   audio plays): a `quiet` summary shows as text in a meeting and in a call, also with
   `performance.now` advanced 60 min; one queued before the meeting starts is held;
   under meeting plus DND it waits; claude, codex, agy and a second claude in a meeting
   show one at a time ≥ 6 s apart and the first claude never; a notification row
   arriving mid-summary is not drawn over it; two ordinary summaries from one agent
   queued before a meeting starts leave only the newer one shown; with `body.pnl` set a
   held summary stays queued, and shows once the panel closes; in idle peek
   (`setIdle('peek')`) `restore()` runs and the caption is rendered visible (computed
   `display`, not just `textContent`); a text `/check` answering `go: false` once, then
   `go: true`, gives exactly one silent display; with claude refused (muted) and codex
   allowed, codex shows and claude stays queued; a deferred text `/check` answer during
   which a panel opens, DND starts, or a newer claude entry replaces the head, shows
   nothing until the conditions hold again; not in a meeting a fresh summary
   calls the speech `/check` once and speaks, a 121 s old one is dropped, and a replay
   is spoken. Revise the #215 fixture (tests/meeting_quiet_fit.mjs:200-219), which sets
   `notifyAt` 3 s ahead and expects the summary at 350 ms: assert it waits before
   `notifyAt` and shows silently after, keeping its notification assertions
   (codex-plan r3 F5)
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet_fit.py test_agent_voice_fit.py`
   Deps: none (the fit test injects `agent_say` events with and without `quiet`)
   Traps: page tests only in headless Chromium with `--disable-gpu` under `nixi_env`,
   never a desktop browser; the #215 cases stay green; red run as step 1.
   Skills: none

4. app/static/index.html:3880-3886 (`onSituation`, the meeting-quiet edge): also set
   `until=Infinity` on `nudgeQ` entries with `keep`. :3846-3847 (`nudgeDrain`) and :3837
   (`remAllowed`): block on `quietNow()&&!quietShow()` instead of `quietNow()`;
   Nudge arrival (:3660) sets `ev.quiet` when `ev.held||quietSound()`. `nudgeDrain`
   leaves a `quiet` nudge queued while `body` matches `.bar,.pnl,.appr,.peek`, calling
   `restore(15000,false)` in peek (codex-plan r3 F4, r4 F2). Tests in
   tests/meeting_quiet_fit.mjs: a `keep` nudge with a 600 s wait already in `nudgeQ` when
   a meeting starts shows its text and chip after the stubbed clock passes 600 s, with
   no sound; a `quiet` break nudge arriving in a meeting shows text and chip; with
   `body.pnl` set it stays queued and shows after the panel closes; in idle peek it
   restores and shows; a `held` nudge delivered before the meeting `situation` event,
   with a panel open, is marked quiet and stays queued until the panel closes, then shows
   silently; under meeting plus DND it waits
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet_fit.py test_notify_fit.py`
   Deps: 3 (same file; uses `quietShow()`)
   Traps: as step 3.
   Skills: none

5. docs/GUIDE.md:275 ("Quiet in meetings and calls"): replace "his replies and
   notifications still show as text, and nothing held back is spoken afterwards" with a
   sentence saying agent summaries and reminders also show as text during the meeting or
   call, none is spoken then or afterwards, and do-not-disturb, a locked screen and
   fullscreen still hold them as before
   → verify by `markdownlint --disable MD013 -- docs/GUIDE.md` showing no new error
   against main
   Deps: 1, 2, 3, 4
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
nix develop .#ci -c python3 -B .github/ci/run_tests.py test_agent_voice.py test_nudge.py test_meeting_quiet.py test_meeting_quiet_fit.py test_agent_voice_fit.py test_notify_fit.py
nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py
```

All pass.

## Rollback

Revert the merge commit in this repo and bump nixos_config back to the previous nixi rev.
No state, config or data format changes.

## Deviations

- Step 3: spoken summaries reach `/api/say` (server speech), not `/api/tts`; the not-quiet
  and replay assertions count `say + tts`. The #215 fixture 5 moves its queued rows aside
  while the summary takes the caption, then drains them by hand as before.
- Step 4: a nudge arriving in a meeting now calls `restore()` like one outside quiet, so in
  idle peek it is restored on arrival and shown at once, visibly; the peek gate in
  `nudgeDrain` stays for a nudge already queued when peek starts.
- Diff review r1 fixes: the server keeps a nudge's held mark until it is published
  (`Nudge.held`); the hidden-caption check also covers the password prompt (`.pw`); a
  summary still waiting for its first speech check turns held at the meeting edge; held
  summaries go in queue order (only a held head takes the held path); a held caption
  stays up for its whole reading time (`quietSince`).
- Diff review r2 fixes: the speech `/check` in a meeting or call answers
  `{go:false, held:true}` so the page turns a summary that never started into held text
  even before the situation event; the hidden-caption check also covers `.hover`; a held
  head that cannot show lets an ordinary summary behind it go; a `keep` nudge that
  arrives already held gets no expiry.
- tests/test_phone.py is outside `files:`: its test_the_call_quiet_holds_every_other_voice
  pinned the pre-#216 call refusal and no nudge publish in a call. It now expects the approved
  behaviour (held text, never spoken). Found by the full suite.
- Diff review r3 fixes: `agentPush` keeps the newer of two same-agent held entries;
  `nudgeDrain` takes the first nudge that can show, so an ordinary one passes a blocked held one.

## Evidence

- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_agent_voice.py test_nudge.py` → `2/2 files passed` (run=20, run=30)
- 1 red: `run_tests.py test_agent_voice.py test_nudge.py` with the new tests on the unchanged server (scratch worktree at 742817d) → `0/2 files passed`: test_check_text_mode_never_speaks, test_meeting_and_call_publish_text_only, test_ready_reasons, test_agent_say_quiet_reasons_keep_priority FAIL
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_nudge.py test_meeting_quiet.py test_agent_voice.py` → `3/3 files passed` (run=34, run=19, run=20)
- 2 red: `run_tests.py test_nudge.py test_meeting_quiet.py` with the new tests on the step-1 server (scratch worktree at 1aad441) → `FAILED (failures=1, errors=5)`: nothing sent in a meeting (IndexError), the nudge expires before quiet_edge (KeyError), deadlines not lifted by quiet_edge (FAIL); test_meeting_quiet errors only on the missing default_ttl attribute
- 3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --deadline 600 test_meeting_quiet_fit.py test_agent_voice_fit.py test_notify_fit.py` → `3/3 files passed`
- 3 red: `run_tests.py --deadline 600 test_meeting_quiet_fit.py` with the new fit file on the step-2 page (scratch worktree at 8a0d5a9) → `FAIL 17` (held summary waits for notifyAt; meeting and call held summary shows as text; panel, peek, pacing, conversion, retry and replacement cases)
- 4: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --deadline 600 test_meeting_quiet_fit.py test_notify_fit.py` → `2/2 files passed`
- 4 red: `run_tests.py --deadline 600 test_meeting_quiet_fit.py` with the new fit file on the step-3 page (scratch worktree at d198f9a) → `FAIL 5` (keep nudge outlives its wait; held nudge with chip in a meeting; held nudge before the situation event stays queued; idle peek; DND over)
- 5: `markdownlint --disable MD013 -- docs/GUIDE.md` → 87 lines of output, the same 87 as on main (no new error)
- 2: `run_tests.py test_nudge.py test_meeting_quiet.py test_agent_voice.py` after the diff-review fixes → all passed (run=35, run=19, run=20)
- 3: `run_tests.py --deadline 600 test_meeting_quiet_fit.py` after the diff-review fixes → `ok` (run=1)
- 3 red: the diff-review fix tests on 433b8cf (scratch worktree) → `FAIL 5` in the fit file (password prompt for summary and nudge, summary asking to speak at the meeting edge, replay starved, long caption) and test_held_survives_the_end_of_the_meeting FAIL
- 3: `run_tests.py --deadline 600 test_nudge.py test_meeting_quiet.py test_agent_voice.py test_meeting_quiet_fit.py test_agent_voice_fit.py test_notify_fit.py` after the round-2 fixes → `6/6 files passed`
- 3 red: the round-2 fix tests on f963782 (scratch worktree) → test_check_also_applies_ready FAIL and `FAIL 5` in the fit file (server answer before the situation event, hover for summary and nudge, ordinary summary behind a blocked held head, late keep nudge)
- 3: `run_tests.py` full suite (all files but the three slow character fits) on 13344f6 → 129 ok, 1 FAIL: test_phone.py test_the_call_quiet_holds_every_other_voice pinned the old call refusal; updated, then `run_tests.py test_phone.py` → `1/1 files passed`
- 3: `run_tests.py --deadline 600 test_meeting_quiet_fit.py test_notify_fit.py test_agent_voice_fit.py` after the round-3 fixes → `3/3 files passed`
- 3 red: the round-3 fix tests on 13344f6 (scratch worktree) → `FAIL 2` (refused older summary replaced the newer held one; ordinary nudge blocked behind a held one)
- 5: `run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py` on 294036e → `137/137 files passed`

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
- codex-plan r2 F1 [blocker] /check gates speech on agent_say_ready speak, so a held summary could speak => fixed (spec revision 3, design 3: /check refuses when held)
- codex-plan r2 F2 [blocker] a nudge already in the page queue with a finite wait still expires when DND starts => fixed (spec revision 3, design 10: keep nudges get until=Infinity on the meeting edge)
- codex-plan r2 F3 [blocker] a hold that starts and ends between server ticks keeps deadline and speech; existing test expects finite waits => fixed (spec revision 3, design 8: quiet_edge clears deadlines before any tick)
- codex-plan r2 F4 [blocker] native WhatsApp and missed calls are consumed under fullscreen, and lock clears WA_PENDING => rejected: out of scope after the owner narrowed #216 to meetings and calls; tracked in #221
- codex-plan r2 F5 server-only fullscreen (proactive off) has no release the page can see => rejected: out of scope (fullscreen); tracked in #221
- codex-plan r2 F6 replay and hold conversion bypass held marking, replacement and cap => fixed (spec revision 3, design 4: one insert helper for agentIn and replay)
- codex-plan r2 F7 a notification arriving mid-caption ages out of the page queue before notifyAt => fixed (spec revision 3, design 6: shared notifyAt gate; a row behind it goes to the shell as today)
- codex-plan r3: 7 findings
- codex-plan r3 F1 [blocker] with proactive off the page cannot see fullscreen, so a queued held summary could show over fullscreen during a meeting => fixed (spec amendment a1ff7a6; plan steps 1 and 3: text-mode /check)
- codex-plan r3 F2 [blocker] a tick between Ambient.meeting being set and quiet_edge taking Nudge.lock can still expire a nudge => fixed (plan step 2: _tick clears default deadlines under quiet() before the stale delete)
- codex-plan r3 F3 [blocker] in-place conversion at meeting entry keeps two same-agent summaries => fixed (plan step 3: newest held entry per agent at the meeting edge)
- codex-plan r3 F4 [blocker] with a panel open the caption is invisible, so a held item can be dequeued unseen => fixed (plan steps 3 and 4: held items stay queued while .bar, .pnl or .appr)
- codex-plan r3 F5 the #215 fit fixture expects the summary visible at 350 ms, before notifyAt => fixed (plan step 3: the #215 fixture is revised)
- codex-plan r3 F6 tests/test_nudge.py:191 pins the refusal order that step 1 changes and is in no step => fixed (plan step 1 updates and runs tests/test_nudge.py:191)
- codex-plan r3 F7 step 3 omits the quietShow predicate and uses ts where agentTick has now => fixed (plan step 3: quietShow predicate copied, now used)
- codex-plan r4: 4 findings
- codex-plan r4 F1 [blocker] a delayed text /check answer can show a summary after the display conditions changed => fixed (plan step 3: recheck identity and heldReady after the answer; pacing from render)
- codex-plan r4 F2 [blocker] idle peek hides the caption and is not in the gate => fixed (plan steps 3 and 4: .peek in the gate, restore then show)
- codex-plan r4 F3 [blocker] a refused head entry blocks other agents => fixed (plan step 3: first eligible held entry, 5 s retryAt on refusal)
- codex-plan r4 F4 [blocker] a nudge can arrive before the meeting situation event => fixed (plan steps 2 and 4: server marks held on the event)
- codex-diff r1: 5 findings
- codex-diff r1 F1 [blocker] a nudge's held mark is lost when the meeting ends before it is published => fixed (Nudge.held kept until publish; test_held_survives_the_end_of_the_meeting)
- codex-diff r1 F2 [blocker] the password prompt hides the caption but is not in the held gates => fixed (CAP_HID adds .pw for summaries and nudges; fit cases)
- codex-diff r1 F3 [blocker] a summary awaiting its first speech check is lost at the meeting edge => fixed (agentHeldOnly requeues it as held; fit case)
- codex-diff r1 F4 a held entry behind an ordinary head can starve it => fixed (only a held head takes the held path; fit case)
- codex-diff r1 F5 a long held caption is hidden after 6.5 s => fixed (quietSince pushed to the reading time; fit case)
- codex-diff r2: 4 findings
- codex-diff r2 F1 [blocker] a refused speech check that arrives before the situation event loses an unstarted summary => fixed (/check answers held:true and the page requeues it as held; fit case and test_check_also_applies_ready)
- codex-diff r2 F2 [blocker] body.hover hides the caption but is not in the held gates => fixed (CAP_HID adds .hover; fit cases for summary and nudge)
- codex-diff r2 F3 a keep nudge that arrives already held keeps its finite wait => fixed (until=Infinity on arrival for keep and held; fit case)
- codex-diff r2 F4 a display-blocked held head starves ordinary summaries => fixed (agentHeld returns false when it cannot show; fit case)
- codex-diff r3: 2 findings
- codex-diff r3 F1 a refused older summary requeued as held can replace the agent's newer held one => fixed (agentPush compares at; fit case)
- codex-diff r3 F2 a display-blocked held nudge at the head blocks ordinary nudges => fixed (nudgeDrain takes the first showable entry; fit case)
