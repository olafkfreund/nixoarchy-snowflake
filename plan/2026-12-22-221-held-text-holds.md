---
status: draft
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
| O4 on a locked screen no delegated row is shown or marked seen; a showing one is removed | `tests/notify_fit.mjs`, `tests/test_inbox.py` | pre-merge |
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
   replacement and workout windows unchanged. → verify by `run_tests.py test_nudge.py`
   (hold entry and release between ticks, past 600 s, replacement, workout expiry), red first.
   Deps: 1. Traps: as step 1. Skills: none
3. `app/server.py` `wa_show_pending` (9408) and missed-call staging (~9939): return before
   taking from the queue while fullscreen (live lookup when proactive is off, as in step 1);
   lock still calls `wa_clear()` (~2871). Publish lock and fullscreen changes to the page with
   proactive off (sampling ~2861 is proactive-only) so steps 4-5 see them. → verify by
   `run_tests.py test_whatsapp.py test_phone.py` (pending through fullscreen, one card after,
   none after fullscreen → lock → unlock), red first.
   Deps: 1. Traps: as step 1; do not weaken `wa_clear()`. Skills: none
4. `app/static/index.html`: add `heldNow()` (= `quietSound()` || `SIT.dnd` || `SIT.locked`
   || `SIT.fullscreen`) next to `quietShow()` (3911); use it to mark arrivals silent at the
   summary (~3559), nudge (~3700), notification (~3998) and replay (~6453) points; in the
   situation handler (~3926-3932) update every `SIT` field before comparing old and new, so
   conversion sees lock and fullscreen; held default nudges get `until=Infinity` only for
   `keep`; silent held items show as text at the existing pace once `!dnd && !locked &&
   !fullscreen`. → verify by `run_tests.py test_meeting_quiet_fit.py` (new cases: each hold,
   overlapping holds, replay, a fake hour; zero speech, TTS and sound starts through release),
   red first.
   Deps: none (page cases fake the situation events). Traps: page tests use headless Chromium
   with `--disable-gpu` via `tests/_browser.py`; never a desktop browser.
   Skills: none
5. `app/static/index.html` `notifyIn` (3991) and `notifyDrain` (4001): while `SIT.locked`
   do nothing before any row change or `seen` post; on lock, remove a showing delegated row
   unseen. → verify by `run_tests.py test_notify_fit.py test_inbox.py` (ordinary, same-key,
   burst, already-queued rows across a lock edge: no row, zero `/seen`), red first.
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

None yet.

## Evidence

## Review triage
