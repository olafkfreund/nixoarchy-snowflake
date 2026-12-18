---
status: draft
issue: 215
author: olafkfreund
---

# Intent: quiet in meetings, calls and MeetingAI recordings

## Problem

The owner wants Nixi to make **no sound at all** while they are in a meeting, on a call, or recording with MeetingAI.
That means no voice and no notification sounds or chimes. He keeps following what happens, silently, and talks
again when it ends. A spoken line in a call is heard by everyone, and in a recorded meeting it ends up in the
transcript.

Some of this exists, but it has holes. Each finding below was checked against `origin/main` c58f53c on 2026-12-18,
after a read-only Codex scout:

- **Desktop calls are never seen.** `Ambient.sense()` reads `~/.local/state/meeting-mode/active`
  (`app/server.py:2822-2825`), and `phone_meeting_now()` does the same (`:10480`). The nixarchy meeting-mode plugin
  writes `$XDG_RUNTIME_DIR/meeting-mode.json` instead, with `active`, `call` and `callApp` fields (its README; the
  file exists on p620). So a Zoom, Teams or Meet call never quiets Nixi.
- **MeetingAI recording is never read.** `nixarchy-meetingai ctl state.get` reports `recording` (true from the start
  of a recording until it stops, paused or not). The companion only uses MeetingAI for note lookup
  (`app/meetingai.py`, `/api/meeting/note`).
- **The calendar counts only in the minute before a meeting** (`soon`, `:2824`), not while it runs.
- **Meeting detection is off unless the "Desktop companion" (proactive) opt-in is on** (`:2825`), so with that off
  nothing ever quiets him.
- **The existing gates stop only some sound:**
  - `/api/say` drops only unasked speech (`follow: false`, `:12340`), so replies are still spoken.
  - The ringing-phone announcement is spoken on purpose (`phone_on_call`, `:10388`).
  - Page notification sounds (`notify_sound`, on by default) and other page audio are not gated.
- **What already works.** A phone or HFP call stops speech and listening when it starts (`phone_call_sync`,
  `:10369`). Agent summaries and the proactive paths are already quiet in a detected meeting.

## Proposed outcome

- **O1.** While the meeting-mode plugin reports `active`, Nixi makes no sound: no speech of any kind and no page or
  system sound. He becomes quiet within 5 seconds of the call starting.
- **O2.** While MeetingAI reports `recording` (paused or not), Nixi makes no sound.
- **O3.** While a calendar meeting is in progress, from one minute before its start to its end, Nixi makes no sound.
  This needs the calendar setting on, as today.
- **O4.** While a phone or HFP call is active, Nixi makes no sound. Today's ring announcement is also silent during a
  meeting or recording.
- **O5.** The quiet holds whether or not the "Desktop companion" opt-in is on.
- **O6.** Speech that was playing or queued when the quiet starts stops at once.
- **O7.** While quiet, everything he would have said still appears as text (his reply, a notification, a
  reaction), and the page shows that he is quiet and why: meeting, call or recording.
- **O8.** When the quiet ends, he does not replay what he held back. Normal sound resumes for new events.

## Affected users and systems

- nixoarchy-snowflake (the companion): `Ambient`, `Speaker`, `/api/say`, `/api/tts`, the phone and HFP hooks,
  `app/meetingai.py`, and every sound in `app/static/index.html`.
- **Read only:** the meeting-mode plugin's `meeting-mode.json` (nixarchy-meeting-mode) and the MeetingAI daemon
  (nixarchy-meetingai). Neither changes.
- **Hosts:** p620 (desk check: a real Teams or Zoom call and a MeetingAI recording) and razer. Deploying needs the
  owner's OK.

## Constraints

- **Fail quiet.** When a signal can't be read (the file is missing, the daemon is down, a timeout), it counts as
  "not in a meeting" for that signal only. A broken reader must never force speech.
- **Cheap polling.** The MeetingAI check must not slow Nixi: no blocking calls on the speech path, and a short
  timeout.
- **Text stays.** Text replies and visuals stay; only sound is held back.
- **Tests.** They run under `nixi_env` and never touch the live voice lock, the mic or the real HOME.

## Open questions

1. **A reply you asked for, during a meeting: text only?** Recommended: yes. If you type or push-to-talk a question
   in a meeting, he answers in text and never aloud.
2. **The wake word during the quiet: stop listening?** Recommended: yes, the same as a phone call today. Otherwise
   meeting audio could trigger him and is transcribed locally. Push-to-talk still works.
3. **A manual "quiet now" switch for a meeting none of the signals catch** (an in-person meeting, for example)?
   Recommended: not in this item. Meeting mode's own "force" toggle already covers it, because it sets `active`.
