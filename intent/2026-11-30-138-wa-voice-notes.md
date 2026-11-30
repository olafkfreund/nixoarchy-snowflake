---
status: approved
issue: 138
author: olafkfreund
---

# Intent: play WhatsApp voice notes on Nixi

## Problem

A voice note in an open WhatsApp chat shows as "voice message" with only **Download**
(`spec/2026-11-26-126-whatsapp.md:15`, `app/static/index.html:3569-3584`). To hear it you download it to
`~/Downloads/WhatsApp/` and open a player, or pick up the phone.

## Proposed outcome

In an open direct chat, a voice message has **Play**. One click plays it on this computer's speakers; **Stop**
ends it. Nothing is saved to Downloads, nothing is transcribed, nothing reaches the agent.

## Affected users and systems

People with WhatsApp on (`whatsapp_on`, nixi's `services.nixi.companion.whatsapp.enable`). The Python server, the
WhatsApp card, the language files, the Guide. The Go bridge's `/download` already handles audio.

## Constraints

- Only a trusted click plays (the same click key and `isTrusted` check as the other `wa_*` actions). No voice phrase.
- Direct chats only, like the other card actions in v1.
- The file stays in the bridge's run folder and is deleted after playing, stopped or failed.
- While a note plays, the wake word, barge-in and follow-up are paused, so a note saying "Hey Nixi" can't reach
  him. Push-to-talk stops the note before it listens.
- It never starts, and stops at once, when the desk is locked, WhatsApp is off, the card closes or changes, a call is
  on, or Meeting Mode is on.
- Size and time are capped; the existing file-name and `O_NOFOLLOW` checks stay.

## Open questions

None.
