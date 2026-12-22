---
status: approved
issue: 221
intent: intent/2026-12-22-221-held-text-holds.md
---

# Spec: text held back during do-not-disturb, a locked screen and fullscreen

## Design

Extend #216's mechanism from meetings and calls to the three display holds. Two ideas,
kept apart as #216 kept them:

- **Held** (no sound, no expiry): any of meeting, call, DND, lock, fullscreen.
- **Shown now**: only meeting and call text, and only when no display hold is on
  (`quietShow()` today). Text held by DND, lock or fullscreen waits and shows silently
  once the last hold ends.

Server (`app/server.py`):

1. `agent_say_ready` (2054): DND, lock and fullscreen answer `{"speak": True, "held":
   "dnd"|"locked"|"fullscreen"}` instead of refusing (same order, same proactive-aware desk
   lookup at 2065-2069; meeting and call after them as today). `agent_say_accept` then
   publishes `quiet: True` plus `hold: <reason>`. `/check` (around 13200): speech is refused
   whenever `held` is set (today); a text-mode check is refused too while the reason is a
   display hold, since it trusts `speak` alone today.
2. One server predicate `held_reason()` = the display hold (as in 1) or `quiet()`'s
   meeting/call. Nudges use it wherever they use `quiet()` for holding: on offer (3361),
   before the stale sweep (3559) and through publication (3586), so a held nudge keeps no
   deadline. Same-kind replacement and a workout's explicit window are untouched.
3. WhatsApp (`wa_show_pending`, 9408) and missed calls (staging near 9939) check fullscreen,
   with the same live lookup when proactive is off, before taking an item off their queue;
   it stays queued and shows once after. Lock keeps calling `wa_clear()` (2871), which wins
   over any later delivery: fullscreen → lock → unlock shows no WhatsApp card.
4. The page learns lock and fullscreen even with proactive off (sampling at 2861 is
   proactive-only): publish the situation fields the page needs on each change it can see.

Page (`app/static/index.html`):

5. `heldNow()` = `quietSound()` or DND, lock or fullscreen; it marks queued summaries,
   nudges, notifications and replays silent at arrival (3559, 3700, 3998, 6453), not
   `quietSound()`. Update every situation field before comparing old and new state, so the
   queue conversion at 3926 sees lock and fullscreen (today it runs before 3932). Held
   nudges get `until=Infinity` only for the default lifetime (`keep`).
6. Held items marked silent show as text, at the existing readable pace, once nothing
   blocks display (`!dnd && !locked && !fullscreen`); never speech, TTS or a chime.
7. Delegated notification rows: `notifyIn` (3991) and `notifyDrain` (4001) do nothing
   while locked, before any row change or `seen` post; a delegated row showing when the
   screen locks is removed unseen. The shell's five-second fallback (server 4263) then
   shows it, as for any unseen row.

## Alternatives rejected

- Show held text during DND and fullscreen at once, as in meetings: DND means "not now",
  and fullscreen is usually a video or game; the issue asks to hold it.
- A separate queue for display holds: the page and server queues already carry `quiet`;
  a flag plus one predicate is smaller.
- Keep refusing summaries but retry later from the bridge: the bridge has no retry and the
  hold may last hours.

## Risks

- A miss speaks into a quiet room or shows text on a locked screen. Mitigated by tests at
  every arrival point and both edges, and by keeping lock's `wa_clear()`.
- A long hold collects many items: replacement per agent and per nudge kind bounds it.
- `/check` text mode now depends on the hold reason: covered in `tests/test_agent_voice.py`.

## Verification

- O1: `tests/test_agent_voice.py` (ready/accept/check for each hold, meeting plus lock,
  proactive off with fullscreen); `tests/meeting_quiet_fit.mjs` page cases: a summary
  during each display hold shows after release, after a fake hour, newest per agent.
- O2: `tests/meeting_quiet_fit.mjs`: arrivals before and during each hold, overlapping
  holds, replay; count speech, TTS and sound starts through release (zero).
- O3: `tests/test_nudge.py` and fake-clock page cases past 600 s, entry and release
  between ticks, same-kind replacement, workout window.
- O4: `tests/notify_fit.mjs`: ordinary, same-key, burst and already-queued rows across a
  lock edge: no visible row, zero `/seen` posts; `tests/test_inbox.py` shell handback.
- O5: `tests/test_whatsapp.py` (quiet-rule table) and `tests/test_phone.py`: pending
  through fullscreen, exactly one card after, none after fullscreen → lock → unlock.
