---
status: approved
issue: 278
intent: intent/2026-12-30-278-spoken-approval.md
---

# Spec: A spoken answer to an approval card is the whole phrase (#278)

## Design

One function decides what a spoken answer means: `voiceAnswer()` in `app/static/index.html`. Only `askAloud()` calls it. Both
modes get the same rules, so its `bridged` switch goes.

1. **No comes first, anywhere in the sentence.** The words Nixi mode uses today: no, nope, nah, don't, do not, stop, cancel,
   wait, never.
2. **Yes must be the whole phrase.** The words: yes, yeah, yep, yup, approve, approved, do it, go ahead (owner, 2026-12-30:
   the same short list in both modes). Around them only "please", "Nixi" or "hey Nixi", another yes word, and
   punctuation are allowed. "Approve it" counts too, because it is the natural way to say "approve".
3. **"Always" is never a spoken answer.** It needs its button.
4. **Everything else is no answer.** The card stays open and Nixi asks again, as today: he listens twice, then waits for a
   click or a key. The reminder is the same in both modes: say just "yes" or "no"; "always" needs a click.

| You say | Today, Nixi mode | Today, direct mode | After |
|---|---|---|---|
| "yes", "yes please", "yes, go ahead" | yes | yes | yes |
| "she said yes, I think" | yes | yes | asks again |
| "go ahead and eat without me" | yes | yes | asks again |
| "ok", "sure", "fine", "please" | asks again | yes | asks again |
| "always" | asks again | always | asks again |
| "don't ask again" | no | always | no |
| "yes, but not now, stop" | no | no | no |

The last change in direct mode is "don't ask again": it contains "don't", so it now refuses that one command. That is the safe
way to be wrong, and the "always" button is there for the other meaning.

`docs/GUIDE.md` ("Approvals") says today that you can say "always". It will say that a spoken yes must be all you say, and
that "always" is a button.

Unchanged: cards that need a click, the buttons and keys, the 500 ms guard, the server, and the picture card. Its list of
yes words is wider on purpose: there a spoken yes only brings up "please click", and never approves.

## Alternatives rejected

- **Reuse the picture card's pattern.** It accepts "ok" and "sure", which the owner has just dropped, and it does not accept "yes,
  go ahead".
- **Keep the wider list in direct mode, as whole phrases.** Rejected by the owner: people say "ok" and "fine" all the time.
- **Check on the server.** The server gets an answer, not what was said. Sending it the words would be a larger change for the
  same rule.
- **Add Norwegian and Polish words.** Not today's behaviour, and outside the approved intent. In those languages you click or
  press a key, as now.

## Risks

- **A real yes is missed**, because you added a word ("yes, that's fine"). The card stays open and he asks again. The cost is a
  repeat, never a wrong approval.
- **A bare "yes" from someone else in the room still approves.** This change does not know who is speaking. Sends, screen control
  and sign-in stay click-only for that reason.
- **Whisper can mishear** a short noise as "yes". That is no worse than today.

## Verification

- O1: a table of sentences run through the real `voiceAnswer()` in the page test (`tests/approve_e2e_fit.mjs`), and one full
  round: with "she said yes, I think" heard, nothing is posted and the server is still waiting; with "yes please", the
  server gets a yes. The sentence cases must fail before the change.
- O2: in the same table, "always", "yes always" and "every time" are no answer in either mode, and the "always" button still
  works.
- O3: in the same table, a no word refuses wherever it stands.
- O4: after a sentence that is neither, the card is still open, and the page shows the reminder.
- `tests/mail_fit.mjs`, `tests/grant_fit.mjs` and `tests/signin_fit.mjs` call `voiceAnswer()` to prove that voice cannot answer
  click-only cards. They must keep passing, with a sentence that still counts as yes.

The pattern was tried outside the page on 33 sentences, all as expected.
