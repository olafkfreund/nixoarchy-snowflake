---
status: draft
issue: 280
author: olafkfreund
---

# Intent: "stop", "wait" and "thanks" mean different things

## Problem

An agent is working on your desktop and says nothing. You say "stop". Nothing happens: Nixi hears "stop" only while he is
talking (`Wake.check` in `app/server.py`). To end the task you need a button, Super+Shift+Esc, or "Hey Nixi, take control back".

While he does talk, "stop", "wait", "thanks" and "got it" are one list and do one thing: they end what he is saying. "Wait" loses
the rest of the answer from his voice; you can only read it.

So the one list cannot simply be used for tasks as well: a "thanks" would then cancel your task.

If the wake word is off, the microphone is closed during a silent task, so nobody could hear "stop" at all.

## Proposed outcome

"Has control" means that an agent holds desktop control: through ai-mirror, or through a permission you gave in Nixi mode.

- **O1.** While an agent has control, "stop" or "wait", said alone, ends the task and gives control back, the same way the Stop button does. It works whether Nixi is talking or silent.
- **O2.** While no agent has control, "wait" pauses his speech, and "go on" continues with the sentence he was in.
- **O3.** "Thanks" and "got it" never end a task.
- **O4.** "Stop" inside a longer sentence ("don't stop now", "the bus stop") never ends a task.
- **O5.** This works in English, Norwegian and Polish. English words work in every language, as they do today.
- **O6.** The guide says which word does what, and when he cannot hear you.

## Affected users and systems

- Everyone who uses voice with Nixi, most of all people who let an agent control the desktop.
- `app/server.py` (the wake loop, the speech player, the stop), `app/static/index.html` (the page's own speech), the guide.
- An agent outside Nixi that has control through ai-mirror is stopped too, as with the Stop button today.

## Constraints

- Stopping stays easy: when in doubt between ending a task and letting it run, end it. A television that says "stop" may end a task.
- "Go on" only continues speech. It never starts a task again and never gives control back to an agent.
- The microphone stays closed when Nixi is hidden, in meetings and in calls, as now. Voice cannot stop a task then; the buttons and Super+Shift+Esc can.
- The stop must not hold up the wake loop: ending a task can take up to ten seconds.
- "Wait" ends a task in this version. Nothing can pause one halfway.
- Ideas only from Veda (GPL-3.0); no code.

## Open questions

1. **May the microphone be open during a task when the wake word is off?** Proposed: yes, only while an agent has control and
   "Interrupt him by voice" is on (it is on by default). What he hears then is checked on this computer for these words and
   dropped. If no: with the wake word off, voice cannot stop a silent task.
2. **What does "thanks" do while he is talking?** Proposed: as today, it ends what he is saying. It never touches a task.
3. **How long does a pause last?** Proposed: two minutes. Then the rest is only on screen. A new question ends the pause too.
