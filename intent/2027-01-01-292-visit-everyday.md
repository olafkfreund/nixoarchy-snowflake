---
status: approved
issue: 292
author: olafkfreund
---

# Intent: visits for every day

## Problem

One Nixi can ask another machine three questions. Three everyday things don't work yet: finding the free machine, leaving word that something is done,
and hearing when a machine is back.

## Proposed outcome

- **O1.** "Which machine is free?" shows this machine and each other one in a small window of its own, and names the one that is least busy. One that can't be reached is shown as that.
- **O2.** "Tell razer the build is done" shows that sentence on razer, silently. In a meeting, a call, with the screen locked or Nixi hidden it waits until that is over.
- **O3.** "Tell me when razer is back": Nixi looks, and when razer can be reached again, razer's Nixi turns up by itself, but not in a meeting, a call or on the lock screen.
- **O4.** "Stop waiting for razer" ends that. Waiting also ends after 24 hours, when visits are switched off, and when Nixi restarts; he says so when he begins.
- **O5.** All of it works in English, Norwegian and Polish. What another machine says still never reaches an agent, and a machine that says no isn't asked another way.
- **O6.** A machine with the older version answers a new request as "can't do that yet", and nothing else breaks.

## Affected users and systems

`app/visits.py`, `app/visit_wire.py`, the door, the page. People with more than one machine.

## Constraints

- No free text to another machine: one fixed note.
- No new key, port or setting. What a stolen visit key can do grows by one thing: showing that fixed sentence, at most once a minute.

## Open questions

None.
