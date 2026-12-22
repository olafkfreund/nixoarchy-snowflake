---
status: approved
issue: 221
spec: spec/2026-12-22-221-held-text-holds.md
coders:
  1: codex   # owner asked for codex and agy in parallel; server steps 1-3 are independent of the page steps
  2: codex   # same worker, in order after step 1
  3: codex   # same worker, in order after step 2
  4: agy     # owner asked for agy; page steps 4-5 only touch index.html and page tests
  5: agy     # same worker, in order after step 4
tiers:
  1: "heavy — privacy: summaries now accepted under DND, lock and fullscreen; a /check miss shows or speaks"
  2: "heavy — privacy: held nudges lose their deadline; a miss speaks after the hold"
  3: "heavy — privacy: WhatsApp and missed-call cards held through fullscreen; lock must still clear them"
  4: "heavy — privacy: page marks held items silent and shows them after release; a miss speaks or shows on a locked screen"
  5: "heavy — privacy: delegated rows on a locked screen"
  6: "light — GUIDE text only"
reviewers:
  - codex (plan)    # agent-team default plan reviewer
  - claude (diff)   # agent-team diff reviewer: codex and agy implement, so a fresh Claude (Opus) reviews
files:
  - intent/2026-12-22-221-held-text-holds.md
  - spec/2026-12-22-221-held-text-holds.md
  - plan/2026-12-22-221-held-text-holds.md
  - app/server.py
  - app/static/index.html
  - tests/test_agent_voice.py
  - tests/test_nudge.py
  - tests/test_whatsapp.py
  - tests/test_phone.py
  - tests/test_inbox.py
  - tests/test_situation.py
  - tests/test_call.py
  - tests/meeting_quiet_fit.mjs
  - tests/test_meeting_quiet_fit.py   # only if new cases need a longer timeout
  - tests/notify_fit.mjs
  - tests/test_notify_fit.py          # only if new cases need a longer timeout
  - docs/GUIDE.md
  - graphify-out/**
dependencies: []
---

# Plan: text held back during do-not-disturb, a locked screen and fullscreen

Approved decisions (intent and spec 2026-12-22, owner pre-approval 2026-12-21):

- **Held** = meeting, call, DND, lock or fullscreen: no speech, TTS or chime for that item,
  then or later, and no expiry by time. Newer summary per agent and newer nudge per kind
  replace older ones; a workout's explicit window still applies.
- **Shown now** = meeting and call text only, when no display hold is on (`quietShow()`,
  unchanged). Text held by DND, lock or fullscreen shows silently after the last hold ends.
- Lock keeps clearing pending WhatsApp cards (`wa_clear()`); nothing shows on a locked
  screen; delegated rows are neither shown nor marked seen while locked.
- #216's meeting and call behaviour is unchanged.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 a summary finished during DND, lock or fullscreen shows as text once the last hold ends; newest per agent | `tests/test_agent_voice.py`, `tests/meeting_quiet_fit.mjs` | pre-merge |
| O2 nothing queued during any hold is spoken, voiced or chimes, during or after | `tests/meeting_quiet_fit.mjs` sound counts | pre-merge |
| O3 a default-lifetime nudge survives the hold; replacement and workout window still apply | `tests/test_nudge.py`, `tests/meeting_quiet_fit.mjs` fake clock | pre-merge |
| O4 on a locked screen no delegated row or mail pop-out is shown or marked seen; one already showing is removed with no further seen post | `tests/notify_fit.mjs`, `tests/test_inbox.py` | pre-merge |
| O5 WhatsApp and missed-call cards wait through fullscreen, show once after; lock still discards WhatsApp | `tests/test_whatsapp.py`, `tests/test_phone.py` | pre-merge |

## Steps

1. `app/server.py` `agent_say_ready` (2054-2078), `agent_say_accept` (2081-2100), `/check`
   (grep `"/check"`, near 13200): DND, lock and fullscreen return `{"speak": True, "held":
   "dnd"|"locked"|"fullscreen"}` in the same order, using the existing proactive-aware desk
   lookup (2065-2069); accept publishes `quiet: True, hold: <reason>`; `/check` refuses
   speech whenever `held` is set and refuses text mode while the reason is a display hold.
   Add `held_reason()` returning that display reason or `quiet()`'s meeting/call reason, for
   step 2. → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_agent_voice.py`
   (new cases: ready/accept/text-check/speech-check per hold, meeting plus lock, proactive off
   with fullscreen), red first on origin/main.
   Deps: none. Traps: tests must use `nixi_env` (never the real HOME or XDG_RUNTIME_DIR); keep
   the muted-agent and hidden refusals first.
   Skills: none
2. `app/server.py` nudges: where holding uses `quiet()` (offer ~3361, stale sweep ~3559,
   publication ~3586) use `held_reason()`; a held default nudge keeps no deadline; same-kind
   replacement and workout windows unchanged. Also run the existing edge conversion
   (`app/server.py` 10459-10466, today reached only from meeting/call changes at 10632-10639)
   on display-hold entry, from the situation change at ~2959-2961, so a nudge pending when a
   hold starts and ends between two `Nudge._tick` calls is still converted. → verify by
   `run_tests.py test_nudge.py` (hold entry and release with no tick between, past 600 s,
   replacement, workout expiry), red first.
   Deps: 1. Traps: as step 1. Skills: none
3. `app/server.py` `wa_show_pending` (9408) and missed-call staging (~9939): return before
   taking from the queue while fullscreen (live lookup when proactive is off, as in step 1);
   lock still calls `wa_clear()` (~2871). Publish lock and fullscreen changes to the page with
   proactive off (lock sampling ~2861, fullscreen assignment ~2881 forced false with proactive
   off, publication ~2960-2961) so steps 4-5 see them. → verify by `run_tests.py
   test_situation.py test_whatsapp.py test_phone.py`: drive `Ambient.sense()` with proactive
   off and assert the published `situation` lock and fullscreen fields on entry and release,
   including lock with WhatsApp off (reconcile the proactive-off fullscreen assertion at
   `tests/test_situation.py` 238-249); WhatsApp: seed a pending sender during fullscreen, drive
   the real lock edge (not `wa_clear()` from the test) and assert `WA_PENDING` is empty while
   still locked, then no WhatsApp card after unlock; missed calls: pending through
   fullscreen, exactly one card after. Red first.
   Deps: 1. Traps: as step 1; do not weaken `wa_clear()`. Skills: none
4. `app/static/index.html`: add `heldNow()` (= `quietSound()` || `SIT.dnd` || `SIT.locked`
   || `SIT.fullscreen`) next to `quietShow()` (3911); use it to mark arrivals silent at the
   summary (~3559), nudge (~3700), notification (~3998) and replay (~6453) points; in the
   situation handler (~3926-3932) update every `SIT` field before comparing old and new, so
   conversion sees lock and fullscreen; held default nudges get `until=Infinity` only for
   `keep`; silent held items show as text at the existing pace once `!dnd && !locked &&
   !fullscreen`. → verify by `run_tests.py test_meeting_quiet_fit.py`, red first: arrivals
   **without** `quiet:true` (the page must mark them) before and during each display hold and
   overlapping holds; no caption while any display hold is on; after the last clears and a
   fake hour, the newest same-agent summary appears exactly once and the replaced one never;
   replay; zero speech, TTS and sound starts through release. Controls: a finite-wait nudge
   still expires and an expired workout never shows. (The harness intercepts `/check` at
   `tests/meeting_quiet_fit.mjs` 61-75, so this runs without the server steps.)
   Deps: none (page cases fake the situation events). Traps: page tests use headless Chromium
   with `--disable-gpu` via `tests/_browser.py`; never a desktop browser.
   Skills: none
5. `app/static/index.html` `notifyIn` (3991) and `notifyDrain` (4001): while `SIT.locked`
   do nothing before any row change or `seen` post; on lock, remove a showing delegated row
   and the mail pop-out, and cancel a pending pop-out reveal (`mailPop`, 4022-4042, reveals
   60 ms after `notifyRow=null`). → verify by `run_tests.py test_notify_fit.py test_inbox.py`,
   red first: rows that arrive while locked (ordinary, same-key, burst, already queued) show
   nothing and post zero `/seen`, and the shell fallback gets them; a row or envelope showing
   before lock disappears on lock with no **further** `/seen` post (it was already seen); a
   pending reveal at the lock edge never shows.
   Deps: 4. Traps: as step 4. Skills: none
6. `docs/GUIDE.md`: one paragraph where #216 describes quiet in meetings: DND, lock and
   fullscreen hold text too and it shows quietly afterwards. → verify by reading.
   Deps: 1-5. Traps: none. Skills: none

## Post-merge

1. Deploy, then on the desk: lock the screen while an agent finishes; unlock and see the
   summary as text, with no voice.

## Tests

`nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py
--exclude test_accessories_fit.py --exclude test_new_character_fit.py` → all files pass.

## Rollback

Revert the PR; no data or config migrates.

## Deviations

- Step 4 (claude-diff r1): a replay during a hold is marked `replay` and never replaces,
  or is replaced by, the per-agent held summary, so replaying an older summary cannot drop
  a newer unseen one.
- Step 5 (claude-diff r1): notification rows keep showing, silently, during do-not-disturb,
  as before #221: `tests/notify_fit.mjs` ("respect quiet and leave notification rows
  reachable") pins that on purpose. Holding them during DND is left out; lock and
  fullscreen still hold them. The guide says so.
- Step 3: `tests/test_call.py` (added to `files:`) checked that the call's `gone` event was
  the last one published on a lock with proactive off; it now also publishes the situation
  (step 3), so the test checks the event was published, and its comment no longer says
  `sense()` reads no lock state with proactive off.
- Step 5: the `tests/test_inbox.py` case is a preservation check of the 5 s shell
  handback, renamed, without its misleading lock patch.

## Evidence

- 1 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_agent_voice.py` with the new tests on 7208780 → failed (test_display_holds: ready, accept and speech checks for DND, meeting plus lock and fullscreen, proactive on and off)
- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_agent_voice.py` → passed
- 2 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_nudge.py` on 7208780 → failed (a display hold between ticks keeps the pending nudge silent; newest kept, workout expires)
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_nudge.py` → passed
- 3 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_situation.py test_whatsapp.py test_phone.py` on 7208780 → failed (display holds published with proactive off; WhatsApp and missed calls wait for fullscreen; lock discards WhatsApp queued during fullscreen)
- 3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_situation.py test_whatsapp.py test_phone.py` → passed
- 4 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet_fit.py` on 7208780 → failed (#221 display-hold cases)
- 4: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet_fit.py` → passed
- 5 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_notify_fit.py` on 7208780 → failed (9 lock cases: rows, same-key, burst, queued, showing row, card and mail pop-out, pending reveal)
- 5: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_notify_fit.py test_inbox.py` → passed
- 1 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_agent_voice.py test_nudge.py test_situation.py test_whatsapp.py test_phone.py test_meeting_quiet_fit.py test_notify_fit.py test_inbox.py` with all new tests on 7208780 → 1/8 files passed (test_inbox.py is preservation only)
- 5: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_agent_voice.py test_nudge.py test_situation.py test_whatsapp.py test_phone.py test_meeting_quiet_fit.py test_notify_fit.py test_inbox.py` with both halves merged → 8/8 files passed, twice
- 6: docs/GUIDE.md
- O1: tests/test_agent_voice.py
- O1: tests/meeting_quiet_fit.mjs
- O2: tests/meeting_quiet_fit.mjs
- O3: tests/test_nudge.py
- O4: tests/notify_fit.mjs
- O5: tests/test_whatsapp.py
- O5: tests/test_phone.py
- 4 red: `nix develop .#ci -c python3 -B tests/test_meeting_quiet_fit.py` with the claude-diff r1 replay case on ee4d172 → failed: "a replay during a hold keeps the newer unseen summary" → ["Older replayed"]
- 4: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_meeting_quiet_fit.py test_notify_fit.py test_inbox.py` after the claude-diff r1 fixes → 3/3 files passed, twice
- 3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_call.py test_situation.py` → 2/2 files passed, twice

## Review triage
- codex-plan r1: 6 findings
- codex-plan r1 F1 [blocker] a nudge pending across a hold that starts and ends between ticks keeps its deadline => fixed (plan/2026-12-22-221-held-text-holds.md step 2)
- codex-plan r1 F2 [blocker] card tests pass without the page receiving lock or fullscreen; test the published situation => fixed (plan/2026-12-22-221-held-text-holds.md step 3, tests/test_situation.py)
- codex-plan r1 F3 [blocker] zero sound counts also pass when a summary is dropped; require visible delivery and unmarked arrivals => fixed (plan/2026-12-22-221-held-text-holds.md step 4)
- codex-plan r1 F4 [blocker] the mail pop-out shows outside notifyRow and reveals 60 ms later => fixed (plan/2026-12-22-221-held-text-holds.md step 5)
- codex-plan r1 F5 [blocker] a row shown before lock was already seen; check no further post => fixed (plan/2026-12-22-221-held-text-holds.md step 5, O4)
- codex-plan r1 F6 [blocker] no card after unlock does not prove the sender was erased => fixed (plan/2026-12-22-221-held-text-holds.md step 3)
- claude-diff r1: 4 findings
- claude-diff r1 F1 notification rows still show during DND, against the spec's hold => rejected: showing rows silently during DND is pinned by tests/notify_fit.mjs ("leave notification rows reachable") from before #221; the guide now says rows show during DND without sound
- claude-diff r1 F2 a replay during a hold can drop a newer unseen summary => fixed (app/static/index.html)
- claude-diff r1 F3 the test_inbox lock case passes on origin/main and patches locked with a bool => fixed (tests/test_inbox.py)
- claude-diff r1 F4 Ambient.locked is sampled every 2 s, so a row can show in the first 2 s after locking => deferred: #234
