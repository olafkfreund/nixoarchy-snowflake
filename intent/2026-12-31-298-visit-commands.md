---
status: draft
issue: 298
author: olafkfreund
---

# Intent: run a command from a fixed list on another machine

## Problem

A Nixi visit can ask another machine how it is, but can't do anything about the answer. The owner wants to run commands on one
machine from another through Nixi. #291 left this out on purpose: today a stolen key shows numbers and nothing more.

## Proposed outcome

- **O1.** "Ask p620 to lock its screen" makes p620's Nixi visit, say what it will do, do it, and report how it went.
- **O2.** Only commands on a list kept in the NixOS configuration of the machine that runs them can run. No free text, no parameters
  from the asking machine, and never a shell.
- **O3.** The machine that runs the command decides for each one: ask with a click there, or allowed without. A click is the default.
- **O4.** With nothing configured, a machine runs nothing, and visits work as they do now.
- **O5.** The machine that ran it keeps a record of who asked, what, when and the result, and shows it.
- **O6.** Commands use a key of their own, so the key for questions still gives numbers only.

## Affected users and systems

p620 and razer, their visit doors, and Nixi's approval card. p510 has no desktop, so nobody can click there.

## Constraints

- An agent never starts such a command by itself. It comes from the owner's words or a click.
- An answer from the other machine never counts as an approval.
- Commands that need root, a deploy, a restart of the machine and garbage collection stay out of the first version.
- A command has a time limit, and "stop" cancels waiting for it.

## Open questions

1. **May some commands run without a click?** With a click on every command, someone must sit at the other machine, so from razer
   away from home you could run nothing on p620. Suggested: yes, only for harmless ones you mark yourself.
2. **Which commands first?** Suggested without a click: lock the screen, pause the music. With a click: restart Nixi, suspend.
