---
status: approved
issue: 136
author: olafkfreund
---

# Intent: name hints for a one-breath wake request

## Problem

"Hey Nixi, ask nixarchy-microvm what failed", said without a pause, is transcribed once, with only "Hey Nixi." as the
Whisper hint and beam 1 (`app/server.py:5131`). The request is cut from that text (`:5161-5163`), so project and
agent names get none of the `stt_names()` help a normal request gets (`:4315-4317`). #95 left this as a follow-up
(`spec/2026-11-16-95-stt-hint-names.md:75-78`) because adding names to the wake hint changes the wake check.

## Proposed outcome

A request said in the same breath as the wake word is heard with the same name hints and beam as a request said after
a pause. The wake check itself does not change.

## Affected users and systems

Everyone using the wake word. `app/server.py` `Wake.check`.

## Constraints

- The wake decision and its false-wake rate must not change.
- "stop", "not you" and barge-in must not get slower.
- All local: no new data leaves the machine.

## Open questions

None.
