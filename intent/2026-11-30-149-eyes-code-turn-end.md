---
status: approved
issue: 149
author: olafkfreund
---

# Intent: the code in his eyes shows only while an agent works

## Problem

The scrolling code in Nixi's eyes is meant to say "an agent is working right now". It switches on at Claude Code's
`UserPromptSubmit` hook and off only at its `Notification` hook (a permission prompt, or about 60 s idle), or after
15 minutes without a prompt. On razer only `UserPromptSubmit` is installed (nixos_config
`modules/programs/nixi-agent-hooks.nix`); `Notification` exists on p620 only by hand in `~/.claude/settings.json`. So
on razer every prompt keeps the code on for 15 minutes, and in normal use it is on all the time. Headless `claude -p`
runs never send the idle notification on any host.

## Proposed outcome

The code goes off when a Claude Code turn ends, on every host with the Nixi hooks, without a card or voice at each
turn end. "Claude finished" and "needs you" cards behave as today.

## Affected users and systems

Nixi page and server (`app/static/index.html`, `app/server.py`); nixos_config `nixi-agent-hooks.nix`; p620 and razer.

## Constraints

- The turn-end signal is decoration only: no card, flash or voice.
- An older Nixi must never receive the new hook, or it would show "Claude finished" on every turn: the nixos_config
  hook change ships in the same change as the Nixi bump.
- Codex and agy keep their current signals.

## Open questions

None. The owner asked for the fix to be chosen and made live (2026-11-30).
