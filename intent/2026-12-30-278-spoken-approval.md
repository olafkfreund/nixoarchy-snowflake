---
status: approved
issue: 278
author: olafkfreund
---

# Intent: A spoken answer to an approval card is the whole phrase

## Problem

In Mechanic mode a card asks before a risky step, and you may answer by voice. Nixi looks for a "yes" word anywhere in what he
hears. So a sentence that merely contains one, spoken to someone else in the room, can approve a command.

- **Nixi mode:** "yes", "yeah", "approve", "do it" or "go ahead" anywhere in the sentence approves.
- **Direct mode:** "ok", "sure", "fine", "please" and "go" do too, and "always" anywhere allows the command for the rest of
  the chat.

The card that asks before a picture is sent already recognises a "yes" only when it is the whole phrase, and then still asks for
a click.

Found by reading the code during the Veda review; not tried on a running Nixi.

## Proposed outcome

- **O1.** A spoken yes approves a card only when it is all that was said: "yes", "yes please" and "yes, go ahead" approve,
  "she said yes, I think" does not.
- **O2.** "Always" is never given by voice, in either mode. It needs its button.
- **O3.** A "no" word anywhere in what was said still refuses, as today.
- **O4.** After an answer that is neither, the card stays open, and Nixi asks for "yes" or "no" as he does today.

## Affected users and systems

- People who use Mechanic mode and answer cards by voice, in Nixi mode and in direct mode.
- `app/static/index.html` (`voiceAnswer`, `askAloud`), its page tests, and the "Approvals" line in `docs/GUIDE.md`, which says
  you can say "always".

## Constraints

- Cards that already need a click (sends, screen control, sign-in, pictures) stay click-only.
- Clicking and the keys work as they do today.
- When in doubt the card stays open. It never approves on a guess.
- Spoken answers are recognised in English only today, and this change does not add languages.
- The repository is public: this branch is pushed only together with the fix.

## Open questions

1. **Which words mean yes in direct mode?** Proposed: the same short list as Nixi mode (yes, yeah, yep, yup, approve, approved,
   do it, go ahead). "Ok", "sure", "fine" and "please" alone would then no longer approve, because people say them all the time.
   The alternative is to keep them, as whole phrases only.
