---
status: approved
issue: 279
author: olafkfreund
---

# Intent: Nixi doesn't keep passwords, keys or card numbers

## Problem

"Remember that my door PIN is 4821" is saved as it stands. In direct mode it goes into Nixi's own notes file, and those notes
are sent to the agent, so to its AI provider, with later conversations. In Nixi mode it goes to Nixi's learned facts. Notes
for one app are kept by the companion in both modes. The add box in the Memory panel takes the same road.

The only thing refused today is a note about your WhatsApp contacts. Nixi already recognises many keys and tokens, and blanks
them out in other places, but memory doesn't use that.

Found by reading the code during the Veda review; not tried on a running Nixi.

## Proposed outcome

- **O1.** A note that holds a password, a PIN, a card number, an access key or a token is not saved, in Nixi mode, in direct mode,
  or as a note for one app, whether you say it, type it or use the Memory panel.
- **O2.** Nixi says that he doesn't keep secrets, without repeating the secret.
- **O3.** Ordinary notes are saved as today, also when they mention the word: "my password manager is Bitwarden", "the PIN pad is
  next to the door".

## Affected users and systems

- Everyone who uses "remember …".
- `app/server.py` (`mem_add`, the `/api/memory` add for Nixi mode, `scrub_secrets`), its tests, the page's reply when a note is
  refused, and the memory part of `docs/GUIDE.md`.

## Constraints

- One list of secret patterns: reuse the one that exists. Its other uses (session summaries, diagnostics) must not change.
- The refused text is not written to a file or a log by this feature, and not sent to the bridge or the agent.
- It recognises shapes and phrases. It cannot know that "the code is blue horse" is a password, and the guide must not promise
  that it does.
- Out of its reach: a fact the agent itself decides to save in Nixi mode, and what you say in an ordinary question.

## Open questions

1. **Long paths and links.** The existing list treats any unbroken run of 40 or more letters, digits, `/`, `-` and `_` as a
   possible key. A long folder path can look like that, so "remember my notes are in …" could be refused. Proposed: a file path or a
   plain web address is not refused only because it is long.
2. **Notes you already have.** Proposed: leave them alone. Nixi won't search old notes for secrets. The guide says how to look
   through them and delete one.
3. **Language.** "Remember …" is recognised in English only today. Proposed: the phrases ("my PIN is …") are English only too. Keys
   and card numbers are recognised in any language.
