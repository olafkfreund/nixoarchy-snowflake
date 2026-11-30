---
status: approved
issue: 142
author: olafkfreund
---

# Intent: text replies in WhatsApp group chats

## Problem

A group message that mentions you raises a "New WhatsApp message: open?" card, and the group chat opens on Nixi,
but you cannot answer it there: groups are read and download only (`spec/2026-11-26-126-whatsapp.md:13`). You have
to pick up the phone to type a reply to a chat that is already on screen.

## Proposed outcome

An open group chat's card has a **Reply** button. It opens the same draft card as a direct chat, which says plainly
that the message goes to the group, by name. Your click on **Send** sends it. Nothing else changes for groups.

## Affected users and systems

Anyone with `whatsapp_on`; the `nixi-whatsapp` bridge (Go), `app/stages.py`, `app/server.py`, the WhatsApp cards in
`app/static/index.html`, the Guide.

## Constraints

- This reverses the #126 rule "sending to direct chats only" for text, by the owner's decision in session (2026-11-30).
- Every send stays a trusted click on a draft card. The agent can't send, and no voice phrase drafts a group reply.
- Text only: no file sends to groups, no Summarise or Suggest a reply for groups (they would send other people's
  group messages to Claude), no voice-note Play for groups.
- Only real groups (`@g.us`). Never status broadcasts (`@broadcast`) or channels (`@newsletter`).

## Open questions

None.
